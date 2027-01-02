# The terminal: its program, and the terminal in the server and the service

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 4687-4973. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

**Security: nothing in this file is condensed or cut.** It states the properties the security tests hold, with the test that fails without each. Read it whole before you touch the code it names.

Sections:

- Stage 4b-A, the terminal's program: what a `Session` does, sizes, the end, the settings are trusted
- Rules the code keeps, with the test that fails without each (4b-A); `NothingEndsAProcess` now
- Learned on this PC; measured; not proven here (4b-A)
- Stage 4b-B, the terminal in the server and the service: who runs where
- Rules the code keeps, with the test that fails without each (4b-B)
- Learned on this PC; measured; not proven here (4b-B)

## Stage 4b-A: the terminal's program (2026-11-28)

`scdash/terminal.py` and the "terminal" block at the end of `scdash/winutil.py`. Nothing here reads
a setting, opens a socket or knows about the page; stage B decides what to start and calls:

```python
program, why = terminal.find_program(setting)          # (None, why) when there is none
text = terminal.compose_brief(root, brief, note)        # B writes it to its private folder
argv = terminal.command(program, brief_file, session_id, resume, arguments)
run = terminal.Session(argv[0], argv[1:], root, terminal.child_environment(os.environ,
                       terminal.persistent_environment_names()), cols, rows, priority, on_output, on_exit)
run.start(); run.write(b"..."); run.resize(100, 30); run.stats(); run.stop()
```

The program's environment (`child_environment()`, pure) is the service's without the `CLAUDE*`,
`MCP_*` and `VSCODE_*` names the user's or the system's stored environment does not define, with
`TERM`, `COLORTERM`, and since T110 (the user's ask, 2026-11-30) `CLAUDE_CODE_HIDE_CWD=1` and
`CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false` (no working folder in Claude Code's start-up logo, no
prompt suggestions [ref: code.claude.com/docs/en/env-vars]) unless a stored name already gives one
its value. The docs say prompt suggestions need Claude Code 2.1.238 or later; the `claude.exe` the
panel starts reports 2.1.332 **[seen 2026-11-30, `claude --version`]**. That the real Claude Code
honors them is not seen yet: the user's look at the panel.
Since T105 it also always carries `SCBOT_SESSION_KIND=dashboard`, every other spelling of the name
removed (never through `ENV_DEFAULTS`, which would keep an inherited value): the SCBOT guard's
hooks inherit it and label this session DASH (`tools/scbot.py`, `DASHBOARD_KIND`; DASH-N until `fa8c3d9`). Everything
the dashboard's Claude starts inherits it too; only the guard's hooks read it.

**What a `Session` does.**

- `start()` makes a job (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, no breakaway), a pseudo-console of
  the size asked for and the program, in one `CreateProcessW` whose start-up attribute list holds
  the console and the job: the program is in the job from its first instruction. What it starts
  itself, attached to its console or detached, was in the job too [seen]; a process started through
  the system's management service (WMI's `Win32_Process.Create`) was not, and outlived `stop()`
  [seen, T040]; a scheduled task or a service would be the same [verify]. It raises
  `TerminalError` with a reason that names the program's file only; then nothing is left open. The
  program must be a full path, and a NUL in it, an argument or the folder is refused (Windows cuts
  the command line at a NUL, and the dashboard's own options would be lost [seen, T040]). It
  takes 15 to 94 ms (below).
- Three threads. The **reader** owns the screen pipe: `on_output(data)` gets every piece it reads
  (at most 64 KB; about 4 KB in practice, the pipe's size), in order, on that thread, and closes the
  pipe when it ends. The **writer** owns the keyboard pipe: `write()` only appends to a queue of at
  most 1 MB and returns False when it is full or nothing runs, so it never blocks; the writer also
  applies the newest size `resize()` asked for. The **finisher** waits on the process handle.
- **Sizes.** `resize()` is held to 20..400 by 5..200, records the size and returns at once; the
  writer applies the newest one (a storm is one call). `ResizePseudoConsole` can block while the
  console host cannot deliver output [seen, T040: a reader held in `on_output` and about 700
  resizes], so it runs under the console handle's own lock only, never one `stop()` needs. A size
  asked for before or during `start()` is applied once the program runs (it was lost before,
  T040 finding 3). The finisher takes the handle out under that lock before closing it; a resize
  blocked inside Windows for longer than 3 s does not hold the close up.
- **The end.** When the program ends, the finisher waits until the console host has been quiet for
  50 ms (at most 200 ms), ends the job (whatever the program left behind), closes the console on
  its own thread, waits for the reader's last piece, then calls `on_exit(code, seconds)` once.
  Within half a second of the end, after the last output.
- `stop()` ends the job at once and returns when the tree is gone (at most 5 s), from any thread
  and any number of times. Called from `on_output` it does not wait for the finisher (which
  waits for the reader to drain): it waits for the job to be empty instead. Elsewhere it returns
  once `on_exit` has returned, or, when the finisher is held up past the timeout (a callback that
  does not return), as soon as the job is empty. `stopped` says that `stop()` ended the run; the
  processes then get exit code 1. A `stop()` that lands while `start()` runs ends the run once
  `start()` has it.
- `stats()` is the job's process count, CPU seconds and peak committed memory, the last figures
  once the run has ended.
- **The settings are trusted** (the user's decision, 2026-11-28, about 3:50 PM, relayed by the
  lead): `terminal.program`, `arguments` and `brief` stay in `config.json`, with no private
  settings file and no allow-list, and are taken as the user's own. `command()`'s refusal is a
  best-effort guard against a mistake in them, not a boundary: it refuses a NUL, a first argument
  that is not an option, `--`, the words bypassPermissions and dangerously-skip-permissions in any
  spelling, the options in `REFUSED_OPTIONS` (`--settings`, `--allowedTools`, `--permission-mode`
  with any value, `--mcp-config`, `--bg`, `--exec`, `--remote-control`, `--bare` and the rest of
  T040's list, with the aliases `--background`, `--remote` and `--from-pr` its reviewer found
  afterwards) and those the dashboard sets itself; an option it does not know passes. Its `lead`
  argument (words right after the program, never from a setting) is how the tests put the
  stand-in's path and mode first. **That changes `CONTRACT.md`, "The command line":** stage B's
  tests pass the stand-in through a constructor argument of the service, not through
  `terminal.arguments`.
- Nothing typed or shown reaches a log line or an exception: sizes, counts and type names only.

**Rules the code keeps, with the test that fails without each** [seen 2026-11-28: each taken out
in a copy of the folder, and the test failed]:

| Rule | Where | Fails without it |
| --- | --- | --- |
| `STARTF_USESTDHANDLES` with the three handles null | `start_in_pseudo_console` | `ThroughTheServicesParent` tests 1 to 6 (and `InThisProcess` when the run's stdout is a pipe) |
| `SetConsoleCtrlHandler(NULL, FALSE)` before the start | `start_in_pseudo_console` | `ThroughTheServicesParent.test_5_ctrl_c` |
| The job from birth (`PROC_THREAD_ATTRIBUTE_JOB_LIST`) | `start_in_pseudo_console` | `TheTree` tests 7 and 8 |
| The end from the process handle, not the pipe | `Session._wind_up` | test 6 in both classes |
| The console never closed on the reader's thread | `Session.stop`, `_wind_up` | `TheReaderThread.test_stop_from_on_output` |
| The quiet wait after the end | `Session._wind_up` | test 6 in both classes, in 6 of 8 runs: the last output can come after the process has ended |
| Nothing typed or shown in a log | `Session` | `NothingTypedOrShownIsLogged` (the reader, `write()` and a callback's exception text) |
| No breakaway; the finisher ends what is left | `kill_on_close_job`, `_wind_up` | `TheTree.test_the_job_allows_no_breakaway`, `test_what_the_program_leaves_behind_ends_with_it` |
| `stop()` during `start()`; a thread that cannot be made | `start`, `_abort_start` | `StartFaults` |
| No handle inherited; NUL and a short path refused | `start_in_pseudo_console` | `StartFaults` |
| Sizes on the writer, kept across the start, the close after a resize in flight | `resize`, `_apply_size`, `_wind_up` | `Resizing` (the storm with a stalled reader among them) |
| The brief changed between the check and the read | `compose_brief` | `ComposeBrief.test_a_file_swapped_between_the_check_and_the_read` |

Two of T040's mutations are equivalent: `CreateProcessW` without the program as its first argument
(with a full, quoted path Windows starts the same file; a short path is now refused before the
call), and a call through `getattr()` with a computed name (no reading of the source can see it).

A job assigned after the start instead of at birth would pass tests 7 and 8 (the stand-in starts
its children later); `NothingEndsAProcess` keeps `AssignProcessToJobObject` out of everything but
`winutil.py`, and nothing uses it.

**`NothingEndsAProcess` now** (`test_service.py`): still nothing signals, suspends or ends another
program's process, and `OpenProcess` appears nowhere (since T452 once: in `winutil.open_to_wait`, with
`SYNCHRONIZE` alone, called from `window.EndWatch` alone; `test_the_one_process_handle_is_a_wait_on_the_launcher`,
and `test_no_process_handle_is_ever_opened` rewritten as `test_no_process_handle_is_opened_outside_winutil`).
New: `TerminateJobObject`, `CreateProcessW`,
`CreatePseudoConsole` and `AssignProcessToJobObject` appear in `winutil.py` only, and the winutil
functions that reach them (found with `ast`, through module-level aliases and through each other)
are referenced from `terminal.py` only.

**Learned on this PC** (Windows 11 build 26300, Python 3.12.10, 2026-11-28) [seen]:

- **Typed non-ASCII arrives intact, but not always as a plain key.** "é" comes as one key-down
  record with its character. "☃" comes as Alt down, two numpad keys without a character, and the
  Alt key-up record carrying U+2603; an emoji as two such sequences, carrying its two UTF-16
  halves. A program that reads only key-down records loses them. The stand-in reads the Alt
  key-up too, as libuv's Windows console reader does [ref: libuv's `src/win/tty.c`, from memory,
  not re-read]. Whether Claude Code reads them is not shown: only typing into the real panel can.
  If it does not, the console host's own offer of win32-input-mode (`ESC[?9001h` at the start) is
  a way to send exact key records; a decision for stages B and D.
- **The console host rewrites the colors it passes on** (`ESC[31mRED ESC[0m` arrives as
  `ESC[31mRED ` with the reset merged into the next sequence, and a 24-bit foreground and ground
  as two sequences); the text bytes, box-drawing characters and the emoji arrive as written.
- **The last output can come after the process has ended**: with no quiet wait, `on_exit` came
  before the stand-in's last line.
- **Handle counts swing with the garbage collector.** CPython 3.12 on Windows backs each lock with
  a kernel semaphore, and a test's wrapper and its Session point at each other: without
  `gc.collect()` 30 runs moved the count by +44, -55, -11; with it 190 before and 190 after, every
  handle type equal. The first failed start in a process keeps about 11 handles for good (a
  registry key, a mutex, ETW registrations); later ones keep none.
- `shutil.which("claude")` looks in the working folder first unless
  `NoDefaultCurrentDirectoryInExePath` is set: the agents' shells set it, a start from the desktop
  shortcut does not [seen, T040], and the service's working folder is the repo root. So
  `find_program()` walks the PATH's absolute folders for `claude.exe` itself, never the working
  folder, and a `claude.cmd` earlier on the PATH does not hide a `claude.exe` further on.

**Measured** (2:48 PM, the game running, in the test process, 20 starts of the stand-in):

| What | Measured |
| --- | --- |
| `Session.start()` (job, console, `CreateProcessW`, threads) | median 47 ms, 31 to 94 ms (15 to 16 ms in two runs earlier, game not running) |
| From `start()` to the first output byte | median 73 ms (Python's own start included up to `READY`: 123 ms) |
| The console host (`conhost.exe`, a child of the parent), private working set | 1,004 to 1,016 KB, median 1,008 KB (5 readings, 1 s after the start) |

**Not proven here:** Claude Code itself in the pseudo-console (the research's §3 ran it once,
outside the repo); typed non-ASCII into Claude Code (above); Windows before 11 24H2, where
`ClosePseudoConsole` waits for the screen pipe (the code never closes it on the reader's thread,
but no such Windows was at hand).

## Stage 4b-B: the terminal in the server and the service (2026-11-29)

`server.ByteStream`, `terminal.key_bytes()` and `terminal.Terminal`, and in `service.py`
`_setup_terminal()`, the four routes, `private_folder()` / `PrivateFiles`, `status`'s block and
the order at the stop. **[`STATE.md`](../STATE.md), "The terminal", describes the settings, the
endpoints, the stream, the status and the rules as built**; this section is how the code keeps
them. Built in a worktree (T026) beside settings S1; `terminal.enabled` stays false everywhere
but in tests until stage D is committed.

**Who runs where.**

- `Service.__init__` makes the stream and the `Terminal` when the mode is live (until stage S4-A,
  only with `terminal.enabled` true: "Stage S4-A" below); the block is filled from `config.DEFAULTS`
  and read once, but for `enabled`, which is live since S4-A.
  `Service(terminal_lead=(), private_dir=None)`: the lead goes to `terminal.command()` and
  nowhere else, and only code gives it (the tests through the constructor, or `terminal_host.py`).
  Since stage 4b-C every terminal route also needs the window's key ("Stage 4b-C" below); the
  tests get it the way a window does (`TermCase.cookie`).
- `_run` calls `terminal.begin()` once the lock is held (it reads `terminal.json`, sets the first
  status, starts the `scdash-terminal` thread) and `_close_terminal()` first in its `finally`,
  right after `_closing` is set, before the server stops (at most 5 s).
- The four routes check `self._closing` themselves and never take the main loop's lock
  (`_locked_change()` is not used: a key must not wait behind a long log read, test 7); the body
  is checked with `body_fields`, then `Terminal.keys/size/start/stop`.
- `Terminal`'s own lock guards its state; it is never held while a `Session` is started or
  stopped or a file is written (`_launch`, `_finish_end`, `_record` work outside it, with a
  token per run so a stop that came meanwhile wins). Lock order: the `Terminal`'s lock, then the
  stream's; the stream calls `on_attach` / `on_idle` outside its own lock, so a reloaded page's
  attach can be told before the old page's going: `_idle` drops a going told while
  `stream.attached`, the linger (`tick`, `_due`) asks `stream.attached` too, for an attach
  not told yet (T065 F2), and `_attached` counts a reader (and autostarts) only while the
  stream holds one, for an attach told after its reader and a newer one have gone (T065 N1). An exception in either callback is passed over by the stream and
  logged by its type once (`ByteStream(log=)`, the service's log).
- `_launch` wraps `_launch_steps`: an exception it does not turn into a reason (`TerminalError`,
  `OSError`) is logged by its type and leaves `failed`, "The program could not be started
  (<type>).", with a `Session` it made stopped (`_abandon`), never `starting`.
- `_finish_end` (a stop, the linger) writes `terminal.json` (`running` false) before it stops the
  tree, so a service killed during the stop's wait does not start `interrupted` (T065 F3). A
  `stop` with nothing running changes nothing.
- `ByteStream.feed` fills a newest piece under 4 KB (`JOIN_BYTES`, a `bytearray`) before it makes
  new pieces, so every piece but the newest holds 4 KB or more and what is kept is bounded in
  memory as well as in bytes (T065 F4); `_kept` and `_since` copy under the lock (the newest
  piece can grow after), and `_since` walks the tail from its newest piece. A reader behind the
  tail's start while the tail starts inside the head is sent the missing bytes from the head, with
  no `reset` (T065 F1); `reset` is for a reader behind what is kept.
- The `Session`'s reader thread runs `Terminal._output`: `stream.feed(data, run=...)` (the stream's
  lock only; a late piece of a replaced run is dropped there), the time noted, and at a run's
  first piece an `Event` set so the timer thread moves `starting` to `running`. It takes neither
  the `Terminal`'s lock nor the service's (rule 5, `ReaderThreadTakesNoLock`).
- The finisher runs `Terminal._exited`: a run that is no longer the current one, or that the
  `Terminal` stopped, changes nothing (`_Run.stopped`, the token); a resume that ended at once
  claims a new start and launches it outside the lock.
- The timer thread sleeps until the next moment due (`_due()`: two seconds of `starting`, the
  linger, the 120 s of `interrupted`) or a poke; `tick()` does what is due, and tests call it after
  moving `Terminal.clock`.
- Each stream reader writes in its own request thread, outside the stream's lock (rule 6,
  `StreamAlone.test_a_held_reader_is_reset_and_the_feed_never_waits`, which shrinks the server
  socket's send buffer so the page's write really blocks).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-29: each mutation
applied to a copy of `dashboard/` in the scratchpad, the test run there and failing;
the runs are in T026's notes]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| 1. No request chooses the program | the routes take any body (`dict(req.json)`) | `TheProgramIsTheConfiguredOne` |
| 2. Nothing typed or shown is written | `_output` logs the bytes at DEBUG; `keys` logs the text at DEBUG | `NothingKept` (both) |
| 3. Off means absent (until stage S4-A; since then off means refused after the guard: "Stage S4-A" below) | the terminal made whatever `enabled` and the mode say | `Off` (2 tests) |
| 5. The reader's thread only feeds the stream | `_output` takes the `Terminal`'s lock | `ReaderThreadTakesNoLock` |
| 6. A slow page cannot stall the program | the stream's write under its lock | `StreamAlone.test_a_held_reader_is_reset_and_the_feed_never_waits` (feed waited 5.0 s) |
| Stage A: `stop()` looks at the job after its wait | `return False` instead of `_wait_empty(0)` | `test_terminal.TheStuckWriter` |
| Stage A: the finisher's wait for the console's lock is bounded | `acquire()` with no time limit | `test_terminal.TheStuckWriter` |

The review (T065) and its fix round, 2026-11-29: each fix taken out of a copy of the worktree, its
test run there and failing (`.claude/scbot/notes/T026/fix1/without_fix.txt`):

| Rule | Taken out | Fails |
| --- | --- | --- |
| F1. A reader behind a tail that starts inside the head misses nothing | the head no longer fills `_since` | `StreamAlone.test_a_reader_behind_a_tail_that_starts_inside_the_head_misses_nothing` |
| F2. A going told after a newer reader's attach is dropped | `_idle` does not ask `stream.attached` | `CallbackOrder.test_a_reload_whose_attach_is_told_before_the_old_readers_going_keeps_the_run`, `TheRules.test_an_old_readers_going_told_after_a_new_one_came_is_dropped` |
| F2. The linger waits for an attach not told yet | `tick` does not ask `stream.attached` | `CallbackOrder.test_a_reader_whose_attach_is_told_late_holds_the_linger_off` |
| N1. An attach told after its reader and a newer one have gone counts no reader | `_attached` does not ask `stream.attached` | `CallbackOrder.test_an_attach_told_after_its_reader_and_a_newer_one_have_gone_lets_the_linger_end_it`, `TheRules.test_an_attach_told_after_the_readers_have_gone_changes_nothing` |
| F3. `terminal.json` says `running` false before the tree's stop | the file written after the stop | `TheRules.test_terminal_json_says_running_false_before_the_tree_is_gone` |
| F4. Small pieces joined: the bound holds in memory | no join | `StreamAlone.test_small_pieces_are_joined_so_the_bound_holds_in_memory` |
| F6. No test finds the real `claude` on the PATH | no PATH fence | `TheRealClaudeIsFenced` (both; on a PC with `claude.exe` on its PATH) |
| A stop with nothing running changes nothing | the old "Stopped." | `TheRules.test_a_stop_with_nothing_running_changes_nothing` |
| A callback's fault is logged once | not logged | `StreamAlone.test_a_callback_that_raises_does_not_end_the_stream_and_is_logged_once` |
| An unforeseen fault in a start is `failed` | not caught | `TheRules.test_an_unforeseen_fault_in_a_start_is_failed_and_logged` |
| `program` in the status is cleaned | not cleaned | `TheRules.test_why_and_program_are_cleaned_and_bounded` |

Not caught by a test, on purpose: `_due`'s own `stream.attached` (without it the timer thread
wakes every 10 ms until a late attach is told, and ends nothing: CPU only), and `_since`'s walk
from the newest piece (with the join, the tail holds at most (`replay_kb` + 48 KB) / 4 KB + 2
pieces, so a walk from the oldest is bounded as well; the walk from the newest is the cheaper of
the two).

**Learned on this PC** (Windows 11 build 26300, Python 3.12.10, 2026-11-29) [seen]:

- The console host writes `ESC[?9001h ESC[?1004h` (win32-input-mode and focus events asked of the
  terminal) before the program's own first byte, so `running` "at the first output" comes within
  about 10 ms even for a program that prints nothing. The two-second rule is tested with a
  made-up `Session` (`StageAOrdering`).
- With the reader held in `on_output` and the writer inside a resize, the finisher closes the
  console after its bounded 3 s wait, but the console host process stays until its screen pipe is
  drained, and goes once the callback returns. `TheStuckWriter` checks the close call while the
  callback is held, and the host's end after.
- A blocking `send` on Windows takes one write beyond `SO_SNDBUF` and blocks on the next: a page
  that stops reading stalls its reader's second write, not the first. With the feed far faster
  than the reader's turns (8 MB in 10 ms), a held reader is passed by the tail without ever
  blocking, which is why rule 6's test feeds over 1.5 s.
- A service stopped cleanly leaves `terminal.json` with `running` true (on purpose), so the next
  instance on the same data folder starts `interrupted` and does not autostart.
- F1 was seen in real output, not only by construction: in 40 floods through the console at
  `replay_kb` 16 with three busy threads in the process, 4 readers lost 20,704 bytes with no
  `reset`, all inside a run's first 16 KB; at 256, none in 40 (T065's probes).
- This account cannot make a file symbolic link (`os.symlink` fails with error 1314, the
  privilege not held); a junction it can. So the private files' link tests use a junction in a
  file's place.

**Measured** (5:40 to 5:46 AM, the game not running, two instances of their own side by side
through `terminal_host.py`, the stand-in in `raw` mode as the program, a reader attached; private
working set from `status`) [seen]:

| What | Measured | Budget |
| --- | --- | --- |
| The service, terminal on, no program yet | 23.4 MB (the terminal-off instance beside it: 25.9 MB; two processes differ by more than the terminal) | - |
| The same instance with the stand-in running and quiet, a reader attached | 23.6 MB (+0.2 MB) | the terminal adds 5 MB at most |
| After 10.7 MB of output through the stream (32 floods in 6.9 s) | 24.5 MB (+1.2 MB over no program) | within it |
| CPU over five quiet minutes | 0.19 s with the stand-in and a reader (the reader's thread wakes once a second to notice a closed page, as the state stream's does); 0.12 s with the terminal off | within noise: 0.07 s in 300 s |
| CPU per key (200 one-character posts, one after another, each echoed) | 1.85 ms (0.72 s of wall time for the 200) | - |

**Not proven here:** Claude Code itself behind the routes (only the stand-in ran); the page
(stages C and D); typed non-ASCII into Claude Code under either `non_ascii_keys`.
