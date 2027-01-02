# The game's telemetry: the service's side

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 5426-5646. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

It is a part of "Stage 6 in the service", whose opening, "How the stream reaches the page" and the bridge are in `telemetry.md`.

Sections:

- The object's life
- The switch fails closed
- Each turn (`_readouts_turn`): the gate and what follows
- The save rule; `status`'s `telemetry` block; the gate's residuals
- For tests (`PlayedStream`)
- Rules the code keeps, with the test that fails without each; added in the fix round; the end-to-end runs

### The service's side

Built in stage 6b-B (T031) from `.claude/scbot/notes/T029/briefs/6b-B.brief.md`; 5.0's second way in is
plan T981's stage A4, the bridge plan T1009's S4a (`.claude/scbot/notes/T1009/PLAN.md` 4.3 to 4.6; all
git-ignored).

**The object's life.** `Service(..., readouts=None)`: a test hands one in; otherwise
`_setup_readouts` makes a `readouts.Readouts` only when the mode is live, `telemetry.enabled` is
true (the default; `config.example.json` explains it) and a log is followed, with the log's folder as
the game's folder (`Readouts(live_dir=...)`), never `config.default_live()`. The program file the gate
asks for is `<the followed log's folder>/Bin64/<the name of game_process>` (LIVE\Bin64\StarCitizen.exe
for the real service; `_ro_exe`), never `settings["live"]`. It is never opened: **the gate asks that it
exists** (one stat; below), and a test instance has no such file, so none starts the bridge by itself.
**The switch fails closed** (`config.telemetry_setting`, the user's decision of 2026-11-29): a
`telemetry` that is not an object, a key in it other than `enabled`, `capture`, `texts` and an old
file's `source` (a misspelling), a value of the first three that is not true or false, or a
`config.json` that cannot be read or is damaged at the start gives
`{"enabled": false, "refused": <fixed words>}`; `load_settings` judges the block alone (its loop
skips the key) and adds no note. The service logs the words once, at its start (`WARNING
telemetry: not read (...)`), and `status` gives them as `detail` ("off: ..."). Every other setting
still takes its default in those cases. A `config.json` that becomes readable later leaves the
stream off until a restart. `telemetry.source`, which chose between two readers until stage S7, is
accepted with any value and not read.
With none made, `_ro_why_off` is `"config"`, `"replay"` or `"no log"`. The start-up sweep covers
`data/telemetry` too (when it is not a link). `_run` starts the reader once the server listens, before
the loop (`_start_readouts`, two log lines: the source, and that it is on), stops it right after
`_closing` is set (never blocks; the bridge ends once its input is closed) and joins
it after the last save, for at most `READOUTS_JOIN_SECONDS` (2 s; a thread still alive then is one
warning, and the stop goes on). Neither is called under the lock. A `Service` driven in process
(`start_reading()`, `tick()`) never starts it.

**Each turn** (`_readouts_turn`, under the lock, after the turn's read and before a catch-up's
early return, one guarded step: an exception is `_error("the stream's readings")` and the model
None):

1. **The gate** (`_ro_gate`, the one rule the turn and `status` use): open only when the game
   process runs, the log's current session announced the stream (`state.stream`), that
   session began after the game process appeared (`follower.sessions > _ro_base`, set in
   `_game_appeared`; None for a service started with the game running, when the log read from
   the top counts), and the program file exists (`os.path.isfile(_ro_exe)`, made only when the
   other three hold: about once a second while the game runs). With no game the log is not
   followed, so `state.stream` is the last session's announcement until a poll sees the log
   emptied: without the third condition the gate would open on it the moment a new game process
   appears. Shut, `allow(False, None)`: `Readouts.allow` keeps an earlier port, so
   `allow(True, ...)` is never called without this session's port. Shut for want of the program
   file, the condition is `no program file` (the word was `no layout` until
   T1060: our own reader, gone since stage S7, took the stream's layout from that file), with the detail "the game's program is not in Bin64 beside its log".
   **5.0's second way in** (plan T981 stage A4, and the lead's ruling of 2026-12-18 in plan T1009; not
   used on the first LIVE session, whose log announced the service at start-up as 4.10's did [seen, Dec
   18; this PC has the old environment variable set]): with no announcement this run, the gate also
   opens when the game's side as last read (`_ro_side`, from `Readouts.game_side()`, below) says Game
   Telemetry is not off (`enabled` not False) and that the bridge may run (`built`: it passes
   `check_program`), and the program file exists (`_ro_side_port`); the port is the game's side's own
   (`user.cfg`'s `grpc.client.server.port` or the environment's `GRPC_CLIENT_SERVER_PORT`), else 2942
   (`READOUTS_DEFAULT_PORT`). Whether there is a passphrase is not asked here: the bridge looks for it, and
   its `no-passphrase` is the condition `refused`. With no announcement and `enabled` False the gate is
   shut with the condition `off in game` (detail "the game's side says Game Telemetry is off"); with the
   bridge not built it stays `not announced`, its detail "CIG's bridge is not built". The game's side
   is read by `_ro_side_turn` before the gate, only while the game runs and the gate was shut on
   the last turn, at most every `READOUTS_SIDE_SECONDS` (5 s); with no game it is dropped. Each
   value is checked again (`_side_words`: flags True, False or None, the port 1024 to 65535, the
   profile one of three words, `built` True or False), so nothing else can reach `status` or the log.
   The switches come from `telemetry_auth.read_switches`, which keeps the values of the four switches
   and the port and nothing else of the game's files, and opens a file only when `os.stat` shows it changed
   since its last kept read in this process (R16, plan T981 section 15); `built` is
   `Readouts.bridge_built()`, made again when the program's, `build.json`'s or the manifest's size or
   write time moved. A stand-in reader without `game_side()` gives the log's way alone.
   **5.0's log lines** [read on PTU build 13461600; none of them was in the first LIVE session's log,
   which had `<GameTelemetry> New telemetry passphrase made`, `Using the local services server started
   at launch` and `Client connected` [seen, Dec 18]]: `events.py` reads "Local services server
   is running on <address>" and "... listens on <address>: other computers ..." wherever a timed
   line holds the phrase (their tag and prefix are not known: `LocalLinesReader` hands such a line
   to the record layer as a level-less line that starts with `LOCAL_PREFIX`; one bytes search over
   each batch of lines); the address is 127.0.0.1, localhost, 0.0.0.0, `[::]` or `[::1]` and a
   port, or a bare port, 1024 to 65535, then nothing, a colon and words, or bracketed words. It
   makes `stream_announced` with `late_ok` true, which `state.py` takes after the start-up block
   too (the newest wins); "Local services server stopped" makes `stream_stopped`, which clears
   `state.stream`. 4.10's line keeps its start-up-only rule. The `timeline` over the largest log
   backup (8.8 MB) took 0.277 s against 0.272 s before (median of 10 runs each, A4, Dec 18); the
   line reader alone about 6 ms more on that file.
2. `nudge()` on the turn the log first says `in_game` (the stream is said to be silent until the
   spawn [ref], and the reader may be on its once-a-minute step).
3. `sample()`, every turn. The model is kept in `_ro_model`, replaced, never changed in place;
   when it changes `_ro_version` moves (it is the last of `_board_inputs()`) and the turn is
   dirty. It goes to `board.build` (`_build_board`) and to `board.pick` (`_api_view`, which uses
   the model the last turn left: only the loop samples) and nowhere else: it holds the vehicle's
   class text.
4. Two counters for `status`: turns whose model was stale (`stale_turns`), and models gone while
   the gate stayed open (`lost`).
5. The condition (`_ro_condition_of`, from the gate and the model, never from the stream's own
   state): `off`, `idle`, `not announced`, `no program file` (beside the log), `streaming` (a
   model, stale included), `no bridge` (the gate open and the reader's state of that name, its reason
   `not built`, `hash differs`, `pin differs`, `no layout` or `exits`: three exits inside a minute, after
   which it is tried once every 5 minutes until a run has lasted a minute), `refused` (the reader's state `refused`: the game refused the
   passphrase, wants one and none was found, or asked to slow down), `off in game` (the reader's state
   `off in game`, or the gate's own, above), `waiting`. The cautions (plan T981 5.6, `_ro_caution_turn`):
   one WARNING line each per run of the game, `telemetry: caution: the game's Trigger Actions option is on` (`triggers` True) and
   `telemetry: caution: the game's local services accept other computers` (`external` True), from
   the game's side as the gate last read it. A change is one INFO line in
   `service.log` (`telemetry: <word> (port N; <the service's detail or the reader's own reason>)`),
   at most `READOUTS_LOG_LINES` (20) for one run of the game (counted afresh in `_game_appeared`),
   then one line saying no more are logged. Never a reading value; the reason is the reader's own
   words and numbers, and is not quoted while the reader's state is still `idle` (`_ro_reason`: on
   the turn that opens the gate the reader has not taken it up yet, and its reason is "game not
   running"; the review T077, F1). The condition starts as `idle`, so a first turn with no game
   logs nothing: that turn runs after the first message, and `test_replay` counts the log's lines
   at that message (the review T077, A: it failed once in a whole-suite run). With the game running
   at the start, the first turn's line comes before the first message (the turn's step runs
   before its publish).
6. The bridge's lines (`_ro_bridge_turn`): one INFO line for each start and each exit of the bridge (its
   `starts` and `exits` moving), at most `READOUTS_BRIDGE_LINES` (20) for one run of the game. Counts
   and fixed words only.

**The save rule.** `_publish` sets `_unsaved` only when the new `state` dict differs from
`_last_state` (about 0.004 ms): a message that differs in a reading, the board or the clock alone
no longer makes `state.json` be written every `state_save_seconds`. A change of the user block
asks for its save itself (`_change_user`).

**`status`'s `telemetry` block** (`{enabled, why_off, announced, port, condition, detail,
stale_turns, lost, reader, source}`, and `game_side` once the game's side is known;
[`STATE.md`](../STATE.md), the `GET /api/status` row): `port` is the one
this session's log announced (or, opened by the game's side, the gate's), `reader` the reader's own status nested whole (its own `port` is
None until set, so merged flat it would hide the log's). `detail` is the service's own fixed words
on why, else null (`_ro_detail`): a refused setting; "the log's announcement is from before this
run of the game" (`not announced` also covers that case, which otherwise read as if the launcher
variable were unset: T077, F2); "the game's program is not in Bin64 beside its log". `scdash.py status` prints
it as one line (`_telemetry_words`): `Telemetry streaming on port 2942`, `waiting: connect` (the
reader's own reason: nothing answers on the port), `waiting on port 2942: connected` (no
frame yet), `not announced by the game this
session[: <detail>]`, `off in config.json (telemetry.enabled is false)`, `off: <detail>`, `not in
a replay`, `no program file: <detail>`, `no bridge: CIG's bridge cannot
run: <reason>`, `Telemetry refused on port N: <the reader's reason>` and `Telemetry off in the game's
options`. Under the line come one `  Caution   <words>` line for each caution the block's `game_side` holds, then
`  Source    sdk (CIG's bridge feeds the page)` and `  Bridge    <state>; sdk <tag>; frames N; exits N`
(`_telemetry_source_words`). `game_side` is the gate's last read
(`{enabled, port, external, triggers, debug, profile, built}`, fixed words and numbers), absent until
the game's side is known (a stand-in reader, a replay, no game yet). `source` and the reader's
`telemetry_source` are always `sdk` (the keys stay from when there were two readers); the reader's
`bridge` is the `SdkReader`'s own status: state, reason, the `hello` line's words (`sdk_tag` among them),
`frames`, `gap_total` ("The frames", above), `starts`, `exits`, `bridge_lines`, `bridge_log` and the rest.
The passphrase is in no part of it: it never enters this process.

**The gate's residuals**, as they are: a service started in the moment between the game
process's creation and its emptying the log reads the old log from the top and takes its
announcement for a turn or two; and if the process check once misses a running game, the gate
stays shut until the game is started again (the game "appears" again while the same session
goes on, and only a session the follower starts after that counts). When the game empties
`Game.log` relative to its process's creation is not known [verify].

**For tests** (`tests/test_service_helpers.py`): `PlayedStream(folder, process)`, the game's
stream for one test instance: `tests/played_bridge.py`, a stand-in for the bridge, put where a fenced
instance looks for its program (`<data>/telemetry/`, `service.FENCED_BRIDGE`) by `stream_lib.Bridge`
with the `build.json` its check wants; an empty program file at `<folder>/Bin64/<process>`; `line()`
and `announce(log)` for the log. `seat(**readings)` (test_readouts' `ship_msg` keywords), `foot()`,
`silent()` / `resume()` (connected and sending nothing), `close()` / `reopen()` (the game's server gone
and back, as the bridge says it), `connections`, `starts`; `program=False` writes no program file. The
stand-in prints lines as the real one does and opens no connection. `stream_lib.py` holds the invented
layout and prints a frame from a dict by field name. **A seat that names no fuel carries hydrogen while
the engines are on** (`test_readouts.FUEL_RUNNING`) and 0 with them off, as the game sends it: with them
on a 0 is an empty tank, whose red alert box takes about 150 px from the view (on Dec 19, 2026 it failed
18 layout tests, T1061). `test_readouts_service.TheOrdinarySeat` holds `seat()`, `foot()` and
`stream_lib.snapshot` to lighting no warning, so a new warning that they light fails there first.
`STREAM_BALANCE` and `STREAM_SPEED` are values
chance cannot put in a file. The stream's speed is a 32-bit float that the layout's `sparse()` rounds to
7 significant digits, so a test speed has 7 (the brief's 271,828,182 arrives as 271,828,200).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-29: each mutation
made alone in a scratch copy of this folder, its tests run there and failing; the unmutated copy
passes; the script and its output are in `.claude/scbot/notes/T031/`]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| The gate needs the announcement | the gate opened without it | `TheGate.test_no_gate_before_the_announcement_then_its_port` |
| The announcement must come after the game appeared | the third condition removed | `TheGate.test_the_last_sessions_announcement_never_opens_the_gate_and_the_next_ones_does` |
| No reader in a replay | the replay branch removed | `TheGate.test_no_reader_in_a_replay_or_with_the_setting_off` |
| The program file beside the log | taken from `config.default_live()`; from `settings["live"]` | `TheGate.test_the_program_file_is_beside_the_followed_log` (both) |
| A reading never saves the state | `_unsaved` set by a model change; `_publish` setting it on every message | `TheSaveRule` (both) |
| The model is a board input | the version left out of `_board_inputs` | `TheBoardInputs` (both tests) |
| The pick and the build get the model | `pick` given None; `build` given None | `ThePick`; `TheMessage`, `TheBoardInputs` |
| No reading in `status` | the balance added | `StatusAndLog.test_status_and_the_log_hold_no_reading_and_name_both_ports` |
| The reader's status nested | merged flat (its `port` over the log's) | the same |
| Stop and join outside the lock, the join bounded | `stop()` under the lock; `join()` under it; the join 10 s | `TheStop` (each) |
| `data/telemetry` swept | its sweep removed | `Sweep.test_the_start_sweeps_data_telemetry` |
| The gate set while catching up | the turn's step after the early return | `TheGate.test_the_gate_is_set_on_the_turns_of_a_catch_up` |
| One nudge at `in_game` | no nudge | `TheGate.test_one_nudge_when_the_log_reaches_the_game_world` |
| 20 condition lines a run of the game, then one | counted for the whole life; no cap | `StatusAndLog.test_thirty_flips_log_twenty_one_lines_and_a_new_run_of_the_game_logs_again` (each) |
| An error drops the model | the old model kept | `TheMessage.test_an_exception_in_the_turn_drops_the_model_and_the_turn_goes_on` |

**Added in the fix round** (T031 fix 1, after the review T077; the review's own mutations that
survived the stage's tests, and one for each fix) [seen 2026-11-29, the same way; the script and
its output are in `.claude/scbot/notes/T031/fix1/`]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| No save for a message that differs outside the state, with no model too | the old rule kept while there is no model (T077 R2d) | `TheSaveRule.test_with_no_model_a_message_that_differs_outside_the_state_saves_nothing` |
| A nudge each time the log reaches the game world | one nudge in the service's life (M26) | `TheGate.test_a_nudge_again_when_a_later_session_reaches_the_game_world` |
| The condition is never the socket's state | connected counted as streaming (M46) | `StatusAndLog.test_the_condition_is_never_the_socket_s_state` |
| No reading in the turn's error line | the model in it (M44) | `TheMessage.test_an_exception_in_the_turn_drops_the_model_and_the_turn_goes_on` |
| A pick takes the last turn's model | the pick samples (M34) | `ThePick` |
| Nothing swept through a junction | the link check of the sweep removed (M29) | `Sweep.test_the_start_sweeps_nothing_through_a_junction` |
| Stop first, the last save, then the join | the join before the save (M20); the stop after it (M21) | `TheStop.test_stop_first_then_the_last_save_then_the_join` (both) |
| The join waits | a join of 0 s (M39) | `TheStop.test_the_join_waits_for_a_reader_that_ends_soon` |
| The two counters | `lost` for any model gone (M10); `stale_turns` for any model (M10b) | `StatusAndLog.test_the_two_counters_count_what_they_say` (both) |
| No reader started in process | started when the `Service` is made (M18) | the same |
| No first `idle` line (A) | the condition starting as None | `StatusAndLog.test_a_first_turn_without_the_game_logs_nothing`, `test_every_condition_word_once` |
| The switch fails closed (C) | a damaged file on; an unknown key, a non-bool `enabled`, a block that is not an object taken; the generic note back; no log line; no `detail` | `TheSwitch` (each) |
| The gate looks for the program file (D) | the stat removed | `TheGate.test_no_program_file_no_gate` (and `NoProgramFileOrOff`, end to end) |
| No stale reason (F1) | quoted while the reader is `idle`: the log line; the status line | `StatusAndLog.test_the_turn_that_opens_the_gate_quotes_no_reason_the_reader_gave_while_shut`; `StatusLine` |
| An early announcement said (F2) | no `detail` for it | `TheGate.test_an_announcement_from_before_the_game_says_so`, `test_every_condition_word_once` |

`TheStop`'s limit (F4): the brief's "at most 2.5 s longer than without a reader" left 0.5 s for
everything but the 2 s join, which a loaded machine can take by itself. The test now checks that
the join was given `READOUTS_JOIN_SECONDS` and waited no longer than that and 0.5 s, and that the
rest of the stop cost at most 1.5 s more than a stop without a reader.

**The end-to-end runs** (`EndToEnd`, `NoProgramFileOrOff`: a background instance with the real reader over
`PlayedStream`'s stand-in bridge) hold the page to these limits: after `silent()` the block is `stale`
within 6 s and gone within 16 s; after `resume()` it is fresh within 4 s; after `close()` it is gone within
4 s with no stale step; after `reopen()` it comes back. With no program file, with `telemetry.enabled`
false and with a `config.json` damaged at the start, no bridge is started.
