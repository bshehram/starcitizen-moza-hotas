"""SC Guide in a window of its own (plan T854, stage S5): the app, `guide/app/index.html`, opened as an
Edge app window from a browser profile of its own, with the taskbar button of that window carried by
its shortcut. Made from the retired window tool (plan T627, stage B2), which the cutover (plan T854
section 7.1) removed; nothing here imported it.

    python tools/guide_window.py open [--side] [--route "#/ores"]
        Write guide/data/status.js, then open the window, or bring it forward when it is already
        open. Run by the shortcuts with `pythonw` (no console): what the user must see then goes
        into a message box.
    python tools/guide_window.py shortcut [--side] [--desktop] [--folder DIR]
        Write `SC Guide.lnk` (with --side `SC Guide (side screen).lnk`) into guide/data/, or DIR,
        and with --desktop also onto the Desktop: pythonw running this script's `open` (with
        --side for the side screen's), the app's icon, and the taskbar id read from that open
        window. Exit 0 with the id, 3 without it (the window was not open), 1 when a write failed.
    python tools/guide_window.py close [--side]
        Ask that window to close and wait until its browser has ended (Setup runs it before it takes
        the guide away). Exit 0 when none is open now, 1 when it is still open.
    python tools/guide_window.py status [--side]
        The page, the profile, the place the next window opens at, the installed build, the
        status file, and one `Taskbar` line.
    python tools/guide_window.py icon-link [--check]
        Print the page's icon line for guide/app/icon/guide.ico; with --check, exit 0 when the page
        holds exactly that line and 1 when it does not.

Every command takes `--page` (default guide/app/index.html), `--profile` (default the screen's
profile folder) and `--side`; `open` and `status` take `--manifest` (default the game's
`build_manifest.id`), for tests and proofs.

**Two windows, each its own** (the user's answer U2, Dec 15: its own window on the side monitor,
with a second shortcut placed for that screen). The main screen's window runs from
`%LOCALAPPDATA%\\scdash\\guide`, the side screen's (`--side`) from `%LOCALAPPDATA%\\scdash\\guide-side`.
A profile folder is where Edge saves a window's place, and it decides the window's taskbar id, so
each of the two remembers its own place and has its own button. With no saved place, the main
screen's window opens centered on the primary display and the side screen's on the second display,
maximized there (`side_place`: the dashboard's own choice of the side display and of a window on it,
`window._pick_side` and `window.side_rect`); with one display only, the side screen's opens at the
main screen's default and says so.

**The route.** `--route "#/<section>..."` opens the app at that view: the route is the address's
fragment (plan 4.6). It must start with `#/`, holds no control character and at most ROUTE_MAX
characters; anything outside a fragment's plain characters is percent-encoded (`check_route`). Edge
given a page's `file://` address with a route on its command line hands the page that route as
`location.hash` (`#/ores`, and `#/search?q=a%20b` for `#/search?q=a b`) [seen 2026-12-15, T858: a
headless Edge through `tools/headless.py`, `--dump-dom`; app mode itself was not tried]. The
place Edge saved is looked up by the address without the route, so every route opens at the one
saved place [verify: that Edge files an app window's place, and its taskbar id, by the address
without its fragment was not seen; the address with no fragment was, T627 stage P]. When the window
is already open, a second window is never started (below): the route then goes into `status.js`
only, for the app to take when it reads that file again (it does on focus, plan 4.6, R-A8) [verify:
the app's side of this is stage S1's].

**`status.js`** (plan 4.4 and 4.6): at each open, before the window is shown or started, the file
`data/status.js` beside the app's folder (`guide/data/status.js`) is written from the game's
`build_manifest.id`: the installed build (version, change, branch, date), the time, the screen and
the route asked for. It is one classic script in the form of every app data file,
`SCG.put("status", JSON.parse("..."))`. A manifest that is missing or cannot be read gives a build
of `null` and the reason in `manifest`; a status file that cannot be written is said (with a
console) and never stops the open. Two small reads, nothing heavy: it may run while the game runs.

**No server.** The window shows the page's own file (`Path.as_uri()`), so it needs neither the
dashboard's service nor anything else running. Of the dashboard's package only `scdash.window` and
`scdash.winutil` are imported (with what they import); this script opens no socket.

**A profile of its own,** never the dashboard's: the dashboard's service asks every window of the
dashboard's profile to close when the RSI Launcher exits, and the dashboard's `open` reads "profile
in use" as "the dashboard is open".

**`open`, one opener at a time** (`window.OpenerLock` on the profile, held until the started
browser's lock file appears, 5 s at most):

1. The page is not a file: say so, start nothing, write nothing (exit 1).
2. Write `status.js` (above).
3. The profile is in use: never a second window (the lead's ruling on review T635, F5). Bring the
   window `find_window` finds forward (`winutil.show_window`), whatever kinds of window are open,
   start nothing (exit 0). No window found (a browser still running with its window closed, or
   Windows could not be read): say so, start nothing (exit 1).
4. Not in use: seed the profile (`headless.seed_profile`), then read the seed back
   (`headless.seed_ok`). Either fails: start nothing, say why (exit 1). A Chromium browser on a
   profile without that answer tries a Windows sign-in with an empty password (T345; memory
   `browser-tests-lock-windows-account`), so this comes before every launch.
5. Launch (`window.launch(window.command(...))`): app mode at the page and its route, the quiet
   switches, and the window's place. Exit 0.

**The place.** Edge saves an app window's place when it closes, in the profile's
`Default\\Preferences` under `browser.app_window_placement`, filed under the app name split at its
dots, and then does not find it again: with no placement switch the window opens at Edge's default
[seen 2026-12-11, T627 stage P, P5]. So every launch hands the saved place back
(`--window-position`, `--window-size`, and `--start-maximized` when it was maximized), when it is
whole and fits a display that is there now (`on_display`); otherwise the screen's default place.
Nothing here writes a place, or anything else in the profile but the seed: the browser saves, this
script reads. Edge's file is its own and can change shape: anything not of the shape seen gives the
default place, never an error.

**The taskbar id is read, never set and never computed** (plan T627 4.1): `shortcut` writes on the
link the id Windows holds for the open window (`window.app_identity`), and `status` compares it with
the screen's shortcuts (`window.taskbar_state`). Pinning is the user's: nothing here pins, unpins or
writes among the pinned links (`winutil.taskbar_pins` only lists them).

Standard library only. Tests: `python tools/test_guide_window.py` (no browser is started, no window
opened, no real shortcut or profile touched).
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import traceback
import urllib.parse
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
DASHBOARD = REPO / "dashboard"
for _p in (str(DASHBOARD), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scdash import config, window, winutil     # noqa: E402  (the dashboard's own window code)
import headless                                 # noqa: E402  (only seed_profile, seed_ok, NotSeeded)

# Read before anything replaces the streams: under pythonw (the shortcut) there are none.
HAS_CONSOLE = sys.stdout is not None

TITLE = "SC Guide"
PAGE = REPO / "guide" / "app" / "index.html"
ICON_PARTS = ("icon", "guide.ico")          # beside the page: guide/app/icon/guide.ico
DATA_NAME = "data"                          # the app's data folder, beside its own: guide/data
STATUS_NAME = "status.js"                   # guide/data/status.js, git-ignored with guide/data/
MANIFEST_NAME = "build_manifest.id"

# The two windows (U2). Each a profile folder of its own (its own place, its own taskbar id) and a
# shortcut of its own. Shortcuts are git-ignored (*.lnk): a shortcut holds absolute paths.
SCREENS = {
    "main": {"profile": ("scdash", "guide"), "shown": r"%LOCALAPPDATA%\scdash\guide",
             "shortcut": "SC Guide.lnk", "description": "Star Citizen guide (local app)",
             "window": "SC Guide's window"},
    "side": {"profile": ("scdash", "guide-side"), "shown": r"%LOCALAPPDATA%\scdash\guide-side",
             "shortcut": "SC Guide (side screen).lnk",
             "description": "Star Citizen guide on the side screen (local app)",
             "window": "SC Guide's side-screen window"},
}

PREFS_PARTS = ("Default", "Preferences")
PREFS_MAX = 32 << 20                        # a larger Preferences is not read (default place)
MIN_SIZE = (300, 200)                       # a saved place smaller than this is not used
ON_DISPLAY = (200, 100)                     # a saved place's top-left corner of this size lies in a work area
FRAME_SLACK = 16                            # ... and the place may reach this far past the work area's edges
DEFAULT_MAX = (1600, 1600)                  # the main screen's default place: at most this size,
DEFAULT_INSET = 80                          # and at least this far inside the work area on every side
NO_DISPLAY_PLACE = {"position": (80, 80), "size": (1280, 800), "maximized": False, "from": "default"}

ROUTE_MAX = 1000                            # a longer route is refused
ROUTE_SAFE = "/?:@!$&'()*+,;=-._~%"         # a fragment's plain characters (RFC 3986), kept as typed
LONE_PERCENT = re.compile(r"%(?![0-9A-Fa-f]{2})")

MANIFEST_MAX = 64 << 10                     # a larger build_manifest.id is not read
BUILD_FIELDS = (("version", "Version"), ("change", "RequestedP4ChangeNum"), ("branch", "Branch"),
                ("date", "BuildDateStamp"))
FIELD_MAX = 200                             # a manifest text longer than this is not kept
STATUS_SCHEMA = 1
WRITE_TRIES = 20                            # status.js's rename is retried this often while a reader holds it,
WRITE_PAUSE = 0.1                           # this long apart

# The lock is held from before the decision until the started browser's lock file appears
# (window.LOCKFILE_WAIT at most), so a second opener waits that long and a margin.
OPENER_WAIT = window.LOCKFILE_WAIT + window.LOCK_SLACK
CLOCK = time.monotonic                      # seams for the tests' fake clock
SLEEP = time.sleep


def NOW():
    """The time status.js says it was written, local with its offset (a seam for the tests)."""
    return datetime.datetime.now().astimezone()


ICON_LINE_RE = re.compile(r"<link\b[^>]*\brel\s*=\s*[\"']?[^\"'>]*\bicon\b", re.IGNORECASE)


class Stop(Exception):
    """A refusal for the user, with the exit code."""

    def __init__(self, text, code=1):
        super().__init__(text)
        self.code = code


# ---------------------------------------------------------------------------- what the user sees

class Out:
    """Where a command tells the user things. With a console, everything is printed. Without one
    (pythonw from the shortcut), what the user must see goes into a message box and the rest
    nowhere: the window appearing is the news."""

    def __init__(self, console):
        self.console = console

    def say(self, text):
        if self.console:
            print(text)

    def tell(self, text):
        """Something the user must see though nothing failed. Returns 0."""
        if self.console:
            print(text)
        else:
            winutil.message_box(TITLE, text, error=False)
        return 0

    def fail(self, text, code=1):
        if self.console:
            print(text)
        else:
            winutil.message_box(TITLE, text, error=True)
        return code


# ---------------------------------------------------------------------------- the page, the profile, the route

def page_uri(page):
    """The window's address without a route: the page's own file, as `Path.as_uri()` spells it."""
    return Path(page).resolve().as_uri()


def icon_file(page):
    """The app's icon: guide/app/icon/guide.ico, beside the page."""
    return Path(page).resolve().parent.joinpath(*ICON_PARTS)


def data_folder(page):
    """The app's data folder: `data` beside the page's folder (guide/app -> guide/data)."""
    return Path(page).resolve().parent.parent / DATA_NAME


def status_file(page):
    return data_folder(page) / STATUS_NAME


def default_profile(env=None, screen="main"):
    """The screen's profile folder under LOCALAPPDATA. Refused (`Stop`) when LOCALAPPDATA is not set:
    a folder guessed from elsewhere could be the dashboard's fallback or nobody's."""
    base = (os.environ if env is None else env).get("LOCALAPPDATA")
    if not base:
        raise Stop("LOCALAPPDATA is not set, so SC Guide's profile folder (%s) is not known: nothing was "
                   "started. Give one with --profile." % SCREENS[screen]["shown"])
    return Path(base).joinpath(*SCREENS[screen]["profile"])


def _folder_key(path):
    try:
        text = str(Path(path).resolve())
    except (OSError, ValueError, RuntimeError):
        text = str(path)
    if text.startswith("\\\\?\\"):
        text = text[4:]
    return os.path.normcase(text).rstrip("\\/")


def dashboard_profiles():
    """The dashboard's profile folders: the default (`window.profile_dir()`) and, when the
    dashboard's settings name another, that one. A setting that cannot be read is passed over."""
    out = []
    try:
        out.append(window.profile_dir())
    except Exception:                                  # noqa: BLE001 - the default may be refused; nothing to compare
        pass
    try:
        settings, _notes = config.load_settings(config.DATA_DIR)
        named = (settings.get("window") or {}).get("profile")
        if named:
            out.append(window.profile_dir(named))
    except Exception:                                  # noqa: BLE001 - no settings, or a refused one
        pass
    return out


def repo_above(folder):
    """The first of `folder` and the folders above it that holds `.git` (a repo's folder, or a
    worktree's file), or None. A folder that cannot be looked at is taken for one."""
    for q in (folder, *folder.parents):
        try:
            if (q / ".git").exists():
                return q
        except (OSError, ValueError):
            return q
    return None


def _live():
    """The game's LIVE folder as the dashboard finds it with no settings (`config.live_folder()`),
    resolved; None when none is known."""
    try:
        live = config.live_folder()
        return Path(window._plain(Path(live).resolve())) if live else None
    except Exception:                                  # noqa: BLE001 - no LIVE folder known: nothing to compare
        return None


def check_profile(profile):
    """The profile folder to use, as a Path. Refused (`Stop`): not a full path, or one of the
    dashboard's profile folders (in any letter case). Refused too, as `window.profile_dir` refuses
    them for the dashboard's (review T635, F4; its own tests, `window._everyday_profile` and
    `window._inside`, on the folder with links and `..` resolved):

    - a browser's own everyday profile, or a folder inside one: Edge's or Chrome's `User Data` (any
      channel), Brave's, Vivaldi's or Chromium's, or any `User Data` folder holding `Local State`.
      Preparing it would write into the user's own browser settings, and the window would run with
      their sign-ins and extensions;
    - a folder inside a git repo (this one, or any folder with a `.git` in it or above it, a
      worktree's included), or inside the game's LIVE folder: the browser writes its profile there
      for as long as the window is open."""
    p = Path(profile)
    if not p.is_absolute():
        raise Stop("The profile folder %r is not a full path: nothing was started." % str(profile))
    key = _folder_key(p)
    for d in dashboard_profiles():
        if key == _folder_key(d):
            raise Stop("The profile folder %s is the dashboard's: SC Guide's window runs from a profile of its own "
                       "(the dashboard's service closes every window of its profile when the RSI Launcher exits). "
                       "Nothing was started." % p)
    try:
        real = Path(window._plain(p.resolve()))
    except (OSError, ValueError, RuntimeError):
        raise Stop("The profile folder %s cannot be used as a folder: nothing was started." % p) from None
    if window._everyday_profile(real):
        raise Stop("The profile folder %s is a browser's own everyday profile: SC Guide's window runs from a "
                   "profile of its own, and preparing that one would write into the browser's own settings. "
                   "Nothing was started." % p)
    try:
        repo = REPO if window._inside(real, Path(window._plain(REPO.resolve()))) else repo_above(real)
    except (OSError, ValueError, RuntimeError):
        repo = REPO
    if repo is not None:
        raise Stop("The profile folder %s is inside the git repo %s: the browser would write its profile there. "
                   "Give a folder outside any repo. Nothing was started." % (p, repo))
    live = _live()
    if live is not None and window._inside(real, live):
        raise Stop("The profile folder %s is inside the game's folder (%s): the browser would write its profile "
                   "there. Nothing was started." % (p, live))
    return p


def check_route(text):
    """The route as it goes on the address, or None for none. It must start with `#/` (plan 4.6:
    `#/<section>`, `#/<section>/<id>`, `#/go/<kind>:<id>`, `#/search?q=...`), hold no control
    character and be at most ROUTE_MAX characters; refused (`Stop`) otherwise. After `#/`, every
    character but a fragment's plain ones (ROUTE_SAFE) is percent-encoded as UTF-8: a space, a
    quote, `<`, `>`, a backslash, a second `#`, any letter outside ASCII. A `%` that does not start
    an escape of two hex digits is encoded too, so the address is always well formed."""
    if text is None:
        return None
    if not text.startswith("#/"):
        raise Stop("The route %r does not start with #/ (such as #/ores): nothing was started." % text[:60])
    if len(text) > ROUTE_MAX:
        raise Stop("The route is %d characters long, more than %d: nothing was started." % (len(text), ROUTE_MAX))
    if any(ord(c) < 32 or 127 <= ord(c) < 160 or c in "\u2028\u2029" for c in text):
        raise Stop("The route holds a control character: nothing was started.")
    try:
        rest = urllib.parse.quote(LONE_PERCENT.sub("%25", text[2:]), safe=ROUTE_SAFE)
    except UnicodeError:
        raise Stop("The route holds a character that is not text (a lone surrogate): nothing was started.") from None
    return "#/" + rest


def resolve(args):
    """(page, profile, screen) from the command line, the profile checked."""
    screen = "side" if getattr(args, "side", False) else "main"
    page = Path(args.page) if args.page else PAGE
    profile = check_profile(Path(args.profile) if args.profile else default_profile(screen=screen))
    return page, profile, screen


# ---------------------------------------------------------------------------- status.js

def default_manifest():
    """The game's `build_manifest.id` in the LIVE folder the dashboard finds (`config.live_folder()`),
    or None when no LIVE folder is known."""
    try:
        live = config.live_folder()
    except Exception:                                  # noqa: BLE001 - no LIVE folder known
        return None
    return Path(live) / MANIFEST_NAME if live else None


def read_build(manifest):
    """(build, state): the installed build from `build_manifest.id`, its `Data` object's Version,
    RequestedP4ChangeNum, Branch and BuildDateStamp as {"version", "change", "branch", "date"}, each
    the text as the file gives it (trimmed) or None when it is missing, not text, empty or longer than
    FIELD_MAX; state "read". None and "missing" when there is no file (or no LIVE folder known), None
    and "unreadable" when it cannot be read, is larger than MANIFEST_MAX, is not JSON or has no `Data`
    object. Never raises."""
    if manifest is None:
        return None, "missing"
    try:
        f = Path(manifest)
        if not f.is_file():
            return None, "missing"
        if f.stat().st_size > MANIFEST_MAX:
            return None, "unreadable"
        doc = json.loads(f.read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return None, "unreadable"
    data = doc.get("Data") if isinstance(doc, dict) else None
    if not isinstance(data, dict):
        return None, "unreadable"
    build = {}
    for key, name in BUILD_FIELDS:
        v = data.get(name)
        v = v.strip() if isinstance(v, str) else None
        build[key] = v if v and len(v) <= FIELD_MAX else None
    return build, "read"


def status_record(manifest, screen, route):
    """What status.js holds: schema, the time it was written, the screen, the route asked for (or
    None), the manifest's state and the installed build (`read_build`)."""
    build, state = read_build(manifest)
    return {"schema": STATUS_SCHEMA, "written": NOW().isoformat(timespec="seconds"), "screen": screen,
            "route": route, "manifest": state, "build": build}


def status_script(record):
    """The record as one classic script in the form of every app data file (plan 4.4):
    `SCG.put("status", JSON.parse("<the JSON as a string>"));`. ASCII only (U+2028 and U+2029
    escaped with the rest), and `<` written `\\u003c`, so no text of the manifest can end a script
    element or hold code."""
    inner = json.dumps(record, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    lit = json.dumps(inner, ensure_ascii=True).replace("<", "\\u003c")
    return 'SCG.put("status", JSON.parse(%s));\n' % lit


def write_status(path, text):
    """Write `text` to `path` through a temporary file in its folder and a rename, retried while a
    reader holds the old file (WRITE_TRIES, WRITE_PAUSE apart). Makes the folder. Raises OSError when
    it cannot; never leaves the temporary file behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(".%s.%d.tmp" % (path.name, os.getpid()))
    try:
        tmp.write_bytes(text.encode("ascii"))
        for i in range(WRITE_TRIES):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if i == WRITE_TRIES - 1:
                    raise
                SLEEP(WRITE_PAUSE)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def write_status_for(page, manifest, screen, route, out):
    """Step 2 of `open`: status.js beside the app. True when written; a fault is said (with a
    console) and gives False, never an error."""
    path = status_file(page)
    try:
        write_status(path, status_script(status_record(manifest, screen, route)))
        return True
    except (OSError, ValueError) as e:
        out.say("Could not write %s (%s): the app will show the installed build as not known."
                % (path, e.strerror if isinstance(e, OSError) and e.strerror else e.__class__.__name__))
        return False


# ---------------------------------------------------------------------------- the place

def _whole(v):
    return isinstance(v, int) and not isinstance(v, bool)


def app_name(uri):
    """The key Edge files an app window's place under: the address's host, `_`, and its path as the
    address spells it (`_/C:/Program%20Files/.../index.html` for a file) [seen, T627 stage P, P5]."""
    parts = urllib.parse.urlsplit(uri)
    return (parts.hostname or "") + "_" + parts.path


def saved_place(profile, uri):
    """The place Edge saved for the app window at `uri` in `profile`: {"position": (x, y), "size":
    (w, h), "maximized": bool}, from `Default\\Preferences`, `browser.app_window_placement`, then
    the app name split at its dots; the leaf's `left`, `top`, `right`, `bottom` (JSON integers) and
    `maximized` (true or false). None, never an error, for anything else: no file, not JSON, a key
    missing, a value of another type, a size under MIN_SIZE."""
    try:
        f = Path(profile).joinpath(*PREFS_PARTS)
        if f.stat().st_size > PREFS_MAX:
            return None
        doc = json.loads(f.read_bytes().decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    node = doc
    for key in ["browser", "app_window_placement"] + app_name(uri).split("."):
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    if not isinstance(node, dict):
        return None
    left, top, right, bottom, maxed = (node.get(k) for k in ("left", "top", "right", "bottom", "maximized"))
    if not all(_whole(v) for v in (left, top, right, bottom)) or not isinstance(maxed, bool):
        return None
    w, h = right - left, bottom - top
    if w < MIN_SIZE[0] or h < MIN_SIZE[1]:
        return None
    return {"position": (left, top), "size": (w, h), "maximized": maxed}


def _work_areas(m):
    """A display's work area as the browser may read it: in physical pixels and, on a display not at
    100 %, also scaled (exact for the primary display, an estimate for another) [verify: which
    reading Edge's saved place uses above 100 % was not seen]."""
    l, t, r, b = m["work"]
    out = [(l, t, r, b)]
    s = m.get("scale") or 1.0
    if s != 1.0:
        out.append((l / s, t / s, r / s, b / s))
    return out


def on_display(place, monitors):
    """Does the place fit one display's work area, in one of its readings (`_work_areas`)? Its size
    at most the work area's, and its top-left ON_DISPLAY corner inside the work area, so its title
    bar is on that display. A display left of or above the primary has negative coordinates, which
    are valid. Review T635, F3: a place larger than every display, or far off all of them (a damaged
    Preferences can hold any JSON integer, 20 digits included), gives the default place, never a
    command line Edge would open off every display.

    FRAME_SLACK: the place may reach that far past the work area on each side, and its top-left
    point lie that far left of it or above it, so that a window snapped to an edge still counts.
    Windows keeps such a window's invisible resize border (about 7 pixels at 100 %) outside the work
    area [verify: whether Edge's saved place includes it was not seen]."""
    x, y = place["position"]
    w, h = place["size"]
    s = FRAME_SLACK
    for m in monitors:
        for l, t, r, b in _work_areas(m):
            if (w <= r - l + 2 * s and h <= b - t + 2 * s
                    and l - s <= x and x + ON_DISPLAY[0] <= r
                    and t - s <= y and y + ON_DISPLAY[1] <= b):
                return True
    return False


def _primary(monitors):
    return next((m for m in monitors if m.get("primary")), monitors[0] if monitors else None)


def side_place(monitors):
    """The side screen's default place: on the display the dashboard takes for the side monitor
    (`window._pick_side`: of the displays that are not the primary, one of the side monitor's size,
    1080 x 1920 or 1920 x 1080, else the first listed), at the window the dashboard opens there before
    full screen (`window.side_rect`: the display inside both its readings, 100 pixels in from each
    edge), and maximized, so it fills that display. None when there is no display but the primary.
    [verify: that Edge maximizes a window started with `--window-position` and `--start-maximized` on
    the display at that position was not seen.]"""
    prim = _primary(monitors)
    others = [m for m in monitors if m is not prim]
    if not others:
        return None
    x, y, w, h = window.side_rect(window._pick_side(others), prim)
    return {"position": (int(x), int(y)), "size": (int(w), int(h)), "maximized": True, "from": "default",
            "where": "side"}


def default_place(monitors, screen="main"):
    """The screen's place when no saved one is used. The side screen's: `side_place`, and with no
    second display the main screen's, marked so (`where`). The main screen's: centered in the primary
    display's work area (in the browser's scaled units, as `window.placement` reckons them),
    DEFAULT_MAX at most and at least DEFAULT_INSET inside the work area on every side; with no
    display known, NO_DISPLAY_PLACE."""
    if screen == "side":
        place = side_place(monitors)
        if place is not None:
            return place
        return dict(default_place(monitors), where="main, no second display")
    prim = _primary(monitors)
    if prim is None:
        return dict(NO_DISPLAY_PLACE)
    s = prim.get("scale") or 1.0
    l, t, r, b = prim["work"]
    wl, wt, ww, wh = l / s, t / s, (r - l) / s, (b - t) / s
    w = max(1, min(DEFAULT_MAX[0], int(ww) - 2 * DEFAULT_INSET))
    h = max(1, min(DEFAULT_MAX[1], int(wh) - 2 * DEFAULT_INSET))
    return {"position": (int(wl + (ww - w) / 2), int(wt + (wh - h) / 2)), "size": (w, h), "maximized": False,
            "from": "default"}


def choose_place(saved, monitors, screen="main"):
    """The saved place when there is one and it fits a display that is there now (`on_display`), else
    the screen's default."""
    if saved is not None and on_display(saved, monitors):
        return dict(saved, **{"from": "saved"})
    return default_place(monitors, screen)


def launch_command(browser, profile, uri, place):
    """`window.command`'s line at `place`, with `--start-maximized` when the place was maximized."""
    cmd = window.command(browser, profile, uri, {"position": place["position"], "size": place["size"],
                                                 "fullscreen": False})
    if place.get("maximized"):
        cmd.append("--start-maximized")
    return cmd


def place_text(place):
    x, y = place["position"]
    w, h = place["size"]
    where = place.get("where")
    name = ("the saved place" if place.get("from") == "saved" else
            "the default place on the side screen" if where == "side" else
            "the main screen's default place (no second display)" if where else "the default place")
    return "%s: %d x %d at (%d, %d)%s" % (name, w, h, x, y, ", maximized" if place.get("maximized") else "")


# ---------------------------------------------------------------------------- open

def _wait_for_lock_file(profile, proc, t_launch):
    """Hold on until the started browser's lock file appears (newer than the launch, less
    window.FRESH_SLACK), the started process ends, or window.LOCKFILE_WAIT passes. Returns the
    process's exit code when it ended with no fresh lock file, else None."""
    lf = window.lock_file(profile)
    end = CLOCK() + window.LOCKFILE_WAIT
    while True:
        try:
            t = os.lstat(lf).st_mtime
        except (OSError, ValueError):
            t = None
        if t is not None and t >= t_launch - window.FRESH_SLACK:
            return None
        code = proc.poll()
        if code is not None:
            return code
        if CLOCK() >= end:
            return None
        SLEEP(window.POLL_SECONDS / 2)


def find_window(profile):
    """The window `open` brings forward when the profile is in use (the lead's ruling on review T635,
    F5: never a second window): the one `window.app_identity` finds when one kind of window is open;
    with two kinds or more (an app window beside a browser window, from DevTools say), or none with
    an id that could be read, the first visible window of the profile's browser, in the order
    `winutil.window_app_ids` lists them (`EnumWindows`'), whatever its kind. None when no window is
    found or Windows could not be read. Read only, never raises."""
    try:
        ident = window.app_identity(profile)
    except Exception:                                  # noqa: BLE001 - not found; the caller says so
        return None
    if not isinstance(ident, dict):
        return None
    if ident.get("hwnd"):
        return ident["hwnd"]
    if not ident.get("windows"):
        return None
    try:
        found = winutil.window_app_ids(winutil.profile_browser(profile))
    except Exception:                                  # noqa: BLE001 - not found; the caller says so
        return None
    for w in found if isinstance(found, list) else []:
        hwnd = w.get("hwnd") if isinstance(w, dict) else None
        if isinstance(hwnd, int) and not isinstance(hwnd, bool) and hwnd:
            return hwnd
    return None


def open_window(page, profile, out, screen="main", route=None, manifest=None):
    """Steps 1 to 5 of the docstring, `route` already checked (`check_route`). Returns the exit code."""
    page = Path(page)
    name = SCREENS[screen]["window"]
    if not page.is_file():
        return out.fail("SC Guide's page %s is not there: nothing was started." % page)
    lock = window.OpenerLock(profile)
    if not lock.acquire(0.0, CLOCK, SLEEP):
        out.say("Another opener of %s is deciding; waiting for it ..." % name)
        if not lock.acquire(OPENER_WAIT, CLOCK, SLEEP):
            return out.fail("Another opener of %s was still deciding after %d s: nothing was started. Try again in "
                            "a moment." % (name, round(OPENER_WAIT)))
    try:
        wrote = write_status_for(page, manifest, screen, route, out)
        if window.profile_in_use(profile, winutil.boot_time()):
            hwnd = find_window(profile)
            routed = (" The route %s is in %s, for the window to take when it reads that file again."
                      % (route, STATUS_NAME)) if route and wrote else ""
            if hwnd:
                if winutil.show_window(hwnd):
                    out.say("%s is already open: brought it to the front.%s" % (name, routed))
                    return 0
                return out.tell("%s is already open, but Windows did not bring it to the front: it is on the "
                                "taskbar.%s" % (name, routed))
            return out.fail("The profile %s is in use (a browser is running from it), but no window of it was found: "
                            "nothing was started, so that no second window opens. When that browser has ended, "
                            "open SC Guide again." % profile)
        try:
            browser = window.find_browser()
        except window.Refused as e:
            return out.fail("No browser to show SC Guide in (%s): nothing was started." % e)
        if browser is None:
            return out.fail("No browser to show SC Guide in: neither Microsoft Edge nor Google Chrome was found. "
                            "Nothing was started.")
        try:
            headless.seed_profile(profile)
        except headless.NotSeeded as e:
            return out.fail("SC Guide's profile could not be prepared, so the browser would try a Windows sign-in: "
                            "nothing was started. %s" % e)
        ok, why = headless.seed_ok(profile)
        if not ok:
            return out.fail("SC Guide's profile %s does not hold the answer that keeps the browser from trying a "
                            "Windows sign-in (%s): nothing was started." % (profile, why))
        uri = page_uri(page)
        place = choose_place(saved_place(profile, uri), winutil.monitors(), screen)
        cmd = launch_command(browser, profile, uri + (route or ""), place)
        out.say("Opening %s%s at %s." % (name, " at " + route if route else "", place_text(place)))
        t_launch = time.time()
        try:
            proc = window.launch(cmd)
        except window.Refused as e:
            return out.fail(str(e))
        except OSError as e:
            return out.fail("Could not start the browser %s (%s)." % (browser, e.strerror or e.__class__.__name__))
        code = _wait_for_lock_file(profile, proc, t_launch)
        if code not in (None, 0):
            return out.fail("The browser (%s) ended at start with exit code %s: no SC Guide window opened."
                            % (Path(str(browser)).name, code))
        return 0
    finally:
        lock.release()


def cmd_open(args):
    """`open`, with a net: from the shortcut there is no console, so an unexpected error would show
    nothing at all. It is caught here and its kind shown in a message box (printed, with a console)."""
    out = Out(HAS_CONSOLE)
    try:
        route = check_route(args.route)
        page, profile, screen = resolve(args)
        manifest = Path(args.manifest) if args.manifest else default_manifest()
        return open_window(page, profile, out, screen, route, manifest)
    except Stop as e:
        return out.fail(str(e), e.code)
    except Exception as e:                             # noqa: BLE001 - the net, see above
        tb = traceback.format_exc().rstrip()
        last = tb.splitlines()[-1] if tb else ""
        text = "Opening SC Guide failed with an unexpected error (%s): %s" % (e.__class__.__name__, last)
        if HAS_CONSOLE:
            print(text)
            print(tb, file=sys.stderr)
            return 1
        try:
            winutil.message_box(TITLE, text, error=True)
        except Exception:                              # noqa: BLE001 - nothing more can be shown
            pass
        return 1


def cmd_close(args):
    """`close`: the screen's window, by its browser profile (`window.close_profile`, the dashboard's own way)."""
    try:
        _page, profile, screen = resolve(args)
    except Stop as e:
        print(e)
        return e.code
    name = SCREENS[screen]["window"]
    what, pid = window.close_profile(profile, live=_live())
    if what == "open":
        print("Asked %s to close, but its browser (pid %d) still runs after %d s." % (name, pid, window.CLOSE_WAIT))
    elif what == "unclear":
        print("Nothing was asked to close: the browser of %s could not be told." % name)
    else:
        print({"none": "%s is not open." % name, "closed": "Closed %s (pid %s)." % (name, pid),
               "fenced": window.FENCE_LINE}[what])
    return 1 if what in ("open", "unclear") else 0


# ---------------------------------------------------------------------------- shortcut, status

def shortcut_arguments(page, profile, args, screen):
    """The shortcut's arguments: this script and `open`, `--side` for the side screen's, with
    `--page` and `--profile` when they were given (so the shortcut opens what was asked)."""
    text = '"%s" open' % Path(__file__).resolve()
    if screen == "side":
        text += " --side"
    if args.page:
        text += ' --page "%s"' % Path(page).resolve()
    if args.profile:
        text += ' --profile "%s"' % Path(profile)
    return text


def shortcut_folder(page, args):
    """Where `shortcut` writes when no --desktop is asked: --folder, else the app's data folder
    (guide/data, git-ignored), not beside the page: guide/app is tracked."""
    return Path(args.folder).resolve() if args.folder else data_folder(page)


def cmd_shortcut(args):
    """Write the screen's shortcut with the id of its open window, by the dashboard's rule (plan T627
    4.3, D-R3): with the id, exit 0 and `Taskbar identity: <id>`; without one, the shortcut is still
    written, with no id, the reason and the next step are printed, exit 3."""
    try:
        page, profile, screen = resolve(args)
    except Stop as e:
        print(e)
        return e.code
    if not winutil.IS_WINDOWS:
        print("A .lnk shortcut is a Windows file: nothing was written.")
        return 2
    exe = Path(sys.executable)
    target = exe.with_name("pythonw.exe")
    if not target.is_file():
        target = exe
        print("No pythonw.exe beside %s: the shortcut uses python.exe, which shows a console window." % exe.name)
    try:
        ident = window.app_identity(profile)
        app_id = ident.get("app_id") if isinstance(ident, dict) else None
        why = (ident.get("why") if isinstance(ident, dict) else "") or "the window's id could not be read"
    except Exception as e:                             # noqa: BLE001 - written without an id, said below
        app_id, why = None, "the window's id could not be read (%s)" % e.__class__.__name__
    icon = icon_file(page)
    folders = [shortcut_folder(page, args)]
    if args.desktop:
        folders.append(winutil.desktop_folder())
    for folder in folders:
        path = folder / SCREENS[screen]["shortcut"]
        try:
            folder.mkdir(parents=True, exist_ok=True)
            winutil.write_shortcut(path, target, shortcut_arguments(page, profile, args, screen), workdir=REPO,
                                   description=SCREENS[screen]["description"],
                                   icon=(icon, 0) if icon.is_file() else None, app_id=app_id)
        except OSError as e:
            print("Could not write %s (%s)." % (path, e))
            return 1
        print("Wrote %s" % path)
    if app_id:
        print("Taskbar identity: %s" % app_id)
        print("To pin it: right-click it, choose Show more options, then Pin to taskbar.")
        return 0
    print("Written without a taskbar identity: %s. Open the window (`python tools/guide_window.py open%s`), run "
          "`shortcut%s` again, then pin." % (why, " --side" if screen == "side" else "",
                                             " --side" if screen == "side" else ""))
    return 3


QUOTED = re.compile(r'"[^"]*"')
SIDE_WORD = re.compile(r"(^|\s)--side(\s|$)")
OPEN_WORD = re.compile(r"(^|\s|\")open(\s|$)")


def screen_of(arguments):
    """The screen a shortcut's arguments open: "side" when `--side` stands among them as a word of
    its own (quoted paths left out, so a folder named `--side` does not count), else "main"."""
    return "side" if SIDE_WORD.search(QUOTED.sub('""', arguments or "")) else "main"


def _ours(link, page, screen):
    """Is this pinned link the screen's SC Guide: this script with `open` (and `--side` exactly for the
    side screen's), or, for the main screen's, the page itself?"""
    args = os.path.normcase(link.get("arguments") or "")
    if os.path.normcase(str(Path(__file__).resolve())) in args and OPEN_WORD.search(args):
        return screen_of(args) == screen
    target = link.get("target") or ""
    return screen == "main" and bool(target) and _folder_key(target) == _folder_key(page)


def shortcuts(page, folder=None, screen="main"):
    """The screen's shortcuts as `window.taskbar_state` takes them: the Desktop's, the one in the
    shortcut folder (guide/data, or `folder`), and every pinned link that is the screen's. Raises what
    a read raises."""
    out = []
    name = SCREENS[screen]["shortcut"]
    for where, f in (("Desktop", winutil.desktop_folder()),
                     ("the repo", Path(folder) if folder else data_folder(page))):
        path = Path(f) / name
        if path.is_file():
            out.append({"where": where, "path": str(path), "app_id": winutil.read_shortcut(path).get("app_id")})
    for path in winutil.taskbar_pins():
        link = winutil.read_shortcut(path)
        if _ours(link, page, screen):
            out.append({"where": "pinned", "path": str(path), "app_id": link.get("app_id")})
    return out


def taskbar_line(page, profile, screen="main"):
    """One line: `window.taskbar_state` over the window and the screen's shortcuts; a fault while
    reading gives `Taskbar   could not be read (<kind>)` and never an error."""
    try:
        return window.taskbar_state(window.app_identity(profile), shortcuts(page, screen=screen))["text"]
    except Exception as e:                             # noqa: BLE001 - status never fails on it
        return "Taskbar   could not be read (%s)" % e.__class__.__name__


def build_line(manifest):
    build, state = read_build(manifest)
    if build and build.get("version"):
        return "Build     %s (%s, from %s)" % (build["version"], build.get("branch") or "branch not known",
                                               MANIFEST_NAME)
    return "Build     not known (%s %s)" % (MANIFEST_NAME, "read, no Version" if state == "read" else state)


def cmd_status(args):
    try:
        page, profile, screen = resolve(args)
    except Stop as e:
        print(e)
        return e.code
    manifest = Path(args.manifest) if args.manifest else default_manifest()
    print("Page      %s%s" % (page, "" if page.is_file() else " (not there)"))
    in_use = window.profile_in_use(profile, winutil.boot_time())
    print("Profile   %s (%s)" % (profile, "in use" if in_use else "not in use"))
    place = choose_place(saved_place(profile, page_uri(page)), winutil.monitors(), screen)
    print("Place     the next window opens at %s" % place_text(place))
    print(build_line(manifest))
    sf = status_file(page)
    print("Status    %s%s" % (sf, "" if sf.is_file() else " (not written yet: `open` writes it)"))
    print(taskbar_line(page, profile, screen))
    return 0


# ---------------------------------------------------------------------------- icon-link

ICON_LINE = '<link rel="icon" type="image/x-icon" href="%s">' % "/".join(ICON_PARTS)


def icon_line(page):
    """The page's icon line: a link to the icon file beside the page, `icon/guide.ico`. The page's
    Content-Security-Policy allows images from `file:` only, so the `data:` line `window.icon_link` makes was
    refused there (X1-E, T922, Dec 15); a relative address is a `file:` URL beside the page. OSError when the
    icon is not there."""
    if not icon_file(page).is_file():
        raise OSError("no icon file")
    return ICON_LINE


def cmd_icon_link(args):
    page = Path(args.page) if args.page else PAGE
    try:
        line = icon_line(page)
    except (OSError, ValueError) as e:
        print("The icon %s could not be made into a line (%s)." % (icon_file(page), e))
        return 1
    if not args.check:
        print(line)
        return 0
    try:
        text = page.read_bytes().decode("utf-8")
    except (OSError, ValueError) as e:
        print("The page %s could not be read (%s)." % (page, e.__class__.__name__))
        return 1
    found = [ln.strip() for ln in text.splitlines() if ICON_LINE_RE.search(ln)]
    if found == [line]:
        print("The page holds the icon line.")
        return 0
    if not found:
        print("The page has no icon line. Paste the output of `python tools/guide_window.py icon-link` after its "
              "<title> line.")
    elif line in found:
        print("The page has %d icon lines; it should have only the one `icon-link` prints." % len(found))
    else:
        print("The page's icon line is not the one `icon-link` prints (the icon changed?): paste that line over it.")
    return 1


# ---------------------------------------------------------------------------- main

def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--page", help="the page to show (default guide/app/index.html)")
    # argparse formats a help text with % again, so the folders' own % signs are doubled (T919 found the crash)
    common.add_argument("--profile", help="the browser profile folder (default %s, or %s with --side)"
                        % (SCREENS["main"]["shown"].replace("%", "%%"), SCREENS["side"]["shown"].replace("%", "%%")))
    common.add_argument("--side", action="store_true", help="the side screen's window, profile and shortcut")
    manifest = argparse.ArgumentParser(add_help=False)
    manifest.add_argument("--manifest", help="the game's build_manifest.id (default the one in the LIVE folder)")
    ap = argparse.ArgumentParser(prog="guide_window.py", description="SC Guide in a window of its own.")
    sub = ap.add_subparsers(dest="command", required=True)
    op = sub.add_parser("open", parents=[common, manifest], help="write status.js, open the window or bring it forward")
    op.add_argument("--route", help='the view to open, such as "#/ores"')
    sub.add_parser("close", parents=[common], help="ask the screen's window to close and wait until its browser has ended")
    sc = sub.add_parser("shortcut", parents=[common], help="write the screen's shortcut with its window's taskbar id")
    sc.add_argument("--desktop", action="store_true", help="also put it on your Desktop")
    sc.add_argument("--folder", help="write it into this folder instead of guide/data")
    sub.add_parser("status", parents=[common, manifest],
                   help="the page, the profile, the place, the build, the status file and the Taskbar line")
    il = sub.add_parser("icon-link", parents=[common], help="print the page's icon line")
    il.add_argument("--check", action="store_true", help="exit 0 when the page holds exactly that line, else 1")
    args = ap.parse_args(argv)
    return {"open": cmd_open, "close": cmd_close, "shortcut": cmd_shortcut, "status": cmd_status,
            "icon-link": cmd_icon_link}[args.command](args)


if __name__ == "__main__":
    # Under pythonw there are no standard streams: give them somewhere harmless to go.
    for _name in ("stdout", "stderr"):
        if getattr(sys, _name) is None:
            setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
