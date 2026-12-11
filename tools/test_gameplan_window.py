"""Tests for tools/gameplan_window.py (plan T627, stage B2; the requirements G-R1 to G-R9 of the plan).

No test starts a browser: `window.launch`, `window.profile_in_use`, `window.app_identity`,
`window.find_browser`, `winutil.show_window`, `winutil.message_box` and `winutil.monitors` are
replaced in every test, and so are the parts stage B1 adds (`window.icon_link`,
`window.taskbar_state`, `winutil.taskbar_pins`) and the shortcut writer. `headless.seed_profile`
and `headless.seed_ok` run for real, on temporary folders. LOCALAPPDATA and the Desktop seam point
at a temporary folder, so neither the real game plan profile nor the real Desktop is touched.

    python tools/test_gameplan_window.py
"""
import base64
import contextlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import gameplan_window as gw          # noqa: E402
import headless                       # noqa: E402
from gameplan_window import window, winutil   # noqa: E402

REAL_SEED = headless.seed_profile
REAL_SEED_OK = headless.seed_ok
REAL_WRITE_SHORTCUT = winutil.write_shortcut
BROWSER = r"C:\fake browser\msedge.exe"
MON_1080 = [{"bounds": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1032), "primary": True, "scale": 1.0}]
MON_4K = [{"bounds": (0, 0, 3840, 2160), "work": (0, 0, 3840, 2112), "primary": True, "scale": 1.0}]
GOOD_LEAF = {"bottom": 900, "left": 300, "maximized": False, "right": 1300, "top": 200, "work_area_bottom": 2112,
             "work_area_left": 0, "work_area_right": 3840, "work_area_top": 0}
APP_ID = "MSEdge._/C:/Progrindex.html.gameplan.Default"


def fake_icon_link(data, sizes=(16, 32)):
    return '<link rel="icon" type="image/x-icon" href="data:image/x-icon;base64,%s">' % base64.b64encode(data).decode()


class FakeProc:
    pid = 4242

    def __init__(self, code=0):
        self.code = code

    def poll(self):
        return self.code


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gpw-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.tmp / "local app data"),
                                           winutil.DESKTOP_ENV: str(self.tmp / "desktop")})
        env.start()
        self.addCleanup(env.stop)
        self.page = self.tmp / "page folder" / "index.html"
        self.page.parent.mkdir()
        self.page.write_text("<!doctype html>\n<title>t</title>\n", encoding="utf-8")
        self.icon = self.page.parent / "icon" / "gameplan.ico"
        self.icon.parent.mkdir()
        self.icon.write_bytes(b"\0\0\1\0not really an icon")
        self.profile = self.tmp / "gp profile"
        self.calls = []
        self.in_use = False
        self.identity = {"app_id": None, "windows": 0, "hwnd": None, "why": "no window is open"}
        self.show_ok = True
        self.monitors = MON_1080
        self.launch_code = 0
        self.browser = BROWSER
        patches = [(window, "launch", self._launch), (window, "profile_in_use", self._in_use),
                   (window, "app_identity", self._ident), (window, "find_browser", self._find),
                   (window, "icon_link", fake_icon_link), (winutil, "show_window", self._show),
                   (winutil, "message_box", self._box), (winutil, "monitors", lambda: list(self.monitors)),
                   (winutil, "boot_time", lambda table=None: None),
                   (headless, "seed_profile", self._seed), (headless, "seed_ok", self._seed_ok),
                   (gw, "HAS_CONSOLE", False)]
        for obj, name, value in patches:
            p = mock.patch.object(obj, name, value, create=True)
            p.start()
            self.addCleanup(p.stop)

    # the seams
    def _launch(self, cmd):
        ok = REAL_SEED_OK(self.profile)[0] if self.profile.exists() else False
        self.calls.append(("launch", cmd, ok))
        return FakeProc(self.launch_code)

    def _in_use(self, profile, boot=None):
        self.calls.append(("in_use", str(profile)))
        return self.in_use

    def _ident(self, profile):
        self.calls.append(("identity", str(profile)))
        if isinstance(self.identity, Exception):
            raise self.identity
        return dict(self.identity)

    def _find(self, name=None):
        if isinstance(self.browser, Exception):
            raise self.browser
        return self.browser

    def _show(self, hwnd):
        self.calls.append(("show", hwnd))
        return self.show_ok

    def _box(self, title, text, error=False):
        self.calls.append(("box", text, error))
        return True

    def _seed(self, path):
        self.calls.append(("seed_profile", str(path)))
        return REAL_SEED(path)

    def _seed_ok(self, path):
        res = REAL_SEED_OK(path)
        self.calls.append(("seed_ok", res[0]))
        return res

    # helpers
    def kinds(self):
        return [c[0] for c in self.calls]

    def launches(self):
        return [c for c in self.calls if c[0] == "launch"]

    def boxes(self):
        return " | ".join(c[1] for c in self.calls if c[0] == "box")

    def run_main(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = gw.main([str(a) for a in args])
        return code, buf.getvalue()

    def open_(self, *extra):
        return self.run_main("open", "--page", self.page, "--profile", self.profile, *extra)[0]

    def write_prefs(self, leaf, uri=None, profile=None):
        node = leaf
        for key in reversed(["browser", "app_window_placement"] + gw.app_name(uri or gw.page_uri(self.page)).split(".")):
            node = {key: node}
        f = Path(profile or self.profile) / "Default" / "Preferences"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(node), encoding="utf-8")
        return f


class CommandLine(Base):
    def test_g_r1_the_command_line(self):
        self.assertEqual(self.open_(), 0)
        (_, cmd, _), = self.launches()
        self.assertEqual(cmd[0], BROWSER)
        self.assertEqual([a for a in cmd if a.startswith("--user-data-dir=")], ["--user-data-dir=%s" % self.profile])
        uri = Path(self.page).resolve().as_uri()
        self.assertIn("%20", uri)
        self.assertEqual([a for a in cmd if a.startswith("--app=")], ["--app=" + uri])
        self.assertEqual(len([a for a in cmd if a.startswith("--window-position=")]), 1)
        self.assertEqual(len([a for a in cmd if a.startswith("--window-size=")]), 1)
        for switch in window.QUIET:
            self.assertIn(switch, cmd)
        self.assertNotIn("--start-maximized", cmd)
        self.assertFalse([a for a in cmd if a.startswith("--headless") or a.startswith("--kiosk")])


class Place(Base):
    def test_g_r9_the_shape_stage_p_saw(self):
        # The key Edge wrote in stage P (P5, file page), for that page's address.
        uri = "file:///C:/Games/T627/P/file%20page/index.html"
        doc = {"browser": {"app_window_placement": {"_/C:/Games/T627/P/file%20page/index": {"html": GOOD_LEAF}}}}
        f = self.profile / "Default" / "Preferences"
        f.parent.mkdir(parents=True)
        f.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(gw.saved_place(self.profile, uri),
                         {"position": (300, 200), "size": (1000, 700), "maximized": False})
        # http shape: the host's dots split it too (127 > 0 > 0 > 1_/).
        doc = {"browser": {"app_window_placement": {"127": {"0": {"0": {"1_/": dict(GOOD_LEAF, maximized=True)}}}}}}
        f.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(gw.saved_place(self.profile, "http://127.0.0.1:47826/"),
                         {"position": (300, 200), "size": (1000, 700), "maximized": True})

    def test_g_r9_anything_else_gives_none(self):
        uri = gw.page_uri(self.page)
        self.assertIsNone(gw.saved_place(self.profile, uri))                     # no file
        f = self.write_prefs(GOOD_LEAF)
        self.assertIsNotNone(gw.saved_place(self.profile, uri))
        for text in ("not json", "[1, 2]", '"a string"', "{}", '{"browser": []}'):
            f.write_text(text, encoding="utf-8")
            self.assertIsNone(gw.saved_place(self.profile, uri), text)
        f.write_bytes(b"\xff\xfe{")
        self.assertIsNone(gw.saved_place(self.profile, uri))
        bad = [{k: v for k, v in GOOD_LEAF.items() if k != "left"},
               {k: v for k, v in GOOD_LEAF.items() if k != "maximized"},
               dict(GOOD_LEAF, left="300"), dict(GOOD_LEAF, top=200.5), dict(GOOD_LEAF, right=None),
               dict(GOOD_LEAF, left=True), dict(GOOD_LEAF, maximized="no"),
               dict(GOOD_LEAF, left=0, top=0, right=10, bottom=10),
               dict(GOOD_LEAF, right=GOOD_LEAF["left"] + 299), dict(GOOD_LEAF, bottom=GOOD_LEAF["top"] + 199),
               [GOOD_LEAF], "leaf"]
        for leaf in bad:
            self.write_prefs(leaf)
            self.assertIsNone(gw.saved_place(self.profile, uri), leaf)
        self.write_prefs(GOOD_LEAF, uri="file:///C:/another/index.html")          # another page's place
        self.assertIsNone(gw.saved_place(self.profile, uri))

    def test_g_r9_the_saved_place_is_used_on_a_display_that_is_there(self):
        saved = {"position": (300, 200), "size": (1000, 700), "maximized": False}
        self.assertEqual(gw.choose_place(saved, MON_1080)["from"], "saved")
        for pos in ((5000, 5000), (-3000, 100), (1920 - 150, 100), (100, 1032 - 80)):
            place = gw.choose_place(dict(saved, position=pos), MON_1080)
            self.assertEqual(place, gw.default_place(MON_1080), pos)
        left = MON_1080 + [{"bounds": (-1920, -200, 0, 880), "work": (-1920, -200, 0, 840), "primary": False,
                            "scale": 1.0}]
        moved = dict(saved, position=(-1500, -150))
        self.assertEqual(gw.choose_place(moved, left), dict(moved, **{"from": "saved"}))
        self.assertEqual(gw.choose_place(moved, MON_1080)["from"], "default")
        self.assertEqual(gw.choose_place(None, MON_1080), gw.default_place(MON_1080))
        self.assertEqual(gw.choose_place(saved, [])["from"], "default")

    def test_f3_a_place_larger_than_every_display_or_off_them_is_not_used(self):
        # Review T635, F3: a size that fits no work area, or a top-left corner in none, gives the default.
        default = gw.default_place(MON_1080)
        big = 10 ** 19                                                              # 20 digits
        for pos, size in (((-1000000, -1000000), (2000000, 2000000)),                # overlaps the display
                          ((0, 0), (2000000, 2000000)), ((100, 100), (5000, 3000)),
                          ((-big, -big), (2 * big, 2 * big)), ((big, big), (1000, 700)), ((0, 0), (big, big)),
                          ((-500, 100), (1000, 700)), ((100, -300), (1000, 700)),   # 500 / 400 px still on it
                          ((-17, 0), (1000, 700)), ((0, -17), (1000, 700)),         # just past the slack
                          ((0, 0), (1920 + 33, 700)), ((0, 0), (1000, 1032 + 33))):
            with self.subTest(pos=pos, size=size):
                saved = {"position": pos, "size": size, "maximized": False}
                self.assertFalse(gw.on_display(saved, MON_1080))
                self.assertEqual(gw.choose_place(saved, MON_1080), default)

    def test_f3_a_place_that_fits_is_used_snapped_ones_too(self):
        for pos, size in (((0, 0), (1920, 1032)), ((-7, 0), (974, 1039)),           # snapped left, its border out
                          ((-16, -16), (1920 + 32, 1032 + 32)), ((1920 - 200, 1032 - 100), (300, 200)),
                          ((953, 0), (974, 1039))):
            with self.subTest(pos=pos, size=size):
                saved = {"position": pos, "size": size, "maximized": False}
                self.assertEqual(gw.choose_place(saved, MON_1080), dict(saved, **{"from": "saved"}))
        # a display at 150 %: either reading of its work area counts (_work_areas)
        scaled = [dict(MON_4K[0], scale=1.5)]
        self.assertTrue(gw.on_display({"position": (100, 100), "size": (3000, 1800), "maximized": False}, scaled))
        self.assertTrue(gw.on_display({"position": (100, 100), "size": (2000, 1200), "maximized": False}, scaled))
        self.assertFalse(gw.on_display({"position": (100, 100), "size": (3000, 2200), "maximized": False}, scaled))

    def test_f3_open_with_20_digit_numbers_opens_at_the_default_place(self):
        big = 10 ** 19
        self.write_prefs(dict(GOOD_LEAF, left=-big, top=-big, right=big, bottom=big))
        self.assertEqual(gw.saved_place(self.profile, gw.page_uri(self.page))["size"], (2 * big, 2 * big))
        self.assertEqual(self.open_(), 0)
        (_, cmd, _), = self.launches()
        (x, y), (w, h) = gw.default_place(MON_1080)["position"], gw.default_place(MON_1080)["size"]
        self.assertIn("--window-position=%d,%d" % (x, y), cmd)
        self.assertIn("--window-size=%d,%d" % (w, h), cmd)
        self.assertFalse([a for a in cmd if str(big)[:6] in a or "2000000" in a], cmd)

    def test_g_r9_maximized_adds_start_maximized(self):
        self.write_prefs(dict(GOOD_LEAF, maximized=True))
        self.assertEqual(self.open_(), 0)
        (_, cmd, _), = self.launches()
        self.assertIn("--start-maximized", cmd)
        self.assertIn("--window-position=300,200", cmd)
        self.assertIn("--window-size=1000,700", cmd)

    def test_g_r9_open_hands_back_the_saved_place(self):
        self.write_prefs(GOOD_LEAF)
        self.assertEqual(self.open_(), 0)
        (_, cmd, _), = self.launches()
        self.assertIn("--window-position=300,200", cmd)
        self.assertIn("--window-size=1000,700", cmd)
        self.assertNotIn("--start-maximized", cmd)

    def test_g_r9_a_foreign_shape_opens_at_the_default_place(self):
        f = self.profile / "Default" / "Preferences"
        f.parent.mkdir(parents=True)
        f.write_text('{"browser": {"app_window_placement": "something new"}}', encoding="utf-8")
        self.assertEqual(self.open_(), 0)
        (_, cmd, _), = self.launches()
        x, y = gw.default_place(MON_1080)["position"]
        w, h = gw.default_place(MON_1080)["size"]
        self.assertIn("--window-position=%d,%d" % (x, y), cmd)
        self.assertIn("--window-size=%d,%d" % (w, h), cmd)

    def test_g_r9_the_default_place_lies_inside_the_primary_work_area(self):
        portrait = [{"bounds": (0, 0, 1080, 1920), "work": (0, 0, 1080, 1872), "primary": True, "scale": 1.0}]
        for mons in (MON_1080, MON_4K, portrait, list(reversed(MON_4K + [{"bounds": (3840, 0, 4920, 1920),
                                                                "work": (3840, 0, 4920, 1920),
                                                                "primary": False, "scale": 1.0}]))):
            place = gw.default_place(mons)
            prim = next(m for m in mons if m["primary"])
            l, t, r, b = prim["work"]
            (x, y), (w, h) = place["position"], place["size"]
            self.assertGreaterEqual(x, l + gw.DEFAULT_INSET)
            self.assertGreaterEqual(y, t + gw.DEFAULT_INSET)
            self.assertLessEqual(x + w, r - gw.DEFAULT_INSET)
            self.assertLessEqual(y + h, b - gw.DEFAULT_INSET)
            self.assertLessEqual(w, 1600)
            self.assertLessEqual(h, 1600)
            self.assertLessEqual(abs((x - l) - (r - x - w)), 1)                     # centered
            self.assertLessEqual(abs((y - t) - (b - y - h)), 1)
            self.assertFalse(place["maximized"])
        self.assertEqual(gw.default_place(MON_4K)["size"], (1600, 1600))
        self.assertEqual(gw.default_place(MON_1080)["size"], (1600, 1032 - 160))

    def test_g_r9_nothing_writes_under_the_profile_but_the_seed(self):
        self.write_prefs(GOOD_LEAF)
        (self.profile / "Default" / "Other").write_bytes(b"x")

        def snap():
            return {p.relative_to(self.profile).as_posix(): p.read_bytes()
                    for p in self.profile.rglob("*") if p.is_file()}

        before = snap()
        self.assertEqual(self.open_(), 0)
        self.in_use = True
        self.assertEqual(self.open_(), 1)                                           # in use, no window (F5)
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 5, "why": ""}
        self.assertEqual(self.open_(), 0)                                           # brought forward
        with mock.patch.object(winutil, "write_shortcut", lambda *a, **k: None), \
                mock.patch.object(window, "taskbar_state", lambda i, s: {"state": "one", "text": "Taskbar   one"},
                                  create=True), \
                mock.patch.object(winutil, "taskbar_pins", lambda: [], create=True):
            self.run_main("status", "--page", self.page, "--profile", self.profile)
            self.run_main("shortcut", "--page", self.page, "--profile", self.profile, "--folder", self.tmp / "o")
        after = snap()
        changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        self.assertEqual(changed, {"Local State", "First Run"})


class IconLink(Base):
    def line(self):
        return fake_icon_link(self.icon.read_bytes())

    def test_g_r8_icon_link_prints_the_line(self):
        code, out = self.run_main("icon-link", "--page", self.page)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), self.line())

    def test_g_r8_check(self):
        head = "<!doctype html>\n<html>\n<head>\n<title>Star Citizen Game Plan</title>\n"
        cases = [(head + self.line() + "\n</head>\n", 0),
                 (head + "</head>\n", 1),
                 (head + '<link rel="icon" href="data:,">\n</head>\n', 1),
                 (head + self.line().replace("base64,", "base64,AA") + "\n", 1),
                 (head + self.line() + "\n" + self.line() + "\n", 1),
                 (head + self.line() + "\n<link rel='shortcut icon' href='x.ico'>\n", 1)]
        for text, want in cases:
            self.page.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            code, _ = self.run_main("icon-link", "--check", "--page", self.page)
            self.assertEqual(code, want, text)

    def test_g_r8_no_icon_file(self):
        self.icon.unlink()
        self.assertEqual(self.run_main("icon-link", "--check", "--page", self.page)[0], 1)


class Seed(Base):
    def test_g_r2_seed_then_check_then_launch(self):
        self.assertEqual(self.open_(), 0)
        order = [k for k in self.kinds() if k in ("seed_profile", "seed_ok", "launch")]
        self.assertEqual(order, ["seed_profile", "seed_ok", "launch"])
        (_, _, held), = self.launches()
        self.assertTrue(held, "seed_ok did not hold when the browser was started")
        self.assertTrue(REAL_SEED_OK(self.profile)[0])

    def test_g_r2_a_local_state_that_is_not_json_starts_nothing(self):
        self.profile.mkdir()
        (self.profile / "Local State").write_text("not json", encoding="utf-8")
        self.assertEqual(self.open_(), 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("Local State", self.boxes())
        self.assertIn("nothing was started", self.boxes())

    def test_g_r2_a_seed_that_does_not_read_back_starts_nothing(self):
        with mock.patch.object(headless, "seed_ok", lambda p: (False, "the seed went missing")):
            self.assertEqual(self.open_(), 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("the seed went missing", self.boxes())

    def test_g_r2_the_source_names_no_headless_launch(self):
        text = Path(gw.__file__).read_text(encoding="utf-8")
        for name in ("headless.start", "headless.run", "headless.command", "--headless", "--user-data-dir"):
            self.assertNotIn(name, text)


class Running(Base):
    def test_g_r3_an_open_window_is_brought_forward(self):
        self.in_use = True
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 395212, "why": ""}
        self.assertEqual(self.open_(), 0)
        self.assertIn(("show", 395212), self.calls)
        self.assertEqual(self.launches(), [])
        self.assertNotIn("seed_profile", self.kinds())
        self.assertEqual(self.boxes(), "")

    def test_g_r3_forward_refused_by_windows_still_starts_nothing(self):
        self.in_use = True
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 7, "why": ""}
        self.show_ok = False
        self.assertEqual(self.open_(), 0)
        self.assertEqual(self.launches(), [])
        self.assertIn("already open", self.boxes())

    def windows(self, found, pids=(4242,)):
        """Patch the second read `find_window` makes: the profile's browser and its windows."""
        def ids(p):
            self.calls.append(("window_app_ids", list(p)))
            if isinstance(found, Exception):
                raise found
            return found
        for name, value in (("profile_browser", lambda profile: list(pids)), ("window_app_ids", ids)):
            p = mock.patch.object(winutil, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_f5_in_use_and_no_window_starts_nothing(self):
        # The lead's ruling on review T635, F5: in use, never a second window; none found, say so, exit 1.
        self.in_use = True
        for ident in ({"app_id": None, "windows": 0, "hwnd": None, "why": "no window is open"},
                      {"app_id": None, "windows": 0, "hwnd": None, "why": "Windows could not be read (OSError)"},
                      "not a dict", RuntimeError("x")):
            with self.subTest(ident=ident):
                self.calls.clear()
                self.identity = ident
                self.assertEqual(self.open_(), 1)
                self.assertEqual(self.launches(), [])
                self.assertNotIn("seed_profile", self.kinds())
                self.assertNotIn("show", self.kinds())
                self.assertIn("no window of it was found", self.boxes())
                self.assertIn(("box", self.boxes(), True), self.calls)          # an error box

    def test_f5_two_kinds_of_window_bring_the_first_forward(self):
        self.in_use = True
        self.identity = {"app_id": None, "windows": 2, "hwnd": None,
                         "why": "2 different taskbar ids on 2 windows: a second kind of window is open in that profile"}
        self.windows([{"hwnd": 111, "pid": 4242, "app_id": "MSEdge"}, {"hwnd": 222, "pid": 4242, "app_id": APP_ID}])
        self.assertEqual(self.open_(), 0)
        self.assertEqual([c for c in self.calls if c[0] == "show"], [("show", 111)])
        self.assertIn(("window_app_ids", [4242]), self.calls)
        self.assertEqual(self.launches(), [])
        self.assertNotIn("seed_profile", self.kinds())
        self.assertEqual(self.boxes(), "")

    def test_f5_windows_with_no_id_bring_the_first_forward(self):
        self.in_use = True
        self.identity = {"app_id": None, "windows": 2, "hwnd": None,
                         "why": "2 windows open, none with a taskbar id that could be read"}
        self.windows([{"hwnd": 0, "pid": 4242, "app_id": None}, {"hwnd": True, "pid": 4242, "app_id": None},
                      "junk", {"hwnd": 333, "pid": 4242, "app_id": None}])
        self.assertEqual(self.open_(), 0)
        self.assertEqual([c for c in self.calls if c[0] == "show"], [("show", 333)])
        self.assertEqual(self.launches(), [])

    def test_f5_two_kinds_and_the_windows_unreadable_start_nothing(self):
        self.in_use = True
        self.identity = {"app_id": None, "windows": 2, "hwnd": None, "why": "2 different taskbar ids on 2 windows"}
        for found in (None, [], [{"hwnd": None}], OSError("enum")):
            with self.subTest(found=found):
                self.calls.clear()
                self.windows(found)
                self.assertEqual(self.open_(), 1)
                self.assertEqual(self.launches(), [])
                self.assertNotIn("show", self.kinds())
                self.assertNotIn("seed_profile", self.kinds())
                self.assertIn("no window of it was found", self.boxes())

    def test_g_r4_waits_for_another_opener_then_decides_afresh(self):
        holder = window.OpenerLock(self.profile)
        self.assertTrue(holder.acquire())
        self.addCleanup(holder.release)
        clock = [0.0]

        def sleep(d):
            clock[0] += d
            if clock[0] >= 3.0 and ("released",) not in self.calls:
                holder.release()
                self.calls.append(("released",))

        with mock.patch.object(gw, "CLOCK", lambda: clock[0]), mock.patch.object(gw, "SLEEP", sleep):
            self.assertEqual(self.open_(), 0)
        kinds = self.kinds()
        self.assertLess(kinds.index("released"), kinds.index("in_use"))
        self.assertEqual(len(self.launches()), 1)
        self.assertGreaterEqual(clock[0], 3.0)
        self.assertLess(clock[0], gw.OPENER_WAIT)

    def test_g_r4_an_opener_that_never_lets_go(self):
        holder = window.OpenerLock(self.profile)
        self.assertTrue(holder.acquire())
        self.addCleanup(holder.release)
        clock = [0.0]

        def sleep(d):
            clock[0] += d

        with mock.patch.object(gw, "CLOCK", lambda: clock[0]), mock.patch.object(gw, "SLEEP", sleep):
            self.assertEqual(self.open_(), 1)
        self.assertNotIn("in_use", self.kinds())
        self.assertEqual(self.launches(), [])
        self.assertGreaterEqual(clock[0], gw.OPENER_WAIT)
        self.assertIn("Another opener", self.boxes())


class Fails(Base):
    def test_the_page_missing(self):
        self.page.unlink()
        self.assertEqual(self.open_(), 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("not there", self.boxes())

    def test_no_browser(self):
        self.browser = None
        self.assertEqual(self.open_(), 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("No browser", self.boxes())
        self.calls.clear()
        self.browser = window.Refused("that browser is a batch file")
        self.assertEqual(self.open_(), 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("that browser is a batch file", self.boxes())

    def test_a_browser_that_ends_at_start(self):
        self.launch_code = 5
        self.assertEqual(self.open_(), 1)
        self.assertIn("exit code 5", self.boxes())

    def test_an_unexpected_error_is_shown(self):
        with mock.patch.object(winutil, "monitors", mock.Mock(side_effect=ValueError("boom"))):
            self.assertEqual(self.open_(), 1)
        self.assertIn("ValueError", self.boxes())
        self.assertEqual(self.launches(), [])

    def test_the_lock_waits_for_the_browsers_lock_file(self):
        # A browser still starting: the opener holds on until its lock file appears.
        clock = [0.0]

        class Starting(FakeProc):
            def poll(self):
                return None

        def sleep(d):
            clock[0] += d
            if clock[0] >= 1.0:
                window.lock_file(self.profile).write_bytes(b"")

        with mock.patch.object(window, "launch", lambda cmd: Starting()), \
                mock.patch.object(gw, "CLOCK", lambda: clock[0]), mock.patch.object(gw, "SLEEP", sleep):
            self.assertEqual(self.open_(), 0)
        self.assertGreaterEqual(clock[0], 1.0)
        self.assertLess(clock[0], window.LOCKFILE_WAIT)


class NoService(Base):
    def test_g_r5_imports_nothing_of_the_dashboards_but_window_and_winutil(self):
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); %s; "
                "print(json.dumps(sorted(m for m in sys.modules if m.startswith('scdash'))))")
        ours = subprocess.run([sys.executable, "-c", code % "import gameplan_window", str(TOOLS)],
                              capture_output=True, text=True, check=True).stdout
        theirs = subprocess.run([sys.executable, "-c", code % "import scdash.window, scdash.winutil",
                                 str(TOOLS.parent / "dashboard")], capture_output=True, text=True, check=True).stdout
        ours, theirs = json.loads(ours), json.loads(theirs)
        self.assertEqual(ours, theirs)
        self.assertNotIn("scdash.service", ours)
        self.assertNotIn("scdash.server", ours)

    def test_g_r5_open_opens_no_socket(self):
        def no_socket(*a, **k):
            raise AssertionError("a socket was opened")

        with mock.patch.object(socket, "socket", no_socket):
            self.assertEqual(self.open_(), 0)
        self.assertEqual(len(self.launches()), 1)


class Shortcut(Base):
    def setUp(self):
        super().setUp()
        self.written = []
        p = mock.patch.object(winutil, "write_shortcut", self._write)
        p.start()
        self.addCleanup(p.stop)

    def _write(self, path, target, arguments="", workdir=None, description="", icon=None, app_id=None):
        self.written.append({"path": Path(path), "target": Path(target), "arguments": arguments, "workdir": workdir,
                             "description": description, "icon": icon, "app_id": app_id})

    def shortcut(self, *extra):
        return self.run_main("shortcut", "--page", self.page, "--profile", self.profile, *extra)

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_g_r6_with_the_windows_id(self):
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 5, "why": ""}
        code, out = self.shortcut("--folder", self.tmp / "out", "--desktop")
        self.assertEqual(code, 0)
        self.assertIn("Taskbar identity: %s" % APP_ID, out)
        self.assertEqual([w["path"] for w in self.written],
                         [(self.tmp / "out").resolve() / gw.SHORTCUT_NAME, self.tmp / "desktop" / gw.SHORTCUT_NAME])
        for w in self.written:
            want = "pythonw.exe" if Path(sys.executable).with_name("pythonw.exe").is_file() else Path(sys.executable).name
            self.assertEqual(w["target"].name.lower(), want.lower())
            self.assertTrue(w["arguments"].startswith('"%s" open' % Path(gw.__file__).resolve()), w["arguments"])
            self.assertEqual(w["icon"], (self.icon.resolve(), 0))
            self.assertEqual(Path(w["workdir"]), gw.REPO)
            self.assertEqual(w["description"], gw.DESCRIPTION)
            self.assertEqual(w["app_id"], APP_ID)

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_g_r6_without_an_id(self):
        code, out = self.shortcut("--folder", self.tmp / "out")
        self.assertEqual(code, 3)
        self.assertIn("Open the window", out)
        self.assertIn("no window is open", out)
        (w,), = [self.written]
        self.assertIsNone(w["app_id"])
        self.identity = RuntimeError("COM")
        self.written.clear()
        code, out = self.shortcut("--folder", self.tmp / "out")
        self.assertEqual(code, 3)
        self.assertIsNone(self.written[0]["app_id"])
        self.assertIn("RuntimeError", out)

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_g_r6_the_default_folder_is_the_pages(self):
        code, _ = self.run_main("shortcut", "--page", self.page)
        self.assertEqual(code, 3)
        self.assertEqual(self.written[0]["path"], self.page.resolve().parent / gw.SHORTCUT_NAME)
        self.assertEqual(self.written[0]["arguments"], '"%s" open --page "%s"' % (Path(gw.__file__).resolve(),
                                                                                  self.page.resolve()))

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_g_r6_the_arguments_make_a_real_link(self):
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 5, "why": ""}
        self.shortcut("--folder", self.tmp / "out")
        w = self.written[0]
        REAL_WRITE_SHORTCUT(w["path"], w["target"], w["arguments"], workdir=w["workdir"],
                            description=w["description"], icon=w["icon"])
        back = winutil.read_shortcut(w["path"])
        self.assertEqual(back["arguments"], w["arguments"])
        self.assertEqual(Path(back["target"]), w["target"])
        self.assertEqual((Path(back["icon"][0]), back["icon"][1]), w["icon"])

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_g_r6_status_prints_one_taskbar_line(self):
        pins = self.tmp / "pins"
        pins.mkdir()
        ours, other = pins / "SC Game Plan.lnk", pins / "Brave.lnk"
        REAL_WRITE_SHORTCUT(ours, Path(sys.executable), '"%s" open' % Path(gw.__file__).resolve())
        REAL_WRITE_SHORTCUT(other, Path(sys.executable), "--profile-directory=Default")
        old = pins / "old.lnk"
        REAL_WRITE_SHORTCUT(old, self.page)
        (self.tmp / "desktop").mkdir()
        REAL_WRITE_SHORTCUT(self.tmp / "desktop" / gw.SHORTCUT_NAME, Path(sys.executable), "x")
        seen = []

        def state(identity, shortcuts):
            seen.append((identity, shortcuts))
            return {"state": "closed", "text": "Taskbar   the window is not open"}

        with mock.patch.object(window, "taskbar_state", state, create=True), \
                mock.patch.object(winutil, "taskbar_pins", lambda: [ours, other, old], create=True):
            code, out = self.run_main("status", "--page", self.page, "--profile", self.profile)
        self.assertEqual(code, 0)
        self.assertEqual([ln for ln in out.splitlines() if ln.startswith("Taskbar")],
                         ["Taskbar   the window is not open"])
        (identity, shortcuts), = seen
        self.assertEqual(identity["why"], "no window is open")
        self.assertEqual([(s["where"], Path(s["path"]).name) for s in shortcuts],
                         [("Desktop", gw.SHORTCUT_NAME), ("pinned", "SC Game Plan.lnk"), ("pinned", "old.lnk")])
        self.identity = RuntimeError("no COM")
        with mock.patch.object(window, "taskbar_state", state, create=True), \
                mock.patch.object(winutil, "taskbar_pins", lambda: [], create=True):
            code, out = self.run_main("status", "--page", self.page, "--profile", self.profile)
        self.assertEqual(code, 0)
        self.assertIn("Taskbar   could not be read (RuntimeError)", out.splitlines())


REAL_ICON_LINK = getattr(window, "icon_link", None)
REAL_TASKBAR_STATE = getattr(window, "taskbar_state", None)


def tiny_ico(sizes=(16, 20, 32)):
    """An ICO whose frames are PNG-signed blobs (enough for icon_link, which copies frames' bytes)."""
    import struct
    blobs = [b"\x89PNG\r\n\x1a\n" + bytes([s]) * 24 for s in sizes]
    head, off, entries = struct.pack("<HHH", 0, 1, len(sizes)), 6 + 16 * len(sizes), b""
    for s, blob in zip(sizes, blobs):
        entries += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(blob), off)
        off += len(blob)
    return head + entries + b"".join(blobs)


@unittest.skipIf(REAL_ICON_LINK is None or REAL_TASKBAR_STATE is None, "stage B1's functions are not on this tree")
class WithB1(Base):
    """The commands with stage B1's own `window.icon_link` and `window.taskbar_state`, not fakes."""

    def test_g_r8_icon_link_round_trip(self):
        self.icon.write_bytes(tiny_ico())
        with mock.patch.object(window, "icon_link", REAL_ICON_LINK):
            code, out = self.run_main("icon-link", "--page", self.page)
            self.assertEqual(code, 0)
            line = out.strip()
            self.assertEqual(line, REAL_ICON_LINK(self.icon.read_bytes()))
            self.assertTrue(line.startswith('<link rel="icon" type="image/x-icon" href="data:image/x-icon;base64,'))
            self.assertEqual(self.run_main("icon-link", "--check", "--page", self.page)[0], 1)
            self.page.write_text("<title>t</title>\n%s\n" % line, encoding="utf-8")
            self.assertEqual(self.run_main("icon-link", "--check", "--page", self.page)[0], 0)
            self.icon.write_bytes(tiny_ico((16, 24)))                               # no 32 frame: refused
            self.assertEqual(self.run_main("icon-link", "--page", self.page)[0], 1)

    def test_g_r6_status_with_the_real_taskbar_state(self):
        with mock.patch.object(window, "taskbar_state", REAL_TASKBAR_STATE), \
                mock.patch.object(winutil, "taskbar_pins", lambda: []):
            code, out = self.run_main("status", "--page", self.page, "--profile", self.profile)
        self.assertEqual(code, 0)
        lines = [ln for ln in out.splitlines() if ln.startswith("Taskbar")]
        self.assertEqual(len(lines), 1, out)
        self.assertIn("not open", lines[0])


class Profile(Base):
    def test_g_r7_the_default_profile(self):
        self.assertEqual(gw.default_profile({"LOCALAPPDATA": r"X:\local"}), Path(r"X:\local") / "scdash" / "gameplan")
        self.assertEqual(self.run_main("open", "--page", self.page)[0], 0)
        (_, cmd, _), = self.launches()
        self.assertIn("--user-data-dir=%s" % (self.tmp / "local app data" / "scdash" / "gameplan"), cmd)

    def test_g_r7_no_localappdata_refuses(self):
        with mock.patch.dict(os.environ):
            del os.environ["LOCALAPPDATA"]
            self.assertEqual(self.run_main("open", "--page", self.page)[0], 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("LOCALAPPDATA", self.boxes())

    def test_g_r7_the_dashboards_profile_refuses(self):
        dash = window.profile_dir()
        for spelling in (str(dash), str(dash).upper(), str(dash) + os.sep):
            self.calls.clear()
            self.assertEqual(self.run_main("open", "--page", self.page, "--profile", spelling)[0], 1, spelling)
            self.assertEqual(self.launches(), [])
            self.assertIn("dashboard", self.boxes())
            self.assertNotIn("seed_profile", self.kinds())
        self.assertFalse(dash.exists())

    def test_g_r7_a_relative_profile_refuses(self):
        self.assertEqual(self.run_main("open", "--page", self.page, "--profile", "rel")[0], 1)
        self.assertEqual(self.launches(), [])

    def refused(self, profile, word):
        """`open`, `shortcut` and `status` with this --profile: each exits 1, nothing is started or
        seeded, nothing is made under the folder, and the box names why."""
        before = Path(profile).exists() and sorted(p.name for p in Path(profile).rglob("*"))
        for cmd in ("open", "shortcut", "status"):
            self.calls.clear()
            code, text = self.run_main(cmd, "--page", self.page, "--profile", profile, *(
                ("--folder", self.tmp / "links") if cmd == "shortcut" else ()))
            self.assertEqual(code, 1, (cmd, profile, text))
            self.assertEqual(self.launches(), [], cmd)
            self.assertNotIn("seed_profile", self.kinds(), cmd)
            self.assertIn(word, self.boxes() + text, (cmd, profile))
        self.assertEqual(Path(profile).exists() and sorted(p.name for p in Path(profile).rglob("*")), before)

    def test_f4_a_browsers_own_user_data_refuses(self):
        # Review T635, F4: Edge's and Chrome's own profiles (window._everyday_profile), in any channel.
        local = self.tmp / "local app data"
        for parts in (("Microsoft", "Edge", "User Data"), ("Google", "Chrome", "User Data"),
                      ("Microsoft", "Edge Beta", "User Data", "Default"), ("Google", "Chrome SxS", "User Data")):
            with self.subTest(parts=parts):
                folder = local.joinpath(*parts)
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "Local State").write_text('{"keep": "me"}', encoding="utf-8")
                self.refused(folder, "everyday profile")
                self.assertEqual((folder / "Local State").read_text(encoding="utf-8"), '{"keep": "me"}')
        other = self.tmp / "Some Browser" / "User Data"                            # any User Data with Local State
        other.mkdir(parents=True)
        (other / "Local State").write_text("{}", encoding="utf-8")
        self.refused(other, "everyday profile")

    def test_f4_a_folder_inside_a_repo_refuses(self):
        self.refused(gw.REPO / "gameplan" / "profile", "inside the git repo")
        self.refused(gw.REPO / "gameplan" / ".." / "tools" / "x", "inside the git repo")
        repo = self.tmp / "some repo"
        (repo / ".git").mkdir(parents=True)
        self.refused(repo / "deep" / "profile", "inside the git repo")
        worktree = self.tmp / "a worktree"
        worktree.mkdir()
        (worktree / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
        self.refused(worktree / "p", "inside the git repo")
        self.assertFalse((repo / "deep").exists())
        # The checks are made on the resolved folder: `..` out of a repo passes, a junction into one refuses.
        outside = repo / "deep" / ".." / ".." / "plain"
        self.assertEqual(gw.check_profile(outside), outside)
        if sys.platform == "win32":
            import _winapi
            (repo / "inner").mkdir()
            _winapi.CreateJunction(str(repo / "inner"), str(self.tmp / "junction"))
            self.refused(self.tmp / "junction" / "p", "inside the git repo")

    def test_f4_a_folder_inside_the_games_folder_refuses(self):
        live = self.tmp / "LIVE"
        live.mkdir()
        with mock.patch.dict(os.environ, {"SCDASH_LIVE": str(live)}):
            self.refused(live / "gp", "inside the game's folder")

    def test_f4_ordinary_folders_pass(self):
        for folder in (self.profile, self.tmp / "User Data", self.tmp / "local app data" / "scdash" / "gameplan"):
            self.assertEqual(gw.check_profile(folder), folder)


if __name__ == "__main__":
    unittest.main(verbosity=1)
