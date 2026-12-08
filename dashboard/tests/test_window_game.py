"""The service opens the window when the game starts and closes the one it opened itself a few
minutes after the game exits (BUILD-HISTORY §6 "Follows the game", §8, §15; window.GameWindow).

No real browser and no visible window: the service runs in this process with the game's process
check replaced (`Probe`), its displays given (`gamewin.monitors`), and its launcher replaced by a
stand-in "browser" (`gamewin.launcher`): a small Python program, started directly so that its
window belongs to the process the service started, that holds the profile's lock file (opened
delete-on-close, as Chromium does), connects one page to the event stream, and shows a one-pixel
window off every display with `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW` and `SW_SHOWNOACTIVATE`, so it
is never activated and takes no focus. Each stand-in records its command line, the `WM_CLOSE` it
gets and its exit in files. Every process a test starts is ended through its own handle at the
end, and the instance is stopped through `request_stop`. The settings name the stand-in as
`window.browser`, and a test of its own scans every test file for a setting that turns
`with_game` on without naming a browser."""
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_open as to
import test_service as ts
import test_service_helpers as h
from scdash import config, service, window, windowkey, winutil
from scdash.service import Service

STAND_IN = r'''
import ctypes, json, os, socket, sys, threading, time, urllib.parse
from ctypes import wintypes
opts = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
with open(opts["fake"], encoding="utf-8") as f:
    behave = json.load(f)
out = behave["calls"]
os.makedirs(out, exist_ok=True)
pid = os.getpid()


def mark(suffix, data=""):
    p = os.path.join(out, "%d.%s" % (pid, suffix))
    with open(p + ".part", "w", encoding="utf-8") as f:
        f.write(data)
    os.replace(p + ".part", p)


mark("json", json.dumps({"argv": sys.argv[1:]}))
if behave.get("handoff"):
    mark("exited")
    sys.exit(0)
release = os.path.join(out, "release")
end = time.monotonic() + float(behave.get("linger", 60))
lock = None
sock = []


def page():
    port = urllib.parse.urlsplit(opts["app"]).port          # stage 4b-C: the address may end in #t=<ticket>
    time.sleep(float(behave.get("page_delay", 0)))
    while time.monotonic() < end and not os.path.exists(release):
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=0.5)
        except OSError:
            time.sleep(0.3)
            continue
        s.sendall(("GET /api/stream HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n\r\n" % port).encode())
        sock.append(s)
        mark("page")
        return


try:
    if behave.get("lockfile"):
        os.makedirs(opts["user-data-dir"], exist_ok=True)
        lock = os.open(os.path.join(opts["user-data-dir"], "lockfile"),
                       os.O_CREAT | os.O_RDWR | os.O_TRUNC | os.O_TEMPORARY)
    if behave.get("page"):
        threading.Thread(target=page, daemon=True).start()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32")
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
    user32.RegisterClassW.restype = wintypes.ATOM
    user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                       wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.DestroyWindow.argtypes = [wintypes.HWND]
    user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.PostQuitMessage.argtypes = [ctypes.c_int]
    kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    hidden = []

    def wndproc(hwnd, msg, wp, lp):
        if msg == 0x0010 and hwnd in hidden:               # WM_CLOSE to the hidden window: must never come
            mark("hidden-closed")
            return 0
        if msg == 0x0010:                                  # WM_CLOSE
            mark("closed")
            if not behave.get("ignore_close"):
                user32.DestroyWindow(hwnd)
            return 0
        if msg == 0x0002:                                  # WM_DESTROY
            user32.PostQuitMessage(0)
            return 0
        if msg == 0x0113:                                  # WM_TIMER
            if os.path.exists(release) or time.monotonic() > end:
                user32.DestroyWindow(hwnd)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    proc = WNDPROC(wndproc)
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW()
    wc.lpfnWndProc = proc
    wc.hInstance = hinst
    wc.lpszClassName = "scdashStandIn%d" % pid
    user32.RegisterClassW(ctypes.byref(wc))
    # One pixel, far off every display, never activated: no focus is taken from anything.
    hwnd = user32.CreateWindowExW(0x08000000 | 0x00000080, wc.lpszClassName, behave["title"], 0x80000000,
                                  -20000, -20000, 1, 1, None, None, hinst, None)
    user32.ShowWindow(hwnd, 4)                             # SW_SHOWNOACTIVATE
    # A second top-level window, never shown: a browser has hidden ones too, and they are not asked.
    hidden.append(user32.CreateWindowExW(0x08000000 | 0x00000080, wc.lpszClassName, behave["title"], 0x80000000,
                                         -20000, -20000, 1, 1, None, None, hinst, None))
    user32.SetTimer(hwnd, 1, 100, None)
    mark("window", str(hwnd or 0))
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
finally:
    for s in sock:
        s.close()
    if lock is not None:
        os.close(lock)
    mark("exited")
'''

FLAGS = subprocess.CREATE_NO_WINDOW if winutil.IS_WINDOWS else 0
TITLE_PREFIX = "scdash-stand-in-"
PYTHON = str(Path(sys.executable).with_name("python.exe")) if winutil.IS_WINDOWS else sys.executable


def mon(left, top, w, h, primary=False):
    return {"bounds": (left, top, left + w, top + h), "work": (left, top, left + w, top + h - 48),
            "primary": primary, "scale": 1.0}


DISPLAYS = {1: [mon(0, 0, 3840, 2160, primary=True)],
            2: [mon(0, 0, 3840, 2160, primary=True), mon(3840, 0, 1920, 1080)],
            # The side monitor made Windows' main display, the game's 4K screen beside it (T037).
            3: [mon(0, 0, 1920, 1080, primary=True), mon(1920, 0, 3840, 2160)]}


class StandIns:
    """The stand-in browser windows of one test: the program, the launcher the service is given,
    and the ones the test starts itself; all ended at the end through their own handles."""

    def __init__(self, folder):
        self.dir = Path(folder) / "standin"
        self.calls = self.dir / "calls"
        self.calls.mkdir(parents=True)
        self.script = self.dir / "standin.py"
        self.script.write_text(STAND_IN, encoding="utf-8")
        # What the settings name as window.browser: a real file, and itself only a stand-in.
        self.program = self.dir / "fakebrowser.cmd"
        self.program.write_text('@"%s" "%s" %%*\r\n' % (sys.executable, self.script), encoding="ascii")
        self.title = TITLE_PREFIX + uuid.uuid4().hex[:12]
        self.procs = []
        self.launched = []
        self.behave(lockfile=True, page=True)

    def behave(self, name="service", **kw):
        kw.setdefault("title", self.title)
        kw["calls"] = str(self.calls)
        path = self.dir / ("%s.json" % name)
        path.write_text(json.dumps(kw), encoding="utf-8")
        return path

    def _start(self, args, behave_file):
        p = subprocess.Popen([sys.executable, str(self.script)] + list(args) + ["--fake=%s" % behave_file],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=FLAGS)
        self.procs.append(p)
        return p

    def launcher(self, cmd):
        """The service's launcher: the stand-in started directly, so the process the service
        started is the one with the window (behind a .cmd it would belong to a grandchild)."""
        self.launched.append(list(cmd))
        return self._start(cmd[1:], self.dir / "service.json")

    def start_other(self, profile, port, **behave):
        """A window of another process, started by the test (an old window, or a bystander)."""
        f = self.behave("other-%d" % len(self.procs), **behave)
        p = self._start(["--user-data-dir=%s" % profile, "--app=http://127.0.0.1:%d/" % port], f)
        self.wait(p, "window")
        return p

    def has(self, proc, what):
        return (self.calls / ("%d.%s" % (proc.pid, what))).exists()

    def wait(self, proc, what, seconds=15.0):
        if not h.wait_until(lambda: self.has(proc, what), seconds, 0.05):
            raise AssertionError("the stand-in (pid %d) never reached %r" % (proc.pid, what))

    def cleanup(self):
        (self.calls / "release").write_text("1", encoding="utf-8")
        for p in self.procs:
            try:
                p.wait(15)
            except subprocess.TimeoutExpired:
                h.end_popen(p)


@unittest.skipUnless(winutil.IS_WINDOWS, "the window, its processes and WM_CLOSE are Windows")
class GameCase(unittest.TestCase):
    def setUp(self):
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)
        self.inst.write_log(h.log_bytes())
        self.fake = StandIns(self.inst.dir)
        self.addCleanup(self.fake.cleanup)
        self.profile = self.inst.dir / "profile"

    def service(self, with_game="side", close=0.02, running=False, mode="live", displays=2, retry_ms=500, check=0.2,
                terminal=False, launcher=None):
        s = ts.settings(process_check_seconds=check, poll_seconds=0.25, port=self.inst.port, retry_ms=retry_ms,
                        state_save_seconds=2.0)
        s["window"] = {"browser": str(self.fake.program), "profile": str(self.profile), "with_game": with_game,
                       "close_after_game_minutes": close}
        lead = ()
        if terminal:            # stage 4b-C: the terminal on, the stand-in its program (autostart off: it never starts)
            s["terminal"] = dict(config.DEFAULTS["terminal"], enabled=True, program=PYTHON, brief=None, autostart=False)
            lead = [str(lib.TESTS / "terminal_standin.py"), "raw"]
        probe = ts.Probe(running)
        if launcher is not None:   # stage L1: close_with_launcher on, the launcher's processes the probe's to give
            s["window"]["close_with_launcher"] = True
            probe = LauncherProbe(running, launcher)
        svc = Service(self.inst.data, self.inst.log, s, mode=mode, probe=probe, names=lib.NAMES, terminal_lead=lead)
        svc.gamewin.launcher = self.fake.launcher
        svc.gamewin.monitors = lambda: DISPLAYS[displays]
        svc.gamewin.CLOSE_CHECK_SECONDS = 1.5
        svc.gamewin.launcher_windows = lambda pids: 1        # stage L1: no real window is ever counted
        svc.gamewin.LAUNCHER_GONE_SECONDS = 0.5              # stage L1: looks 0.2 s apart, not 10 s
        t, out = ts.run_in_thread(svc)
        self.addCleanup(self.stop, svc, t)
        self.assertTrue(h.wait_until(lambda: service.port_answering(self.inst.port), 15), "the service answers")
        # The server answers before start_reading has looked for the game: a test that starts the
        # game now could be seen as a game already running (seen under load, T113).
        self.assertTrue(h.wait_until(lambda: probe.calls >= 1, 15), "the service has looked for the game")
        return svc, probe

    def open_at_service_start(self):
        """For this test, a service started with the game running opens the window as it did
        before T041 (`window.OPEN_AT_SERVICE_START`, off by default). Call it before `service()`."""
        p = mock.patch.object(window, "OPEN_AT_SERVICE_START", True)
        p.start()
        self.addCleanup(p.stop)

    def stop(self, svc, t):
        svc.request_stop()
        t.join(30)
        if t.is_alive():
            raise AssertionError("the in-process service did not stop")

    def win(self, svc):
        return svc.gamewin.status()

    def owned(self, svc, seconds=20.0):
        self.assertTrue(h.wait_until(lambda: self.win(svc)["own"] is not None, seconds, 0.1), self.win(svc))
        proc = self.fake.procs[-1]
        self.fake.wait(proc, "window")
        return proc

    def log(self):
        p = self.inst.data / "service.log"
        return p.read_text(encoding="utf-8") if p.exists() else ""


class Opening(GameCase):
    def test_the_game_starting_opens_the_window_once_with_the_expected_command_line(self):
        svc, probe = self.service()
        time.sleep(0.6)
        self.assertEqual(self.fake.launched, [], "nothing before the game")
        probe.on = True
        proc = self.owned(svc)
        expected = window.command(self.fake.program, self.profile.resolve(), "http://127.0.0.1:%d/" % self.inst.port,
                                  window.placement(DISPLAYS[2]))
        # Stage S4, on purpose: the window carries a ticket whatever the switch; the address before it is the same.
        self.assertEqual(len(self.fake.launched), 1)
        got = list(self.fake.launched[0])
        self.assertTrue(re.fullmatch(re.escape(expected[2]) + "#t=[A-Za-z0-9_-]{43}", got[2]), got[2][:40])
        got[2] = got[2].split("#t=", 1)[0]
        self.assertEqual(got, expected)
        self.assertIn("--start-fullscreen", expected)
        st = self.win(svc)
        self.assertEqual(st["with_game"], "side")
        self.assertEqual(st["own"]["pid"], proc.pid)
        self.assertTrue(st["own_open"])
        self.assertIsNone(st["close_due"])
        self.assertIn("opened the window", st["last"])
        time.sleep(1.5)
        self.assertEqual(len(self.fake.launched), 1, "started once")
        # `status --json` shows the block (the brief's "done when" 5).
        r = h.cli("status", "--data", self.inst.data, "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        block = json.loads(r.stdout)["status"]["window"]
        self.assertEqual(block["with_game"], "side")
        self.assertEqual(block["own"]["pid"], proc.pid)
        self.assertTrue(block["own_open"])
        text = h.cli("status", "--data", self.inst.data)
        self.assertIn("Window    with the game side; its own window open since", text.stdout)
        self.assertIn("window: the game started: opened the window", self.log())

    def test_off_starts_nothing(self):
        svc, probe = self.service(with_game="off")
        probe.on = True
        self.assertTrue(h.wait_until(lambda: svc.game_running, 10))
        time.sleep(1.5)
        self.assertEqual(self.fake.launched, [])
        self.assertFalse(self.win(svc)["follows_game"])

    def test_a_replay_starts_nothing(self):
        svc, probe = self.service(with_game="always", mode="replay")
        probe.on = True
        self.assertTrue(h.wait_until(lambda: svc.game_running, 10))
        time.sleep(1.5)
        self.assertEqual(self.fake.launched, [])
        self.assertEqual(self.win(svc)["last"], "not in a replay")

    def test_side_with_one_display_starts_nothing(self):
        svc, probe = self.service(with_game="side", displays=1)
        probe.on = True
        self.assertTrue(h.wait_until(lambda: "one display" in self.win(svc)["last"], 10), self.win(svc))
        time.sleep(1.0)
        self.assertEqual(self.fake.launched, [])
        self.assertEqual(self.log().count("with one display"), 1)

    def test_always_with_one_display_opens_on_the_main_screen(self):
        svc, probe = self.service(with_game="always", displays=1)
        probe.on = True
        self.owned(svc)
        cmd = self.fake.launched[0]
        self.assertNotIn("--start-fullscreen", cmd)
        self.assertTrue([a for a in cmd if a.startswith("--window-size=")], cmd)
        self.assertIn("--window-size=1936,1119", cmd, "the Layout setting at its default: today's landscape window")

    def test_always_with_one_display_takes_the_layout_setting_live(self):
        """T059: the service hands its live page.orientation to the opener (`GameWindow(orientation=)`),
        so a window it opens on the main screen takes a forced layout's shape, as `open` makes it.
        The setting is changed in config.json while the service runs."""
        svc, probe = self.service(with_game="always", displays=1)
        self.assertEqual(svc.page_orientation, "auto")
        service.write_json(self.inst.data / "config.json", {"page": {"orientation": "portrait"}})
        self.assertTrue(h.wait_until(lambda: svc.page_orientation == "portrait", 15, 0.05), "the live look took it")
        probe.on = True
        self.owned(svc)
        cmd = self.fake.launched[0]
        self.assertNotIn("--start-fullscreen", cmd)
        self.assertIn("--window-position=1372,76", cmd)
        self.assertIn("--window-size=1096,1959", cmd, "a forced Portrait is `open --portrait`'s window")

    def test_side_with_a_forced_layout_is_unchanged(self):
        svc, probe = self.service(with_game="side", displays=2)
        service.write_json(self.inst.data / "config.json", {"page": {"orientation": "portrait"}})
        self.assertTrue(h.wait_until(lambda: svc.page_orientation == "portrait", 15, 0.05), "the live look took it")
        probe.on = True
        self.owned(svc)
        got = list(self.fake.launched[0])
        got[2] = got[2].split("#t=", 1)[0]
        self.assertEqual(got, window.command(self.fake.program, self.profile.resolve(),
                                             "http://127.0.0.1:%d/" % self.inst.port, window.placement(DISPLAYS[2])))

    def test_a_service_started_with_the_game_running_opens_nothing_by_itself(self):
        """T037's recommendation (put to the user): a service that starts while the game runs (a
        restart mid-session) opens no window by itself; the next game start it sees does."""
        self.assertFalse(window.OPEN_AT_SERVICE_START)
        svc, probe = self.service(running=True)
        self.assertTrue(h.wait_until(lambda: "already running" in self.win(svc)["last"], 15), self.win(svc))
        time.sleep(1.5)
        self.assertEqual(self.fake.launched, [])
        self.assertFalse(self.win(svc)["opening"], "no opener was started")
        self.assertEqual(self.log().count("it opens the window only when it sees the game start"), 1)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: not svc.game_running, 10))
        probe.on = True
        self.owned(svc)
        self.assertEqual(len(self.fake.launched), 1)
        self.assertIn("the game started: opened the window", self.win(svc)["last"])

    def test_side_never_uses_a_second_display_of_another_size(self):
        """T037 finding 1: with the side monitor as Windows' main display and the game's 4K screen
        beside it, "side" went full screen on the 4K screen, over the game."""
        svc, probe = self.service(with_game="side", displays=3)
        probe.on = True
        self.assertTrue(h.wait_until(lambda: "side monitor's size" in self.win(svc)["last"], 10), self.win(svc))
        time.sleep(1.0)
        self.assertEqual(self.fake.launched, [])
        self.assertIn("found 3840x2160", self.win(svc)["last"])
        self.assertEqual(self.log().count("side monitor's size"), 1)

    def test_a_restart_with_the_game_running_and_a_page_that_reconnects_starts_nothing(self):
        """BUILD-HISTORY §11: a service that restarts mid-session must not open a second window (with the
        opening at a service start switched on, as it was before T041)."""
        self.open_at_service_start()
        old = self.fake.start_other(self.profile, self.inst.port, lockfile=True, page=True, page_delay=2.0)
        svc, probe = self.service(running=True, retry_ms=3000)
        self.assertTrue(h.wait_until(lambda: "already open" in self.win(svc)["last"], 20), self.win(svc))
        self.assertTrue(self.fake.has(old, "page"))
        time.sleep(1.0)
        self.assertEqual(self.fake.launched, [])
        self.assertIsNone(self.win(svc)["own"], "a window it did not start is not its own")
        self.assertIn("the service started with the game running", self.win(svc)["last"])

    def test_the_loop_keeps_polling_the_log_while_the_opener_waits(self):
        self.open_at_service_start()
        self.fake.start_other(self.profile, self.inst.port, lockfile=True, page=False)
        data = h.log_bytes()
        self.inst.write_log(h.log_bytes(0.3))
        svc, probe = self.service(running=True, retry_ms=8000)       # waits 14 s for a page
        self.assertTrue(h.wait_until(lambda: self.win(svc)["opening"], 10))
        self.assertTrue(h.wait_until(lambda: (h.status(self.inst.port) or {}).get("session", {}).get("events"), 10))
        before = h.status(self.inst.port)["log"]["offset"]
        self.inst.write_log(data[len(h.log_bytes(0.3)):], mode="ab")
        self.assertTrue(h.wait_until(lambda: h.status(self.inst.port)["log"]["offset"] > before, 5),
                        "the log was read while the opener waited")
        self.assertTrue(self.win(svc)["opening"], "the opener was still waiting")
        self.assertEqual(self.fake.launched, [])


class Closing(GameCase):
    def test_the_game_back_inside_the_delay_closes_nothing(self):
        svc, probe = self.service(close=0.05)                       # 3 s
        probe.on = True
        proc = self.owned(svc)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: self.win(svc)["close_due"], 10), self.win(svc))
        probe.on = True
        self.assertTrue(h.wait_until(lambda: self.win(svc)["close_due"] is None, 10))
        time.sleep(4.5)
        self.assertFalse(self.fake.has(proc, "closed"), "no WM_CLOSE")
        self.assertIsNone(proc.poll())
        self.assertTrue(self.win(svc)["own_open"])
        self.assertIn("the game is back", self.log())
        self.assertEqual(len(self.fake.launched), 1, "the window it has is still open: no second one")

    def test_after_the_delay_only_its_own_window_gets_wm_close(self):
        other = self.fake.start_other(self.inst.dir / "other-profile", self.inst.port, lockfile=True, page=False)
        svc, probe = self.service(close=0.02)                       # 1.2 s
        probe.on = True
        proc = self.owned(svc)
        probe.on = False
        self.fake.wait(proc, "closed", 20)
        self.fake.wait(proc, "exited", 10)
        self.assertTrue(h.wait_until(lambda: "has closed" in self.win(svc)["last"], 10), self.win(svc))
        self.assertIsNone(self.win(svc)["own"])
        self.assertFalse(self.fake.has(other, "closed"), "a window of another process with the same title")
        self.assertFalse(self.fake.has(proc, "hidden-closed"), "only its visible windows are asked")
        self.assertIsNone(other.poll())
        self.assertFalse((self.profile / "lockfile").exists(), "the lock file went with the browser")

    def test_the_loop_wakes_for_the_close(self):
        """The close is due 1.2 s after the game went; the loop's own next turn (the process check)
        is 6 s away: it must wake for the close (`next_due`)."""
        svc, probe = self.service(close=0.02, check=6.0)
        probe.on = True
        proc = self.owned(svc, 30)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: self.win(svc)["close_due"], 15, 0.05), self.win(svc))
        t0 = time.monotonic()
        self.fake.wait(proc, "closed", 15)
        self.assertLess(time.monotonic() - t0, 4.0, "the close waited for the next process check")

    def test_t215_a_window_that_closes_at_once_is_seen_gone_within_seconds_not_15(self):
        """T215: the live service's CLOSE_CHECK_SECONDS (15 s), not the tests' 1.5 s. A stand-in that
        closes on WM_CLOSE is seen gone within a few seconds of the request; before, the one look
        made 15 s after it was the first, and the log said "has closed" 15.0 s after (2026-12-03,
        twice)."""
        svc, probe = self.service(close=0.02)
        svc.gamewin.CLOSE_CHECK_SECONDS = window.GameWindow.CLOSE_CHECK_SECONDS
        self.assertEqual(svc.gamewin.CLOSE_CHECK_SECONDS, 15.0)
        probe.on = True
        proc = self.owned(svc)
        probe.on = False
        self.fake.wait(proc, "closed", 20)
        t0 = time.monotonic()
        self.fake.wait(proc, "exited", 10)
        self.assertTrue(h.wait_until(lambda: "has closed" in self.win(svc)["last"], 20, 0.05), self.win(svc))
        self.assertLess(time.monotonic() - t0, 5.0, "seen gone within seconds of going")
        self.assertRegex(self.win(svc)["last"], r"has closed, \d+\.\d s after the close request$")
        self.assertIsNone(self.win(svc)["own"])

    def test_a_browser_that_stays_is_left_alone_and_forgotten(self):
        self.fake.behave(lockfile=True, page=True, ignore_close=True)
        svc, probe = self.service(close=0.02)
        probe.on = True
        proc = self.owned(svc)
        probe.on = False
        self.fake.wait(proc, "closed", 20)
        self.assertTrue(h.wait_until(lambda: "left alone" in self.win(svc)["last"], 10), self.win(svc))
        self.assertIsNone(proc.poll(), "nothing ended it")
        self.assertIsNone(self.win(svc)["own"])
        self.assertEqual(self.log().count("left alone"), 1)

    def test_a_reused_process_id_gets_nothing(self):
        svc, probe = self.service(close=0.02)
        probe.on = True
        proc = self.owned(svc)
        with svc.gamewin._lk:
            svc.gamewin._own["created"] -= 5.0      # the id now belongs to a process created at another time
        probe.on = False
        self.assertTrue(h.wait_until(lambda: "its id now belongs to another program" in self.win(svc)["last"], 10),
                        self.win(svc))
        time.sleep(1.0)
        self.assertFalse(self.fake.has(proc, "closed"))
        self.assertIsNone(proc.poll())

    def test_a_handed_over_launch_is_never_closed(self):
        old = self.fake.start_other(self.profile, self.inst.port, lockfile=True, page=False)
        self.fake.behave(handoff=True)
        svc, probe = self.service(close=0.02, retry_ms=500)          # waits 6.5 s for a page, then launches
        probe.on = True
        self.assertTrue(h.wait_until(lambda: "not its own" in self.win(svc)["last"], 20), self.win(svc))
        self.assertEqual(len(self.fake.launched), 1)
        self.assertIsNone(self.win(svc)["own"])
        probe.on = False
        self.assertTrue(h.wait_until(lambda: not svc.game_running, 10))
        time.sleep(3.0)
        self.assertIsNone(self.win(svc)["close_due"])
        self.assertFalse(self.fake.has(old, "closed"))
        self.assertIsNone(old.poll())

    def test_zero_minutes_never_closes(self):
        svc, probe = self.service(close=0)
        probe.on = True
        proc = self.owned(svc)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: not svc.game_running, 10))
        time.sleep(2.0)
        self.assertIsNone(self.win(svc)["close_due"])
        self.assertFalse(self.fake.has(proc, "closed"))


def enter(svc, ticket):
    """POST /api/terminal/enter as the window's page sends it: (status, the Set-Cookie header)."""
    st, hdr, _ = h.request(svc.port, "POST", "/api/terminal/enter", {
        "Origin": "http://127.0.0.1:%d" % svc.port, "Sec-Fetch-Site": "same-origin", "Content-Type": "application/json",
        "X-SCDash-Token": svc.token}, {"ticket": ticket})
    return st, hdr.get("set-cookie")


class TicketWithTheGame(GameCase):
    """Stage 4b-C, the brief's test 10: the window the service opens with the game is started with a
    ticket in its address, the service's own (kept in memory), which `enter` takes once."""

    def test_the_window_opened_with_the_game_carries_a_ticket_that_enter_takes_once(self):
        svc, probe = self.service(terminal=True)
        self.assertEqual((svc.gamewin.ticket, svc.gamewin.hold, svc.gamewin.drop_ticket),
                         (svc.window_key.make_ticket, svc.terminal.busy, svc.window_key.drop_ticket))
        probe.on = True
        proc = self.owned(svc)
        self.assertEqual(len(self.fake.launched), 1)
        cmd = self.fake.launched[0]
        url = "http://127.0.0.1:%d/" % self.inst.port
        app = [a for a in cmd if a.startswith("--app=")]
        m = re.fullmatch(r"--app=%s#t=([A-Za-z0-9_-]{43})" % re.escape(url), app[0])
        self.assertTrue(m, app[0][:40])
        ticket = m.group(1)
        self.assertEqual(cmd, window.command(self.fake.program, self.profile.resolve(), url + "#t=" + ticket,
                                             window.placement(DISPLAYS[2])))
        self.fake.wait(proc, "page")                       # its page connects, the fragment notwithstanding
        for where, text in (("status", json.dumps(self.win(svc))), ("/api/status", json.dumps(h.status(self.inst.port))),
                            ("the log", self.log())):
            if ticket in text:
                self.fail("the ticket is in %s" % where)
        self.assertIn("the game started: opened the window", self.win(svc)["last"])
        st, cookie = enter(svc, ticket)
        self.assertEqual(st, 200)
        self.assertTrue(cookie.startswith("scdash_term_%d=" % self.inst.port))
        self.assertEqual(enter(svc, ticket), (403, None), "once")
        # The service's own ticket on its own: good once, then not; not after 120 s.
        t = svc.window_key.make_ticket()
        self.assertEqual(enter(svc, t)[0], 200)
        self.assertEqual(enter(svc, t)[0], 403)
        t = svc.window_key.make_ticket()
        with mock.patch.object(svc.window_key, "wall", lambda: time.time() + 121):
            self.assertEqual(enter(svc, t)[0], 403)

    def test_a_launch_that_fails_drops_the_services_own_ticket_at_once(self):
        """Review T083's nit: the ticket made for a window that could not be started stood for 120 s."""
        svc, probe = self.service(terminal=True)
        made = []
        real_make = svc.window_key.make_ticket

        def make():
            made.append(real_make())
            return made[-1]
        svc.gamewin.ticket = make

        def fails(cmd):
            raise OSError(2, "the browser could not be started")
        svc.gamewin.launcher = fails
        probe.on = True
        self.assertTrue(h.wait_until(lambda: "the window was not opened (failed)" in self.win(svc)["last"], 15),
                        self.win(svc))
        self.assertEqual(len(made), 1)
        self.assertIsNone(svc.window_key._mem, "the service's own ticket is dropped at once")
        self.assertEqual(enter(svc, made[0]), (403, None))

    def test_with_the_terminal_off_the_window_carries_one_all_the_same(self):
        """Changed on purpose by stage S4 (design/settings/S4-terminal-switch.md, "The window's key,
        whatever the switch"; T083's W1 stops holding): with the switch off the window gets the
        ticket, the drop and the hold, and enter takes the ticket."""
        svc, probe = self.service()
        self.assertFalse(svc.term_on)
        wk = svc.window_key
        self.assertEqual((svc.gamewin.ticket, svc.gamewin.hold, svc.gamewin.drop_ticket),
                         (wk.make_ticket, svc.terminal.busy, wk.drop_ticket))
        probe.on = True
        self.owned(svc)
        m = re.search(r"#t=([A-Za-z0-9_-]{43})", " ".join(self.fake.launched[0]))
        self.assertTrue(m, "the window carries a ticket")
        self.assertEqual(enter(svc, m.group(1))[0], 200)


class HeldWithTheGame(GameCase):
    """Stage 4b-C, the brief's test 11 with the stand-in window: a busy terminal keeps the window the
    service opened open after the game exits, and it is closed once the terminal is free."""

    def test_a_busy_terminal_keeps_the_window_open_then_it_closes(self):
        svc, probe = self.service(close=0.02, terminal=True)          # the close is due 1.2 s after the game
        svc.gamewin.HOLD_SECONDS = 0.5
        busy = [True]
        svc.gamewin.hold = lambda: busy[0]
        probe.on = True
        proc = self.owned(svc)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: self.win(svc)["held"], 15), self.win(svc))
        time.sleep(2.5)                                                 # several looks, each held
        self.assertFalse(self.fake.has(proc, "closed"), "no WM_CLOSE while the terminal is in use")
        self.assertIsNone(proc.poll())
        self.assertTrue(self.win(svc)["held"])
        self.assertEqual(self.log().count("the terminal is in use: the window stays open"), 1)
        busy[0] = False
        self.fake.wait(proc, "closed", 10)
        self.assertTrue(h.wait_until(lambda: not self.win(svc)["held"], 5))
        self.assertIn("asked the window it opened", self.log())

    def test_with_the_launcher_running_the_games_close_is_still_held(self):
        """T447's scope (the user's decision of 2026-12-07 drops the hold for the close the RSI
        Launcher's exit makes, and for no other): close_with_launcher on and the launcher running,
        the close set for the game's exit waits while the terminal is in use and is made once it is
        free, its line without the terminal. This passes before T447 too: it guards against dropping
        the hold for every close."""
        svc, probe = self.service(close=0.02, terminal=True, launcher=(4242,))
        svc.gamewin.HOLD_SECONDS = 0.5
        busy = [True]
        svc.gamewin.hold = lambda: busy[0]
        probe.on = True
        proc = self.owned(svc)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: self.win(svc)["held"], 15), self.win(svc))
        time.sleep(2.5)                                                 # several looks, each held
        self.assertFalse(self.fake.has(proc, "closed"), "no WM_CLOSE while the terminal is in use")
        self.assertTrue(self.win(svc)["held"])
        self.assertTrue(self.win(svc)["launcher"]["running"])
        self.assertEqual(self.log().count("the game has exited, but the terminal is in use: the window stays open"), 1)
        busy[0] = False
        self.fake.wait(proc, "closed", 10)
        self.assertTrue(h.wait_until(lambda: not self.win(svc)["held"], 5))
        log = self.log()
        self.assertIn("to close: WM_CLOSE to 1 window, 0.02 min after the game exited", log)
        self.assertNotIn("with the terminal in use", log)
        self.assertNotIn(LAUNCHER_EXITED, log)


# ---------------------------------------------------------------------------- stage L1: the RSI Launcher

LAUNCHER_EXITED = "window: the RSI Launcher has exited: "


class LauncherProbe(ts.Probe):
    """ts.Probe that also gives the RSI Launcher's processes of each look (stage L1): `launcher` is
    the ids the next look finds (empty: none), set in `launcher_pids` by `running()`, as the real
    probe does from the same snapshot of the process list. `looks` counts the looks. T191: a look
    for the launcher alone (`look_for_launcher`, between the game checks) is counted in `alone`,
    and raises while `fail_alone` is set."""

    def __init__(self, running=False, launcher=()):
        super().__init__(running)
        self.launcher = tuple(launcher)
        self.launcher_pids = None
        self.looks = 0
        self.alone = 0
        self.fail_alone = False

    def running(self):
        self.launcher_pids = tuple(self.launcher)
        self.looks += 1
        return super().running()

    def look_for_launcher(self):
        self.launcher_pids = None
        self.alone += 1
        if self.fail_alone:
            raise OSError("no list")
        self.launcher_pids = tuple(self.launcher)

    def wait_looks(self, n, seconds=15.0):
        start = self.looks
        return h.wait_until(lambda: self.looks >= start + n, seconds, 0.02)


class WithTheLauncher(GameCase):
    """Stage L1 (design/modes/MODES.md §3) through the service, with the stand-in window: the RSI
    Launcher's exit asks the window the service opened to close, once per exit; a window `open`
    started is never closed. The game-exit delay is 5 min in each, so only the launcher can close."""

    def test_1_seen_then_gone_two_looks_closes_its_window_once(self):
        svc, probe = self.service(close=5.0, launcher=(4242,))
        probe.on = True
        proc = self.owned(svc)
        self.assertTrue(probe.wait_looks(2))
        self.assertEqual(self.win(svc)["launcher"], {"seen": True, "running": True, "exited": None})
        probe.on = False                                          # the game exits: its close is 5 min away
        self.assertTrue(h.wait_until(lambda: self.win(svc)["close_due"], 10), self.win(svc))
        self.assertTrue(probe.wait_looks(3))
        self.assertFalse(self.fake.has(proc, "closed"), "the launcher still runs: nothing yet")
        probe.launcher = ()                                       # the launcher has exited
        self.fake.wait(proc, "closed", 15)
        self.fake.wait(proc, "exited", 10)
        self.assertTrue(probe.wait_looks(6))                      # more looks without it: nothing more
        log = self.log()
        self.assertEqual(log.count(LAUNCHER_EXITED), 1, log)
        self.assertIn(LAUNCHER_EXITED + "the window it opened (", log)
        self.assertIn("is asked to close now, in place of the close set for the game's exit", log)
        self.assertEqual(log.count("asked the window it opened"), 1, log)
        self.assertIn("to close: WM_CLOSE to 1 window, after the RSI Launcher exited", log)
        st = self.win(svc)
        self.assertEqual((st["launcher"]["seen"], st["launcher"]["running"]), (True, False))
        self.assertTrue(st["launcher"]["exited"])
        self.assertIsNone(st["close_due"])
        self.assertEqual(h.status(self.inst.port)["window"]["launcher"], st["launcher"], "/api/status says the same")

    def test_7_a_window_opened_by_open_is_never_closed(self):
        self.cli_fake = to.FakeBrowser(self.inst.dir)
        self.addCleanup(self.cli_fake.release)
        self.cli_fake.behave(lockfile=True, page=True, linger=60)
        svc, probe = self.service(with_game="always", close=5.0, displays=1, launcher=(4242,))
        Race.write_config(self)
        r = subprocess.run(Race.open_cmd(self), cwd=str(h.REPO), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=90, env=to.open_env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.cli_fake.wait_calls(1)), 1)
        self.assertTrue(h.wait_until(lambda: (h.status(self.inst.port) or {}).get("pages") == 1, 10))
        probe.on = True
        self.assertTrue(h.wait_until(lambda: "already open" in self.win(svc)["last"], 20), self.win(svc))
        probe.on = False
        self.assertTrue(h.wait_until(lambda: not svc.game_running, 10))
        with mock.patch.object(winutil, "close_windows", wraps=winutil.close_windows) as close:
            probe.launcher = ()
            self.assertTrue(probe.wait_looks(6))
            self.assertEqual(close.call_count, 0)
        log = self.log()
        self.assertIn(LAUNCHER_EXITED + "the service has no window of its own open, so nothing is closed", log)
        self.assertNotIn("asked the window", log)
        self.assertIsNone(self.win(svc)["own"])
        self.assertIsNone(self.win(svc)["close_due"])
        self.assertEqual(self.fake.launched, [])
        self.assertEqual(len(self.cli_fake.calls()), 1)

    def test_8_each_exit_closes_the_window_then_open_once(self):
        """The first exit closes the first window; a window opened after it (the game again) is not
        closed by that exit; the launcher seen again and gone again closes the second."""
        svc, probe = self.service(close=5.0, launcher=(4242,))
        probe.on = True
        first = self.owned(svc)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: self.win(svc)["close_due"], 10), self.win(svc))
        probe.launcher = ()
        self.fake.wait(first, "exited", 20)
        self.assertTrue(h.wait_until(lambda: self.win(svc)["own"] is None, 10), self.win(svc))
        probe.on = True                                           # the game again, the launcher still gone
        self.assertTrue(h.wait_until(lambda: len(self.fake.launched) == 2, 20), self.win(svc))
        second = self.owned(svc)
        self.assertIsNot(second, first)
        probe.on = False
        self.assertTrue(h.wait_until(lambda: self.win(svc)["close_due"], 10), self.win(svc))
        self.assertTrue(probe.wait_looks(6))
        self.assertFalse(self.fake.has(second, "closed"), "one exit, one close: the second window stays")
        self.assertEqual(self.log().count(LAUNCHER_EXITED), 1)
        probe.launcher = (4343,)                                  # a new launch of the launcher ...
        self.assertTrue(probe.wait_looks(2))
        self.assertFalse(self.fake.has(second, "closed"))
        probe.launcher = ()                                       # ... and its exit
        self.fake.wait(second, "exited", 20)
        self.assertTrue(probe.wait_looks(4))
        log = self.log()
        self.assertEqual(log.count(LAUNCHER_EXITED), 2, log)
        self.assertEqual(log.count("asked the window it opened"), 2, log)

    def test_9_its_exit_closes_the_window_with_the_terminal_in_use(self):
        """T447 (the user's decision of 2026-12-07, "Close with the launcher"; T446 [seen]: at 6:21:22 PM
        that day the launcher exited and the busy terminal kept the window open): the terminal on and
        in use does not keep the window when the launcher exits, and the close's line says it was in use."""
        svc, probe = self.service(close=5.0, launcher=(4242,), terminal=True)
        svc.gamewin.hold = lambda: True                           # the terminal in use throughout
        probe.on = True
        proc = self.owned(svc)
        probe.on = False                                          # the game exits: its close is 5 min away
        self.assertTrue(h.wait_until(lambda: self.win(svc)["close_due"], 10), self.win(svc))
        probe.launcher = ()                                       # the launcher has exited
        self.fake.wait(proc, "closed", 15)
        self.fake.wait(proc, "exited", 10)
        log = self.log()
        self.assertIn("to close: WM_CLOSE to 1 window, after the RSI Launcher exited, with the terminal in use", log)
        self.assertNotIn("the window stays open", log)
        self.assertFalse(self.win(svc)["held"])


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class Hold(unittest.TestCase):
    """Stage 4b-C, the brief's test 11 with nothing reaching Windows: the hold on a due close."""

    def setUp(self):
        self.mono = Mono()
        self.gw = game_window(self.mono, with_game="off")    # the game's return opens nothing: only the close is looked at
        self.gw._own = dict(REC)
        self.busy = [True]
        self.asked = []
        self.gw.hold = self.hold
        for p in (mock.patch.object(winutil, "process_table", return_value=[(424242, "msedge.exe", 50.0)]),
                  mock.patch.object(winutil, "close_windows", return_value=1)):
            m = p.start()
            self.addCleanup(p.stop)
        self.close = m
        self.gw.game_ended()

    def hold(self):
        self.asked.append(self.mono.t)
        return self.busy[0]

    def due(self):
        self.mono.t = self.gw.next_due()
        self.gw.tick()

    def notes(self):
        return [ln for ln in self.gw.log.lines if "the terminal is in use" in ln]

    def test_a_due_close_waits_while_the_terminal_is_in_use_and_goes_ahead_once_it_is_free(self):
        self.mono.t += 30
        self.gw.tick()
        self.assertEqual(self.asked, [], "nothing is asked before the close is due")
        self.due()
        self.assertEqual(self.close.call_count, 0)
        self.assertTrue(self.gw.status()["held"])
        self.assertEqual(self.gw.next_due(), self.mono.t + window.GameWindow.HOLD_SECONDS, "looked at again in 60 s")
        self.assertIsNotNone(self.gw.status()["close_due"])
        for _ in range(10):
            self.due()
        self.assertEqual(self.close.call_count, 0)
        self.assertEqual(len(self.notes()), 1, "one note when the hold begins")
        self.assertIn("the game has exited, but the terminal is in use: the window stays open", self.notes()[0])
        self.busy[0] = False
        self.due()
        self.assertEqual(self.close.call_count, 1, "closed on the turn that finds it free")
        self.assertFalse(self.gw.status()["held"])
        self.assertIn("asked the window it opened", self.gw.status()["last"])

    def test_the_game_back_during_a_hold_drops_the_close(self):
        self.due()
        self.assertTrue(self.gw.status()["held"])
        self.gw.game_started()
        self.assertIsNone(self.gw.next_due())
        self.assertFalse(self.gw.status()["held"])
        self.assertIn("the game is back", self.gw.status()["last"])
        self.mono.t += 3600
        self.gw.tick()
        self.assertEqual(self.close.call_count, 0)
        self.gw.game_ended()
        self.due()
        self.assertTrue(self.gw.status()["held"])
        self.assertEqual(len(self.notes()), 2, "a new hold is a new note")
        self.assertEqual(self.close.call_count, 0)

    def test_a_hold_that_raises_holds_and_is_logged_once(self):
        def boom():
            raise RuntimeError("the terminal cannot tell")
        self.gw.hold = boom
        for _ in range(3):
            self.due()
        self.assertEqual(self.close.call_count, 0)
        self.assertTrue(self.gw.status()["held"])
        self.assertEqual(len([ln for ln in self.gw.log.lines if "busy check failed" in ln]), 1)

    def test_with_no_hold_the_close_goes_ahead_as_before(self):
        self.gw.hold = None
        self.due()
        self.assertEqual(self.close.call_count, 1)
        self.assertFalse(self.gw.status()["held"])
        self.assertEqual(self.notes(), [])

    def test_a_due_close_with_no_window_of_its_own_asks_nothing(self):
        self.gw._own = None
        self.due()
        self.assertEqual((self.asked, self.close.call_count), ([], 0))

    def test_a_held_close_is_looked_at_again_60_s_later(self):
        """Review T083 (its mutation M33): the 60 s the brief fixes, as a number. The tests above
        read HOLD_SECONDS, so another value passed them."""
        self.assertEqual(window.GameWindow.HOLD_SECONDS, 60.0)
        self.due()
        held_at = self.mono.t
        self.assertEqual(self.asked, [held_at])
        self.assertEqual(self.gw.next_due(), held_at + 60.0)
        self.mono.t = held_at + 59.9
        self.gw.tick()
        self.assertEqual(self.asked, [held_at], "not asked again before 60 s")
        self.mono.t = held_at + 60.0
        self.gw.tick()
        self.assertEqual(self.asked, [held_at, held_at + 60.0], "asked again at 60 s")
        self.assertEqual(self.close.call_count, 0)


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class OwnTicketOfAFailedLaunch(unittest.TestCase):
    """Review T083's nit, with nothing reaching Windows: a ticket the service made for a launch that
    went on no command line started is dropped at once (`GameWindow(drop_ticket=)`); one that went
    on the command line is kept for the window's page."""

    def opener(self, launcher, drop=True):
        made, dropped = [], []
        with lib.TempDir() as d:
            gw = game_window(Mono(), profile=str(d / "profile"))
            gw.monitors = lambda: DISPLAYS[2]
            gw.launcher = launcher
            gw.ticket = lambda: made.append(windowkey.new_secret()) or made[-1]
            gw.drop_ticket = dropped.append if drop else None
            with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")):
                gw._open_for_game_inner(False)
        return gw, made, dropped

    def test_a_launch_that_fails_or_is_refused_drops_its_ticket(self):
        def fails(cmd):
            raise OSError(2, "no such file")

        def refused(cmd):
            raise window.Refused("a batch file with an ampersand")
        for launcher, outcome in ((fails, "failed"), (refused, "refused")):
            gw, made, dropped = self.opener(launcher)
            self.assertEqual(len(made), 1, outcome)
            self.assertEqual(dropped, made, outcome)
            self.assertIn("the window was not opened (%s)" % outcome, gw.status()["last"])

    def test_a_launch_that_starts_keeps_its_ticket(self):
        launched = []
        gw, made, dropped = self.opener(lambda cmd: launched.append(cmd) or Ended())
        self.assertEqual(len(made), 1)
        self.assertEqual(dropped, [])
        self.assertTrue(any(a.endswith("#t=" + made[0]) for a in launched[0]), "it went on the command line")

    def test_no_drop_function_and_a_drop_that_raises_change_nothing_else(self):
        def fails(cmd):
            raise OSError(2, "no such file")
        gw, made, dropped = self.opener(fails, drop=False)
        self.assertEqual((len(made), dropped), (1, []))
        self.assertIn("the window was not opened (failed)", gw.status()["last"])
        with lib.TempDir() as d:
            gw = game_window(Mono(), profile=str(d / "profile"))
            gw.monitors = lambda: DISPLAYS[2]
            gw.launcher = fails
            gw.ticket = windowkey.new_secret

            def boom(ticket):
                raise RuntimeError("cannot drop")
            gw.drop_ticket = boom
            with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")):
                gw._open_for_game_inner(False)
        self.assertIn("the window was not opened (failed)", gw.status()["last"])
        self.assertIn("window: the terminal's ticket could not be dropped", gw.log.lines)


class Race(GameCase):
    """The service's opener against `open` from the command line, on one profile (T037's probe):
    exactly one window, whichever comes first, and the service never owns or closes one `open`
    started. The service runs in this process with the stand-in launcher; `open` is a real command
    with test_open.py's `.cmd` stand-in browser. No real browser, nothing shown."""

    def setUp(self):
        super().setUp()
        self.cli_fake = to.FakeBrowser(self.inst.dir)
        self.addCleanup(self.cli_fake.release)
        self.cli_fake.behave(lockfile=True, page=True, linger=60)

    def write_config(self, retry_ms=500):
        self.inst.data.mkdir(parents=True, exist_ok=True)
        service.write_json(self.inst.data / "config.json", {
            "port": self.inst.port, "retry_ms": retry_ms, "process_check_seconds": 2.0, "poll_seconds": 0.25,
            "window": {"profile": str(self.profile)}})

    def open_cmd(self):
        return [sys.executable, str(h.SCRIPT), "open", "--data", str(self.inst.data), "--log", str(self.inst.log),
                "--process", "nosuchgame_%d.exe" % os.getpid(), "--port", str(self.inst.port),
                "--browser", str(self.cli_fake.program), "--main"]

    def both(self, offset):
        """`open` started now; the game "appears" `offset` seconds later (negative: before)."""
        svc, probe = self.service(with_game="always", close=0.03, displays=1, retry_ms=500, check=0.2)
        self.write_config()
        if offset < 0:
            probe.on = True
            time.sleep(-offset)
        p = subprocess.Popen(self.open_cmd(), cwd=str(h.REPO), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, encoding="utf-8", errors="replace", env=to.open_env())
        if offset >= 0:
            time.sleep(offset)
            probe.on = True
        try:
            out = p.communicate(timeout=90)[0]
        finally:
            h.end_popen(p)
        self.assertEqual(p.returncode, 0, out)
        # Let the service's opener finish its decision too.
        self.assertTrue(h.wait_until(lambda: svc.game_running and not self.win(svc)["opening"]
                                     and self.win(svc)["last"] != "nothing yet", 30), self.win(svc))
        time.sleep(1.0)
        by_service, by_cli = len(self.fake.launched), len(self.cli_fake.calls())
        st = self.win(svc)
        self.assertEqual(by_service + by_cli, 1, "exactly one window: %s / %s" % (st, out))
        if by_cli:
            self.assertIsNone(st["own"], "a window `open` started is not the service's")
            self.assertIn("already open", st["last"])
            # The game ends: the service must schedule no close and ask nothing to close.
            probe.on = False
            self.assertTrue(h.wait_until(lambda: not svc.game_running, 10))
            time.sleep(3.5)                                  # the close delay is 1.8 s
            self.assertIsNone(self.win(svc)["close_due"])
            self.assertNotIn("asked the window", self.log())
            self.assertEqual(len(self.cli_fake.calls()), 1)
        else:
            self.assertIsNotNone(st["own"])
            self.assertIn("already open", out)
        return by_service, by_cli

    def test_open_0_before_the_game(self):
        self.both(0.6)

    def test_open_1_just_before(self):
        self.both(0.3)

    def test_open_2_same_moment(self):
        self.both(0.0)

    def test_open_3_just_after(self):
        self.both(-0.15)

    def test_open_4_after(self):
        self.both(-0.3)

    def test_open_first_then_the_game_then_the_end(self):
        """A window opened with `open` (the shortcut) before the game: never the service's to close."""
        svc, probe = self.service(with_game="always", close=0.02, displays=1, retry_ms=500, check=0.2)
        self.write_config()
        r = subprocess.run(self.open_cmd(), cwd=str(h.REPO), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=90, env=to.open_env())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.cli_fake.wait_calls(1)), 1)
        self.assertTrue(h.wait_until(lambda: (h.status(self.inst.port) or {}).get("pages") == 1, 10))
        probe.on = True
        self.assertTrue(h.wait_until(lambda: "already open" in self.win(svc)["last"], 20), self.win(svc))
        self.assertIsNone(self.win(svc)["own"])
        probe.on = False
        self.assertTrue(h.wait_until(lambda: not svc.game_running, 10))
        time.sleep(3.0)
        self.assertIsNone(self.win(svc)["close_due"])
        self.assertEqual(self.fake.launched, [])
        self.assertNotIn("asked the window", self.log())


# ---------------------------------------------------------------------------- no processes

class Log:
    def __init__(self):
        self.lines = []

    def info(self, fmt, *a):
        self.lines.append(fmt % a)

    exception = info


class Mono:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Pieces(unittest.TestCase):
    def test_the_record_must_match_id_creation_time_and_name(self):
        rec = {"pid": 10, "created": 1000.0, "name": "msedge.exe"}
        self.assertIsNotNone(window._same_process(rec, [(10, "MSEDGE.EXE", 1000.0004)]))
        self.assertIsNone(window._same_process(rec, [(10, "msedge.exe", 1000.002)]), "created at another time")
        self.assertIsNone(window._same_process(rec, [(10, "chrome.exe", 1000.0)]), "another program")
        self.assertIsNone(window._same_process(rec, [(11, "msedge.exe", 1000.0)]), "gone")
        self.assertIsNone(window._same_process(rec, [(10, "msedge.exe", None)]))
        self.assertIsNone(window._same_process(dict(rec, created=None), [(10, "msedge.exe", 1000.0)]))

    def test_close_windows_never_touches_this_process_or_the_system(self):
        for pid in (0, 4, os.getpid(), True, None, "12"):
            self.assertEqual(winutil.close_windows(pid), 0, pid)

    @unittest.skipUnless(winutil.IS_WINDOWS, "window messages are Windows")
    def test_nothing_is_posted_to_this_process_even_when_every_window_seems_its_own(self):
        with mock.patch.object(winutil, "_window_pid", side_effect=lambda hwnd: os.getpid()),                 mock.patch.object(winutil._user32, "PostMessageW", return_value=1) as post:
            for pid in (os.getpid(), 0, 4):
                self.assertEqual(winutil.close_windows(pid), 0, pid)
        self.assertEqual(post.call_count, 0)

    def test_the_close_is_scheduled_dropped_and_woken_for(self):
        mono = Mono()
        s = ts.settings()
        s["window"] = dict(config.DEFAULTS["window"], with_game="off", close_after_game_minutes=2.0)
        gw = window.GameWindow(s, live=True, port=lambda: 1, pages=lambda: 0, log=Log(), mono=mono)
        self.assertIsNone(gw.next_due())
        gw._own = {"pid": 123456789, "created": 1.0, "name": "msedge.exe", "opened": time.time(), "label": "Edge"}
        gw.game_started()
        gw.game_ended()
        self.assertEqual(gw.next_due(), 100.0 + 120.0)
        self.assertIsNotNone(gw.status()["close_due"])
        mono.t = 150.0
        gw.game_started()
        self.assertIsNone(gw.next_due(), "the game came back: no close")
        gw.game_ended()
        self.assertEqual(gw.next_due(), 150.0 + 120.0)
        mono.t = 300.0
        gw.tick()                                   # pid 123456789 is no process: forgotten, nothing sent
        self.assertIsNone(gw._own)
        self.assertIn("nothing to close", gw.status()["last"])

    def test_settings_of_the_window(self):
        with lib.TempDir() as d:
            (d / "config.json").write_text(json.dumps({"window": {
                "browser": "x.exe", "with_game": "sometimes", "close_after_game_minutes": 241}}), encoding="utf-8")
            s, notes = config.load_settings(d)
            self.assertEqual(s["window"]["with_game"], "off")
            self.assertEqual(s["window"]["close_after_game_minutes"], 5.0)
            self.assertEqual(s["window"]["browser"], "x.exe", "a bad key keeps the rest of the block")
            self.assertEqual(len(notes), 2, notes)
            self.assertIn("'off', 'side', 'always'", notes[0])
            for ok in ("off", "side", "always"):
                (d / "config.json").write_text(json.dumps({"window": {"with_game": ok, "close_after_game_minutes": 0,
                                                                      "browser": "nowhere.exe"}}), encoding="utf-8")
                s, notes = config.load_settings(d)
                self.assertEqual((s["window"]["with_game"], s["window"]["close_after_game_minutes"], notes),
                                 (ok, 0.0, []))
        self.assertEqual(config.DEFAULTS["window"]["with_game"], "off", "hundreds of tests start a stand-in game")
        gw = window.GameWindow({"window": {"with_game": "bogus", "browser": "nowhere.exe"}}, live=True, port=None,
                               pages=None, log=Log())
        self.assertEqual(gw.with_game, "off")

    def test_a_misspelled_key_inside_a_block_is_said(self):
        """T037 finding 5: {"window": {"with_gmae": "side"}} left the window off without a word
        (one misspelled at the top level gets a note)."""
        with lib.TempDir() as d:
            (d / "config.json").write_text(json.dumps({"window": {"with_gmae": "side", "browser": "x.exe"},
                                                       "terminal": {"enabeld": True}}), encoding="utf-8")
            s, notes = config.load_settings(d)
            self.assertEqual(s["window"]["with_game"], "off")
            self.assertEqual(s["window"]["browser"], "x.exe")
            self.assertEqual(notes, ["unknown setting 'window.with_gmae' ignored",
                                     "unknown setting 'terminal.enabeld' ignored"])
            (d / "config.json").write_text(json.dumps({"window": {"_comment": "kept quiet", "browser": "x.exe"}}),
                                           encoding="utf-8")
            self.assertEqual(config.load_settings(d)[1], [], "a key starting with _ is a comment")


# ---------------------------------------------------------------------------- mocked: nothing reaches Windows

REC = {"pid": 424242, "created": 50.0, "name": "msedge.exe", "opened": 0.0, "label": "Edge"}
NO_PROFILE = str(Path(tempfile.gettempdir()) / "scdash-t041-no-such-profile")


def game_window(mono, side=False, orientation=None, **win):
    """A GameWindow with no service: "always" (or "side"), a browser that does not exist, a profile
    folder that is never made; the tests mock what reaches Windows. `orientation` (T059) is the
    function giving the Layout setting, passed only when given (None: the constructor's default)."""
    s = {"window": dict({"with_game": "side" if side else "always", "browser": "t041-no-such-browser.exe",
                         "profile": NO_PROFILE, "close_after_game_minutes": 1.0}, **win),
         "retry_ms": 500, "game_process": "StarCitizen.exe"}
    extra = {"orientation": orientation} if orientation is not None else {}
    return window.GameWindow(s, live=True, port=lambda: 1, pages=lambda: 0, log=Log(), mono=mono, **extra)


class Ended:
    """What a launcher returns for a process that has already ended."""
    pid = 999999

    def poll(self):
        return 0


def windows_seen(windows):
    """EnumWindows replaced: `windows` is {hwnd: pid}; every one visible; PostMessageW recorded."""
    def fake_enum(callback, _lparam):
        for hwnd in windows:
            callback(hwnd, 0)
        return 1
    return (mock.patch.object(winutil._user32, "EnumWindows", side_effect=fake_enum),
            mock.patch.object(winutil, "_window_pid", side_effect=lambda hwnd: windows.get(hwnd, 0)),
            mock.patch.object(winutil._user32, "IsWindowVisible", return_value=1),
            mock.patch.object(winutil._user32, "PostMessageW", return_value=1))


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class Uncaught(unittest.TestCase):
    """T037's tests for four of T007's uncaught mutations, which T007 had called impossible or
    equivalent: W42, U07, W40, U04."""

    def test_U07_verify_false_posts_nothing(self):
        a, b, c, post = windows_seen({1001: 424242, 1002: 777})
        with a, b, c, post as posted:
            self.assertEqual(winutil.close_windows(424242, verify=lambda: False), 0)
            self.assertEqual(posted.call_count, 0)
            self.assertEqual(winutil.close_windows(424242, verify=lambda: True), 1)
            self.assertEqual([call.args[0] for call in posted.call_args_list], [1001])
            self.assertEqual(posted.call_args_list[0].args[1], 0x0010)

    def test_W42_the_id_reused_between_the_first_look_and_the_post(self):
        gw = game_window(Mono())
        gw._own = dict(REC)
        tables = [[(424242, "msedge.exe", 50.0)],              # _close's first look: the recorded process
                  [(424242, "msedge.exe", 99.0)]]              # the look just before posting: another process now
        a, b, c, post = windows_seen({1001: 424242})
        with a, b, c, post as posted, mock.patch.object(winutil, "process_table", side_effect=lambda: tables.pop(0)):
            gw._close(dict(REC))
        self.assertEqual(posted.call_count, 0, "WM_CLOSE went to a process that took the id")

    def test_W40_no_close_while_the_game_runs(self):
        mono = Mono()
        gw = game_window(mono)
        gw._own = dict(REC)
        gw._game = True
        gw._close_due = mono.t - 1                             # due, though the game runs (the second layer)
        with mock.patch.object(winutil, "process_table", return_value=[(424242, "msedge.exe", 50.0)]), \
                mock.patch.object(winutil, "close_windows", return_value=1) as close:
            gw.tick()
        self.assertEqual(close.call_count, 0)

    def test_U04_the_windows_start_is_the_system_process(self):
        self.assertEqual(winutil.boot_time([(0, "", 5.0), (4, "System", 7.0), (99, "x.exe", 9.0)]), 7.0)
        self.assertIsNone(winutil.boot_time([(0, "", 5.0), (99, "x.exe", 9.0)]))


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class NotCovered(unittest.TestCase):
    """T037: three things no test covered (mutations N16, N25, N49)."""

    def test_the_games_process_is_never_asked_to_close(self):
        gw = game_window(Mono())
        rec = dict(REC, name="StarCitizen.exe")
        gw._own = dict(rec)
        with mock.patch.object(winutil, "process_table", return_value=[(424242, "StarCitizen.exe", 50.0)]), \
                mock.patch.object(winutil, "close_windows", return_value=1) as close:
            gw._close(rec)
        self.assertEqual(close.call_count, 0)
        self.assertIsNone(gw._own)

    def test_ids_0_and_4_are_refused_before_any_window_is_looked_at(self):
        with mock.patch.object(winutil._user32, "EnumWindows", return_value=1) as enum:
            for pid in (0, 4):
                self.assertEqual(winutil.close_windows(pid), 0)
            self.assertEqual(enum.call_count, 0)

    def test_the_game_ends_while_the_opener_decides(self):
        mono = Mono()
        gw = game_window(mono)
        gw.monitors = lambda: []
        gw._game = True

        def opened(*a, **k):
            gw._game = False                                   # the game went while the opener was deciding
            gw._gone_at = mono.t
            return {"outcome": "opened", "owned": True, "pid": 424242, "created": 50.0, "name": "msedge.exe",
                    "pages": 0, "text": ""}
        with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "open_window", side_effect=opened):
            gw._open_for_game_inner(False)
        self.assertEqual(gw.next_due(), 100.0 + 60.0, "the close counts from when the game went")


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class Findings(unittest.TestCase):
    """T037's findings 1 to 4 and its note 10, each with a test that fails without its fix."""

    def test_side_takes_only_a_display_of_the_side_monitors_size(self):
        """Finding 1: "side" took any second display, so with the side monitor as Windows' main
        display, the window went full screen on the game's screen."""
        gw = game_window(Mono(), side=True)
        refused = {
            "the side monitor as the main display": [mon(0, 0, 1920, 1080, primary=True), mon(1920, 0, 3840, 2160)],
            "a second display of another size": [mon(0, 0, 3840, 2160, primary=True), mon(3840, 0, 2560, 1440)],
            "one display": [mon(0, 0, 3840, 2160, primary=True)],
            "one display of the side monitor's size": [mon(0, 0, 1920, 1080, primary=True)],
        }
        for why, mons in refused.items():
            gw.monitors = lambda mons=mons: mons
            with self.assertRaises(window.Refused, msg=why):
                gw._where_for_game()
        taken = {
            "a third display, turned": ([mon(0, 0, 3840, 2160, primary=True), mon(3840, 0, 2560, 1440),
                                         mon(-1080, 0, 1080, 1920)], (1080, 1920)),
            "two of the side monitor's size": ([mon(0, 0, 1920, 1080, primary=True), mon(1920, 0, 1920, 1080)],
                                               (1920, 1080)),
        }
        for why, (mons, size) in taken.items():
            gw.monitors = lambda mons=mons: mons
            place = gw._where_for_game()
            self.assertEqual((place["where"], place["display"]), ("side", size), why)
        # Through the opener: nothing is started, one line.
        gw.monitors = lambda: refused["the side monitor as the main display"]
        with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "open_window") as ow:
            gw._open_for_game_inner(False)
        ow.assert_not_called()
        self.assertEqual(len(gw.log.lines), 1, gw.log.lines)
        self.assertIn("no display besides the main one has the side monitor's size", gw.log.lines[0])
        self.assertIn("found 3840x2160", gw.log.lines[0])
        # `open` by hand still takes the second display: the user chose to open it.
        self.assertEqual(window.placement(refused["the side monitor as the main display"])["display"], (3840, 2160))

    def test_the_displays_are_read_again_at_the_launch(self):
        """Finding 2: the displays were read once, before the opener's waits (up to a minute), and
        the launch used that placement whatever the displays were by then."""
        url = "http://127.0.0.1:1/"
        with lib.TempDir() as d:
            gw = game_window(Mono(), side=True, profile=str(d / "profile"))
            launched = []
            gw.launcher = lambda cmd: launched.append(cmd) or Ended()
            looks = []

            def displays(*seq):
                looks[:] = list(seq)
                gw.monitors = lambda: looks.pop(0) if len(looks) > 1 else looks[0]
            # The side monitor unplugged between the first look and the launch: nothing opens.
            displays(DISPLAYS[2], DISPLAYS[1])
            with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")):
                gw._open_for_game_inner(False)
            self.assertEqual(launched, [])
            self.assertIn("the window was not opened (refused)", gw.status()["last"])
            self.assertIn("one display", gw.status()["last"])
            # The side monitor moved to the left of the main one: the launch goes where it is now.
            left = [mon(0, 0, 3840, 2160, primary=True), mon(-1920, 0, 1920, 1080)]
            displays(DISPLAYS[2], left)
            with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")):
                gw._open_for_game_inner(False)
            profile = window.profile_dir(str(d / "profile"))
            self.assertEqual(launched, [window.command(Path("C:/b/msedge.exe"), profile, url, window.placement(left))])
        # In open_window itself: the function is called after the reconnect wait, under the lock.
        with lib.TempDir() as d:
            (d / "profile").mkdir()
            window.lock_file(d / "profile").write_bytes(b"")
            clock = to.FakeClock()
            called = []

            def place():
                called.append(clock.t)
                raise window.Refused("no display for it now")
            res = window.open_window(Path("C:/b/msedge.exe"), d / "profile", url, lambda: 0, 500, place,
                                     launcher=lambda cmd: self.fail("nothing is started"), clock=clock,
                                     sleep=clock.sleep)
            self.assertEqual((res["outcome"], res["text"]), ("refused", "no display for it now"))
            self.assertEqual(len(called), 1)
            self.assertGreaterEqual(called[0], window.reconnect_wait(500), "after the wait for a page")

    def test_a_window_opened_inside_the_look_after_a_close_is_kept(self):
        """Finding 3: WM_CLOSE to window A; the game came back and the service opened B within the
        15 s; the look meant for A was made on B: B forgotten, never closed, the line wrong."""
        mono = Mono()
        gw = game_window(mono)
        a, b = dict(REC), dict(REC, pid=434343, created=60.0)
        gw._own = dict(a)
        with mock.patch.object(winutil, "process_table", return_value=[(a["pid"], "msedge.exe", 50.0)]), \
                mock.patch.object(winutil, "close_windows", return_value=1):
            gw._close(dict(a))
        gw._own = dict(b)                                      # what the opener records for the new window
        mono.t += gw.CLOSE_CHECK_SECONDS + 1
        with mock.patch.object(winutil, "process_table", return_value=[(b["pid"], "msedge.exe", 60.0)]):
            gw.tick()
        self.assertEqual(gw._own, b, "the new window is still the service's")
        self.assertIn("(Edge, pid %d) has closed" % a["pid"], gw._last)
        gw.game_ended()
        self.assertEqual(gw.next_due(), mono.t + 60.0, "the new window's close is set")

    def test_status_never_shows_the_profile_folder(self):
        """Finding 4: a refused `window.profile` under the user's profile folder put that folder
        (with the Windows user name) in `/api/status`."""
        home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        chrome = str(Path(home) / "AppData" / "Local" / "Google" / "Chrome" / "User Data")
        gw = game_window(Mono(), profile=chrome)
        gw.monitors = lambda: []
        with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "open_window") as ow:
            gw._open_for_game_inner(False)
        ow.assert_not_called()
        self.assertIn(home.lower(), gw.log.lines[-1].lower(), "the log keeps the full words")
        last = gw.status()["last"]
        for spelling in (home, home.replace("\\", "\\\\"), home.replace("\\", "/")):
            self.assertNotIn(spelling.lower(), last.lower())
        self.assertIn("%USERPROFILE%", last)
        self.assertIn("everyday profile", last)

    def test_hide_home(self):
        with mock.patch.dict(os.environ, {"USERPROFILE": r"D:\Homes\ann"}):
            self.assertEqual(window.hide_home(r"at D:\Homes\ann\x and 'd:\\homes\\ANN\\y' and D:/Homes/ann."),
                             r"at %USERPROFILE%\x and '%USERPROFILE%\\y' and %USERPROFILE%.")
            self.assertEqual(window.hide_home(r"D:\Homes\anna\x"), r"D:\Homes\anna\x", "only the whole folder name")
            self.assertEqual(window.hide_home(""), "")

    def test_the_game_ending_just_after_the_opener_decided_sets_the_close(self):
        """T037 note 10: "an opener is running" was the thread being alive, so the game ending
        after the opener's last step, while its thread was still ending, set no close; and an
        opener's early way out (no browser found) never set one."""
        mono = Mono()
        gw = game_window(mono)
        gw.monitors = lambda: []
        gw._game = True
        gw._opening = True                                     # as game_started() sets it
        alive = threading.Event()
        t = threading.Thread(target=alive.wait, args=(10,), daemon=True)
        t.start()
        self.addCleanup(alive.set)
        gw._thread = t                                         # the opener's thread, still ending
        opened = {"outcome": "opened", "owned": True, "pid": 424242, "created": 50.0, "name": "msedge.exe",
                  "pages": 0, "text": ""}
        with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "open_window", return_value=opened):
            gw._open_for_game_inner(False)
        self.assertTrue(t.is_alive())
        gw.game_ended()
        self.assertEqual(gw.next_due(), mono.t + 60.0)
        # An early way out: the game ends while the opener looks for the browser.
        gw2 = game_window(mono)
        gw2.monitors = lambda: []
        gw2._own = dict(REC)
        gw2._game = True
        gw2._opening = True

        def no_browser(name):
            gw2.game_ended()                                   # the opener is deciding: it leaves the close to it
            return None
        with mock.patch.object(window, "find_browser", side_effect=no_browser):
            gw2._open_for_game(False)
        self.assertFalse(gw2._opening)
        self.assertEqual(gw2.next_due(), mono.t + 60.0)


# ---------------------------------------------------------------------------- stage L1, no processes

def launcher_window(mono, own=True, opens=False, **win):
    """A GameWindow with close_with_launcher on, "off" for the game (its return opens nothing) or,
    with `opens`, game_window's own "always" with a browser that does not exist, a window of its own
    (REC) unless `own` is False, the launcher's windows counted as one, and `_close` recorded:
    (the list of (pid, why) it was asked, the GameWindow)."""
    win = dict({"close_with_launcher": True}, **win)
    gw = game_window(mono, **win) if opens else game_window(mono, **dict({"with_game": "off"}, **win))
    gw.launcher_windows = lambda pids: 1
    if own:
        gw._own = dict(REC)
    asked = []
    gw._close = lambda rec, why="game", in_use=False: asked.append((rec["pid"], why))
    return asked, gw


def notes(gw):
    return gw.log.lines


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class LauncherExit(unittest.TestCase):
    """Stage L1 (design/modes/MODES.md §3) in `GameWindow` alone: the launcher's exit, what it does
    with the game running or not, the hold, a pending close, an opener deciding, the setting off.
    Nothing reaches Windows: `_close` is recorded."""

    def setUp(self):
        self.mono = Mono()

    def gone(self, gw, looks=2, step=10.0):
        """Looks that find no launcher, `step` seconds apart (process_check_seconds' default)."""
        for _ in range(looks):
            self.mono.t += step
            gw.launcher_seen(())

    def exited_lines(self, gw):
        return [x for x in notes(gw) if x.startswith("window: the RSI Launcher has exited: ")]

    def test_2_one_look_without_it_then_back_does_nothing(self):
        asked, gw = launcher_window(self.mono)
        gw.launcher_seen((11,))
        for _ in range(3):
            self.gone(gw, 1)                                      # one look without it, 10 s on (a 3.4 s restart) ...
            self.mono.t += 10
            gw.launcher_seen((12, 13))                            # ... and it is back: the count starts again
            gw.tick()
        self.assertEqual((asked, gw.next_due(), self.exited_lines(gw)), ([], None, []))
        self.assertEqual(gw.status()["launcher"], {"seen": True, "running": True, "exited": None})
        self.gone(gw)
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")], "two looks in a row without it are its exit")

    def test_3_never_seen_does_nothing(self):
        """A service started after the launcher closed, or one that never saw it."""
        asked, gw = launcher_window(self.mono)
        self.gone(gw, 6)
        gw.tick()
        self.assertEqual((asked, gw.next_due(), notes(gw)), ([], None, []))
        self.assertEqual(gw.status()["launcher"], {"seen": False, "running": False, "exited": None})

    def test_4_gone_while_the_game_runs_closes_at_the_games_exit(self):
        for delay in (1.0, 0):                                    # 0: never after the game, but the launcher closes it
            asked, gw = launcher_window(self.mono, close_after_game_minutes=delay)
            gw.launcher_seen((11,))
            gw.game_started()
            self.gone(gw)
            self.assertEqual(len(self.exited_lines(gw)), 1)
            self.assertIn("the game still runs, so the window it opened (Edge, pid %d) is asked to close as soon as "
                          "the game exits" % REC["pid"], notes(gw)[-1])
            self.mono.t += 300
            gw.tick()
            self.assertEqual((asked, gw.next_due()), ([], None), "nothing while the game runs")
            gw.game_ended()
            self.assertEqual(gw.next_due(), self.mono.t, "at once, not after the delay")
            gw.tick()
            self.assertEqual(asked, [(REC["pid"], "launcher")], delay)
            self.assertIn("the game is not running, and the RSI Launcher has exited: the window it opened", notes(gw)[-1])

    def test_4b_the_game_back_first_keeps_the_window(self):
        asked, gw = launcher_window(self.mono)
        gw.launcher_seen((11,))
        gw.game_started()
        self.gone(gw)
        gw.game_ended()
        gw.game_started()                                         # back before the close was made
        gw.tick()
        self.assertEqual((asked, gw.next_due()), ([], None))
        gw.game_ended()                                           # the launcher's close is used up: the delay again
        self.assertEqual(gw.next_due(), self.mono.t + 60.0)

    def test_4c_the_launcher_running_again_during_the_game_cancels_it(self):
        asked, gw = launcher_window(self.mono)
        gw.launcher_seen((11,))
        gw.game_started()
        self.gone(gw)
        gw.launcher_seen((12,))
        self.assertIn("the RSI Launcher is running again", notes(gw)[-1])
        gw.game_ended()
        self.assertEqual(gw.next_due(), self.mono.t + 60.0, "the game's own delay")

    def test_4d_no_window_of_its_own_while_the_game_runs_leaves_nothing_behind(self):
        asked, gw = launcher_window(self.mono, own=False)
        gw.launcher_seen((11,))
        gw.game_started()
        self.gone(gw)
        self.assertIn("no window of its own open, so nothing is closed", notes(gw)[-1])
        gw._own = dict(REC)                                       # a window that is its own later on
        gw.game_ended()
        self.assertEqual(gw.next_due(), self.mono.t + 60.0, "not at once")

    def test_4e_the_game_back_while_an_opener_decides_drops_it(self):
        asked, gw = launcher_window(self.mono)
        gw._opening = True                                        # the game came and went; an opener decides
        gw.launcher_seen((11,))
        self.gone(gw)
        gw.game_started()                                         # the game back before the opener is done
        with gw._lk:
            gw._opening = False                                   # the opener's own last step, with the game running
        gw.game_ended()
        self.assertEqual(gw.next_due(), self.mono.t + 60.0, "the game's own delay: that exit was not this one")

    def test_4f_an_exit_that_closes_nothing_leaves_nothing_behind(self):
        """However the exit's close comes to nothing (no window of its own after the opener, or the
        game's exit with none), a later look that finds the launcher says nothing about it."""
        def refused_opener(gw):                                   # the opener's early way out: no browser
            with mock.patch.object(window, "find_browser", return_value=None):
                gw._open_for_game(False)

        def already_open(gw):                                     # the opener's last step: not its own
            with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                    mock.patch.object(window, "open_window", return_value={"outcome": "already_open", "pages": 1}):
                gw._open_for_game_inner(False)
        for game, opener in ((True, refused_opener), (False, refused_opener), (False, already_open)):
            asked, gw = launcher_window(self.mono, own=False, opens=True)
            gw.monitors = lambda: []
            gw._game, gw._opening = game, True
            gw.launcher_seen((11,))
            self.gone(gw)
            opener(gw)
            if game:
                gw.game_ended()
            gw.launcher_seen((12,))
            self.assertFalse([x for x in notes(gw) if "running again" in x], (game, opener.__name__))
            self.assertEqual((asked, gw.next_due()), ([], None), (game, opener.__name__))

    def test_5_a_busy_terminal_does_not_hold_the_close(self):
        """T447 (the user's decision of 2026-12-07, "Close with the launcher"; until then the exit's
        close waited, like any close, while the terminal was in use): the window is asked to close on
        the turn that takes the exit, the terminal in use or not, and nothing is held."""
        asked, gw = launcher_window(self.mono)
        gw.hold = lambda: True
        gw.launcher_seen((11,))
        self.gone(gw)
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")])
        self.assertFalse(gw.status()["held"])
        self.assertEqual(gw.next_due(), None)
        self.assertEqual([x for x in notes(gw) if "the terminal is in use" in x], [], "no hold, no note of one")

    def test_5b_the_launcher_back_drops_its_exits_close_and_the_games_own_close_keeps_the_hold(self):
        """Review T170 F1 (its probe P1): the exit's close, not made yet, is dropped when the launcher
        runs again, as the wait for the game's exit is (decision 2); the game's own close, from when
        the game exited, comes back, and a busy terminal holds it as before (T447 drops the hold for
        the launcher's close alone): made on the first look that finds the terminal free."""
        asked, gw = launcher_window(self.mono)
        busy = [True]
        gw.hold = lambda: busy[0]
        gw.launcher_seen((11,))
        gw.game_started()
        gw.game_ended()
        gone_at = self.mono.t
        self.gone(gw)                                             # the exit is taken: its close is due now ...
        gw.launcher_seen((12,))                                   # ... and the launcher is back before the turn
        self.assertIn("the RSI Launcher is running again: the close its exit set is dropped",
                      [x for x in notes(gw) if "running again" in x][-1])
        self.assertEqual(gw.next_due(), gone_at + 60.0, "the game's own close, from the game's exit")
        self.mono.t = gone_at + 59
        gw.tick()
        self.assertEqual(asked, [], "the launcher's close is gone")
        self.mono.t = gone_at + 60
        gw.tick()
        self.assertEqual(asked, [], "the game's close, held while the terminal is in use")
        self.assertTrue(gw.status()["held"])
        self.assertIn("the game has exited, but the terminal is in use: the window stays open", notes(gw)[-1])
        busy[0] = False
        self.mono.t += gw.HOLD_SECONDS
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "game")])

    def test_3b_fast_looks_still_ride_through_a_restart(self):
        """Review T170 F3: with process_check_seconds at 2, two looks fit inside the 3.4 s restart
        seen on 2026-12-02; the exit also needs 5 s between the first look without the launcher and
        the last (T191; it was 10 s since a look last found it)."""
        asked, gw = launcher_window(self.mono)
        gw.launcher_seen((11,))
        self.gone(gw, 2, step=2.0)                                # two looks 2 s apart without it: a restart, not an exit
        self.mono.t += 2.0
        gw.launcher_seen((12,))                                   # back after the restart
        self.gone(gw, 3, step=2.0)                                # three looks without it, the last 4 s after the first
        gw.tick()
        self.assertEqual((asked, self.exited_lines(gw)), ([], []))
        self.gone(gw, 1, step=2.0)                                # 6 s after the first: its exit
        self.assertEqual(len(self.exited_lines(gw)), 1)
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")])

    def test_4g_an_exit_in_the_game_then_its_end_while_an_opener_decides(self):
        """Review T170 F2 (its probe P2, mutant X1): the launcher exits while the game runs, the game
        ends while the opener still decides, and the opener ends with a window of its own: the close
        is due at once."""
        asked, gw = launcher_window(self.mono, own=False, opens=True)
        gw.monitors = lambda: []
        gw._game, gw._opening = True, True
        gw.launcher_seen((11,))
        self.gone(gw)
        gw.game_ended()                                           # the opener still decides

        def opened(*a, **k):
            return {"outcome": "opened", "owned": True, "pid": REC["pid"], "created": 50.0, "name": "msedge.exe",
                    "pages": 0, "text": "", "ticket": False}
        with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "open_window", side_effect=opened):
            gw._open_for_game(False)
        self.assertEqual(gw.next_due(), self.mono.t, "at once")
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")])

    def test_6_a_pending_game_exit_close_is_replaced_by_the_launchers(self):
        asked, gw = launcher_window(self.mono)
        gw.launcher_seen((11,))
        gw.game_started()
        gw.game_ended()
        self.assertEqual(gw.next_due(), self.mono.t + 60.0)
        self.mono.t += 5
        self.gone(gw)
        self.assertEqual(gw.next_due(), self.mono.t, "now, in place of the game's")
        self.assertIn("in place of the close set for the game's exit", notes(gw)[-1])
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")])
        self.gone(gw, 4)
        self.mono.t += 120
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")], "one close: the game's is not left behind")
        self.assertEqual(len(self.exited_lines(gw)), 1)

    def test_an_opener_still_deciding_sets_the_close_when_it_is_done(self):
        asked, gw = launcher_window(self.mono, own=False, opens=True)
        gw.monitors = lambda: []
        gw._opening = True                                        # the game came and went; the opener decides
        gw.launcher_seen((11,))
        self.gone(gw)
        self.assertIsNone(gw.next_due())
        self.assertIn("once the opener is done", notes(gw)[-1])

        def opened(*a, **k):
            return {"outcome": "opened", "owned": True, "pid": REC["pid"], "created": 50.0, "name": "msedge.exe",
                    "pages": 0, "text": "", "ticket": False}
        with mock.patch.object(window, "find_browser", return_value=Path("C:/b/msedge.exe")), \
                mock.patch.object(window, "open_window", side_effect=opened):
            gw._open_for_game(False)
        self.assertEqual(gw.next_due(), self.mono.t, "at once, not after the delay")
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")])

    def test_the_close_says_why(self):
        """The real `_close`, nothing reaching Windows: one WM_CLOSE, and the note names the launcher."""
        gw = game_window(self.mono, with_game="off", close_with_launcher=True)
        gw.launcher_windows = lambda pids: 1
        gw._own = dict(REC)
        gw.launcher_seen((11,))
        self.gone(gw)
        a, b, c, post = windows_seen({1001: REC["pid"]})
        with a, b, c, post as posted, \
                mock.patch.object(winutil, "process_table", return_value=[(REC["pid"], "msedge.exe", 50.0)]):
            gw.tick()
            self.assertEqual(posted.call_count, 1)
            self.assertIn("to close: WM_CLOSE to 1 window, after the RSI Launcher exited", gw.status()["last"])
            self.gone(gw, 3)
            gw.tick()
            self.assertEqual(posted.call_count, 1)

    def test_10_off_does_nothing(self):
        for value in (False, None, "true", 1):
            asked, gw = launcher_window(self.mono, close_with_launcher=value)
            self.assertFalse(gw.with_launcher, value)
            gw.launcher_seen((11,))
            self.gone(gw, 4)
            gw.tick()
            self.assertEqual((asked, gw.next_due(), notes(gw), gw.status()["launcher"]), ([], None, [], None), value)

    def test_10b_a_replay_does_nothing(self):
        asked, gw = launcher_window(self.mono)
        gw.enabled = False
        gw.launcher_seen((11,))
        self.gone(gw)
        gw.tick()
        self.assertEqual((asked, notes(gw), gw.status()["launcher"]), ([], [], None))

    def test_a_launcher_with_no_window_for_a_minute_is_said_once(self):
        """Review T166 finding 8: its processes stay with no window shown (the tray, or one that stays
        after a quit): one line after a minute, once per such stretch."""
        asked, gw = launcher_window(self.mono)
        shown = [1]
        gw.launcher_windows = lambda pids: shown[0]

        def bare_lines():
            return [x for x in notes(gw) if "has shown no window" in x]
        gw.launcher_seen((11, 12, 13))
        shown[0] = 0
        gw.launcher_seen((11, 12, 13))                            # the stretch starts
        for dt in (10, 30, 19):
            self.mono.t += dt
            gw.launcher_seen((11, 12, 13))
        self.assertEqual(bare_lines(), [], "under a minute")
        self.mono.t += 1
        gw.launcher_seen((11, 12, 13))
        self.assertEqual(len(bare_lines()), 1)
        self.assertIn("window: the RSI Launcher has shown no window for 60 s, but 3 processes of its name still run: "
                      "the launcher counts as running", bare_lines()[0])
        for _ in range(10):
            self.mono.t += 10
            gw.launcher_seen((11,))
        self.assertEqual(len(bare_lines()), 1, "once per stretch")
        shown[0] = None                                           # not known: nothing changes
        self.mono.t += 10
        gw.launcher_seen((11,))
        shown[0] = 2                                              # a window again: the stretch ends
        gw.launcher_seen((11,))
        shown[0] = 0
        for _ in range(7):
            self.mono.t += 10
            gw.launcher_seen((11,))
        self.assertEqual(len(bare_lines()), 2)
        self.assertIn("1 process of its name still runs", bare_lines()[1])
        self.assertEqual((asked, gw.next_due(), gw.status()["launcher"]["running"]), ([], None, True))
        gw.launcher_seen(())                                      # gone for a look: the stretch ends
        for _ in range(6):
            self.mono.t += 10
            gw.launcher_seen((11,))
        self.assertEqual(len(bare_lines()), 2, "a new stretch from its return: 50 s so far")
        self.mono.t += 10
        gw.launcher_seen((11,))
        self.assertEqual(len(bare_lines()), 3, "a new stretch from its return: 60 s")
        shown[0] = 2
        gw.launcher_seen((11,))
        shown[0] = None                                           # never known: no stretch begins
        for _ in range(8):
            self.mono.t += 10
            gw.launcher_seen((11,))
        self.assertEqual(len(bare_lines()), 3)

    def test_a_window_count_that_raises_changes_nothing_else(self):
        asked, gw = launcher_window(self.mono)

        def boom(pids):
            raise OSError("no windows")
        gw.launcher_windows = boom
        gw.launcher_seen((11,))
        self.gone(gw)
        gw.tick()
        self.assertEqual(asked, [(REC["pid"], "launcher")])


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class LauncherInUse(unittest.TestCase):
    """T447 (the user's decision of 2026-12-07, "Close with the launcher": a conversation in the
    terminal can be picked up again with /resume). The finding, T446 [seen]: at 6:21:22 PM that day
    the launcher exited with the terminal in use, and the close was held. Now the close the RSI
    Launcher's exit makes is not held, and its line says when the terminal was in use; the close set
    for the game's exit, the launcher still running, is held as before. `GameWindow` alone, its own
    `_close` and its line; the process table and WM_CLOSE are the test's, nothing reaches Windows."""

    IN_USE = ("window: asked the window it opened (Edge, pid %d) to close: WM_CLOSE to 1 window, after the RSI "
              "Launcher exited, with the terminal in use" % REC["pid"])
    FREE = ("window: asked the window it opened (Edge, pid %d) to close: WM_CLOSE to 1 window, after the RSI "
            "Launcher exited" % REC["pid"])

    def setUp(self):
        self.mono = Mono()
        self.gw = game_window(self.mono, with_game="off", close_with_launcher=True)
        self.gw.launcher_windows = lambda pids: 1
        self.gw.browser_windows = lambda pids: 1              # the looks after a close: the window still shown
        self.gw._own = dict(REC)
        self.busy = [True]
        self.gw.hold = lambda: self.busy[0]
        for p in (mock.patch.object(winutil, "process_table", return_value=[(REC["pid"], "msedge.exe", 50.0)]),
                  mock.patch.object(winutil, "close_windows", return_value=1)):
            m = p.start()
            self.addCleanup(p.stop)
        self.close = m
        self.gw.launcher_seen((11,))

    def gone(self, looks=2, step=10.0):
        for _ in range(looks):
            self.mono.t += step
            self.gw.launcher_seen(())

    def asked(self):
        return [x for x in notes(self.gw) if x.startswith("window: asked the window it opened")]

    def held(self):
        return [x for x in notes(self.gw) if "the window stays open" in x]

    def hold_the_games_close(self):
        """The game comes and goes with the launcher running: its close (1 min) is due, then looked
        at three times more, HOLD_SECONDS apart, each held while the terminal is in use."""
        self.gw.game_started()
        self.gw.game_ended()
        for _ in range(4):
            self.mono.t = self.gw.next_due()
            self.gw.tick()
            self.gw.launcher_seen((11,))                      # the launcher still runs
        self.assertEqual(self.close.call_count, 0)
        self.assertTrue(self.gw.status()["held"])
        self.assertEqual(self.held(),
                         ["window: the game has exited, but the terminal is in use: the window stays open"])

    def test_its_exit_closes_the_window_with_the_terminal_in_use_and_the_line_says_so(self):
        for busy, line in ((True, self.IN_USE), (False, self.FREE)):
            with self.subTest(busy=busy):
                self.setUp()
                self.busy[0] = busy
                self.gone()
                self.gw.tick()
                self.assertEqual(self.close.call_count, 1, "asked on the turn that takes the exit")
                self.assertEqual(self.asked(), [line])
                self.assertEqual(self.held(), [])
                self.assertFalse(self.gw.status()["held"])

    def test_its_exit_while_the_game_runs_closes_at_the_games_exit_with_the_terminal_in_use(self):
        self.gw.game_started()
        self.gone()
        self.mono.t += 300
        self.gw.tick()
        self.assertEqual(self.close.call_count, 0, "nothing while the game runs")
        self.gw.game_ended()
        self.gw.tick()
        self.assertEqual(self.close.call_count, 1, "at once, with the terminal in use")
        self.assertEqual(self.asked(), [self.IN_USE])
        self.assertEqual(self.held(), [])

    def test_a_close_held_for_the_games_exit_is_made_when_the_launcher_exits(self):
        self.hold_the_games_close()
        self.gone()
        self.assertIn("is asked to close now, in place of the close set for the game's exit", notes(self.gw)[-1])
        self.gw.tick()
        self.assertEqual(self.close.call_count, 1, "made with the terminal still in use")
        self.assertEqual(self.asked(), [self.IN_USE])
        self.assertEqual(len(self.held()), 1, "the launcher's close is not held")
        self.assertFalse(self.gw.status()["held"])

    def test_the_games_close_with_the_launcher_running_is_held_and_made_once_the_terminal_is_free(self):
        """The scope of T447: the close for the game's exit keeps the hold (this passes before T447
        too: it guards against dropping the hold for every close)."""
        self.hold_the_games_close()
        self.busy[0] = False
        self.mono.t = self.gw.next_due()
        self.gw.tick()
        self.assertEqual(self.close.call_count, 1, "made on the first look that finds the terminal free")
        self.assertEqual(self.asked(), ["window: asked the window it opened (Edge, pid %d) to close: WM_CLOSE to 1 "
                                        "window, 1 min after the game exited" % REC["pid"]])
        self.assertTrue(self.gw.status()["launcher"]["running"])

    def test_a_busy_check_that_raises_does_not_keep_the_window_and_is_logged_once(self):
        def boom():
            raise RuntimeError("the terminal cannot tell")
        self.gw.hold = boom
        self.gone()
        self.gw.tick()
        self.assertEqual(self.close.call_count, 1)
        self.assertEqual(self.asked(), [self.FREE], "not known: the line says nothing of the terminal")
        faults = [x for x in notes(self.gw) if "busy check failed" in x]
        self.assertEqual(len(faults), 1)
        self.assertNotIn("kept open", faults[0])


class LauncherSettings(unittest.TestCase):
    """Stage L1's two settings, and the service's side of the look: one snapshot gives both."""

    def test_10_a_bad_setting_takes_its_default_with_a_note(self):
        self.assertEqual((config.DEFAULTS["window"]["close_with_launcher"], config.DEFAULTS["window"]["launcher_process"]),
                         (False, "RSI Launcher.exe"))
        with lib.TempDir() as d:
            for bad, name in (("yes", "C:\\Launcher\\RSI Launcher.exe"), (1, "a/b.exe"), (None, ""),
                              ("true", " RSI Launcher.exe"), ([], "x\x00.exe"), ({}, ".."), (0, "RSI Launcher.exe:x")):
                (d / "config.json").write_text(json.dumps({"window": {"close_with_launcher": bad,
                                                                      "launcher_process": name,
                                                                      "browser": "x.exe"}}), encoding="utf-8")
                s, n = config.load_settings(d)
                self.assertEqual((s["window"]["close_with_launcher"], s["window"]["launcher_process"],
                                  s["window"]["browser"]), (False, "RSI Launcher.exe", "x.exe"), bad)
                self.assertEqual(n, ["setting 'window.close_with_launcher' has the wrong type or is out of range; "
                                     "using False",
                                     "setting 'window.launcher_process' has the wrong type or is out of range; "
                                     "using 'RSI Launcher.exe'"], bad)
            for good, name in ((True, "RSI Launcher.exe"), (False, "Other Launcher.exe"), (True, "x" * 64)):
                (d / "config.json").write_text(json.dumps({"window": {"close_with_launcher": good,
                                                                      "launcher_process": name}}), encoding="utf-8")
                s, n = config.load_settings(d)
                self.assertEqual((s["window"]["close_with_launcher"], s["window"]["launcher_process"], n),
                                 (good, name, []))
            (d / "config.json").write_text(json.dumps({"window": {"launcher_process": "x" * 65}}), encoding="utf-8")
            self.assertEqual(config.load_settings(d)[0]["window"]["launcher_process"], "RSI Launcher.exe")

    def test_one_snapshot_gives_the_game_and_the_launcher(self):
        table = [(10, "StarCitizen_Launcher.exe"), (11, "scdashfake-l1-launcher.EXE"), (12, "scdashfake-l1-launcher.exe"),
                 (13, "scdashfake-l1-game.exe"), (14, "Uninstall scdashfake-l1-launcher.exe")]   # T170 X6: never a part
        with mock.patch.object(winutil, "process_list", return_value=table) as plist:
            p = service.ProcessProbe("scdashfake-l1-game.exe", launcher="scdashfake-l1-launcher.exe")
            self.assertTrue(p.running())
            self.assertEqual((p.launcher_pids, plist.call_count), ((11, 12), 1), "one snapshot for both")
            p.look_for_launcher()                                 # T191's look alone: the same match (review T196)
            self.assertEqual((p.launcher_pids, plist.call_count), ((11, 12), 2), "the same ids, one snapshot")
            plist.return_value = table[:1]
            self.assertFalse(p.running())
            self.assertEqual(p.launcher_pids, ())
            p.look_for_launcher()
            self.assertEqual(p.launcher_pids, ())
            plist.side_effect = OSError("no list")
            with self.assertRaises(OSError):
                p.running()
            self.assertIsNone(p.launcher_pids, "a look that failed found nothing, not \"none\"")
            p.launcher_pids = ()
            with self.assertRaises(OSError):
                p.look_for_launcher()
            self.assertIsNone(p.launcher_pids, "nor does a look alone that failed")
            q = service.ProcessProbe("scdashfake-l1-game.exe")
            self.assertIsNone(q.launcher)
            self.assertIsNone(q.launcher_pids)

    @unittest.skipUnless(winutil.IS_WINDOWS, "window enumeration is Windows")
    def test_the_window_count_counts_visible_windows_of_those_processes_only(self):
        a, b, _c, post = windows_seen({1001: 11, 1002: 11, 1003: 12, 1004: 99, 1005: 4, 1006: 0})
        visible = {1001: 1, 1002: 0, 1003: 1, 1004: 1, 1005: 1, 1006: 1}
        with a, b, post as posted, mock.patch.object(winutil._user32, "IsWindowVisible",
                                                     side_effect=lambda hwnd: visible[hwnd]):
            self.assertEqual(winutil.visible_window_count((11, 12)), 2)
            self.assertEqual(winutil.visible_window_count([11]), 1)
            self.assertEqual(winutil.visible_window_count((99, 4, 0)), 1, "never the system's ids")
            self.assertEqual(winutil.visible_window_count(()), 0)
            self.assertEqual(winutil.visible_window_count((True, "11")), 0)
            self.assertEqual(posted.call_count, 0, "it sends nothing")
        with mock.patch.object(winutil._user32, "EnumWindows", return_value=0):
            self.assertIsNone(winutil.visible_window_count((11,)), "not known")

    def test_the_services_first_look_counts(self):
        """Review T170 X4: the look at the start (start_reading) is handed to the window too."""
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.write_log(h.log_bytes())
        s = ts.settings()
        s["window"] = dict(config.DEFAULTS["window"], close_with_launcher=True)
        svc = Service(inst.data, inst.log, s, probe=LauncherProbe(False, (11,)), names=lib.NAMES)
        try:
            with mock.patch.object(svc.gamewin, "launcher_seen") as seen:
                svc.start_reading()
            self.assertEqual([c.args for c in seen.call_args_list], [((11,),)])
        finally:
            svc.close()

    def test_10c_off_the_service_never_looks(self):
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        made = []
        try:
            for value, mode, looked in ((False, "live", False), ("true", "live", False), (True, "replay", False),
                                        (True, "live", True)):
                s = ts.settings()
                s["window"] = dict(config.DEFAULTS["window"], close_with_launcher=value)
                svc = Service(inst.data, inst.log, s, mode=mode, names=lib.NAMES)
                made.append(svc)
                self.assertEqual(svc.launcher_looked, looked, (value, mode))
                self.assertEqual(svc.probe.launcher, service.FENCED_LAUNCHER if looked else None, (value, mode))
                probe = LauncherProbe(False, (11,))
                svc.probe = probe
                with mock.patch.object(svc.gamewin, "launcher_seen") as seen:
                    probe.running()
                    svc._launcher_look()
                self.assertEqual(seen.call_count, 1 if looked else 0, (value, mode))
                self.assertEqual(probe.launcher_pids, None if looked else (11,), "taken once")
                with mock.patch.object(svc.gamewin, "launcher_seen") as seen:
                    svc._launcher_look()                          # the same look is not taken twice
                self.assertEqual(seen.call_count, 0)
        finally:
            for svc in made:
                svc.close()


def l1_turns(svc, until, stop=None):
    """The service's turns, run at the times its own `_next_wait()` gives on its simulated clock
    (`svc.mono`, a Mono; each time rounded to the microsecond, so a due time is reached exactly),
    until the clock reaches `until` (set there, no turn) or `stop()` is true after a turn (True)."""
    mono = svc.mono
    while True:
        at = round(mono.t + svc._next_wait(), 6)
        if at > until:
            mono.t = until
            return False
        mono.t = at
        svc.tick()
        if stop is not None and stop():
            return True


class LauncherTiming(unittest.TestCase):
    """T191 (the user, 7:10 PM on 2026-12-02, after the first real quit: "cut that timeout down in
    half"): through the service, its turns run on a simulated clock at the times its own
    `_next_wait()` gives, the RSI Launcher's exit is taken 5 to 10 s after its last process ended,
    at any process_check_seconds, and an absence shorter than 5 s (a close and restart: 3.4 s was
    seen) is ridden through wherever it falls between the looks. The launcher's processes are
    LauncherProbe's to give; the game is not running. The service owns a window (REC; its close is
    recorded, nothing reaches Windows), and what is timed is that window's close."""

    PHASES = (0.0, 0.01, 1.0, 2.5, 4.99, 5.0, 5.01, 7.5, 9.99)      # where the end falls after a look that found it
    CHECKS = (10.0, 5.0, 2.0, 7.0, 30.0)                            # process_check_seconds: the default first

    def make(self, check):
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.write_log(h.log_bytes())
        s = ts.settings(process_check_seconds=check)
        s["window"] = dict(config.DEFAULTS["window"], close_with_launcher=True)
        probe = LauncherProbe(False, (11,))
        svc = Service(inst.data, inst.log, s, probe=probe, names=lib.NAMES)
        self.addCleanup(svc.close)
        svc.gamewin.launcher_windows = lambda pids: 1
        svc.mono = Mono()
        exits = []                                                # (mono) each close of its window, after the launcher's exit
        svc.gamewin._close = lambda rec, why="game", in_use=False: (exits.append(svc.mono.t) if why == "launcher"
                                                                    else None)
        svc.start_reading()
        svc.gamewin._own = dict(REC)                              # a window of its own: the launcher's exit closes it
        l1_turns(svc, svc.mono.t + 60)                            # a minute with the launcher running
        self.assertTrue(svc.gamewin.status()["launcher"]["running"])
        self.assertTrue(l1_turns(svc, svc.mono.t + 60, lambda: svc.gamewin._l_last_seen == svc.mono.t),
                        "a look that found it")
        return svc, probe, exits

    def ends_at(self, svc, probe, at):
        """The launcher's last process ends at `at` (the turns before it run)."""
        l1_turns(svc, at)
        probe.launcher = ()

    def took(self, svc, exits, since):
        self.assertTrue(l1_turns(svc, since + 60, lambda: exits), "its exit was taken within a minute")
        return round(exits[0] - since, 6)

    def test_the_exit_is_taken_5_to_10_s_after_its_last_process_ended(self):
        for check in self.CHECKS:
            for phase in self.PHASES:
                with self.subTest(check=check, phase=phase):
                    svc, probe, exits = self.make(check)
                    gone_at = svc.mono.t + phase
                    self.ends_at(svc, probe, gone_at)
                    took = self.took(svc, exits, gone_at)
                    self.assertTrue(5.0 <= took <= 10.0, "%g s after it ended" % took)
                    self.assertEqual(len(exits), 1)

    def test_an_absence_under_5_s_is_ridden_through_and_the_next_exit_still_taken_in_time(self):
        for check in self.CHECKS:
            for phase in self.PHASES:
                for gap in (3.4, 4.0, 4.9):
                    with self.subTest(check=check, phase=phase, gap=gap):
                        svc, probe, exits = self.make(check)
                        gone_at = svc.mono.t + phase
                        self.ends_at(svc, probe, gone_at)
                        l1_turns(svc, gone_at + gap)
                        probe.launcher = (12,)                    # the launcher back: a close and restart
                        l1_turns(svc, svc.mono.t + 60)
                        self.assertEqual(exits, [], "ridden through")
                        self.assertTrue(svc.gamewin.status()["launcher"]["running"])
                        gone_at = svc.mono.t + phase
                        self.ends_at(svc, probe, gone_at)         # then it really exits
                        took = self.took(svc, exits, gone_at)
                        self.assertTrue(5.0 <= took <= 10.0, "%g s after it ended" % took)

    def test_the_game_check_keeps_its_cadence_and_looks_alone_come_only_while_it_is_armed(self):
        svc, probe, exits = self.make(10.0)
        looks, alone = probe.looks, probe.alone
        l1_turns(svc, svc.mono.t + 60)
        self.assertEqual(probe.looks - looks, 6, "the game check: every 10 s, as before")
        self.assertEqual(probe.alone - alone, 6, "a look for the launcher alone between each two")
        self.ends_at(svc, probe, svc.mono.t)
        self.took(svc, exits, svc.mono.t)
        looks, alone = probe.looks, probe.alone
        l1_turns(svc, svc.mono.t + 60)
        self.assertEqual((probe.looks - looks, probe.alone - alone), (6, 0), "its exit taken: the game check's looks alone")
        probe.launcher = (13,)                                    # seen again by the game check: armed again
        l1_turns(svc, svc.mono.t + 10)
        self.assertTrue(svc.gamewin.status()["launcher"]["running"])
        alone = probe.alone
        l1_turns(svc, svc.mono.t + 20)
        self.assertGreaterEqual(probe.alone - alone, 2)

    def test_never_seen_or_off_or_a_replay_no_look_alone(self):
        for value, mode in ((True, "live"), (False, "live"), (True, "replay")):
            with self.subTest(close_with_launcher=value, mode=mode):
                inst = h.Instance()
                self.addCleanup(inst.cleanup)
                inst.write_log(h.log_bytes())
                s = ts.settings(process_check_seconds=10.0)
                s["window"] = dict(config.DEFAULTS["window"], close_with_launcher=value)
                probe = LauncherProbe(False, () if value and mode == "live" else (11,))
                svc = Service(inst.data, inst.log, s, mode=mode, probe=probe, names=lib.NAMES)
                self.addCleanup(svc.close)
                svc.mono = Mono()
                svc.start_reading()
                l1_turns(svc, svc.mono.t + 60)
                self.assertEqual(probe.alone, 0, "no look for the launcher alone")
                self.assertIsNone(svc._launcher_due())
                if mode == "live":
                    self.assertEqual(probe.looks, 7, "the game check, every 10 s")

    def test_a_look_alone_that_fails_is_tried_again_5_s_later_not_at_every_turn(self):
        svc, probe, exits = self.make(10.0)
        probe.fail_alone = True
        alone, errors = probe.alone, svc.errors
        l1_turns(svc, svc.mono.t + 60)
        self.assertEqual(probe.alone - alone, 6, "one try between each two game checks, not one at every turn")
        self.assertEqual(svc.errors - errors, 6, "each counted as an error")
        self.assertEqual(exits, [], "a look that failed counts for nothing")
        probe.fail_alone = False
        probe.launcher = ()
        self.assertTrue(5.0 <= self.took(svc, exits, svc.mono.t) <= 10.0)


# ---------------------------------------------------------------------------- the tests' own settings

def with_game_problems(source, name="<test>"):
    """Places in a test file's source where a setting turns `with_game` on without naming a
    browser: a dict with a "with_game" key whose value is not "off" and no "browser" key with a
    value, or "with_game" assigned through a subscript. Either could start the real browser."""
    problems = []
    for node in ast.walk(ast.parse(source, name)):
        if isinstance(node, ast.Dict):
            keys = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
            if "with_game" not in keys:
                continue
            v = keys["with_game"]
            if isinstance(v, ast.Constant) and v.value == "off":
                continue
            b = keys.get("browser")
            if b is None or (isinstance(b, ast.Constant) and not b.value):
                problems.append("%s:%d" % (name, node.lineno))
        elif isinstance(node, (ast.Assign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and t.slice.value == "with_game":
                    problems.append("%s:%d" % (name, node.lineno))
        elif isinstance(node, ast.Call):
            # GameCase.service() names the stand-in itself; any other call with with_game=... does not.
            if isinstance(node.func, ast.Attribute) and node.func.attr == "service":
                continue
            for kw in node.keywords:
                if kw.arg == "with_game" and not (isinstance(kw.value, ast.Constant) and kw.value.value == "off"):
                    problems.append("%s:%d (keyword)" % (name, node.lineno))
    return problems


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows")
class CloseSeen(unittest.TestCase):
    """T215 (the log checks of 2026-12-03, T208 and T213): twice the window "closed" exactly 15.0 s
    after it was asked to, 8:11:57.18 to 8:12:12.22 AM and 11:01:05.97 to 11:01:20.97 AM, where stage
    L1 promises 5 to 10 s after the RSI Launcher's exit. The 15 s was the one look made
    CLOSE_CHECK_SECONDS after the close request, not the window: the request itself went out in the
    turn the launcher's exit was taken, 5 to 10 s after its last process ended, and when the window
    went was never looked at. Now a look every CLOSE_LOOK_SECONDS until it has gone (its process, or
    its windows), at most CLOSE_CHECK_SECONDS, so the line comes within a second and says when.
    `GameWindow` alone on a simulated clock, its turns at the times `next_due()` gives; nothing
    reaches Windows (the process table and the window count are the test's)."""

    def setUp(self):
        self.mono = Mono()
        self.gw = game_window(self.mono)
        self.gw._own = dict(REC)
        self.alive, self.shown, self.counted = True, 1, []
        self.gw.browser_windows = lambda pids: (self.counted.append(tuple(pids)), self.shown if self.alive else 0)[1]
        self.at = {}                                          # note -> the time it was written
        info = self.gw.log.info
        self.gw.log.info = lambda fmt, *a: (self.at.setdefault(fmt % a, self.mono.t), info(fmt, *a))[1]

    def table(self):
        return [(REC["pid"], "msedge.exe", 50.0)] if self.alive else []

    def close(self, n=1):
        with mock.patch.object(winutil, "process_table", side_effect=self.table), \
                mock.patch.object(winutil, "close_windows", return_value=n):
            self.gw._close(dict(REC), "launcher")
        self.asked = self.mono.t

    def turns(self, until, stop=None):
        with mock.patch.object(winutil, "process_table", side_effect=self.table):
            while True:
                due = self.gw.next_due()
                if due is None or due > until:
                    self.mono.t = max(self.mono.t, until)
                    return False
                self.mono.t = due
                self.gw.tick()
                if stop is not None and stop():
                    return True

    def ends(self):
        return [x for x in notes(self.gw) if "has closed" in x or "left alone" in x]

    def test_a_window_that_goes_is_seen_gone_within_a_second_and_the_line_says_when(self):
        for phase in (0.0, 0.3, 0.99, 1.0, 1.01, 4.5, 13.99, 14.5):
            with self.subTest(phase=phase):
                self.setUp()
                self.close()
                self.turns(self.asked + phase)
                self.assertEqual(self.ends(), [])
                self.alive = False                                # its process ends: the window went with it
                self.assertTrue(self.turns(self.asked + phase + 5, self.ends), "seen")
                line = self.ends()[0]
                seen = self.at[line] - self.asked
                self.assertTrue(phase < seen <= phase + 1.0, "%g s, gone at %g" % (seen, phase))
                self.assertEqual(line, "window: the window it opened (Edge, pid %d) has closed, %.1f s after the close "
                                       "request" % (REC["pid"], seen))
                self.assertIsNone(self.gw._own)
                self.assertIsNone(self.gw.next_due(), "no more looks")
                self.turns(self.asked + 30)
                self.assertEqual(len(self.ends()), 1)

    def test_its_window_gone_counts_while_its_process_still_ends(self):
        self.close()
        self.turns(self.asked + 2.5)
        self.shown = 0                                        # the window gone, the browser still shutting down
        self.assertTrue(self.turns(self.asked + 10, self.ends))
        self.assertEqual(self.at[self.ends()[0]] - self.asked, 3.0)
        self.assertIn("has closed, 3.0 s after the close request", self.ends()[0])
        self.assertEqual(set(self.counted), {(REC["pid"],)}, "only its own process's windows are counted")

    def test_a_browser_that_stays_is_looked_at_each_second_then_left_alone_once_at_15_s(self):
        self.close()
        self.assertFalse(self.turns(self.asked + 14.99, self.ends))
        self.assertEqual(len(self.counted), 14, "a look each second")
        self.assertTrue(self.turns(self.asked + 15.0, self.ends))
        self.assertEqual(self.ends(), ["window: the browser it opened (Edge, pid %d) still runs 15 s after the close "
                                       "request: left alone" % REC["pid"]])
        self.assertIsNone(self.gw._own)
        self.assertIsNone(self.gw.next_due())

    def test_with_no_window_asked_only_its_process_ending_counts(self):
        """`close_windows` found no window to post to: a process showing none is not a window that
        closed (it was not asked); its end is."""
        self.shown = 0
        self.close(n=0)
        self.assertFalse(self.turns(self.asked + 6.5, self.ends))
        self.alive = False
        self.assertTrue(self.turns(self.asked + 8, self.ends))
        self.assertIn("has closed, 7.0 s after the close request", self.ends()[0])
        self.assertEqual(self.counted, [], "its windows are not counted")

    def test_a_window_count_that_fails_leaves_its_process_to_tell(self):
        self.gw.browser_windows = lambda pids: None
        self.close()
        self.assertFalse(self.turns(self.asked + 3.5, self.ends))
        self.alive = False
        self.assertTrue(self.turns(self.asked + 5, self.ends))
        self.gw.browser_windows = mock.Mock(side_effect=OSError("no"))
        self.gw._own = dict(REC)
        self.alive = True
        self.close()
        # a count that raises counts for nothing, and is no fault of the look
        self.assertFalse(self.turns(self.asked + 3.5, lambda: len(self.ends()) > 1))
        self.assertEqual(self.gw.browser_windows.call_count, 3)
        self.alive = False
        self.assertTrue(self.turns(self.asked + 5, lambda: len(self.ends()) > 1))
        self.assertIn("has closed, 4.0 s after the close request", self.ends()[1])

    def test_a_newer_close_takes_the_looks_over(self):
        """T037 finding 3 kept: a look is for the record its close went to. A window B opened and
        closed while A's looks still run: B's looks replace A's (A was forgotten when B was opened)."""
        self.close()
        b = dict(REC, pid=434343, created=60.0)
        self.gw._own = dict(b)
        self.turns(self.asked + 2.0)
        with mock.patch.object(winutil, "process_table", return_value=[(b["pid"], "msedge.exe", 60.0)]), \
                mock.patch.object(winutil, "close_windows", return_value=1):
            self.gw._close(dict(b), "game")
        self.turns(self.asked + 20)                           # A still runs; B is not in the table: gone
        self.assertEqual(self.ends(), ["window: the window it opened (Edge, pid %d) has closed, 1.0 s after the close "
                                       "request" % b["pid"]])
        self.assertIsNone(self.gw._own)
        self.assertIsNone(self.gw.next_due())


class LayoutWithTheGame(unittest.TestCase):
    """T059: the service's opener shapes a window on the main screen ("always" with one display) by
    the Layout setting, by `open`'s rule (`placement`), from the function the service gives it;
    with no function, one that raises or a word that is not a forced layout, today's window. On a
    second display nothing changes. No process: the displays are given."""

    def where(self, orientation=None, side=False, displays=1):
        gw = game_window(Mono(), side=side, orientation=orientation)
        gw.monitors = lambda: DISPLAYS[displays]
        return gw, gw._where_for_game()

    def test_with_no_function_the_window_is_todays(self):
        gw, place = self.where()
        self.assertIsNone(gw.orientation, "the constructor's default: Follow the window")
        self.assertEqual((place["size"], place["layout"]), ((1936, 1119), None))
        self.assertEqual(place, window.placement(DISPLAYS[1]))
        # A caller that passes nothing, as before T059 (Service did until T059).
        plain = window.GameWindow({"window": {"with_game": "always", "browser": "t041-no-such-browser.exe"}},
                                  live=True, port=lambda: 1, pages=lambda: 0, log=Log())
        plain.monitors = lambda: DISPLAYS[1]
        self.assertEqual(plain._where_for_game(), window.placement(DISPLAYS[1]))

    def test_a_forced_layout_shapes_the_window_on_the_main_screen(self):
        _, port = self.where(lambda: "portrait")
        self.assertEqual((port["position"], port["size"], port["page"]), ((1372, 76), (1096, 1959), (1080, 1920)))
        self.assertEqual(port, window.placement(DISPLAYS[1], layout="portrait"))
        _, land = self.where(lambda: "landscape")
        self.assertEqual((land["position"], land["size"]), ((952, 496), (1936, 1119)))
        for word in ("auto", "Portrait", "", None, 3, ["portrait"]):
            _, p = self.where(lambda word=word: word)
            self.assertEqual(p, window.placement(DISPLAYS[1]), word)

    def test_the_setting_is_read_at_each_launch(self):
        now = ["auto"]
        gw, first = self.where(lambda: now[0])
        now[0] = "portrait"
        self.assertEqual(first["size"], (1936, 1119))
        self.assertEqual(gw._where_for_game()["size"], (1096, 1959))

    def test_a_function_that_raises_is_todays_window_logged_once(self):
        def broken():
            raise RuntimeError("no setting")
        gw, place = self.where(broken)
        self.assertEqual(place, window.placement(DISPLAYS[1]))
        gw._where_for_game()
        self.assertEqual(len(gw.log.lines), 1, gw.log.lines)
        self.assertIn("the Layout setting could not be read", gw.log.lines[0])

    def test_a_second_display_is_unchanged(self):
        for side in (True, False):
            for word in ("landscape", "portrait"):
                _, p = self.where(lambda word=word: word, side=side, displays=2)
                self.assertEqual(window.command("msedge.exe", "p", "http://127.0.0.1:1/", p),
                                 window.command("msedge.exe", "p", "http://127.0.0.1:1/", window.placement(DISPLAYS[2])),
                                 (side, word))
                self.assertEqual(p["where"], "side")


class TestSettings(unittest.TestCase):
    def test_no_test_turns_with_game_on_without_a_stand_in_browser(self):
        problems = []
        for f in sorted(lib.TESTS.glob("*.py")):
            problems += with_game_problems(f.read_text(encoding="utf-8"), f.name)
        self.assertEqual(problems, [])

    def test_the_scan_catches_a_setting_without_a_browser(self):
        self.assertEqual(with_game_problems('cfg = {"window": {"with_game": "side"}}'), ["<test>:1"])
        self.assertEqual(with_game_problems('cfg = {"window": {"with_game": "always", "browser": None}}'), ["<test>:1"])
        self.assertEqual(with_game_problems('s["window"]["with_game"] = "side"'), ["<test>:1"])
        self.assertEqual(with_game_problems('w = dict(with_game="side")'), ["<test>:1 (keyword)"])
        self.assertEqual(with_game_problems('svc = self.service(with_game="side")'), [], "the helper names the stand-in")
        self.assertEqual(with_game_problems('cfg = {"window": {"with_game": "off"}}'), [])
        self.assertEqual(with_game_problems('cfg = {"window": {"with_game": "side", "browser": str(p)}}'), [])


if __name__ == "__main__":
    unittest.main()
