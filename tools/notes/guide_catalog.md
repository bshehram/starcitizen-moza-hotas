# `guide_catalog.py`: the dashboard's crafting and blueprint tables

Its four commands, what it reads, and its rules.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- What it is, what it reads and writes
- `dashboard`, `blueprints`, the facts it rests on, the tests

## What it is, what it reads and writes

- **`guide_catalog.py` writes the dashboard's crafting and blueprint tables, and holds the blueprint catalog's builder** (since 2026-11-30, T116; under this name since the cutover of 2026-12-15, plan T854 stage X1).
  Four commands: `dashboard` and `blueprints` write the dashboard's two tracked tables; `scmdb --from DIR` makes the SCMDB extract, `guide/data/scmdb.json` (git-ignored; not under `guide/data/ref/`, where `guide.py build` reads every `.json` as a layer; `--out-extract` names another file); `build` writes the whole catalog, with the extract's awards, to the file its required `--out` names (a research command: no default file, and nothing reads its output). SC Guide's own blueprint table is not this tool's output: `python tools/guide.py kb build --only blueprints` writes `guide/data/game/live/blueprints.json` with the same `Builder` and no extract. The catalog's shape, field by field, is in `.claude/scbot/notes/T116/SCHEMA.md` (draft 4 since T121, with every requirement kind's fields); the script's docstring says what it reads.
  - **Reads** `Data\Game2.dcb` and `global.ini` through the DataCore reader of
    `dashboard/reference/build_reference.py` (imported, never changed), `dashboard/reference/ores.json`
    (only to name each resource's ore the way the ore cards do), and, for `build`, the SCMDB extract when
    it exists (`--scmdb`, default `guide/data/scmdb.json`, the file `scmdb --from <folder>` makes from an
    SCMDB snapshot; its awards are used only for pools the game data names no award for, marked
    `src: "ref"` with the source and date). The two files' text is hashed into `_meta.inputs`, the script
    into `_meta.generator`.
  - **Writes** deterministically: `_meta` indented, then one line per entry of every map, sorted; a run
    that changes nothing keeps the old `generated` date, so two runs give identical bytes. Written through a
    temporary file and a rename, retried for two seconds while a reader holds the old file. `--check` exits
    0 when current and 1 when the file would change or is missing. The run lowers its own priority (below normal on Windows, nice elsewhere), so it may run while the game is up. Two runs at once do not break each other: a run sweeps only the temporary files of runs that have ended (the pid in the name is not running: one Toolhelp snapshot of the process table on Windows, which opens no process, and `os.kill(pid, 0)` elsewhere; when that cannot be read, nothing is swept). Each run still reads `Data.p4k`, so run one at a time.

## `dashboard`, `blueprints`, the facts it rests on, the tests

  - **`dashboard`** (since 2026-12-05, plan T277 stage PC, for the side-screen dashboard): builds the same
    catalog in memory, never with the SCMDB extract, and writes the tracked `dashboard/reference/crafting.json`:
    per ore, how many player blueprints take it, of which kinds, up to four stats its quality moves and up to
    three items that take the most of it (no item with no name, or with one made from its record). It reads
    `Data.p4k` and `dashboard/reference/ores.json` (ores are named as it names them), so it needs the game
    installed (or `--fixture FILE`, an invented record set, which the tests use). `--check` builds in memory
    and writes nothing: exit 0 when the table is current, 1 when it would change. `_meta.generator` is the
    hash of the whole tool, so **any edit to `tools/guide_catalog.py` makes `dashboard --check` answer 1
    until the table is written again with the game closed**. A run that changes nothing keeps the file and
    its `generated` date. After a game patch, with the game closed: `python dashboard/reference/build_reference.py`
    first, then `python tools/guide_catalog.py dashboard` and `blueprints` (each with `--check`), then
    `python dashboard/reference/build_reference.py --fetch-pay`, online, for the pay estimates
    (git-ignored `dashboard/data/reference/pay.json`; nothing until SCMDB has the new build's dataset).
    `python tools/guide.py patch` runs them in order (`scguide/patch.py`; the online fetch only with
    `--online`). The table's caveats and size are in `../dashboard/AGENTS.md`, "Reference data: what
    a reader must know".
  - **`blueprints`** (since 2026-12-10, stage AC1, for the dashboard's Crafting view and blueprint table):
    writes `dashboard/reference/blueprints.json` (tracked: one row per player blueprint, game data
    alone, built with `Builder(src, ores, {})`; about 20 s, game closed or not: 42 s seen on Dec 10 with the
    game running, as the run lowers its own priority). More than one file is named
    `blueprints.json`: the tracked one is the dashboard's, `guide/data/game/live/blueprints.json` is SC
    Guide's (`guide.py kb build`), and `build` writes the one its `--out` names. Every table's `_meta.generator` is the hash of the
    whole tool file, so any edit to it makes `dashboard --check` and `blueprints --check` answer 1 until both
    are rebuilt (seen in AC1: crafting.json's `generated` and `generator` moved, nothing else). The row's
    fields are in the table's own `_meta.lookup` and in `../dashboard/STATE.md`, "The blueprint catalog".
    The `blueprints` tests read `tools/guide_catalog_fixture/blueprints_records.json`, five invented player
    blueprints added to `records.json`'s records in memory, so `records.json`, `build`'s pinned bytes
    (`BUILD_PIN`) and the crafting figures stay as they were.
  - **Facts it rests on [game, 4.10.3]:** a slot is a `CraftingCost_Select` under
    `tiers[].recipe.costs.mandatoryCost.options[]`; a `CraftingCost_Resource` stores SCU
    (`SStandardCargoUnit.standardCargoUnits`), a `CraftingCost_Item` a count (hand-mined gems, Saldynium
    ore, a Yormandi eye; the item's `ResourceContainer.defaultComposition` names its resource); a quality
    effect is `CraftingGameplayPropertyModifierValueRange_Linear` or `_LinearIntegerAdditive`, up to five
    ranges, or a null range = no effect. Pools are handed out by `BlueprintRewards` in a contract's
    `contractResults` (1,054), by `MissionModifier_TemporaryBlueprint` (2) and by `ScenarioProgress` tier
    rewards (25, the Xenothreat event; gated through the contracts that feed the event's points). The
    default blueprints are `CraftingGlobalParams.defaultBlueprintSelection` (9). A star system is the tag
    just below the tag named "System" in the location tag tree.
  - **A record shape it does not know** is listed in `_meta.unhandled` and printed as a warning, never
    dropped silently. A missing ores table or Data.p4k stops the run with one line. After a patch, run `build --out <a file outside the repo>` and read that list first.
  - **`source`** (default / contract / event / temporary / gated / pool-only / none) is worked out: a
    scenario with `schedule.enabled` false counts as a closed gate, which says nothing about what CIG runs
    on the live servers (`ContentUnBlocker_Scenario` is off in the files and may be on in the game). Two more readings, not game facts: an award whose contract template is marked not for release or work in progress, or whose contract has `maxInstances` 0, counts as not released (review T120, 2026-11-30: 10 awards and the Siege of Orison contract `SOO2`); the reward flags `on` are named by the file's `EMissionResult` enum on the assumption that index order is that enum's.
  - **Tests:** `python -m unittest discover -s tools -p "test_guide_catalog.py"` (100 tests, about a
    second; counted on 2026-12-10) on the invented `guide_catalog_fixture/` (no real item, place, contract or player: keep it
    that way). Each rule was taken out once: the review's 49 mutations plus 25 of the fix round: all caught but one equivalent; T121's 20 (the location requirement, the `scmdb` comparison's unreleased set, the sweep): 20 of 20 caught (2026-11-30).
