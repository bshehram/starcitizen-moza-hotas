# SC Guide's store: `guide/data/user/` and `scguide/user.py`

Every file of the store, its shape, the rules a write must keep, and what `build` does with it. Open it before you write the store after a log check.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

## The store on one page

Written on 2027-01-01 from the module's own opening text and its `SHAPES` table (`tools/scguide/user.py`, commit
`dce95bd`) **[seen]**. Where this page and the code differ, the code is right: `SHAPES` is the whole shape of
`state.json`, and `check_store` is the judge of every file.

**Where:** `guide/data/user/` (git-ignored). Claude types it, no tool does. Any file that is not one of these is
a fault (Windows' own `Thumbs.db` and `desktop.ini` are passed over).

| File | What it is | Top-level shape |
| --- | --- | --- |
| `state.json` | the user's game state, schema 2 | see the next table |
| `journal/<yyyy>/<yyyy-mm-dd>.json` | a journal day; the file's name is its day | `{"day", "entries": [...]}` |
| `plans/<id>.json` | a plan document | `{"id", "title", "status", "updated", "summary", "blocks", "refs"}` |
| `notes/<topic>.json` | a topic's notes | `{"topic", "title", "notes": [...]}`; a note needs a mark and an `as_of` |
| `img/<file>` | pictures that blocks name | png, jpg, jpeg, webp |

**A journal entry** is `{"id", "kind", "title", "body"}` with optional `start` and `end` (clocks, `08:34`),
`time_note` (plain text, at most 60 characters: the time in words where no clock is given) and `refs`. `id` is
`j-<yyyymmdd>-<n>`; `kind` is one of `session`, `plan`, `decision`, `note`. A plan's `status` is one of `current`,
`planned`, `on hold`, `done`, `set aside`; a note's, `current` or `superseded`.

**`state.json`** (a key marked * is required; a key that is not listed is a fault):

| Key | Shape |
| --- | --- |
| `schema`*, `updated`*, `build`* | 2; a time; the game build, plain text |
| `home`, `balance` | a link to a place; `{"auec"*, "known"*}` |
| `ships`* | each `{"ship"*, "at"*, "pledge", "fitted": [{"item"*, "crafted", "known"}], "known"*, "note"}` |
| `items` | each `{"item"*, "n"*, "at"*, "crafted", "known"*, "note"}` |
| `lots`* | each `{"ore"*, "q"* (a quality or null), "scu"* (an amount or unread), "at"*, "known"*, "note"}` |
| `orders`* | each `{"id"*, "station"*, "state"* (`running` or `ready`), "ready_at"*, "label"*, "known"*, "note", "lots"*: [{"ore"*, "q"*, "scu"*}]}` |
| `standing` | each `{"ladder"*, "org", "value"*, "goal_rank", "known"*, "note"}`; the same ladder twice only with different `org` |
| `blueprints` | each `{"bp"*, "received", "from" (a contract, giver, event or org), "known"*, "note"}` |
| `rejected` | each `{"giver"* (a giver or an org), "what", "known"*, "note"}` |
| `objectives`* | each `{"id"*, "n"*, "status"* (`planned`, `in_progress`, `done`, `blocked`), "chip"*, "title"*, "plan", "next_step", "materials": [{"ore"*, "need_scu"*, "min_quality", "floor_open"}], "done", "slots_label", "slots": [{"k"*, "v"*, "have", "first"}]}` |
| `plan`* | `{"preflight", "notes", "refine_method", "current_run", "runs": [{"id"*, "status", "targets": [{"ore"*, "min_quality", "skip_below"}], ...}], "sell": [...]}`; a run and a sell entry go to the dashboard's `plan.json` as they are |

**The rules a write must keep:**
- **One fact, one field.** A fact about the user's game is typed in one field of `state.json`, and every view of
  it is derived; history is the journal's.
- **Every fact says how it is known.** Each entry of `ships`, `items`, `lots`, `orders`, `standing`, `blueprints`
  and `rejected` has a `known`: `{"kind"*, "what", "when"}`, `kind` one of `seen`, `you`, `game`, `ref`, `inf`,
  `when` an ISO day or minute. A `note` is one line, at most 300 characters.
- **A link must reach a record.** `ship`, `at`, `item`, `ore`, `bp`, `ladder`, `org`, `giver` and the like are
  links `kind:id`, checked against the ids index of the `live` tables and the store's own records.
- **A time** (`updated`, an order's `ready_at`, a blueprint's `received`) is ISO with the offset and nothing
  else: `2026-12-20T10:20:00-08:00` (no `Z`, no fraction).
- **Texts** follow `tools/scguide/text.py`: `**bold**`, `{kind: detail}`, `[[kind:id|words]]`, backslash escapes,
  typed blocks; no HTML. The fields that go to the dashboard are plain text.
- **A file is at most 1 MiB**, and a lone surrogate, NaN or a key given twice anywhere is a fault.

**After a write:** `python tools/guide.py build`, then `python tools/guide.py check`. `build` checks the whole
store first; on any fault it writes nothing but `build-status.js`, naming the file and the field. Else it writes,
all or none: a zip of the store into `guide/data/user-history/` (when it changed), the app's files (`user.js`,
`journal.<yyyy-mm>.js`, `plans.js`, `notes.js`), the dashboard's `dashboard/data/plan.json`, and
`build-status.js` last. `check` changes nothing.

**On a patch day** a record the store links to can be renamed: the Changes summary lists the store links a
change reaches ("touches you"), and `python tools/guide.py user relink` rewrites only the links a live diff's
rename map names. That is in `guide_pipeline.md`, *Patch day*.

## The entry as it stood in the always-loaded file

- **`scguide/user.py`, `text.py`, `dashplan.py`: SC Guide's store** (stage J1, T857, with the fix round T872 after
  review T866; plan `.claude/scbot/notes/T854/PLAN.md` 4.5 and 4.10). The store is `guide/data/user/`
  (git-ignored): `state.json` (schema 2; `SHAPES` in user.py is its whole shape), `journal/<yyyy>/<yyyy-mm-dd>.json`,
  `plans/<id>.json`, `notes/<topic>.json`, `img/`. `user.build(Paths(...), ids)` reads each store file once and
  checks it all first (a lone surrogate, NaN, a key twice, an unknown file, a link to no record: each a fault
  named by file and field); on any fault it writes nothing but the status file. Else it works out every change
  and makes them all or none, in order: the zip of exactly the bytes it read into `guide/data/user-history/`
  (when the store changed; all of 30 days kept, then the newest of each week, pruned after the writes), the app
  files (`user.js`, `journal.<yyyy-mm>.js`, `plans.js`, `notes.js` in `guide/data/app/live/`), the plan when
  `plan_out` is given, and the status file last; a file held past about 2 s puts back what was written, byte
  for byte, and exits 1 with a `WRITE` line. `user.check` changes nothing. A time is only
  `2027-01-10T10:20:00-08:00` (an offset, no `Z`, no fraction). Texts: `**bold**`, `{kind: detail}`,
  `[[kind:id|words]]`, backslash escapes, typed blocks; no HTML; the dashboard-bound fields are plain text.
  `ids` is a mapping `kind:id` -> name (C1's ids index, matched exactly). `dashplan` is the plan writer (a port
  of the retired page tool's, proven equal value for value before the cutover: R-D1). Its behavior is pinned
  by `DashPlanGolden` in `test_guide_user.py` against `scguide_fixture/user_plan.json` (and the cuts list,
  `user_plan_cuts.json`). An entry may carry `time_note` (plain, at most 60 characters) and a standing an `org` link; two
  standings may share a ladder with different orgs (T878). A rejected entry's `giver` links to a giver or an org, and a
  blueprint's `from` to a contract, giver, event or org (T881). Tests: `python -m unittest discover -s tools -p
  "test_guide_user.py"` (59, about 3 s) on the invented `scguide_fixture/user/`, `user_ids.json`,
  `user_plan.json` and `user_plan_cuts.json`; the fixture generator is in the T857 notes.
