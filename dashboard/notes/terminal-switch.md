# The terminal's switch: the service's side (S4-A) and the pop-up's (S4-B)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 5240-5367, 8264-8353. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

**Security: nothing in this file is condensed or cut.** It states the properties the security tests hold, with the test that fails without each. Read it whole before you touch the code it names.

Sections:

- Stage S4-A: who runs where; decisions made in the build; the tests
- Rules the code keeps, with the test that fails without each; measured; not proven here
- Stage S4-B: the fourth part "Claude terminal", the fifth part "Rig controls", the pop-up scrolling, `settingsOf`, the help line, the reload rule, the ticket, room
- Tests; captures; review T125's fix round
- A plain tab in the same browser holds the window's key

## Stage S4-A: the terminal's switch, the service's side (2026-11-30)

`terminal.enabled` is live (what a page gets is in [`STATE.md`](../STATE.md), "The terminal",
"The switch"). Built in a worktree (T106) from `main` at `6e396f5`. The page's half (the pop-up's
fourth part, the reload rule, the ticket posted whatever the switch) is stage S4-B, in "The settings
pop-up" below. Since S4-B (review T112's nits) the terminal logs no line of its own for a flip (the
service's "terminal off (was on)" is the one), and On clears the off's reason, so a terminal that is on
and idle no longer says "The terminal was switched off." in its status.

**Who runs where.**

- `Service.term_on` is the switch in force: `terminal.enabled` at the start, then the live look.
  `_page_vars()`, `_service_block()`, `_terminal_route()` and `_settings_in_force()` read it, never
  `self.settings`. `_setup_terminal` makes the stream, the `Terminal` (`enabled=term_on`) and the
  `WindowKey` in every live instance; `_register` registers every terminal route, `enter` and
  `serve_xterm()` at the start, then tells the server the switch (`Server.set_terminal`). The window
  with the game gets the ticket, the drop and the hold whenever the key exists (every live instance).
  A replay makes none of it, as before.
- The live look: `_look_at_theme` judges `config.terminal_switch(obj)` (only `true` is on; a value
  it cannot use is off with `refused`, fixed words, logged as a `config:` note except at the first
  look, where `load_settings`' own note stood for it) and calls `_take_terminal(on, from, refused)`
  after `_take_page`. A missing file gives no judgment (`term` None: the switch stays, said on the
  theme's own "is gone" line); a damaged or unreadable file returns before it. The first look runs
  before the server and `begin()`: `_take_terminal` then sets only `term_on` and the terminal's and
  the stream's switch, and `_register` does the rest from `term_on`.
- `_take_terminal`, when the value differs, in this order both ways: `terminal.switch(on)`, the
  stream's gate (`ByteStream.set_gate`), `term_on`, then `server.set_terminal` and `page_vars`
  replaced whole, the log line (`terminal on (was off)`), `_dirty`. `Server._file` takes one copy of
  `page_vars` and fills `data-terminal` and the nonce from it (a nonce only with `style_nonce` and
  that copy saying `on`); a vendor file is a 404 while `terminal_on` is false (False until told).
- `Terminal.switch(False)`: under its lock `_off`, then `_end_run(WHY_OFF, linger=True)` whatever the
  state, then `stream.new_run()`; a `scdash-terminal-off` thread, started under the lock, runs
  `_finish_end(rec)` (terminal.json with `running` false, then the tree). `switch(True)`: `_off`
  false, `interrupted` dropped (and, when it was pending, `running` false recorded, as the 120 s do),
  `_visit_used` false, published. A switch to the position it is in does nothing; before `begin()`
  only the flags are set. `start`, `stop`, `keys`, `size` answer 503 "the terminal is off" under the
  lock, `_attached` starts nothing, `busy()` says no. `close()` joins every off thread still alive,
  within its one `timeout` (T104's confirming read: quick flips leave more than one).
- `ByteStream.set_gate(open)` writes the flag before it takes the lock (an attach on another thread,
  holding the lock while `admit` runs, then sees it), and closing ends the readers attached now
  (`_ends`). `_join` refuses with 503 while it is closed, and the attach looks at it again after
  `admit`.
- The endpoint: `terminal.enabled` is the fourth `SETTING_KEYS` entry; `setting_value` takes `"on"`
  and `"off"` (400 `enabled must be one of: on, off` otherwise); `_write_setting` stores `True` or
  `False` and compares with `is`; 409 `a replay has no terminal` before any write.
- `_setting_digests` digests the `terminal` group without `enabled`, and skips it when nothing else
  is left, so neither a flip nor the pop-up making a group that holds only the switch logs "a restart
  is needed".
- `status`: `_terminal_status` gives `enabled` (the switch), `from`, `window_key` and `refused` (when
  `from` is "refused") in front of `Terminal.info()`; `scdash.py`'s `_terminal_words` is the one
  formatter of the `Terminal` line. `open` passes a ticket function whenever the instance's status
  says `terminal.window_key` true.
- The brief's defaults: `terminal.brief` `"prompts/SCBOT-DASHBOARD.md"`, `terminal.DEFAULT_NOTE`
  naming it (`config.example.json` too).

**Decisions made in the build** (none of them changes what the design says a user sees):
`Terminal(enabled=)`; `switch(True)` also writes `running` false when it drops a pending
`interrupted` (otherwise a service started off with a cut-off run, then turned on, kept
`running` true on disk until a run started); `settings["terminal.enabled"]` in the answer is `"on"`
only in a live instance (a replay runs no terminal, whatever `--terminal` lays out); the missing
file's line is the theme's own "is gone" line with "; the terminal stays on" (or off) at its end, so
one line says it (`test_wiring.ThemeLive` counts those lines); the off thread is started under the
terminal's lock (the design: outside it), so `close()` never meets one it cannot join, and it
writes nothing until the lock is let go; the tests' instances run in this process (real server,
real stand-in in a pseudo-console) rather than through `terminal_host.py` processes, so a test can
read `term_on`, the terminal's state and the log directly. T104's second optional point (off
before `begin()` clears `interrupted`, and `begin()` sets it again) needs nothing here: before
`begin()` nothing is read yet, so there is nothing to clear; `begin()` sets it from the file and an
On drops it.

**The tests.** `tests/test_terminal_switch.py` (the design's 1 to 13b but 13, which is
`test_cli.TerminalLine` and `test_cli.StatusOfInstances`; instances in this process
with a config.json the test writes, the stand-in as the program; the rules alone with
`test_terminal_service.FakeSession`; `SlowSession` stops in 3 s; `StreamGate` holds a request inside
`admit`). Changed on purpose: `test_terminal_service.Off.test_off_every_endpoint_refuses_after_the_guard`
(was `..._is_absent`: 403 without the key, 503 with it); `test_window_key.OffAndReplay.test_13_off`
(T083's M46, W1, R10: the key, ticket, drop and hold exist, vendor routes registered, 404 and no
nonce while off; the replay test unchanged) and `VendorFiles.server` (`set_terminal(True)`);
`test_open.TicketThroughOpen.test_with_the_terminal_off_the_address_carries_a_ticket_all_the_same`
(T083's P2) and the two `Opening` tests that pinned the command line (the address before `#t=`);
`test_window_game.TicketWithTheGame.test_with_the_terminal_off_the_window_carries_one_all_the_same`
(W1) and `Opening`'s command-line test (the same); `test_wiring.SettingsEndpoint` (the 400's key list
and the answer's fourth setting).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-30: each rule taken
out of a scratch copy of the worktree and the tests run there; `.claude/scbot/notes/T106/mutate.py`
and `mutations.txt`]:

| Rule | Taken out | Fails |
| --- | --- | --- |
| The look takes the switch (test 1) | `_take_terminal` not called | `OnAndOff.test_1` |
| No program running while off (test 2) | `switch(False)` leaves the run; the stream's gate not closed; the vendor files served; the nonce from `style_nonce` alone | `OnAndOff.test_2` (each) |
| A new conversation after off, on (test 3) | no `_visit_used` reset; off ends only a current run (`exited`, `failed` left); On keeps `interrupted` | `test_3_off_then_on...`; `test_3_from_a_standin_that_exited...`, `test_3_from_a_failed_start`; `test_3_on_lets_a_cut_off_run_go...` |
| Off writes `running` false first (test 4) | the off thread only ends the tree | `test_4`, `test_2` |
| The gate inside the terminal's lock (test 5) | `start`, `keys` not refused; the autostart while off | `TerminalAlone.test_5_off_refuses...`, `test_5_keys...` |
| Never ended under the caller's lock (test 5) | `switch` joins its off thread | `test_5_off_returns_at_once...`, `SlowStop` |
| `close()` joins every off thread (test 5) | no join; only the newest joined | `test_5_close_joins...`, `SlowStop`; `test_5_close_joins...` |
| The gate at the attach (test 6) | not looked at after `admit`; not refused at `_join` | `StreamGate` (one each) |
| `busy()` no while off (test 7) | `_off` ignored | `test_7_busy...`, `HoldWhileOff` |
| The same value by `is` (test 8) | `==` (a stored `1` is `true`) | `Endpoint.test_8_a_value_that_is_not_true_or_false...` |
| 409 in a replay (test 9) | not refused | `Endpoint.test_9_a_replay...` |
| The order in `_take_terminal` (test 10) | `page_vars` before `term_on` | `test_10_the_live_look_by_hand`, `test_10_the_endpoint_each_way...` |
| A missing file changes nothing; a refused value is off (test 10) | missing turns it off; a refused value on | `test_10_a_damaged_or_deleted...`; `test_10_the_live_look_by_hand` |
| The first look before the server (test 10) | `_take_terminal` needs the server | `test_10_a_start_with_enabled_true...` (run 1 missed it: the exception at the first look is caught by the look and logged, and `_register` then sets the same server state from `term_on`; the test now asserts no "error in" in the log) |
| The restart notice (test 11) | `enabled` digested; an empty remainder digested | both `test_11`; `test_11_the_endpoint_making_a_group...` |
| `enter` whatever the switch (test 12) | `enter` gated; `open`'s ticket only with the switch on; the hold not given while off | `test_12`; `test_open.TicketThroughOpen`; `test_window_key.OffAndReplay.test_13_off` |
| The `Terminal` line (test 13) | the processes clause dropped | `test_cli.TerminalLine` |
| The brief's defaults (13b) | `brief` back to `SCBOT.md` | `BriefDefaults` (both) |

Deliberately not caught alone: the route's own check (`_terminal_route` while off), since the
terminal's check under its lock gives the same 503 (the design: "this one only saves the work").
Run 1: 32 mutations, 30 caught as expected, one wrongly expected redundant (the terminal's own key
check: `TerminalAlone` calls `keys` directly, so it is caught), one not caught (M25, above). Run 2 (the three again, after the test's fix and with test 13 moved to `test_cli.py`): all three caught; the control (no change) passed both times.

**Measured** (test 14) [seen 2026-11-30]: live instances with the terminal off, `main` at `6e396f5` beside this
tree, each started with `scdash.py run` on a temporary data folder and an empty log, one page reading
`/api/stream`, figures from `/api/status` 20 s after the start and 300 s later, the game not running
(`.claude/scbot/notes/T106/idle.py`). Three of each side at once: private working set 26.28, 26.36,
26.45 MB before and 26.65, 26.64, 26.56 MB after (+0.26 MB on average, within the design's 1 MB);
CPU over the 300 s 0.15, 0.15, 0.11 s before and 0.12, 0.08, 0.06 s after, so the terminal's timer
thread, asleep with nothing due, adds nothing measurable. A first run with one of each read 28.81
against 30.06 MB (+1.25 MB), both sides about 2.5 MB above the three-each run: two single processes
differ by that much on their own, as stage 4b-B's measurement found.

**Not proven here:** the page's reload and the pop-up (S4-B); the real window and the real Claude
Code (the user's checks in the design); whether a conversation in which nothing was typed is listed
in Claude Code's `/resume`.

*(Stage S4-B stood under "The settings pop-up", which is in `frame-and-settings.md`.)*

### Stage S4-B: the Claude terminal's switch in the pop-up (2026-11-30)

Built in a worktree (T107) from `main` at `fcc5d2a`; the service's half is
"Stage S4-A" above. The user used the switch on and off in the real window on 2026-12-01 (their
report of 2026-12-02, *Only the user can check*).

- **The fourth part**, "Claude terminal", after Layout: two joined cells, Off then On (`.seg`, the
  radio name `terminal`, the key `terminal.enabled`), one line for what comes back (`#set-term-err`,
  restyled amber by `say()` for "Saved. The service has not picked it up yet." and "Not sent: ...",
  as the layout's `#set-lay-err` is; the design's second line, `set-term-msg`, would never be used and
  is left out), and the help line. A choice goes out on the click or the arrow key, with no
  confirmation (the user's answer), through `sendSetting` like the other groups: the group disabled
  and the cell busy until a message carries it. In a replay both cells are disabled.
- **The fifth part**, "Rig controls" (plan DX, stage DX-P1), between Layout and Claude terminal:
  two joined cells, Hide then Show (radios named `controls`), a refusal line `#set-ctl-err` and a
  help line `#set-ctl-help`, built as the Claude terminal's part. `SET_GROUPS` has
  `controls: "page.controls"`, `SET_NAMES` "Rig controls"; `settingsOf` reads `svc.page.controls`
  (anything but `"show"`, no key included, reads as Hide, since Dec 12); a click goes through `sendSetting` like
  the other groups, so the clicked cell is busy while the choice is on its way and the cells show
  what a message carries. Help with Show in force: "The stick and throttle controls for the mode
  are listed on Travel, Mining, Salvage, Combat and Cargo."; with Hide: "Not listed on the views;
  their other blocks get the room. The rig reference still has every control."
- **At 1920 x 1080 the pop-up now scrolls inside itself** by 22 px (content 1,068 px in a 1,046 px
  box, the terminal's longest help line shown), with the connection and with the "No connection"
  notice; at 1080 x 1920 everything is in sight (1,226 px). The spacing was left as it was (a new
  spacing is a Designer's).
- **`settingsOf`** needs `service.terminal` as a boolean (else the message is not used, as for a bad
  theme) and reads `service.mode`; `setGoing` holds the choice on its way, from the click until its
  control is free, for the help line and for `fillSettings`, which counts a group as on its way from
  the click (before, only from the answer: a message in between enabled its cells, checked the old
  value and put the focus on it; review T125 F1).
- **The help line** (`writeSetTerm`, from `writeSetHelp`, from `sendSetting` and from `termPhase`
  while the pop-up is open): "No terminal in a replay."; while a change is on its way, and while the
  page waits to reload for one, "Turning the terminal on." (the mockup's busy line) or "... off." (the
  same line mirrored: the design gives no wording for it), each followed by "Every open dashboard
  page reloads when the service has it."; off: the off wording; on: the window's wording when the page
  was served on and its stream let its panel in (`status` or `taken`), else the tab's: while loading,
  broken or locked out (review T125 F2; a tab whose files failed kept the window's words for good).
- **The reload rule** (`termReload`, from `render()` right after the service's id): in live mode, a
  message whose `service.terminal` is a boolean other than the served one (`TERM_ON`, read once at the
  load, never `dataset.terminal` again: tests set that by script for layout) closes both streams and
  reloads; a page younger than `TERM_RELOAD_MS` (3 s, `performance.now()`, from the navigation's start)
  waits until it is that old and looks at the newest message. No storage.
- **The ticket** is posted to `enter` in live mode whenever one was taken, the terminal on or off,
  before `connect()`; the rest of 4b-D's start stays under `TERM_ON`.
- **Room:** the short window's block moved from 800 to 1200 px high, so at 1920 x 1080 the parts sit
  closer (16 px, was 24) and the pop-up with the "No connection" notice is in sight without a scroll.

**Tests:** `test_page_static.TerminalSwitch` (7: the markup, the 1200 px block and no other new rule,
no color or token name in the new code and text set as text, both "on" wordings warn and name
`/resume`, the group, the ticket's order, the reload rule's place and its age rule) and `TheFrame`'s
800 changed to 1200 on purpose; in `test_page_terminal.py`, `TerminalOff.test_1` changed on purpose
(the design's test 16: one request under `/api/terminal/`, `enter`, 200, the address without its
fragment before it) and `SwitchReload` (15, three tests: a page served off told on reloads once; a
page told its served value for 10 s never reloads; a page served stale at every load, its document
rewritten with the Fetch domain, reloads every 3 s or more), `SwitchInThePopUp` (17 to 20: On then
Off with real pointer events in the window, the stand-in up, then gone within 6 s; an arrow key held
with the Fetch domain is one post and a second key sends nothing; the four help lines; fourteen Tabs
(the Rig controls group one more stop) and one stop each way) and `SwitchRoom` (21: the floor at three
sizes with and without the notice, 16 px parts at 1080 and 24 px above 1200, the box inside the window
at 1920 x 1080 with the notice (it scrolls by 22 px since stage DX-P1)). In
`test_terminal_switch.py`, S4-A's review leftover: off clears the kept output (mutant X3).

**Captures** (54: off, on, tab, busy, busy off, refused, saved, replay, no connection; both looks;
1920 x 1080, 1080 x 1920, 1920 x 950; with sheets beside the mockup's) are in the git-ignored
`dashboard/data/design/settings/s4/real/` (`index.html`), made by `.claude/scbot/notes/T107/capture.py`.
At 1920 x 950 with the notice the pop-up scrolls by a few pixels, as the design measured; a replay
shows On checked (its `--terminal`), where the mockup showed Off.

**`test_page_terminal`'s `wait_screen` and `screen()` read `LINES`** since S4-B (T114's finding): the
screen's rows, a row xterm.js marks `isWrapped` (the page's `window.scdash.term().wraps`, one boolean
per row on the screen) running on from the row above, so a word the soft wrap split is found whole and
a line that ends at the last column stays its own (review T125 F4; a first version joined every full
row). `TerminalOn.test_2` depends on the flags: a first scene measures the columns both ways
up and where `"mode": "raw"` falls in the stand-in's first line, and the scene checked gets one more
environment variable whose name (`wrap_pad`) makes the wrap split that text both ways up; with the
flags always false the test fails every time. The stand-in's first line names every environment variable, so a name the service adds
(T110's two) or the test run carries moved the wrap through `"mode": "raw"`; with one more name of 72
or of 106 characters the old wait failed at 1920 x 1080 or at 1080 x 1920, and `LINES` passes both.

**Review T125's fix round** added, each seen to fail with its fix taken out: a message during test 18's
hold (F1); a tab whose terminal files fail (F2); the held reload deciding by the newest message, On
then Off inside 3 s loading one document (A2, with `EDIT`); the help line after a refusal (A4) and
with the stream held, then let in, the pop-up open (A10); and in `test_terminal_service` test 14,
T110's two names reaching the program (F5).

**A plain tab in the same browser holds the window's key** once the window has taken it (the key is
a cookie of the origin, test_11): a test that needs a locked-out tab opens it before the window, or
on another instance.
