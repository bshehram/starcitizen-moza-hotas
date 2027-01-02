# The service and its server (stage 2): life cycle, data files, the request guard, liveness

Moved word for word from this folder's old long notes file: lines 1288 to 1599, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: Stage 2: the service, the server, the page · Life cycle · run.json is trusted only as far as the live process confirms it · Settings · Files in the data folder · Nothing is written through a link · The request guard · A connection takes a worker only with a complete head · What the page gets · Liveness follows the main loop · What it costs at idle [seen, T143, a real `run`, no game, no page] · Where later stages hook in · The page · The follower across a real game launch · Measured (stage 2, 2026-11-27, game not running) [seen] · Learned in stage 2 (2026-11-27, this PC) [seen].

## Stage 2: the service, the server, the page

**Life cycle** (`Service.run()`, the docstring of `service.py` has it in full):

1. `run --background` with `data/stopped.json` present exits 0 at once: a `stop` stays stopped
   until `start` removes the marker. A foreground `run` ignores the marker.
2. The named mutex (`Local\scdash-<hash of the data folder>`) or exit 1. The OS drops it when the
   holder dies, so a crash never blocks a start; a stale `run.json` decides nothing.
3. Something answering on 127.0.0.1:<port> before the bind, or a failed bind: exit 2, with the
   health answer saying whether it is another dashboard or a foreign program. The pre-bind check
   matters: a program bound to 0.0.0.0 does not stop an exclusive bind to 127.0.0.1 [seen].
4. Below-normal priority, stale temporary files of a dead instance swept, a new token,
   `run.json` (pid, port, start time, token, and the process's own creation time), the server.
5. The `user` block of `state.json` is read before anything is saved over it. A `state.json`
   that cannot be opened (held without sharing, or a folder in its place) is never saved over
   until it has been read: one warning, and a new try every `state_save_seconds` and before each
   save. One that opens but is damaged (not UTF-8, not JSON, nested deeper than `json` reads,
   not an object, or over 32 MB) is moved aside first (stage 3 section). No game: read the last
   log once, write its summary if it has none. Game running: read from the top (a restart
   arrives at the same state). **Nothing in this step ends the service:** a read or write that
   fails is logged (`error in the first read`) and redone by `tick()`: the last log's read on
   the next turn, a summary (kept in a bounded queue) and the state save after
   `state_save_seconds`.
6. The loop: game running, poll the log every second (16 MB per turn while catching up); always,
   look for the process every 10 s. Process gone: read the rest, `finish()`, write the summary
   (a crash is only visible this way). A summary's file name is its start time and build, and an
   existing file is never rewritten, so no summary is written twice, across restarts too.
7. Shutdown: changes from the page refused (503) from the moment the stop is asked for, the
   front end stopped, the last state saved under the lock (so after a change already in flight;
   each wait bounded at 30 s: stage 3 section), `run.json` removed (only if it is ours), mutex
   released.

Exit codes: 0 done, 1 another instance holds the lock, 2 the port is taken, 3 a setup failure,
4 the web server's front-end thread has ended.

- A failed save of `state.json` or of a summary is not a setup failure: those are retried.
- `run.json` is different, because without it no command can find the instance, read its
  token or stop it. Its write is retried every 2 s, and after 20 s the service logs why and
  exits with 3. Until then `status` and `stop` see a held lock and nothing to talk to.
- The main loop looks at the front-end thread every turn, and at least every 10 s. When it
  is gone the service shuts down in the usual way and exits with 4, so the next start or the
  scheduled relaunch brings up one that works.

`start` launches the background process through `service.launch_background()` (pythonw,
detached, out of the caller's job), or, with the logon task installed, asks the scheduler to start
it (`_through_the_task` in `scdash.py`, stage 4: "Stage 4: the logon task" below).

**run.json is trusted only as far as the live process confirms it.** Healthy means the named
mutex is held *and* the health answer carries run.json's pid and start time. The mutex is the
truth: with nobody holding it, whatever answers on the port is not ours, even a program that
repeats run.json's answer. `status` reports it as another program, and no command sends it a
token (`stop` removes the stale run.json). A run.json without `created` matches no process.
When the lock is held but nothing answers,
`status` checks run.json's process: a live python(w).exe created at the recorded time (to the
millisecond, both read from one snapshot of the process table) is "ours, not answering" (hung,
suspended or busy), and `stop` and `start` refuse to act on it. No handle is opened to another
process but one kind (since T452, DECISIONS TL-13: `winutil.open_to_wait`, `SYNCHRONIZE` and nothing else, to the RSI Launcher's processes, so it can only wait for their end; never kept to the game's), and nothing in scdash ever signals, suspends or ends one (the messages it sends other programs' windows are three: T1243's, which shows the dashboard's own minimized window again without the focus, `winutil.bring_back`; and two `WM_CLOSE`: the service's to the dashboard's window, the one it opened itself (stage 4) or, at the RSI Launcher's exit, the one found by its profile folder (T452), and one to the RSI Launcher's main window after a game quit read in the log, with `window.close_launcher_after_quit` (stage LW); a `schtasks` that `task.run` started itself and that has not ended within 30 s is ended by `subprocess.run`'s own timeout, through the handle it holds); a test scans the source for
both. The tests end only processes they started, through their Popen handles, and stop `start`ed
instances through the shutdown endpoint; one that will not stop fails the test.
A killed run runs none of that (no tearDown, cleanup or atexit), and `start` launches out of the
caller's job, so on Windows the test run holds a job object (`tests/test_service_helpers.py`,
`contain_the_run`, done on import) with kill-on-close and no breakaway. Every process the run starts
is in it (a `start`ed or spawned instance, a replay, a stand-in game, a headless Edge); `start` and
`open` take their launch-without-breakaway fallback there; and the system ends them all when the
run's handle to the job closes, at the run's end, killed or not. Nothing is ended by its number, and
only the run and what it starts are in the job. `SCDASH_TEST_NO_JOB=1` runs without it: then `start`
and `open` really leave the caller's job, and a killed run can leave their processes behind.
`test_cli.Breakaway` keeps the first, breakaway attempt tested with a mocked launch either way;
`test_cli.Containment` checks the job (a killed run's instance and stand-in game end with it); it is
skipped only off Windows or with the opt-out set, and otherwise fails when the job is not on. In
`test_cli.py` and `test_replay.py` each clean-up is registered the moment its thing exists
(`addCleanup`), and the clean-up of an instance (`end_instance`) keeps asking while the folder's lock
is held, so one still coming up is stopped as soon as it answers (since 2026-11-28). Both modules
end with `assert_only_the_run_left()` (`tearDownModule`): the run's job must hold the run alone
again within 15 s, or the error names what is left, so a missing clean-up is not hidden by the job.

**Settings** are bounded on both sides (`config.BOUNDS`); a value outside is a mistake and takes
the default with a note in the log. `joysticks.expected` (T207), a list, is judged whole by
`config.judge_joysticks`: at most 8 entries, each a label (1 to 24 characters, unique), a name (1
to 128) and a GUID prefix (8 hex digits, or null for the name alone); a list that breaks any rule
is refused whole and the MOZA pair stands, with one note that names no value from the file.
`replay` copies the past log into its own folder first
(`<data>/replay/source.log`) and feeds from the copy, so replaying the live `Game.log` never holds
it open.

**Files in the data folder**, all written to a temporary file (`.scdash-tmp-<pid>-<hex>-<name>.tmp`,
a prefix only the service uses, swept at start when its writer is gone) and renamed: `run.json`, `stopped.json`, `state.json` (the public
state plus the `user` block: the quick timers and the view picked by hand; loaded at start, saved
at most every 10 s and only on change, and at once after a change from the page),
`places.json` (T1109: the places 5.0 logs as a number alone; "A quantum target given as a number" below),
`unmapped.json` (`locations`: codes with no name, at most 2,000; `contracts`: contracts the
contract table could not place, at most 500, keyed by a hash of contract, generator and title;
both merged across sessions, the oldest first seen going first), `state.damaged.json` and
`unmapped.damaged.json` (a damaged file moved aside; later ones `state.damaged-2.json` to `-5`,
the first copy never replaced),
`sessions/<start>_<build>.json` (newest 500 kept; an undated `session-<hash>` name counts by its
file time), `service.log` (1 MB, one rotated copy), `config.json` (the user's: read, and since
settings stage S3 one key of it written on `POST /api/settings`, "The settings pop-up" below),
`plan.json` (Claude's, read only). Every JSON file goes through `server.json_text()`,
so no text it holds can make it unsaveable (a lone surrogate becomes U+FFFD, a NaN null).

**Nothing is written through a link.** No write, sweep or prune goes through a junction or
symbolic link below the data folder: `service.link_on_the_way()` checks each part of a path with
`lstat`, following nothing. Such a write is skipped and logged once, and the service runs on.
`service.log` itself is checked (it is appended in place), and `replay` refuses a linked
`replay/` folder or file. The start-up sweep takes only names `atomic_write` makes: an ASCII pid
of 1 to 10 digits, 8 lower-case hex digits, an ASCII file name. A hard link is not covered by
these writes: it is not a reparse point. (The rig files served from `web/rig/` do exclude hard
links: stage 3 section.)

**The request guard** (`server.py`): every request needs exactly one `Host` of
`127.0.0.1:<port>` or `localhost:<port>` and an origin-form target, reads included; a
`Sec-Fetch-Site` other than `same-origin` or `none` is refused on every route. `CHANGE` routes
also need `X-SCDash-Token`, an `Origin` of this server, exactly one `Content-Type:
application/json`, a `Content-Length` of ASCII digits (at most 64 KB) and a JSON object (one
nested too deep is a 400). A longer body is answered 413 from its head alone; the worker then
ends its side of the connection and reads and drops the declared body, at most
`REFUSED_DRAIN_BYTES` (1 MiB) for at most `REFUSED_DRAIN_SECONDS` (1 s), never past the request's
5 s deadline, one read at a time (`Handler._drain_refused`, T444). The guard's 403s and its 415,
all given before the body is read, drain it the same way when there is exactly one
`Content-Length` of ASCII digits (`Server._unread`); a 411 (a missing, doubled or invalid length)
never drains. Before T444 the worker closed with the body unread: a socket closed while its
client's bytes are unread or still coming answers with a reset, and on Windows a reset that
reaches the client before it has read the answer throws the answer away, so a client late to
read (under load) got no answer (seen once, 2026-12-07, a 413 in `test_wiring.PickGroupRoutes`
at -j 10). Not drained: the front end's own refusals (431, its 403 for a wrong Host, 503), which
drain only what has already arrived (`_drain`), and a worker's 400 "bad target", 404 and 405.
Tests: `tests/test_refused_body.py`. `PRIVATE` routes and streams need the token
header and a `Sec-Fetch-Site: same-origin` that must be present; the token is never accepted in a
URL. Every `route()` and `stream()` call names its guard (no default), and `route()` refuses a
non-GET route without the token, so a later stage cannot register an unguarded endpoint by
mistake. The token reaches the page only inside the served HTML (`<meta name="scdash-token">`);
`/api/health` carries the program's name, pid and start time and nothing else. The page has a
strict Content-Security-Policy (no inline script or style).

**A connection takes a worker only with a complete head** (`_FrontEnd` in `server.py`, since
the fix round of 2026-11-27). One thread with `selectors` reads every new connection's head
without blocking:

- the first byte within 1 s and the whole head within 5 s;
- at most 16 KB and 40 header lines, refused with 431 the moment it goes over, before the rest
  is read;
- `Host` checked there (403);
- only then one of the 16 worker slots, or a 503 when all are busy;
- at most 64 connections waiting for their head, the oldest dropped beyond that.

The worker still runs the whole guard itself, and a changing request's body must arrive within
what is left of the 5 s (a watcher thread cuts it). A failed front-end turn is logged at
WARNING: the first in full, then at most one line a minute with a count. The `requests` and
`refused` counters are bumped under a lock.

Endpoints: `GET /` (`/app.js`, `/style.css`), `GET /theme.css` (the base color), `GET /daylight`, `/ores`, `/blueprints` and `/contracts`, each with a slash at its end too (`server.PAGES`: a page that stands alone, `docs/<name>/index.html` byte for byte, a 404 until it is built, no token in it, its own policy; `config.PAGES_DIR`, T1160; tests `test_pages_route.py`), `GET
/rig/rig.json` and `/rig/<name>.png` (stage 3), `GET /rig/actions.json` (the actions list, from the
data folder: "The actions list's start-up step" below), `GET /api/health`, `GET /api/status`, `GET /api/state` (the last payload), `GET /api/stream`,
`POST /api/shutdown`, stage 3's four `CHANGE` routes `POST /api/view`, `/api/view/live`,
`/api/timers/add`, `/api/timers/remove`, settings stage S3's `POST /api/settings`, and plan DX's `POST /api/dismiss` (a box dismissed by its key, stage DX-S). [`STATE.md`](../STATE.md)'s last section has each one's
body, answer and error codes. At most 16 requests at once (once their head is in), 64
connections waiting for a head, 5 s to send one. The shutdown reason is logged through `repr()`,
cut at 80 characters.

**What the page gets** (one JSON line per event-stream message, `event: state`): `service` (mode,
pid, game running and since, log found, replay info, terminal on, and `theme`: the base color's
revision, no color), `clock` (`rate`, `real`,
`virtual`: the page's now is `virtual + (Date.now() - real) * rate`, which is the system clock in
live mode and the replay clock in a replay; `session_end` once the game is not running), `flags`
(clock-dependent facts the service computes: `hangar_stuck`), `state` (`to_dict(private=False)`),
and since stage 3 `board` (`board.build`'s payload, never null; [`STATE.md`](../STATE.md)).
Sent only when it differs from the last one, merged to at most two a second, `retry: 3000` and a
keepalive event (`event: keepalive`, its data the interval in seconds) first, then a keepalive
whenever nothing was written for 15 s (`keepalive_seconds`), at most 4 pages; a closed page is
noticed within a second by peeking at its socket. Nothing half-read goes out while the service
catches up on a large log (stage 3 section below).

**Liveness follows the main loop** (T141). The keepalives come from each page's own thread, so
before T141 a loop stuck while the server answered looked live to the page for good. The loop
stamps a heartbeat (`_beat`) at each turn, under the lock, and at each piece of a read. A watchdog
thread (`_watchdog_run`, a look every `WATCH_SECONDS`, 1 s, `_watch(now)`) holds the one verdict,
`_stalled`, that the state `Hub`'s `stalled=self._loop_stalled` and `status`'s `loop.turning` both
read, so they agree and the first page to connect during a stall is refused too (review T143: each
page's thread judged for itself before). It says stalled once the stamp is older than
`LOOP_STALE_SECONDS` (30 s: the loop's longest healthy gap is its 10 s wait, capped by
`SERVER_CHECK_SECONDS` whatever the settings, plus one turn's work, about 15 s at worst) and has
stayed so, unmoved, for `LOOP_CONFIRM_SECONDS` (2 s); the next `_beat` clears it at once. After the
PC wakes from sleep `time.monotonic` (GetTickCount64 on Python 3.12 here) has counted the sleep and
a wait's time-out has not [ref: Microsoft Learn, WaitForSingleObject], so `_wait` waits in slices of
at most `WAIT_SLICE_SECONDS` (1 s) against its monotonic deadline: the loop turns within about a
second of the wake, inside the confirm window (review T143). `scdash.py open` opens nothing while
`loop.turning` is false: no page could connect, and the window would be a second one. While the
verdict holds, each stream ends within a second and a new one gets 503 before anything is written:
a reconnect gets neither a keepalive nor the stale state, so the page keeps its banner up instead
of flapping. Seen in headless Edge (T141's probe, with the bound patched to 4 s and a loop held 45 s):
before, no banner at all; with streams ended but reconnects accepted, the banner flapped every
few seconds; as built, the banner went up 4.5 s plus the page's 2 s after the bound and stayed up
until 3 s after the loop turned again. The stall is logged once (`the main loop has not turned
for N s`) and so is its end (`the main loop turns again`); `status` has a `loop` block (`STATE.md`)
and its text prints `Warning   main loop not turning for N s` then. A loop that has ended (a stop)
is not a stall. Tests: `test_server.EventStream.test_a_stalled_source_*`, `test_service.HungLoop`
(the loop held on purpose through its lock). `_beat` writes the stamp and clears the verdict in one
hold of `_stall_lock`, so a turn landing between the watchdog's check and its set cannot leave the
verdict on a fresh stamp (review T143's confirming round, shown with a forced interleaving).
**What it costs at idle [seen, T143, a real `run`, no game, no page]:** about 3 more wake-ups a
second (the watchdog's look and the wait's slices): over 60 s quiet, 0.08 % of one core and 6.2
context switches a second before, 0.16 % and 8.9 after; over 240 s with tests running beside it,
0.15 % against 0.18 %. Still within the build's budget of "effectively zero"; one timer doing both jobs (a
watchdog that notices its own gap after a sleep, instead of the slices) would take one wake-up back.

**Where later stages hook in:**

- Stage 3, the page: built ("The page (stage 3)" below). A new view is a renderer in
  `RENDERERS` in `web/app.js`; a new changing endpoint goes in `Service._register()` behind
  `CHANGE` and through `_locked_change()`, which gives it the lock, the 503s and the save before
  the answer. The page reloads itself when the payload's `service.pid` or `service.started`
  changes, so it never posts with a dead token.
- Stage 4: `open`, `shortcut` and the window with the game exist ("Stage 4: the window" below),
  and so do `install`, `uninstall` and `start` (and so `open`) through the task, with the
  moved-interpreter check read from `data/task.json` ("Stage 4: the logon task" below). The switch
  is in `scdash.py`'s `_ensure_running`, not in `launch_background()`, whose docstring still says
  it belongs there.
- Stage 4b: built through stage B ("Stage 4b-B" below): a subclass of `Hub` with its own
  `serve()` (`server.ByteStream`; `publish()` keeps only the newest payload, right for a state and
  wrong for a terminal) registered with `server.stream("/api/terminal/out", stream, PRIVATE)`,
  read on the page with `window.scdash.openPrivateStream(path, onData)` (fetch with the token
  header over the close-delimited response, reconnecting by itself), and four `CHANGE` routes
  (keys, size, start, stop); the `terminal.enabled` setting already lays the page out with the
  region (`data-terminal` on `<html>`). Stage C put the window's key in front of them ("Stage 4b-C"
  below).

**The page** (direction B, "Avionics"; the working folder with all three directions and their captures is the git-ignored
`data/design/`): the strip (time and date, state,
joystick pass or fail with a quiet "other order" note, session, location, ship), alerts across the
top of the view, the view region (a "Now" placeholder in stage 2, the views since stage 3), the
feed (major and alert lines; how many depends on the view and the window, stage 3 below; minor
ones stay out, `SHOW_MINOR` in `app.js`), and the terminal region when the setting is on. Nothing below 18 px; texts that can come from the log carry `unicode-bidi: isolate`. One
event stream, one one-second timer, only changed text redrawn. When the stream has been gone 2 s,
the red banner takes the strip's place (its figures are stale then) and the rest is dimmed; it
covers nothing else. A stream that stays open but carries neither a state nor a keepalive for
33 s (two keepalive intervals and 3 s) counts as gone too: the banner goes up at once and the
page opens a new stream 5 s later.

**The follower across a real game launch** (stage 2) was proved with the stage 1
follower on 2026-11-27 at 12:57 PM, and with the service itself that evening: it followed a
first launch that began with no `Game.log` at all, and a second launch at 6:13 PM where the game
emptied the log in place under the same file id and the backup appeared at the old session's
full size. The service logs what the proof needs to `data/service.log`: `log facts (...)` lines with the log's size, file
id, volume, created and modified times and first line, at start, when the game appears and ends,
when the log is emptied and when a new session begins; `the session ... ends in the same file,
read to offset N`; `a new session starts in the log at offset 0: first line ... (was ...)`; and
30 s and 120 s after the game appears, `newest backup (...)`, which compares the newest backup's
first line and size with the session that ended in place and says `same size, rotation
undisturbed` when they match. To run it: `start` with the game closed, launch the game from the
launcher, stay at least two minutes, quit, wait ten seconds, then read those lines.

### Measured (stage 2, 2026-11-27, game not running) [seen]

Taken from the real service started with `start` (pythonw, below-normal priority), through its
own `/api/status`: `cpu_s` is `os.times()` user plus system, memory is `GetProcessMemoryInfo`.
Windows' own counters (`Win32_PerfFormattedData_PerfProc_Process`) gave the same private working
set to the kilobyte. Each run used a temporary data folder, a free port and a stand-in "game"
process (a renamed copy of `PING.EXE`). Scripts were scratch files.

| What | Measured | Budget |
| --- | --- | --- |
| Idle, no game, one page connected, 10 min | 0.47 s CPU = **0.078%** of one core; **23.4 MB** private working set, 35.0 MB working set, 25.2 MB committed | effectively zero; 30 MB |
| Game "running": the afternoon log of 2026-11-26 written at its real pace (766 KB, 47 events, 30 state sends in the window), one page, 10 min | 0.69 s = **0.115%** of one core; **21.6 MB** private working set, 33.2 MB working set | 0.2%; 30 MB |
| Replay of that session in 2 min (about 43x) | **0.46%** of one core over the replay; 24.4 MB private working set at peak | none set |
| 100 MB of junk appended twice to a followed log | first flood 21.3 -> 24.3 MB (a one-time step: the 1 MB read pieces), second 24.3 -> 24.3 MB; peak working set 37.9 MB; about 1 s CPU and under 1 s each | must not grow |

**After the fix round of 2026-11-27 (evening), by the builder and again by the reviewer
[seen]:**

| What | Before | After |
| --- | --- | --- |
| Idle, one page connected, 5 min | 0.067% of one core, 22.2 MB | 0.060%, 23.2 MB (the gap is noise: every version landed on 21.5, 22.2 or 23.1 MB across runs) |
| Connections sending 6.5 MB request heads for 10 s | 2 connections: 8.2 s of CPU, and a 10 MB step that stayed | 16 connections: 1.3 s of CPU, memory flat |
| A foreign page's preconnect flood (64 waiting, plus the stream) | the real page and a separate client got 3 of 16 answers | 16 of 16, and the stream stayed up |
| 300 idle connections | threads 3 to 19 and back | no thread added; at most 64 wait, each dropped after a second |
| 3,000 dropped or refused connections | - | threads 3 to 3, handles 175 to 175 |

One limit left as it is: under a local flood of about 290 connections a second, a client that
waits 200 ms before sending its head was pushed out of the waiting list 14 times in 41. Clients
that send at once, as browsers and the command line do, always got through.

Most of the idle cost is the process check (about 5 ms every 10 s, see below); the rest is the
server's half-second poll and one wake-up a second per connected page. Not yet measured: the same
with the real game running, and the window (stage 4).

### Learned in stage 2 (2026-11-27, this PC) [seen]

- **A refused connect to 127.0.0.1 takes about 2 s on Windows** (4 s to `localhost`, which tries
  ::1 first). A listener accepts at once, so every probe connects with a 0.5 s timeout and reads a
  timeout as "nothing there"; the HTTP answer then gets 3 s.
- **A program bound to 0.0.0.0:<port> does not stop an exclusive bind to 127.0.0.1:<port>**, so
  `run` first checks whether anything answers on the port. Two binds to 127.0.0.1 are refused
  (10048), with or without the other side asking for address reuse.
- **A Toolhelp process snapshot costs about 5 ms** with about 270 processes: 2.9 ms for the
  snapshot, the rest walking it through ctypes. The `NtQuerySystemInformation` table that
  replaced it costs 2.6 ms (3.9 ms for Toolhelp in the same run, 266 processes), with the same pids
  and names and creation times equal to `GetProcessTimes` to 100 ns.
- **Windows' monotonic clock moves in steps of about 15.6 ms**: a test that sets a 1 ms interval
  and checks at once sees no time pass (tests set `Service._next_probe = 0` instead).
- **The page's Content-Security-Policy forbids inline `style` attributes.** The mockup's hidden
  icon sprite (`style="position:absolute"`) took a line of height and pushed the feed off the
  bottom until it got a class. Its meters (`style="--v:.62"`) are set with
  `element.style.setProperty("--v", ...)` instead (stage 3's `meter()`), which the policy allows.
- **Headless Edge:** `--virtual-time-budget` never finishes while an event stream is open. A plain
  `--screenshot` works, because the server sends the current state the moment the page connects.
  Add `--force-prefers-reduced-motion` to see an alert without its 160 ms fade (the stylesheet
  honors reduced motion).
- **`start`'s detached process outlives the shell that started it** (DETACHED_PROCESS plus
  CREATE_BREAKAWAY_FROM_JOB, falling back without breakaway if a job forbids it). Under pythonw the
  standard streams are None; `scdash.py` points them at the null device first.
