# The actions list's start-up step, and the keys and the hands block

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 7732-7869. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- Once, at the start (`scdash/actions.py`): the record, kept, built, the child, its exit code, the service ends no process, the pipes, the result, before the child, what the service reads from a list
- The switch `SCDASH_ACTIONS`; to rerun it
- Measured (the actions step)
- The keys and the hands block (stage K4 of plan T781): one source, the context, the step's inputs, `keys` "old", tests

## The actions list's start-up step (2026-11-28)

Stage B of the actions view: the list of every action of the game, bound or not, that the rig reference's Find page
shows (stage C1, the lists, is built: "The rig reference" under "The page (stage 3)" above;
stage C2, the list's states, is built too, since 2026-12-01). The list is `data/rig/actions.json`
(git-ignored, about 165 KB), written by `python tools/gamedata.py actions` (its schema in
[`RIG.md`](../RIG.md), "actions.json"); what the page gets is in [`STATE.md`](../STATE.md),
`service.actions` and `GET /rig/actions.json`.

**Once, at the start** (`scdash/actions.py`, the user's choice: "it only needs to refresh itself
when it first starts up"). Nothing watches the list while the service runs.

- Right after the server listens, `Service._start_actions()` sweeps the temporary files a stopped
  instance left in `data/rig/`, sets the block to `checking` (with `has_list` from one lstat of
  the folder and one of the file) and starts the `scdash-actions` thread. The thread waits for the
  log's first read (`_first_read_done`), at most `FIRST_READ_WAIT_SECONDS` (30 s), and never holds
  the service's lock while it waits.
- **The record** beside the list, `data/rig/actions.state.json`: the last check's `result`
  (`built`, `kept-game`, `failed`), the builder's exit `code`, `took_ms`, the list as it then was
  (size, time, build, day, `game_read`), and after a `built` the size and time of the five inputs:
  the game's `build_manifest.id` and `Data.p4k`, `MOZA.xml`, `web/rig/rig.json`, `tools/gamedata.py`.
  No path is stored. A record of another shape is damaged and counts as none (one build), and so
  is one whose build or day holds anything `clean_text` would take out, or a lone surrogate: the
  keep path sends those two texts to the page and the log as they are (the review T047 forged a
  log line through a hand-edited record).
- **Kept** (no child) when the record says `built`, the list's game part was read, the list is
  there with the recorded size and time, and each input has its recorded size and time: a link
  check of the two names, six stats and one read of the record (under 1 KB).
- **Built** otherwise: the builder as a child (below). After a `built` the inputs are recorded as
  they were **before** the child started, so a file changed during the build makes the next start
  build again. After `kept-game` (the archive missing, the old list's game part kept) or `failed`,
  the record keeps the inputs of the last `built`, so the next start builds again: a list whose
  game part was not read is never current.
- **The child:** `[sys.executable, tools/gamedata.py, "actions", "--p4k", <LIVE>/Data.p4k,
  "--mapping", MOZA.xml, "--rig", web/rig/rig.json, "--out", data/rig/actions.json, "--time-limit",
  "30"]`, no shell, stdin closed, stdout and stderr to pipes whose last 2 KB go to the service's
  log, `CREATE_NO_WINDOW` and below-normal priority, the repo root as its folder. Not `python -I`
  (the zstd package may be in the user's site folder). LIVE is `config.live_folder(settings)`
  (`settings["live"]`, else `SCDASH_LIVE`, else the repo's place); with none, `failed` /
  `no-game` and no child. No `tools/gamedata.py`: `no-builder`, no child.
- **Its exit code is all that decides** (no text of it is parsed): 0 with a readable list is
  `ready` (`built` when the list's `_meta.game_read` is true, else `kept-game`); 11 to 17 are
  `no-game`, `no-zstd`, `no-rig`, `no-profile`, `busy`, `error`, `timeout`; anything else (1 and 2
  are Python's own, a crash), and an exit 0 that leaves no list the service can read, is `error`.
  An exit 0 that left the old list alone (the builder found nothing to change) is `ready`.
- **The service ends no process** (`NothingEndsAProcess`): the child ends itself at
  `--time-limit` (`config.ACTIONS_BUILD_SECONDS`, 30 s; exit 17). The step waits for it that long
  plus `config.ACTIONS_WAIT_GRACE_SECONDS` (5 s), then stops waiting, logs the child's pid and
  reports `timeout`. One build per start, never a retry. A stop of the service neither waits for
  a running child nor touches it, and nothing is recorded then, so the next start builds again.
- **The pipes** are read and closed by two reader threads of their own: on Windows a close from
  another thread waits for the pending read [seen 2026-11-28, a scratch test: the close took
  5.06 s, until the child wrote again]. A child that has exited closes its ends, so the readers
  end at once; a child that ignores its time limit keeps its two daemon readers until it is ended
  by hand, and if such a child writes the list late, the block says `failed` until the next start
  (accepted: the real builder ends itself).
- **The result reaches the page by itself:** each change of the block (`checking`, `building`,
  then `ready` or `failed`) is stored and published under the lock from the step's thread
  (`Service._actions_changed` calls `_after_change`), except before the first read and while the
  reader catches up, when only `_dirty` is set and the loop's next message carries it.
- **Before the child**, the list's and the record's paths are looked at with `link_on_the_way()`
  (they come first, before the record is read): a junction or a link is `failed` / `error`, logged
  once, no child.
- **What the service reads from a list** (`list_facts`): the file by the route's rule (at most
  1 MiB), `json.loads`, then `_meta.build.version`, `_meta.generated` (texts, control and bidi
  characters out, cut to 40) and `_meta.game_read` (a bool). Anything else is `error`. Nothing
  else of the file stays in memory. A kept list's three facts come from the record.

**The switch** `SCDASH_ACTIONS`, read once when the `Service` is made: unset or empty runs
`tools/gamedata.py`; `off` runs no step (no stat, no child, no `service.actions` block; the route
still serves a list in the instance's own data folder); a path runs that script instead, with the
same arguments. `tests/test_service_helpers.py` sets `off` for the test run on import, and `cli()`
and `Instance.spawn()` pass `actions="off"` (or a stand-in's path) to the process they start, so
**no test runs the real builder through the service**. A replay runs no step: with the variable
unset it serves `config.DATA_DIR`'s list read-only and sends a `ready` block read from it at its
start; with `off` or a path, nothing (no block, a 404). It is not a `config.json` key on purpose
(the data folder is writable by every account, and the key would name a program).

**To rerun it** (the list after a binding change while the service runs, or a fresh measurement):
`python dashboard/scdash.py stop`, delete `dashboard/data/rig/actions.state.json` only to force a
build when nothing changed, `python dashboard/scdash.py start`; `status --json` then shows
`actions` (`state`, `result`, `code`, `took_ms`), and `data/service.log` the step's lines
(`actions list: building (MOZA.xml changed)`, then `actions list: built (exit 0, 0.45 s); the
builder said: Wrote ... | done in 0.37 s, peak 82 MB / -`). `python tools/gamedata.py actions` by hand
writes the same file; the page shows it after its next reload. If that run replaced the file, the
next start builds once (the list's time no longer matches the record), and the builder leaves the
file alone when nothing changed.

### Measured (the actions step, 2026-11-28, about 4:50 PM, the game not running, a warm cache) [seen]

On test instances started with `start` from a worktree (a temporary data folder, a free port, the
sample log `run_a.log`, `SCDASH_ACTIONS` unset), the real builder and the real `Data.p4k`. The
scripts are scratch files of that session.

| What | Measured | Target |
| --- | --- | --- |
| A first start, no list: the step (decision, child, reading the list, the record) | 0.45 s (`took_ms` 453); the builder's own line: "done in 0.37 s, peak 82 MB"; 769 listed, 0 problems | under 3 s, under 100 MB |
| The builder's command as the step runs it, from the parent's side (three runs: wall time from `Popen` to its exit, peak working set read on the child's handle after it) | 0.44 to 0.50 s; 82.5 to 83.5 MB | the same |
| A second start, the record matching | no child; the log's "actions list: current (...): no build" | - |
| A start after the record's `MOZA.xml` entry was edited (the file itself untouched) | one child, 0.45 s; the builder said the list "is current" and left it alone: the same time and bytes, `rev` 0 | - |
| `--live` an empty folder, a list on disk | `ready`, the list's `game_read` false, the record `kept-game` with no inputs; the next start built again ("the last check's result was kept-game"), 0.11 s each | - |
| `--live` an empty folder, no list | `failed` / `no-game` (exit 11), 0.08 s | - |
| The service's private working set | 25.2 MB at its first answer, 26.0 MB three seconds after a build; 25.2 MB with the step `off` | 30 MB |

Python 3.12.10 and its `pythonw` (what `start` runs) both import `zstandard` 0.25.0. Not measured
here, and the user's to arrange (stage B): a cold cache (the first
start after Windows restarts), the game loading, the game in the PU. A second start in any data
folder showed a peak working set near 70 MB (the private working set stayed at 25 MB) with the
step `off` too, so that peak is not the step's [seen; its cause not looked into].

## The keys and the hands block (stage K4 of plan T781, 2026-12-14)

`scdash/keys.py` adds the keys beside each strip row, the keyboard-only list under it and the
message's top-level `hands` (shapes and invented examples: [`STATE.md`](../STATE.md), Controls under
"Blocks the views share", and `hands` under "The message"). Built by Worker T809; not yet reviewed,
not yet seen on the side monitor.

- **One source:** `data/rig/actions.json` (its `inputs` and `lists`, stages K1a and K1b), read by
  `keys.Loader` once per change of its size and time, and only when `Service._keys_due` is set: at the
  start, when the start-up step publishes, when a game run ends. Never at each payload, and no game
  file. `board.build(..., keys=)` gets `{"snap", "word"}`; `_keys_version` is in the board's inputs.
- **The context** (`keys.context`, plan §4.6's table) is worked out in `views.hands` at each build,
  before the model, in a guard of its own: `ground`, `tool` (the state's `held` by its EXACT class in the
  list's `tools`, review T795; only while the game runs; 1,800 s), `foot`, `rig`, `none`. Off the rig a
  view's `controls` is null (KY-M3). The service lifts `hands` out of `board` into the message
  (`_lift_hands`) and writes a `ctx` line to the recording at each change (`_rec_ctx`).
- **The step's inputs** are seven since K4: the game's saved profile (`actions.saved_path`, may be
  missing: recorded as null) and `reference/keys.hand.json` join the five; a record written before
  K4 means build. When a game run ends with the saved profile changed, `Step.rerun()` runs the check
  once more on its own thread (KY-F2); it starts no child while the game's process is alive (KY-F3).
- **`keys` "old"** (KY-M6): another build than the log's `FileVersion`, a list whose game part was not
  read, or the saved profile's stat unlike the record's.
- **Tests:** `tests/test_keys.py` (every row of §4.6's table, the strip's and the hands block's
  shapes, `shared`, `changed`, `cleared`, the cut at 16, a dead map, the three `keys` words, KY-M8's
  strings, the `ctx` lines, KY-F1 to KY-F3 on the step's stand-in); `views_baseline.py` takes K4's three
  added paths out of the five activity views' digests (`K4_CONTROLS_PATHS`), so the digests did not move
  (KY-M10).
