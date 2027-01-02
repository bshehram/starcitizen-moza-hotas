# Running: the tests, the browser gate and helper, the parallel runner, the service's commands

Moved word for word from this folder's old long notes file: lines 891 to 1136, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: Running · `telemetry-facts` · The routine (the user, 2026-11-30) · Real-browser tests run by default (T350 R22, stage E) · The tripwire · Every test browser starts through `tools/headless.py` (T350, stage S) · The parallel runner.

## Running

```sh
python dashboard/tests/run_parallel.py                  # the whole suite, in parallel (-j 10): the usual way
python dashboard/tests/run_parallel.py -p "test_page*.py"   # some files, in parallel
python -m unittest discover -s dashboard/tests -p test_cli.py   # one file; without -p, the whole suite in one process
python dashboard/scdash.py timeline                     # the current Game.log
python dashboard/scdash.py timeline "26 Nov 26 (15 11 12)"   # a session by a piece of its name: a backup, or Game.log until the next launch
python dashboard/scdash.py timeline <log> --json        # the same as data; --all adds minor lines
python dashboard/scdash.py places                       # every log read for the places 5.0 logs as a number (T1109)
python dashboard/scdash.py sun ["<place>"]               # is it light there and until when: here, the jobs, the 25 guild halls (T1108)
python dashboard/scdash.py sun "<place>" --time "9:00 PM" [--date 2026-12-24]   # ... and at that time
python dashboard/scdash.py sun "Nyx I" [--region planters] [--halls] [--hostile] [--ground desert | no-trees] [--all]   # some of a body's places (T1178)
python dashboard/scdash.py sun "Nyx I" --halls --local 22:00   # when it is 22:00 there by the place's own sun; --time is this PC's clock
python dashboard/scdash.py sun saw sunrise [--at "<place>"] [--time "7:20 AM"] [--date 2026-12-23]   # what was seen sets the clock
python dashboard/scdash.py timeline --list --since 2026-11-26   # sessions: local start, length, how it ended
python dashboard/scdash.py telemetry-facts [--log PATH] [--live DIR] [--data DIR]   # the game's telemetry facts, files only
```

**`telemetry-facts`** (plan T981 stage A7, `scdash/telemetry_facts.py`; plan R15) is what tells the lead, after
a session, whether the game's telemetry stream worked and why not, with no question to the user: run it once
after the user's first 5.0 session, and read the result against the plan's LIVE-day table (plan T981 section 6,
`.claude/scbot/notes/T981/PLAN.md`, git-ignored). It reads files only and is light enough to run while the game
runs. It prints four parts under a `Source: sdk` line: the session (the log's size, write time, first and last
line times, and its start-up block's build and branch lines); every log line holding one of its phrases
(`Local services`, `GameTelemetryService`, `telemetry passphrase`, `New telemetry passphrase`,
`SERVER_GAME_TELEMETRY`, `GRPC_CLIENT_SERVER`, `server.game.telemetry`, `grpc.client.server`, `Client
disconnected`, case ignored; at most 200, each cut at 240 characters), with its line number and the phrases no
line holds (`Client disconnected` on a line that names a passphrase shows a Regenerate in the game's Options); the
game's side as `telemetry_auth.read_switches` gives it (the switches, the port, the profile's state and each
file's write time, the profile's against the session's times: "written before / during / after the session");
and our side, `service.log`'s `telemetry:` lines since the log's first line (its rotated copy first) and
`status`'s telemetry lines, or "The service is not running". The passphrase is not read here: whether one was
found, and its length and shape, is what `scsdk/bin/scbridge.exe facts --live DIR` says. A line that
names a passphrase is not shown, whatever else it says (T1060, after review T1057): its number, its time and the
phrases it holds are, since Python does not know the passphrase and so cannot look for it; our own service's
lines that say the word in the reader's fixed reasons are shown. One holding `Bearer ` is cut there, before the
cut to 240. It connects to nothing but the dashboard's own status call
(`cmd_telemetry_facts`, to the dashboard's port); as a `telemetry*.py` file it is under
`tests/test_telemetry_static.py`'s rules. Exit 0, or 2 with no log. Tests: `python -m unittest discover -s
dashboard/tests -p "test_telemetry_facts.py"`.

**The routine (the user, 2026-11-30):** for a small change, run the test files it touches; the
whole suite, through `tests/run_parallel.py`, before any stage or fix round goes onto `main`.

**Real-browser tests run by default (T350 R22, stage E).** On 2026-12-05 the test browsers locked
the user's Windows account 13 times: each headless Edge started with a fresh profile, which tried a
blank-password Windows sign-in (T345). Since T347's fix, every test browser starts through
`tools/headless.py` (the next paragraph), which prepares the profile so the browser makes no sign-in
and guards the launch; stage P of T350 proved it on 2026-12-05 (no failed sign-in in any step, the
check seen answered by the prepared profile in Edge and in Chrome). Every test class that starts a real Edge
carries `@browser_gate.real_browser` (`tests/browser_gate.py`), which runs it when
`SCDASH_BROWSER_TESTS` is unset, empty or `1`. **Any other value** (`0`, `false`, `off`, `no`,
` 1 `, anything) switches them off: the class skips with a reason that names the variable, and the
tripwire refuses every browser start. A session or crew member that switched them off says in its
report that the browser tests did not run. With them on:

- **The first browser of a run may wait ten seconds.** A start is the canary (the next paragraph)
  when there is no proof from the last ten minutes for that browser and that version of the helper;
  only a canary or `prove` writes one. So in a long run a start waits ten seconds about once every
  ten minutes.
- **Nothing starts while the account's bad-password count is not 0.** A count that is not 0 is an
  earlier failed sign-in that Windows still counts, and it would hide the next one: when the last
  failure is more than ten minutes old Windows sets the count to 1 again instead of adding, so 1
  stays 1 [ref: MS-SAMR; verify: not seen here, it needs a failed sign-in; the ten-minute window is
  seen in `net accounts`, 2026-12-06]. It clears at the user's next good sign-in (locking and unlocking the PC once does it).
- **A run with the latch set, or with a count that is not 0, fails loudly instead of skipping.**
  The latch is `%LOCALAPPDATA%\scdash\testbrowser\TRIPPED.json`. Each browser class then errors
  (`headless.GuardTripped`, `headless.GuardUnavailable`), and a latch at the end fails the run.
  `python tools/headless.py status` shows the count and the latch, and starts and writes nothing.
  What a session does then is in `prompts/notes/CREW-BUILD.md`, "Browser tests and the guard".

**The tripwire.** The same module's tripwire, armed with the gate on or off, wraps `subprocess`, `os.startfile`, `os.system` and the `os.spawn*` / `exec*` calls,
and they refuse a browser start before a process exists (`BrowserLaunchRefused`, a `RuntimeError`, also said on
stderr): a program that is a browser (`browser_gate.BROWSERS`: msedge, chrome, chromium, ..., or the
path in `SCDASH_EDGE` or `CARD_BROWSER`); a launcher (cmd and its `start`, PowerShell, explorer,
rundll32, a shell, or shell=True) whose words name a browser or a web address or page, the default
browser's routes; a batch file (`.cmd`, `.bat`) whose words name a browser (a web address passes:
the stand-ins are batch files given URLs); and a web address or page handed to `os.startfile`. Other
programs pass whatever their words say. With the gate on, the one start let through is one made
inside `tools/headless.py`'s own launch call, in that thread (`browser_gate.from_helper()`, which asks
the repo's own helper's `in_launch()`; T350 R19); with it off, none. So a test with a browser command
line of its own is refused whether browser tests are on or off. Not covered: a process started through ctypes `CreateProcessW` or
`_winapi.CreateProcess` directly, a child started with -I, -E or -S, a Python with a `._pth` file, a
child given an environment without `PYTHONPATH`, and children that are not Python. It is loaded in
the test process by `scdash_testlib`'s import (every test file loads it, directly or through a helper,
which `test_browser_gate` checks, with a plain `python -m unittest` run too), and in every Python
process a test starts through `tests/browser_tripwire/sitecustomize.py`, which it puts first on
`PYTHONPATH`. `run_parallel.py` imports it as well (so every unit's process has it before unittest
starts), prints whether browser tests are on, and fails the run when the run folder's
`browser-refusals.txt` has a line: a refusal a child process swallowed. A new test class that calls
`Edge(...)`, itself or through a base class in the same module, needs the gate, or
`test_browser_gate` fails; a real browser started another way (a module-level helper, `setUpModule`,
a direct `Popen` of `find_edge()`'s path) is not found by that check, and the tripwire refuses it at
run time, as an error. A stand-in browser must not carry a browser's name. Capture scripts that use the test pages' `Edge` (`screenshots/capture.py`) import
`scdash_testlib`, so they start their browser through the helper, and refuse to start one while the
variable switches browser tests off.

**Every test browser starts through `tools/headless.py` (T350, stage S).** `test_page_browser.Edge`
makes its profile with `headless.new_profile("scdash-edge-")`, starts Edge with `headless.start`
(the class's own switches as `args`; `Edge.command` returns `headless.command(...)`, the helper's
shared part first: `--headless=new`, the profile, `--disable-gpu`, `--no-first-run`,
`--no-default-browser-check`, one merged `--disable-features` that always holds
`msWindowTabManagerPublic`), and its `_end` calls `headless.ended()` last, after the browser is gone
and the profile removed, which raises when the guard finds a failed sign-in. The helper seeds each
profile's `Local State` with an answer to the browser's blank-password question, dated 2100, before
every launch, reads it back and starts nothing when it does not hold, so the browser makes no
Windows sign-in. Its guard, on Windows: no browser starts unless the account's bad-password count
(read with `NetUserGetInfo`, never a sign-in) is 0; a count that moves off 0, or a locked account,
writes the latch `TRIPPED.json` in `%LOCALAPPDATA%\scdash\testbrowser\` (`SCDASH_TESTBROWSER_STATE`
moves it; tests point it at a temp folder), which stops every later launch from every process until
a person removes it, on the user's word; and a browser started without a proof made in the last ten
minutes is the canary: it runs alone under a machine-wide lock for ten seconds, the count read every
half second, so the first browser class of a run waits ten seconds. The helper starts every browser without Windows' `__COMPAT_LAYER`, under which Edge relaunches
itself (T473, T475), so the process started is the browser; a canary whose started process ends
inside its hold raises `CanaryEnded` after the full ten seconds (count 0, no latch, no proof).
`Edge._end` waits up to 5 s after the kill for the profile's `lockfile` to go; one still there fails
the test and leaves the folder. `test_headless_browser.py`'s `ProfileSingleton` starts the browser
with the variable unset and set and asserts each time that the process started is the browser
DevTools names. `python tools/headless.py status`
prints the count, the latch, the last count read and the proof, and starts and writes nothing.
`tools/headless.py prove` is run only by a task whose brief gives it the proof (T350 stage P did;
after a latch is removed on the user's word, the first launch is a `prove`), never by a crew member
otherwise. Every test that drives `Edge` or the helper with a stand-in (`EdgeHarness`,
`tools/test_headless_scan.py`, `test_run_parallel.Guard`) uses a fake account
read, a temp state folder and no canary hold (R14). `test_headless_browser.py` (a gated browser class)
asks a real test browser over DevTools whether GPU compositing is off, whether its profile's
`Local State` holds the seed or an answer the browser wrote back over it (blank false, a real date
not in the future: the browser's check writes its own value, and that write-back is part of a pass,
plan T350 §4 and §9), and whether the count stayed put. With browser tests on (the default), on
Windows, `run_parallel.py` prints the guard's state before the first unit and the count before and
after in its summary; a latch at the end fails the run, and its last lines say to stop all browser
work, tell the lead and leave the latch.

Measured with the gate off [seen 2026-12-05, T349, the game running]: the whole suite in about
2.6 min at -j 10, 267 tests skipped by the gate, no browser process from the run, the account's
bad-password counter unchanged.

Measured with the gate on, its default since stage E [seen 2026-12-06, the review of stage E, a
frozen copy of `main` with E's files, the game running]: the whole suite, 3189 tests in 23.1 min at
-j 10, OK with 15 skips (none by the gate) and 1 expected failure. `test_page_browser.py` ran as one
unit for 1267.5 s ("66 units (0 split)"): the runner splits a file into classes only when the timing
record holds a long time for it, and a run with the gate off writes its short time back (9.0 s, seen
the same morning), so the file is split only after a gate-on run that no gate-off run has followed.
The account's bad-password count was 0 before, after and in each of 287 reads every 5 s, and no
latch was written.

`timeline` reads `joysticks.expected` from `dashboard/data/config.json` (it takes no `--data`); a
refused list is the default, said on stderr so `--json` stays JSON. `timeline` and `replay` find the game's LIVE folder in the order every command uses (T222; one function, `config.live_folder`, since T248): `--live`, else `live` in `dashboard/data/config.json`, else `SCDASH_LIVE`, else the repo's place in the game install. `--live ""` skips config.json's `live`; an empty `live` in config.json counts as unset. A `live` the file holds and `load_settings` refuses, and a config.json that cannot be read, are said on stderr in the words `run` logs (`config: <note>`), once each (`timeline` of a log leaves the unreadable file to its joystick read). A log path given to either wins. Before T222 both skipped config.json (review T219). Also since T222 (review T236 N2): a plain `timeline` reads the joystick list before the LIVE folder (so its notes come first, and before a "LIVE folder unknown"); both "LIVE folder unknown" texts now also name `"live"` in dashboard/data/config.json; and `timeline --list` never reads the joystick list (it never did).

**The parallel runner** (`tests/run_parallel.py`, standard library only, not named `test_*`, so
`discover` never runs it; its own tests are `tests/test_run_parallel.py`, 27, about 30 s; built by
T113, its review's findings 1 and 2 fixed by T141):

- **Units.** Each test file runs as its own `python -m unittest discover -s dashboard/tests -p
  <file>`; a file whose last run took 150 s or more (`SPLIT_ABOVE`: today the three page files) is
  split into one unit per class with `-k <module>.<Class>.*` (a file's `setUpModule` and
  `tearDownModule` run once in every unit's process). At most `-j` at once (default 10), longest
  first, from a timing record in `%TEMP%\scdash-tests\timings.json` (only units that reached
  unittest's summary are recorded; read back, only finite numbers of 0 or more are kept: a string
  or a null there crashed every run until the file was deleted, T141) and the script's estimates
  before one exists. `-p` may be given more than once (a file matching any pattern), `--list`
  prints the plan, `--serial` runs the same units one at a time; the rest is in `--help`.
- **Output.** One log per unit in `%TEMP%\scdash-tests\run-<time>-<pid>\`; on the console a line per
  unit, each failing unit's blocks, the total in unittest's own form (with `units not finished=N`
  for a unit cut at its limit, crashed before its summary or not started), the wall time and what
  the run used, and after them every line of a unit's log that starts with `***`, with its unit
  (`said by the tests ...`; at most 40, the rest counted; T368's review, F1): a test's word to the
  reader, such as `test_privacy`'s when its log tests skip, which the console would otherwise not
  show. Only a line that starts with `***` counts: under `-v` a test's own print lands after its
  name unless it starts with a newline, as `test_privacy`'s does. Exit 1 on any failure, 130 after
  Ctrl+C or Ctrl+Break, wherever it comes (T141: during the listing too, and a second one while the
  running units are ended, which goes on; a unit whose log was being read when it came is still
  counted).
- **Processes.** Every test process is the runner's child, in its job object (kill on close, no
  breakaway); it ends only processes it started, through their handles (a unit past `--limit`, 45
  min, and every running unit on Ctrl+C). Killed, it takes everything with it **[seen: 70 processes,
  41 of them Edge's, gone at the first look]**.
- **Measured [seen 2026-11-30, an export of `6895cce`, the game not running]:** serial `discover`
  1692 tests in 2162 s; the runner the same 1692, same skips and expected failure, at every `-j`:
  -j 4 583 s, -j 8 302 s, -j 10 223 to 256 s, -j 12 212 to 227 s. From -j 10 the wall time is one
  class, `test_page_browser.FrameInTheBrowser` (212 to 231 s), not CPU (2.5 to 2.7 of 12 cores) or
  memory (5.3 to 5.8 GB committed at -j 10): the tests mostly wait.
- **Found under load:** `test_window_game.TicketWithTheGame` failed once in 9 parallel runs (and once
  in a serial run beside another suite): `GameCase.service` returned when the port answered, before
  `start_reading` had looked for the game. It now also waits for that first look (`probe.calls >= 1`).
- **The test browsers kept out of Alt+Tab** (T114, 2026-11-30): Edge hands its tabs to Windows'
  Alt+Tab list (`Windows.UI.Shell.WindowTabManager`), headless Edge included, and now and then a
  registration outlives its browser: Explorer then shows a dead "SC Dashboard" entry until it is
  restarted. The user's counts after an Explorer restart [seen]: a page run of the old harness added
  1, a run with 13 units cut at their limit added 1 more, and with the switch two page runs and two
  such cuts (28 browsers killed) added 0. Every test Edge starts with
  `--disable-features=msWindowTabManagerPublic` (`test_page_browser.Edge.NO_SHELL_TABS`) and
  registers nothing; `EdgeTabsStayOutOfAltTab` reads Edge's own log for it. Since T350 the switch
  comes from `tools/headless.py`, which puts it on every browser it starts: the tests' Edge,
  the Guide's app tests and the cards' renders.

`--list` reads only each file's first 4 KB and last 64 KB (`<SystemQuit>` was always in the last
714 bytes), so it lists all 409 backups in about 0.2 s. A `PSOCacheGen ...log` is skipped by name:
its first line looks like a session's. A lookup by name (`timeline "<piece>"`, and `replay`) reads
the current Game.log's first line the same way, so a session is found while it is still Game.log;
a backup of the same session, there only while the next launch copies the log, wins (T193). `tests/test_reference.py` belongs to the agent that builds
`reference/`.

The suite is 1615 tests (counted, not run, with T098's second fix round on its tree on 201559f, 2026-11-30; its last whole run was 1611 in 1681 s) and took 6 to 31 min with the
browser tests (seen 2026-11-28: 406 s with the game closed, 373 to 409 s with it running, other test runs going;
488 s for 804 and 495 s for the 865, each with the game running and another whole suite going; 955 in 447 s, four skips, with 4b-A on ddb0aad; 1035 in 688 s, T041 on 30c841c; 1107 in 654 s with the game running, T041 on fe0aded; 1169 in 764 s, four skips, T022 on b218e0c; 1236 in 759 s, four skips, T022's fix round on 5ac04a7; 1285 in 965 s, 12 skips, the game closed at the start and running at the end, T050 on 2b6189f; 1363 in 1088 s, 12 skips (four of them `test_actions` 11 to 14: `Data.p4k` is not found from a worktree), the game running, T026 with its fix round in its worktree on bfd7c95; 1333 in 1269 s, 12 skips, the game running, T004's fix round on 5c904f4; 1411 in 1239 s, 12 skips, the game running, T004 on 6f461dd; 1438 in 1196 s, the same 12 skips, the game not running at the end, T031 in its worktree on 2109eb8; 1455 in 1216 s, the same 12 skips, the game not running, T031's fix round in its worktree on 2109eb8; 1441 in 1411 s, 12 skips, the game running, T042 (settings S2) in its worktree on 2109eb8; 1452 in 1457 s, 12 skips, the game running, T042's fix round in its worktree on 2109eb8; 1496 in 1527 s, the same 12 skips, the game not running, T042's merge onto c4975b2 with its fix round 2, in its worktree; 1531 in 1852 s, the same 12 skips, the game running at the end, T043 (settings S3) in its worktree on b0d3d11; 1541 in 1633 s, the same 12 skips, the game not running, T043's fix round 1 in its worktree on b0d3d11; 1560 in 1612 s, the same 12 skips, the game not running, T027 (stage 4b-C) with its fix round 1 in its worktree on b0d3d11; 1605 in 1679 s, 13 skips (the 12 and `test_open`'s shortcut test, which skips outside a git checkout), the game not running, T027's merge onto c185945 with the gear test's fix, on an export of its staged tree; 1611 in 1681 s, the same 13 skips, the game not running, T098 on an export of its staged tree on 201559f); `-p "test_page*.py"`
runs the page's 131 alone (547 s with T004 on 5c904f4, 566 s on 6f461dd; `LightLookInTheBrowser` about 135 s of them, its walk of every element about 70 s). Stage 1's part is about 10 s
(the 100 MB flood test, which `SCDASH_FLOOD_MB` makes smaller, and the privacy test, which learns
names and ids from the newest local logs for up to 4 s); stage 2's process tests start and stop
real background instances (`test_cli.py` about 85 s for its 24 tests and `test_replay.py` about
27 s, both seen 2026-11-28 with other test runs going, stage 4's
`test_open.py` about 90 s for its 56 tests and `test_window_game.py` about 100 s for its 43, both
seen 2026-11-28 with the game running); stage 3's
`test_wiring.py` took about 16 s for its 81 tests after the wiring review's two fix rounds (2026-11-28); it is 113 with the
base color's, whose `Theme` classes alone take about 30 s (they start real instances for `--base`; seen 2026-11-28, T039). With 64 GB (since 2026-11-28) the suite needs no
`SCDASH_FLOOD_MB` while the game runs; on a PC short of memory, set `SCDASH_FLOOD_MB=5`.

The service (stage 2):

```sh
python dashboard/scdash.py start            # background (pythonw, no window); waits until it answers
python dashboard/scdash.py status [--json]  # pid, port, game seen, log offset, memory, CPU, pages
python dashboard/scdash.py stop             # stops it and writes data/stopped.json; `start` removes it
python dashboard/scdash.py run              # foreground until Ctrl+C, logging to the console too
python dashboard/scdash.py replay "26 Nov 26 (15 11 12)" [--minutes 1.5 | --speed 40] [--terminal]
python dashboard/scdash.py replay <log> --plan dashboard/plan.example.json   # with a plan of its own
python dashboard/scdash.py open [--portrait | --landscape] [--main] [--browser <program>]   # the window (stage 4)
python dashboard/scdash.py page [<name>]                # a page that stands alone (T1160): the service's address when it answers, else the file; no name: the list
python dashboard/scdash.py shortcut [--desktop] [--folder <dir>]   # SC Dashboard.lnk, running `open` via pythonw
python dashboard/scdash.py install [--print]  # the logon task (a Windows setting: only with the user's OK)
python dashboard/scdash.py uninstall          # removes it; a running service keeps running
```

Every service command takes `--data <folder>` (default `dashboard/data`); `run` and `start` also
`--port`, `--log`, `--live` and `--process`. An instance belongs to its data folder: the mutex name
is a hash of the folder, so tests and replays run beside the live one. Tests always pass a
temporary folder, a free port and a log of their own, and never touch `dashboard/data`, port 47826
or the real `Game.log`. `replay` refuses the live port and any folder inside `dashboard/data`, uses
port 47827 and a temporary folder by default (removed afterwards unless `--keep` or `--data`), and
writes the past log into `<data>/replay/Game.log` as its clock reaches each line, so the normal
follower reads it. **A replay never reads `data/plan.json`:** `--plan <file>` copies a plan
(refused over 1 MB, never through a link) to `<data>/replay/plan.json` and the board uses that;
without `--plan` a copy left there by an earlier replay is removed, so there is no plan. The board
runs on the replay's clock.
