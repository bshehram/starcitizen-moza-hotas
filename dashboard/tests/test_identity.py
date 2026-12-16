"""Plan T627 (stage B1): the taskbar identity of the dashboard's window and its shortcut.

Edge gives the dashboard's app window an AppUserModelID of its own making; `scdash.py shortcut` reads
it from the open window (`window.app_identity`, through `winutil.window_app_ids`) and writes the same
string on the shortcut (`winutil.write_shortcut(app_id=)`), so a button pinned from the shortcut and
the window are one taskbar button; `scdash.py status` says whether they are (`window.taskbar_state`).
The page declares the shortcut's art as its icon (`window.icon_link`, written by `make_icon.py`).

No test starts a browser or shows a window anyone can see. The windows read here belong to a stand-in
process this module starts (`STAND_IN`): one pixel, far off every display, disabled, tool windows
(no taskbar button), cloaked, shown with `SW_SHOWNOACTIVATE`, so never activated and never the
foreground. The stand-in sets an id on its own windows, which a process may do for its own window;
scdash only reads (C-R1). Shortcuts are written in temporary folders only. Requirements C-R3 to C-R6
and D-R1 to D-R4 of the plan (`.claude/scbot/notes/T627/PLAN.md` section 5) each have a class here.

Run: python -m unittest discover -s dashboard/tests -p "test_identity.py"
"""
import base64
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import scdash_testlib as lib
import test_service_helpers as h
from scdash import service, window, winutil

ICO = lib.DASHBOARD / "scdash.ico"
PAGE = lib.DASHBOARD / "web" / "index.html"
DASH_ID = "MSEdge.127.0.0.1_/.browser.Default"              # PLAN section 7 item 4, the two ids
GUIDE_ID = "MSEdge._/C:/Progrindex.html.guide.Default"
PERCENT_ID = "MSEdge.127.0.0.1_/a%20b.t627-x.Default"         # "/", "_", "%" and dots together
LINE_RE = re.compile(r'^<link rel="icon" type="image/x-icon" href="data:image/x-icon;base64,([A-Za-z0-9+/=]+)">$')


def frames_of(data):
    """{size: frame bytes} of an ICO, and the directory's entries."""
    _r, _k, count = struct.unpack_from("<HHH", data, 0)
    out, entries = {}, []
    for i in range(count):
        e = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        entries.append(e)
        out[e[0] or 256] = data[e[7]:e[7] + e[6]]
    return out, entries


def make_ico(blobs):
    """An ICO of (size, bytes) frames, laid out as any writer would."""
    head = struct.pack("<HHH", 0, 1, len(blobs))
    off = 6 + 16 * len(blobs)
    entries, body = b"", b""
    for size, blob in blobs:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(blob), off + len(body))
        body += blob
    return head + entries + body


def load_cli():
    spec = importlib.util.spec_from_file_location("scdash_cli_identity_test", str(h.SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_make_icon():
    spec = importlib.util.spec_from_file_location("scdash_make_icon_test", str(lib.DASHBOARD / "make_icon.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------- C-R3: the shortcut's id

@unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
class ShortcutId(unittest.TestCase):
    """`write_shortcut(app_id=X)` then `read_shortcut` gives X exactly; None gives None; a refused id
    raises OSError and leaves no file changed."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scdash-identity-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.target = Path(sys.executable)

    def write(self, name, app_id, **kw):
        path = self.tmp / name
        winutil.write_shortcut(path, self.target, '"C:\\x y\\scdash.py" open', workdir=str(self.tmp),
                               description="a test", icon=(str(ICO), 0), app_id=app_id, **kw)
        return path

    def test_the_two_ids_and_one_with_percent_round_trip_exactly(self):
        for i, app_id in enumerate((DASH_ID, GUIDE_ID, PERCENT_ID, "x" * winutil.APP_ID_MAX)):
            with self.subTest(app_id=app_id):
                lnk = winutil.read_shortcut(self.write("id%d.lnk" % i, app_id))
                self.assertEqual(lnk["app_id"], app_id)
                self.assertEqual(lnk["arguments"], '"C:\\x y\\scdash.py" open', "the other fields as before")
                self.assertEqual(os.path.normcase(lnk["icon"][0]), os.path.normcase(str(ICO)))
                self.assertEqual(os.path.normcase(lnk["target"]), os.path.normcase(str(self.target)))

    def test_none_writes_no_id_and_replaces_one(self):
        path = self.write("a.lnk", None)
        self.assertIsNone(winutil.read_shortcut(path)["app_id"])
        self.write("a.lnk", DASH_ID)
        self.assertEqual(winutil.read_shortcut(path)["app_id"], DASH_ID)
        self.write("a.lnk", GUIDE_ID)
        self.assertEqual(winutil.read_shortcut(path)["app_id"], GUIDE_ID, "a new id over an old one")
        self.write("a.lnk", None)
        self.assertIsNone(winutil.read_shortcut(path)["app_id"], "a link written again without an id has none")

    def test_refused_ids_raise_and_change_no_file(self):
        kept = self.write("kept.lnk", DASH_ID)
        before = kept.read_bytes()
        bad = ("", "x" * (winutil.APP_ID_MAX + 1), "MSEdge.a b", "MSEdge.a\x01b", "MSEdge.a\tb", "a\x7fb",
               "a\u0085b", b"MSEdge.x", 5)
        for app_id in bad:
            with self.subTest(app_id=app_id):
                with self.assertRaises(OSError):
                    self.write("new.lnk", app_id)
                self.assertFalse((self.tmp / "new.lnk").exists(), "nothing written")
                with self.assertRaises(OSError):
                    self.write("kept.lnk", app_id)
                self.assertEqual(kept.read_bytes(), before, "the file there is unchanged")

    def test_a_link_with_no_id_reads_none(self):
        # A link written the way scdash wrote them before T627 has no id at all.
        path = self.write("plain.lnk", None)
        self.assertIn("app_id", winutil.read_shortcut(path))
        self.assertIsNone(winutil.read_shortcut(path)["app_id"])


# ---------------------------------------------------------------------------- C-R4: the window's id, read

STAND_IN = r'''
import ctypes, json, os, sys, time
from ctypes import wintypes
out, release, spec = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
user32 = ctypes.WinDLL("user32"); kernel32 = ctypes.WinDLL("kernel32"); shell32 = ctypes.WinDLL("shell32")
ole32 = ctypes.WinDLL("ole32")
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]
class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]
class PKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]
class PV(ctypes.Structure):
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("p", ctypes.c_void_p), ("p2", ctypes.c_void_p)]
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                   wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
user32.CreateWindowExW.restype = wintypes.HWND
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
shell32.SHGetPropertyStoreForWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
shell32.SHGetPropertyStoreForWindow.restype = ctypes.c_long
ole32.CLSIDFromString.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(GUID)]
ole32.CoInitializeEx(None, 2)
def guid(text):
    g = GUID(); ole32.CLSIDFromString(text, ctypes.byref(g)); return g
def method(obj, i, *args):
    vt = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *args)(vt[i])
def set_id(hwnd, text):
    # Its own window's id, as a program may set it (SetValue on its own window's store).
    store = ctypes.c_void_p()
    if shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(guid("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")),
                                           ctypes.byref(store)) or not store.value:
        return False
    key = PKEY(guid("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"), 5)
    pv = PV(); buf = None
    if text is not None:
        buf = ctypes.create_unicode_buffer(text); pv.vt = 31; pv.p = ctypes.addressof(buf)
    hr = method(store, 6, ctypes.POINTER(PKEY), ctypes.POINTER(PV))(store, ctypes.byref(key), ctypes.byref(pv))
    method(store, 7)(store)
    ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
        ctypes.cast(store, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[2])(store)
    return hr == 0
def proc(hwnd, msg, wp, lp):
    if msg == 0x0113:
        if os.path.exists(release) or time.monotonic() > end:
            user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, msg, wp, lp)
end = time.monotonic() + 60
wp = WNDPROC(proc)
wc = WNDCLASSW(); wc.lpfnWndProc = wp; wc.hInstance = kernel32.GetModuleHandleW(None)
wc.lpszClassName = "scdashIdentityTest%d" % os.getpid()
user32.RegisterClassW(ctypes.byref(wc))
try:
    dwm = ctypes.WinDLL("dwmapi")
except OSError:
    dwm = None
made, ok = [], []
for w in spec:
    # WS_POPUP | WS_DISABLED; WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE: no taskbar button, never activated.
    hwnd = user32.CreateWindowExW(0x80 | 0x08000000, wc.lpszClassName, "", 0x80000000 | 0x08000000,
                                  -20000, -20000, 1, 1, None, None, wc.hInstance, None)
    if dwm is not None:
        on = ctypes.c_int(1)
        dwm.DwmSetWindowAttribute(wintypes.HWND(hwnd), 13, ctypes.byref(on), 4)     # DWMWA_CLOAK
    if w.get("id") is not None:
        ok.append(set_id(hwnd, w["id"]))
    if w.get("show", True):
        user32.ShowWindow(hwnd, 4)                                                  # SW_SHOWNOACTIVATE
    made.append(hwnd or 0)
user32.SetTimer(None, 1, 50, None)
with open(out + ".part", "w") as f:
    json.dump({"pid": os.getpid(), "hwnds": made, "set": ok}, f)
os.replace(out + ".part", out)
msg = wintypes.MSG()
while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:     # the thread's timer wakes it every 50 ms
    if os.path.exists(release) or time.monotonic() > end:
        break
    user32.DispatchMessageW(ctypes.byref(msg))
for hwnd, w in zip(made, spec):
    if w.get("id") is not None:
        set_id(hwnd, None)                       # cleared before the window goes, as Windows asks
    user32.DestroyWindow(hwnd)
'''


class StandIn:
    """A process of the test's own with the windows `spec` asks for; ended through its own handle."""

    def __init__(self, spec):
        self.dir = Path(tempfile.mkdtemp(prefix="scdash-identity-win-"))
        (self.dir / "standin.py").write_text(STAND_IN, encoding="utf-8")
        self.out, self.release = self.dir / "made.json", self.dir / "release"
        self.proc = subprocess.Popen([sys.executable, str(self.dir / "standin.py"), str(self.out),
                                      str(self.release), json.dumps(spec)], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
        deadline = time.monotonic() + 20
        while not self.out.exists():
            if time.monotonic() > deadline or self.proc.poll() is not None:
                self.close()
                raise AssertionError("the stand-in made no windows")
            time.sleep(0.05)
        self.made = json.loads(self.out.read_text())

    def close(self):
        self.release.write_text("go")
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(10)
        shutil.rmtree(self.dir, True)


@unittest.skipUnless(winutil.IS_WINDOWS, "Windows windows")
class WindowIds(unittest.TestCase):
    """`window_app_ids` gives each visible top-level window of the processes asked for, with the id
    Windows holds for it, None for a window without one; a process with no visible window gives []."""

    def stand_in(self, spec):
        s = StandIn(spec)
        self.addCleanup(s.close)
        return s

    def test_an_id_set_is_read_and_a_window_without_one_reads_none(self):
        s = self.stand_in([{"id": DASH_ID}, {}, {"id": GUIDE_ID, "show": False}])
        self.assertEqual(s.made["set"], [True, True], "the stand-in set its ids")
        pid, hwnds = s.made["pid"], s.made["hwnds"]
        got = winutil.window_app_ids((pid,))
        self.assertEqual(sorted(got, key=lambda w: w["hwnd"]),
                         sorted([{"hwnd": hwnds[0], "pid": pid, "app_id": DASH_ID},
                                 {"hwnd": hwnds[1], "pid": pid, "app_id": None}], key=lambda w: w["hwnd"]),
                         "the hidden window is not listed")
        self.assertEqual(winutil.window_app_ids([pid, 0, 4, True]), got, "0, 4 and a bool are never looked for")
        self.assertEqual(winutil.window_app_ids((pid,)), got, "reading changes nothing")

    def test_a_process_with_no_visible_window_gives_an_empty_list(self):
        s = self.stand_in([{"id": DASH_ID, "show": False}])
        self.assertEqual(winutil.window_app_ids((s.made["pid"],)), [])
        self.assertEqual(winutil.window_app_ids(()), [])
        self.assertEqual(winutil.window_app_ids((0, 4)), [])

    def test_app_identity_reads_the_stand_in_through_the_profile_lookup(self):
        s = self.stand_in([{"id": DASH_ID}, {}])
        with lib.TempDir() as d:
            with mock.patch.object(winutil, "profile_browser", return_value=(s.made["pid"],)):
                got = window.app_identity(d / "profile")
        self.assertEqual(got, {"app_id": DASH_ID, "windows": 2, "hwnd": s.made["hwnds"][0], "why": ""})


# ---------------------------------------------------------------------------- C-R5: one id, and the five states

class Identity(unittest.TestCase):
    """`app_identity` over a fake process lookup and window list: an id only when exactly one distinct
    id is found."""

    def ident(self, pids, windows, profile=None):
        with lib.TempDir() as d:
            with mock.patch.object(winutil, "profile_browser", return_value=pids) as pb, \
                    mock.patch.object(winutil, "window_app_ids", return_value=windows) as wa:
                got = window.app_identity(profile or (d / "profile"))
            return got, pb, wa

    def test_one_id(self):
        got, _pb, wa = self.ident((40,), [{"hwnd": 7, "pid": 40, "app_id": DASH_ID}])
        self.assertEqual(got, {"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""})
        wa.assert_called_once_with((40,))

    def test_one_id_on_two_windows_and_one_without(self):
        got, _pb, _wa = self.ident((40, 41), [{"hwnd": 5, "pid": 40, "app_id": None},
                                              {"hwnd": 7, "pid": 40, "app_id": DASH_ID},
                                              {"hwnd": 9, "pid": 41, "app_id": DASH_ID}])
        self.assertEqual(got, {"app_id": DASH_ID, "windows": 3, "hwnd": 7, "why": ""}, "the first window that has it")

    def test_none(self):
        got, _pb, wa = self.ident((), None)
        self.assertEqual(got, {"app_id": None, "windows": 0, "hwnd": None, "why": window.NO_WINDOW})
        wa.assert_not_called()
        got, _pb, _wa = self.ident((40,), [])
        self.assertEqual(got, {"app_id": None, "windows": 0, "hwnd": None, "why": window.NO_WINDOW})

    def test_two_distinct_ids_give_none(self):
        got, _pb, _wa = self.ident((40,), [{"hwnd": 7, "pid": 40, "app_id": DASH_ID},
                                           {"hwnd": 8, "pid": 40, "app_id": GUIDE_ID}])
        self.assertIsNone(got["app_id"])
        self.assertIsNone(got["hwnd"])
        self.assertEqual(got["windows"], 2)
        self.assertIn("2 different taskbar ids", got["why"])

    def test_windows_with_no_id_or_windows_not_read(self):
        got, _pb, _wa = self.ident((40,), [{"hwnd": 7, "pid": 40, "app_id": None}])
        self.assertEqual((got["app_id"], got["windows"]), (None, 1))
        self.assertIn("none with a taskbar id", got["why"])
        got, _pb, _wa = self.ident((40,), None)
        self.assertIsNone(got["app_id"])
        self.assertIn("could not be read", got["why"])
        with lib.TempDir() as d, mock.patch.object(winutil, "profile_browser", side_effect=OSError("x")):
            got = window.app_identity(d)
        self.assertIn("could not be read (OSError)", got["why"], "a fault is a reason, never a raise")

    def test_the_default_profile_is_never_looked_up_under_the_tests_fence(self):
        self.assertTrue(os.environ.get(window.FENCE_ENV), "the test library sets the fence")
        got, pb, wa = self.ident((40,), [{"hwnd": 7, "pid": 40, "app_id": DASH_ID}], profile=window.profile_dir(None))
        self.assertEqual(got["why"], window.FENCE_LINE)
        self.assertIsNone(got["app_id"])
        pb.assert_not_called()
        wa.assert_not_called()


class States(unittest.TestCase):
    """`taskbar_state`: the five states from a table of inputs, each with its word."""

    ONE = {"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""}
    CLOSED = {"app_id": None, "windows": 0, "hwnd": None, "why": window.NO_WINDOW}
    TWO_IDS = {"app_id": None, "windows": 2, "hwnd": None, "why": "2 different taskbar ids on 2 windows: x"}

    @staticmethod
    def sc(where, app_id, name="SC Dashboard.lnk"):
        return {"where": where, "path": "C:\\somewhere\\%s" % name, "app_id": app_id}

    def test_the_table(self):
        desk, repo = self.sc("Desktop", DASH_ID), self.sc("the repo", DASH_ID)
        rows = [
            (self.ONE, [desk, repo, self.sc("pinned", DASH_ID)], "one", "one button"),
            (self.ONE, [desk, repo], "unpinned", "not pinned yet"),
            (self.ONE, [], "unpinned", "not pinned yet"),
            (self.ONE, [self.sc("Desktop", None), repo], "two", "two buttons"),
            (self.ONE, [desk, self.sc("the repo", GUIDE_ID)], "two", "two buttons"),
            (self.ONE, [desk, repo, self.sc("pinned", GUIDE_ID)], "two", "two buttons"),
            (self.ONE, [desk, repo, self.sc("pinned", None)], "two", "two buttons"),
            (self.ONE, [desk, self.sc("pinned", DASH_ID), self.sc("pinned", GUIDE_ID, "Old.lnk")], "two", "two buttons"),
            (self.CLOSED, [desk, self.sc("the repo", None)], "closed", "not open"),
            (self.CLOSED, [], "closed", "not open"),
            (self.TWO_IDS, [desk], "unknown", self.TWO_IDS["why"]),
            ({"app_id": None, "windows": 0, "hwnd": None, "why": window.FENCE_LINE}, [desk], "unknown",
             window.FENCE_LINE),
            ({}, [desk], "unknown", "could not be read"),
        ]
        for identity, shortcuts, state, word in rows:
            with self.subTest(state=state, shortcuts=shortcuts):
                got = window.taskbar_state(identity, shortcuts)
                self.assertEqual(got["state"], state)
                self.assertIn(word, got["text"])
                self.assertTrue(got["text"].startswith("Taskbar   "))
                self.assertNotIn("\n", got["text"])

    def test_a_pinned_shortcut_with_another_id_is_two_never_one(self):
        got = window.taskbar_state(self.ONE, [self.sc("pinned", "MSEdge.other.Default")])
        self.assertEqual(got["state"], "two")
        self.assertIn("the pinned shortcut (SC Dashboard.lnk) has the id MSEdge.other.Default", got["text"])
        self.assertIn("unpin the old button, pin again", got["text"])

    def test_the_words_name_each_shortcut(self):
        got = window.taskbar_state(self.ONE, [self.sc("Desktop", None), self.sc("the repo", DASH_ID)])
        self.assertEqual(got["text"], "Taskbar   two buttons: the window's id is %s, the Desktop shortcut has no id. "
                                      "Run `shortcut --desktop`, then pin the Desktop shortcut." % DASH_ID)
        got = window.taskbar_state(self.CLOSED, [self.sc("Desktop", DASH_ID), self.sc("the repo", None)])
        self.assertEqual(got["text"], "Taskbar   the window is not open; the Desktop shortcut has the id %s; "
                                      "the repo's shortcut has no id." % DASH_ID)


# ---------------------------------------------------------------------------- C-R6, D-R1, D-R2: the page's icon

class IconLink(unittest.TestCase):
    def test_the_line_holds_an_ico_of_the_16_and_32_frames_unchanged(self):
        data = ICO.read_bytes()
        line = window.icon_link(data)
        m = LINE_RE.match(line)
        self.assertTrue(m, line[:80])
        small = base64.b64decode(m.group(1))
        got, entries = frames_of(small)
        source, _ = frames_of(data)
        self.assertEqual(list(got), [16, 32])
        self.assertEqual(got[16], source[16])
        self.assertEqual(got[32], source[32])
        self.assertEqual(struct.unpack_from("<HHH", small, 0), (0, 1, 2))
        self.assertEqual(len(small), 6 + 32 + len(source[16]) + len(source[32]), "nothing else in it")
        self.assertEqual([e[4:6] for e in entries], [(1, 32), (1, 32)], "stage P's form g")
        self.assertEqual(list(frames_of(base64.b64decode(LINE_RE.match(window.icon_link(data, (32,))).group(1)))[0]),
                         [32])

    def test_refusals(self):
        png = b"\x89PNG\r\n\x1a\n" + b"x" * 20
        good = make_ico([(16, png), (32, png)])
        for bad in (b"", b"hello", b"\x00\x00\x02\x00\x01\x00" + b"\x00" * 16, good[:30], "text", None):
            with self.subTest(bad=bad[:8] if bad else bad):
                with self.assertRaises(ValueError):
                    window.icon_link(bad)
        with self.assertRaises(ValueError):
            window.icon_link(good, (16, 24))                     # a size missing
        with self.assertRaises(ValueError):
            window.icon_link(good, ())
        with self.assertRaises(ValueError):
            window.icon_link(make_ico([(16, png), (32, b"BM" + b"\x00" * 30)]))   # a frame not a PNG
        self.assertTrue(window.icon_link(good).startswith('<link rel="icon"'))


class PageLine(unittest.TestCase):
    """D-R1, D-R2: the page's one icon line is exactly `window.icon_link` of the committed `.ico`
    (no Pillow needed); `make_icon.py` writes it as bytes, line endings kept."""

    def page_lines(self):
        return PAGE.read_bytes().decode("utf-8").splitlines()

    def test_the_page_declares_the_shortcuts_art(self):
        lines = [ln for ln in self.page_lines() if 'rel="icon"' in ln]
        self.assertEqual(len(lines), 1, "one icon line")
        self.assertEqual(lines[0], window.icon_link(ICO.read_bytes()),
                         "the page's icon line is not window.icon_link of dashboard/scdash.ico: run "
                         "python dashboard/make_icon.py")

    def test_the_writer_replaces_the_one_line_and_keeps_the_endings(self):
        mk = load_make_icon()
        ico = ICO.read_bytes()
        line = window.icon_link(ico).encode("ascii")
        for nl in (b"\r\n", b"\n"):
            page = nl.join([b"<head>", b'  <link rel="icon" href="data:,">', b"<title>x</title>", b""])
            want = nl.join([b"<head>", b"  " + line, b"<title>x</title>", b""])
            with self.subTest(nl=nl):
                self.assertEqual(mk.page_with_icon(page, ico), want)
                self.assertEqual(mk.page_with_icon(want, ico), want, "a second run changes nothing")
        for page in (b"<head></head>\n", b'<link rel="icon" a>\n<link rel="icon" b>\n'):
            with self.assertRaises(ValueError):
                mk.page_with_icon(page, ico)
        with lib.TempDir() as d:
            p = d / "index.html"
            p.write_bytes(b'<head>\r\n<link rel="icon" href="data:,">\r\n</head>\r\n')
            self.assertTrue(mk.write_page_line(p, ICO))
            self.assertFalse(mk.write_page_line(p, ICO), "the file is left alone the second time")
            self.assertEqual(p.read_bytes(), b"<head>\r\n" + line + b"\r\n</head>\r\n")

    def test_make_icon_imports_no_pillow_to_write_the_line(self):
        code = (lib.DASHBOARD / "make_icon.py").read_text(encoding="utf-8")
        top = [ln for ln in code.splitlines() if ln.startswith(("import ", "from "))]
        self.assertFalse([ln for ln in top if "PIL" in ln], top)


# ---------------------------------------------------------------------------- D-R3: `scdash.py shortcut`

@unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
class ShortcutCommand(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cli = load_cli()

    def run_shortcut(self, identity, folder, *more):
        out = io.StringIO()
        with mock.patch.object(window, "app_identity", return_value=identity) as ai, contextlib.redirect_stdout(out):
            code = self.cli.main(["shortcut", "--folder", str(folder)] + list(more))
        ai.assert_called_once()
        return code, out.getvalue()

    def test_with_an_id_the_shortcut_carries_it(self):
        with lib.TempDir() as d:
            code, text = self.run_shortcut({"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""}, d)
            self.assertEqual(code, 0, text)
            self.assertIn("Taskbar identity: %s" % DASH_ID, text)
            self.assertEqual(winutil.read_shortcut(d / "SC Dashboard.lnk")["app_id"], DASH_ID)

    def test_without_an_id_exit_3_no_id_and_the_next_step(self):
        with lib.TempDir() as d:
            self.run_shortcut({"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""}, d)
            code, text = self.run_shortcut({"app_id": None, "windows": 0, "hwnd": None, "why": window.NO_WINDOW}, d)
            self.assertEqual(code, 3, text)
            self.assertTrue((d / "SC Dashboard.lnk").is_file(), "still written")
            self.assertIsNone(winutil.read_shortcut(d / "SC Dashboard.lnk")["app_id"], "the old id is gone")
            self.assertIn(window.NO_WINDOW, text)
            self.assertIn("Open the window (`scdash.py open`), run `shortcut` again, then pin.", text)
            self.assertNotIn("Taskbar identity", text)

    def test_the_desktop_copy_carries_it_too(self):
        desktop = Path(lib.TEST_DESKTOP)
        self.addCleanup(lambda: (desktop / "SC Dashboard.lnk").unlink(missing_ok=True))
        with lib.TempDir() as d:
            code, text = self.run_shortcut({"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""}, d, "--desktop")
            self.assertEqual(code, 0, text)
            self.assertEqual(winutil.read_shortcut(desktop / "SC Dashboard.lnk")["app_id"], DASH_ID)
            code, text = self.run_shortcut({"app_id": None, "windows": 0, "hwnd": None, "why": window.NO_WINDOW},
                                           d, "--desktop")
            self.assertEqual(code, 3, text)
            self.assertIn("run `shortcut --desktop` again", text)
            self.assertIsNone(winutil.read_shortcut(desktop / "SC Dashboard.lnk")["app_id"])


# ---------------------------------------------------------------------------- D-R4: `scdash.py status`

@unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
class LibraryFence(unittest.TestCase):
    def test_the_library_fences_the_pins_and_the_repo_shortcut(self):
        """Review T635, F1: every test process lists an empty folder of pins and looks for the repo's
        shortcut in a temporary folder, never the user's or the checkout's."""
        self.assertTrue(os.environ.get(lib.PINS_ENV))
        self.assertTrue(os.environ.get(lib.REPO_SHORTCUT_ENV))
        self.assertEqual(lib.REPO_SHORTCUT_ENV, load_cli().REPO_SHORTCUT_ENV)
        self.assertEqual(lib.PINS_ENV, winutil.PINS_ENV)
        for folder in (lib.TEST_PINS, lib.TEST_REPO_SHORTCUT):
            self.assertNotEqual(Path(folder).resolve(), lib.DASHBOARD.resolve())
            self.assertFalse(str(Path(folder).resolve()).lower().startswith(str(lib.DASHBOARD.parent.resolve()).lower()))
        self.assertEqual(winutil.taskbar_pins(), [])     # the library's own folder holds nothing
        r = subprocess.run([sys.executable, "-c", "import os, sys; print(os.environ.get(sys.argv[1], ''), "
                            "os.environ.get(sys.argv[2], ''), sep='|')", lib.PINS_ENV, lib.REPO_SHORTCUT_ENV],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "%s|%s" % (lib.TEST_PINS, lib.TEST_REPO_SHORTCUT))


class StatusLine(unittest.TestCase):
    """One `Taskbar` line in each state, running or not, and a reader that raises leaves the exit code."""

    @classmethod
    def setUpClass(cls):
        cls.cli = load_cli()

    def setUp(self):
        self.pins = Path(tempfile.mkdtemp(prefix="scdash-identity-pins-"))
        self.addCleanup(shutil.rmtree, self.pins, True)
        self.desktop = Path(lib.TEST_DESKTOP)
        self.addCleanup(lambda: (self.desktop / "SC Dashboard.lnk").unlink(missing_ok=True))
        # Review T635, F1: the repo's own shortcut is looked for in a folder of the test's, never in the
        # checkout's dashboard/ (main's holds a git-ignored one with no id).
        self.repo = Path(tempfile.mkdtemp(prefix="scdash-identity-repo-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        env = mock.patch.dict(os.environ, {winutil.PINS_ENV: str(self.pins),
                                           self.cli.REPO_SHORTCUT_ENV: str(self.repo)})
        env.start()
        self.addCleanup(env.stop)

    def link(self, path, app_id, script=None):
        winutil.write_shortcut(path, sys.executable, '"%s" open' % (script or h.SCRIPT.resolve()), app_id=app_id)

    def status(self, identity, running=True, patches=None):
        from scdash import task
        data = tempfile.mkdtemp(prefix="scdash-identity-status-")
        self.addCleanup(shutil.rmtree, data, True)
        if running:
            info = {"healthy": True, "hung": False, "port": 47999, "run": {"pid": 4242}, "lock_held": True,
                    "port_user": "scdash", "port_note": None, "health": {"pid": 4242}}
        else:
            info = {"healthy": False, "hung": False, "port": 47999, "run": None, "lock_held": False,
                    "port_user": None, "port_note": None, "health": None}
        out = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(service, "instance_info", return_value=info))
            stack.enter_context(mock.patch.object(service, "instance_status", return_value={"mode": "live", "uptime_s": 5}))
            stack.enter_context(mock.patch.object(task, "autostart", return_value={}))
            stack.enter_context(mock.patch.object(self.cli, "_autostart_words", return_value="(not looked at)"))
            stack.enter_context(mock.patch.object(window, "app_identity", **(
                {"side_effect": identity} if isinstance(identity, Exception) else {"return_value": identity})))
            for (obj, name), how in (patches or {}).items():
                stack.enter_context(mock.patch.object(obj, name, **how))
            stack.enter_context(contextlib.redirect_stdout(out))
            code = self.cli.main(["status", "--data", data])
        text = out.getvalue()
        return code, [ln for ln in text.splitlines() if "Taskbar" in ln], text

    def test_each_state_prints_one_line(self):
        one = {"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""}
        closed = {"app_id": None, "windows": 0, "hwnd": None, "why": window.NO_WINDOW}
        two_ids = {"app_id": None, "windows": 2, "hwnd": None, "why": "2 different taskbar ids on 2 windows"}
        self.link(self.desktop / "SC Dashboard.lnk", DASH_ID)
        self.link(self.pins / "Brave.lnk", None, script="C:\\elsewhere\\brave.py")   # not ours: left out
        cases = [(one, "unpinned", "not pinned yet"), (closed, "closed", "not open"),
                 (two_ids, "unknown", "not known: 2 different")]
        for identity, state, word in cases:
            for running in (True, False):
                with self.subTest(state=state, running=running):
                    code, lines, text = self.status(identity, running)
                    self.assertEqual(code, 0)
                    self.assertEqual(len(lines), 1, text)
                    self.assertTrue(lines[0].startswith("  Taskbar   "), lines)
                    self.assertIn(word, lines[0])
        self.link(self.pins / "SC Dashboard.lnk", DASH_ID)
        code, lines, text = self.status(one)
        self.assertEqual((code, len(lines)), (0, 1), text)
        self.assertIn("one button", lines[0])
        self.link(self.pins / "SC Dashboard.lnk", None)
        code, lines, text = self.status(one)
        self.assertEqual((code, len(lines)), (0, 1), text)
        self.assertIn("two buttons", lines[0])
        self.assertIn("the pinned shortcut (SC Dashboard.lnk) has no id", lines[0])

    def test_the_repo_shortcut_is_read_from_its_folder(self):
        """Review T635, F1: `status` reads the repo's shortcut from `_repo_shortcut_folder()`, the
        test's folder here: one with no id there makes two buttons; the checkout's own is never read."""
        one = {"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""}
        self.assertEqual(self.cli._repo_shortcut_folder(), self.repo)
        self.link(self.desktop / "SC Dashboard.lnk", DASH_ID)
        code, lines, text = self.status(one)
        self.assertEqual((code, len(lines)), (0, 1), text)
        self.assertIn("not pinned yet", lines[0])
        self.link(self.repo / "SC Dashboard.lnk", None)
        code, lines, text = self.status(one)
        self.assertEqual((code, len(lines)), (0, 1), text)
        self.assertIn("two buttons", lines[0])
        self.assertIn("the repo's shortcut has no id", lines[0])

    def test_a_reader_that_raises_leaves_the_exit_code(self):
        self.link(self.desktop / "SC Dashboard.lnk", DASH_ID)
        one = {"app_id": DASH_ID, "windows": 1, "hwnd": 7, "why": ""}
        for running in (True, False):
            base, _lines, _text = self.status(one, running)
            for patches in ({(winutil, "read_shortcut"): {"side_effect": OSError("broken link")}},
                            {(winutil, "taskbar_pins"): {"side_effect": RuntimeError("x")}},
                            {(window, "taskbar_state"): {"side_effect": KeyError("x")}}):
                with self.subTest(running=running, patches=list(patches)):
                    code, lines, text = self.status(one, running, patches)
                    self.assertEqual(code, base)
                    self.assertEqual(len(lines), 1, text)
                    self.assertRegex(lines[0], r"^  Taskbar   could not be read \((OSError|RuntimeError|KeyError)\)$")
            code, lines, text = self.status(OSError("COM"), running)
            self.assertEqual((code, len(lines)), (base, 1), text)
            self.assertIn("not known: it could not be read (OSError)", lines[0])

    def test_the_arguments_match(self):
        script = h.SCRIPT.resolve()
        self.assertTrue(self.cli._names_open('"%s" open' % script, script))
        self.assertTrue(self.cli._names_open('"%s" open' % str(script).upper(), script))
        self.assertFalse(self.cli._names_open('"%s" status' % script, script))
        self.assertFalse(self.cli._names_open('"%s.bak" open' % script, script))
        self.assertFalse(self.cli._names_open('', script))
        self.assertFalse(self.cli._names_open('"unclosed open', script))


# ---------------------------------------------------------------------------- C-R1, C-R2: read, list, never write

class ReadOnly(unittest.TestCase):
    """By reading the code: the only `SetValue` and `Commit` are the shortcut writer's, the window's
    store is opened in one place, nothing writes under the pins folder, `show_window` does what it
    says (with user32 faked: no window is touched)."""

    CODE = (lib.DASHBOARD / "scdash" / "winutil.py").read_text(encoding="utf-8")

    def body(self, name):
        start = self.CODE.index("def %s(" % name)
        nxt = self.CODE.find("\ndef ", start + 1)
        return self.CODE[start:nxt if nxt > 0 else None]

    def test_set_value_and_commit_only_in_the_shortcut_writer(self):
        code_lines = [ln.split("#", 1)[0] for ln in self.CODE.splitlines()]
        writes = [ln for ln in code_lines if re.search(r"_com_method\(store, [67]\b", ln)]
        self.assertEqual(len(writes), 2, writes)
        for ln in writes:
            self.assertIn(ln.strip(), self.body("write_shortcut"))
        reads = [ln for ln in code_lines if "_shell32.SHGetPropertyStoreForWindow(" in ln]
        self.assertEqual(len(reads), 1, reads)
        self.assertIn(reads[0].strip(), self.body("_window_app_id"))

    def test_nothing_writes_under_the_pins_folder(self):
        body = self.body("taskbar_pins")
        for word in ("write", "unlink", "mkdir", "rename", "replace", "open(", "copy"):
            self.assertNotIn(word, body.split('"""', 2)[2])
        for f in sorted((lib.DASHBOARD / "scdash").glob("*.py")) + [h.SCRIPT]:
            text = f.read_text(encoding="utf-8")
            if "User Pinned" in text:
                self.assertEqual(f.name, "winutil.py")

    @unittest.skipUnless(winutil.IS_WINDOWS, "user32")
    def test_show_window_restores_then_asks_for_the_foreground(self):
        class User32:
            def __init__(self, iconic, took):
                self.calls, self.iconic, self.took = [], iconic, took

            def IsIconic(self, hwnd):
                self.calls.append(("IsIconic", hwnd))
                return self.iconic

            def ShowWindow(self, hwnd, how):
                self.calls.append(("ShowWindow", hwnd, how))
                return 1

            def SetForegroundWindow(self, hwnd):     # noqa: N802 - user32's name, on a fake
                self.calls.append(("Foreground", hwnd))
                return self.took

        for iconic, took in ((1, 1), (0, 1), (0, 0)):
            fake = User32(iconic, took)
            with mock.patch.object(winutil, "_user32", fake):
                self.assertEqual(winutil.show_window(77), bool(took))
            want = [("IsIconic", 77)] + ([("ShowWindow", 77, 9)] if iconic else []) + [("Foreground", 77)]
            self.assertEqual(fake.calls, want)
        fake = User32(1, 1)
        with mock.patch.object(winutil, "_user32", fake):
            for bad in (0, None, True, "77"):
                self.assertFalse(winutil.show_window(bad))
        self.assertEqual(fake.calls, [])


if __name__ == "__main__":
    unittest.main()
