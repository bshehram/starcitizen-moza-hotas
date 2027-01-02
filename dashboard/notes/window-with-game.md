# The window with the game, and during the game

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 3930-4024, 4257-4305. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

The section's heading, "Stage 4: the window", and how a window is opened are in `window-open.md`.

Sections:

- The window with the game (`window.GameWindow`): settings, opening, ownership, closing, held while the terminal is in use
- The ticket of a window it opens; status
- The window during the game (T1243; `window.WindowWatch`): the look, what is said, coming back, the setting, tests

**The window with the game** (`window.GameWindow`; the service calls it from `start_reading`,
`_game_appeared`, `_game_gone`, `_tick`, `_next_wait`, `status` and its stop):

- **Settings** (`window` in `data/config.json`, read when the service starts): `with_game` is
  `"off"` (the code's default: hundreds of tests start a stand-in game, and each would start Edge
  on the user's screen), `"side"` (open only on a display besides the primary that has the side
  monitor's size, `window.SIDE_SIZES`, 1920x1080 either way up; otherwise one log line and
  nothing opened) or `"always"` (also on the main screen with one display). Until T041, "side"
  took any second display: with the side monitor as Windows' main display and the game on a 4K
  screen beside it, the window went full screen on the 4K screen, over the game (T037 finding
  1). `open` by hand still takes any second display: the user chose to open it. An unknown word
  is `"off"` with a note. `close_after_game_minutes`: 5 by default, 0 never, allowed 0 to 240. A
  bad key in a settings block takes its own default with a note and keeps the rest of the block
  (`config._check`); before, the whole block took its defaults. A key a block does not have
  (`"with_gmae"`) is ignored with a note, as one at the top level is; before T041 it was dropped
  without a word (T037 finding 5). The user's choice (yes
  to both) is set in the live `data/config.json` by the lead. With one display: the user's answer
  (2026-11-28, about 2:15 PM, through the lead) is "Only on a side display", so the live config
  gets `"side"` once this stage is reviewed; on one screen they open the window with the
  shortcut.
- **Opening:** live mode only (a replay starts nothing). When the game process appears,
  `game_started()` runs the opener in a thread of its own. The main loop never waits on it: no
  reconnect wait, mutex wait or browser start under the main lock or in the loop's turn. The
  service never shows a box and never prints: a refusal is one line in its log (`window: ...`)
  and `status`'s `window.last`.
  - **The displays are read at the launch:** the opener passes `open_window` a function
    (`GameWindow._where_for_game`), which it calls under the opener lock after every wait, just
    before the launch; a `Refused` from it is the outcome "refused". The opener also looks once
    first, so "side" with no side display is one line and nothing else. Until T041 the displays
    were read once, before waits of up to a minute (the opener lock, the reconnect wait), and the
    launch used that placement whatever the displays were by then (T037 finding 2).
  - **The Layout setting, the same way (T059):** the service gives `GameWindow` its live
    `page.orientation` (`orientation=lambda: self.page_orientation`, read at each look), so with
    "always" and one display the window takes a forced layout's shape, by `open`'s rule; with
    "side", or "always" beside a second display, nothing changes (full screen on that display). No
    function (the constructor's default), one that raises (logged once) or a word that is not a
    forced layout is "Follow the window": today's landscape window. The live config has "side"
    and no `page` key **[seen 2026-11-30, about 7:05 PM]**, so this changes nothing on this PC
    today.
  - **A service that starts with the game already running opens nothing by itself**
    (`window.OPEN_AT_SERVICE_START = False`, one line in the log): only a game start the service
    sees opens a window. T037 recommended it: whether a window opened then takes the focus from
    the game has not been checked, and after minutes of flying Windows' foreground lock may have
    run out; the lead restarts the live service after commits. It is put to the user; `True`
    brings back the opening, with its reconnect wait for the old page, and the tests
    of that path run with it switched on (`GameCase.open_at_service_start`).
  - **"An opener is deciding"** is a flag (`_opening`), set by `game_started()` and cleared in
    the opener's own last locked step (or, on an early way out or an error, in its `finally`,
    which then sets the close if the game has gone). Until T041 it was the thread being alive,
    so the game ending just after that last step, while the thread was still ending, set no close
    (T037 note 10), and an early way out never set one.
- **Ownership,** in memory only: (pid, creation time, name) of the process started, when the
  opener says `owned`. A restarted service owns nothing; since T452 the RSI Launcher's close needs no
  ownership (it finds the dashboard's window by its profile folder, "Closing with the RSI Launcher",
  DECISIONS TL-13), and the game's own close still goes only to a window this run opened. A record on
  disk was considered and
  dropped: `data/` is writable by every account, and the record would choose whose
  windows get closed. A launch that is not its own leaves an earlier record as it was.
- **Closing,** `close_after_game_minutes` after the game process went; the game coming back drops
  the pending close. `tick()`, each turn of the main loop (which wakes for it: `next_due()`):
  1. The record looked up in one snapshot of `winutil.process_table()`: same id, same creation
     time to the millisecond, same name. Anything else: forgotten, nothing sent.
  2. `winutil.close_windows(pid)`: `WM_CLOSE`, the request Alt+F4 makes, posted to that process's
     visible top-level windows, found with `EnumWindows` and `GetWindowThreadProcessId`, never by
     title, after a second look at the process table; each window's process id is read again
     just before its message. No handle to any process. Never to this process, to ids 0 and 4,
     or to a process with the game's name.
  3. Never ended: a look every second (`CLOSE_LOOK_SECONDS`, T215) until it has gone, then one
     line, `has closed, N.N s after the close request`; 15 s after the request
     (`CLOSE_CHECK_SECONDS`), if it is still there, one line that leaves it alone; either way the
     record is forgotten. Gone is its process gone, or, when `WM_CLOSE` went to at least one
     window, its process showing no visible top-level window (`browser_windows`, the seam over
     `winutil.visible_window_count`; a count that fails tells nothing). Until T215 the one look
     was the one 15 s after the request, so the log said "has closed" 15.0 s after it whenever the
     window went (seen twice on 2026-12-03, `test_window_game.CloseSeen`). (Ending it was
     considered and dropped: a browser that is killed treats it as a crash.) The look is for the
     record the close went to (`_check_rec`; a newer close takes the looks over), and
     forgets the current record only when it is that one: until T041 it looked at whatever was
     recorded by then, so a window opened inside the 15 s (the game back, the old window gone)
     was forgotten and never closed, and the line named the wrong window (T037 finding 3).
  - What is left [by reasoning]: between that second look and `PostMessageW` the process could
    end and its id go to a new process owning a window with the same handle value. Without a
    handle to the process, which would pin the id, it cannot be closed off entirely.
- **Held while the terminal is in use** (stage 4b-C: the window must not close under a
  conversation): the service gives `GameWindow` the terminal's `busy()` as `hold`, through its
  constructor (the window is made after the terminal); since stage S4 in every live instance, the
  terminal's switch on or off, and `busy()` says no while it is off (a replay has no `hold`). A
  close that is due while it says yes sends nothing, is looked at again `HOLD_SECONDS` (60 s)
  later, and writes one note when the hold begins (`the game has exited, but the terminal is in
  use: the window stays open`); the first look that finds it free closes the window with the usual
  note. The game back drops the close. A `hold()` that raises holds (logged once). The hold is told
  by `_held_due`, the `_close_due` the hold set, so `game_started()` and `_schedule_close()` needed
  no change. `status()` has `held`. **Not the RSI Launcher's close** (T447, the user's decision of
  Dec 7, DECISIONS TL-12): the close the launcher's exit makes is never held (below, "Closing with
  the RSI Launcher").

*(The list's next two bullets, "Closing with the RSI Launcher" and "Closing the RSI Launcher's window after a quit", old lines 4025 to 4256, are in `window-launcher.md`. The list goes on here.)*

- **The ticket of a window it opens** (stage 4b-C): `ticket` (the key's `make_ticket`) is handed
  to `open_window`; a ticket that went on no command line started (`res["ticket"]` false: a launch
  that failed or was refused) is given to `drop_ticket` at once, so it does not stand for its two
  minutes (review T083).
- **Status:** a `window` block in `/api/status` ([`STATE.md`](../STATE.md); since stage L1 with
  `launcher` `{seen, running, exited}`, null with the setting off; since stage LW with `after_quit`
  `{watching, last}`) and one line in
  `status` (which does not print `launcher`): `Window    with the game side; its own window open since 1:05:12 PM (msedge.exe,
  pid 1234); closes at 1:12:03 PM; last: ...`. `last` goes through `window.hide_home`: the
  user's profile folder written as %USERPROFILE% wherever it stands, in any letter case and
  with `\`, a doubled `\` (a repr) or `/` between its parts. A refusal's words can name a folder
  under it, and until T041 a refused `window.profile` put the Windows user name in
  `/api/status` (T037 finding 4). The log line keeps the full words (`data/` is local).

**The window during the game** (T1243, Dec 29; DECISIONS WN-11 has the user's words)
[built and tested over a stand-in user32 and on real windows of an unshown desktop; run on the real dashboard
window on the side monitor on Dec 30, 2026, the game closed and Python standing in for it: minimized, back after
7 s with Chrome still in front, minimized again 3 s later and left down; not yet seen during a game]. `window.WindowWatch`, made by every `GameWindow` as `watch`, told of the
game by `game_started()` and `game_ended()` in a live instance, turned by `GameWindow.tick()`. With no
game it looks at nothing.

- **The look**, every `LOOK_SECONDS` (2 s): `winutil.dashboard_look(pid)`, read only: one `EnumWindows` pass
  for the process's main windows, `IsIconic`, else the top window at five points (`LOOK_POINTS`: the center
  and near the corners), each judged by its root window's process. Minimized; covered when another process
  has more than half of the points told; shown. The program is the foreground window's when minimized, the
  covering one's when covered. The browser is the one the service started, else the one found by its
  profile folder (`GameWindow._watched`, `_found(say=False)`), looked for every `FIND_SECONDS` (10 s) while
  there is none. The windows are found afresh by process at every look, so no stored handle is trusted, and the
  process is checked by id, creation time and name at every change and right before a request. On the real
  window, read only, with the game running: "shown", `StarCitizen.exe` in front, 0.43 ms a look, the median of 50
  [seen 2026-12-29].
- **What is said**, once a change, in `service.log` (`window: minimized during the game, with brave.exe in
  front`, `window: covered by brave.exe since 5:14:02 PM`, `window: shown again, 12 s after it was
  minimized`) and as `svc` marks: minimized at once, covered after `STEADY_SECONDS` (5 s), shown at once.
  A window shown at the first look says nothing. The closing of the window is not said here.
- **Coming back:** minimized at every look for `STEADY_SECONDS`, with the game's process in a fresh snapshot:
  `winutil.bring_back(hwnd, pid, game_pids)`, ShowWindowAsync with SW_SHOWNOACTIVATE, asked once, and again only
  after the window was seen up. Seen on stand-in windows [seen 2026-12-29]: a full-screen window and a maximized
  one come back as they were, above the other windows, and get no activation. Minimized again at most
  `AGAIN_SECONDS` (60 s) after the request: left down until the game's next start (in memory: a restarted service
  starts afresh). Refused, and tried again every 10 s: the display is gone ("no display"), or a window of the game is on
  it ("over the game").
- **The setting:** `window.restore_during_game`, true by default, read at the start; false only says. A value
  that is not true or false takes the default, with a note. **Status:** `window.watch` ([`STATE.md`](../STATE.md)), and
  in words on the Window line.
- **Tests:** `test_window_watch.py` (42 tests, about 3 s, no visible window; `Real` skips where no desktop
  can be made). 36 faults put in by hand were each caught (the 5 s, the 60 s, the game check, the focus flag and
  the wrong window among them). `test_service.NothingEndsAProcess` holds the call to its one place and its one word.
