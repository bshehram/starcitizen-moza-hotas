# The window: its tests, the shortcut, the taskbar, a browser tab

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 4306-4529. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- The seed's tests (`test_window_seed.py`)
- The tests (`test_open.py` and the rest)
- `shortcut` (`dashboard/SC Dashboard.lnk`)
- The taskbar identity (plan T627, DECISIONS WN-9)
- Decisions to confirm
- Checked with the side monitor (T008): closing, memory, online
- Unverified until checked by hand or with the side monitor
- Left in stage 4
- A browser tab instead of the window

**The seed's tests** (T647, T649): `test_window_seed.py`, 37 tests, about 10 s, no real browser. The opener
with a recording launcher (the seed, its check, then the launch, in that order; the seed held when
the launcher was called; every launch seeds again; only the two keys and `First Run` change, a
`Default` folder left byte for byte; a `Local State` that is not JSON, a check that fails, raises or
answers oddly, a folder that cannot be made, no helper: "refused", nothing started, no ticket; a
batch problem refused first), a profile in use (no page: handed, not seeded; in use only at the
launch: not seeded; its browser ended during the wait, or a stale lock file: seeded), the fence (the
default folder with LOCALAPPDATA moved: seeded and opened; a stand-in for the real one, however
spelled, in use or not, or a real folder that cannot be worked out: refused, nothing seeded or
started; without the fence both seeded; another folder under it seeded), the user's real folder
itself (`TheRealFolder`: each spelling, each source alone, LOCALAPPDATA moved or not, refused, with the
seed and the launch replaced by recorders that touch nothing), a process started with LOCALAPPDATA
moved (`TheMovedStart`: inside the temporary folder seeded and opened; outside it, or the known
folder's, refused), the helper's loading, the service's opener
(`GameWindow._open_for_game_inner` with nothing reaching Windows: seeded before its launch; a
`Local State` with a BOM: nothing launched, no ticket, the `status` and log lines; the moved default
seeded; a stand-in for the real folder refused), and `open` as the
command against a real instance with a stand-in that records the `Local State` it found (seeded
before it started, the default moved too; not JSON: exit 1, the message, the stand-in never
started). Each rule of T649 was taken out by hand: 8 of 8 caught.

**The tests.** `test_open.py`: `open` through the CLI with a stand-in browser behind a `.cmd` (it
records its command line; `behave()` makes it hold the profile's lock file delete-on-close, as
Chromium does, connect one page and stay until released), the opener on its own with a fake
clock, placement (since T098 the whole window on the display under both readings, over 3,000
made-up pairs of displays), the browser lookup, the refusals, the net and the boxes (patched), and
the line for a launch handed to a running browser (`HandedOverLine`: `open` with every outside
call patched). T059's: `LayoutSetting` (no process: the three values on one display, the flags
against the setting with the note, a screen with no room, `drawn_at`, a second display unchanged
over the same made-up arrangements, and the default's 8,000 command lines against the digest of
the code before), `LayoutThroughOpen` (`open` with every outside call patched: the instance's
value, not the file's; unreadable values; the flags and the box; both flags refused; a second
display; no box without a flag) and two `Opening` tests against a real instance, `open` run in
the test's process with the displays given (`open_here`: a forced Portrait, a flag against a
forced Landscape), so they hold on any PC's screens. No T059 test of `open` can reach port 47826
or `dashboard/data`, whatever the code does: each gives a temporary `--data` and a port of its own,
and the patched ones also fail on a service start (T124, F2: the test of both flags once started a
service on the live port when the refusal was broken by a mutant). Each was shown to fail with its
piece taken out: 18 mutations, then 6 more for T124's fix round, all caught
(`.claude/scbot/notes/T059/mutate.py`).
`test_window_game.py`: the service in this process with the game check replaced, its displays
and launcher given, and a stand-in browser started directly (so the window belongs to the process
the service started), one pixel, off every display, `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`,
`SW_SHOWNOACTIVATE`, never activated; a second stand-in of another process with the same title
for the close tests; and an AST scan of every test file for a setting that turns `with_game` on
without naming a browser. Its `Race` class is T037's probe made tests: the service's opener
against a real `open` (test_open.py's `.cmd` stand-in) on one profile, at five offsets around the
game's start, and `open` before the game: exactly one window each time, and the service never
owns or closes one `open` started. `Uncaught`, `NotCovered` and `Findings` need no process:
everything that reaches Windows (`EnumWindows`, `PostMessageW`, the process table, the
opener) is mocked; they hold T037's tests for T007's uncaught mutations W42, U07, W40, U04 and
its N16, N25, N49, and one test per finding of the fix round (T041). T059's: `LayoutWithTheGame`
(no process: no function, a forced layout, read at each launch, a function that raises, a second
display) and two `Opening` tests through the service (the setting changed in `config.json` while
it runs gives a portrait window with "always" and one display; "side" is unchanged). Stage L1's:
`WithTheLauncher` (through the service with the stand-in window and `LauncherProbe`, a probe that
gives the launcher's ids per look: the exit closes the window once, the line and `status`; a window
`open` started is never closed; each exit closes the window of its own then open, once; T447's
`test_9`: closed with the terminal in use, the line saying so),
`LauncherExit` (no process, `_close` recorded: one look without it, never seen, fast looks over a
restart, the game running and its exit, the game back first, the launcher back (also before the
turn, the game's own close then held), the terminal in use holding nothing (T447), a pending close
replaced, an opener deciding (also across the game's exit), the close's note, off and a replay, the
line for a launcher with no window), T447's `LauncherInUse` (no process, `GameWindow`'s own `_close`
and its line: the launcher's close made with the terminal in use, the game running or not, in place
of a game's close a hold keeps, a busy check that raises; the game's close still held with the
launcher running) and `HeldWithTheGame`'s second test (through the service: the game's close held
with the launcher running), `LauncherSettings`
(the two settings, one snapshot for the game and the launcher, never a part of a name, for the game
check's look and the look alone, the window count, the first look at the start, the service off or
in a replay) and, since T191, `LauncherTiming` (through the service on a simulated clock at the
turns `_next_wait()` gives, `process_check_seconds` 10, 5, 2, 7 and 30: the window's close 5 to 10 s
after the launcher's end wherever it falls between looks, absences of 3.4, 4.0 and 4.9 s ridden
through and the next exit still in time, the game check's cadence kept, no look alone unless armed,
a failed look tried again 5 s later); `test_service.GameFence` has
the launcher's fence. Each piece was mutated (the builder's 42 mutations,
`.claude/scbot/notes/T168/mutate.py`, and review T170's own, `mutate2.py`).
Stage LW's are `test_launcher_window.py` (43 tests since T191, about 60 s; its two T191 tests,
`LauncherExitTiming`, time L1 with a real stand-in launcher process): a stand-in launcher that is a copy of
this Python under a name no other program has (beside its DLLs, with a `._pth` naming the standard
library), making the windows a test asks for (class `Chrome_WidgetWin_1` unless told otherwise, one
pixel off every display, disabled, cloaked, off the taskbar, shown with `SW_SHOWNOACTIVATE`: never
activated) and recording each `WM_CLOSE`; the foreground window is the seam
`winutil._foreground_window` (no test makes a window the foreground); a renamed PING.EXE for the
game. `TheRule` (`close_launcher_window` alone: the post, the game's name, the real foreground call,
not in the front, minimized, owned, hidden, tool, `NOACTIVATE`, `TRANSPARENT`, another class,
another process's name, a game process, two shown, the probe's toast), `TheWatch` (a fresh quit
posting once, off, old or ahead, a replay, the game through the whole watch, a game started during
it, no window, not in the front or minimized, in the front half a second after the game went, the
toast, two shown with the one listed last in the front, the watch's end counted from the quit, the lines' bound, a newer quit and a stop, a
failed look), `ThroughTheService` (a quit read live, a crash, a restart's catch-up, a late quit, the
last log at the start, a replay, the game unfollowed and an end that is not a quit (made by hand), a second quit of one session,
the wall clock against the service's, the code's default, the window's stop, the fence) and
`TheSetting`;
`test_service.NothingEndsAProcess` has the two posting functions and their one caller each (`close_windows` has
a second since plan T1194: `window.close_profile`, for `scdash.py close` and `guide_window.py close`, which Setup
runs. It ends no process either: it asks only the windows of the one process that holds the browser profile it is
given, `winutil.profile_browser`'s third caller, and the service never uses it;
`test_close_profile_asks_only_its_own_window` and `test_close.py` hold it. Since review
T176: any name beginning `PostMessage`, the closers' own bodies scanned, and `SendInput`, `keybd_event`
and `SetForegroundWindow` forbidden; since review T635 F2 also `ShowWindow` (`ShowWindowAsync` too),
`BringWindowToTop`, `SetActiveWindow` and `SwitchToThisWindow`, all of them allowed only inside
`winutil.show_window`, which nothing in scdash names, by an aliased import or an exact string either).
Mutations: `.claude/scbot/notes/T172/mutate.py`, and review T176's own. `scdash_testlib` sets `SCDASH_TEST_DESKTOP` to a temporary folder,
which `winutil.desktop_folder()` answers with, so no test can write to the real Desktop (and, for
the logon task, `SCDASH_TEST_STARTUP` and `SCDASH_SCHTASKS`: "Stage 4: the logon task" below). Since
review T635 F1 it also sets `SCDASH_TEST_PINS` and `SCDASH_TEST_REPO_SHORTCUT` to empty temporary
folders, so no test reads the user's pinned shortcuts (`winutil.taskbar_pins()`) or the checkout's own
git-ignored `dashboard/SC Dashboard.lnk` (`scdash.py`'s `_repo_shortcut_folder()`): a no-id one in
main's checkout had turned `test_identity.StatusLine`'s one button into two.

**`shortcut`** writes `dashboard/SC Dashboard.lnk` (the folder is `_repo_shortcut_folder()`, which
`status` reads too; `--folder` elsewhere, `--desktop` also on
the Desktop, from `SHGetKnownFolderPath`): target `pythonw.exe` beside the running Python,
arguments `"<repo>\dashboard\scdash.py" open`, working folder the repo root, a description, and
`dashboard/scdash.ico`. Written through the ShellLink COM object (`winutil.write_shortcut`); a
`.lnk` holds absolute paths (the Windows user name among them), so `*.lnk` is git-ignored and
`test_privacy` would catch one that is not. The user's hand-made Desktop shortcut (Edge app mode
pointed straight at port 47826, same profile folder) is replaced by the orchestrator, not by a
test: no test writes to the Desktop or to `dashboard/`.

**The taskbar identity** (plan T627, stage B1; [`DECISIONS.md`](../DECISIONS.md) WN-9). A pinned
shortcut and a window share one taskbar button only when both carry the same AppUserModelID. The
rule: **the window's id is read, never set and never computed.** Edge gives its app window an id of
its own making; `shortcut` reads it with `window.app_identity(profile)` (the processes
`winutil.profile_browser` finds for the shortcut's profile folder, which is the default data
folder's `window.profile`, because the shortcut runs `open` with no `--data`; their visible windows'
ids by `winutil.window_app_ids`, `GetValue` on each window's property store) and writes it with
`write_shortcut(app_id=)`: `Taskbar identity: <id>` and exit 0. Exactly one distinct id gives it;
no window gives `why` "no window is open"; two ids, or windows with none, give `app_id` None and a
`why`, and it never chooses. Without an id the shortcut is written with none, the reason and "Open
the window (`scdash.py open`), run `shortcut` again, then pin." are printed, and the exit code is 3.
`status` prints one `Taskbar` line in each of its three branches (`window.taskbar_state` over the
window's identity, the Desktop shortcut, the repo's, and every pinned `.lnk` in `User
Pinned\TaskBar` whose arguments run this `scdash.py open`): `one button`, `not pinned yet`, `two
buttons` (with which shortcut and the cure), `the window is not open`, or `not known: <why>`; a fault
while reading is `Taskbar   could not be read (<kind>)`, and never changes the exit code. Not in
`--json`. Under the tests' `SCDASH_TEST_NO_GAME` the default profile folder is never looked up
(`profile_fenced`), so a test's `shortcut` exits 3 and its `status` line reads `not known`. The page's
icon line is `window.icon_link` of `scdash.ico` (an ICO of the 16 and 32 PNG frames, unchanged, as a
`data:image/x-icon` address: the form stage P saw sharpest), written by `make_icon.py`; the browser
asks the server for nothing (SV-7 untouched). Tests: `tests/test_identity.py` (30 tests, about 2 s:
the id on a real `.lnk` in a temp folder, the ids of a stand-in process's own windows, one pixel off
every display, tool windows, cloaked, never activated, the five states, the icon line against the
committed `.ico`, the two commands). Not yet seen: the pinned button and the open window as one button
on the real taskbar (stage R).

**Decisions to confirm** (made in this slice): a tab does not count as the window (the profile
test above); the reconnect wait; the window below normal priority; `--main`; the custom icon
rather than Edge's (`make_icon.py`); "already open" from the shortcut is a message box, not
bringing the window to the front (that would need finding the window by its title; not done).

**Checked with the side monitor** (T008, 2026-11-30, the game not running; its notes and scripts
are in `.claude/scbot/notes/T008/`):

- **Closing [seen]:** `winutil.close_windows(pid)` on real app windows of scratch profiles (22
  closes in T008's results, 5 of them a browser holding two windows) posted 1 to 3 `WM_CLOSE`; each browser ended within 0.25
  to 0.5 s, its lock file was gone within 0.5 s, and no process with the profile in its command
  line was left. `--disable-background-mode` was not needed. The user's profile has no
  background-mode setting either; its own window was not closed in the test.
- **Memory [seen]:** the window's whole tree (8 processes) had 117 MB private working set on Now
  and 130 to 132 MB on the rig reference (a scratch profile's window, full screen on the side,
  150 s each), the user's own window 130 to 140 MB over 335 s; private bytes 294 to 338 MB.
  The build's budget is 250 MB.
- **Online [seen]:** a fresh profile held TCP 443 connections to four outside addresses (listed
  in T008's notes; not in Windows' DNS cache, so their names were not read) from about 10 s to
  2 min after its start, and none later; the user's long-used profile had none over 335 s (only
  127.0.0.1:47826). Both bound UDP 5353 (mDNS).

**Unverified until checked by hand or with the side monitor** (each is also in "Only the user can
check", at the top of this file):

- With the game in front: that the window the service opens takes neither focus nor stick input
  (stage 4). Nothing in `launch()` is about focus (no start-up show state). **[seen
  2026-11-30, T008, the game not running: started from the crew's shell, every window took the
  foreground, from another Edge window and from a plain Tk window, also with a `SW_SHOWNOACTIVATE`
  start-up state, so that is not the remedy. The Tk window, started the same way, took it too:
  that shell's processes may set the foreground, and nothing is shown about the service under
  the Task Scheduler.]** The case with the game in front was seen in stage 5 **[seen 2026-12-02,
  the lead's foreground log]**: the window the service opened at 8:00:58 held the foreground for
  under a second, the game took it back in the same second and held it to the log's end (8:14:05),
  and the user, hands off at launch, noticed nothing ("What is still open"). The harder case, a
  service started mid-flight, opens nothing by itself since T041 (`OPEN_AT_SERVICE_START`): check
  that case before switching it on.
- The second display: full screen in landscape (the side monitor stood in portrait, where it was
  seen): the user's check. Whether a full-screen window follows a rotation made while it is open
  is not checked, by the user's choice (2026-11-30). Whether Chromium reads the
  switches in physical or scaled pixels (above).
- Pinning the shortcut to the taskbar, and the message box under pythonw (the tests patch it).

**Left in stage 4:** the user's checks above (full screen in landscape, a service started mid-flight; the game in front at launch was seen on 2026-12-02). The logon task was
installed for real on 2026-11-28 ("Stage 4: the logon task" below).

### A browser tab instead of the window

The user uses a plain tab on the main screen until the side monitor arrives (2026-11-28). Nothing
in the server or the page assumes the app window: a typed address or a bookmark sends
`Sec-Fetch-Site: none`, which every route accepts, and the page sizes itself from the viewport
(the frame is `100vw` by `100vh` unless a layout is forced on a window of the other shape: "The
frame" below). What differs [read from the code and the
browsers' documented behavior, not tried in a tab yet]:

- **The RSI Launcher's exit never closes a tab** (T452, DECISIONS TL-13): its close goes to the
  browser that runs from the dashboard's own profile folder (`window.profile`), and a tab in the
  user's everyday browser runs from another, so it is never found (line L3 when no window is open).
- **A link to the dashboard clicked on another site** (an artifact page, a document) sends
  `Sec-Fetch-Site: cross-site` and gets a 403 JSON answer: the guard refuses it on every route.
  Open it by typing the address or from a bookmark. Letting a top-level navigation to `/` through
  would be a change to the reviewed guard: a decision, not made here.
- **Tabs count against `max_pages` (4).** Each open dashboard tab holds one stream; a fifth gets a
  503 and the "No connection" banner, retrying every 5 s. Chromium also allows about six
  connections per address across all tabs of a profile, so many dashboard tabs can stall even
  the page's own requests.
- **A tab in the background is throttled** (timers to once a second, and to once a minute after
  five minutes hidden; Edge's sleeping tabs can freeze it). The clocks are computed from
  `Date.now()`, so they are right again the moment the tab is shown, and the stream reconnects by
  itself if the browser dropped it. Exempting `127.0.0.1` from sleeping tabs in Edge's settings
  avoids the freeze.
- **The viewport is smaller than the screen** by the browser's own bars (about 130 px of
  1080), and the user's extensions run in the page and can read it, token included.
  The page's builders captured it at tab sizes too (1920x950, 2560x1300, 1280x720, 820x1000 and
  a 4K tab, headless), and a window of 3000x1700 or more is zoomed 1.5 as a whole ("The page
  (stage 3)" below).
