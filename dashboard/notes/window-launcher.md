# The window and the RSI Launcher

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 4025-4256. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- Closing with the RSI Launcher (stage L1; since T452 whoever opened the window): settings, seeing it, the wait on its end, the exit once, what it does, the launcher running again, a launcher that stays, seen working at two real quits, the 15 s of 2026-12-03, still to see
- Closing the RSI Launcher's window after a quit (stage LW): the setting, the trigger, the watch, a launcher main window, seen on the real launcher, status, the residual, seen working, the user's checks after it

*(These two bullets belong to the list "The window with the game" in `window-with-game.md`.)*

- **Closing with the RSI Launcher** (stage L1, 2026-12-02; the user's words: "SC Dashboard should exit when RSI Launcher exits only at that time"; Q3
  and Q4 decided that morning). Built (T168), reviewed (T170: "commit after three small fixes")
  and fixed in a worktree; seen working with the real launcher at two real quits (below), its
  timing cut to 5 to 10 s since (T191). **Since T452** (plan in `.claude/scbot/notes/T452/`, git-ignored;
  DECISIONS TL-13; the user, Dec 7: "exits at the exact same time we kill the RSI launcher", and "Yes,
  always close" for a window opened by hand): the dashboard's window whoever opened it, asked to close
  as the launcher's last process ends.
  - **Settings:** `window.close_with_launcher`, true or false (false, the code's default, looks
    for no launcher at all; anything but true or false is false with a note: `config._check`'s
    rule for a switch); `window.launcher_process`, default `"RSI Launcher.exe"`, a bare file name
    (`config.bare_file_name`: no folder, drive or stream part, no control character, 1 to 64
    characters). The lead sets the live value to true after review. Read at the start.
  - **Seeing it:** the game check's own snapshot of the process list (`process_check_seconds`,
    10 s) also gives the ids of the processes with the launcher's name, any case, no process opened
    (`service.ProcessProbe(launcher=)`, `launcher_pids`, None for a look that failed), only in a
    live instance with the setting on. `Service._launcher_look()`, after the game's change in
    `_tick` and once in `start_reading`, hands them to `GameWindow.launcher_seen(pids)`. Since T191,
    between the game checks, a look for the launcher alone (`Service._launcher_alone`, the probe's
    `look_for_launcher`: the same kind of snapshot, the game's part unused, its check left at
    `process_check_seconds`) whenever `GameWindow.launcher_look_due()` says one is due: while the
    launcher has been seen and its exit is not taken, `LAUNCHER_LOOK_SECONDS` (5 s) after the last
    look, and, once a look found none, no later than the moment the exit can be taken; `_next_wait`
    wakes for it (`Service._launcher_due`). A look that fails is tried again 5 s later
    (`_l_retry`), not at every turn. **What it costs** **[seen, T191, 2026-12-02 about 7:50 PM,
    the game closed]**: two instances side by side (`cfcca78` and this), a stand-in launcher
    running, no game, 300 s: 0.391 s of CPU (0.130 % of one core) against 0.234 s (0.078 %), about
    5 ms for each extra look and wake-up; with no launcher, 0.062 s (0.035 %) for both over 180 s.
    One look is 3.3 to 3.5 ms with 336 to 376 processes (`.claude/scbot/notes/T191/measure.py`,
    git-ignored). Under the
    tests' `SCDASH_TEST_NO_GAME` the launcher's real name is fenced as the game's is
    (`service.fenced_launcher_name`, `FENCED_LAUNCHER`), and a run with the fence says so once in
    its log. `Service.launcher_process` is the fenced name, the one place every look at the
    launcher takes it from (stage LW reuses it).
  - **The wait on its end** (T452, `window.EndWatch`; DECISIONS TL-13): after each look that found
    the launcher, `launcher_seen` hands the ids to `EndWatch.watch(pids)`, which opens each new id with
    `winutil.open_to_wait` (`SYNCHRONIZE` and nothing else: the handle can only wait) and keeps it only
    when one fresh snapshot of the process table lists that id under the launcher's name, never the
    game's; a look that finds none `clear()`s it. One daemon thread, `scdash-launcher-end`, waits
    with no time-out on the held handles and a wake event (`WaitForMultipleObjects`); when the last
    held process ends it writes line E (`window: the RSI Launcher's last process ended (7 watched, the
    first of them 0.3 s before the last): looking now`) and calls `Service._launcher_ended`, which
    wakes the main loop for a whole process check at once. The handle asks for a look and decides
    nothing: the process table says the launcher is gone. A handle to the game is never *kept*; one
    can be *opened*, wait-only, only when a launcher process's id goes to another process in the few
    milliseconds between a look and the open, and it is closed after the one snapshot that follows
    (the plan review's confirming read). Ids are remembered (an id whose handle was signaled, whose
    open was refused or whose handle was not kept is not opened again while the looks still list
    it, and forgotten once one does not): a new launcher process that gets a remembered id while
    every look still lists that id is never opened, and is left to the looks every 5 s (fail-safe:
    at most 5 s late). One handle to each process, one rule for closing them: a handle leaves the
    held set once, under the watch's lock, and is closed once, by whoever took it out, never while
    the thread's wait holds it. An open refused (access denied): one line, that process seen by the
    5 s looks. The wait failing, or its thread dying: one line with the traceback, every handle
    closed, the 5 s looks go on. `status --json`'s `window.launcher.watched` is the number of
    handles held (0 then). **What it costs** **[seen, T457, 2026-12-08, the game closed]**: a test
    instance with seven stand-in launcher processes watched, against the same instance before the
    launcher started (`status --json`'s `memory`, medians of 10 samples, two runs): the private
    working set (Task Manager's figure) +44 and +50 KB, committed memory +52 KB, the working set
    +530 and +582 KB (shared pages included); one more thread, which stays, blocked, after the
    launcher's end; 10 more handles while seven are held, 3 once they are released. A control run
    with no launcher moved by at most 8 KB and no thread or handle. Method and figures:
    `.claude/scbot/notes/T452-W/NOTES.md` (git-ignored).
  - **The exit, once** (since T452, DECISIONS TL-13): this service saw the launcher at least once,
    then the first look that finds none takes the exit, with no further wait. The wait above makes
    that look as the last process ends, so the close is asked within a second of it (0.02 to 0.11 s
    in `test_launcher_window.LauncherExitTiming`, three runs of each of its three timed cases
    **[seen, T457's build, 2026-12-07]**); a process the wait does not hold is seen by the looks every
    5 s (`LAUNCHER_LOOK_SECONDS`). A launcher that closes and comes back (it does so by itself at its
    start: 3.4 s seen on 2026-12-02) is an exit when a look falls in the gap and the game is not
    running: the window closes, and comes back with the game. **History:** from T191 (2026-12-02) to
    T452, `LAUNCHER_GONE_LOOKS` (2) looks in a row had to find none, the last at least
    `LAUNCHER_GONE_SECONDS` (5 s) after the first: 5 to 10 s after the launcher's last process
    ended, and an absence under 5 s was ridden through (review T170, F3). Until T191 it was 10 s
    since the last look that found it, 10 to 20 s at the default; the user asked at 7:10 PM on
    2026-12-02, after the first real quit, to cut it in half. `test_window_game.LauncherTiming`
    (every phase through the service; and a look for the launcher alone that finds none as the game
    ends: the same turn makes the whole check, the game's end first) and
    `test_launcher_window.LauncherExitTiming` (a real service
    in its own thread on the real clock, three stand-in launcher processes, a look every 30 s and a
    game check every 10 s, so only the wait can bring the close in time: within a second of the
    launcher's end, also with the game ending in the same moment and for a window the service did
    not open) hold it. It is taken once; only a look that finds the launcher again arms the next. A
    service started after the launcher closed sees none (a window open then stays until a launcher
    is started and quits), and a failed look counts for nothing.
  - **What it does** (`_launcher_exited`, one mark `launcher gone` with `waited`, one note
    `window: the RSI Launcher has exited: ...`): with the game not running, the close is due now
    (line L1, `... the dashboard window, if one is open, is asked to close now`, with `, in place of
    the close set for the game's exit` when one was set), whatever `close_after_game_minutes` says (0
    included); the game running, nothing then (line L2), and the game's exit sets the close at once
    (`_l_close`, read by `_schedule_close`, line L4: `the game is not running, and the RSI Launcher
    has exited: ...`); an opener still deciding sets it when it is done, as for the game. The game
    back before the close drops it, as for any close. When the close is made, `tick()` asks
    `_found()` for the dashboard's window (T452): the one process that owns Chromium's singleton
    window for the profile folder (`winutil.profile_browser`: a message-only `Chrome_MessageWindow`
    titled with the folder, how a second launch of a Chromium browser finds the first), listed in
    one snapshot with a creation time, and not of the game's or the launcher's name; never by a
    title or a command line, so no other Edge window, and no dashboard tab in the user's own
    browser, can be taken for it. Not found: the window this run opened (`_own`), else line L3
    (`no dashboard window is open: nothing was closed after the RSI Launcher's exit`) and nothing
    sent. A browser that could not be told from its folder (two processes claim it, the setting
    refused, not in the process list, the game's or the launcher's name): one line per kind. The
    close's mark `window close asked` carries `own` (the record was the window this run opened) and
    `in_use`. Until T452 a window this run had not opened (one `open` or the shortcut started, or
    one a restarted service found open) was never closed (the user's answer to the mode design's Q3, Dec 2; replaced by
    their "Yes, always close", Dec 7). No hold applies (T447, the user's decision of Dec 7, DECISIONS
    TL-12; until then TL-9's hold did, with a note naming the launcher): the close is made with the
    terminal in use too, and in place of a close for the game's exit that a busy terminal holds.
    The close's note says "after the RSI Launcher exited", and ", with the terminal in use" after it
    when the terminal's `busy()` said yes at that turn (`_in_use_now`: yes or no only, never what
    was typed; a `busy()` that raises is not known, so no clause, logged once). The same `WM_CLOSE`
    path as every close: no new way of closing.
  - **The launcher running again undoes its exit** (the builder's choice where the design is
    silent, kept by the lead after review T170; `_launcher_back`): a close still waiting for the
    game's exit is dropped, and so is one the exit set that `tick()` has not made yet (T170, F1;
    until T447 a busy terminal could hold that one for as long as it was in use),
    each with one note (`the RSI Launcher is running again: ...`); the window then follows the
    game's own rule again (the delay counted from the game's exit).
  - **A launcher that stays** (review T166, finding 8): whether all seven `RSI Launcher.exe`
    processes end at a quit has not been seen, and any process of the name counts as running. When
    the launcher's processes have shown no visible top-level window for `LAUNCHER_BARE_SECONDS`
    (60 s) while one of its name still runs (`winutil.visible_window_count`, read only, 0.17 ms
    median by review T170's measurement, at each look while it runs), one line, once per such
    stretch: `window: the RSI Launcher
    has shown no window for 60 s, but N processes of its name still run: the launcher counts as
    running (in the tray, or a process that stays after a quit), so its exit is seen only once none
    is left`. A window shown again, or a look without the launcher, ends the stretch. So the user's
    first quit shows which it is. The wait (T452) does not change this: a process that has ended but
    stays in the process list (another program holding a handle to it) keeps the launcher running,
    and the wait does not open its id again, so nothing loops; the exit is taken by a 5 s look once
    its row goes **[not seen: T452's plan review found 18 of 18 ended processes gone from the table
    at the first look, a handle to each still held]**.
  - **Seen working at two real quits** (2026-12-02, `data/service.log` **[seen]**, both with the
    10 s rule):
    - **7:09 PM:** LW posted `WM_CLOSE` to the launcher's window 2.44 s after the quit (7:09:12.96;
      when the launcher itself ended is not logged), the game check saw
      the game gone at 7:09:16.8, and L1 took the exit at 7:09:26.8. That needed two looks without
      the launcher, so the look at 7:09:16.8 already found none [read from the code]: the exit came
      10 to 14 s after its last process ended (after 7:09:12.96, by 7:09:16.8). Its close found
      the window gone: the user had closed it by hand (their report, through the lead). Their
      words, about 7:10 PM: "yea i think we need to cut that timeout down in half" (T191).
    - **7:48 PM, end to end:** LW posted to the launcher 3.15 s after the quit (7:48:10.38); the
      game check saw the game gone at 7:48:09.76, and the launcher still running then [read from the
      code: an exit taken 20 s later, not 10, means that look found it; LW's own look at 7:48:09.85
      logged it running]; L1 took the exit
      at 7:48:29.76 and asked the window to close in the same turn (7:48:29.77), and the look 15 s
      later (7:48:44.78) found it closed (when, in between, is not logged). So the exit came 10 to
      19 s after the launcher's last process ended (after 7:48:10.38, by 7:48:19.76), and 22 s
      after the quit.
  - **The 15 s of 2026-12-03 was the log's look, not the close** (T215; `data/service.log`
    **[seen]**, the two quits of that day): the exit was taken at 8:11:57.17 and 11:01:05.96, and
    the window asked to close in the same turn (8:11:57.18, 11:01:05.97); the launcher's last
    process had ended after LW's post (8:11:50.27, 11:00:56.32) and by the first look without it
    (8:11:52.15; at 11:01:00.96 at the latest), so the request went 5.0 to 6.9 s and at most 9.7
    s after it, inside the 5 to 10 s rule. "Has closed" came at 8:12:12.22 and 11:01:20.97, 15.0
    s after the request, because the only look was `CLOSE_CHECK_SECONDS` later; when the window
    went was never looked at. Now a look each second says it within a second (step 3 above).
  - **Still to see** (read from `service.log` at the first real quit with T452 live): line E (`the
    RSI Launcher's last process ended (N watched, ...)`), the exit's line and the close's in the same
    second, and `has closed, N.N s after the close request` with a small N; whether ending the
    launcher's parent alone takes its children with it (Chromium's behavior **[ref, not produced
    here]**; line E's count shows it); and, with a window opened by hand, the close's mark with `own`
    false. Until T452 the check was the window gone 5 to 10 s after the launcher's last process ended.
- **Closing the RSI Launcher's window after a quit** (stage LW, 2026-12-02;
  the user's Q6: after a quit from the game's
  menu the launcher comes back to the front about a second later with the focus on Launch, so a stray
  spacebar starts the game again). Built by T172 in a worktree, reviewed by T176 ("commit after named fixes") and fixed there; seen working at two
  real quits (below). **A deliberate exception, exactly this wide:** the second message scdash sends another
  program, and, until T452, the only one to a window the service did not open (since T452 the
  service's own close also goes, at the RSI Launcher's exit, to the dashboard's window found by its
  profile folder, which it may not have opened: DECISIONS TL-13). **The cost the user accepted:**
  every quit closes the launcher, a quit meant to relaunch too.
  - **The setting:** `window.close_launcher_after_quit`, true or false; false, the code's default,
    posts nothing (`config._check`'s rule for a switch: anything else is false with a note). It shares
    `window.launcher_process` with L1, through `Service.launcher_process` (fenced under the tests). The
    lead turns it on in the live config after review. Read at the start.
  - **The trigger** (`Service._quit_look`, after each piece `_read` reads): a quit of the followed
    session (`state.session["ended"]["how"] == "quit"`, the game's `<SystemQuit>` line), each looked
    at once by (session id, log time), in a live instance (an explicit check, here and again in the
    watch), with the game followed (`game_running`; `_game_gone` reads the rest before setting it
    false) and past the first read (`_first_read_done` was set before the read: the catch-up after a
    restart, and the last log read at the start with no game, never trigger). The watch then takes it
    only when its log time (UTC) is at most `QUIT_FRESH_SECONDS` (10 s) before the wall clock
    (`time.time`, never a replay's clock; review T166, finding 8), and not more than 2 s ahead of it.
    A crash writes no quit: nothing happens.
  - **The watch** (`window.LauncherWatch`): a thread of its own (the main loop never waits on it),
    one at a time (a newer quit replaces it), a look every `AFTER_QUIT_LOOK_SECONDS` (0.25 s) until
    `AFTER_QUIT_WATCH_SECONDS` (20 s) after the quit: one read-only `winutil.launcher_look`, a process
    snapshot and one `EnumWindows` pass. It posts, through `winutil.close_launcher_window`, when in one
    look no process has the game's name, and none has for `AFTER_QUIT_GAME_GONE_SECONDS` (1 s), and
    the foreground window is one of the launcher's main windows, not minimized (review T166, finding
    1: a launcher minimized, behind the game or in the tray never qualifies). Then the watch ends.
    A game process that was not there at its first look (the game started again) ends it at once,
    with nothing posted. `close_launcher_window` looks again just before the post and refuses on any
    change (the watch then goes on).
  - **A launcher main window:** top level, visible, not owned, none of `WS_EX_TOOLWINDOW`,
    `WS_EX_NOACTIVATE` or `WS_EX_TRANSPARENT`, of a class beginning `Chrome_WidgetWin_`. Never by
    title; never this process, ids 0 or 4, or a launcher name equal to the game's. **The target is the
    foreground window itself** (the lead's direction after T172's probe, the builder's choice between
    the two readings): other shown main windows are counted in the lines but do not stop the post,
    since only the window in the front can take a stray key, and `GetForegroundWindow` names one
    window, so "exactly one" holds for the target by construction.
  - **Seen on the real launcher** (T172's read-only probe, 1:50 PM on 2026-12-02, the game not
    running; `.claude/scbot/notes/T172/probe_output.json`) **[seen]:** seven `RSI Launcher.exe`
    processes and one main window by the rule, `Chrome_WidgetWin_1` (1040x908 on the main screen);
    hidden beside it a second `Chrome_WidgetWin_1` with `NOACTIVATE | TOPMOST | LAYERED | TRANSPARENT`
    at the screen's bottom-right corner (a toast, by its look: the three styles keep it out even when
    it shows), tool windows of class `Chrome_WidgetWin_0`, a hidden `Chrome_WidgetWin_0` that is not a
    tool window, the tray's `Electron_NotifyIconHostWindow`, owned IME windows, and message-only
    windows, which `EnumWindows` does not list. Not seen: the launcher coming to the front after a
    quit, and what it does with `WM_CLOSE` (the user's checks below).
  - **What it saw, whatever the setting** (finding 1): at most `AFTER_QUIT_LINES` (20) lines of each
    watch in `service.log` (`window: after the quit: ...`): its start, one per change of what a look
    sees (seconds since the quit by the log's time; the game process running or gone; the launcher
    running or not; how many of its main windows are shown; what is in the front: its main window,
    minimized or not, another window, or none), and its end (posted, or why not); never a title. With
    the setting off it ends where it would have posted, so the user's next quit shows the timing.
  - **Status:** `window.after_quit` `{watching, last}`; `GameWindow.stop()` ends a watch that runs.
  - **Residual [verify]:** a Launch clicked in the quarter second between the window showing and the
    post (the launcher takes about 2 s from its launch line to the game's first line [seen 2026-12-02]),
    so the game is not yet a process: the launcher gets the close while launching. Whether it then
    refuses, as it does while the game runs, is not known.
  - **Seen working at two real quits** (2026-12-02, `data/service.log` **[seen]**): at 7:09 PM the
    quit read 0.3 s after its time in the log; at +0.32 s the game process running and another
    window in the front; at +1.38 s the game process gone; at +1.90 s the launcher's main window in
    the front; at +2.44 s `WM_CLOSE` posted to it. At 7:48 PM: read 0.5 s after; the game gone at
    +2.08 s; the launcher's main window in the front at +2.62 s; posted at +3.15 s. Each time the
    launcher then exited (L1 saw its exit, above). Whether it showed in the front visibly in those
    half seconds was not reported.
  - **The user's checks after it:** set the launcher's Window Behavior to quit on close; quit the game
    from its menu: the launcher does not come to the front (or goes at once), it exits, and the
    dashboard's window closes 5 to 10 s after the launcher's last process ends (L1, since T191);
    `service.log` has the watch's lines.
