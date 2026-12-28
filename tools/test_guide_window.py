"""Tests for tools/guide_window.py (plan T854, stage S5): SC Guide's window, its route, its status.js,
its two screens and their shortcuts. The tests of the retired window tool (plan T627, B2; the
requirements G-R1 to G-R9 and review T635's F3 to F5) are carried over under the new names, and the
classes `Route`, `Status` and `Side` are S5's own.

No test starts a browser or opens a window: `window.launch`, `window.profile_in_use`,
`window.app_identity`, `window.find_browser`, `winutil.show_window`, `winutil.message_box` and
`winutil.monitors` are replaced in every test, and so are `window.icon_link`, `window.taskbar_state`,
`winutil.taskbar_pins` and the shortcut writer where a test runs them. `headless.seed_profile` and
`headless.seed_ok` run for real, on temporary folders. LOCALAPPDATA and the Desktop seam point at a
temporary folder, and every page, data folder and build_manifest.id is a temporary one, so neither a
real profile, the real Desktop, the repo's guide/ folder nor the game's files are touched. The build
in the fixture manifest is invented. One test (`Status.test_the_installed_build`) reads the game's own
build_manifest.id when one is found (set SCDASH_LIVE in a worktree) and writes only to a temporary
folder.

    python tools/test_guide_window.py
"""
import base64
import contextlib
import datetime
import io
import json
import os
import re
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

import guide_window as gw             # noqa: E402
import headless                       # noqa: E402
from guide_window import window, winutil   # noqa: E402

REAL_SEED = headless.seed_profile
REAL_SEED_OK = headless.seed_ok
REAL_WRITE_SHORTCUT = winutil.write_shortcut
REAL_REPLACE = os.replace
BROWSER = r"C:\fake browser\msedge.exe"
MON_1080 = [{"bounds": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1032), "primary": True, "scale": 1.0}]
MON_4K = [{"bounds": (0, 0, 3840, 2160), "work": (0, 0, 3840, 2112), "primary": True, "scale": 1.0}]
SIDE = {"bounds": (3840, 0, 4920, 1920), "work": (3840, 0, 4920, 1920), "primary": False, "scale": 1.0}
MON_TWO = MON_4K + [SIDE]
GOOD_LEAF = {"bottom": 900, "left": 300, "maximized": False, "right": 1300, "top": 200, "work_area_bottom": 2112,
             "work_area_left": 0, "work_area_right": 3840, "work_area_top": 0}
APP_ID = "MSEdge._/C:/Progrindex.html.guide.Default"
# An invented build: the repo is public, and the test must not depend on the installed one.
MANIFEST = {"Data": {"Branch": "sc-alpha-9.9.0", "BuildDateStamp": "Mon Jan 04 2027", "BuildId": "not-a-real-id",
                     "Config": "shipping", "RequestedP4ChangeNum": "10000001", "Version": "9.9.100.10000"}}
WANT_BUILD = {"version": "9.9.100.10000", "change": "10000001", "branch": "sc-alpha-9.9.0", "date": "Mon Jan 04 2027"}
FIXED_NOW = datetime.datetime(2027, 1, 5, 9, 30, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=-8)))
SCRIPT_RE = re.compile(r'\ASCG\.put\("status", JSON\.parse\(("(?:[^"\\]|\\.)*")\)\);\n\Z')


def fake_icon_link(data, sizes=(16, 32)):
    return '<link rel="icon" type="image/x-icon" href="data:image/x-icon;base64,%s">' % base64.b64encode(data).decode()


def parse_status(text):
    """status.js's record, read the way the app's JSON.parse reads it: the string literal, then the JSON."""
    m = SCRIPT_RE.match(text)
    if not m:
        raise AssertionError("not in the SCG.put form: %r" % text[:200])
    return json.loads(json.loads(m.group(1)))


class FakeProc:
    pid = 4242

    def __init__(self, code=0):
        self.code = code

    def poll(self):
        return self.code


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gdw-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.tmp / "local app data"),
                                           winutil.DESKTOP_ENV: str(self.tmp / "desktop")})
        env.start()
        self.addCleanup(env.stop)
        self.page = self.tmp / "guide folder" / "app" / "index.html"
        self.page.parent.mkdir(parents=True)
        self.page.write_text("<!doctype html>\n<title>t</title>\n", encoding="utf-8")
        self.icon = self.page.parent / "icon" / "guide.ico"
        self.icon.parent.mkdir()
        self.icon.write_bytes(b"\0\0\1\0not really an icon")
        self.status = self.tmp / "guide folder" / "data" / "status.js"
        self.manifest = self.tmp / "LIVE copy" / "build_manifest.id"
        self.manifest.parent.mkdir()
        self.manifest.write_text(json.dumps(MANIFEST, indent=1), encoding="utf-8")
        self.profile = self.tmp / "guide profile"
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
                   (gw, "HAS_CONSOLE", False), (gw, "NOW", lambda: FIXED_NOW)]
        for obj, name, value in patches:
            p = mock.patch.object(obj, name, value, create=True)
            p.start()
            self.addCleanup(p.stop)

    # the seams
    def _launch(self, cmd):
        ok = REAL_SEED_OK(self.profile)[0] if self.profile.exists() else False
        status = self.status.read_text(encoding="ascii") if self.status.is_file() else None
        self.calls.append(("launch", cmd, ok, status))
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

    def cmd(self):
        (_, cmd, _, _), = self.launches()
        return cmd

    def boxes(self):
        return " | ".join(c[1] for c in self.calls if c[0] == "box")

    def run_main(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = gw.main([str(a) for a in args])
        return code, buf.getvalue()

    def open_(self, *extra):
        return self.run_main("open", "--page", self.page, "--profile", self.profile, "--manifest", self.manifest,
                             *extra)[0]

    def record(self):
        return parse_status(self.status.read_text(encoding="ascii"))

    def write_prefs(self, leaf, uri=None, profile=None):
        node = leaf
        for key in reversed(["browser", "app_window_placement"] + gw.app_name(uri or gw.page_uri(self.page)).split(".")):
            node = {key: node}
        f = Path(profile or self.profile) / "Default" / "Preferences"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(node), encoding="utf-8")
        return f


class HelpRuns(unittest.TestCase):
    """Each command's --help prints its usage and exits 0, run in process (T919 found every subcommand's --help
    ending in a ValueError: the --profile help names %LOCALAPPDATA%, and argparse formats a help text again)."""

    COMMANDS = ("open", "close", "shortcut", "status", "icon-link")

    def help_of(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as cm:
            gw.main(argv)
        return cm.exception.code, out.getvalue()

    def test_each_help_exits_0(self):
        code, top = self.help_of(["--help"])
        self.assertEqual(code, 0)
        for name in self.COMMANDS:
            self.assertIn(name, top)
            with self.subTest(command=name):
                code, text = self.help_of([name, "--help"])
                self.assertEqual(code, 0)
                self.assertIn("usage: guide_window.py " + name, text)
                self.assertIn(r"%LOCALAPPDATA%\scdash\guide", text)     # the folder shown once, as typed


class CommandLine(Base):
    def test_the_command_line(self):
        self.assertEqual(self.open_(), 0)
        cmd = self.cmd()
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

    def test_the_default_page_is_the_guides_app(self):
        self.assertEqual(gw.PAGE, gw.REPO / "guide" / "app" / "index.html")
        self.assertEqual(gw.data_folder(gw.PAGE), gw.REPO / "guide" / "data")
        self.assertEqual(gw.status_file(gw.PAGE), gw.REPO / "guide" / "data" / "status.js")
        self.assertEqual(gw.icon_file(gw.PAGE), gw.REPO / "guide" / "app" / "icon" / "guide.ico")


class Place(Base):
    def test_the_shape_stage_p_saw(self):
        # The key Edge wrote in T627's stage P (P5, file page), for that page's address.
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

    def test_anything_else_gives_none(self):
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

    def test_the_saved_place_is_used_on_a_display_that_is_there(self):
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
        cmd = self.cmd()
        (x, y), (w, h) = gw.default_place(MON_1080)["position"], gw.default_place(MON_1080)["size"]
        self.assertIn("--window-position=%d,%d" % (x, y), cmd)
        self.assertIn("--window-size=%d,%d" % (w, h), cmd)
        self.assertFalse([a for a in cmd if str(big)[:6] in a or "2000000" in a], cmd)

    def test_maximized_adds_start_maximized(self):
        self.write_prefs(dict(GOOD_LEAF, maximized=True))
        self.assertEqual(self.open_(), 0)
        cmd = self.cmd()
        self.assertIn("--start-maximized", cmd)
        self.assertIn("--window-position=300,200", cmd)
        self.assertIn("--window-size=1000,700", cmd)

    def test_open_hands_back_the_saved_place(self):
        self.write_prefs(GOOD_LEAF)
        self.assertEqual(self.open_(), 0)
        cmd = self.cmd()
        self.assertIn("--window-position=300,200", cmd)
        self.assertIn("--window-size=1000,700", cmd)
        self.assertNotIn("--start-maximized", cmd)

    def test_a_foreign_shape_opens_at_the_default_place(self):
        f = self.profile / "Default" / "Preferences"
        f.parent.mkdir(parents=True)
        f.write_text('{"browser": {"app_window_placement": "something new"}}', encoding="utf-8")
        self.assertEqual(self.open_(), 0)
        cmd = self.cmd()
        x, y = gw.default_place(MON_1080)["position"]
        w, h = gw.default_place(MON_1080)["size"]
        self.assertIn("--window-position=%d,%d" % (x, y), cmd)
        self.assertIn("--window-size=%d,%d" % (w, h), cmd)

    def test_the_default_place_lies_inside_the_primary_work_area(self):
        portrait = [{"bounds": (0, 0, 1080, 1920), "work": (0, 0, 1080, 1872), "primary": True, "scale": 1.0}]
        for mons in (MON_1080, MON_4K, portrait, list(reversed(MON_TWO))):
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

    def test_nothing_writes_under_the_profile_but_the_seed(self):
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
        self.assertEqual(self.open_("--route", "#/ores"), 0)                       # brought forward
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
        return '<link rel="icon" type="image/x-icon" href="icon/guide.ico">'

    def test_icon_link_prints_the_line(self):
        code, out = self.run_main("icon-link", "--page", self.page)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), self.line())

    def test_check(self):
        head = "<!doctype html>\n<html>\n<head>\n<title>SC Guide</title>\n"
        cases = [(head + self.line() + "\n</head>\n", 0),
                 (head + "</head>\n", 1),
                 (head + '<link rel="icon" href="data:,">\n</head>\n', 1),
                 (head + self.line().replace("guide.ico", "other.ico") + "\n", 1),
                 (head + self.line() + "\n" + self.line() + "\n", 1),
                 (head + self.line() + "\n<link rel='shortcut icon' href='x.ico'>\n", 1)]
        for text, want in cases:
            self.page.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
            code, _ = self.run_main("icon-link", "--check", "--page", self.page)
            self.assertEqual(code, want, text)

    def test_no_icon_file(self):
        self.icon.unlink()
        self.assertEqual(self.run_main("icon-link", "--check", "--page", self.page)[0], 1)

    def test_the_real_page(self):
        """The app's own page holds the line, and its Content-Security-Policy allows a `file:` image (a `data:`
        line was refused there: X1-E, T922)."""
        page = Path(gw.PAGE)
        if not gw.icon_file(page).is_file():
            self.skipTest("no guide/app/icon/guide.ico in this tree")
        text = page.read_text(encoding="utf-8")
        self.assertIn("img-src file:", text)
        self.assertEqual(self.run_main("icon-link", "--check", "--page", page)[0], 0)


class Seed(Base):
    def test_seed_then_check_then_launch(self):
        self.assertEqual(self.open_(), 0)
        order = [k for k in self.kinds() if k in ("seed_profile", "seed_ok", "launch")]
        self.assertEqual(order, ["seed_profile", "seed_ok", "launch"])
        (_, _, held, _), = self.launches()
        self.assertTrue(held, "seed_ok did not hold when the browser was started")
        self.assertTrue(REAL_SEED_OK(self.profile)[0])

    def test_a_local_state_that_is_not_json_starts_nothing(self):
        self.profile.mkdir()
        (self.profile / "Local State").write_text("not json", encoding="utf-8")
        self.assertEqual(self.open_(), 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("Local State", self.boxes())
        self.assertIn("nothing was started", self.boxes())

    def test_a_seed_that_does_not_read_back_starts_nothing(self):
        with mock.patch.object(headless, "seed_ok", lambda p: (False, "the seed went missing")):
            self.assertEqual(self.open_(), 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("the seed went missing", self.boxes())

    def test_the_source_names_no_headless_launch(self):
        text = Path(gw.__file__).read_text(encoding="utf-8")
        for name in ("headless.start", "headless.run", "headless.command", "--headless", "--user-data-dir"):
            self.assertNotIn(name, text)


class Running(Base):
    def test_an_open_window_is_brought_forward(self):
        self.in_use = True
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 395212, "why": ""}
        self.assertEqual(self.open_(), 0)
        self.assertIn(("show", 395212), self.calls)
        self.assertEqual(self.launches(), [])
        self.assertNotIn("seed_profile", self.kinds())
        self.assertEqual(self.boxes(), "")

    def test_forward_refused_by_windows_still_starts_nothing(self):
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

    def test_waits_for_another_opener_then_decides_afresh(self):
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

    def test_an_opener_that_never_lets_go(self):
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
    def test_imports_nothing_of_the_dashboards_but_window_and_winutil(self):
        code = ("import sys, json; sys.path.insert(0, sys.argv[1]); %s; "
                "print(json.dumps(sorted(m for m in sys.modules if m.startswith('scdash'))))")
        ours = subprocess.run([sys.executable, "-c", code % "import guide_window", str(TOOLS)],
                              capture_output=True, text=True, check=True).stdout
        theirs = subprocess.run([sys.executable, "-c", code % "import scdash.window, scdash.winutil",
                                 str(TOOLS.parent / "dashboard")], capture_output=True, text=True, check=True).stdout
        ours, theirs = json.loads(ours), json.loads(theirs)
        self.assertEqual(ours, theirs)
        self.assertNotIn("scdash.service", ours)
        self.assertNotIn("scdash.server", ours)

    def test_open_opens_no_socket(self):
        def no_socket(*a, **k):
            raise AssertionError("a socket was opened")

        with mock.patch.object(socket, "socket", no_socket):
            self.assertEqual(self.open_("--route", "#/ores"), 0)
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
    def test_with_the_windows_id(self):
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 5, "why": ""}
        code, out = self.shortcut("--folder", self.tmp / "out", "--desktop")
        self.assertEqual(code, 0)
        self.assertIn("Taskbar identity: %s" % APP_ID, out)
        self.assertEqual([w["path"] for w in self.written],
                         [(self.tmp / "out").resolve() / "SC Guide.lnk", self.tmp / "desktop" / "SC Guide.lnk"])
        for w in self.written:
            want = "pythonw.exe" if Path(sys.executable).with_name("pythonw.exe").is_file() else Path(sys.executable).name
            self.assertEqual(w["target"].name.lower(), want.lower())
            self.assertTrue(w["arguments"].startswith('"%s" open' % Path(gw.__file__).resolve()), w["arguments"])
            self.assertNotIn("--side", w["arguments"])
            self.assertEqual(w["icon"], (self.icon.resolve(), 0))
            self.assertEqual(Path(w["workdir"]), gw.REPO)
            self.assertEqual(w["description"], gw.SCREENS["main"]["description"])
            self.assertEqual(w["app_id"], APP_ID)

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_without_an_id(self):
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
    def test_the_default_folder_is_the_data_folder_not_the_tracked_app_folder(self):
        code, _ = self.run_main("shortcut", "--page", self.page)
        self.assertEqual(code, 3)
        self.assertEqual(self.written[0]["path"], self.status.parent.resolve() / "SC Guide.lnk")
        self.assertNotEqual(self.written[0]["path"].parent, self.page.resolve().parent)
        self.assertEqual(self.written[0]["arguments"], '"%s" open --page "%s"' % (Path(gw.__file__).resolve(),
                                                                                  self.page.resolve()))

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_no_icon_file_writes_the_link_without_one(self):
        self.icon.unlink()
        self.assertEqual(self.shortcut("--folder", self.tmp / "out")[0], 3)
        self.assertIsNone(self.written[0]["icon"])

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_the_arguments_make_a_real_link(self):
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 5, "why": ""}
        self.shortcut("--folder", self.tmp / "out", "--side")
        w = self.written[0]
        REAL_WRITE_SHORTCUT(w["path"], w["target"], w["arguments"], workdir=w["workdir"],
                            description=w["description"], icon=w["icon"])
        back = winutil.read_shortcut(w["path"])
        self.assertEqual(back["arguments"], w["arguments"])
        self.assertEqual(Path(back["target"]), w["target"])
        self.assertEqual((Path(back["icon"][0]), back["icon"][1]), w["icon"])
        self.assertEqual(gw.screen_of(back["arguments"]), "side")

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_status_prints_one_taskbar_line(self):
        pins = self.tmp / "pins"
        pins.mkdir()
        script = Path(gw.__file__).resolve()
        ours, other, side = pins / "SC Guide.lnk", pins / "Brave.lnk", pins / "SC Guide (side screen).lnk"
        REAL_WRITE_SHORTCUT(ours, Path(sys.executable), '"%s" open' % script)
        REAL_WRITE_SHORTCUT(other, Path(sys.executable), "--profile-directory=Default")
        REAL_WRITE_SHORTCUT(side, Path(sys.executable), '"%s" open --side' % script)
        old = pins / "old.lnk"
        REAL_WRITE_SHORTCUT(old, self.page)
        (self.tmp / "desktop").mkdir()
        REAL_WRITE_SHORTCUT(self.tmp / "desktop" / "SC Guide.lnk", Path(sys.executable), "x")
        REAL_WRITE_SHORTCUT(self.tmp / "desktop" / "SC Guide (side screen).lnk", Path(sys.executable), "y")
        seen = []

        def state(identity, shortcuts):
            seen.append((identity, shortcuts))
            return {"state": "closed", "text": "Taskbar   the window is not open"}

        with mock.patch.object(window, "taskbar_state", state, create=True), \
                mock.patch.object(winutil, "taskbar_pins", lambda: [ours, other, side, old], create=True):
            code, out = self.run_main("status", "--page", self.page, "--profile", self.profile,
                                      "--manifest", self.manifest)
            self.assertEqual(code, 0)
            self.assertEqual([ln for ln in out.splitlines() if ln.startswith("Taskbar")],
                             ["Taskbar   the window is not open"])
            code, _ = self.run_main("status", "--side", "--page", self.page, "--profile", self.profile)
            self.assertEqual(code, 0)
        (identity, main_links), (_, side_links) = seen
        self.assertEqual(identity["why"], "no window is open")
        self.assertEqual([(s["where"], Path(s["path"]).name) for s in main_links],
                         [("Desktop", "SC Guide.lnk"), ("pinned", "SC Guide.lnk"), ("pinned", "old.lnk")])
        self.assertEqual([(s["where"], Path(s["path"]).name) for s in side_links],
                         [("Desktop", "SC Guide (side screen).lnk"), ("pinned", "SC Guide (side screen).lnk")])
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


@unittest.skipIf(REAL_ICON_LINK is None or REAL_TASKBAR_STATE is None, "T627 stage B1's functions are not on this tree")
class WithB1(Base):
    """The commands with T627 stage B1's own `window.icon_link` and `window.taskbar_state`, not fakes."""

    def test_icon_link_round_trip(self):
        """The line links the file, whatever its frames, and never asks `window.icon_link` (a `data:` line)."""
        self.icon.write_bytes(tiny_ico((16, 24)))
        with mock.patch.object(window, "icon_link", mock.Mock(side_effect=AssertionError("data: line asked for"))):
            code, out = self.run_main("icon-link", "--page", self.page)
            self.assertEqual((code, out.strip()), (0, '<link rel="icon" type="image/x-icon" href="icon/guide.ico">'))
            self.assertEqual(self.run_main("icon-link", "--check", "--page", self.page)[0], 1)
            self.page.write_text("<title>t</title>\n%s\n" % out.strip(), encoding="utf-8")
            self.assertEqual(self.run_main("icon-link", "--check", "--page", self.page)[0], 0)

    def test_status_with_the_real_taskbar_state(self):
        with mock.patch.object(window, "taskbar_state", REAL_TASKBAR_STATE), \
                mock.patch.object(winutil, "taskbar_pins", lambda: []):
            code, out = self.run_main("status", "--page", self.page, "--profile", self.profile)
        self.assertEqual(code, 0)
        lines = [ln for ln in out.splitlines() if ln.startswith("Taskbar")]
        self.assertEqual(len(lines), 1, out)
        self.assertIn("not open", lines[0])


class Profile(Base):
    def test_the_default_profile(self):
        self.assertEqual(gw.default_profile({"LOCALAPPDATA": r"X:\local"}), Path(r"X:\local") / "scdash" / "guide")
        self.assertEqual(self.run_main("open", "--page", self.page, "--manifest", self.manifest)[0], 0)
        self.assertIn("--user-data-dir=%s" % (self.tmp / "local app data" / "scdash" / "guide"), self.cmd())

    def test_no_localappdata_refuses(self):
        with mock.patch.dict(os.environ):
            del os.environ["LOCALAPPDATA"]
            self.assertEqual(self.run_main("open", "--page", self.page)[0], 1)
        self.assertEqual(self.launches(), [])
        self.assertIn("LOCALAPPDATA", self.boxes())
        self.assertFalse(self.status.exists())

    def test_the_dashboards_profile_refuses(self):
        dash = window.profile_dir()
        for spelling in (str(dash), str(dash).upper(), str(dash) + os.sep):
            self.calls.clear()
            self.assertEqual(self.run_main("open", "--page", self.page, "--profile", spelling)[0], 1, spelling)
            self.assertEqual(self.launches(), [])
            self.assertIn("dashboard", self.boxes())
            self.assertNotIn("seed_profile", self.kinds())
        self.assertFalse(dash.exists())

    def test_a_relative_profile_refuses(self):
        self.assertEqual(self.run_main("open", "--page", self.page, "--profile", "rel")[0], 1)
        self.assertEqual(self.launches(), [])

    def refused(self, profile, word):
        """`open`, `close`, `shortcut` and `status` with this --profile: each exits 1, nothing is started or
        seeded, nothing is made under the folder, no status.js is written, and the box names why."""
        before = Path(profile).exists() and sorted(p.name for p in Path(profile).rglob("*"))
        for cmd in ("open", "close", "shortcut", "status"):
            self.calls.clear()
            code, text = self.run_main(cmd, "--page", self.page, "--profile", profile, *(
                ("--folder", self.tmp / "links") if cmd == "shortcut" else ()))
            self.assertEqual(code, 1, (cmd, profile, text))
            self.assertEqual(self.launches(), [], cmd)
            self.assertNotIn("seed_profile", self.kinds(), cmd)
            self.assertIn(word, self.boxes() + text, (cmd, profile))
        self.assertEqual(Path(profile).exists() and sorted(p.name for p in Path(profile).rglob("*")), before)
        self.assertFalse(self.status.exists())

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
        self.refused(gw.REPO / "guide" / "profile", "inside the git repo")
        self.refused(gw.REPO / "guide" / ".." / "tools" / "x", "inside the git repo")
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
        for folder in (self.profile, self.tmp / "User Data", self.tmp / "local app data" / "scdash" / "guide",
                       self.tmp / "local app data" / "scdash" / "guide-side"):
            self.assertEqual(gw.check_profile(folder), folder)


class Route(Base):
    """`open --route "#/..."`: the view to open, on the window's address (plan 4.6)."""

    def app(self):
        (arg,) = [a for a in self.cmd() if a.startswith("--app=")]
        return arg[len("--app="):]

    def test_open_route_ores_opens_that_view(self):
        self.assertEqual(self.open_("--route", "#/ores"), 0)
        self.assertEqual(self.app(), gw.page_uri(self.page) + "#/ores")
        self.assertTrue(self.app().endswith("/index.html#/ores"))

    def test_routes_of_the_plan_go_on_as_typed(self):
        for route in ("#/ship-items?class=Shield&size=2", "#/go/ore:copper", "#/blueprints/bp-a1-b2",
                      "#/search?q=pitman", "#/", "#/a%20b"):
            with self.subTest(route=route):
                self.calls.clear()
                self.assertEqual(self.open_("--route", route), 0)
                self.assertEqual(self.app(), gw.page_uri(self.page) + route)

    def test_what_is_not_a_fragments_plain_character_is_encoded(self):
        self.assertEqual(gw.check_route('#/search?q=Pitman laser "x" <b>#2'),
                         "#/search?q=Pitman%20laser%20%22x%22%20%3Cb%3E%232")
        self.assertEqual(gw.check_route("#/search?q=Ã©t\\^`{|}"), "#/search?q=%C3%83%C2%A9t%5C%5E%60%7B%7C%7D")
        self.assertEqual(gw.check_route("#/a%2"), "#/a%252")
        self.assertEqual(gw.check_route("#/100%"), "#/100%25")
        self.assertEqual(gw.check_route("#/a%41b%zz"), "#/a%41b%25zz")
        self.assertIsNone(gw.check_route(None))
        self.assertEqual(self.open_("--route", "#/search?q=a b"), 0)
        self.assertEqual(self.app(), gw.page_uri(self.page) + "#/search?q=a%20b")
        self.assertFalse([a for a in self.cmd() if " " in a and a.startswith("--app=")])

    def test_a_route_that_is_not_one_starts_nothing_and_writes_nothing(self):
        for route in ("ores", "/ores", "#ores", "", "#", "#/a\nb", "#/a\tb", "#/\x7f", "#/\x85", "#/a\u2028b",
                      "#/" + "a" * (gw.ROUTE_MAX - 1), "#/\ud800"):
            with self.subTest(route=route[:20]):
                self.calls.clear()
                self.assertEqual(self.open_("--route", route), 1)
                self.assertEqual(self.launches(), [])
                self.assertNotIn("in_use", self.kinds())
                self.assertNotIn("seed_profile", self.kinds())
                self.assertIn("route", self.boxes())
                self.assertFalse(self.status.exists())
        self.assertEqual(len(gw.check_route("#/" + "a" * (gw.ROUTE_MAX - 2))), gw.ROUTE_MAX)

    def test_the_saved_place_is_found_whatever_the_route(self):
        self.write_prefs(GOOD_LEAF)
        self.assertEqual(self.open_("--route", "#/blueprints?owned=1"), 0)
        self.assertIn("--window-position=300,200", self.cmd())
        self.assertIn("--window-size=1000,700", self.cmd())

    def test_the_route_is_in_status_js(self):
        self.assertEqual(self.open_("--route", "#/ores"), 0)
        (_, _, _, status), = self.launches()
        self.assertEqual(parse_status(status)["route"], "#/ores")
        self.calls.clear()
        self.assertEqual(self.open_(), 0)
        self.assertIsNone(self.record()["route"])

    def test_the_window_already_open_gets_the_route_in_status_js_and_no_second_window(self):
        self.in_use = True
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 77, "why": ""}
        with mock.patch.object(gw, "HAS_CONSOLE", True):
            code, out = self.run_main("open", "--page", self.page, "--profile", self.profile,
                                      "--manifest", self.manifest, "--route", "#/go/ore:copper")
        self.assertEqual(code, 0)
        self.assertEqual(self.launches(), [])
        self.assertIn(("show", 77), self.calls)
        self.assertEqual(self.record()["route"], "#/go/ore:copper")
        self.assertIn("The route #/go/ore:copper is in status.js", out)


class Status(Base):
    """status.js: written at each open, before the window is shown or started, from build_manifest.id."""

    def test_written_before_the_launch_with_the_build(self):
        self.assertEqual(self.open_(), 0)
        (_, _, _, status), = self.launches()
        self.assertIsNotNone(status, "status.js was not there when the browser was started")
        self.assertEqual(parse_status(status), {"schema": 1, "written": "2027-01-05T09:30:00-08:00", "screen": "main",
                                                "route": None, "manifest": "read", "build": WANT_BUILD})
        self.assertEqual(self.status.read_text(encoding="ascii"), status)

    def test_the_form_of_every_app_data_file(self):
        self.assertEqual(self.open_(), 0)
        raw = self.status.read_bytes()
        self.assertTrue(raw.startswith(b'SCG.put("status", JSON.parse("'), raw[:60])
        self.assertTrue(raw.endswith(b'"));\n'))
        self.assertEqual(raw.count(b"\n"), 1)
        raw.decode("ascii")
        self.assertEqual(sorted(p.name for p in self.status.parent.iterdir()), ["status.js"])   # no temp left

    def test_a_manifest_text_cannot_end_a_script_or_break_a_line(self):
        bad = '</script><script>alert(1)</script>\u2028\u2029"\\'
        doc = {"Data": dict(MANIFEST["Data"], Version=bad, Branch="sc-\u00e9")}
        self.manifest.write_text(json.dumps(doc), encoding="utf-8")
        self.assertEqual(self.open_(), 0)
        raw = self.status.read_bytes()
        for piece in (b"<", b"\xe2\x80\xa8", b"\xe2\x80\xa9"):
            self.assertNotIn(piece, raw)
        rec = self.record()
        self.assertEqual(rec["build"]["version"], bad.strip())
        self.assertEqual(rec["build"]["branch"], "sc-\u00e9")

    def test_a_manifest_missing_or_unreadable_gives_no_build_and_the_window_still_opens(self):
        cases = [("missing", None), ("unreadable", b"not json"), ("unreadable", b"[1, 2]"),
                 ("unreadable", b'{"Data": []}'), ("unreadable", b"{}"), ("unreadable", b"\xff\xfe\x00{"),
                 ("unreadable", b'{"Data": {"Version": "' + b"9" * gw.MANIFEST_MAX + b'"}}')]
        for state, body in cases:
            with self.subTest(state=state, body=body if body is None else body[:30]):
                self.calls.clear()
                if body is None:
                    self.manifest.unlink(missing_ok=True)
                else:
                    self.manifest.write_bytes(body)
                self.assertEqual(self.open_(), 0)
                self.assertEqual(len(self.launches()), 1)
                rec = self.record()
                self.assertEqual((rec["manifest"], rec["build"]), (state, None))
        self.assertEqual(gw.read_build(None), (None, "missing"))
        self.assertEqual(gw.read_build(self.tmp), (None, "missing"))                # a folder

    def test_fields_that_are_not_usable_text_are_null_one_by_one(self):
        data = {"Version": " 9.9.100.10000 ", "RequestedP4ChangeNum": 10000001, "Branch": "",
                "BuildDateStamp": "x" * (gw.FIELD_MAX + 1)}
        self.manifest.write_bytes(b"\xef\xbb\xbf" + json.dumps({"Data": data}).encode("utf-8"))   # with a BOM
        self.assertEqual(gw.read_build(self.manifest),
                         ({"version": "9.9.100.10000", "change": None, "branch": None, "date": None}, "read"))
        self.manifest.write_text(json.dumps({"Data": {"Branch": "b"}}), encoding="utf-8")
        self.assertEqual(gw.read_build(self.manifest),
                         ({"version": None, "change": None, "branch": "b", "date": None}, "read"))

    def test_written_when_the_window_is_already_open(self):
        self.in_use = True
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 9, "why": ""}
        self.assertEqual(self.open_(), 0)
        self.assertEqual(self.launches(), [])
        self.assertEqual(self.record()["build"], WANT_BUILD)

    def test_not_written_when_the_page_is_missing(self):
        self.page.unlink()
        self.assertEqual(self.open_(), 1)
        self.assertFalse(self.status.exists())

    def test_a_status_file_that_cannot_be_written_does_not_stop_the_open(self):
        self.status.parent.parent.joinpath("data").write_text("a file where the folder should be", encoding="utf-8")
        with mock.patch.object(gw, "HAS_CONSOLE", True):
            code, out = self.run_main("open", "--page", self.page, "--profile", self.profile,
                                      "--manifest", self.manifest, "--route", "#/ores")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.launches()), 1)
        self.assertIn("Could not write", out)
        # the window open, and the file not written: the route is not said to be in it
        self.calls.clear()
        self.in_use = True
        self.identity = {"app_id": APP_ID, "windows": 1, "hwnd": 9, "why": ""}
        with mock.patch.object(gw, "HAS_CONSOLE", True):
            code, out = self.run_main("open", "--page", self.page, "--profile", self.profile,
                                      "--manifest", self.manifest, "--route", "#/ores")
        self.assertEqual(code, 0)
        self.assertNotIn("is in status.js", out)

    def test_the_rename_is_retried_while_a_reader_holds_the_file(self):
        tries = []

        def held(src, dst):
            tries.append(dst)
            if len(tries) < 3:
                raise PermissionError(13, "held by a reader")
            return REAL_REPLACE(src, dst)

        slept = []
        with mock.patch.object(gw.os, "replace", held), mock.patch.object(gw, "SLEEP", slept.append):
            gw.write_status(self.status, "x;\n")
        self.assertEqual(len(tries), 3)
        self.assertEqual(slept, [gw.WRITE_PAUSE] * 2)
        self.assertEqual(self.status.read_text(encoding="ascii"), "x;\n")

        def always(src, dst):
            raise PermissionError(13, "held by a reader")

        with mock.patch.object(gw.os, "replace", always), mock.patch.object(gw, "SLEEP", lambda d: None):
            with self.assertRaises(PermissionError):
                gw.write_status(self.status, "y;\n")
        self.assertEqual(self.status.read_text(encoding="ascii"), "x;\n")           # the old one whole
        self.assertEqual(sorted(p.name for p in self.status.parent.iterdir()), ["status.js"])

    def test_the_default_manifest_is_the_live_folders(self):
        live = self.tmp / "LIVE"
        with mock.patch.dict(os.environ, {"SCDASH_LIVE": str(live)}):
            self.assertEqual(gw.default_manifest(), live / "build_manifest.id")
        with mock.patch.object(gw.config, "live_folder", lambda settings=None: None):
            self.assertIsNone(gw.default_manifest())
            self.assertEqual(self.run_main("open", "--page", self.page, "--profile", self.profile)[0], 0)
        self.assertEqual(self.record()["manifest"], "missing")

    def test_status_names_the_build_and_the_file(self):
        code, out = self.run_main("status", "--page", self.page, "--profile", self.profile,
                                  "--manifest", self.manifest)
        self.assertEqual(code, 0)
        self.assertIn("Build     9.9.100.10000 (sc-alpha-9.9.0, from build_manifest.id)", out.splitlines())
        self.assertIn("Status    %s (not written yet: `open` writes it)" % self.status.resolve(), out.splitlines())
        self.assertFalse(self.status.exists())                                      # status writes nothing
        self.open_()
        out = self.run_main("status", "--page", self.page, "--profile", self.profile, "--manifest", self.tmp / "no")[1]
        self.assertIn("Build     not known (build_manifest.id missing)", out.splitlines())
        self.assertIn("Status    %s" % self.status.resolve(), out.splitlines())

    def test_the_installed_build(self):
        manifest = gw.default_manifest()
        if manifest is None or not manifest.is_file():
            self.skipTest("no build_manifest.id found (in a worktree, set SCDASH_LIVE to the game's LIVE folder)")
        want = json.loads(manifest.read_bytes().decode("utf-8-sig"))["Data"]["Version"]
        self.assertEqual(self.run_main("open", "--page", self.page, "--profile", self.profile)[0], 0)
        rec = self.record()
        self.assertEqual((rec["manifest"], rec["build"]["version"]), ("read", want))


class Side(Base):
    """`--side`: the side screen's window (U2), its own profile, place and shortcut."""

    def side_open(self, *extra):
        return self.run_main("open", "--side", "--page", self.page, "--manifest", self.manifest, *extra)[0]

    def test_its_own_profile(self):
        self.assertEqual(gw.default_profile({"LOCALAPPDATA": r"X:\local"}, "side"),
                         Path(r"X:\local") / "scdash" / "guide-side")
        self.assertNotEqual(gw.default_profile({"LOCALAPPDATA": "X:"}, "side"), gw.default_profile({"LOCALAPPDATA": "X:"}))
        self.assertEqual(self.side_open(), 0)
        self.assertIn("--user-data-dir=%s" % (self.tmp / "local app data" / "scdash" / "guide-side"), self.cmd())
        self.assertEqual(self.record()["screen"], "side")

    def test_placed_and_sized_for_the_side_display(self):
        self.monitors = MON_TWO
        self.assertEqual(self.side_open(), 0)
        x, y, w, h = window.side_rect(SIDE, MON_4K[0])
        cmd = self.cmd()
        self.assertIn("--window-position=%d,%d" % (x, y), cmd)
        self.assertIn("--window-size=%d,%d" % (w, h), cmd)
        self.assertIn("--start-maximized", cmd)
        self.assertNotIn("--start-fullscreen", cmd)
        l, t, r, b = SIDE["bounds"]
        self.assertTrue(l <= x and x + w <= r and t <= y and y + h <= b, (x, y, w, h))

    def test_the_side_sized_display_is_taken_among_others(self):
        other = {"bounds": (-1920, 0, 0, 1200), "work": (-1920, 0, 0, 1160), "primary": False, "scale": 1.0}
        place = gw.default_place([other, MON_4K[0], SIDE], "side")
        x, y = place["position"]
        self.assertTrue(3840 <= x < 4920, place)
        self.assertEqual(place["where"], "side")
        # none of the side monitor's size: the first listed that is not the primary
        self.assertTrue(gw.default_place([MON_4K[0], other], "side")["position"][0] < 0)

    def test_with_one_display_the_main_default_and_said_so(self):
        place = gw.default_place(MON_1080, "side")
        main = gw.default_place(MON_1080)
        self.assertEqual((place["position"], place["size"], place["maximized"]),
                         (main["position"], main["size"], main["maximized"]))
        self.assertIn("no second display", gw.place_text(place))
        with mock.patch.object(gw, "HAS_CONSOLE", True):
            code, out = self.run_main("open", "--side", "--page", self.page, "--manifest", self.manifest)
        self.assertEqual(code, 0)
        self.assertIn("no second display", out)
        self.assertNotIn("--start-maximized", self.cmd())

    def test_the_main_window_is_not_moved_by_a_second_display(self):
        self.assertEqual(gw.default_place(MON_TWO), gw.default_place(MON_4K))
        self.monitors = MON_TWO
        self.assertEqual(self.open_(), 0)
        self.assertNotIn("--start-maximized", self.cmd())

    def test_each_window_remembers_its_own_place(self):
        self.monitors = MON_TWO
        main_profile = self.tmp / "local app data" / "scdash" / "guide"
        side_profile = self.tmp / "local app data" / "scdash" / "guide-side"
        self.write_prefs(GOOD_LEAF, profile=main_profile)
        on_side = dict(GOOD_LEAF, left=3900, top=100, right=4900, bottom=1800)
        self.write_prefs(on_side, profile=side_profile)
        self.assertEqual(self.side_open(), 0)
        self.assertIn("--window-position=3900,100", self.cmd())
        self.assertNotIn("--start-maximized", self.cmd())
        self.calls.clear()
        self.assertEqual(self.run_main("open", "--page", self.page, "--manifest", self.manifest)[0], 0)
        self.assertIn("--window-position=300,200", self.cmd())

    @unittest.skipUnless(winutil.IS_WINDOWS, "a .lnk is a Windows file")
    def test_its_own_shortcut(self):
        written = []
        with mock.patch.object(winutil, "write_shortcut", lambda path, target, arguments="", **k:
                               written.append((Path(path), arguments, k))):
            code, _ = self.run_main("shortcut", "--side", "--page", self.page, "--folder", self.tmp / "out")
        self.assertEqual(code, 3)
        (path, arguments, k), = written
        self.assertEqual(path.name, "SC Guide (side screen).lnk")
        self.assertTrue(arguments.startswith('"%s" open --side' % Path(gw.__file__).resolve()), arguments)
        self.assertEqual(k["description"], gw.SCREENS["side"]["description"])
        self.assertNotEqual(gw.SCREENS["side"]["shortcut"], gw.SCREENS["main"]["shortcut"])

    def test_screen_of_reads_only_a_word_of_its_own(self):
        script = '"C:\\x\\guide_window.py"'
        for args, want in (("%s open" % script, "main"), ("%s open --side" % script, "side"),
                           ('%s open --side --page "C:\\p\\index.html"' % script, "side"),
                           ('%s open --page "C:\\a --side b\\index.html"' % script, "main"),
                           ("%s open --sideways" % script, "main"), ("", "main"), (None, "main")):
            with self.subTest(args=args):
                self.assertEqual(gw.screen_of(args), want)


if __name__ == "__main__":
    unittest.main(verbosity=1)
