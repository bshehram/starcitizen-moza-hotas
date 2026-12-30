"""The dashboard's own window: what `scdash.py open` starts, and what the service opens when the
game starts and closes after it exits (stage 4).

The page is shown in a Chromium browser's app mode (Edge first, Chrome as the fallback): a window
with no tabs, address bar or toolbar. It runs from a profile folder of its own,
`%LOCALAPPDATA%\\scdash\\browser`, for two reasons: without it the launch is handed
to the browser the user already runs and the placement switches are dropped, and the switches that
keep a new profile from going online by itself apply to it alone.

- **One display** (the case until the side monitor is connected): a normal window centered on the
  primary display, sized so that the page inside gets 1920x1080 CSS pixels (1080x1920 with
  `portrait`, or with the page's Layout setting forced to Portrait: T059), or as much as the
  display's work area allows. What the window's own frame adds around the page (`FRAME`) is exact
  for Edge on this PC [seen 2026-11-30, T008: the page got 1920x1080 and 1080x1920].
- **A second display:** a window lying wholly on it (the display inset by a margin, as
  `--window-position` and `--window-size`) and `--start-fullscreen`, so the window fills it in
  whichever way it stands; its bounds are read from Windows each time, never stored. Full screen
  goes to the display the window overlaps most, so a position alone is not enough [seen
  2026-11-30, T008]. Whether Chromium reads the switches in physical or in scaled pixels is not
  known (both displays were at 100 % when it was seen), so the window is chosen
  to lie inside the display under both readings when it can.

**One way to open it** (`open_window`), used by the command and by the service alike, so the two
can never disagree about whether a window is open:

1. One opener at a time for a profile folder: a named mutex (`OpenerLock`), held from before the
   decision until the started browser's lock file has appeared (or 5 s, or the started process
   has ended). A second opener waits for it, bounded, and then decides afresh.
2. The decision. The profile is in use when Chromium's `lockfile` is in it and is not older than
   the last Windows start (a power cut leaves the file behind). In use and a page connected:
   already open. In use and no page: wait as long as a page can take to come back
   (`reconnect_wait`), then decide. Not in use: open; a connected page is a tab elsewhere.
3. The seed (T647, the user's yes to plan T627's question U1): just before a launch, a profile
   folder not in use is given the answer that keeps Chromium from trying a Windows sign-in with an
   empty password (`seed_for_launch`: tools/headless.py's `seed_profile`, read back with
   `seed_ok`, as the test browsers and SC Guide's window get it). When it does not hold,
   nothing is started ("refused", with the reason). A profile in use is not seeded (its browser
   keeps `Local State` itself, and the launch is handed to it). Under the tests' fence
   (`FENCE_ENV`) the user's real default profile folder, however spelled, is refused before
   step 1, in use or not, and nothing is started (`launch_fenced`, T649); every other folder,
   a test's moved default included, is seeded and launched as without the fence.
4. The launch, and whether the window is ours: only when the process started was still running
   when a fresh lock file appeared. A launch handed to a browser already running from the profile
   ends within seconds, and that window is not ours to close.

`GameWindow` is the service's half: it opens the window when the game starts (in a thread of its
own, so the main loop never waits on a browser) and, `close_after_game_minutes` after the game has
gone, asks the window it opened itself to close; when the RSI Launcher exits, it asks the
dashboard's window to close whoever opened it, found by its profile folder (T452, DECISIONS TL-13):
`WM_CLOSE` posted to that process's visible top-level windows, the request Alt+F4 makes
(`winutil.close_windows`). It never ends a process,
and a process whose id, creation time or name no longer match the record is left alone.

Stage 4b-C (the terminal's window key, dashboard/STATE.md "The terminal"): a launch can carry a
one-time ticket in the address's fragment (`open_window(ticket=)`), and a close that is due waits
while the terminal is in use (`GameWindow(hold=)`), but for the RSI Launcher's (T447, below).

Stage L1: with `window.close_with_launcher`, the dashboard's window is
also asked to close, once, when the RSI Launcher exits (`GameWindow.launcher_seen`). Since T447 (the
user's decision of 2026-12-07) that close is made with the terminal in use too: a conversation there
can be picked up again with /resume. Since plan T452 (DECISIONS TL-13, the user's "Yes, always
close") it goes to the dashboard's window whoever opened it, recognized by the profile folder its
browser runs from (`winutil.profile_browser`, `GameWindow._found`), and it is asked as the
launcher's last process ends (`EndWatch`, a wait on its processes), within a second where it was 5
to 10 s. Under the tests' variable the default profile folder is never looked up (`FENCE_ENV`).

Stage LW: with `window.close_launcher_after_quit`, after a game quit the
service read live in the log, the RSI Launcher's main window is asked to close, once, when it is the
foreground window (`LauncherWatch`, `winutil.close_launcher_window`): the one message the service
sends another program's window.

T1243: while the game runs, `WindowWatch` looks at the dashboard's window every 2 s, says in the log
and in the session's recording when it is minimized, covered or shown again, and by which program,
and, with `window.restore_during_game` (on by default), brings a minimized one back after about 5 s,
without the focus (DECISIONS WN-11).
"""
import hashlib
import importlib
import importlib.util
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import config, winutil
from .words import iso

LANDSCAPE = (1920, 1080)          # the side monitor's pixel size
PORTRAIT = (1080, 1920)
# What the app window adds around its page, in CSS pixels: the left and right borders, and the
# title bar plus the bottom border. Exact for Edge on Windows 11 here [seen 2026-11-30, T008].
FRAME = (16, 39)
SIDE_SIZES = {(1920, 1080), (1080, 1920)}   # a second display of this size is taken for the side monitor
INSIDE_MARGIN = 100               # a window opened for full screen stays this far from its display's edges

# Every launch: no first-run pages, and nothing that goes online by itself.
QUIET = ("--no-first-run", "--no-default-browser-check", "--disable-background-networking",
         "--disable-component-update", "--disable-sync")

# A page that was open when the service went away reconnects by itself: its stream retries after
# the server's `retry:` (the `retry_ms` setting), and the page opens a new one 5 s after an HTTP
# error (web/app.js). `reconnect_wait` adds the two and a second's slack.
APP_RETRY_SECONDS = 5.0
RECONNECT_SLACK = 1.0
LOCKFILE_WAIT = 5.0               # after a launch: how long the opener lock is held for the browser's lock file
POLL_SECONDS = 0.25               # how often a wait looks again (pages, lock file, the opener lock)
LOCK_SLACK = 5.0                  # a second opener waits this much longer than the first can hold the lock
FRESH_SLACK = 1.0                 # a lock file this much older than the started process still counts as its own

EDGE, CHROME = "msedge.exe", "chrome.exe"
INSTALL_FOLDERS = {EDGE: r"Microsoft\Edge\Application", CHROME: r"Google\Chrome\Application"}
ON_PATH = ("msedge", "chrome", "microsoft-edge", "google-chrome", "chromium", "chromium-browser")

PROFILE_SHOWN = r"%LOCALAPPDATA%\scdash\browser"   # how docs and messages write the default
PROFILE_SETTING = "window.profile"

# A batch file is run by cmd.exe, which parses its arguments again: `&` in one ran a second
# command [seen 2026-11-28, T019 probe I]. Arguments holding any of these are refused for one.
BATCH_SUFFIXES = (".bat", ".cmd")
BATCH_UNSAFE = frozenset('&|<>^%"')

WITH_GAME = ("off", "side", "always")

# A service that starts while the game is already running (a restart mid-session, a lead's restart
# of the live service after a commit) opens no window by itself: only a game start the service
# sees itself opens one. Whether a window opened then takes the focus from the game has not been
# checked, and after minutes of flying Windows may let it (T037; put to the user). True brings the
# opening back, with its wait for the old page to reconnect.
OPEN_AT_SERVICE_START = False

# Stage L1, plan T452 (DECISIONS TL-13): the RSI Launcher's exit is the first look that finds no
# process of its name, after a look by this service found one. A wait on its processes
# (`EndWatch`) asks for that look as its last process ends; while the launcher is seen and its exit
# not taken, a look is also made at least every GameWindow.LAUNCHER_LOOK_SECONDS (5 s; between the
# game checks, a look for the launcher alone), the fallback. Until T452 the exit was two looks in a
# row without it, 5 s apart (LAUNCHER_GONE_LOOKS, LAUNCHER_GONE_SECONDS: 5 to 10 s after its last
# process ended, T191), which rode through the 3.4 s close and restart seen on 2026-12-02 (review
# T170, F3); now such a restart closes the window when the game is not running (plan T452, D-1).
# Stage L1, review T166 finding 8: whether every one of the launcher's processes ends at a quit has
# not been seen; one that stays keeps the launcher "running". When its processes have shown no
# visible window for this long while one of its name is still there, one line says so.
LAUNCHER_BARE_SECONDS = 60.0

# Where Chromium browsers keep their everyday profile: `User Data` under these folders (the maker's
# folder, or None for any; the product folder's name starts with the second word, for the
# channels: Edge Beta, Chrome SxS, Brave-Browser-Nightly, ...).
EVERYDAY_PROFILES = (("microsoft", "edge"), ("google", "chrome"), ("bravesoftware", "brave-browser"),
                     (None, "vivaldi"), (None, "chromium"))
EVERYDAY_MARK = "Local State"     # the file a Chromium `User Data` folder holds, whichever browser it is


class Refused(Exception):
    """A setting or a command line the opener will not use. The message is for the user."""


# ---------------------------------------------------------------------------- the profile folder

def _plain(text):
    """A path without Windows' `\\\\?\\` or `\\\\.\\` prefix (`\\\\?\\UNC\\server\\share` back to
    `\\\\server\\share`). With the prefix, `resolve()` keeps it, and the folder would never compare
    as inside the repo or the game's folder (T037: `\\\\?\\<repo>\\browser` was accepted)."""
    t = str(text)
    for pre in ("\\\\?\\UNC\\", "//?/UNC/"):
        if t[:len(pre)].upper() == pre.upper():
            return "\\\\" + t[len(pre):]
    for pre in ("\\\\?\\", "\\\\.\\", "//?/", "//./"):
        if t.startswith(pre):
            return t[len(pre):]
    return t


def _inside(path, root):
    """Is `path` the folder `root` or inside it (both resolved, case as Windows compares it)?"""
    p, r = os.path.normcase(_plain(path)), os.path.normcase(_plain(root)).rstrip("\\/")
    return p == r or p.startswith(r + os.sep)


def _everyday_profile(path):
    """Is `path` a Chromium browser's own everyday profile folder, or inside one: a `User Data`
    folder under one of `EVERYDAY_PROFILES` (Edge, Chrome, Brave, Vivaldi, Chromium, each in any
    channel), or any `User Data` folder that holds `Local State`, the file every Chromium browser
    keeps there (T037: Brave's, Vivaldi's and Chromium's were accepted)."""
    raw = Path(path).parts
    parts = [x.lower() for x in raw]
    for i in range(1, len(parts)):
        if parts[i] != "user data":
            continue
        product, maker = parts[i - 1], (parts[i - 2] if i >= 2 else None)
        for want_maker, want_product in EVERYDAY_PROFILES:
            if product.startswith(want_product) and (want_maker is None or maker == want_maker):
                return True
        try:
            if (Path(*raw[:i + 1]) / EVERYDAY_MARK).is_file():
                return True
        except (OSError, ValueError):
            return True                                # a folder that cannot be looked at is not taken
    return False


def profile_dir(setting=None, live=None, repo=None):
    """The window's browser profile folder: the setting when there is one (environment variables
    in it are expanded), else %LOCALAPPDATA%\\scdash\\browser.

    Refused (`Refused`, naming the setting): a value that is not a full path (it would land in
    whatever the current folder is: the repo root, from the shortcut), one inside the repo or the
    game's LIVE folder (the browser writes there for as long as the window is open), and
    a browser's own everyday profile (the window would run in the user's own browser profile,
    with its sign-ins and extensions). A `\\\\?\\` or `\\\\.\\` prefix is taken off the folder
    returned, and the comparisons ignore it (`_plain`, in `_inside`).

    `live` is the game's LIVE folder as the caller found it (`config.live_folder(settings)`); None
    is found here the same way with no settings (`config.live_folder()`: SCDASH_LIVE, else the
    repo's place)."""
    repo = Path(repo) if repo is not None else config.REPO_ROOT
    if live is None:
        live = config.live_folder()
    if setting:
        text = os.path.expanduser(os.path.expandvars(str(setting))).strip().strip('"')
        if not text or "\0" in text:
            raise Refused("The %s setting %r is not a folder. Give a full path, or null for %s."
                          % (PROFILE_SETTING, str(setting), PROFILE_SHOWN))
        p = Path(text)
        if not p.is_absolute():
            raise Refused("The %s setting %r is not a full path: it would be a folder inside whatever the current "
                          "folder is. Give a full path, or null for %s." % (PROFILE_SETTING, str(setting), PROFILE_SHOWN))
        try:
            p = Path(_plain(p.resolve()))              # resolve() keeps a \\?\ prefix: the browser gets none
        except (OSError, ValueError):
            raise Refused("The %s setting %r cannot be used as a folder." % (PROFILE_SETTING, str(setting))) from None
        where = "the setting %s" % PROFILE_SETTING
    else:
        base = os.environ.get("LOCALAPPDATA")
        p = (Path(base) / "scdash" / "browser") if base else (Path.home() / ".scdash" / "browser")
        where = "the default profile folder (the %s setting is not set)" % PROFILE_SETTING
    try:
        repo_r = repo.resolve()
        live_r = Path(live).resolve() if live else None
    except (OSError, ValueError):
        repo_r, live_r = repo, (Path(live) if live else None)
    if _inside(p, repo_r):
        raise Refused("%s is %s, inside this repo: the browser would write its profile there. Set %s to a "
                      "folder outside it, or null for %s." % (where.capitalize(), p, PROFILE_SETTING, PROFILE_SHOWN))
    if live_r is not None and _inside(p, live_r):
        raise Refused("%s is %s, inside the game's folder: the browser would write its profile there. Set %s "
                      "to a folder outside it, or null for %s." % (where.capitalize(), p, PROFILE_SETTING, PROFILE_SHOWN))
    if _everyday_profile(p):
        raise Refused("%s is %s, a browser's own everyday profile: the window must run from a profile of its own. "
                      "Set %s to another folder, or null for %s." % (where.capitalize(), p, PROFILE_SETTING, PROFILE_SHOWN))
    return p


def lock_file(profile):
    """The file Chromium keeps in its profile folder while it runs: `lockfile` on Windows (opened
    delete-on-close), the link `SingletonLock` elsewhere."""
    return Path(profile) / ("lockfile" if winutil.IS_WINDOWS else "SingletonLock")


def _lock_time(profile):
    """The lock file's modification time, or None when there is none. Only its metadata is read:
    opening it could get in the way of a browser starting at that moment."""
    try:
        return os.lstat(lock_file(profile)).st_mtime
    except (OSError, ValueError):
        return None


def profile_in_use(profile, boot=None):
    """Is a browser running from this profile folder now? Chromium keeps `lockfile` in it for as
    long as it runs, opened delete-on-close, so the file goes when the browser ends [seen
    2026-11-28: present while the window's Edge ran, and opening it without delete sharing was
    refused]. A power cut or a hard reset leaves it behind (delete-on-close is not carried out
    then [ref: Windows; not produced here]), so a lock file older than `boot`, the last Windows
    start, does not count."""
    t = _lock_time(profile)
    if t is None:
        return False
    return boot is None or t >= boot


# ---------------------------------------------------------------------------- the browser

def _bare(text):
    """A program name with no folder in it: not absolute, no `\\` or `/`, no drive."""
    p = Path(text)
    return not (p.is_absolute() or p.drive or "\\" in text or "/" in text)


def _program_names(name):
    """The file names a bare program name may have: on Windows `.exe` is added when it has no
    suffix (a name with one is taken as it is)."""
    if winutil.IS_WINDOWS and not Path(name).suffix:
        return (name + ".exe",)
    return (name,)


def _runnable(p):
    try:
        return p.is_file() and (winutil.IS_WINDOWS or os.access(p, os.X_OK))
    except (OSError, ValueError):
        return False


def on_path(name):
    """A bare program name looked up in the folders of PATH, in order, and never in the current
    folder: an empty, `.` or relative PATH entry is skipped (the current folder is the repo root
    from the shortcut, and `shutil.which` looks there first [seen 2026-11-28, T019 probe H])."""
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = os.path.expandvars(entry.strip().strip('"'))
        if not entry or "\0" in entry:
            continue
        folder = Path(entry)
        if not folder.is_absolute() or (winutil.IS_WINDOWS and not folder.drive):
            continue
        for cand in _program_names(name):
            p = folder / cand
            if _runnable(p):
                return p
    return None


def find_browser(name=None):
    """The browser program to start, or None.

    `name` (the `--browser` option or the `window.browser` setting): a path to the program, or a
    program name such as "chrome.exe". Only something with a folder in it (absolute, or with a
    `\\` or `/`) is a path, and it must be a file. A bare name is only ever a name: looked up under
    App Paths, then in the folders of PATH, and never in the current folder. A name that is not
    found is not replaced by another browser: the user asked for that one. A value the lookups
    cannot take (a NUL character, for one) is not found, and so is a drive with no folder after it
    (`C:name.exe`), which Windows reads in the current folder on that drive (T037).

    Without a name: Edge, then Chrome, each where it registered itself under App Paths (the place
    Microsoft documents for a program's location), then in its usual install folder; last, PATH.
    """
    try:
        return _find_browser(name)
    except (OSError, ValueError):
        return None


def _find_browser(name):
    if name:
        text = os.path.expandvars(str(name)).strip().strip('"')
        if not text or "\0" in text:
            return None
        if not _bare(text):
            p = Path(text).expanduser()
            if p.drive and not p.root:                 # drive-relative: the current folder on that drive
                return None
            return p.resolve() if _runnable(p) else None
        for cand in _program_names(text):
            hit = winutil.app_path(cand)
            if hit and _runnable(Path(hit)):
                return Path(hit)
        return on_path(text)
    for exe in (EDGE, CHROME):
        hit = winutil.app_path(exe)
        if hit and _runnable(Path(hit)):
            return Path(hit)
        for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            root = os.environ.get(var)
            if root and (Path(root) / INSTALL_FOLDERS[exe] / exe).is_file():
                return Path(root) / INSTALL_FOLDERS[exe] / exe
    for prog in ON_PATH:
        hit = on_path(prog)
        if hit:
            return hit
    return None


def browser_label(path):
    """A short name for messages: "Edge", "Chrome" or the program's own name."""
    stem = Path(path).stem.lower()
    return {"msedge": "Edge", "chrome": "Chrome"}.get(stem, Path(path).name)


# ---------------------------------------------------------------------------- where it opens

def _size(rect):
    return (rect[2] - rect[0], rect[3] - rect[1])


def _primary(monitors):
    """The display Windows flags as the primary, else the first listed, else None."""
    return next((m for m in monitors if m.get("primary")), monitors[0] if monitors else None)


def _pick_side(others):
    """The side monitor among the displays that are not the primary: one of the side monitor's
    size if there is one, else the first Windows lists."""
    return next((m for m in others if _size(m["bounds"]) in SIDE_SIZES), others[0])


def _scaled_rect(m, prim):
    """The display's rectangle in the browser's scaled units, as far as it can be worked out: the
    primary scaled about the origin, another display placed against the edge of the primary it
    lies beyond, at its own scale [estimate]."""
    l, t, r, b = m["bounds"]
    s = m["scale"] or 1.0
    if prim is None or m is prim:
        return (l / s, t / s, r / s, b / s)
    pl, pt, pr, pb = prim["bounds"]
    ps = prim["scale"] or 1.0
    w, h = (r - l) / s, (b - t) / s
    if l >= pr:
        x0 = pr / ps + (l - pr) / s
    elif r <= pl:
        x0 = pl / ps - (pl - r) / s - w
    else:
        x0 = pl / ps + (l - pl) / ps
    if t >= pb:
        y0 = pb / ps + (t - pb) / s
    elif b <= pt:
        y0 = pt / ps - (pt - b) / s - h
    else:
        y0 = pt / ps + (t - pt) / ps
    return (x0, y0, x0 + w, y0 + h)


def side_rect(m, prim):
    """The window to open on display `m` before it goes full screen, as (left, top, width,
    height) in the browser's units: the display's rectangle under both readings (physical pixels
    and the scaled ones) where they overlap by more than the margin each way, else the scaled
    reading alone, inset by `INSIDE_MARGIN` on every side (less on a display too small for it).

    The whole window has to lie on the display, not only start inside it: Edge takes
    `--window-position` as the window's top-left, gives a window with no `--window-size` the
    size it would have on the main screen, and full screen then fills the display the window
    overlaps most [seen 2026-11-30, T008: the side display's center as the top-left and no size
    gave a 1905x2092 window, 1365x960 px of it on the main screen and 540x960 on the side, and
    full screen went to the main screen]. Its size is also the window's after F11."""
    phys = m["bounds"]
    dl, dt, dr, db = _scaled_rect(m, prim)
    dip = (math.ceil(dl), math.ceil(dt), math.floor(dr), math.floor(db))      # rounded inwards
    l, t = max(phys[0], dip[0]), max(phys[1], dip[1])
    r, b = min(phys[2], dip[2]), min(phys[3], dip[3])
    if r - l > 2 * INSIDE_MARGIN and b - t > 2 * INSIDE_MARGIN:
        margin = INSIDE_MARGIN
    else:
        l, t, r, b = dip
        margin = max(0, min(INSIDE_MARGIN, (r - l) // 4, (b - t) // 4))
    return (l + margin, t + margin, r - l - 2 * margin, b - t - 2 * margin)


FORCED = {"landscape": LANDSCAPE, "portrait": PORTRAIT}   # a forced layout's frame


def forced_layout(word):
    """The layout the page's Layout setting (`page.orientation`) forces, "landscape" or
    "portrait", or None: for "auto" ("Follow the window") and for anything that is not one of the
    words, which means today's window (T059)."""
    return word if isinstance(word, str) and word in FORCED else None


def drawn_at(layout, page):
    """The percentage of full size a forced `layout` is drawn at in a page of `page` (w, h) CSS
    pixels, as the page works it out and rounds it (a forced layout that does not
    fit is drawn smaller, whole: s = min(W / frame width, H / frame height), Math.round), or None
    when the layout fits the page at full size: no forced layout, or a page of the layout's own
    shape (portrait when the height is at least the width, as the `orientation` query has it: the
    exact square is portrait, web/style.css's two `@media (orientation: ...)` blocks of the fit).
    The page's 1.5 zoom of a window of 3000x1700 or more is left out: no window `open` makes is
    that large. At an exact half the page's own figure may differ by one [verify: not compared in
    a browser; the page divides its frame's drawn width by its layout width]."""
    layout = forced_layout(layout)
    if layout is None or not page:
        return None
    pw, ph = page
    if (ph >= pw) == (layout == "portrait"):
        return None
    fw, fh = FORCED[layout]
    return int(math.floor(100.0 * min(pw / fw, ph / fh) + 0.5))


def placement(monitors, portrait=False, main=False, landscape=False, layout=None):
    """Where and how the window opens, from the displays `winutil.monitors()` reports:

    {"where": "side" or "main", "position": (x, y) or None (the window's top-left), "size": (w, h)
    or None (the window, frame included; on a second display the window before full screen,
    `side_rect`), "fullscreen": bool, "page": (w, h) the page should get or None, "capped": True
    when the main display's work area is smaller than the window wanted, "display": the display's
    (w, h) in physical pixels or None, "scale": its scale, "layout": the layout the page's Layout
    setting forces ("landscape", "portrait") or None, "flag": the flag that chose the window's
    shape ("portrait", "landscape") or None, "smaller": the percentage of full size the page is
    drawn at because its forced layout is not the shape of the page it gets (`drawn_at`), or
    None, "against": True when a flag shaped the window against a forced layout, "fits_without":
    True when, in that case, the window without the flag would hold the page at full size (on a
    screen with no room for the forced shape it would not: review T124, F1)}.

    A second display is used unless `main` is set; the shape then means nothing, because full
    screen takes the display's own shape: the setting only picks the page's layout there, and
    "Follow the window" is the one that fits (T059, the user's answer).

    On the main screen (T059): the flags `portrait` and `landscape` shape the window whatever the
    setting says; without one, a forced `layout` (the page's `page.orientation`, live) shapes it;
    without that, it is landscape, as before. With the setting at "auto" (or None, or a value
    that is not one of the words) every answer's position, size and full screen are what they
    were before T059, so the command line is the same, byte for byte."""
    layout = forced_layout(layout)
    flag = "portrait" if portrait else "landscape" if landscape else None
    prim = _primary(monitors)
    others = [m for m in monitors if m is not prim]
    if others and not main:
        m = _pick_side(others)
        x, y, w, h = side_rect(m, prim)
        return {"where": "side", "position": (x, y), "size": (w, h), "fullscreen": True,
                "page": None, "capped": False, "display": _size(m["bounds"]), "scale": m["scale"],
                "layout": layout, "flag": None, "smaller": None, "against": False, "fits_without": False}
    want = FORCED[flag or layout or "landscape"]
    win = (want[0] + FRAME[0], want[1] + FRAME[1])
    if prim is None:                                       # nothing known about the display
        res = {"where": "main", "position": None, "size": win, "fullscreen": False, "page": want,
               "capped": False, "display": None, "scale": None,
               "layout": layout, "flag": flag, "smaller": drawn_at(layout, want)}
    else:
        s = prim["scale"] or 1.0
        l, t, r, b = prim["work"]
        wl, wt, ww, wh = l / s, t / s, (r - l) / s, (b - t) / s
        w, h = min(win[0], int(ww)), min(win[1], int(wh))
        page = (w - FRAME[0], h - FRAME[1])
        res = {"where": "main", "position": (int(wl + (ww - w) / 2), int(wt + (wh - h) / 2)), "size": (w, h),
               "fullscreen": False, "page": page, "capped": (w, h) != win,
               "display": _size(prim["bounds"]), "scale": s,
               "layout": layout, "flag": flag, "smaller": drawn_at(layout, page)}
    res["against"] = bool(flag and layout and flag != layout)
    res["fits_without"] = res["against"] and placement(monitors, main=True, layout=layout)["smaller"] is None
    return res


def command(browser, profile, url, place):
    """The browser's command line: its own profile, app mode at `url`, the placement,
    and the switches that keep the profile quiet. Never `--kiosk`: it ignores placement and is
    awkward to leave. Full screen keeps the size: without it the window has the size it would
    have on the main screen, and can lie mostly there (`side_rect`)."""
    cmd = [str(browser), "--user-data-dir=%s" % profile, "--app=%s" % url]
    if place.get("position") is not None:
        cmd.append("--window-position=%d,%d" % tuple(place["position"]))
    if place.get("size"):
        cmd.append("--window-size=%d,%d" % tuple(place["size"]))
    if place.get("fullscreen"):
        cmd.append("--start-fullscreen")
    return cmd + list(QUIET)


def batch_problem(cmd):
    """Why this command line must not be started, or None. Only a batch file (.bat, .cmd) can
    have a problem: cmd.exe parses its arguments again, so an `&` in one runs a second command
    [seen 2026-11-28, T019 probe I], and `|`, `<`, `>`, `^`, `%` and `"` change them too."""
    if Path(str(cmd[0])).suffix.lower() not in BATCH_SUFFIXES:
        return None
    for arg in cmd:
        bad = sorted(set(str(arg)) & BATCH_UNSAFE)
        if bad:
            return ("The browser %s is a batch file, and cmd.exe would read the character%s %s in %r as a command: "
                    "nothing was started. Name the browser's own program, or move the folder that holds the "
                    "character." % (Path(str(cmd[0])).name, "" if len(bad) == 1 else "s", " ".join(bad), str(arg)))
    return None


# Windows' application-compatibility layer variable. With it set (seen 2026-12-08: `RunAsInvoker`,
# inherited from VS Code down to every process started in its terminals), Edge relaunches itself: the
# process started ends with exit code 0 within half a second and its child, the same command line plus
# `--edge-skip-compat-layer-relaunch`, is the browser [seen, T473]. `open_window` judges whether the
# window is its own (and the service later closes it) by the process started, so `launch` leaves the
# variable out of the browser's environment, as tools/headless.py does for the test browsers (T475).
COMPAT_ENV = "__COMPAT_LAYER"


def browser_env(env=None):
    """`env` (None: this process's environment, which a launch would inherit) without COMPAT_ENV, its
    name matched in any case as Windows does; None when it holds no such variable."""
    src = os.environ if env is None else env
    if not any(isinstance(k, str) and k.upper() == COMPAT_ENV for k in src):
        return None
    return {k: v for k, v in src.items() if not (isinstance(k, str) and k.upper() == COMPAT_ENV)}


def launch(cmd):
    """Start the browser and return at once (the Popen object; never waited on).

    Started below normal priority. That is the browser's own process: Chromium sets the priority
    of the processes it starts itself, so the rest of the tree does not inherit it [seen
    2026-11-28, headless Edge started with these flags: the browser's own process below normal;
    of its 15 processes 5 below normal, 6 normal, 1 above normal, 3 idle]. Out of the caller's job
    and console, so closing the terminal that ran `open` leaves the window alone. No console
    window: a GUI program has none, and `CREATE_NO_WINDOW` keeps a console program (a test's
    stand-in) from showing one. Its working folder is the home folder, not the repo inside the
    game's folder. A batch file with an argument cmd.exe would read as a command is refused
    (`Refused`, `batch_problem`). `__COMPAT_LAYER` is left out of its environment (`browser_env`), so
    the process started is the browser."""
    problem = batch_problem(cmd)
    if problem:
        raise Refused(problem)
    kw = dict(cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
              stderr=subprocess.DEVNULL, close_fds=True)
    env = browser_env()
    if env is not None:
        kw["env"] = env
    if winutil.IS_WINDOWS:
        flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
                 | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        try:
            return subprocess.Popen(cmd, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kw)
        except OSError:
            return subprocess.Popen(cmd, creationflags=flags, **kw)
    return subprocess.Popen(cmd, start_new_session=True, **kw)


def describe(place, label):
    """One line for the user: where the window went and what the page gets."""
    if place["where"] == "side":
        w, h = place["display"]
        return ("Opened the dashboard window (%s) full screen on the second display (%dx%d), at %d,%d. "
                "F11 leaves full screen, Alt+F4 closes the window." % ((label, w, h) + tuple(place["position"])))
    pw, ph = place["page"]
    where = " at %d,%d" % tuple(place["position"]) if place["position"] else ""
    text = "Opened the dashboard window (%s) on the main screen: a %dx%d window%s, so the page gets about %dx%d." % (
        label, place["size"][0], place["size"][1], where, pw, ph)
    if place["capped"]:
        text += " The screen has no room for more."
    return text + layout_note(place)


# T059: what `open` adds about the page's Layout setting.
LAYOUT_CHOSE = " The window is %s because the Layout setting is %s."
LAYOUT_SMALLER = " The Layout setting is %s, so the page is drawn smaller in this %s window: about %d %% of full size."
LAYOUT_FLAG = " Without --%s the window would be %s."


def layout_note(place):
    """The words `describe()` adds about the Layout setting on the main screen, or "": with it at
    "Follow the window", nothing (the text is as before T059). When the page will be drawn smaller
    (`place["smaller"]`: a flag that shaped the window against the setting, or a screen with no
    room for the forced shape) it says so with the percentage, the window's shape by the page's
    own rule (the exact square is portrait); it names the flag only when the flag did it, that is
    when the window without it would hold the page at full size (`fits_without`; review T124, F1:
    on a screen with no room it said "Without --landscape the window would be portrait" of a
    window that would be landscape and as small). When the setting alone chose the shape, it says
    that."""
    layout = place.get("layout")
    if place.get("where") != "main" or not layout:
        return ""
    if place.get("smaller") is not None:
        pw, ph = place["page"]
        text = LAYOUT_SMALLER % (layout.capitalize(), "portrait" if ph >= pw else "landscape", place["smaller"])
        if place.get("against") and place.get("fits_without"):
            text += LAYOUT_FLAG % (place["flag"], layout)
        return text
    if not place.get("flag"):
        return LAYOUT_CHOSE % (layout, layout.capitalize())
    return ""


HANDED_TEXT = ("The dashboard's browser (%s) was already running, so the new window opened in it, and %s placed "
               "it itself, the way that browser was started: it may not be where this command would put it. To move "
               "it, close the dashboard window (Alt+F4) and open it again.")


def opened_text(place, label, res):
    """The line `open` gives for a window it opened: `describe()`, or, when `open_window` says the
    launch was handed to a browser already running from the profile (`res["handed"]`), that this
    browser placed the window itself. Edge drops a handed-over launch's switches and puts the new
    window where its own start-up line puts windows [seen 2026-11-30, T008: at a `--main`
    browser's rectangle, not full screen]. The lead's decision (2026-11-30, T098): say so, and
    neither refuse the launch nor move the window."""
    if res.get("handed"):
        return HANDED_TEXT % (label, label)
    if ended_at_start(res):
        return ENDED_TEXT % (label, res["exit_code"])
    return describe(place, label)


# Said for a started browser that had ended, with a code other than 0, by the end of the opener's wait:
# anywhere in its first LOCKFILE_WAIT seconds, not only "at once" (T099's confirming round; T141). No
# backticks: the line is also shown in a message box, where they read as plain characters.
ENDED_TEXT = ("The browser (%%s) ended within %g s of being started, with exit code %%s, so no dashboard window "
              "may have opened. Try again; if it ends the same way, start the browser by hand to see why."
              % LOCKFILE_WAIT)


def ended_at_start(res):
    """The started browser ended within the wait with an exit code other than 0 (a launch handed
    over ends with 0): no window may have opened (T099)."""
    return res.get("exit_code") not in (None, 0) and not res.get("handed")


def needs_telling(res, place=None):
    """`open` shows this line in a box when there is no console: the window is not where the
    command put it, or there may be none, or (T059) a flag shaped the window against the Layout
    setting and the page in it is drawn smaller than full size (`place["against"]` and
    `place["smaller"]`; a handed-over launch or one that ended within the wait says only that). A page
    drawn smaller with no flag, on a screen with no room for the forced shape, is printed and
    logged but not put in a box: the design asks for the box only when a flag overrides the
    setting, and the page shows its own note (review T124, F3)."""
    return bool(res.get("handed") or ended_at_start(res)
                or (place is not None and place.get("where") == "main" and place.get("against")
                    and place.get("smaller") is not None))


# ---------------------------------------------------------------------------- one way to open it

def reconnect_wait(retry_ms):
    """How long a page that was open can take to come back, in seconds: the stream's own retry
    (`retry_ms`), the page's 5 s retry after an HTTP error (web/app.js), and a second's slack."""
    try:
        retry = max(0.0, float(retry_ms)) / 1000.0
    except (TypeError, ValueError):
        retry = config.DEFAULTS["retry_ms"] / 1000.0
    return retry + APP_RETRY_SECONDS + RECONNECT_SLACK


def opener_wait(retry_ms):
    """How long a second opener waits for the first: the longest the first can hold the lock (the
    reconnect wait, then the lock file's wait), and a margin."""
    return reconnect_wait(retry_ms) + LOCKFILE_WAIT + LOCK_SLACK


class OpenerLock:
    """One opener at a time for one profile folder: a named mutex (as `winutil.InstanceLock` does
    it), its name from a hash of the folder, so a test's profile and the user's never meet."""

    def __init__(self, profile):
        key = hashlib.sha256(os.path.normcase(str(profile)).encode("utf-8", "surrogatepass")).hexdigest()[:24]
        self.name = "scdash-open-" + key
        self._lock = winutil.InstanceLock(self.name, Path(tempfile.gettempdir()) / (self.name + ".lock"))

    def acquire(self, seconds=0.0, clock=time.monotonic, sleep=time.sleep, cancel=None):
        """True once held; False when another opener still held it after `seconds`."""
        end = clock() + seconds
        while True:
            if self._lock.acquire():
                return True
            if clock() >= end or (cancel is not None and cancel.is_set()):
                return False
            sleep(POLL_SECONDS)

    def release(self):
        self._lock.release()


def _entry(pid, table=None):
    """(name, creation time) of a process from one snapshot of the process table, or (None, None)."""
    for p, name, created in (table if table is not None else winutil.process_table()):
        if p == pid:
            return name, created
    return None, None


def _plural(n, word="page"):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


# ---------------------------------------------------------------------------- the sign-in seed (T647)

# A Chromium browser starting from a profile folder whose `Local State` holds no answer newer than
# the Windows password asks Windows whether the password is blank by trying a sign-in with an empty
# one (T345; memory browser-tests-lock-windows-account): one counted failed sign-in. The window's own
# profile held only the answer Edge wrote when the folder was made, so a Windows password change, or
# a new folder, would cost one such sign-in at the next start (plan T627 §3.4). The user's yes to
# plan T627's question U1 (Dec 11, about 2:06 PM): seed it before every launch from a profile not
# in use, with the same helper as the test browsers and SC Guide's window (T632, T644).
HEADLESS = config.REPO_ROOT / "tools" / "headless.py"
_HEADLESS_LOCK = threading.Lock()
SEED_REFUSED = ("Nothing was started: the window's browser profile %s could not be prepared for the browser's "
                "Windows sign-in check, and without that the browser would try a Windows sign-in with an empty "
                "password (%s).")
FENCE_REFUSED = ("Nothing was started: %s is set (the tests' fence), and the window's browser profile %s is "
                 "the user's own default profile folder, on which a test never starts a browser.")


def _same_module_file(a, b):
    try:
        return os.path.normcase(os.path.realpath(str(a))) == os.path.normcase(os.path.realpath(str(b)))
    except (OSError, TypeError, ValueError):
        return False


def headless_module():
    """This repo's tools/headless.py as a module: the `headless` already imported when it is that file
    (tools/guide_window.py imports it, and so do the tests' browser gate and tools), else loaded
    from that file under that name, so that every importer in a process shares one module. The
    dashboard's package does not put tools/ on the import path for it. Raises ImportError when
    another file is loaded as `headless`, and whatever loading the file raises."""
    with _HEADLESS_LOCK:
        mod = sys.modules.get("headless")
        if mod is not None:
            if _same_module_file(getattr(mod, "__file__", None) or "", HEADLESS):
                return mod
            raise ImportError("another file is loaded as headless (%s)" % getattr(mod, "__file__", None))
        spec = importlib.util.spec_from_file_location("headless", str(HEADLESS))
        if spec is None or spec.loader is None:
            raise ImportError("no loader for %s" % HEADLESS)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["headless"] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            if sys.modules.get("headless") is mod:
                del sys.modules["headless"]
            raise
        return mod


def _seed_words(e):
    """The reason in a failure of `seed_profile`, without the helper's own frame around it."""
    if isinstance(e, OSError) and not str(e).startswith("headless: "):
        return "the folder could not be made or written (%s%s)" % (e.__class__.__name__,
                                                                    ": %s" % e.strerror if e.strerror else "")
    text = str(e).strip()
    if text.startswith("headless: "):
        text = text[len("headless: "):]
    for tail in ("; nothing was started", ", nothing was started"):
        if text.endswith(tail):
            text = text[:-len(tail)]
    return text or e.__class__.__name__


def seed_for_launch(profile):
    """Seed the profile folder `profile` (made when missing) against the Windows sign-in check and
    read the seed back, as tools/guide_window.py does before its launch: `headless.seed_profile`
    sets two keys in `Local State`, `password_manager.os_password_blank` false and
    `password_manager.os_password_last_changed` a date in 2100, keeping every other key, and makes
    an empty `First Run` when there is none; `headless.seed_ok` reads the two keys back. Nothing
    else in the folder is touched (the window's place and the page's own settings are in
    `Default`). Off Windows the helper only makes the folder (the check is in Windows' build alone),
    and nothing is read back. Returns None when the seed holds, else the words why not; never
    raises. The caller has made sure no browser runs from the folder."""
    try:
        hl = headless_module()
    except Exception as e:                             # noqa: BLE001 - no helper: no seed, so no launch
        return "tools/headless.py, which prepares it, could not be loaded (%s)" % e.__class__.__name__
    try:
        hl.seed_profile(profile)
    except Exception as e:                             # noqa: BLE001 - NotSeeded, or the folder not made
        return _seed_words(e)
    if not winutil.IS_WINDOWS:
        return None
    try:
        ok, why = hl.seed_ok(profile)
    except Exception as e:                             # noqa: BLE001
        return "its Local State could not be read back (%s)" % e.__class__.__name__
    return None if ok is True else str(why)


TICKET_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")   # stage 4b-C: what a terminal ticket may be, in the fragment


def open_window(browser, profile, url, pages, retry_ms, place, say=None, max_pages=None, launcher=None,
                cancel=None, clock=None, sleep=None, ticket=None):
    """Open the dashboard window unless it is open already: the command's and the service's one way
    to do it (the module docstring has the steps). `pages()` counts the pages connected to the
    service now; `place` is `placement()`'s answer, or a function that gives it, called under the
    opener lock just before the launch, after every wait, so the displays it reads are the ones
    there at the launch (T037: they were read before waits of up to a minute); a `Refused` from it
    ends with "refused" and its words. `say` gets progress lines; `launcher` starts the command
    line (`launch`, a test's stand-in); `cancel` (an Event) ends a wait early.

    Returns {"outcome": "opened", "already_open", "refused", "failed", "busy" or "cancelled",
    "text": the words for the user, "pages": pages connected when it decided, "waited": seconds
    spent waiting for a page, "tab": a page was connected though the profile was not in use,
    "place": the placement used, "cmd": the command line started, and for "opened": "pid",
    "created", "name" (from the process table, None when the process had already ended) and
    "owned" (the window is the started process's own), "handed" (the launch went to a browser
    already running from the profile, which placed the window itself), "exit_code" (the started
    process's exit code when it had ended by the end of the wait, LOCKFILE_WAIT at most, else None;
    `ended_at_start` reads it)}. Never shows anything and never raises for a refusal.

    Stage 4b-C: `ticket` (or None) is a function that gives the terminal's one-time ticket, or None
    for none. It is called under the opener lock, after `place`, only when a launch follows, and
    the address started is then `<url>#t=<ticket>`. Nothing it returns names the ticket: "cmd" is
    the command line without the fragment, "ticket" says only whether one went on the command line
    started, and no `say` line holds it. A ticket function that raises (or gives something that is
    not a ticket) does not stop the window: it is started with no fragment, and one `say` line
    names the fault's kind.

    T647: after the batch-file check and before the ticket, a profile folder not in use at that
    moment (read again there) is seeded against the Windows sign-in check (`seed_for_launch`); a
    seed that does not hold ends with "refused" and `SEED_REFUSED`, and nothing is started. A
    profile in use is not seeded.

    T649 (review T648 F1): with FENCE_ENV set, a profile folder that is the user's real default
    one (`launch_fenced`) ends with "refused" and `FENCE_REFUSED` before anything else, in use or
    not: no lock, no seed, no ticket, no launch. Any other folder, a test's moved default included,
    is seeded and launched as without the fence."""
    say = say or (lambda text: None)
    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    launcher = launcher or launch
    res = {"outcome": None, "text": "", "pages": 0, "waited": 0.0, "tab": False, "place": None, "cmd": None,
           "pid": None, "created": None, "name": None, "owned": False, "ticket": False, "handed": False,
           "exit_code": None}

    def done(outcome, text):
        res.update(outcome=outcome, text=text)
        return res

    def cancelled():
        return cancel is not None and cancel.is_set()

    if launch_fenced(profile):                         # T649: the tests' fence, before anything is touched
        return done("refused", FENCE_REFUSED % (FENCE_ENV, profile))
    lock = OpenerLock(profile)
    if not lock.acquire(0.0, clock, sleep):
        say("Another opener of the dashboard window is deciding; waiting for it ...")
        if not lock.acquire(opener_wait(retry_ms), clock, sleep, cancel):
            if cancelled():
                return done("cancelled", "Stopped before the window was opened.")
            return done("busy", "Another opener of the dashboard window was still deciding after %d s, so nothing was "
                                "opened. Try again in a moment." % math.ceil(opener_wait(retry_ms)))
    try:
        boot = winutil.boot_time()
        in_use = profile_in_use(profile, boot)
        n = pages()
        if in_use and not n:
            wait = reconnect_wait(retry_ms)
            say("The window's browser is running but no page is connected: waiting up to %d s for it to reconnect ..."
                % math.ceil(wait))
            t0 = clock()
            while not n and in_use and clock() - t0 < wait:
                if cancelled():
                    return done("cancelled", "Stopped before the window was opened.")
                sleep(POLL_SECONDS)
                n = pages()
                in_use = profile_in_use(profile, boot)
            res["waited"] = round(clock() - t0, 2)
        res["pages"] = n
        if in_use and n:
            return done("already_open", "The dashboard window is already open (%s connected), so no second one was "
                                        "opened. It may be behind another window or minimized." % _plural(n))
        if n:
            res["tab"] = True
            say("%s already connected (a browser tab?); opening the window as well." % _plural(n))
            if max_pages and n >= max_pages:
                say("That is the most the service serves (max_pages %d): the window will wait until one is closed."
                    % max_pages)
        if callable(place):
            try:
                place = place()                        # the displays as they are now, at the launch
            except Refused as e:
                return done("refused", str(e))
        res["place"] = place
        cmd = command(browser, profile, url, place)
        res["cmd"] = cmd
        problem = batch_problem(cmd)
        if problem:
            return done("refused", problem)
        # T647: the seed, read on the profile as it is now, just before the launch.
        if profile_in_use(profile, boot):
            pass                                       # its browser runs and keeps Local State: the launch goes to it
        else:
            why = seed_for_launch(profile)
            if why is not None:
                return done("refused", SEED_REFUSED % (profile, why))
        started = cmd
        if ticket is not None:                         # stage 4b-C: the terminal's ticket, at the last moment
            try:
                text = ticket()
                if text is not None:
                    if not isinstance(text, str) or not TICKET_RE.fullmatch(text):
                        raise ValueError("not a ticket")
                    started = command(browser, profile, "%s#t=%s" % (url, text), place)
            except Exception as e:                     # noqa: BLE001 - the window opens all the same
                started = cmd
                say("The terminal's key could not be made (%s): the window opens with its terminal locked."
                    % e.__class__.__name__)
        before = _lock_time(profile)
        t_launch = time.time()
        try:
            proc = launcher(started)
        except Refused as e:
            return done("refused", str(e))
        except OSError as e:
            return done("failed", "Could not start the browser %s (%s)." % (browser, e.strerror or e.__class__.__name__))
        res["ticket"] = started is not cmd
        name, created = _entry(proc.pid)
        res.update(pid=proc.pid, created=created, name=name or Path(str(cmd[0])).name)
        since = (created if created is not None else t_launch) - FRESH_SLACK
        end = clock() + LOCKFILE_WAIT
        fresh = False
        while True:
            alive = proc.poll() is None
            t = _lock_time(profile)
            if t is not None and t >= since and t != before:
                fresh = True
                # A fresh lock file: the window is ours if the process we started still runs (a
                # launch handed to a browser already running from the profile ends instead).
                res["owned"] = bool(alive and created is not None)
                break
            if not alive or clock() >= end:
                break
            sleep(POLL_SECONDS / 2)
        # Handed to a browser already running from the profile: the started process ended with exit
        # code 0 and no fresh lock file of its own [seen 2026-11-30, T008: exit 0 within 0.1 s].
        # The window is that browser's, placed where its own start-up line puts windows: this
        # launch's placement switches are dropped. Another code is a browser that ended at start.
        res["exit_code"] = None if alive else proc.poll()
        res["handed"] = bool(in_use and not fresh and not alive and res["exit_code"] == 0)
        return done("opened", "")
    finally:
        lock.release()


# ---------------------------------------------------------------------------- the service's half

# Plan T452 (F1): the tests' fence on the lookup of the dashboard's browser by its profile folder. The
# variable the tests set for every process (`service.GAME_FENCE_ENV`; this module cannot import
# `service`, so a test holds the two equal, as for `riginput.FENCE_ENV`). Under it the default profile
# folder, the one the user's real dashboard window runs from, is never looked up: a test instance
# that takes a launcher exit can never find that window and ask it to close.
FENCE_ENV = "SCDASH_TEST_NO_GAME"
FENCE_LINE = ("%s is set: the dashboard's browser is never looked up by the default profile folder (the tests' "
              "fence)" % FENCE_ENV)


def _folder_key(path):
    """A folder as `_inside` compares folders: without a `\\\\?\\` prefix, resolved where it can be,
    in the case Windows compares, with no separator at its end."""
    text = _plain(path)
    try:
        text = _plain(Path(text).resolve())
    except (OSError, ValueError, RuntimeError):
        pass
    return os.path.normcase(text).rstrip("\\/")


_FOLDERID_LOCAL_APPDATA = "F1B32785-6FBA-4FCF-9D55-7B8E7F157091"     # Windows' known folder LocalAppData


def _start_variable(name):
    """`name` as the environment this process started with holds it, or None. That environment is
    `nt.environ` (`posix.environ` off Windows): `os.environ` is made from it at the start, and a
    change to `os.environ`, a test's patch included, does not reach it. The name is matched in any
    letter case, as Windows matches it."""
    start = getattr(importlib.import_module(os.name), "environ", None) or {}
    for key, value in start.items():
        if os.fsdecode(key).upper() == name.upper():
            return os.fsdecode(value) or None
    return None


def real_default_profiles():
    """Plan T452 (W-R21; review T452-W F3): the user's real default profile folder, spelled as
    `profile_dir(None)` spells it but from sources a test's patch of the current environment does
    not move: the environment the process started with (`_start_variable`: LOCALAPPDATA, else the
    home folder's `.scdash`), and Windows' own known folder LocalAppData (`winutil._known_folder`,
    which reads no environment variable). A source that has nothing (the variable unset, off
    Windows) gives nothing; a source that raises raises (the fence then holds)."""
    out = []
    start = _start_default_profile()
    if start is not None:
        out.append(start)
    known = _known_default_profile()
    if known is not None:
        out.append(known)
    return out


def _start_default_profile():
    """`real_default_profiles`' first source: the default folder as the environment this process
    started with gives it (LOCALAPPDATA, else the home folder's `.scdash`), or None."""
    base = _start_variable("LOCALAPPDATA")
    if base:
        return Path(base) / "scdash" / "browser"
    home = _start_variable("USERPROFILE") or _start_variable("HOME")
    return Path(home) / ".scdash" / "browser" if home else None


def _known_default_profile():
    """`real_default_profiles`' second source: the default folder under Windows' known folder
    LocalAppData, or None (off Windows, or none given)."""
    known = winutil._known_folder(_FOLDERID_LOCAL_APPDATA)
    return Path(known) / "scdash" / "browser" if known else None


def _temp_folder():
    """The temporary folder, where the tests make their folders (a seam for the tests)."""
    return tempfile.gettempdir()


def launch_fenced(folder):
    """T649 (review T648 F1): may no browser be started on `folder` because the tests' fence is up?
    False when FENCE_ENV is unset or empty. With it set: True when `folder` is the user's real
    default profile folder, however it is spelled (`real_default_profiles`, compared as
    `_folder_key` compares folders: letter case, a separator at the end, a `\\\\?\\` prefix), and
    True as well when that cannot be worked out (a source raises, or the folder cannot be compared).

    One folder of the list does not count: the start environment's (`_start_default_profile`) when
    it lies inside the temporary folder and is not the known folder's. Such a process was started
    by a test with LOCALAPPDATA moved into a temporary folder (test_open's `scdash.py open` runs so),
    and that folder is the test's, not the user's: it is seeded and launched. So is any other
    folder, a default moved within this process (a patched LOCALAPPDATA) included: unlike
    `profile_fenced`, the lookup's fence, this one does not cover the default as moved."""
    if not os.environ.get(FENCE_ENV):
        return False
    try:
        key = _folder_key(folder)
        if key not in [_folder_key(p) for p in real_default_profiles()]:
            return False
        start, known = _start_default_profile(), _known_default_profile()
        if start is None or key != _folder_key(start):
            return True
        if known is not None and key == _folder_key(known):
            return True
        return not _inside(key, _folder_key(_temp_folder()))
    except Exception:                                  # noqa: BLE001 - what cannot be worked out is fenced
        return True


def profile_fenced(folder, live=None):
    """Plan T452 (W-R21): is the lookup of `folder` fenced? False when FENCE_ENV is unset or empty.
    With it set: True when `folder` is the default profile folder (`profile_dir(None, live=live)`),
    compared as `_inside` compares folders, so a setting that spells the default out, in any letter
    case, is fenced too; True as well when the default cannot be worked out. The default is also the
    real one (`real_default_profiles`: the start environment's and Windows' known folder), so a test
    that moves LOCALAPPDATA and spells the user's real folder out is fenced as well (review T452-W
    F3). Another folder (a test's temporary one) is never fenced."""
    if not os.environ.get(FENCE_ENV):
        return False
    try:
        default = profile_dir(None, live=live)
    except Exception:                                  # noqa: BLE001 - a default not known is fenced
        return True
    try:
        key = _folder_key(folder)
        return any(key == _folder_key(d) for d in [default] + real_default_profiles())
    except Exception:                                  # noqa: BLE001 - a folder that cannot be compared is fenced
        return True


def _same_process(rec, table):
    """The process table's entry for the recorded process: same id, creation time to the
    millisecond, same name. None for anything else (gone, or the id now someone else's)."""
    for pid, name, created in table:
        if pid != rec["pid"]:
            continue
        if created is None or rec.get("created") is None or abs(created - rec["created"]) >= 0.001:
            return None
        if (name or "").lower() != (rec.get("name") or "").lower():
            return None
        return (pid, name, created)
    return None


def _clock(t):
    return time.strftime("%I:%M:%S %p", time.localtime(t)).lstrip("0") if t else None


def hide_home(text):
    """`text` with the user's profile folder (it holds the Windows user name) written as
    %USERPROFILE% wherever it stands, in any letter case and with `\\`, a doubled `\\` (a repr) or
    `/` between its parts. For `status`: a refusal's words can name a folder under it (T037: a
    refused `window.profile` put it in `/api/status`). The log keeps the full words."""
    home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    if not text or not home or home == "~":
        return text
    parts = [p for p in re.split(r"[\\/]+", home) if p]
    if not parts:
        return text
    pattern = (r"[\\/]{2,}" if home[:2] in ("\\\\", "//") else "") + r"[\\/]+".join(re.escape(p) for p in parts)
    # Only the whole folder name: "D:\Homes\ann" is not taken out of "D:\Homes\anna".
    return re.sub(pattern + r"(?![^\\/\s'\"),.;:\]])", "%USERPROFILE%", text, flags=re.IGNORECASE)


CLOSE_WAIT = 20.0                  # `close`: this long for the browser to end after its windows were asked
CLOSE_SETTLE = 1.0                 # ... and this long after it, for what the browser itself had started


def close_profile(folder, live=None, seconds=CLOSE_WAIT, mono=time.monotonic, sleep=time.sleep):
    """Ask the windows of the browser that runs from the profile folder `folder` to close, and wait for that browser
    to end, so that nothing holds the folder's files any more: `scdash.py close` and `guide_window.py close`, for
    Setup, which takes the parts away (plan T1194). Found and asked as at the launcher's exit (`GameWindow._found`,
    `_close`): only the one process that owns Chromium's singleton window for this very folder, in a fresh snapshot,
    WM_CLOSE to its visible windows. Another browser is never looked at, and no process is ended.

    Gives (what, pid): "none" (no browser runs from it), "closed", "open" (it still runs after `seconds`),
    "unclear" (nothing was asked: two processes claim it, or its process could not be told) or "fenced" (a test)."""
    if profile_fenced(folder, live=live):
        return "fenced", None
    pids = winutil.profile_browser(folder)
    if not pids:
        return "none", None
    row = next((r for r in winutil.process_table() if r[0] == pids[0]), None) if len(pids) == 1 else None
    if row is None or row[2] is None:
        return "unclear", None
    rec = {"pid": row[0], "name": row[1], "created": row[2]}

    def runs():
        return _same_process(rec, winutil.process_table()) is not None

    winutil.close_windows(rec["pid"], verify=runs)
    end = mono() + seconds
    while runs():
        if mono() >= end:
            return "open", rec["pid"]
        sleep(0.2)
    sleep(CLOSE_SETTLE)
    return "closed", rec["pid"]


class GameWindow:
    """The service's half of the window: the `window`
    settings `with_game` ("off", "side": only on a display besides the main one that has the side
    monitor's size, "always": also on the main screen) and `close_after_game_minutes` (0: never).

    - Live mode only: a replay has no game. `game_started()` (the game process appeared) opens the
      window through `open_window`, in a thread of its own; the main loop never waits on it. The
      displays are read again under the opener lock, just before the launch. A service that
      starts with the game already running opens nothing by itself (`OPEN_AT_SERVICE_START`).
    - The window is the service's own only if `open_window` says so (`owned`): kept in memory as
      (pid, creation time, name); a restarted service owns nothing. A record on disk was dropped
      on purpose: `data/` is writable by every account, and it would choose whose
      windows get closed.
    - `game_ended()` sets the close for `close_after_game_minutes` later; the game coming back
      drops it. `tick()` (each turn of the main loop) carries it out: the recorded process looked
      up in one snapshot of the process table, `WM_CLOSE` posted to its visible top-level windows
      (`winutil.close_windows`), then a look every CLOSE_LOOK_SECONDS (T215) until the window has
      gone: one line in the log saying how long after the request ("has closed, 0.8 s after the
      close request"), or, CLOSE_CHECK_SECONDS (15 s) after it with the browser still there, the
      line that leaves it alone; either way the record is forgotten. Gone is its process gone, or,
      when the close was posted to a window, its process showing no visible top-level window
      (`browser_windows`: the window is gone while the browser still shuts down). Until T215 there
      was one look, 15 s after the request, and the line said "has closed" 15 s after it whenever
      the window went (2026-12-03, twice). Nothing ends a process, and nothing is ever shown or
      printed: a refusal is a line in the log and the `last` field of `status()`.

    Seams for the tests: `launcher` (starts the command line), `monitors` (the displays),
    `mono` (the interval clock), `CLOSE_CHECK_SECONDS`, `CLOSE_LOOK_SECONDS`, `HOLD_SECONDS`,
    `browser_windows` (the visible windows of some processes, read only).

    Stage 4b-C, all three None with the terminal off (then nothing here changes): `ticket`, a
    function that gives the terminal's ticket for a window it opens (handed on to `open_window`);
    `drop_ticket`, a function given a ticket that went on no command line started (a launch that
    failed or was refused), which forgets it at once instead of letting it stand for its two
    minutes (review T083); `hold`, a function that says whether the terminal is in use (the
    terminal's `busy()`, which returns at once). A close that is due while `hold()` says yes is not
    made: it is looked at again HOLD_SECONDS later, with one note when the hold begins, and made on
    the first look that finds the terminal free. A `hold()` that raises counts as yes, logged once.
    The close the RSI Launcher's exit makes is the exception (T447, below).
    The service passes the three to the constructor, made after the terminal (`Service.__init__`).

    T059: `orientation`, a function that gives the page's Layout setting (`page.orientation`) as
    the service holds it now, live. A window it opens on the main screen ("always" with one
    display) then takes the forced layout's shape, by the rule `open` follows (`placement`); on a
    second display nothing changes. None (the default), a function that raises (logged once) or a
    word that is not a forced layout is "Follow the window": today's landscape window.

    Stage L1, with `close_with_launcher` true (false, the default, does
    nothing): `launcher_seen(pids, waited=False)` after each look at the process list, given the
    processes of the launcher's name in that look. Plan T452 (DECISIONS TL-13): its exit is the
    first look with none after this service saw one; it counts once, and only a launcher seen again
    arms it again. The wait on its processes (`end_watch`, an `EndWatch`, made only with the setting
    in a live instance) asks the service for that look as the last of them ends
    (`on_launcher_end`), so the close is asked within a second; while it is armed,
    `launcher_look_due()` says when the service makes the next look by the clock (every
    LAUNCHER_LOOK_SECONDS, the fallback). Then, whoever opened the window: the game not running, the
    close is due now (in place of a close set for the game's exit, whatever
    `close_after_game_minutes` says, 0 included), and `tick()` makes it to the dashboard's browser
    found by its profile folder (`_found`), else the window this run opened, else nothing; the game
    running, nothing, and the game's exit sets the close at once (`_l_close`), unless the game comes
    back first; an opener still deciding sets it when it is done. No hold applies to it (T447, the user's decision of
    2026-12-07, "Close with the launcher"; until then it was held as any close, the design's choice
    in DECISIONS TL-9): it is made with the terminal in use too, its line then ending ", with the
    terminal in use" (`_in_use_now`), and it takes the place of a game's close a hold keeps. The
    launcher seen running again undoes the exit: a close waiting for the game's exit, or one its
    exit set and not yet made, is dropped, and the game's own rule applies again. The game's own
    close stays with a window this run opened (`_own`). Until T452 the launcher's close, too, went
    only to `_own`: a restarted service, or a window the shortcut opened, was never closed. Seams:
    `launcher_windows` (the visible windows of some processes, for the line LAUNCHER_BARE_SECONDS
    gives), `end_watch`.

    T1243: `watch`, a `WindowWatch`, told of the game by `game_started()` and `game_ended()` in a live
    instance and turned by `tick()`: what becomes of the window during the game, whoever opened it."""

    CLOSE_CHECK_SECONDS = 15.0             # after a close: looks end this long after it, the browser left alone
    CLOSE_LOOK_SECONDS = 1.0               # T215: after a close, a look this often until the window has gone
    HOLD_SECONDS = 60.0                    # stage 4b-C: a held close is looked at again this much later
    LAUNCHER_LOOK_SECONDS = 5.0          # stage L1 (T191): while it is armed, a look at least this often

    def __init__(self, settings, live, port, pages, log, mono=None, ticket=None, hold=None, drop_ticket=None,
                 orientation=None, on_event=None, on_launcher_end=None, launcher_name=None):
        w = settings.get("window") if isinstance(settings.get("window"), dict) else {}
        self.with_game = w.get("with_game") if w.get("with_game") in WITH_GAME else "off"
        try:
            self.close_after = max(0.0, float(w.get("close_after_game_minutes", 5.0)))
        except (TypeError, ValueError):
            self.close_after = 5.0
        self.browser_setting = w.get("browser")
        self.profile_setting = w.get("profile")
        # The game's LIVE folder, for profile_dir's check (T248: the one order, config.live_folder).
        # None (none known now) is looked for again at each open, by profile_dir, as before T248.
        self.live_dir = config.live_folder(settings)
        self.retry_ms = settings.get("retry_ms", config.DEFAULTS["retry_ms"])
        self.max_pages = settings.get("max_pages")
        self.game_process = (settings.get("game_process") or "").lower()
        self.enabled = bool(live)
        self.port = port
        self.pages = pages
        self.log = log
        self.mono = mono or time.monotonic
        self.launcher = launch
        self.monitors = winutil.monitors
        self._lk = threading.Lock()
        self._cancel = threading.Event()
        self._thread = None
        self._opening = False            # an opener is deciding; cleared in its own last locked step
        self._game = False
        self._gone_at = None
        self._own = None                 # {"pid", "created", "name", "opened" (wall clock), "label"}
        self._close_due = None           # (mono) when WM_CLOSE goes out
        self._check_due = None           # (mono) when to look whether the process is gone
        self._check_rec = None           # the record that look is for (a newer window may be _own by then),
                                         # with "asked" and "until" (mono) and "posted" (windows asked) since T215
        self.browser_windows = winutil.visible_window_count    # T215 seam: visible windows of some processes, or None
        self._close_due_wall = None
        self._last = "nothing yet" if self.enabled else "not in a replay"
        self._last_at = None
        self.ticket = ticket             # stage 4b-C: the terminal's ticket for a window it opens, or None
        self.drop_ticket = drop_ticket   # stage 4b-C: forgets a ticket no launch carried, or None
        self.hold = hold                 # stage 4b-C: is the terminal in use (a due close waits), or None
        self._held_due = None            # the _close_due a hold set: held while _close_due is still this
        self._on_event = on_event        # stage R3: the recorder's marks (`_event`), or None
        self.event_errors = 0            # ... an on_event that raised (counted, nothing else)
        self._hold_fault_said = False
        self.orientation = orientation   # T059: the page's Layout setting, live (a function), or None
        self._orientation_fault_said = False
        # Stage L1: closing with the RSI Launcher (`launcher_seen`).
        self.with_launcher = w.get("close_with_launcher") is True
        self.launcher_windows = winutil.visible_window_count   # seam: visible windows of some processes, or None
        self._close_why = "game"         # what the close set is for, in its notes: "game" or "launcher"
        self._l_seen = False             # this service has seen the launcher running
        self._l_armed = False            # seen since its last exit: an absence now can be an exit
        self._l_running = None           # the last look found one (None before any look)
        self._l_last_seen = None         # (mono) the last look that found it
        self._l_last_look = None         # (mono) the last look, whatever it found (T191: when the next is due)
        self._l_exited = None            # (wall clock) its last exit
        self._l_close = False            # it exited while the game ran or an opener decided: the next close is at once
        self._l_bare_since = None        # (mono) its processes have shown no visible window since
        self._l_bare_said = False        # the line for that stretch is written
        # Plan T452: the launcher's close goes to the dashboard's browser found by its profile folder
        # (`_found`), whoever opened it; the RSI Launcher's name, for the name fences there.
        lname = w.get("launcher_process")
        self.launcher_name = ((launcher_name if isinstance(launcher_name, str) else
                               (lname if isinstance(lname, str) and lname else config.LAUNCHER_PROCESS)) or "").lower()
        self._fence_said = False         # line F written (once per GameWindow)
        self._unfound_said = set()       # the kinds of "could not be told" lines written (once each)
        # ... and the wait on the launcher's processes (`EndWatch`): made only with close_with_launcher in
        # a live instance, else None (as tests set it where they hand `launcher_seen` made-up ids).
        self.on_launcher_end = on_launcher_end   # the service's wake-up (`Service._launcher_ended`), or None
        self.end_watch = (EndWatch(self._launcher_end, log, game=self.game_process, launcher=self.launcher_name)
                          if self.with_launcher and self.enabled else None)
        # T1243: the dashboard's window during the game: said, and brought back when it was minimized.
        self.watch = WindowWatch(w.get("restore_during_game", True) is True, self.game_process, self._watched, log,
                                 on_event=self._event)
        # Stage LW: the watch on the launcher's window after a game quit (`LauncherWatch`), given by
        # the service; `status()` shows it as `after_quit`, and `stop()` ends a watch that runs.
        self.after_quit = None

    # -------------------------------------------------------------- what the service calls

    def game_started(self, restart=False):
        """The game process appeared (`restart`: the service started with the game running, which
        opens nothing unless `OPEN_AT_SERVICE_START`)."""
        if self.enabled:
            self.watch.begin()                         # T1243
        with self._lk:
            self._game = True
            self._gone_at = None
            if self._close_due is not None:
                self._close_due = self._close_due_wall = None
                self._note("the game is back: the window stays open")
            self._l_close = False                      # stage L1: the game back keeps the window, as for any close
            if not self.enabled or self.with_game == "off":
                return
            if restart and not OPEN_AT_SERVICE_START:
                self._note("the service started with the game already running: it opens the window only when it sees "
                           "the game start (the shortcut opens it now)")
                return
            if self._opening:
                return
            self._opening = True
            self._thread = threading.Thread(target=self._open_for_game, args=(restart,), name="scdash-window",
                                            daemon=True)
            try:
                self._thread.start()
            except RuntimeError:
                self._opening = False
                raise

    def game_ended(self):
        """The game process has gone: the window it opened closes `close_after` minutes later."""
        self.watch.end()                               # T1243: the window is the user's from here on
        with self._lk:
            self._game = False
            self._gone_at = self.mono()
            self._schedule_close()
            if not self._opening:
                self._l_close = False                  # stage L1: used by the close above, or nothing to close

    def tick(self):
        """One turn of the main loop: a close that is due, and the looks after it (each second, at
        most 15 s). Fast: a look and a close each take a snapshot or two of the process table and
        one pass over the top-level windows. T1243: and, while the game runs, a look at the window
        every 2 s (`WindowWatch.tick`)."""
        mono = self.mono()
        self.watch.tick(mono)
        with self._lk:
            close = self._close_due is not None and mono >= self._close_due and not self._game
            held = False
            why = self._close_why                      # stage L1: "game" or "launcher", for the notes
            if close:
                held = self._held_due is not None and self._close_due == self._held_due   # a hold that goes on
                self._close_due = self._close_due_wall = self._held_due = None
            look = None
            if self._check_due is not None and mono >= self._check_due:
                # The look is for the window the close went to, whatever is recorded now: a new
                # window opened inside the 15 s is another record (T037).
                look, self._check_due, self._check_rec = self._check_rec, None, None
        if look:
            self._look_after_close(look, mono)
        if close and why == "launcher":
            # Plan T452: the dashboard's browser found by its profile folder, whoever opened it, else the
            # window this run opened, else nothing (L3). T447: never held; its line says the terminal.
            rec = self._found()
            if rec is None:
                with self._lk:
                    rec = dict(self._own) if self._own else None
            if rec is None:
                with self._lk:
                    self._note("no dashboard window is open: nothing was closed after the RSI Launcher's exit")
                return
            self._close(rec, why, in_use=self._in_use_now())
            return
        if close:
            with self._lk:
                rec = dict(self._own) if self._own else None
            if rec:
                if self.hold is not None and self._in_use():   # stage 4b-C: not under a conversation
                    with self._lk:
                        if not self._game and self._close_due is None:
                            self._close_due = self._held_due = mono + self.HOLD_SECONDS
                            self._close_due_wall = time.time() + self.HOLD_SECONDS
                            if not held:
                                self._note("the game has exited, but the terminal is in use: the window stays open")
                                self._event("window close held")
                    return
                self._close(rec, why)

    def _in_use(self):
        """Stage 4b-C: `hold()`, a fault counting as yes (a window left open harms nothing; one
        closed under a conversation does), logged once."""
        try:
            return bool(self.hold())
        except Exception:                              # noqa: BLE001 - see above
            if not self._hold_fault_said:
                self._hold_fault_said = True
                self.log.exception("window: the terminal's busy check failed: the window is kept open")
            return True

    def _in_use_now(self):
        """T447: whether the terminal is in use, for the line of the close the RSI Launcher's exit
        makes, which no busy terminal holds (the user's decision of 2026-12-07: a conversation there
        can be picked up again with /resume). False with no `hold`; a `hold()` that raises is not
        known, False here too (the line then says nothing of the terminal), logged once as
        `_in_use` logs it. Only yes or no reaches the line: never what was typed."""
        if self.hold is None:
            return False
        try:
            return bool(self.hold())
        except Exception:                              # noqa: BLE001 - the close goes ahead whatever it says
            if not self._hold_fault_said:
                self._hold_fault_said = True
                self.log.exception("window: the terminal's busy check failed: the window closes with the RSI "
                                   "Launcher all the same")
            return False

    def next_due(self):
        """(mono) the next moment `tick()` has something to do, or None."""
        with self._lk:
            due = [t for t in (self._close_due if not self._game else None, self._check_due) if t is not None]
        return min(due) if due else None

    def stop(self):
        """The service is stopping: a wait in the opener ends, and so does a watch after a quit
        (stage LW) and the wait on the launcher's end (plan T452). Nothing is closed."""
        self._cancel.set()
        if self.after_quit is not None:
            self.after_quit.stop()
        if self.end_watch is not None:
            self.end_watch.stop()

    def status(self):
        """The `window` block of `/api/status`."""
        with self._lk:
            own = dict(self._own) if self._own else None
            opening = self._opening
            close_due = self._close_due_wall
            last, last_at = self._last, self._last_at
            held = self._held_due is not None and self._close_due == self._held_due    # stage 4b-C
            launcher = ({"seen": self._l_seen, "running": self._l_running,             # stage L1
                         "exited": iso(self._l_exited) if self._l_exited else None}
                        if self.with_launcher and self.enabled else None)
        if launcher is not None:                       # plan T452: the handles the wait holds
            launcher["watched"] = self.end_watch.status()["watched"] if self.end_watch is not None else 0
        alive = False
        if own:
            try:
                alive = _same_process(own, winutil.process_table()) is not None
            except Exception:                          # noqa: BLE001 - status never fails over this
                alive = False
        return {"with_game": self.with_game, "close_after_game_minutes": self.close_after,
                "follows_game": self.enabled and self.with_game != "off", "opening": opening,
                "own": ({"pid": own["pid"], "name": own["name"], "opened": iso(own["opened"])} if own else None),
                "own_open": alive, "close_due": iso(close_due) if close_due else None,
                "last": hide_home(last), "last_at": iso(last_at) if last_at else None, "held": held,
                "launcher": launcher, "watch": self.watch.status(),                       # T1243
                "after_quit": self.after_quit.status() if self.after_quit is not None else None}   # stage LW

    # -------------------------------------------------------------- inside

    def _event(self, what, fields=None):
        """Stage R3, the session recorder: `on_event(what, fields)` with a fixed word and fixed words or
        numbers, from whatever thread made the mark. Guarded: a raise is counted in `event_errors` and
        changes nothing this class does."""
        cb = self._on_event
        if cb is None:
            return
        try:
            cb(what, fields or {})
        except Exception:                        # noqa: BLE001 - a mark never changes what this does
            self.event_errors += 1

    def _note(self, text):
        """The last decision, in words (for `status`), and one line in the log: the line first, so
        whoever sees the decision in `status` finds it in the log too."""
        self.log.info("window: %s", text)
        self._last, self._last_at = text, time.time()

    def _schedule_close(self, from_opener=False):
        if self._game:
            return
        if not from_opener and self._opening:
            return                                     # the opener sets it when it is done (it sees the game gone)
        if self._l_close:                              # stage L1: the launcher exited before: at once, whatever the delay
            # Plan T452 (F6): with or without a window of its own; `tick()` finds the dashboard's window.
            self._l_close = False
            self._close_due, self._close_due_wall, self._close_why = self.mono(), time.time(), "launcher"
            self._note("the game is not running, and the RSI Launcher has exited: the dashboard window, if one is "
                       "open, is asked to close now")
            return
        if self._own is None:
            return
        if self.close_after <= 0:
            return
        base = self._gone_at if self._gone_at is not None else self.mono()
        self._close_why = "game"
        self._close_due = base + self.close_after * 60.0
        self._close_due_wall = time.time() + (self._close_due - self.mono())
        self._note("the game has exited: the window it opened (%s, pid %d) is asked to close at %s"
                   % (self._own["label"], self._own["pid"], _clock(self._close_due_wall)))

    def _where_for_game(self):
        """Where a window opened with the game goes, from the displays Windows reports now
        (`placement`). With "side", only a display besides the main one that has the side
        monitor's size (`SIDE_SIZES`) will do: a second display of another size can be the one the
        game is on (the side monitor made Windows' main display, the game on a 4K screen beside
        it), and full screen there would cover the game (T037; the user's words: "only on a side
        display"). `Refused` with the reason when there is none. `open` by hand does not ask this:
        the user chose to open the window."""
        mons = list(self.monitors() or [])
        if self.with_game == "side":
            prim = _primary(mons)
            others = [m for m in mons if m is not prim]
            if not others:
                raise Refused('with_game is "side" with one display')
            if not any(_size(m["bounds"]) in SIDE_SIZES for m in others):
                raise Refused('with_game is "side", and no display besides the main one has the side monitor\'s size '
                              '(%s; found %s)' % (" or ".join("%dx%d" % s for s in sorted(SIDE_SIZES, reverse=True)),
                                                  ", ".join("%dx%d" % _size(m["bounds"]) for m in others)))
        return placement(mons, layout=self._layout())

    def _layout(self):
        """T059: the page's Layout setting as the service holds it now (`orientation()`), or None
        ("Follow the window") when there is no function, it raises (logged once: a window of
        today's shape harms nothing) or gives a word that is not a forced layout."""
        if self.orientation is None:
            return None
        try:
            return forced_layout(self.orientation())
        except Exception:                              # noqa: BLE001 - see above
            if not self._orientation_fault_said:
                self._orientation_fault_said = True
                self.log.exception("window: the Layout setting could not be read: a window on the main screen "
                                   "is landscape, as for \"Follow the window\"")
            return None

    def _open_for_game(self, restart):
        try:
            self._open_for_game_inner(restart)
        except Exception as e:                         # noqa: BLE001 - a thread of its own: log it, never raise
            with self._lk:
                self._note("could not open the window (%s)" % e.__class__.__name__)
            self.log.exception("window: the opener failed")
        finally:
            with self._lk:
                if self._opening:                      # a way out that did not settle it (an early return, an error)
                    self._opening = False
                    if not self._game:
                        self._schedule_close(from_opener=True)
                        self._l_close = False          # stage L1: used by that close, or nothing to close

    def _open_for_game_inner(self, restart):
        why = "the service started with the game running" if restart else "the game started"
        try:
            first = self._where_for_game()             # a first look; open_window looks again at the launch
        except Refused as e:
            with self._lk:
                self._note("%s, and %s: the window was not opened" % (why, e))
            return
        browser = find_browser(self.browser_setting)
        if browser is None:
            with self._lk:
                self._note("the game started, but no browser was found (%s): the window was not opened"
                           % ("window.browser %r" % self.browser_setting if self.browser_setting else "neither Edge nor Chrome"))
            return
        try:
            profile = profile_dir(self.profile_setting, live=self.live_dir)
        except Refused as e:
            with self._lk:
                self._note("the window was not opened: %s" % e)
            return
        made, ticket = [], None
        if self.ticket is not None:                    # stage 4b-C: remember the ticket made, to drop it below

            def ticket():
                made.append(self.ticket())
                return made[-1]
        res = open_window(browser, profile, "http://127.0.0.1:%d/" % self.port(), self.pages, self.retry_ms,
                          self._where_for_game, say=lambda text: self.log.info("window: %s", text),
                          max_pages=self.max_pages, launcher=self.launcher, cancel=self._cancel, ticket=ticket)
        if made and not res["ticket"] and self.drop_ticket is not None:
            try:
                self.drop_ticket(made[-1])             # on no command line started: gone now, not in two minutes
            except Exception:                          # noqa: BLE001 - it expires all the same
                self.log.exception("window: the terminal's ticket could not be dropped")
        place = res.get("place") or first
        label = browser_label(browser)
        with self._lk:
            self._opening = False
            out = res["outcome"]
            if out == "opened" and res["owned"]:
                self._own = {"pid": res["pid"], "created": res["created"], "name": res["name"],
                             "opened": time.time(), "label": label}
                self._note("%s: opened the window (%s, pid %d). %s" % (why, label, res["pid"], describe(place, label)))
                self._event("window opened")
            elif out == "opened":
                self._note("%s: started %s (pid %d), but the window is not its own (the launch was handed to a "
                           "browser already running from the profile, or it ended): it will not be closed by the "
                           "service" % (why, label, res["pid"]))
            elif out == "already_open":
                self._note("%s: the window is already open (%s connected)" % (why, _plural(res["pages"])))
            else:
                self._note("%s: the window was not opened (%s): %s" % (why, out, res["text"]))
            if not self._game:
                # The game went while the opener was deciding: the close counts from when it went.
                self._schedule_close(from_opener=True)
                self._l_close = False                  # stage L1: used by that close, or nothing to close

    def _is_own(self, rec):
        """Under the lock: is `rec` the window this run opened (`_own`: the same pid and creation time)?"""
        own = self._own
        return (own is not None and own.get("pid") == rec.get("pid") and own.get("created") is not None
                and rec.get("created") is not None and abs(own["created"] - rec["created"]) < 0.001)

    @staticmethod
    def _which(rec, own):
        """`<W>` of plan T452 §4.6: the window it opened, or the dashboard window it found open."""
        return "%s (%s, pid %d)" % ("the window it opened" if own else "the dashboard window it found open",
                                    rec["label"], rec["pid"])

    def _close(self, rec, why="game", in_use=False):
        """WM_CLOSE to the window it opened, or (the launcher's close, plan T452) to the dashboard's
        browser found by its profile folder (`why`: "game" or "launcher"). `in_use` (T447, the
        launcher's close alone): the terminal was in use, and the line says so. `_own` is forgotten
        only for its own record (F6)."""
        with self._lk:
            own = self._is_own(rec)
        table = winutil.process_table()
        if _same_process(rec, table) is None:
            with self._lk:
                if self._is_own(rec):
                    self._own = None
                self._note("the window's browser (pid %d) is gone, or its id now belongs to another program: "
                           "nothing to close" % rec["pid"])
            return
        name = (rec.get("name") or "").lower()
        if rec["pid"] == os.getpid() or name == self.game_process or (self.launcher_name and name == self.launcher_name):
            with self._lk:
                if self._is_own(rec):
                    self._own = None
                self._note("refused to close pid %d: %s" % (rec["pid"], "it is not a browser this service started"
                                                            if own else "it is not the dashboard's browser"))
            return
        n = winutil.close_windows(rec["pid"], verify=lambda: _same_process(rec, winutil.process_table()) is not None)
        with self._lk:
            asked = self.mono()
            self._check_due = asked + min(self.CLOSE_LOOK_SECONDS, self.CLOSE_CHECK_SECONDS)
            self._check_rec = dict(rec, asked=asked, until=asked + self.CLOSE_CHECK_SECONDS, posted=n, own=own)
            self._note("asked %s to close: WM_CLOSE to %d window%s, %s"
                       % (self._which(rec, own), n, "" if n == 1 else "s",
                          ("after the RSI Launcher exited" + (", with the terminal in use" if in_use else ""))
                          if why == "launcher" else "%g min after the game exited" % self.close_after))
            self._event("window close asked", {"why": "launcher" if why == "launcher" else "game", "windows": n,
                                               "own": bool(own), "in_use": bool(in_use and why == "launcher")})

    # -------------------------------------------------------------- stage L1: the RSI Launcher

    def launcher_seen(self, pids, waited=False):
        """Stage L1: one look at the process list, the game check's own
        snapshot, found these processes with the launcher's name (`pids`; empty: none). Nothing with
        `close_with_launcher` off, or in a replay. Plan T452: the exit is the first look that finds
        none after a look that found one (the two looks 5 s apart that rode through a restart of the
        launcher, review T170 F3 and T191, are gone: DECISIONS TL-13); it is taken once
        (`_launcher_exited`; `waited`: this look is the one the wait on the launcher's end asked for);
        a look that finds one again undoes it (`_launcher_back`) and arms the next. Before the lock,
        the wait (`end_watch`) is given the ids found, or let go when none was found. Fast: with a
        launcher running, one pass over the top-level windows (`launcher_windows`, 0.17 ms median
        measured by review T170), for the line LAUNCHER_BARE_SECONDS gives."""
        if not self.with_launcher or not self.enabled:
            return
        pids = tuple(pids or ())
        ew = self.end_watch
        if ew is not None:
            try:
                if pids:
                    ew.watch(pids)                     # outside the lock: opens and one snapshot
                else:
                    ew.clear()
            except Exception:                          # noqa: BLE001 - the wait is an aid; the looks decide
                self.log.exception("window: the wait for the RSI Launcher's end could not take this look")
        shown = None
        if pids:
            try:
                shown = self.launcher_windows(pids)    # outside the lock: EnumWindows
            except Exception:                          # noqa: BLE001 - only for the line below; never stops the look
                shown = None
        mono = self.mono()
        with self._lk:
            self._l_running = bool(pids)
            self._l_last_look = mono
            if pids:
                if not self._l_armed:
                    self._launcher_back()
                self._l_seen = self._l_armed = True
                self._l_last_seen = mono
                self._launcher_bare(shown, len(pids), mono)
                return
            self._l_bare_since, self._l_bare_said = None, False
            if not self._l_armed:
                return                                 # never seen by this service, or its exit already taken
            self._l_armed = False                      # plan T452: one look without it is the exit
            self._l_exited = time.time()
            self._launcher_exited(waited)

    def launcher_armed(self):
        """Plan T452: the launcher was seen and its exit not taken (a look that finds none now is its
        exit). The service then makes its whole process check in that turn, the game first."""
        with self._lk:
            return bool(self.with_launcher and self.enabled and self._l_armed)

    def launcher_look_due(self):
        """Stage L1 (T191): when (`mono`) the service makes its next look for the launcher, between
        its game checks if need be, or None: no look is wanted (the setting off, a replay, the
        launcher not seen, or its exit taken: the game check's looks alone then, which see it come).
        While it is armed: LAUNCHER_LOOK_SECONDS after the last look, whatever it found. Plan T452:
        these looks are the fallback; the wait on the launcher's end (`end_watch`) asks for a look as
        its last process ends."""
        if not self.with_launcher or not self.enabled:
            return None
        with self._lk:
            if not self._l_armed or self._l_last_look is None:
                return None
            return self._l_last_look + self.LAUNCHER_LOOK_SECONDS

    def _launcher_end(self):
        """Plan T452: the wait saw the launcher's last watched process end (from its thread, or from
        `watch()` in the main loop): the service is asked for a look now. Nothing else."""
        cb = self.on_launcher_end
        if cb is not None:
            cb()

    def _launcher_back(self):
        """Under the lock: the launcher running again after an exit was taken. That exit is undone
        (decision 2, and review T170's F1): a close still waiting for the game's exit (`_l_close`),
        or one its exit set that `tick()` has not made yet (a busy terminal held it until T447), is
        dropped, with one note; the
        window then follows the game's own rule again (the delay after its exit, when it has
        exited)."""
        if self._l_close:
            self._l_close = False
            self._note("the RSI Launcher is running again: the window is no longer closed at the game's exit")
        elif self._close_due is not None and self._close_why == "launcher":
            self._close_due = self._close_due_wall = self._held_due = None
            self._note("the RSI Launcher is running again: the close its exit set is dropped")
            self._schedule_close()                     # the game's own close, from when the game exited

    def _launcher_exited(self, waited=False):
        """Under the lock: the launcher's exit, taken once. One mark, `launcher gone` with `waited`
        (the look was the one the wait asked for), and one note, `the RSI Launcher has exited: ...`.
        Plan T452: with or without a window of its own (`tick()` finds the dashboard's window when
        the close is made, `_found`)."""
        self._event("launcher gone", {"waited": bool(waited)})
        if self._game:
            self._l_close = True
            self._note("the RSI Launcher has exited: the game still runs, so the dashboard window, if one is open, "
                       "is asked to close as soon as the game exits")
        elif self._opening:
            self._l_close = True
            self._note("the RSI Launcher has exited: the window being opened is asked to close once the opener is done")
        else:
            replaced = self._close_due is not None
            self._close_due, self._close_due_wall, self._close_why = self.mono(), time.time(), "launcher"
            self._note("the RSI Launcher has exited: the dashboard window, if one is open, is asked to close now%s"
                       % (", in place of the close set for the game's exit" if replaced else ""))

    def _watched(self):
        """T1243: the dashboard's browser for `WindowWatch`: the one this run started while its process is
        still that one, else the one found by its profile folder (no line for one that is not told)."""
        with self._lk:
            own = dict(self._own) if self._own else None
        if own and _same_process(own, winutil.process_table()) is not None:
            return own
        return self._found(say=False)

    def _found(self, say=True):
        """Plan T452 (DECISIONS TL-13): the dashboard's window found by its profile folder, whoever
        opened it, asked for at the moment the launcher's close is made, never stored (T1243: `WindowWatch`
        keeps the record while the window is open, and judges its process again before it acts). A record
        `{"pid", "created", "name", "label", "found": True}` only when, in this order: the profile
        folder setting is not refused; the folder is not fenced (`profile_fenced`: then nothing is
        looked up at all, line F once); exactly one process owns Chromium's singleton window for it
        (`winutil.profile_browser`, the one caller); one snapshot of the process table lists that id
        with a creation time; and its name is neither the game's nor the launcher's. Anything else is
        None, with one line per kind (none for "nothing found", and none at all with `say` false).
        Outside the lock: a lookup and a snapshot."""
        try:
            folder = profile_dir(self.profile_setting, live=self.live_dir)
        except Exception:                              # noqa: BLE001 - Refused, or anything that is not a folder
            self._unfound("the profile folder setting is refused", say)
            return None
        if profile_fenced(folder, live=self.live_dir):
            if say and not self._fence_said:
                self._fence_said = True
                self.log.info("window: %s", FENCE_LINE)
            return None
        pids = winutil.profile_browser(folder)
        if not pids:
            return None
        if len(pids) != 1:
            self._unfound("two processes claim it", say)
            return None
        row = next(((p, n, c) for p, n, c in winutil.process_table() if p == pids[0]), None)
        if row is None or row[2] is None:
            self._unfound("its process is not in the process list", say)
            return None
        name = (row[1] or "").lower()
        if not name or name == self.game_process or name == self.launcher_name:
            self._unfound("it has the game's or the launcher's name", say)
            return None
        return {"pid": row[0], "created": row[2], "name": row[1], "label": browser_label(row[1]), "found": True}

    def _unfound(self, why, say=True):
        """One line per kind (`why`, fixed words) of a dashboard browser that could not be told by its
        profile folder: only a window this service opened is closed then."""
        if not say or why in self._unfound_said:
            return
        self._unfound_said.add(why)
        self.log.info("window: the dashboard's browser could not be told from its profile folder (%s): only a window "
                      "this service opened is closed", why)

    def _launcher_bare(self, shown, n, mono):
        """Under the lock (review T166, finding 8): the launcher's processes (`n`) show no visible
        window (`shown` 0; None: not known, nothing changes). After LAUNCHER_BARE_SECONDS of that,
        one line, once per such stretch: a launcher in the tray, or a helper process that stays after
        a quit, counts as running, and no exit is seen while it does. A window shown again ends the
        stretch."""
        if shown is None:
            return
        if shown:
            self._l_bare_since, self._l_bare_said = None, False
            return
        if self._l_bare_since is None:
            self._l_bare_since = mono
        if not self._l_bare_said and mono - self._l_bare_since >= LAUNCHER_BARE_SECONDS:
            self._l_bare_said = True
            self.log.info("window: the RSI Launcher has shown no window for %d s, but %d process%s of its name still "
                          "run%s: the launcher counts as running (in the tray, or a process that stays after a quit), "
                          "so its exit is seen only once none is left",
                          mono - self._l_bare_since, n, "" if n == 1 else "es", "s" if n == 1 else "")

    def _look_after_close(self, rec, mono):
        """One look after a close (T215): gone is the browser's process gone, or, when WM_CLOSE went
        to at least one window, its process showing no visible top-level window. Not gone and
        CLOSE_CHECK_SECONDS not yet up: the next look CLOSE_LOOK_SECONDS later, unless a newer close
        has taken the looks over. A window count that fails tells nothing (its process still can)."""
        still = _same_process(rec, winutil.process_table()) is not None
        if still and rec.get("posted"):
            try:
                shown = self.browser_windows((rec["pid"],))
            except Exception:                          # noqa: BLE001 - only for an earlier line; never stops the look
                shown = None
            if shown == 0:
                still = False
        with self._lk:
            if still and mono < rec["until"]:
                if self._check_due is None:            # else a newer close took the looks over (T037)
                    self._check_due = min(mono + self.CLOSE_LOOK_SECONDS, rec["until"])
                    self._check_rec = rec
                return
            if self._is_own(rec):
                self._own = None
            own = rec.get("own", True)                 # plan T452: a found record's words
            if still:
                self._note("%s still runs %g s after the close request: left alone"
                           % ("the browser it opened (%s, pid %d)" % (rec["label"], rec["pid"]) if own
                              else "the browser of " + self._which(rec, False), self.CLOSE_CHECK_SECONDS))
            else:
                self._note("%s has closed, %.1f s after the close request"
                           % (self._which(rec, own), mono - rec["asked"]))
                self._event("window closed", {"after_s": round(mono - rec["asked"], 1)})


# ---------------------------------------------------------------------------- T1243: the window during the game

PROGRAM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.()+-]{0,59}\.exe", re.IGNORECASE)   # a program's bare file name
OTHER_PROGRAM = "another program"      # said for a name PROGRAM_RE does not take (never a path, a title or a URL)
WATCH_MARKS = frozenset({"window minimized", "window covered", "window shown", "window brought back",
                         "window left down"})          # the recorder's words for this block (`GameWindow._event`)


class WindowWatch:
    """T1243 (DECISIONS WN-11): what becomes of the dashboard's window while the game runs, said in the
    log and the session's recording, and the window brought back when it was minimized. Asked for by the user after the
    window vanished in the middle of a session on Dec 29, 2026, with nothing to say why; their word: "Come back
    by itself". `GameWindow` owns one, tells it when the game starts and ends (`begin`, `end`), and gives it each turn
    of the main loop (`tick`). With the game not running it looks at nothing: the window is the user's.

    - **The look**, every LOOK_SECONDS: `winutil.dashboard_look` of the browser's process, read only. The browser is
      the one the service started, else the one that runs from the dashboard's profile folder (`find`,
      `GameWindow._watched`), looked for at most every FIND_SECONDS while there is none. Its windows are found afresh by
      its process at each look, so a handle Windows gave to another program is never taken for the dashboard's.
    - **What is said**, each change once: "minimized" at once, with the program in front; "covered" once a
      cover has lasted STEADY_SECONDS, with the program over the window (the Start menu and a notification are gone
      sooner), and again when another program has taken its place for as long; "shown" again. A program is its bare file name.
      The first look that finds the window shown says nothing.
    - **Coming back**, with `window.restore_during_game`: minimized at every look for STEADY_SECONDS, and the game's
      process in the snapshot just read, `winutil.bring_back` is asked once, and not again before the window was seen up.
      Minimized again at most AGAIN_SECONDS after it was asked, it stays down for the rest of this run of the game (kept
      in memory: a restarted service starts afresh). A display that is gone, or one the game is on, is waited out: asked again every FIND_SECONDS.
      A covered window is never touched.

    Never raises, and never waits on the browser. Main loop only; `status()` reads values that are replaced whole."""

    LOOK_SECONDS = 2.0
    STEADY_SECONDS = 5.0           # minimized this long: brought back; covered this long: said
    AGAIN_SECONDS = 60.0           # minimized again this soon after it came back: left down for this run of the game
    FIND_SECONDS = 10.0            # the browser is looked for, and a way back that was not there tried again, this often
    AFTER_SECONDS = 0.5            # the first look after a way back was asked for

    def __init__(self, restore, game_process, find, log, on_event=None):
        self.restore = restore
        self.game_process = game_process
        self.find = find
        self.log = log
        self.on_event = on_event or (lambda what, fields: None)
        self._fault_said = False
        self._said = None              # the last change said: (state, program or None, since when (wall))
        self._game = False
        self._reset()

    def _reset(self):
        """A run of the game starts, or ends."""
        self._next = self._find_at = 0.0
        self._known = None             # (state, program) said in this run, or seen shown at the first look
        self._known_since = 0.0        # (mono) since when
        self._back_at = None           # (mono) the last time Windows took the request to bring it back
        self._left = False             # minimized again too soon: left down for the rest of this run
        self._forget()

    def _forget(self):
        """No window is watched: none is open, or it cannot be told any more."""
        self._rec = None
        self._up = False               # seen not minimized since "minimized" was last said
        self._asked = None             # `bring_back`'s word, once asked: not again until the window was seen up
        self._drop_spell()

    def _drop_spell(self):
        self._state = None             # what the last look saw, unbroken since _since; None: nothing
        self._hwnd = self._since = self._since_wall = None
        self._by_pid = self._by = self._by_since = self._by_wall = None
        self._try_at = 0.0
        self._words = set()            # the reasons said in this spell

    # -------------------------------------------------------------- what GameWindow calls

    def begin(self):
        self._reset()
        self._game = True

    def end(self):
        self._reset()
        self._game = False

    def tick(self, mono):
        if not self._game or mono < self._next:
            return
        self._next = mono + self.LOOK_SECONDS
        try:
            self._look(mono)
        except Exception:                              # noqa: BLE001 - an aid: the window's own rules go on without it
            self._forget()
            if not self._fault_said:
                self._fault_said = True
                self.log.exception("window: the look at the dashboard's window failed")

    def status(self):
        said = self._said
        return {"restore": self.restore, "state": said[0] if said else None, "by": said[1] if said else None,
                "at": iso(said[2]) if said else None, "left_down": self._left}

    # -------------------------------------------------------------- inside

    def _look(self, mono):
        if self._rec is None:
            if mono < self._find_at:
                return
            self._find_at = mono + self.FIND_SECONDS
            self._rec = self.find()
            if self._rec is None:
                return
        look = winutil.dashboard_look(self._rec["pid"])
        if look is None:                               # it cannot be told: nothing goes on "in a row" over it
            self._drop_spell()
            return
        if look["state"] == "none":                    # closed, or the browser has ended
            self._forget()
            return
        if look["state"] != self._state or look["hwnd"] != self._hwnd:
            if not self._new_spell(look, mono):
                return
        elif look["state"] == "covered" and look["by"] != self._by_pid:
            by = self._program(look["by"], winutil.process_table())
            self._by_pid = look["by"]
            if by != self._by:                         # another program, not another window of the same one
                self._by, self._by_since, self._by_wall = by, mono, time.time()
        if self._state == "minimized":
            self._minimized(mono)
            return
        self._up, self._asked = True, None
        (self._shown if self._state == "shown" else self._covered)(mono)

    def _new_spell(self, look, mono):
        """The window looks otherwise than at the last look. False, and nothing is watched any more, when the browser is
        not the process it was (one snapshot, which names the program too)."""
        table = winutil.process_table()
        if _same_process(self._rec, table) is None:
            self._forget()
            return False
        self._drop_spell()
        self._state, self._hwnd, self._since, self._since_wall = look["state"], look["hwnd"], mono, time.time()
        self._by_pid, self._by = look["by"], self._program(look["by"], table)
        self._by_since, self._by_wall = self._since, self._since_wall
        return True

    @staticmethod
    def _program(pid, table):
        """The bare file name of the process `pid`, OTHER_PROGRAM for one that is not in the snapshot or whose name is
        not one, None for no process."""
        if not pid:
            return None
        name = next((n for p, n, _c in table if p == pid), None) or ""
        return name if PROGRAM_RE.fullmatch(name) else OTHER_PROGRAM

    def _say(self, state, by, since, wall, text, fields):
        self.log.info("window: %s", text)
        self._known, self._known_since, self._said = (state, by), since, (state, by, wall)
        self.on_event("window " + state, fields)

    def _shown(self, mono):
        if self._known is None:
            self._known, self._known_since = ("shown", None), mono
        elif self._known[0] != "shown":
            after = mono - self._known_since
            self._say("shown", None, mono, time.time(), "shown again, %.0f s after it was %s" % (after, self._known[0]),
                      {"after_s": round(after, 1)})

    def _covered(self, mono):
        again = self._known is not None and self._known[0] == "covered"
        if again and self._known[1] == self._by:
            return
        since, wall = (self._by_since, self._by_wall) if again else (self._since, self._since_wall)
        if mono < since + self.STEADY_SECONDS:
            self._next = min(self._next, since + self.STEADY_SECONDS)
            return
        self._say("covered", self._by, since, wall, "covered by %s since %s" % (self._by, _clock(wall)),
                  {"by": self._by, "for_s": round(mono - since, 1)})

    def _minimized(self, mono):
        if self._up or self._known is None or self._known[0] != "minimized":
            self._say("minimized", self._by, mono, self._since_wall,
                      "minimized during the game, with %s in front" % (self._by or "no other window"), {"by": self._by})
            if self._up and self._back_at is not None and mono - self._back_at <= self.AGAIN_SECONDS and not self._left:
                self._left = True
                self.log.info("window: minimized again %.0f s after it was brought back: it stays down for the rest of "
                              "this run of the game", mono - self._back_at)
                self.on_event("window left down", {"after_s": round(mono - self._back_at, 1)})
            self._up = False
        if not self.restore or self._left:
            return
        if self._asked is not None:
            if self._asked == "asked" and mono - self._back_at >= self.LOOK_SECONDS:
                self._once("still", "still minimized %.0f s after it was asked to come back: left alone"
                           % (mono - self._back_at))
            return
        due = max(self._since + self.STEADY_SECONDS, self._try_at)
        if mono < due:
            self._next = min(self._next, due)
            return
        self._bring_back(mono)

    def _bring_back(self, mono):
        """Ask for the window once (`winutil.bring_back`), with one fresh snapshot: the browser is still the
        process it was, and the game's process is still there."""
        table = winutil.process_table()
        if _same_process(self._rec, table) is None:
            self._forget()
            return
        game = [p for p, n, _c in table if (n or "").lower() == self.game_process]
        if not game:                                   # it has just gone: the window is the user's
            return
        word = winutil.bring_back(self._hwnd, self._rec["pid"], game)
        if word in ("asked", "failed"):
            self._asked = word
            if word == "asked":
                self._back_at, self._next = mono, mono + self.AFTER_SECONDS
            self.log.info("window: minimized for %.0f s with the game running: %s", mono - self._since,
                          "asked to come back where it was, without the focus" if word == "asked" else
                          "Windows did not take the request to bring it back, and it is left alone")
            self.on_event("window brought back", {"ok": word == "asked"})
            return
        self._try_at = mono + self.FIND_SECONDS
        if word == "no display":
            self._once(word, "it stays minimized: the display it would come back to is not there now (looked at again "
                             "every %.0f s)" % self.FIND_SECONDS)
        elif word == "over the game":
            self._once(word, "it stays minimized: it would come back over the game, on the game's own display")

    def _once(self, key, text):
        if key not in self._words:
            self._words.add(key)
            self.log.info("window: %s", text)


# ---------------------------------------------------------------------------- stage LW: the launcher's window after a quit

# Stage LW (the user's answer of 2026-12-02; amended after review T166, finding 1, and
# by the lead after T172's probe). After a game quit the RSI Launcher comes back to the front with the
# focus on Launch, so a stray spacebar starts the game again. The service asks its main window to
# close (WM_CLOSE, a click on its X), once per quit it read live in the log, and only while that
# window is the foreground window: the cost the user accepted is that every quit closes the launcher,
# a quit meant to relaunch too.
QUIT_FRESH_SECONDS = 10.0          # a quit read more than this after its log time (UTC) is a catch-up: not acted on
QUIT_AHEAD_SECONDS = 2.0           # a quit time more than this ahead of the wall clock is not believed either
AFTER_QUIT_WATCH_SECONDS = 20.0    # the watch ends this long after the quit's log time
AFTER_QUIT_LOOK_SECONDS = 0.25     # one look (a process snapshot and one EnumWindows pass) this often
AFTER_QUIT_GAME_GONE_SECONDS = 1.0  # no process of the game's name for this long before a post
AFTER_QUIT_LINES = 20              # at most this many lines of one watch in service.log


class LauncherWatch:
    """Stage LW: the RSI Launcher's main window after a game quit.

    `quit_read(t)`: the service read a quit of the session it follows, live (the game followed, past
    the first read), whose log time is `t` (UTC seconds). In a live instance only (an explicit check:
    a replay never starts one), and only when `t` is at most QUIT_FRESH_SECONDS before the wall clock
    (`time.time`, never a replay's clock), a watch starts in a thread of its own, in place of one that
    runs; the main loop never waits on it. Each look, every AFTER_QUIT_LOOK_SECONDS, is one read-only
    `winutil.launcher_look`; the watch ends AFTER_QUIT_WATCH_SECONDS after the quit.

    With `window.close_launcher_after_quit` true it posts once, through
    `winutil.close_launcher_window`, when in one look: no process has the game's name, and none has
    for AFTER_QUIT_GAME_GONE_SECONDS; the foreground window is one of the launcher's main windows and
    is not minimized. Then the watch ends. A game process that was not there at its first look (the
    game started again) ends it at once, with nothing posted. A post the fresh look of
    `close_launcher_window` refuses (the window left the front in between) posts nothing and the
    watch goes on. With the setting false (the code's default) it looks all the same and posts
    nothing: its lines show the user's next quit as it happens.

    What it saw goes to the log, read only, whatever the setting: one line at its start, one per
    change of what a look sees (seconds since the quit; a game process or not; the launcher running
    or not; its main windows shown; what is in the front), never a title, and one at its end: at most
    AFTER_QUIT_LINES in all. `status()` is `{"watching", "last"}` (`window.after_quit` in
    `/api/status`). Seams: `look`, `mono`, `wall`, and the four seconds as attributes."""

    WATCH_SECONDS = AFTER_QUIT_WATCH_SECONDS
    LOOK_SECONDS = AFTER_QUIT_LOOK_SECONDS
    GAME_GONE_SECONDS = AFTER_QUIT_GAME_GONE_SECONDS
    FRESH_SECONDS = QUIT_FRESH_SECONDS

    def __init__(self, settings, live, log, launcher, game, mono=None, wall=None, on_event=None):
        w = settings.get("window") if isinstance(settings.get("window"), dict) else {}
        self.post = w.get("close_launcher_after_quit") is True
        self.enabled = bool(live)
        self.launcher = launcher if isinstance(launcher, str) else ""
        self.game = game if isinstance(game, str) else ""
        self.log = log
        self.mono = mono or time.monotonic
        self.wall = wall or time.time
        self.look = winutil.launcher_look      # seam: the read-only look
        self._lk = threading.Lock()
        self._watch = None                     # the watch that runs: {"n", "cancel", "thread"}
        self._n = 0                            # watches started
        self._last = "nothing yet" if self.enabled else "not in a replay"
        self._on_event = on_event              # stage R3: the recorder's marks (`_event`), or None
        self.event_errors = 0                  # ... an on_event that raised (counted, nothing else)

    def _event(self, what, fields=None):
        """Stage R3, the session recorder: `on_event(what, fields)` with a fixed word and fixed words or
        numbers, from whatever thread made the mark. Guarded: a raise is counted in `event_errors` and
        changes nothing this class does."""
        cb = self._on_event
        if cb is None:
            return
        try:
            cb(what, fields or {})
        except Exception:                        # noqa: BLE001 - a mark never changes what this does
            self.event_errors += 1

    # -------------------------------------------------------------- what the service calls

    def quit_read(self, quit_t):
        """A quit read in the log just now (see the class). True when a watch started."""
        if not self.enabled:                   # live only, whatever the caller checked
            return False
        try:
            t = float(quit_t)
        except (TypeError, ValueError):
            return False
        age = self.wall() - t
        if not math.isfinite(age) or age > self.FRESH_SECONDS or age < -QUIT_AHEAD_SECONDS:
            self._say(None, "a game quit was read %s its time in the log: not acted on, the launcher's window is "
                            "left alone" % ("%.1f s after" % age if math.isfinite(age) and age > 0
                                            else "with a time ahead of this PC's clock in"))
            return False
        if not self.launcher.strip() or not self.game.strip() or self.launcher.strip().lower() == self.game.strip().lower():
            self._say(None, "a game quit was read, but window.launcher_process is the game's own name (or empty): "
                            "the launcher's window is left alone")
            return False
        with self._lk:
            if self._watch is not None:
                self._watch["cancel"].set()    # one watch at a time: the newer quit replaces it
            self._n += 1
            cancel = threading.Event()
            th = threading.Thread(target=self._run, args=(self._n, t, age, cancel), name="scdash-after-quit",
                                  daemon=True)
            self._watch = {"n": self._n, "cancel": cancel, "thread": th}
            try:
                th.start()
            except RuntimeError:
                self._watch = None
                raise
        return True

    def stop(self):
        """The service is stopping: a watch that runs ends at its next look. Nothing is posted."""
        with self._lk:
            w = self._watch
        if w is not None:
            w["cancel"].set()

    def status(self):
        """`{"watching": a watch runs, "last": its last line, in words}`."""
        with self._lk:
            w = self._watch
            return {"watching": bool(w is not None and w["thread"].is_alive() and not w["cancel"].is_set()),
                    "last": self._last}

    # -------------------------------------------------------------- inside

    def _say(self, n, text):
        """One line in the log (`window: after the quit: ...`); `status()`'s `last` when it is the
        newest watch's (or no watch's)."""
        self.log.info("window: after the quit: %s", text)
        with self._lk:
            if n is None or n == self._n:
                self._last = text

    def _run(self, n, quit_t, age, cancel):
        try:
            self._watch_loop(n, quit_t, age, cancel)
        except Exception:                              # noqa: BLE001 - a thread of its own: log it, never raise
            self.log.exception("window: the watch after the quit failed")
            self._say(n, "the watch failed (the error is logged): nothing more is posted")
        finally:
            with self._lk:
                if self._watch is not None and self._watch["n"] == n:
                    self._watch = None

    @staticmethod
    def _seen(look):
        """What one look saw, in words without the time: a change of the words is a line."""
        if look is None:
            return "the process list or the windows could not be read"
        wins = look["windows"]
        front = next((w for w in wins if w["foreground"]), None)
        if front is not None:
            front_words = "the launcher's main window%s" % (", minimized" if front["minimized"] else "")
        else:
            front_words = "another window" if look["foreground"] else "no window"
        return ("game process %s; launcher %s; %d main window%s of it shown; in the front: %s"
                % ("running" if look["game_pids"] else "gone", "running" if look["launcher_pids"] else "not running",
                   len(wins), "" if len(wins) == 1 else "s", front_words))

    def _watch_loop(self, n, quit_t, age, cancel):
        start = self.mono()
        end = start + max(0.0, self.WATCH_SECONDS - max(0.0, age))
        said, dropped = [0], [0]

        def say(text, last=False):
            # At most AFTER_QUIT_LINES in all, one kept for the last line.
            if said[0] >= AFTER_QUIT_LINES - (0 if last else 1):
                dropped[0] += 1
                return
            said[0] += 1
            self._say(n, text)

        def finish(text):
            more = " (%d more change%s not written)" % (dropped[0], "" if dropped[0] == 1 else "s") if dropped[0] else ""
            say(text + more, last=True)

        say("a game quit read %.1f s after its time in the log: watching the RSI Launcher's window for %.0f s; %s"
            % (max(0.0, age), end - start,
               "it is asked to close once it is in the front" if self.post
               else "window.close_launcher_after_quit is off, so nothing is posted"))
        first_game = None                      # the game's processes at the first readable look (the quitting one)
        gone_since = None                      # (mono) no game process since
        seen = None
        why = "the launcher's main window never came to the front"
        while not cancel.is_set():
            now = self.mono()
            if now >= end:
                finish("%.0f s after the quit: nothing was posted (%s)" % (self.wall() - quit_t, why))
                return
            look = self.look(self.launcher, self.game)
            words = self._seen(look)
            if words != seen:
                seen = words
                say("+%.2f s: %s" % (self.wall() - quit_t, words))
            if look is None:
                gone_since = None              # not known: the game's absence starts again at a readable look
            else:
                game = set(look["game_pids"])
                if first_game is None:
                    first_game = game
                elif game - first_game:
                    finish("+%.2f s: a game process started during the watch: nothing is posted"
                           % (self.wall() - quit_t))
                    return
                if game:
                    gone_since = None
                    why = "the game process still ran"
                elif gone_since is None:
                    gone_since = now
                front = next((w for w in look["windows"] if w["foreground"]), None)
                if not game and front is not None and not front["minimized"] and now - gone_since >= self.GAME_GONE_SECONDS:
                    if not self.post:
                        finish("+%.2f s: the launcher's main window is in the front, the game gone %.2f s; "
                               "window.close_launcher_after_quit is off, so nothing is posted"
                               % (self.wall() - quit_t, now - gone_since))
                        return
                    posted, words = winutil.close_launcher_window(self.launcher, self.game, front["hwnd"])
                    if posted:
                        self._event("launcher post")
                        finish("+%.2f s: asked the RSI Launcher's main window to close: %s" % (self.wall() - quit_t, words))
                        return
                    why = "the last try was refused: %s" % words
            cancel.wait(self.LOOK_SECONDS)
        finish("the watch ended before its time (a newer quit, or the service stopping): nothing more is posted")


# ---------------------------------------------------------------------------- plan T452: the wait on the launcher's end

END_WATCH_MAX = 62                 # handles held at most (the wake event makes 63, under WaitForMultipleObjects' 64)
END_WATCH_REMEMBER = 256           # ids remembered at most (signaled, refused, or not kept), each opened no more
END_WATCH_JOIN_SECONDS = 5.0       # stop(): the thread is waited for this long at most
ACCESS_DENIED = 5


class EndWatch:
    """Plan T452 §4.3 (DECISIONS TL-13): a wait on the RSI Launcher's processes, so that the look that
    takes its exit is made as its last process ends, not a poll later. The handles decide nothing:
    the process table alone says the launcher is gone; a handle only asks for a look (`on_end()`).

    `watch(pids)` (the main loop, after each look that found the launcher's processes): each id not
    held and not remembered is opened with `api.open_to_wait` (SYNCHRONIZE only), outside the lock; one
    `table()` snapshot after the opens; a handle is kept only if that snapshot lists its id under the
    launcher's name (any case) and that name is not the game's (an id cannot be reused while a handle
    to it is open, so that row is the process the handle holds). A handle not kept is closed by
    `watch()` before it returns, and its id remembered. An open refused with access denied: the id
    remembered, counted in `refused`, one line for the first since the last `clear()`. Any other
    failure, or an id not kept: that process has ended; if nothing is held when `watch()` is done,
    `on_end()` is called once, by `watch()`. Nothing with the launcher's name empty or the game's, after
    `stop()`, or once the thread has died. At most END_WATCH_MAX held; never 0, 4 or this process.

    Remembered ids (at most END_WATCH_REMEMBER) are skipped by every later `watch()`; an id a later
    `watch()` is not given is forgotten, and all are at `clear()`. So each id is opened at most once
    while it stays listed, and causes at most one `on_end()`: a process that ended but stays listed,
    or one that can never be opened, is left to the looks by the clock instead of a look loop.

    One thread, `scdash-launcher-end` (a daemon), waits with no time-out on the wake event and the held
    handles (`api.wait_any`, its own list: the event first, then a copy of the held set taken under the
    lock) and reads the index it gets back against that list. **One rule for handles:** a handle leaves
    the held set once, under the lock, and is closed once, by whoever took it out, never while a wait on
    it is pending. The thread takes a signaled handle out (if the held set still holds it under that id)
    and closes it after its wait; when that empties the held set it writes line E and calls `on_end()`.
    With the thread running, `clear()` and `stop()` move what they take out to a to-close list and set
    the wake event; the thread closes that list before its next wait and in its last step. With no
    thread running they close what they took out themselves. A wait that fails, or any raise in the
    thread: logged once with the traceback, everything closed, the watch dead for this run (the looks
    by the clock go on). `on_end()` is never called by `clear()` or `stop()`, always outside the lock;
    a raise in it is logged and changes nothing.

    Seams: `table` (the process table), `api` (`open_to_wait`, `new_event`, `set_event`, `wait_any`,
    `close_wait`: the `winutil` module by default), `mono`."""

    def __init__(self, on_end, log, game="", launcher="", table=None, api=None, mono=None):
        self.on_end = on_end
        self.log = log
        self.game = (game or "").lower() if isinstance(game, str) else ""
        self.launcher = (launcher or "").lower() if isinstance(launcher, str) else ""
        self.table = table or winutil.process_table
        self.api = api or winutil
        self.mono = mono or time.monotonic
        self._lk = threading.Lock()
        self._held = {}                  # pid -> handle (the held set)
        self._remembered = {}            # pid -> True, in the order remembered (signaled, failed, refused, not kept)
        self._to_close = []              # handles taken out while the thread runs: it closes them
        self._event = None               # the wake event (made with the thread, closed by its last step)
        self._running = False            # the thread runs: set when started, cleared in its last locked step
        self._thread = None
        self._stopped = False
        self._dead = False               # the thread died or could not start: nothing more for this run
        self._refused = 0                # opens refused (access denied) since the last clear()
        self._refused_said = False
        self._signaled = 0               # handles signaled since the held set was last empty
        self._first_signal = None        # (mono) the first of them
        self._fail_said = False
        self._start_error = None         # what the last failed _start() raised, for _failed

    # -------------------------------------------------------------- what the window calls

    def watch(self, pids):
        """One look found these ids under the launcher's name (see the class)."""
        me = os.getpid()
        with self._lk:
            if self._stopped or self._dead or not self.launcher or self.launcher == self.game:
                return
            given = {p for p in (pids or ()) if isinstance(p, int) and not isinstance(p, bool)}
            for p in [p for p in self._remembered if p not in given]:
                del self._remembered[p]
            room = END_WATCH_MAX - len(self._held)
            todo = [p for p in sorted(given) if p not in self._held and p not in self._remembered
                    and p > 0 and p != winutil.SYSTEM_PID and p != me][:max(0, room)]
        if not todo:
            return
        opened, ended, refused = [], [], []
        for p in todo:
            try:
                handle, err = self.api.open_to_wait(p)
            except Exception:                          # noqa: BLE001 - an open that raises is an open that failed
                handle, err = None, -1
            if handle:
                opened.append((p, handle))
            elif err == ACCESS_DENIED:
                refused.append(p)
            else:
                ended.append(p)
        kept = []
        if opened:
            try:
                rows = {pid: (name or "").lower() for pid, name, _c in self.table()}
            except Exception:                          # noqa: BLE001 - nothing can be told: nothing is kept
                rows = {}
            for p, handle in opened:
                name = rows.get(p)
                if name and name == self.launcher and name != self.game:
                    kept.append((p, handle))
                else:
                    self._close(handle)                # never in the held set, never waited on
                    ended.append(p)
        say_refused, late, start_failed = None, [], None
        with self._lk:
            for p in ended + refused:
                self._remember(p)
            if refused:
                self._refused += len(refused)
                if not self._refused_said:
                    self._refused_said, say_refused = True, refused[0]
            if self._stopped or self._dead:
                late = [h for _p, h in kept]
            elif kept:
                for p, handle in kept:
                    self._held[p] = handle
                if self._running:
                    self.api.set_event(self._event)    # the thread takes the new set
                else:
                    if not self._start():
                        start_failed = self._start_error
                        late = list(self._held.values())
                        self._held.clear()
            call = bool(ended) and not self._held and not self._stopped
        for handle in late:
            self._close(handle)
        if say_refused is not None:
            self.log.info("window: the RSI Launcher's process %d could not be opened to wait for its end (access "
                          "denied): it is looked for every 5 s instead", say_refused)
        if start_failed is not None:
            self._failed(start_failed)
        if call:
            self._call_end()

    def clear(self):
        """A look found no process of the launcher's name: every handle given up, every id forgotten.
        Nothing is called."""
        with self._lk:
            if self._stopped:
                return
            out = list(self._held.values())
            self._held.clear()
            self._remembered.clear()
            self._refused, self._refused_said = 0, False
            self._signaled, self._first_signal = 0, None
            if self._running:
                self._to_close.extend(out)
                if out:
                    self.api.set_event(self._event)
                out = []
        for handle in out:
            self._close(handle)

    def stop(self):
        """The service is stopping: the thread ends (joined for at most END_WATCH_JOIN_SECONDS), every
        handle is closed, and a later `watch()` opens nothing."""
        with self._lk:
            self._stopped = True
            out = list(self._held.values())
            self._held.clear()
            th = self._thread
            if self._running:
                self._to_close.extend(out)
                self.api.set_event(self._event)
                out = []
        for handle in out:
            self._close(handle)
        if th is not None and th is not threading.current_thread():
            th.join(END_WATCH_JOIN_SECONDS)

    def status(self):
        """`{"watched": handles held, "refused": opens refused since the last clear()}`."""
        with self._lk:
            return {"watched": len(self._held), "refused": self._refused}

    # -------------------------------------------------------------- inside

    def _remember(self, pid):
        """Under the lock: `pid` is not opened again while it stays listed."""
        self._remembered.pop(pid, None)
        self._remembered[pid] = True
        while len(self._remembered) > END_WATCH_REMEMBER:
            del self._remembered[next(iter(self._remembered))]

    def _close(self, handle):
        try:
            self.api.close_wait(handle)
        except Exception:                              # noqa: BLE001 - a close that fails changes nothing here
            pass

    def _start(self):
        """Under the lock: the wake event and the thread. False when either cannot be made (the event,
        if made, closed again); the error is kept in `_start_error` for `_failed`."""
        try:
            self._event = self.api.new_event()
        except Exception as exc:                       # noqa: BLE001 - see _failed
            self._event = None
            self._dead = True
            self._start_error = exc
            return False
        self._running = True
        th = threading.Thread(target=self._run, name="scdash-launcher-end", daemon=True)
        try:
            th.start()
        except Exception as exc:                       # noqa: BLE001 - see _failed
            self._running = False
            self._dead = True
            self._close(self._event)
            self._event = None
            self._start_error = exc
            return False
        self._thread = th
        return True

    def _failed(self, exc):
        """Logged once, with the traceback of `exc` (the error the wait, the thread or its start raised:
        each caller hands it the error it caught, so the line is never written from outside an
        `except` with nothing to show): the watch is dead for this run, the looks go on."""
        if self._fail_said:
            return
        self._fail_said = True
        self.log.error("window: the wait for the RSI Launcher's end failed: its exit is seen by the looks, "
                       "every 5 s", exc_info=(type(exc), exc, exc.__traceback__))

    def _call_end(self):
        try:
            self.on_end()
        except Exception:                              # noqa: BLE001 - logged, the watch goes on
            self.log.exception("window: the wake-up after the RSI Launcher's end failed")

    def _run(self):
        try:
            while True:
                with self._lk:
                    closing, self._to_close = self._to_close, []
                    stopped = self._stopped
                    items = list(self._held.items())
                    event = self._event
                for handle in closing:                 # taken out by clear() or stop(): this thread closes them
                    self._close(handle)
                if stopped:
                    break
                listed = [event] + [h for _p, h in items]
                i = self.api.wait_any(listed)
                if i is None or i == 0:
                    continue                           # the wake event: take the set afresh
                pid, handle = items[i - 1]
                took, last, n, first = False, False, 0, None
                with self._lk:
                    if self._held.get(pid) == handle:
                        del self._held[pid]
                        self._remember(pid)
                        took = True
                        now = self.mono()
                        if self._first_signal is None:
                            self._first_signal = now
                        self._signaled += 1
                        if not self._held:
                            last, n, first = True, self._signaled, now - self._first_signal
                            self._signaled, self._first_signal = 0, None
                if took:
                    self._close(handle)
                if last:
                    self.log.info("window: the RSI Launcher's last process ended (%d watched, the first of them %.1f s "
                                  "before the last): looking now", n, first)
                    self._call_end()
        except Exception as exc:                       # noqa: BLE001 - a thread of its own: log it, never raise
            with self._lk:
                self._dead = True
            self._failed(exc)
        finally:
            with self._lk:
                self._running = False
                rest = list(self._held.values()) + self._to_close
                self._held.clear()
                self._to_close = []
                event, self._event = self._event, None
            for handle in rest:
                self._close(handle)
            if event is not None:
                self._close(event)


# ---------------------------------------------------------------------------- plan T627: the taskbar identity
# The window's taskbar identity (AppUserModelID) is read, never set and never computed (dashboard/
# DECISIONS.md WN-9): Edge gives its app window an id of its own making, `app_identity` reads it from
# the open window (`winutil.window_app_ids`), and `scdash.py shortcut` writes the same string on the
# shortcut (`winutil.write_shortcut(app_id=)`), so a button pinned from the shortcut and the running
# window are one taskbar button. `taskbar_state` says whether they are, for `status`. `icon_link` is the
# page's icon line: the window itself shows the page's icon, the pinned button the shortcut's `.ico`.

ICON_TYPE = "image/x-icon"
ICON_LINE = '<link rel="icon" type="%s" href="data:%s;base64,%%s">' % (ICON_TYPE, ICON_TYPE)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
NO_WINDOW = "no window is open"
TASKBAR_LABEL = "Taskbar   "                      # as `status` lines up its labels ("Frames    ")
WHERE_WORDS = {"Desktop": "the Desktop shortcut", "the repo": "the repo's shortcut", "pinned": "the pinned shortcut"}


def icon_link(ico_bytes, sizes=(16, 32)):
    """The page's icon line for an `.ico` file's bytes: one `<link rel="icon" type="image/x-icon"
    href="data:image/x-icon;base64,...">` whose image is an ICO holding exactly the frames of
    `sizes`, in that order, each frame's own bytes unchanged (stage P's form g: Edge's 16 pixel window
    icon is then the hand-drawn 16 frame, with a 32 frame for a display at 200 %). Pure.

    ValueError when the bytes are not an ICO (its 6-byte head, its directory, a frame outside the
    file), a size is missing from it (or `sizes` is empty, or a size is not a whole number from 1 to
    256), or a frame asked for is not a PNG. A size held twice: the first frame of it."""
    import base64
    import struct
    if not isinstance(ico_bytes, (bytes, bytearray, memoryview)):
        raise ValueError("not an ICO: %s, not bytes" % type(ico_bytes).__name__)
    data = bytes(ico_bytes)
    if len(data) < 6:
        raise ValueError("not an ICO: %d bytes" % len(data))
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or kind != 1 or count < 1 or len(data) < 6 + 16 * count:
        raise ValueError("not an ICO: its head or directory does not fit")
    frames = {}
    for i in range(count):
        w, _h, _colors, _res, _planes, _bpp, size, off = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        if size < 1 or off < 6 + 16 * count or off + size > len(data):
            raise ValueError("not an ICO: frame %d lies outside the file" % i)
        frames.setdefault(w or 256, data[off:off + size])
    sizes = tuple(sizes)
    if not sizes:
        raise ValueError("no size asked for")
    for s in sizes:
        if isinstance(s, bool) or not isinstance(s, int) or not 1 <= s <= 256:
            raise ValueError("a size is a whole number from 1 to 256, not %r" % (s,))
        if s not in frames:
            raise ValueError("the ICO has no %d pixel frame" % s)
        if not frames[s].startswith(PNG_SIGNATURE):
            raise ValueError("the %d pixel frame is not a PNG" % s)
    head = struct.pack("<HHH", 0, 1, len(sizes))
    off = 6 + 16 * len(sizes)
    entries, blobs = b"", b""
    for s in sizes:
        blob = frames[s]
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(blob), off + len(blobs))
        blobs += blob
    return ICON_LINE % base64.b64encode(head + entries + blobs).decode("ascii")


def app_identity(profile):
    """The taskbar identity of the app window running from the browser profile folder `profile`:
    the processes `winutil.profile_browser(profile)` finds, their visible windows' ids by
    `winutil.window_app_ids`. Returns {"app_id": str or None, "windows": int, "hwnd": int or None,
    "why": str}:

    - exactly one distinct non-empty id among the windows: that id, and the first window that has it
      (windows without an id beside it are counted, not chosen);
    - no window: `app_id` None and `why` NO_WINDOW;
    - windows, none with an id that could be read, or two or more distinct ids (a second kind of
      window is open in that profile): `app_id` None and `why` saying which, with the counts. It
      never chooses between ids.

    Read only, never raises: Windows that cannot be read is a `why`. Under the tests' variable
    (`FENCE_ENV`) the default profile folder, the user's real dashboard window's, is never looked up
    (`profile_fenced`)."""
    out = {"app_id": None, "windows": 0, "hwnd": None, "why": ""}
    try:
        if profile_fenced(profile):
            out["why"] = FENCE_LINE
            return out
        pids = winutil.profile_browser(profile)
        if not pids:
            out["why"] = NO_WINDOW
            return out
        found = winutil.window_app_ids(pids)
    except Exception as e:                             # noqa: BLE001 - a fault is a reason, never a raise
        out["why"] = "Windows could not be read (%s)" % type(e).__name__
        return out
    if found is None:
        out["why"] = "Windows could not be read (its window list)"
        return out
    out["windows"] = len(found)
    if not found:
        out["why"] = NO_WINDOW
        return out
    ids = []
    for w in found:
        if w.get("app_id") and w["app_id"] not in ids:
            ids.append(w["app_id"])
    if len(ids) == 1:
        out["app_id"] = ids[0]
        out["hwnd"] = next(w["hwnd"] for w in found if w.get("app_id") == ids[0])
    elif not ids:
        out["why"] = "%s open, none with a taskbar id that could be read" % _plural(len(found), "window")
    else:
        out["why"] = ("%d different taskbar ids on %s: a second kind of window is open in that profile"
                      % (len(ids), _plural(len(found), "window")))
    return out


def _shortcut_words(s):
    """One shortcut in words: "the Desktop shortcut", "the repo's shortcut", "the pinned shortcut
    (SC Dashboard.lnk)"."""
    words = WHERE_WORDS.get(s.get("where"), "a shortcut")
    if s.get("where") == "pinned" and s.get("path"):
        words += " (%s)" % Path(str(s["path"])).name
    return words


def _id_words(s):
    return "has the id %s" % s["app_id"] if s.get("app_id") else "has no id"


def taskbar_state(identity, shortcuts):
    """Whether the open window and the shortcuts make one taskbar button, for `status`. Pure.
    `identity` is `app_identity`'s answer; `shortcuts` a list of {"where": "Desktop" | "the repo" |
    "pinned", "path": str, "app_id": str or None}. Returns {"state", "text"}, the text the whole
    `Taskbar` line (TASKBAR_LABEL first):

    - `one`: the window's id is known, every shortcut carries it, and one is pinned ("one button");
    - `unpinned`: as `one`, with nothing pinned ("not pinned yet", and how to pin);
    - `two`: the window's id is known and a shortcut carries another id or none ("two buttons", which
      shortcut, and the cure: `shortcut --desktop`, unpin the old button, pin again). A pinned
      shortcut with another id is always `two`, never `one`;
    - `closed`: no window is open (`why` NO_WINDOW): "the window is not open", each shortcut's id;
    - `unknown`: anything else (two ids in the profile, a window without one, Windows not read, the
      tests' fence): the `why`."""
    identity = identity if isinstance(identity, dict) else {}
    shortcuts = [s for s in (shortcuts or []) if isinstance(s, dict)]
    app_id = identity.get("app_id")
    why = identity.get("why") or ""
    pinned = [s for s in shortcuts if s.get("where") == "pinned"]
    if not app_id:
        if why == NO_WINDOW:
            each = "; ".join("%s %s" % (_shortcut_words(s), _id_words(s)) for s in shortcuts)
            return {"state": "closed", "text": TASKBAR_LABEL + "the window is not open; " +
                    (each if each else "no shortcut was found") + "."}
        return {"state": "unknown", "text": TASKBAR_LABEL + "not known: %s." % (why or "Windows could not be read")}
    off = [s for s in shortcuts if s.get("app_id") != app_id]
    if off:
        cure = ("Run `shortcut --desktop`, unpin the old button, pin again." if pinned
                else "Run `shortcut --desktop`, then pin the Desktop shortcut.")
        return {"state": "two", "text": TASKBAR_LABEL + "two buttons: the window's id is %s, %s. %s" % (
            app_id, ", ".join("%s %s" % (_shortcut_words(s), _id_words(s)) for s in off), cure)}
    if pinned:
        return {"state": "one", "text": TASKBAR_LABEL + "one button: the window and %s share the id %s." % (
            ", ".join(_shortcut_words(s) for s in pinned), app_id)}
    if not shortcuts:
        return {"state": "unpinned", "text": TASKBAR_LABEL + "not pinned yet: the window's id is %s, and no shortcut "
                "was found. Run `shortcut --desktop`, then pin the Desktop shortcut." % app_id}
    return {"state": "unpinned", "text": TASKBAR_LABEL + "not pinned yet: the window's id is %s, and %s carry it. "
            "To pin: right-click the Desktop shortcut, choose Show more options, then Pin to taskbar." % (
                app_id, " and ".join(_shortcut_words(s) for s in shortcuts))}
