# `tools/` — working notes for Claude

The regeneration and validation scripts. The human-facing usage, requirements, and gotchas are in
[`README.md`](README.md); this file is the working guidance for editing or running them.

## What you need to know

- **All tooling is Python 3, cross-platform.** The user wants the repo workable from a Mac too, so
  the PowerShell scripts were ported to Python on 2026-11-23 and deleted. Keep it that way: no
  new `.ps1`, no Windows-only APIs, `pathlib` for paths, argument lists (not shell strings) for
  subprocesses. Dependencies go in [`requirements.txt`](requirements.txt).
- **Run everything from the project root**, not from inside `tools/`. The scripts locate the repo
  from their own path, but the docs and commands assume the root.
- **`gamedata.py` is the ground-truth reader.** It pulls `Data\Libs\Config\defaultProfile.xml`
  and the English `global.ini` straight out of `Data.p4k` (read-only, ~1 s) — the game's own list
  of every action, its **actionmap**, and its default bindings for the build that is installed.
  - `python tools/gamedata.py check` — run this **first** after any edit to
    [`../MOZA.xml`](../MOZA.xml) and after every game patch. `UNKNOWN` = the action name no longer
    exists; `WRONG-MAP` = the game will silently drop it; `MULTI-BIND` = the action has more
    than one `<rebind>`, and the game keeps only the last (added 2026-11-26 after a second rebind
    silently replaced the throttle's reverse axis and Autoland); `STRAY-PROFILE` = another
    control-profile `.xml` somewhere under the mappings folder, which the game lists in its
    profile menu as a second "MOZA (1)" (added 2026-11-28 after a session's before-copy did
    exactly that; printed only when one is found, dot-folders skipped); `GHOST` = a stock joystick binding
    (they land on `js1`) the profile neither rebinds nor clears. A ghost on an input the profile
    also uses double-fires wherever both maps are active — judge each one by whether the two
    contexts can be live together; many (spectator, menus, turret aim) are harmless or wanted.
  - `python tools/gamedata.py catalog` — rewrites the catalog in
    [`../reference/`](../reference/CLAUDE.md) and removes the previous snapshot. After it runs,
    update the version stamp in [`../CLAUDE.md`](../CLAUDE.md).
  - Needs `zstandard` on Python < 3.14 (installed with `--user` into the system Python 3.12 on
    2026-11-23). The user has cleared installing packages like this as needed.
  - Finds `Data.p4k` by walking up from the repo (`LIVE` = four folders above the root). In a
    clone outside the game install that path doesn't exist, so `--p4k` is required there.
  - **The activation mode is read in any letter case** (`activation()`): the game's file writes
    `activationMode`, `ActivationMode` (21 actions) and `activationmode` (1). Until 2026-11-28 it
    read the first spelling only, so those 22 had a blank *Activation* cell in the catalog and
    `"activation": null` in `rig.json`. `has_trigger()` and `is_analog()` beside it say only what
    the file says: a mode or trigger flag, and an `optionGroup` or an axis default (an action can
    have both, or neither). None of them says a button "cannot" fire an action.
  - `python tools/gamedata.py actions` (since 2026-11-28) writes the dashboard's list of every
    action, bound or not: `dashboard/data/rig/actions.json`, git-ignored, schema in
    [`../dashboard/RIG.md`](../dashboard/RIG.md), design in
    [`../dashboard/design/actions/ACTIONS.md`](../dashboard/design/actions/ACTIONS.md) §5.
    `build_actions()` is its pure core (tested on an invented game part,
    `dashboard/tests/samples/actions_game.json`); `--check` writes nothing and exits 10 when the file
    would change; exit codes start at 10 (Python's own are 1 and 2), so that the dashboard's
    service can tell failures apart without reading text (its start-up step, stage B, is
    `dashboard/scdash/actions.py`, 2026-11-28). Rules that must hold:
    - **One state function** (`slot_state()`) decides bound / cleared / stock / unbound for both
      `check`'s GHOST lines and the list. `check`'s output must not move: test 13 keeps the old
      `cmd_check` beside the new one and compares their lines on the real profile.
    - **The loader is bounded** (`check` and `catalog` use it too): the archive opened with read,
      write and delete sharing (`open_shared()`, copied from `dashboard/scdash/winutil.py`), the
      directory walked in `CD_CHUNK` pieces joined by `CD_OVERLAP` (`find_entries()`), no directory over
      `CD_MAX` (2 GiB), no entry over `ENTRY_MAX`, each entry unpacked to exactly the size its directory
      record gives (a zstd frame cut short unpacks without an error), the directory checked to lie inside
      the file. `read_central_directory`,
      `read_entry`, `zstd_decompress`, `cryxml_to_tree`, `build_info` and the constants keep their
      signatures and behavior for `../dashboard/reference/build_reference.py`; the new limits are
      optional arguments only this loader passes. The loader's errors are `GameDataError`, a
      `SystemExit`, so uncaught they end a program exactly as the old `sys.exit("text")` did.
    - **The actions command** checks the size and time of `Data.p4k` and `build_manifest.id`
      before and after its read and throws the result away when either moved (exit 15), and ends
      itself at `--time-limit` (exit 17): the service ends no process.
    - In a git worktree `LIVE` is not the game's folder (the worktree is not inside it): pass
      `--p4k`. The tests read `SCDASH_LIVE` for the same reason.
  - It reads only plain-zstd entries. If CIG ever encrypts those two files it exits with a clear
    message; a community extractor such as unp4k is the fallback (see [`../CLAUDE.md` §10](../CLAUDE.md)).
- **`validate_actionmaps.py` is the post-load proof.** It diffs [`../MOZA.xml`](../MOZA.xml)
  against the game's normalized export (`…\Profiles\default\actionmaps.xml`). The game **drops**
  wrong-map actions, so a `MISMATCH` — or an unexplained `NOT-IN-EXPORT` on a non-default action —
  means the running game did not keep a binding. Since 2026-11-26 it also compares the **inputs**:
  `INPUT-DIFF` = the game holds a different input for that action (a lost or replaced binding, or
  the profile not loaded since an edit), and `LEFTOVER` = a joystick binding the game holds that
  `MOZA.xml` does not declare (loading is an overlay, so a binding removed from the file lingers
  in the game). Non-zero exit on `MISMATCH`, `INPUT-DIFF` or `LEFTOVER`. Before that date it
  compared actionmaps only and reported a clean result while two bindings were lost. Reads local
  files only. It can only be as fresh as the last time the profile was loaded in-game: the game
  writes the export when it quits, so load, quit, then run.
- **`regen_cards.py` rebuilds [`../cards/`](../cards/CLAUDE.md)** from the art in
  [`../diagrams/`](../diagrams/CLAUDE.md) plus binding tables embedded in the script. Key rules:
  - The cards are **not auto-derived from [`../MOZA.xml`](../MOZA.xml)**. When a binding changes,
    edit the matching row in this script *and* the XML, then re-run. See [`../CLAUDE.md` §8.3](../CLAUDE.md).
    The script does read the XML for the dashboard files. It makes every file (rig and cards) in
    memory, checks them, and writes **nothing** when the tables and the XML disagree: a bound input
    with no row, a row whose input is bound nowhere, a row whose `Actions` / `VariantActions` are
    not the actions bound on its input, a variant with no action in its mode, two jobs live in one
    mode on one press. Files are written through a temporary file, retried while a reader (the
    dashboard's service) holds the old one; a file that already holds the same thing is left alone
    (a PNG judged by `png_facts`: pixels, palette, chunk list), and `rig.json` goes last. A write
    that still fails can leave a mixed set, which `test_rig.py` catches and a rerun repairs. A
    killed run's leftovers are swept at the next start.
  - Needs Pillow and a Chromium-family browser (Chrome, Edge or Chromium; `CARD_BROWSER`
    overrides the search). Look at both PNGs after a run for clipped text.
  - **The same run also writes the dashboard's rig reference** into `../dashboard/web/rig/`
    (since 2026-11-27, schema 2 since 2026-11-28): `rig.json` and eight view images
    (`grip_front`, `grip_side`, `base`, `keypad`, `dials`, `levers`, `right_module`,
    `left_module`) in the page's colors, MOZA's sample readings painted out. Inputs besides the
    tables: `MOZA.xml` (actions and actionmaps per input), the catalog in `../reference/` (labels,
    stock activation modes, stock joystick bindings), the art. The literals after the tables say
    the rest: `CARD_ART` (the cards' six crops, unchanged), `VIEWS` (the screen's eight),
    `MODES` / `LIVE_MODES` / `MAPS` (which operator modes each actionmap is live in, and which
    modes each of the page's filters covers, with the whole sentences that say so and where they
    sit), `STATUS` (the one hand-kept place for flown / unverified / trial, each quoting root
    `CLAUDE.md`), `READINGS`, `DISCS` and `DISC_FINDER` (the number discs, found by code and named
    from rough positions), `FINGERPRINTS` (the names as read by eye), `RIG_ART`.
    `python tools/regen_cards.py --dashboard-only` writes just those files, without the browser.
    `--sheets <folder>` writes contact sheets to read the disc names by eye, `--fingerprints` prints
    the table to pin them (root `CLAUDE.md` §8.3 and §8.5 say when). `STATUS_WORDS` and
    `MODE_WORDS` are advisory: the run prints a warning when a quote uses no word of its status or
    mode, and nothing fails. The schema is in [`../dashboard/RIG.md`](../dashboard/RIG.md).
  - `dashboard/tests/test_rig.py` reads the tables with `ast` and **fails when any of those inputs
    (or the rig code) changed and the rig files were not regenerated**; it also checks the card
    tables against `MOZA.xml` (inputs and actions), the printed `cards/*.svg` against the tables,
    every quoted sentence against root `CLAUDE.md` (once, in the place named, as whole sentences),
    the strips' statuses in `dashboard/reference/controls.hand.json` against `STATUS`, the PNGs
    themselves (decoded, hashed, discs found again, names against `FINGERPRINTS`) and the pinned row
    ids; with Pillow it compares the files with a fresh in-memory build (`rig.json` byte for byte,
    each PNG by `png_facts`). The rig code's hash is over the parsed code, so a comment or a blank
    line in it needs no regeneration. Run it with
    `python -m unittest discover -s dashboard/tests -p "test_rig.py"`. So after any card edit, run the
    full generator and commit `dashboard/web/rig/` with the cards.
  - **A change to what `controls.json` reads of the card tables moves the `inputs` hash of the
    dashboard's reference tables** (`dashboard/reference/*.json`): each row's `Label`, `Primary`,
    `Hint` and `Unbound`, and its variants' tag and text (`CARD_FIELDS`, `VARIANT_FIELDS` in
    `build_reference.py`, which `read_card_tables` cuts the rows to and `card_bytes` hashes, as
    Python parses them). A comment, any other code and any other field (`Screen`, `Where`,
    `Actions`, a variant's color) move nothing (since 2026-11-28; before, the whole file was
    hashed). After a change to one of those fields rerun
    `python dashboard/reference/build_reference.py` (35 s on 2026-11-28 with the game closed, 58 s
    with it running; it reads `Data.p4k`) and commit the tables. `--check` says whether they are current, and
    `dashboard/tests/test_reference.py` fails while a committed table's `inputs` is stale. An edit
    of `build_reference.py` itself moves every table's `generator` hash, which no test checks:
    rerun it then too.
  - `read_catalog()` reads a catalog row by the Markdown table's escape (`\|` is a pipe inside a
    cell, as `gamedata.py catalog` writes it) and stops the run on a row that starts like an
    action's but has not its seven cells. Until 2026-11-28 it split on every pipe and dropped such
    a row without a word. `test_rig.py` reads the catalog with a reader of its own by the same
    rule; its `CatalogRows` tests both.
  - The rounding helpers (`rnd`, `r1`) round half-to-even on purpose, to reproduce the original
    geometry exactly. Read [`../CLAUDE.md` §8.4](../CLAUDE.md) before changing the render code.
- **`scbot.py` is the SCBOT crew guard** ([`../prompts/CLAUDE.md`](../prompts/CLAUDE.md)):
  the script Claude Code's hooks run (`hook`), the work queue (`queue`), and `install` /
  `uninstall` / `check` / `status` / `meter` / `crew` / `close`. Standard library only.
  The hooks call an installed copy under `.claude/scbot/bin/`, so after any edit run
  `python tools/test_scbot.py` and then `python tools/scbot.py install --scope project`
  (a Claude Code settings change: the user's OK first). It must keep two properties: it
  fails open, and it only ever refuses a new tool call, never ends an agent.
  `test_scbot.py` runs entirely in temporary folders.

## Where the detail lives

- Card generator internals and layout knobs: [`../CLAUDE.md` §8](../CLAUDE.md).
- Catalog refresh and why the source changed from starbinder to the game files: [`../CLAUDE.md` §7](../CLAUDE.md).
- Actionmap correctness and the two-step check workflow: [`../CLAUDE.md` §10](../CLAUDE.md).
