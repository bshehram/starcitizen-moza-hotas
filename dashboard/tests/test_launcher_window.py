"""Stage LW (design/modes/MODES.md §3b): after a game quit the service read live in the log, the
RSI Launcher's main window is asked to close (`WM_CLOSE`), once, when it is the foreground window
(`window.LauncherWatch`, `winutil.close_launcher_window`, `Service._quit_look`).

No real launcher, game or visible window. The launcher is a stand-in this module starts: a copy of
this Python under a name no other program has (`scdash-standin-launcher-<hex>.exe`, with its DLLs
and a `._pth` naming the standard library, in a temporary folder), running `STAND_IN`, which makes
the windows a test asks for: of class `Chrome_WidgetWin_1` unless told otherwise, one pixel, off
every display, disabled (the system never activates a disabled window), cloaked and taken off the
taskbar, and shown with `SW_SHOWNOACTIVATE` (or `SW_SHOWMINNOACTIVE`): never activated, never the
foreground. A second copy under another name stands for "a process of another name". Each stand-in
records every `WM_CLOSE` it gets, by its window's name, and closes on it unless told to keep the
window. Which window is the foreground is the seam `winutil._foreground_window`: no test makes a
window the foreground, which would take the focus from the user's own window; one test uses the
real `GetForegroundWindow` and finds the stand-in never there. A stand-in game is `FakeGame` (a
renamed PING.EXE). Every process a test starts is ended through its own handle at the end."""
import json
import logging
import os
import shutil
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
import test_service as ts
import test_service_helpers as h
from scdash import config, service, window, winutil
from scdash.service import Service

STAND_IN = r'''
import ctypes, json, os, sys, time
from ctypes import wintypes
with open(sys.argv[1], encoding="utf-8") as f:
    behave = json.load(f)
out = behave["calls"]
pid = os.getpid()


def mark(suffix, data=""):
    p = os.path.join(out, "%d.%s" % (pid, suffix))
    with open(p + ".part", "w", encoding="utf-8") as f:
        f.write(data)
    os.replace(p + ".part", p)


def note_close(name):
    with open(os.path.join(out, "%d.closes" % pid), "a", encoding="utf-8") as f:
        f.write(name + "\n")


release = os.path.join(out, "release")
end = time.monotonic() + float(behave.get("linger", 60))
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32")
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]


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
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD]
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

delete_tab = None                     # ITaskbarList::DeleteTab, best effort: no taskbar button
try:
    ole32 = ctypes.WinDLL("ole32")
    ole32.CLSIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(GUID)]
    ole32.CoInitialize(None)
    clsid, iid, tb = GUID(), GUID(), ctypes.c_void_p()
    ole32.CLSIDFromString("{56FDF344-FD6D-11d0-958A-006097C9A090}", ctypes.byref(clsid))
    ole32.CLSIDFromString("{56FDF342-FD6D-11d0-958A-006097C9A090}", ctypes.byref(iid))
    if ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(tb)) == 0 and tb.value:
        vt = ctypes.cast(tb, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vt[3])(tb)
        _del = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wintypes.HWND)(vt[5])
        delete_tab = lambda hwnd: _del(tb, hwnd)
except Exception:
    delete_tab = None
try:
    dwm = ctypes.WinDLL("dwmapi")
    dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
except OSError:
    dwm = None

EX = {"tool": 0x80, "noactivate": 0x08000000, "transparent": 0x20, "topmost": 0x8, "layered": 0x80000}
names = {}
later = []
main = [None]


def show(hwnd, minimized):
    user32.ShowWindow(hwnd, 7 if minimized else 4)     # SW_SHOWMINNOACTIVE / SW_SHOWNOACTIVATE
    if delete_tab is not None:
        try:
            delete_tab(hwnd)
        except Exception:
            pass
    mark("shown-" + names[hwnd])


def wndproc(hwnd, msg, wp, lp):
    if msg == 0x0010:                                  # WM_CLOSE: said, and the window closes unless kept
        note_close(names.get(hwnd, "?"))
        if not behave.get("ignore_close"):
            user32.DestroyWindow(hwnd)
        return 0
    if msg == 0x0002:                                  # WM_DESTROY
        if hwnd == main[0]:
            user32.PostQuitMessage(0)
        return 0
    if msg == 0x0113:                                  # WM_TIMER: windows shown later, and the end
        now = time.monotonic()
        for item in list(later):
            if now >= item[0]:
                later.remove(item)
                show(item[1], item[2])
        if os.path.exists(release) or now > end:
            user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


try:
    proc = WNDPROC(wndproc)
    hinst = kernel32.GetModuleHandleW(None)
    registered = set()

    def register(cls):
        if cls not in registered:
            wc = WNDCLASSW()
            wc.lpfnWndProc = proc
            wc.hInstance = hinst
            wc.lpszClassName = cls
            user32.RegisterClassW(ctypes.byref(wc))
            registered.add(cls)
    register("scdashLwHelper%d" % pid)
    # A hidden helper window: the timer's, and the owner of an owned window. Never shown.
    helper = user32.CreateWindowExW(0x80, "scdashLwHelper%d" % pid, "", 0x80000000, -20000, -20000, 1, 1,
                                    None, None, hinst, None)
    names[helper] = "helper"
    made = {}
    for spec in behave["windows"]:
        cls = spec.get("class", "Chrome_WidgetWin_1")
        register(cls)
        ex = sum(EX[x] for x in spec.get("ex", []))
        # WS_POPUP | WS_DISABLED, one pixel far off every display: nothing can activate it.
        hwnd = user32.CreateWindowExW(ex, cls, spec.get("title", ""), 0x80000000 | 0x08000000, -20000, -20000, 1, 1,
                                      helper if spec.get("owned") else None, None, hinst, None)
        names[hwnd] = spec["name"]
        made[spec["name"]] = hwnd or 0
        if main[0] is None:
            main[0] = hwnd
        if "layered" in spec.get("ex", []):
            user32.SetLayeredWindowAttributes(hwnd, 0, 0, 2)    # LWA_ALPHA, fully see-through
        if dwm is not None:
            on = ctypes.c_int(1)
            dwm.DwmSetWindowAttribute(hwnd, 13, ctypes.byref(on), 4)   # DWMWA_CLOAK: drawn nowhere
        how = spec.get("show", "shown")
        if how != "hidden":
            if spec.get("delay"):
                later.append((time.monotonic() + float(spec["delay"]), hwnd, how == "min"))
            else:
                show(hwnd, how == "min")
    user32.SetTimer(helper, 1, 50, None)
    mark("windows", json.dumps(made))
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
finally:
    mark("exited")
'''

FLAGS = subprocess.CREATE_NO_WINDOW if winutil.IS_WINDOWS else 0
REAL_FOREGROUND = winutil._foreground_window
COPIES = {}                    # "launcher", "other": the stand-in programs' paths (setUpModule)
COPY_DIR = None
TITLE = "scdash-lw-title-%s" % uuid.uuid4().hex[:10]   # a window title no line may ever carry


def _copy_python(folder, name):
    """This Python under another name, beside its DLLs, with a `._pth` naming its standard library
    (which also makes it run isolated). None when this Python cannot be copied that way."""
    base = Path(sys.base_prefix)
    exe = base / "python.exe"
    if not exe.is_file():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    shutil.copyfile(exe, target)
    for dll in list(base.glob("python*.dll")) + list(base.glob("vcruntime*.dll")):
        if not (folder / dll.name).exists():
            shutil.copyfile(dll, folder / dll.name)
    (folder / (target.stem + "._pth")).write_text("%s\r\n%s\r\n" % (base / "Lib", base / "DLLs"), encoding="utf-8")
    return target


def setUpModule():
    global COPY_DIR
    if not winutil.IS_WINDOWS:
        return
    COPY_DIR = Path(tempfile.mkdtemp(prefix="scdash-lw-copies-"))
    tag = uuid.uuid4().hex[:10]
    for key in ("launcher", "other"):
        p = _copy_python(COPY_DIR / key, "scdash-standin-%s-%s.exe" % (key, tag))
        if p is not None:
            COPIES[key] = p
    (COPY_DIR / "standin.py").write_text(STAND_IN, encoding="utf-8")


def tearDownModule():
    if COPY_DIR is not None:
        h.remove_tree(COPY_DIR)


def launcher_name():
    return COPIES["launcher"].name


class Standin:
    """One stand-in launcher process and the windows it made."""

    def __init__(self, proc, calls):
        self.proc, self.calls = proc, calls

    def path(self, what):
        return self.calls / ("%d.%s" % (self.proc.pid, what))

    def has(self, what):
        return self.path(what).exists()

    def hwnd(self, name):
        return json.loads(self.path("windows").read_text(encoding="utf-8"))[name]

    def closes(self):
        p = self.path("closes")
        return p.read_text(encoding="utf-8").split() if p.exists() else []


@unittest.skipUnless(winutil.IS_WINDOWS, "the windows, the process table and WM_CLOSE are Windows")
class LWCase(unittest.TestCase):
    def setUp(self):
        if "launcher" not in COPIES or "other" not in COPIES:
            self.skipTest("this Python cannot be copied under another name")
        self.dir = Path(tempfile.mkdtemp(prefix="scdash-lw-"))
        self.addCleanup(h.remove_tree, self.dir)
        self.calls = self.dir / "calls"
        self.calls.mkdir()
        self.procs = []
        self.addCleanup(self.end_all)
        self.game = "scdash-lw-nogame-%s.exe" % uuid.uuid4().hex[:8]     # no process has it unless a test starts one
        self.fg = [0]
        self.fg_source = lambda: self.fg[0]
        p = mock.patch.object(winutil, "_foreground_window", lambda: self.fg_source())
        p.start()
        self.addCleanup(p.stop)
        self.lines = []
        self.log = logging.getLogger("scdash-test-lw-%x" % id(self))
        self.log.propagate = False
        self.log.setLevel(logging.INFO)
        lines = self.lines

        class Keep(logging.Handler):
            def emit(self, record):
                lines.append(record.getMessage())
        self.handler = Keep()
        self.log.addHandler(self.handler)
        self.addCleanup(self.log.removeHandler, self.handler)

    def end_all(self):
        (self.calls / "release").write_text("1", encoding="utf-8")
        for p in self.procs:
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                h.end_popen(p)

    def start(self, windows, other=False, **behave):
        """A stand-in launcher with these windows (each {"name", "class", "show": shown | min | hidden,
        "ex": [tool, noactivate, transparent, topmost, layered], "owned", "delay", "title"}); waits
        until it has made them."""
        for w in windows:
            w.setdefault("title", TITLE)
        f = self.dir / ("behave-%d.json" % len(self.procs))
        f.write_text(json.dumps(dict(behave, windows=windows, calls=str(self.calls))), encoding="utf-8")
        exe = COPIES["other" if other else "launcher"]
        p = subprocess.Popen([str(exe), str(COPY_DIR / "standin.py"), str(f)], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=FLAGS)
        self.procs.append(p)
        s = Standin(p, self.calls)
        self.assertTrue(h.wait_until(lambda: s.has("windows") or p.poll() is not None, 20), "the stand-in made no window")
        self.assertIsNone(p.poll(), "the stand-in ended at once")
        for w in windows:
            if w.get("show", "shown") != "hidden" and not w.get("delay"):
                self.assertTrue(h.wait_until(lambda: s.has("shown-" + w["name"]), 10))
        return s

    def nothing_posted(self, s, seconds=0.5):
        time.sleep(seconds)                            # a post is asynchronous: give it time to arrive
        self.assertEqual(s.closes(), [])

    def game_process(self):
        g = h.FakeGame(self.dir)
        self.addCleanup(g.stop)
        return g


# ---------------------------------------------------------------------------- the rule (one call)

class TheRule(LWCase):
    """`winutil.close_launcher_window` alone: the post and each condition that refuses it."""

    def close(self, hwnd, launcher=None, game=None):
        return winutil.close_launcher_window(launcher or launcher_name(), game or self.game, hwnd)

    def test_the_foreground_main_window_gets_one_wm_close(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        look = winutil.launcher_look(launcher_name(), self.game)
        self.assertEqual([w["pid"] for w in look["windows"]], [s.proc.pid])
        self.assertEqual(look["launcher_pids"], (s.proc.pid,))
        ok, why = self.close(s.hwnd("main"))
        self.assertTrue(ok, why)
        self.assertTrue(h.wait_until(lambda: s.has("exited"), 10), "the stand-in closed on WM_CLOSE")
        self.assertEqual(s.closes(), ["main"])

    def test_the_launchers_name_equal_to_the_games_is_refused(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        ok, why = self.close(s.hwnd("main"), game=launcher_name().upper())
        self.assertFalse(ok)
        self.assertIn("the game's", why)
        self.nothing_posted(s)

    def test_never_the_foreground_with_the_real_call(self):
        """The real GetForegroundWindow: the stand-in, never activated, is never the foreground."""
        self.fg_source = REAL_FOREGROUND
        s = self.start([{"name": "main"}])
        self.assertNotEqual(winutil._foreground_window(), s.hwnd("main"))
        ok, why = self.close(s.hwnd("main"))
        self.assertFalse(ok)
        self.assertIn("not the foreground", why)
        self.nothing_posted(s)

    def test_shown_but_not_the_foreground(self):
        s = self.start([{"name": "main"}])
        for fg in (0, s.hwnd("main") + 4):
            self.fg[0] = fg
            ok, why = self.close(s.hwnd("main"))
            self.assertFalse(ok)
            self.assertIn("not the foreground", why)
        self.nothing_posted(s)

    def test_minimized(self):
        s = self.start([{"name": "main", "show": "min"}])
        self.fg[0] = s.hwnd("main")
        ok, why = self.close(s.hwnd("main"))
        self.assertFalse(ok)
        self.assertIn("minimized", why)
        self.nothing_posted(s)

    def test_not_a_main_window_owned_hidden_tool_noactivate_transparent_or_another_class(self):
        cases = {"owned": {"owned": True}, "hidden": {"show": "hidden"}, "tool": {"ex": ["tool"]},
                 "noactivate": {"ex": ["noactivate"]}, "transparent": {"ex": ["transparent"]},
                 "otherclass": {"class": "scdashNotChrome"}}
        s = self.start([dict(spec, name=name) for name, spec in cases.items()])
        look = winutil.launcher_look(launcher_name(), self.game)
        self.assertEqual(look["windows"], [], "none of them is a main window")
        for name in cases:
            self.fg[0] = s.hwnd(name)
            ok, why = self.close(s.hwnd(name))
            self.assertFalse(ok, name)
            self.assertIn("not a main window", why, name)
        self.nothing_posted(s)

    def test_a_window_of_a_process_with_another_name(self):
        s = self.start([{"name": "main"}], other=True)
        self.fg[0] = s.hwnd("main")
        ok, why = self.close(s.hwnd("main"))
        self.assertFalse(ok)
        self.assertIn("not a main window", why)
        self.nothing_posted(s)

    def test_a_game_process_running(self):
        g = self.game_process().start()
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        ok, why = self.close(s.hwnd("main"), game=g.name)
        self.assertFalse(ok)
        self.assertIn("game process", why)
        self.nothing_posted(s)

    def test_two_shown_the_one_in_the_front_alone_gets_it(self):
        s = self.start([{"name": "main"}, {"name": "second"}], ignore_close=True)
        self.assertEqual(len(winutil.launcher_look(launcher_name(), self.game)["windows"]), 2)
        self.fg[0] = 0
        for hw in (s.hwnd("main"), s.hwnd("second")):
            self.assertFalse(self.close(hw)[0], "neither in the front: nothing")
        self.nothing_posted(s)
        self.fg[0] = s.hwnd("second")
        self.assertFalse(self.close(s.hwnd("main"))[0], "only the window in the front")
        ok, why = self.close(s.hwnd("second"))
        self.assertTrue(ok, why)
        self.assertTrue(h.wait_until(lambda: s.closes() == ["second"], 5))
        time.sleep(0.5)
        self.assertEqual(s.closes(), ["second"])

    def test_a_shown_toast_beside_the_main_window_never_counts(self):
        """The probe's toast (T172, 2026-12-02): NOACTIVATE | TOPMOST | LAYERED | TRANSPARENT, shown."""
        s = self.start([{"name": "main"}, {"name": "toast", "ex": ["noactivate", "topmost", "layered", "transparent"]}])
        look = winutil.launcher_look(launcher_name(), self.game)
        self.assertEqual([w["hwnd"] for w in look["windows"]], [s.hwnd("main")])
        self.fg[0] = s.hwnd("toast")
        self.assertFalse(self.close(s.hwnd("toast"))[0])
        self.nothing_posted(s)
        self.fg[0] = s.hwnd("main")
        ok, why = self.close(s.hwnd("main"))
        self.assertTrue(ok, why)
        self.assertTrue(h.wait_until(lambda: s.has("exited"), 10))
        self.assertEqual(s.closes(), ["main"])

    def test_no_window_named(self):
        for hw in (0, None, True, -1, "1"):
            self.assertFalse(self.close(hw)[0])


# ---------------------------------------------------------------------------- the watch

class TheWatch(LWCase):
    """`window.LauncherWatch` with real stand-in windows, its times shortened where a test waits
    for its end."""

    def watch(self, post=True, live=True, game=None, watch_seconds=None, gone=None):
        w = window.LauncherWatch({"window": {"close_launcher_after_quit": post}}, live=live, log=self.log,
                                 launcher=launcher_name(), game=game or self.game)
        if watch_seconds is not None:
            w.WATCH_SECONDS = watch_seconds
        if gone is not None:
            w.GAME_GONE_SECONDS = gone
        self.addCleanup(w.stop)
        return w

    def done(self, w, seconds=30):
        self.assertTrue(h.wait_until(lambda: not w.status()["watching"], seconds, 0.05), "the watch ended")
        return w.status()["last"]

    def watch_lines(self):
        return [x for x in self.lines if x.startswith("window: after the quit:")]

    def test_a_fresh_quit_posts_once_when_the_window_shows_in_the_front(self):
        """The brief's "posted once": a fresh quit, the stand-in game gone, the window shown 1 s later."""
        g = self.game_process().start()
        s = self.start([{"name": "main", "delay": 1.5}], ignore_close=True)
        self.fg[0] = s.hwnd("main")
        w = self.watch(game=g.name)
        self.assertTrue(w.quit_read(time.time()))
        self.assertTrue(w.status()["watching"])
        time.sleep(0.4)
        self.assertEqual(s.closes(), [], "not while the game runs")
        g.stop()
        last = self.done(w)
        self.assertIn("asked the RSI Launcher's main window to close", last)
        time.sleep(1.0)
        self.assertEqual(s.closes(), ["main"], "one WM_CLOSE, and never a second")
        lines = self.watch_lines()
        self.assertLessEqual(len(lines), window.AFTER_QUIT_LINES)
        self.assertTrue(any("game process running" in x for x in lines), lines)
        self.assertTrue(any("in the front: the launcher's main window" in x for x in lines), lines)
        self.assertFalse(any(TITLE in x for x in self.lines), "a window's title is never read")

    def test_off_looks_and_posts_nothing(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        w = self.watch(post=False)
        self.assertTrue(w.quit_read(time.time()))
        last = self.done(w)
        self.assertIn("close_launcher_after_quit is off", last)
        self.nothing_posted(s)
        self.assertIn("nothing is posted", self.watch_lines()[0])

    def test_a_quit_more_than_10_s_old_starts_nothing(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        w = self.watch()
        self.assertFalse(w.quit_read(time.time() - 10.5))
        self.assertFalse(w.status()["watching"])
        self.assertIn("10.5 s after", w.status()["last"])
        self.assertFalse(w.quit_read(time.time() + 5))         # ahead of the clock: not believed either
        self.assertFalse(w.quit_read("not a time"))
        self.nothing_posted(s)

    def test_a_replay_starts_nothing(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        w = self.watch(live=False)
        self.assertFalse(w.quit_read(time.time()))
        self.assertEqual(w.status(), {"watching": False, "last": "not in a replay"})
        self.assertEqual(self.watch_lines(), [])
        self.nothing_posted(s)

    def test_the_launchers_name_equal_to_the_games_starts_nothing(self):
        w = window.LauncherWatch({"window": {"close_launcher_after_quit": True}}, live=True, log=self.log,
                                 launcher=launcher_name(), game=launcher_name().lower())
        self.assertFalse(w.quit_read(time.time()))
        self.assertIn("the game's own name", w.status()["last"])

    def test_the_game_running_for_the_whole_watch(self):
        g = self.game_process().start()
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        w = self.watch(game=g.name, watch_seconds=2.5)
        w.quit_read(time.time())
        last = self.done(w)
        self.assertIn("nothing was posted (the game process still ran)", last)
        self.nothing_posted(s)

    def test_a_game_process_starting_during_the_watch_ends_it(self):
        g = self.game_process()
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        w = self.watch(game=g.name, gone=60.0)       # the game gone long enough: never, before it starts again
        w.quit_read(time.time())
        time.sleep(0.6)
        g.start()
        last = self.done(w)
        self.assertIn("a game process started during the watch", last)
        self.nothing_posted(s)

    def test_no_window_within_the_watch(self):
        s = self.start([{"name": "main", "show": "hidden"}])
        self.fg[0] = s.hwnd("main")
        w = self.watch(watch_seconds=1.5)
        w.quit_read(time.time())
        self.assertIn("never came to the front", self.done(w))
        self.nothing_posted(s)

    def test_shown_not_in_the_front_or_minimized(self):
        s = self.start([{"name": "main"}, {"name": "mini", "show": "min"}])
        self.fg[0] = 0
        w = self.watch(watch_seconds=1.5)
        w.quit_read(time.time())
        self.done(w)
        self.fg[0] = s.hwnd("mini")
        w = self.watch(watch_seconds=1.5)
        w.quit_read(time.time())
        self.assertIn("nothing was posted", self.done(w))
        self.assertTrue(any("in the front: the launcher's main window, minimized" in x for x in self.watch_lines()))
        self.nothing_posted(s)

    def test_in_the_front_half_a_second_after_the_game_went_waits_then_posts(self):
        s = self.start([{"name": "main"}])
        looks, posts = [], []
        real_look, real_close = winutil.launcher_look, winutil.close_launcher_window

        def look(*a):
            looks.append(time.monotonic())
            return real_look(*a)

        def close(*a):
            posts.append(time.monotonic())
            return real_close(*a)
        self.fg_source = lambda: s.hwnd("main") if looks and time.monotonic() - looks[0] >= 0.5 else 0
        w = self.watch()
        w.look = look
        with mock.patch.object(winutil, "close_launcher_window", close):
            w.quit_read(time.time())
            self.done(w)
        self.assertEqual(len(posts), 1)
        self.assertGreaterEqual(posts[0] - looks[0], window.AFTER_QUIT_GAME_GONE_SECONDS)
        self.assertLess(posts[0] - looks[0], window.AFTER_QUIT_GAME_GONE_SECONDS + 0.75, "no longer than needed")
        self.assertTrue(h.wait_until(lambda: s.closes() == ["main"], 5))

    def test_a_toast_shown_beside_the_main_window_one_post_to_the_main_window(self):
        s = self.start([{"name": "main"}, {"name": "toast", "ex": ["noactivate", "topmost", "layered", "transparent"]}],
                       ignore_close=True)
        self.fg[0] = s.hwnd("main")
        w = self.watch()
        w.quit_read(time.time())
        self.assertIn("asked the RSI Launcher's main window to close", self.done(w))
        time.sleep(0.5)
        self.assertEqual(s.closes(), ["main"])
        self.assertTrue(any("1 main window of it shown" in x for x in self.watch_lines()), self.watch_lines())

    def test_two_shown_the_one_in_the_front_gets_the_post(self):
        """The target is the foreground window, not the first one found (the lead's direction after
        T172's probe): with the window EnumWindows lists last of two in the front, it gets the one post."""
        s = self.start([{"name": "main"}, {"name": "second"}], ignore_close=True)
        found = [x["hwnd"] for x in winutil.launcher_look(launcher_name(), self.game)["windows"]]
        self.assertEqual(sorted(found), sorted([s.hwnd("main"), s.hwnd("second")]))
        last = {s.hwnd("main"): "main", s.hwnd("second"): "second"}[found[-1]]   # not the first one found
        self.fg[0] = found[-1]
        w = self.watch()
        w.quit_read(time.time())
        self.assertIn("asked the RSI Launcher's main window to close", self.done(w))
        time.sleep(0.5)
        self.assertEqual(s.closes(), [last])
        self.assertTrue(any("2 main windows of it shown" in x for x in self.watch_lines()), self.watch_lines())

    def test_the_watch_ends_20_s_after_the_quit_not_after_its_start(self):
        """Review T176, F4: a quit read 8 s after its time is watched for 12 s more; a window shown 15 s
        after the watch began (23 s after the quit) gets nothing."""
        s = self.start([{"name": "main", "delay": 15.0}], ignore_close=True)
        self.fg[0] = s.hwnd("main")
        w = self.watch()
        t0 = time.monotonic()
        self.assertTrue(w.quit_read(time.time() - 8.0))
        last = self.done(w, 25)
        self.assertLess(time.monotonic() - t0, 14.0, "it ended 12 s after it began")
        self.assertIn("nothing was posted", last)
        self.assertTrue(h.wait_until(lambda: s.has("shown-main"), 10), "the window did show, later")
        self.nothing_posted(s, 1.0)

    def test_its_lines_are_bounded(self):
        n = [0]

        def look(*_a):                                   # a different picture at every look
            n[0] += 1
            return {"game_pids": (1,) * (n[0] % 2), "launcher_pids": (2,), "foreground": 0,
                    "windows": [{"hwnd": 10 + i, "pid": 2, "minimized": False, "foreground": False} for i in range(n[0])]}
        w = self.watch(watch_seconds=2.0)
        w.LOOK_SECONDS = 0.02
        w.look = look
        w.quit_read(time.time())
        last = self.done(w)
        self.assertGreater(n[0], 40)
        self.assertEqual(len(self.watch_lines()), window.AFTER_QUIT_LINES)
        self.assertIn("more changes not written", last)

    def test_a_newer_quit_replaces_the_watch_and_stop_ends_it(self):
        s = self.start([{"name": "main"}])
        w = self.watch(watch_seconds=30)
        w.quit_read(time.time())
        first = w._watch["thread"]
        w.quit_read(time.time())
        first.join(5)
        self.assertFalse(first.is_alive(), "the older watch ended")
        self.assertTrue(w.status()["watching"])
        self.assertTrue(any("ended before its time" in x for x in self.watch_lines()))
        w.stop()
        self.done(w, 5)
        self.nothing_posted(s)

    def test_a_look_that_fails_is_said_and_the_watch_goes_on(self):
        w = self.watch(watch_seconds=1.0)
        w.look = lambda *_a: None
        w.quit_read(time.time())
        self.done(w)
        self.assertTrue(any("could not be read" in x for x in self.watch_lines()))


# ---------------------------------------------------------------------------- through the service

QUIT_LINE = ("<%s> [Notice] <SystemQuit> CSystem::Quit invoked with - cause=30016, reason=Quit via console command, "
             "exitCode=0, thread id=8472, main thread id=8472 [Team_Unknown][System]\r\n")


def quit_line(t):
    ms = int(round((t - int(t)) * 1000)) % 1000
    return (QUIT_LINE % (time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(int(t))) + ".%03dZ" % ms)).encode("ascii")


class ThroughTheService(LWCase):
    """The service in this process, its turns run by the test: what reaches the watch."""

    def setUp(self):
        super().setUp()
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)

    def make(self, post=True, mode="live", clock=None, launcher=None, running=True, **window_kw):
        s = ts.settings(game_process=self.game)
        s["window"] = dict(config.DEFAULTS["window"], launcher_process=launcher or launcher_name(), **window_kw)
        if post is not None:
            s["window"]["close_launcher_after_quit"] = post
        svc = Service(self.inst.data, self.inst.log, s, mode=mode, probe=ts.Probe(running), names=lib.NAMES,
                      clock=clock or ts.Clock(time.time()))
        self.addCleanup(svc.close)
        self.addCleanup(svc.after_quit.stop)
        return svc

    def follow(self, svc):
        """The game running, the log read to its end once: the service follows it live."""
        self.inst.write_log(h.without_quit(h.log_bytes()))
        svc.start_reading()
        for _ in range(20):
            if not svc.tick():
                break
        self.assertTrue(svc._first_read_done)

    def quit_now(self, svc, t=None):
        self.inst.write_log(quit_line(time.time() if t is None else t), mode="ab")
        svc.tick()

    def test_a_quit_read_live_starts_the_watch_and_posts_once(self):
        s = self.start([{"name": "main", "delay": 1.0}], ignore_close=True)
        self.fg[0] = s.hwnd("main")
        svc = self.make()
        self.follow(svc)
        self.quit_now(svc)
        st = svc.status()["window"]["after_quit"]
        self.assertEqual(set(st), {"watching", "last"})
        self.assertTrue(st["watching"])
        self.assertEqual(svc.reader.state.session["ended"]["how"], "quit")
        self.assertTrue(h.wait_until(lambda: not svc.status()["window"]["after_quit"]["watching"], 20))
        self.assertIn("asked the RSI Launcher's main window to close", svc.status()["window"]["after_quit"]["last"])
        svc.tick()
        svc.tick()                                       # the same quit read again: never a second watch
        time.sleep(0.5)
        self.assertEqual(s.closes(), ["main"])
        text = (self.inst.data / "service.log").read_text(encoding="utf-8")
        self.assertIn("window: after the quit: a game quit read", text)
        self.assertEqual(text.count("window: after the quit: a game quit read"), 1)

    def test_a_crash_starts_nothing(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        svc = self.make()
        self.follow(svc)
        svc.probe.on = False                             # the process gone, no quit line
        svc._next_probe = 0.0
        svc.tick()
        self.assertFalse(svc.game_running)
        self.assertEqual(svc.status()["window"]["after_quit"], {"watching": False, "last": "nothing yet"})
        self.nothing_posted(s)

    def test_a_quit_in_a_restarts_catch_up_starts_nothing(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        for age in (2.0, 30.0):                          # fresh or not: a catch-up is not today's news
            self.inst.write_log(h.without_quit(h.log_bytes()) + quit_line(time.time() - age))
            svc = self.make()
            svc.start_reading()
            for _ in range(20):
                if not svc.tick():
                    break
            self.assertEqual(svc.reader.state.session["ended"]["how"], "quit")
            self.assertFalse(svc.status()["window"]["after_quit"]["watching"])
            svc.tick()
            self.assertEqual(svc.status()["window"]["after_quit"]["last"], "nothing yet")
        self.nothing_posted(s)

    def test_a_quit_read_late_is_not_acted_on(self):
        svc = self.make()
        self.follow(svc)
        self.quit_now(svc, time.time() - 30)
        st = svc.status()["window"]["after_quit"]
        self.assertFalse(st["watching"])
        self.assertIn("s after its time in the log: not acted on", st["last"])

    def test_the_last_log_read_at_the_start_with_no_game_starts_nothing(self):
        self.inst.write_log(h.without_quit(h.log_bytes()) + quit_line(time.time()))
        svc = self.make(running=False)
        svc.start_reading()
        self.assertEqual(svc.status()["window"]["after_quit"]["last"], "nothing yet")

    def test_a_replay_starts_nothing(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        svc = self.make(mode="replay")
        self.follow(svc)
        self.quit_now(svc)
        self.assertEqual(svc.status()["window"]["after_quit"], {"watching": False, "last": "not in a replay"})
        self.nothing_posted(s)

    def test_freshness_is_the_wall_clocks_not_the_services(self):
        """Review T166, finding 8: a clock far from now (as a replay's is) changes nothing."""
        hour = 3600.0
        svc = self.make(clock=ts.Clock(time.time() - 5 * hour), post=False)
        self.follow(svc)
        self.quit_now(svc)                               # fresh by the wall clock: watched
        self.assertTrue(svc.status()["window"]["after_quit"]["watching"])
        svc.after_quit.stop()
        old = time.time() - hour
        svc2 = self.make(clock=ts.Clock(old))
        self.follow(svc2)
        self.quit_now(svc2, old)                         # "now" by the service's clock, an hour old by the wall's
        self.assertIn("not acted on", svc2.status()["window"]["after_quit"]["last"])

    def test_the_codes_default_posts_nothing(self):
        s = self.start([{"name": "main"}])
        self.fg[0] = s.hwnd("main")
        svc = self.make(post=None)                       # the setting not given: the code's default
        self.assertFalse(svc.after_quit.post)
        self.follow(svc)
        self.quit_now(svc)
        self.assertTrue(h.wait_until(lambda: not svc.status()["window"]["after_quit"]["watching"], 20))
        self.assertIn("close_launcher_after_quit is off", svc.status()["window"]["after_quit"]["last"])
        self.nothing_posted(s)

    def test_only_a_quit_read_while_the_game_is_followed(self):
        """Two of `_quit_look`'s guards, each alone: today's code reads nothing with the game
        unfollowed past the first read, and writes `ended` only for a quit, so these states are
        made by hand."""
        svc = self.make()
        self.follow(svc)
        with svc._lock:
            svc.game_running = False                     # not followed: a quit read now is not live news
            self.inst.write_log(quit_line(time.time()), mode="ab")
            svc._read(config.READ_BUDGET)
        self.assertEqual(svc.reader.state.session["ended"]["how"], "quit")
        self.assertEqual(svc.status()["window"]["after_quit"], {"watching": False, "last": "nothing yet"})
        svc2 = self.make()
        self.follow(svc2)
        svc2.reader.state.session["ended"] = {"t": time.time(), "how": "not a quit"}
        svc2._quit_look()
        self.assertEqual(svc2.status()["window"]["after_quit"], {"watching": False, "last": "nothing yet"})
        svc2.reader.state.session["ended"] = {"t": time.time(), "how": "quit"}
        svc2._quit_look()                                # the same place, a quit: watched
        self.assertTrue(svc2.status()["window"]["after_quit"]["watching"])

    def test_a_second_quit_of_one_session_is_a_new_quit(self):
        """Review T176, F4: the dedupe key is (session id, log time). The same quit read again starts
        nothing; a second quit line of the same session starts a watch of its own."""
        svc = self.make(post=False)
        self.follow(svc)
        self.quit_now(svc)
        self.assertEqual(svc.after_quit._n, 1)
        svc.tick()
        self.assertEqual(svc.after_quit._n, 1, "the same quit again: no new watch")
        sid = svc.reader.state.session["id"]
        time.sleep(0.05)                                 # another millisecond in the log
        self.quit_now(svc)
        self.assertEqual(svc.reader.state.session["id"], sid, "the same session")
        self.assertEqual(svc.after_quit._n, 2)

    def test_the_windows_stop_ends_a_watch(self):
        svc = self.make(post=False)
        self.follow(svc)
        self.quit_now(svc)
        thread = svc.after_quit._watch["thread"]
        self.assertTrue(thread.is_alive())
        svc.gamewin.stop()                               # what the service's stop calls
        thread.join(5)
        self.assertFalse(thread.is_alive(), "the watch ended with the service")
        self.assertIn("ended before its time", svc.status()["window"]["after_quit"]["last"])

    def test_under_the_fence_no_look_finds_the_real_launcher_or_game(self):
        s = ts.settings()                                # the real names, as the defaults give them
        svc = Service(self.inst.data, self.inst.log, s, probe=ts.Probe(False), names=lib.NAMES)
        self.addCleanup(svc.close)
        self.assertEqual(svc.after_quit.launcher, service.FENCED_LAUNCHER)
        self.assertEqual(svc.after_quit.game, service.FENCED_GAME)
        look = winutil.launcher_look(svc.after_quit.launcher, svc.after_quit.game)
        self.assertEqual((look["launcher_pids"], look["game_pids"], look["windows"]), ((), (), []))


# ---------------------------------------------------------------------------- stage L1's timing, with a real stand-in

class RefusingApi:
    """Plan T452 W-R14: `winutil`'s handle API with every open refused (access denied)."""

    def __getattr__(self, name):
        return getattr(winutil, name)

    def open_to_wait(self, pid):
        return None, 5


E_LINE = "window: the RSI Launcher's last process ended (3 watched, the first of them "


class LauncherExitTiming(LWCase):
    """Plan T452 W-R12 to W-R14 (review F2), rewritten from T191's (which ran the service's turns on a
    simulated clock and pinned the exit 5 to 10 s after the launcher's end, two looks): a real service
    **in its own thread on the real clock** (`ts.run_in_thread`), its real look at the process list
    (`service.ProcessProbe`), three stand-in launcher processes (this Python under another name, ended
    through the handles this test holds), and a stand-in window (test_window_game's, with Chromium's
    singleton window titled with a temporary profile folder). process_check_seconds is 10 and the
    window's LAUNCHER_LOOK_SECONDS 30 (set before the loop starts), so no look by the clock can fall in
    the measured second: only the wait on the launcher's processes can make the close come in time.

    How it is timed: each mark of the window is stamped with `time.monotonic()` in this process (the
    service's); the test waits for a game check to have just run (the next is about 10 s away), ends
    two of the three stand-ins and sees no `launcher gone` mark for 0.5 s, reads `t0` and ends the
    third. The `window close asked` mark must come at most 1.0 s after `t0`, after a `launcher gone`
    mark with `waited` true, and line E must be in the log. The stand-in window's WM_CLOSE file must
    appear (within 5 s, not timed)."""

    def make(self, with_game="always", game=None, look=30.0, refuse=False):
        import test_window_game as tw                  # its stand-in window; imported here, not at the top
        inst = h.Instance()
        self.addCleanup(inst.cleanup)
        inst.write_log(h.log_bytes())
        self.inst = inst
        self.fake = tw.StandIns(inst.dir)
        self.addCleanup(self.fake.cleanup)
        self.profile = inst.dir / "profile"
        s = ts.settings(game_process=game.name if game else self.game, process_check_seconds=10.0, port=inst.port,
                        poll_seconds=0.25, retry_ms=500, state_save_seconds=2.0)
        s["window"] = dict(config.DEFAULTS["window"])
        s["window"].update({"close_with_launcher": True, "launcher_process": launcher_name(), "profile": str(self.profile),
                            "browser": str(self.fake.program), "with_game": with_game,     # the stand-in, named
                            "close_after_game_minutes": 5.0})
        svc = Service(inst.data, inst.log, s, names=lib.NAMES)
        self.addCleanup(svc.close)                     # its log let go even when make() fails below (review T452-W)
        self.assertIsInstance(svc.probe, service.ProcessProbe)
        self.assertEqual(svc.probe.launcher, launcher_name())
        svc.gamewin.launcher = self.fake.launcher
        svc.gamewin.monitors = lambda: tw.DISPLAYS[1]
        svc.gamewin.LAUNCHER_LOOK_SECONDS = look
        self.assertIsNotNone(svc.gamewin.end_watch)
        if refuse:
            svc.gamewin.end_watch.api = RefusingApi()
        self.marks = []
        svc.gamewin._on_event = lambda what, fields: self.marks.append((time.monotonic(), what, dict(fields)))
        self.checks = []
        real = svc.probe.running

        def running():
            r = real()
            self.checks.append(time.monotonic())
            return r
        svc.probe.running = running
        t, out = ts.run_in_thread(svc)
        self.addCleanup(self.stop_service, svc, t)
        self.assertTrue(h.wait_until(lambda: service.port_answering(inst.port), 15), "the service answers")
        self.assertTrue(h.wait_until(lambda: self.checks, 15), "the service has looked")
        return svc

    def stop_service(self, svc, t):
        svc.request_stop()
        t.join(30)
        if t.is_alive():
            raise AssertionError("the in-process service did not stop")

    def log_text(self):
        p = self.inst.data / "service.log"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    def launchers(self, n=3):
        return [self.start([{"name": "main", "show": "hidden"}]) for _ in range(n)]

    def end(self, s):
        s.proc.terminate()                                         # through the handle this test holds
        s.proc.wait(10)

    def marks_of(self, what):
        return [(t, f) for t, w, f in self.marks if w == what]

    def watched(self, svc, n, seconds=15.0):
        self.assertTrue(h.wait_until(lambda: svc.gamewin.status()["launcher"]["watched"] == n, seconds, 0.02),
                        svc.gamewin.status())

    def owned(self, svc):
        self.assertTrue(h.wait_until(lambda: svc.gamewin.status()["own"] is not None, 20), svc.gamewin.status())
        proc = self.fake.procs[-1]
        self.fake.wait(proc, "window")
        return proc

    def measure(self, svc, ls, also=None, watched=3, bound=1.0):
        """After a fresh game check: end two of the launchers, nothing for 0.5 s, then `t0` and the
        third (and `also()` first, in the same moment). Returns the mark's delay and the marks."""
        n = len(self.checks)
        self.assertTrue(h.wait_until(lambda: len(self.checks) > n, 15, 0.01), "a game check")
        for s in ls[:-1]:
            self.end(s)
        time.sleep(0.5)
        self.assertEqual(self.marks_of("launcher gone"), [], "the last process still runs: no exit")
        if watched:
            self.assertEqual(svc.gamewin.status()["launcher"]["watched"], 1)
        t0 = time.monotonic()
        if also is not None:
            also()
        self.end(ls[-1])
        self.assertTrue(h.wait_until(lambda: self.marks_of("window close asked"), 12, 0.01),
                        "no close asked within 12 s of the launcher's end")
        asked_t, asked = self.marks_of("window close asked")[0]
        took = asked_t - t0
        self.assertLessEqual(took, bound, "the close asked %.3f s after the launcher's end" % took)
        gone = self.marks_of("launcher gone")
        self.assertEqual(len(gone), 1, self.marks)
        self.assertLessEqual(gone[0][0], asked_t)
        return took, gone[0][1], asked

    def test_the_close_is_asked_within_a_second_of_the_launchers_end(self):
        """(a): the game not running; the window the service opened."""
        ls = self.launchers()
        g = self.game_process()
        svc = self.make(game=g)
        g.start()                                                  # after the service's start: it opens the window
        proc = self.owned(svc)
        g.stop()
        self.assertTrue(h.wait_until(lambda: not svc.game_running and svc.gamewin.status()["close_due"], 15))
        self.watched(svc, 3)
        took, gone, asked = self.measure(svc, ls)
        self.assertEqual(gone, {"waited": True})
        self.assertEqual(asked, {"why": "launcher", "windows": 1, "own": True, "in_use": False})
        self.assertTrue(h.wait_until(lambda: E_LINE in self.log_text(), 5), self.log_text())
        self.fake.wait(proc, "closed", 5)
        self.watched(svc, 0, 5)
        print("\nT452 timing (a): %.3f s" % took, file=sys.stderr)

    def test_within_a_second_when_the_game_ends_in_the_same_moment(self):
        """(b): the stand-in game ended with the launcher's last process; line L2 is never written."""
        ls = self.launchers()
        g = self.game_process()
        svc = self.make(game=g)
        g.start()                                                  # after the service's start: it opens the window
        proc = self.owned(svc)
        self.watched(svc, 3)
        took, gone, asked = self.measure(svc, ls, also=g.stop)
        self.assertEqual(gone, {"waited": True})
        self.assertEqual(asked["own"], True)
        log = self.log_text()
        self.assertNotIn("the game still runs", log)
        self.assertIn("window: the RSI Launcher has exited: the dashboard window, if one is open, is asked to close now, "
                      "in place of the close set for the game's exit\n", log)
        self.assertTrue(h.wait_until(lambda: E_LINE in self.log_text(), 5))
        self.fake.wait(proc, "closed", 5)
        print("\nT452 timing (b): %.3f s" % took, file=sys.stderr)

    def test_within_a_second_for_a_window_the_service_did_not_open(self):
        """(c): a window the test started before the service (a restarted service, the shortcut)."""
        ls = self.launchers()
        svc = None
        import test_window_game as tw
        holder = tw.StandIns(self.dir)
        self.addCleanup(holder.cleanup)
        svc = self.make(with_game="off")
        old = holder.start_other(self.profile, self.inst.port, page=True)
        self.watched(svc, 3)
        took, gone, asked = self.measure(svc, ls)
        self.assertEqual(gone, {"waited": True})
        self.assertEqual(asked, {"why": "launcher", "windows": 1, "own": False, "in_use": False})
        self.assertTrue(h.wait_until(lambda: E_LINE in self.log_text(), 5))
        holder.wait(old, "closed", 5)
        self.assertEqual(self.fake.launched, [])
        print("\nT452 timing (c): %.3f s" % took, file=sys.stderr)

    def test_a_close_and_restart_asks_the_window_at_the_close(self):
        """Case 9: the launcher's last process ends and a new one starts seconds later: the window
        is asked at the close (the 5 s ride-through is gone, plan D-1)."""
        ls = self.launchers(1)
        svc = self.make(with_game="off")
        import test_window_game as tw
        holder = tw.StandIns(self.dir)
        self.addCleanup(holder.cleanup)
        old = holder.start_other(self.profile, self.inst.port, page=True)
        self.watched(svc, 1)
        t0 = time.monotonic()
        self.end(ls[0])
        time.sleep(1.5)                                            # the launcher again 1.5 s later (3.4 s was seen)
        again = self.launchers(1)
        self.assertTrue(h.wait_until(lambda: self.marks_of("window close asked"), 12, 0.01))
        self.assertLessEqual(self.marks_of("window close asked")[0][0] - t0, 1.0, "asked at the close, not after the restart")
        holder.wait(old, "closed", 5)
        self.assertTrue(h.wait_until(lambda: svc.gamewin.status()["launcher"]["running"], 15), "armed again")
        self.watched(svc, 1)
        self.end(again[0])

    def test_every_open_refused_the_looks_take_the_exit(self):
        """W-R14, case 16: with every open refused (access denied) the watch holds nothing, and the
        looks (here every 0.5 s) take the exit: at most 0.5 s plus 1.0 s after the end, `waited`
        false, no line E, the "could not be opened" line once for the three."""
        ls = self.launchers()
        svc = self.make(with_game="off", look=0.5, refuse=True)
        import test_window_game as tw
        holder = tw.StandIns(self.dir)
        self.addCleanup(holder.cleanup)
        old = holder.start_other(self.profile, self.inst.port, page=True)
        self.assertTrue(h.wait_until(lambda: "could not be opened to wait for its end" in self.log_text(), 15))
        took, gone, asked = self.measure(svc, ls, watched=None, bound=1.5)
        self.assertEqual(gone, {"waited": False})
        log = self.log_text()
        self.assertNotIn("the RSI Launcher's last process ended", log)
        self.assertEqual(log.count("could not be opened to wait for its end (access denied): it is looked for every "
                                   "5 s instead"), 1, log)
        holder.wait(old, "closed", 5)


class TheSetting(unittest.TestCase):
    def test_true_or_false_and_anything_else_is_false_with_a_note(self):
        self.assertIs(config.DEFAULTS["window"]["close_launcher_after_quit"], False)
        for value, want, noted in ((True, True, False), (False, False, False), ("yes", False, True), (1, False, True),
                                   (None, False, True)):
            notes = []
            ok, out = config._check("window", config.DEFAULTS["window"], {"close_launcher_after_quit": value}, notes)
            self.assertTrue(ok)
            self.assertIs(out["close_launcher_after_quit"], want, value)
            self.assertEqual(bool(notes), noted, (value, notes))
        w = window.LauncherWatch({"window": {"close_launcher_after_quit": "true"}}, live=True,
                                 log=logging.getLogger("scdash-test-lw-setting"), launcher="a.exe", game="b.exe")
        self.assertFalse(w.post, "only true posts")

    def test_the_example_config_names_it_false(self):
        example = json.loads((lib.DASHBOARD / "config.example.json").read_text(encoding="utf-8"))
        self.assertIs(example["window"]["close_launcher_after_quit"], False)
        self.assertIn("close_launcher_after_quit", example["_window"])


if __name__ == "__main__":
    unittest.main()
