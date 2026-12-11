"""SC Game Plan in a window of its own (plan T627, stage B2): the game plan page,
`gameplan/index.html`, opened as an Edge app window from a browser profile of its own, with the
taskbar button of that window carried by the Desktop shortcut.

    python tools/gameplan_window.py open
        Open the window, or bring it forward when it is already open. Run by the shortcut with
        `pythonw` (no console): what the user must see then goes into a message box.
    python tools/gameplan_window.py shortcut [--desktop] [--folder DIR]
        Write `SC Game Plan.lnk` (into gameplan/, or DIR; with --desktop also onto the Desktop):
        pythonw running this script's `open`, the page's icon, and the taskbar id read from the open
        window. Exit 0 with the id, 3 without it (the window was not open), 1 when a write failed.
    python tools/gameplan_window.py status
        The page, the profile, the place the next window opens at, and one `Taskbar` line.
    python tools/gameplan_window.py icon-link [--check]
        Print the page's icon line for gameplan/icon/gameplan.ico; with --check, exit 0 when the
        page holds exactly that line and 1 when it does not.

Every command takes `--page` (default gameplan/index.html) and `--profile` (default
%LOCALAPPDATA%\\scdash\\gameplan), for tests and proofs.

**No server.** The window shows the page's own file (`Path.as_uri()`), so it needs neither the
dashboard's service nor anything else running. Of the dashboard's package only `scdash.window` and
`scdash.winutil` are imported (with what they import), as `tools/gameplan.py` imports
`scdash.plan`; this script opens no socket.

**A profile of its own,** `%LOCALAPPDATA%\\scdash\\gameplan`, never the dashboard's: the dashboard's
service asks every window of the dashboard's profile to close when the RSI Launcher exits, and the
dashboard's `open` reads "profile in use" as "the dashboard is open". A different folder also gives
the window a different taskbar id.

**`open`, one opener at a time** (`window.OpenerLock` on the profile, held until the started
browser's lock file appears, 5 s at most):

1. The page is not a file: say so, start nothing (exit 1).
2. The profile is in use: never a second window (the lead's ruling on review T635, F5). Bring the
   window `find_window` finds forward (`winutil.show_window`), whatever kinds of window are open,
   start nothing (exit 0). No window found (a browser still running with its window closed, or
   Windows could not be read): say so, start nothing (exit 1).
3. Not in use: seed the profile (`headless.seed_profile`), then read the seed back
   (`headless.seed_ok`). Either fails: start nothing, say why (exit 1). A Chromium browser on a
   profile without that answer tries a Windows sign-in with an empty password (T345; memory
   `browser-tests-lock-windows-account`), so this comes before every launch.
4. Launch (`window.launch(window.command(...))`): app mode at the page, the quiet switches, and the
   window's place. Exit 0.

**The place.** Edge saves an app window's place when it closes, in the profile's
`Default\\Preferences` under `browser.app_window_placement`, filed under the app name split at its
dots, and then does not find it again: with no placement switch the window opens at Edge's default
[seen 2026-12-11, T627 stage P, P5]. So every launch hands the saved place back
(`--window-position`, `--window-size`, and `--start-maximized` when it was maximized), when it is
whole and fits a display that is there now (`on_display`); otherwise the default place, centered on
the primary display. Nothing here writes a place, or anything else in the profile but the seed: the browser
saves, this script reads. Edge's file is its own and can change shape: anything not of the shape
seen gives the default place, never an error.

**The taskbar id is read, never set and never computed** (plan T627 4.1): `shortcut` writes on the
link the id Windows holds for the open window (`window.app_identity`), and `status` compares it with
the shortcuts' (`window.taskbar_state`). Pinning is the user's: nothing here pins, unpins or writes
among the pinned links (`winutil.taskbar_pins` only lists them).

Standard library only. Tests: `python tools/test_gameplan_window.py` (no browser is started).
"""
import argparse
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

TITLE = "SC Game Plan"
SHORTCUT_NAME = "SC Game Plan.lnk"          # git-ignored (*.lnk): a shortcut holds absolute paths
DESCRIPTION = "Star Citizen game plan (local page)"     # the old shortcut's, kept
PAGE = REPO / "gameplan" / "index.html"
ICON_PARTS = ("icon", "gameplan.ico")       # beside the page: gameplan/icon/gameplan.ico
PROFILE_PARTS = ("scdash", "gameplan")
PROFILE_SHOWN = r"%LOCALAPPDATA%\scdash\gameplan"

PREFS_PARTS = ("Default", "Preferences")
PREFS_MAX = 32 << 20                        # a larger Preferences is not read (default place)
MIN_SIZE = (300, 200)                       # a saved place smaller than this is not used
ON_DISPLAY = (200, 100)                     # a saved place's top-left corner of this size lies in a work area
FRAME_SLACK = 16                            # ... and the place may reach this far past the work area's edges
DEFAULT_MAX = (1600, 1600)                  # the default place: at most this size,
DEFAULT_INSET = 80                          # and at least this far inside the work area on every side
NO_DISPLAY_PLACE = {"position": (80, 80), "size": (1280, 800), "maximized": False, "from": "default"}

# The lock is held from before the decision until the started browser's lock file appears
# (window.LOCKFILE_WAIT at most), so a second opener waits that long and a margin.
OPENER_WAIT = window.LOCKFILE_WAIT + window.LOCK_SLACK
CLOCK = time.monotonic                      # seams for the tests' fake clock
SLEEP = time.sleep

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


# ---------------------------------------------------------------------------- the page and the profile

def page_uri(page):
    """The window's address: the page's own file, as `Path.as_uri()` spells it."""
    return Path(page).resolve().as_uri()


def icon_file(page):
    """The page's icon: gameplan/icon/gameplan.ico, beside the page."""
    return Path(page).resolve().parent.joinpath(*ICON_PARTS)


def default_profile(env=None):
    """%LOCALAPPDATA%\\scdash\\gameplan. Refused (`Stop`) when LOCALAPPDATA is not set: a folder
    guessed from elsewhere could be the dashboard's fallback or nobody's."""
    base = (os.environ if env is None else env).get("LOCALAPPDATA")
    if not base:
        raise Stop("LOCALAPPDATA is not set, so the game plan's profile folder (%s) is not known: nothing was "
                   "started. Give one with --profile." % PROFILE_SHOWN)
    return Path(base).joinpath(*PROFILE_PARTS)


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
            raise Stop("The profile folder %s is the dashboard's: the game plan's window runs from a profile of its "
                       "own (the dashboard's service closes every window of its profile when the RSI Launcher "
                       "exits). Nothing was started." % p)
    try:
        real = Path(window._plain(p.resolve()))
    except (OSError, ValueError, RuntimeError):
        raise Stop("The profile folder %s cannot be used as a folder: nothing was started." % p) from None
    if window._everyday_profile(real):
        raise Stop("The profile folder %s is a browser's own everyday profile: the game plan's window runs from a "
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


def resolve(args):
    """(page, profile) from the command line, the profile checked."""
    page = Path(args.page) if args.page else PAGE
    profile = check_profile(Path(args.profile) if args.profile else default_profile())
    return page, profile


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


def default_place(monitors):
    """Centered in the primary display's work area (in the browser's scaled units, as
    `window.placement` reckons them), DEFAULT_MAX at most and at least DEFAULT_INSET inside the work
    area on every side. With no display known, NO_DISPLAY_PLACE."""
    prim = next((m for m in monitors if m.get("primary")), monitors[0] if monitors else None)
    if prim is None:
        return dict(NO_DISPLAY_PLACE)
    s = prim.get("scale") or 1.0
    l, t, r, b = prim["work"]
    wl, wt, ww, wh = l / s, t / s, (r - l) / s, (b - t) / s
    w = max(1, min(DEFAULT_MAX[0], int(ww) - 2 * DEFAULT_INSET))
    h = max(1, min(DEFAULT_MAX[1], int(wh) - 2 * DEFAULT_INSET))
    return {"position": (int(wl + (ww - w) / 2), int(wt + (wh - h) / 2)), "size": (w, h), "maximized": False,
            "from": "default"}


def choose_place(saved, monitors):
    """The saved place when there is one and it fits a display that is there now (`on_display`), else
    the default."""
    if saved is not None and on_display(saved, monitors):
        return dict(saved, **{"from": "saved"})
    return default_place(monitors)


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
    return "%s: %d x %d at (%d, %d)%s" % ("the saved place" if place.get("from") == "saved" else "the default place",
                                         w, h, x, y, ", maximized" if place.get("maximized") else "")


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


def open_window(page, profile, out):
    """Steps 1 to 4 of the docstring. Returns the exit code."""
    page = Path(page)
    if not page.is_file():
        return out.fail("The game plan page %s is not there: nothing was started." % page)
    lock = window.OpenerLock(profile)
    if not lock.acquire(0.0, CLOCK, SLEEP):
        out.say("Another opener of the game plan window is deciding; waiting for it ...")
        if not lock.acquire(OPENER_WAIT, CLOCK, SLEEP):
            return out.fail("Another opener of the game plan window was still deciding after %d s: nothing was "
                            "started. Try again in a moment." % round(OPENER_WAIT))
    try:
        if window.profile_in_use(profile, winutil.boot_time()):
            hwnd = find_window(profile)
            if hwnd:
                if winutil.show_window(hwnd):
                    out.say("The game plan's window is already open: brought it to the front.")
                    return 0
                return out.tell("The game plan's window is already open, but Windows did not bring it to the front: "
                                "it is on the taskbar.")
            return out.fail("The game plan's profile %s is in use (a browser is running from it), but no window of it "
                            "was found: nothing was started, so that no second game plan window opens. When that "
                            "browser has ended, open the game plan again." % profile)
        try:
            browser = window.find_browser()
        except window.Refused as e:
            return out.fail("No browser to show the game plan in (%s): nothing was started." % e)
        if browser is None:
            return out.fail("No browser to show the game plan in: neither Microsoft Edge nor Google Chrome was "
                            "found. Nothing was started.")
        try:
            headless.seed_profile(profile)
        except headless.NotSeeded as e:
            return out.fail("The game plan's profile could not be prepared, so the browser would try a Windows "
                            "sign-in: nothing was started. %s" % e)
        ok, why = headless.seed_ok(profile)
        if not ok:
            return out.fail("The game plan's profile %s does not hold the answer that keeps the browser from "
                            "trying a Windows sign-in (%s): nothing was started." % (profile, why))
        uri = page_uri(page)
        place = choose_place(saved_place(profile, uri), winutil.monitors())
        cmd = launch_command(browser, profile, uri, place)
        out.say("Opening the game plan at %s." % place_text(place))
        t_launch = time.time()
        try:
            proc = window.launch(cmd)
        except window.Refused as e:
            return out.fail(str(e))
        except OSError as e:
            return out.fail("Could not start the browser %s (%s)." % (browser, e.strerror or e.__class__.__name__))
        code = _wait_for_lock_file(profile, proc, t_launch)
        if code not in (None, 0):
            return out.fail("The browser (%s) ended at start with exit code %s: no game plan window opened."
                            % (Path(str(browser)).name, code))
        return 0
    finally:
        lock.release()


def cmd_open(args):
    """`open`, with a net: from the shortcut there is no console, so an unexpected error would show
    nothing at all. It is caught here and its kind shown in a message box (printed, with a console)."""
    out = Out(HAS_CONSOLE)
    try:
        page, profile = resolve(args)
        return open_window(page, profile, out)
    except Stop as e:
        return out.fail(str(e), e.code)
    except Exception as e:                             # noqa: BLE001 - the net, see above
        tb = traceback.format_exc().rstrip()
        last = tb.splitlines()[-1] if tb else ""
        text = "Opening the game plan window failed with an unexpected error (%s): %s" % (e.__class__.__name__, last)
        if HAS_CONSOLE:
            print(text)
            print(tb, file=sys.stderr)
            return 1
        try:
            winutil.message_box(TITLE, text, error=True)
        except Exception:                              # noqa: BLE001 - nothing more can be shown
            pass
        return 1


# ---------------------------------------------------------------------------- shortcut, status

def shortcut_arguments(page, profile, args):
    """The shortcut's arguments: this script and `open`, with `--page` and `--profile` when they were
    given (so the shortcut opens what was asked)."""
    text = '"%s" open' % Path(__file__).resolve()
    if args.page:
        text += ' --page "%s"' % Path(page).resolve()
    if args.profile:
        text += ' --profile "%s"' % Path(profile)
    return text


def cmd_shortcut(args):
    """Write `SC Game Plan.lnk` with the id of the open window, by the dashboard's rule (plan T627 4.3,
    D-R3): with the id, exit 0 and `Taskbar identity: <id>`; without one, the shortcut is still
    written, with no id, the reason and the next step are printed, exit 3."""
    try:
        page, profile = resolve(args)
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
    folders = [Path(args.folder).resolve() if args.folder else Path(page).resolve().parent]
    if args.desktop:
        folders.append(winutil.desktop_folder())
    for folder in folders:
        path = folder / SHORTCUT_NAME
        try:
            folder.mkdir(parents=True, exist_ok=True)
            winutil.write_shortcut(path, target, shortcut_arguments(page, profile, args), workdir=REPO,
                                   description=DESCRIPTION, icon=(icon, 0) if icon.is_file() else None,
                                   app_id=app_id)
        except OSError as e:
            print("Could not write %s (%s)." % (path, e))
            return 1
        print("Wrote %s" % path)
    if app_id:
        print("Taskbar identity: %s" % app_id)
        print("To pin it: right-click it, choose Show more options, then Pin to taskbar.")
        return 0
    print("Written without a taskbar identity: %s. Open the window (`python tools/gameplan_window.py open`), run "
          "`shortcut` again, then pin." % why)
    return 3


def _ours(link, page):
    """Is this pinned link the game plan's: this script with `open`, or the page itself?"""
    args = os.path.normcase(link.get("arguments") or "")
    if os.path.normcase(str(Path(__file__).resolve())) in args and re.search(r"(^|\s|\")open(\s|$)", args):
        return True
    target = link.get("target") or ""
    return bool(target) and _folder_key(target) == _folder_key(page)


def shortcuts(page, folder=None):
    """The game plan's shortcuts as `window.taskbar_state` takes them: the Desktop's, the one beside
    the page, and every pinned link that is ours. Raises what a read raises."""
    out = []
    for where, f in (("Desktop", winutil.desktop_folder()), ("the repo", Path(folder) if folder
                                                             else Path(page).resolve().parent)):
        path = Path(f) / SHORTCUT_NAME
        if path.is_file():
            out.append({"where": where, "path": str(path), "app_id": winutil.read_shortcut(path).get("app_id")})
    for path in winutil.taskbar_pins():
        link = winutil.read_shortcut(path)
        if _ours(link, page):
            out.append({"where": "pinned", "path": str(path), "app_id": link.get("app_id")})
    return out


def taskbar_line(page, profile):
    """One line: `window.taskbar_state` over the window and the shortcuts; a fault while reading
    gives `Taskbar   could not be read (<kind>)` and never an error."""
    try:
        return window.taskbar_state(window.app_identity(profile), shortcuts(page))["text"]
    except Exception as e:                             # noqa: BLE001 - status never fails on it
        return "Taskbar   could not be read (%s)" % e.__class__.__name__


def cmd_status(args):
    try:
        page, profile = resolve(args)
    except Stop as e:
        print(e)
        return e.code
    print("Page      %s%s" % (page, "" if page.is_file() else " (not there)"))
    in_use = window.profile_in_use(profile, winutil.boot_time())
    print("Profile   %s (%s)" % (profile, "in use" if in_use else "not in use"))
    place = choose_place(saved_place(profile, page_uri(page)), winutil.monitors())
    print("Place     the next window opens at %s" % place_text(place))
    print(taskbar_line(page, profile))
    return 0


# ---------------------------------------------------------------------------- icon-link

def icon_line(page):
    """The page's icon line: `window.icon_link` of the icon file's bytes."""
    return window.icon_link(icon_file(page).read_bytes())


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
        print("The page has no icon line. Paste the output of `python tools/gameplan_window.py icon-link` after its "
              "<title> line.")
    elif line in found:
        print("The page has %d icon lines; it should have only the one `icon-link` prints." % len(found))
    else:
        print("The page's icon line is not the one `icon-link` prints (the icon changed?): paste that line over it.")
    return 1


# ---------------------------------------------------------------------------- main

def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--page", help="the page to show (default gameplan/index.html)")
    common.add_argument("--profile", help="the browser profile folder (default %s)" % PROFILE_SHOWN)
    ap = argparse.ArgumentParser(prog="gameplan_window.py", description="SC Game Plan in a window of its own.")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("open", parents=[common], help="open the window, or bring it forward")
    sc = sub.add_parser("shortcut", parents=[common], help="write SC Game Plan.lnk with the open window's taskbar id")
    sc.add_argument("--desktop", action="store_true", help="also put it on your Desktop")
    sc.add_argument("--folder", help="write it into this folder instead of the page's")
    sub.add_parser("status", parents=[common], help="the page, the profile, the place and the Taskbar line")
    il = sub.add_parser("icon-link", parents=[common], help="print the page's icon line")
    il.add_argument("--check", action="store_true", help="exit 0 when the page holds exactly that line, else 1")
    args = ap.parse_args(argv)
    return {"open": cmd_open, "shortcut": cmd_shortcut, "status": cmd_status,
            "icon-link": cmd_icon_link}[args.command](args)


if __name__ == "__main__":
    # Under pythonw there are no standard streams: give them somewhere harmless to go.
    for _name in ("stdout", "stderr"):
        if getattr(sys, _name) is None:
            setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
