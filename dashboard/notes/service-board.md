# The board in the service (stage 3): the user block, the changing routes, the plan

Moved word for word from this folder's old long notes file: lines 1600 to 1876, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: Stage 3 in the service (2026-11-28) · The board · The plan · The user block · The changing routes · Catching up · The first read · Unmapped contracts · The rig files · Text that cannot be encoded · The service's own log · `status` · `start` returns before the first read is done · Measured (stage 3 wiring, 2026-11-28) [seen] · Replayed through the service (2026-11-28) [seen].

## Stage 3 in the service (2026-11-28)

Built in the third session, finished, measured and replayed in the fourth, then reviewed (the
wiring review, findings A to K, 2026-11-28) and fixed the same day; the findings are named where
they changed something below. What the page gets and can ask for is in [`STATE.md`](../STATE.md)'s
last section; this is how the service does it.

**The board.** `_publish()` calls `_update_board(now)`, which calls `board.build(state, plans,
user_data, now, game_running)` only when `_board_due(now)`: the inputs signature
`_board_inputs()` changed, or `now` reached the last payload's `next_change_ms`. A payload with no
`next_change_ms` (one that failed) is retried in 60 s, not before. `board.build` is guarded: if it
raises, `fallback_board()` goes out (problem `"service: <type>"`, the keys of any other payload),
and the error is logged once. A payload that `json` cannot write (a set in it: a fault in
`board.build`) is replaced by the fallback board in `_publish()` the same way and built again in
60 s (the wiring review's finding H: the page got no message at all).
`problems` are logged once per distinct set (at most 100 sets). The loop's wait ends at the next
change, converted through the clock's `rate` (the replay clock; none when it is frozen).

- **`_board_inputs()` is complete.** It is (`_resets`, session id, `events`, `unreadable`,
  `_plan_version`, `_user_version`, game running). Read from the code: the state changes only in
  `State.apply`, which counts every event in `events` or `unreadable` (a failure while applying is
  counted in `unreadable` by the reader), and in a reset, which `_resets` counts; names are
  learned only inside `apply`; the reference tables and the location names never change while
  the service runs; `user_data` changes only through `_change_user` and `_load_user`, which bump
  `_user_version`. Shown by `test_wiring.BoardInputs` [seen 2026-11-28]: all 16 sample logs fed in
  random pieces with the clock moving, a plan, a quick timer and a pick on the way and the game
  ending, and at every turn the board was not rebuilt, a board built afresh was the same payload.
  Not an input, and unverified: a change of the PC's time zone, which changes the worded times
  only at the next rebuild.

**The plan.** `_refresh_plan()` runs in `_after_read`, at most every `PLAN_CHECK_SECONDS` (1 s): once
a second while the game runs, every loop turn (about 10 s) when not, so it adds no wake-up. A true
`PlanStore.refresh()` bumps `_plan_version` and logs the notice. `Service(plan_path=)` points it
elsewhere (`replay --plan`).

**The user block** (`user_data`, saved in `state.json`). Changes are operations, `("view", pick
or None)`, `("add", timer)`, `("remove", "quick:<id>")`, applied by `apply_user_op()` through
`_change_user()`, which bumps `_user_version` and asks for a save on this turn.

- **Read before anything is saved over it.** `_load_user()` runs at the first read, then every
  `state_save_seconds` and before each save until it has worked. `_read_data_file()` tells four
  cases apart: no file (a new block); a file that cannot be opened now (held without sharing, a
  folder in its place: one warning, tried again); a damaged file; a JSON object. Damaged means
  not UTF-8, not JSON, nested deeper than `json.loads` takes (about 2,900 levels on Python 3.12),
  not an object, or over `MAX_DATA_FILE_BYTES` (32 MB). A UTF-8 byte-order mark is not damage:
  both files are read as `utf-8-sig`, as `plan.json` is (Windows PowerShell 5.1 saves with one).
  A damaged file is renamed beside it (`_move_aside`, never through a link) and the block starts
  empty: to `state.damaged.json`, or, when that copy exists, to the first free
  `state.damaged-<n>.json` up to `MAX_DAMAGED_COPIES` (5). The first copy is never replaced: it
  is the one most likely to hold what the user entered (the review's second round: a second
  damage replaced it). With all five taken, the last is replaced, and the log says so. While the
  rename fails, nothing is saved over the file.
  The block is marked read only after it has been taken, and `_load_user` never raises (a fault
  is logged and the block stays unread), so a file is never saved over unread. Before the fix
  round (the wiring review's finding A), a value nested about 2,000 deep raised `RecursionError`
  in `scrub` after the block was marked read: the user's timers and pick were saved over, and the
  first read ended before the last log was read.
- **What is kept from the file** (`user_block_from_file()`):
  - `timers` as `plan.clean_user` reads them (at most 10, each with a label, a ready time and a
    unique id), stored under the ids the page is shown: a doubled `q1` becomes `q1-2`, an odd id
    gets a new one, so removing by the shown id always finds the timer (finding B). A timer the
    board cannot show (no label or no ready time) is dropped.
  - `view`: the pick as `clean_user` takes it, else none.
  - Any other key, kept for a later stage, only if its name is a text of at most 64 characters
    and its value nests at most `MAX_USER_EXTRA_DEPTH` (16) deep, and all such keys together are
    at most `MAX_USER_EXTRA_KEYS` (32) and `MAX_USER_EXTRA_BYTES` (16 KB) of JSON (finding D: a
    20 MB key was rewritten at every save).
  - What is left out is named in one warning per load, and the bounded block replaces the
    file's at the next save. The block goes through `scrub()`, so a lone surrogate typed into
    the file becomes U+FFFD. [seen 2026-11-28 on a running instance with a temporary data
    folder: a key nested 20 deep, a 70-character name and a 20 KB value were left out in one log
    line, an unshowable timer and an unusable pick were dropped, and `q1`, `q1`, `bad id!` were
    shown and stored as `q1`, `q1-2`, `q2`.]
- **Saved at once after a change** (it is the only record), **except while saves are
  failing**: then only the loop tries again, every `state_save_seconds` (`_save_due`). Before,
  each change retried the save under the lock; a file held without delete sharing costs a save
  about 2 s of `atomic_write` retries, so changes made one after another waited on each other,
  three long enough for a 503 [read from the code; the fix is tested in `TheLock`].
- **A `state.json` read late is merged, not overwritten.** While it cannot be read, the ops are
  also kept (`_user_ops`, at most `MAX_USER_OPS` = 100; past that the oldest are dropped, a known
  limit) and replayed in order over the file's block when it can be, keeping its other keys. So
  Live and a removal record their op even when the block held now has nothing to drop: the
  file may hold it (their answer's `had_pick` and `removed` describe the block held now).
- **A pick is dropped** when the payload says `pick_dropped` (`_update_board` deletes it and builds
  once more), never while catching up, and never for the reference pick (the board never says so
  for one).

**The changing routes** (stage 3's `_api_view`, `_api_live`, `_api_timer_add`, `_api_timer_remove`,
and every later route registered in `_register()` behind `CHANGE` that runs its change through
`_locked_change()`, plan T277's picks routes among them). Each checks its body exactly (`body_fields`: an
unknown or missing field is a 400), then runs in `_locked_change()`:

1. The main loop's lock (an `RLock`), taken with a `CHANGE_LOCK_SECONDS` = 5 s timeout, else 503.
2. Under it, two more 503s: `_closing` (a stop asked for; set by `_halt()` and in `_run`'s
   `finally`: finding F, a change answered 200 at the stop could be lost) and `_first_read_done`
   still false (below, finding G).
3. The change, then `_after_change()`, which rebuilds and publishes (nothing while catching up)
   and takes the snapshot of what `state.json` is to hold (`_take_snapshot`). So the answer and
   the next message already show it.
4. The lock released, `_write_snapshot()` writes the snapshot, and only then does the answer go
   out: a 200 means on disk, outside the exceptions in [`STATE.md`](../STATE.md).
5. `_wake` set (below: it runs no turn).

- **Saves are snapshots, written outside the lock** (finding E: each change wrote and fsynced
  under the lock, so with a 1.5 s save six changes sent at once took 1.5 to 6 s, two got a 503,
  and the loop stalled 5.8 s). `_take_snapshot()`, under the lock, numbers each snapshot; the
  objects it refers to are never changed in place afterwards (each change makes a new user block,
  each message a new state). `_write_snapshot(seq)`, under `_save_lock` (one writer at a time),
  writes the newest snapshot unless one at least as new is on disk already, so changes made
  together share one write and an older snapshot is never written after a newer one. `tick()`
  and `start_reading()` write their saves the same way, after releasing the lock. An answer
  waits for at most the write in flight and its own. [The builder's measurement with a mocked
  1.5 s save: six changes at once all answered 200 within 3.0 s, and the loop's longest turn was
  0.0 s; `SlowDisk`, which also covers the loop's own save.] Writes still made under the lock,
  all rare: `unmapped.json` (when something new is first seen), a session summary, `run.json`,
  and a damaged file's rename. A change can wait behind one: 2.7 s behind a mocked 3 s write of
  `unmapped.json` (the review's second round, `r2_bounds.py`).
- **A failed write does not change the answer.** The change is made, kept in memory and sent,
  and written when a save next succeeds; `STATE.md` says so beside the endpoint table.
- **The last save** (`_last_save_at_stop()`): `_closing` set, the lock taken (waiting up to
  `SHUTDOWN_LOCK_SECONDS`, 30 s, for a change in flight to finish; past that the last save is
  skipped and logged, and the change saves itself), the last snapshot taken, then written after
  any write in flight. Before, the final save ran without the lock and could write an older
  state after a change was answered 200 [`StopAndChanges`]. The write runs in a thread of its
  own, joined for at most `SHUTDOWN_SAVE_SECONDS` (30 s): a write that never returns is logged
  and left behind, and the stop goes on (the review's second round: the wait on `_save_lock` had
  no bound). The rename-based write leaves `state.json` as it was if it is cut off at the exit.
- **A change runs no turn of the loop** (`_wait()`, finding I): `_wake` only makes the wait
  recompute its deadline (a new quick timer can come due sooner), and the next turn comes at its
  usual time; the change has published and saved already. Before, every change ran a whole turn
  with a poll of the log: about 260 turns a second under a flood of changes. A stop still ends
  the wait at once [`LoopTurns`].
- **A page's connection cannot hold the lock up** [seen 2026-11-28, `TheLock`]: publishing only
  swaps the Hub's payload; each page writes in its own thread, outside the Hub's lock. A page that
  read nothing had its thread stuck in a write after about 53 KB, and 40 changes in a row each
  answered in under a second while another page got every new message.
- **What runs under the lock:** the main loop's turn (a read of up to 16 MB while catching up,
  the process check, building and sending the message, taking a snapshot) and each change. The
  longest holds are the loop's own: `_read_to_end()` when the game exits, and the last log's read
  at start with no game, both read the rest of a log in one turn. A change that waits more than
  5 s for them gets a 503 (in practice only behind a log of hundreds of MB; not measured). A slow
  disk no longer does it.
- **A quick timer's label:** lone surrogates are taken out at the endpoint (like control
  characters); nothing but spaces left is a 400; then it needs one visible character
  (`visible()`: a Unicode category L, N, P or S), so a label of zero-width, format, tag or
  combining characters only is a 400 too (finding C).

**Catching up.** While `_read` is busy (a read used its whole budget), `_tick` sends nothing for
`CATCH_UP_PUBLISH_SECONDS` (2 s), then one half-read message every 2 s, so a restart mid-session
cannot flash an old Dead or Downed alert; `start_reading()` sends nothing while the game runs (the
first tick does). Picks get a 503 meanwhile (their context is not known yet). **A read that raises
ends the catch-up** (`_busy_since` cleared, then the loop logs it and waits a second): left set,
it refused every pick and held back every change for as long as reads failed. A read that fails
every turn leaves the page with what it had; changes from the page still go out.

**The first read** (`_first_read_done`, finding G). It is set in the first turn whose read
reached the end of the log, right after the read (game running; after a restart mid-session, the
end of the whole catch-up), after the last log's read at start (no game), or when a read raises
(with no game, once the next turn's retry raises too). Set right after the read, it holds
whatever a later step of the turn does: the review's second round had `_flags` raise on every
turn, which kept every change at 503 for good; nothing can be published in between, because the
turn holds the lock. So neither a failing log nor a failing later step locks the page out. Until then the
changing routes answer 503 "still reading the log: try again in a moment". Before, a change
in that window published a board built on an empty state, and a pick made then was dropped the
moment the read came in. The window is between `server.start()` and the end of the first read:
milliseconds with a small log [`FirstRead`].

**Unmapped contracts.** `_note_unmapped(state, board)` merges the board's `unmapped_contracts`
into `data/unmapped.json` under `contracts` (keyed by `contract_key()`, texts cut to 300, at most
`MAX_UNMAPPED_CONTRACTS` = 500, the oldest first seen dropped), beside `locations` (at most
`MAX_UNMAPPED` = 2,000). Like `state.json`, the file is never saved over unread (finding J: it was
marked read before a read that failed, and the next write replaced every earlier session's
entries). `_load_unmapped()` reads it once, when something new is first seen, through
`_read_data_file()`: a missing file is a new one; one that cannot be opened now is warned about
once, the new entries wait in memory (`_unmapped_dirty`) and the read is tried again with the next
message and at least every `state_save_seconds` (`_after_read`); a damaged one is moved aside to
`unmapped.damaged.json`. A write that fails is logged and retried the same way. An entry read back
keeps only its own fields, each a cleaned text of at most 300 characters, and the whole file goes
through the state's name scrubber (`State.scrub`) each time it is written, so a player's name
learned after an entry was first seen is hidden there too. [read from the code; tested in
`UnmappedFile`. Seen 2026-11-28 on a running instance: an `unmapped.json` holding `[1, 2]` was left
as it was, because that session had nothing new to note.]

**The rig files.** `server.rig_files(web_dir)` lists `web/rig/` once, when the `Server` is made:
`rig.json`, and every `[a-z0-9_]{1,48}\.png` that is a plain file (`_plain()`: no junction, link
or other reparse point, the folder itself neither, and for a file a single name: a hard link is
not served, finding K, since its data can be any file on the volume, `data/run.json` with the
token included) of at most `MAX_RIG_FILE_BYTES` (1 MB), at most `MAX_RIG_IMAGES` (64) by name,
the folder's first `RIG_SCAN_MAX` (10,000) entries looked at. What is left out is logged once. The
table is then fixed: a request
path is only looked up in it, and each request checks the same rule again (`_plain()` on the
folder and the file, and the size) before it opens the file, so a folder swapped for a junction
after the start is not followed. **A card regeneration that adds or renames an image needs a
restart** (`stop`, `start`); a changed file under a name already served is read fresh.

**Text that cannot be encoded.** Every JSON text the service writes or sends goes through
`server.json_text()` (`write_json`, the message, the server's answers): a lone surrogate becomes
U+FFFD and a NaN or infinity null, so nothing from a plan, `state.json`, `unmapped.json` or a
request body can make the message, a file or an answer fail (stage 3 review: `"\ud800"` in
`plan.json` raised `UnicodeEncodeError` at the first encode, after which the page got nothing and
`state.json` was never saved again). `Hub.publish()` passes its text through `encodable()` too,
`status()` through `scrub()`, and `service.log` is written with `errors="backslashreplace"`. The
other half of the fix, taking them out where text enters (`words.clean_text`, `plan._text`), is
the stage 3 fix round's.

**The service's own log** (the two faults of the last stage 2 review). `server.error_key()` names
a fault by its type and the file and line it was raised at; `server.remember()` keeps when each
was last logged in full. `Service._error()` logs a kind in full once, then again at most every
`ERROR_FULL_AGAIN_SECONDS` (an hour), counting repeats in between (a line at 10, 100, 1,000 and
every 10,000). The front end logs a fault of a kind not logged in the last hour at once, after
flushing any count it holds, and flushes its count on a timer in `_run`.

**`status`** gained `board` (view, auto, rule, why, picked, builds, next change, problems), `plan`
(path, loaded, notice, updated, run), `user` (read, quick timers, pick), `reference_tables` and
`session.withheld` (notices of a shape that may name a player, not read) and
`session.withheld_tips` (tip-shaped ones, never shown); the text form prints View, Plan, Notice
and Problems, and the withheld count when it is not 0; since T141 also `loop`, the main loop's
last turn (the text form says so only when it is old: "Stage 2" above). Every path in it goes
through `shown_path()`, the user's profile folder written as `%USERPROFILE%`: the interpreter's
full path carried the Windows user name (the review's privacy check). [seen 2026-11-28: `python`
and `data_dir` both began with `%USERPROFILE%` on a temporary instance.]

**`start` returns before the first read is done.** It waits for a healthy instance (the health
check and `run.json`), and the server answers before `start_reading()` has read the last log,
written its summary and logged the plan's notice [seen 2026-11-28: 7 log lines when `start`
returned, 9 at the first message, none more in the next 10 s]. A test or script that reads
`service.log` or the state right after `start` waits for `/api/state` to answer first: a test
calls `first_state(port)` (`tests/test_service_helpers.py`), which waits for that first message
and returns it (`test_replay` was failing now and then on exactly this, and `test_wiring`'s
`ThemeFlag` three times, until T618 gave the tests the one helper). `Instance.spawn` returns at
the same point as `start`. A change sent before then gets a 503 ("still reading the log").

### Measured (stage 3 wiring, 2026-11-28) [seen]

Taken the way stage 2's were (`/api/status`'s `cpu_s` and private working set), **with the game
running on the PC** and other agents' test suites running at times, so the CPU figures are noisy.
"Before" is `main` at `0b513d5` exported to a scratch folder (stage 2's service, stage 3's logic
not called); "after" is this tree. The scripts are in the git-ignored
`data/handoff/session4/wiring/` (`replay_run.py`, `rig_mem.py`) and `data/handoff/review/fix-stage2/`
(`measure_idle.py`).

| What | Before | After | Budget |
| --- | --- | --- | --- |
| Idle, no game for the instance, one page connected, 300 s (both at once) | 0.39 s CPU = 0.130% of one core; 24.4 -> 24.3 MB private | 0.25 s = 0.083%; 24.2 -> 24.1 MB | effectively zero; 30 MB |
| Replay of the 5:20 PM session of 2026-11-27 (744 KB, 46 min) at 20x, one page, both at once | 0.46% of one core over 138 s; 23.8 MB at start, 25.1 peak | 0.59%; 24.5 MB at start, 26.8 peak, 26.0 at the end (the Mining view's tables loaded) | none set |
| Replay of the 7:14 PM session of 2026-11-27 (687 KB, 55 min) at 20x, one page, beside another replay | - | 0.35% of one core over 167 s; 24.5 MB at start, 26.6 peak, 25.9 at the end | none set |
| Every rig file (the 7 of the first schema, 89 KB) asked for 1,000 times, 7,000 requests in 28 s | - | 23.6 -> 23.9 MB, the same 5 s later; 9.2 s of CPU in all (1.3 ms a request) | must not grow |
| `board.build` on the 7:14 PM session's end state (`build_cost.py`) | - | first build 25 to 27 ms (loads the ships table), then 0.13 to 0.6 ms; with `plan.example.json` 0.4 to 0.6 ms. `to_dict` and its JSON, which every message has always paid, cost 1.3 to 2.7 ms | - |

The board adds little: a build is cheaper than the state's own serialization, and it runs only
when an input changed. The Mining view's first build loads the ores, refineries and controls
tables (8 to 19 ms once, by the third session's builder; about 1 MB, the replay's 1.7 MB higher
peak). Still to measure: a whole session with the game running and the page drawing the views
in the app window (stage 5); the page's own cost in headless Edge is under "The page (stage 3)".

### Replayed through the service (2026-11-28) [seen]

Each real log of 2026-11-27 and 2026-11-28 replayed with `scdash.py replay` at 20x, the board's
view read from the event stream as a page gets it (`replay_run.py`), compared with the board
built over the same log in one process (`data/handoff/real_session_views.py`):

| Session (backup in `logbackups`) | The views the page got, in order | In one process |
| --- | --- | --- |
| 5:20 PM, 2026-11-27 (744 KB) | preflight, now, mining, travel, mining, idle | the same |
| The same, `--plan dashboard/plan.example.json` | the same; every board had the plan loaded, its current run and 2 timers | the same views, 2 timers |
| 6:13 PM, 2026-11-27 (365 KB) | preflight, now, idle | the same |
| 7:14 PM, 2026-11-27 (687 KB) | preflight, now, mining, travel, mining, travel, mining, now, idle | the same, with preflight between the last now and idle: the disconnect and the quit are in the same second (8:10:20 PM), so the stream's merge to two messages a second drops it at any speed |
| 6:19 AM, 2026-11-28 (162 KB) | preflight, idle | the same |

At 20x the shortest view (31 s of log time) lasted about 1.5 s on the page. Every message parsed
as strict JSON, no board had a problem, the service logged no error, and each replay was
stopped through its shutdown endpoint with exit 0 (no `--exit-at-end`, which can end the server
before the last message is read). Stage 3's "done when" also names Refinery, Combat, Cargo and
Salvage: no rule chose any of them in these sessions (no contract rule fired, and Refinery comes
from a plan leg; the example plan's legs name other places), so those are judged on the built
samples and on the user's next sessions.
