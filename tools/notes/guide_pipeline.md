# `guide.py` and `scguide/`: SC Guide's pipeline

`kb build`, `build` and `check` (the compile), the Changes files, patch day, and what was retired at the cutover.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- `guide.py kb build`: the game tables' run
- `guide.py build` and `check`: the compile
- The Changes files
- Patch day
- Retired at the cutover

## `guide.py kb build`: the game tables' run

- **`guide.py` and `scguide/`: SC Guide's pipeline** (plan `.claude/scbot/notes/T854/PLAN.md`, stage K1,
  T856, 2026-12-15). `python tools/guide.py kb build [--channel live|ptu] [--only ...] [--check]` writes the
  game tables into `guide/data/game/<channel>/` (git-ignored); `status` reads only `build_manifest.id`
  and the tables' headers. Before the first `kb build`, `build` (exit 2), `check` (exit 1) and `status` say that
  it comes first and write nothing (T1158; until then `build` stopped at a link of the reused tables, "the
  link guild goes to 'Academy of Science'"); with some tables there and others not, the fault is followed by
  a line naming those that are missing. Exit 0 done, 1 `--check` found a table that would change, 2 a table failed or
  a usage error, 3 the game is running (checked before anything is opened), 4 another run holds the
  lock. Extractors are the modules of `scguide/kb/` (each exposes `TABLES` and `DECL`; a new stage adds
  a file and edits none); `scguide/kb/common.py` holds the table writer, the census (a table whose
  record counts do not add up to kept + left out by a named reason is not written), ids, text cleaning,
  the game check and the lock, built on the catalog tool `guide_catalog`'s helpers (imported, not copied). The
  first table, `blueprints`, runs `guide_catalog.Builder`: on 4.10.201.48085 its maps equal those of the catalog tool's `build`
  (1,635 blueprint records, 176 pools). `clean_text` also strips markup tags (`<EM4>`), which
  the retired page tool's text cleaner did not, adding no space before closing punctuation where a tag sat
  (T879); its expected texts are literals in `test_guide_kb.py` since the cutover. Tests:
  `python -m unittest discover -s tools -p "test_guide_kb.py"` (31; fixture `tools/scguide_fixture/`, invented records). The docstrings of `guide.py` and `common.py`
  are the reference.

## `guide.py build` and `check`: the compile

- **`scguide/compile.py`, `ids.py`, `sections.py`: `guide.py build` and `check`** (stage C1, T860,
  2026-12-15). `build` reads the game tables (`guide/data/game/<channel>/`), the reused tables
  (`dashboard/reference/`, `--ref`), the ref layers (`guide/data/ref/*.json`: `_meta.source`, `day`, `kind`,
  `values` by exact name) and the store (`scguide/user.py`), and writes `guide/data/app/<channel>/`:
  `<table>.rows.js`, `<table>.dNN.js`, `search.js`, `manifest.js` (last, with every file's sha256), and
  `build-status.js`; then runs `check`. Every table must be declared in `sections.TABLES`; `ids.py` maps each
  table's own keys to the id rule (one adapter per table). A declared link to no record fails the build
  (exit 2) naming the record; a join on a name that finds nothing is counted (`UNJOINED`, the manifest's
  `unjoined`). Back-links are made from every link of every table. Chunks: 2^k per table by sha256 of
  `kind:id`, under 1,900,000 written bytes. JSON only, no archive (about 1 s on 4.10.3). **`build`
  writes `dashboard/data/plan.json` by default from the default data folder (`guide/data`); from another
  `--data` it writes none unless `--plan-out` names one; `--no-plan` writes none** (X1-R3, since the cutover
  of 2026-12-15). `check` then checks it too: missing, written by another tool, or out of date. Exit 0, 1 (check problem or store fault), 2, 4. A build is all
  or nothing: any fault after its first write puts every app file, the status and the store's files back (exit 1).
  An unreadable or non-object table, NaN or an infinity in any input, or a new table's key outside the id rule fails
  it (exit 2). Strings with game markup are made plain (line breaks kept). `check` names any `.js` no manifest
  names (T877, after review T873). Relations are declared in `sections.RELATIONS` (ruling T876,
  `.claude/scbot/notes/T876/RULING.md`, keyed by source kind, relation and target kind, each with its back name,
  labels, and hard or soft with a ceiling): an undeclared one, a hard link to nothing, or a soft relation past its
  ceiling (counted from 50 links) fails the build; a soft miss stays on the record as `unlinked` words, counted in
  the manifest's `relations`. `EXTENDS` is a list (table, part, kind, base, what to do without one): a
  `ship_specs` ship merges into its `ships` record, 17 spec-only classes become ship records, and `_variant` takes
  the spec's mark first. Search is `search.NN.js` parts of at most 1,000,000 bytes (T882). **On the real 4.10.3 tables `build` and
  `check` exit 0 with nothing patched** (T886, Dec 15: 77 files, 56.6 MB, 5.3 s; search in two parts). Tests: `python -m unittest discover -s tools -p
  "test_guide_compile.py"` (73; 14 in `FixRoundT873`, the ruling's 18 cases and 4 more in `RulingT876`) on
  `scguide_fixture/compile/` (made by `.claude/scbot/notes/T882/make_fixture.py`)
  and J1's fixture store.

## The Changes files

- **`scguide/changes_app.py`: the Changes files** (stage C3 part B, T889, 2026-12-15; R-C9). The compile calls
  `files(data_dir, channel, index) -> ({file: bytes}, manifest entry or None)`: the newest diff that ends in the
  channel (live: `diff.latest_live`; ptu: the newest live-to-ptu folder) made into `changes.js` (from, to,
  `renames`, `touches` or null with no store and in ptu, `tables` with label, the four counts, `chunks` and
  `side`) and `changes.dNN.js` (the four lists per table, a table too big for one chunk split under its own
  name). Pure: reads the changes folder, writes nothing. A field is worded by the display label where
  `declared_label()` finds one in `display.py`'s declarations (head facts and stats figures, `[...]` read as
  `[]`), else by its path; directions are diff.py's alone. Every map of records is listed (armor's entries,
  places_extra's places), so a table's counts can be larger than the manifest's. Tests: `python -B -m unittest
  discover -s tools -p "test_guide_changes_app.py"` (24); 23 of 23 hand mutations caught.

## Patch day

- **`scguide/diff.py`, `patch.py`, `ref.py`, `relink.py`: patch day** (stage C2, T874; plan 4.7 to 4.9). `guide.py kb
  diff [--from live|prev|ptu] [--to live|ptu] [--only t] [--report]` matches records by guid, then by key: added,
  removed, renamed (by guid only, never by name), changed per field at any depth (`stats.damage.physical`,
  `ports[optic].size`) with each number's change and percent; "buff" / "nerf" only where `diff.DIRECTIONS` declares
  a field's direction (each with its source; T880 declared fps_weapons, armor, clothing, tools,
  consumables, mission_extras and reputation reward sizes, each sign from the records or the game's own card and
  description text; a field whose sign is not settled stays up / down), else up / down.
  A diff ending in live also diffs the dashboard's tracked tables (`git show HEAD` against the disk; needs a git
  checkout). It writes `summary.json` (with `renames` and "touches you", the store links a change reaches) and
  `report.md` under `guide/data/changes/<from>__<to>/`. `kb build` copies a live table of another build to
  `game/prev/` before writing it. `--channel ptu` writes only `game/ptu/` and `app/ptu/` and builds with no store
  (R-T1, R-T2). `guide.py patch [--from N] [--online]` runs root `AGENTS.md` section 7's commands as child processes
  in order (steps 4 and 5 are `tools/guide_catalog.py dashboard` and `blueprints`, the last `tools/pages.py build`), one line each, stops at the first failure with its output (step 1, `gamedata.py check`, only
  reported), exits 3 while the game runs, and lists the files git reports changed. `ref fetch uex-items` saves
  UEX's `items_prices_all` (no token needed on 2026-12-15 [ref]; their API page allows use in any project; kept
  git-ignored) as `guide/data/ref/uex_items.<kind>.json` layers. `user relink` rewrites only the store links a
  live diff's rename map names, imports user.py and text.py, and refuses a diff that ends in ptu. Everything `guide.py`
  prints is UTF-8, errors replaced (`printable_stdout`, T909: a redirected stdout on Windows is cp1252). Tests:
  `python -B -m unittest discover -s tools -p "test_guide_patch.py"` (32, with fakes for every child command) on
  `scguide_fixture/patch/`.

## Retired at the cutover

- **Retired at the cutover (2026-12-15), plan T854 stage X1.** SC Guide replaced the SC Game Plan page
  (the user's go, Dec 15). Removed: `gameplan.py`, `test_gameplan.py`, `gameplan_fixture/` (the page's
  writer: its plan writer lives on as `scguide/dashplan.py`, its catalog fold in `scguide/kb/armor.py`);
  `gameplan_window.py`, `test_gameplan_window.py` (now `guide_window.py`); `scguide/migrate.py`, its
  test and fixture (the one-time move of the page's state and journal into the store, done and proven
  that day). Renamed: `gameplan_catalog.py`, its test and fixture, to `guide_catalog`. Git keeps them:
  `git log --diff-filter=D --oneline -- tools/gameplan.py` names the commit that removed them. The page
  itself and its folder are in `guide/data/archive/` (git-ignored), and nothing reads them. Where another
  entry here says "the retired page tool" it means `gameplan.py`, "the retired window tool"
  `gameplan_window.py`.
