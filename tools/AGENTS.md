# `tools/`: working notes

The repo's scripts: the game-data reader and the profile's checks, the cards, SC Guide's pipeline, the trade
reader, the pages, the installer, the browser helper and the crew guard. How a person uses them is in
[`README.md`](README.md). Each tool's detail is one file in `notes/`: open the one the index names, not all.

## Rules for anyone working here

- **Python 3 for Windows, macOS and Linux.** No new `.ps1`, no Windows-only API, `pathlib` for paths, argument
  lists (never shell strings) for subprocesses; dependencies go in [`requirements.txt`](requirements.txt). The
  user wants the repo workable from a Mac. The PowerShell that exists runs where no Python can: the installer's
  `scinstall/bootstrap.ps1` and its Sandbox fixture, and the video kit's two files.
- **Run everything from the project root,** with plain `python`: the docs and commands assume it.
- **Every headless browser starts through `headless.py`** (`headless.start`, `headless.run`) and nowhere else:
  test browsers on fresh profiles locked the user's Windows account. Hand it only your own switches. If its
  guard fires (the latch `TRIPPED.json`), no browser starts again until the user says so.
  `python tools/headless.py status` only reads. `test_headless_scan.py` fails on a `--headless` anywhere else.
- **Nothing heavy while `StarCitizen.exe` runs:** no suite, no browser, no generator, no read of `Data.p4k` or
  `Game2.dcb` (the PC lost power under that load). `guide.py kb build` and `scsdk.py build` refuse by
  themselves (exit 3).
- **A tool finds the game through `gamedata.live_folder()`:** its own flag, else the variable `SCDASH_LIVE`,
  else the repo's own place. A new tool takes its path from there; a test fails on one that works it out.
- **No copy of `MOZA.xml` with an `.xml` name** anywhere under the repo, fixtures and scratch files included
  (name it `.xml.txt`): the game lists it as a profile. `gamedata.py check` reports one as `STRAY-PROFILE`.
- **Test data is invented.** No real figure of a trade site (their terms forbid copies), nothing of the user's
  record, no name, id or path of this PC in a fixture, a test or a doc. Real copies live in git-ignored caches.
- **The trade reader is polite by code.** Only the URLs of `sctrade/fetch.py`'s allowlist; never sc-trade.tools'
  token endpoints, never a token made, sent or stored, never a browser at its pages. An endpoint that answers
  400, 401 or 403 closes its source: do not change the tool to get past it.
- **`scbot.py` runs as an installed copy** (`.claude/scbot/bin/`). After an edit: `python tools/test_scbot.py`,
  then `python tools/scbot.py install --scope project`, which changes a Claude Code setting, so the user's OK
  comes first. It must fail open, and only ever refuse a new tool call, never end an agent.
- **The installer replaces or deletes nobody's file** unless its SHA-256 is one its manifest recorded, or the
  file is damaged. `scinstall/world.py` is its one door to the PC. `bootstrap.ps1` and `Install.cmd` stay
  ASCII, CRLF, PowerShell 5.1.
- **`cockpit_preset.py check` writes nothing; `pull` and `install` write,** and `install` puts files into MOZA
  Cockpit's folders (a trial, Cockpit quit first): the user's OK first.
- **SC Guide's store, `guide/data/user/`, is typed by hand,** then `python tools/guide.py build` and `check`.
  Nothing under `guide/data/app/` is edited. A fault in the store stops the build and names the field.
- **A made file is never edited by hand:** `cards/`, `dashboard/web/rig/`, `docs/`, the catalog in
  `reference/`, `dashboard/reference/crafting.json` and `blueprints.json`. Change its source and run its tool.
- **A test counts once it caught a fault you put in on purpose.**

## Index: the tool, its command, and when to open its notes

| Tool | What you run | Open, and when |
| --- | --- | --- |
| `gamedata.py` | `python tools/gamedata.py check`, `catalog`, `actions [--check]` | [notes/gamedata.md](notes/gamedata.md): before you change what `check` reports, how bound, cleared and ghost are decided, or the actions list |
| `validate_actionmaps.py` | `python tools/validate_actionmaps.py`, after a load and a quit | the same file, "`validate_actionmaps.py`: the post-load proof"; also "Where the game is: one rule for every tool" |
| `cockpit_preset.py` | `python tools/cockpit_preset.py check [--base]`, `pull`, `install` | [notes/cockpit_preset.md](notes/cockpit_preset.md): before any work on the AB6's preset; the routines are in `../cockpit/AGENTS.md` |
| `regen_cards.py` | `python tools/regen_cards.py [--dashboard-only]` | [notes/cards.md](notes/cards.md): after a binding, a status or the art changed, or when `test_rig.py` fails; the layout knobs are the root notes' §8 |
| `headless.py` | `python tools/headless.py status` | [notes/headless.md](notes/headless.md): **the safety rule, word for word.** Before you start, test or change anything that runs a browser |
| `trade.py`, `sctrade/` | `python tools/trade.py prices`, `find`, `routes`, `sell`, `margins`, `market` and three more | [notes/trade.md](notes/trade.md): the nine commands, the sources, the cache, "Politeness, enforced in `fetch.py`" and "Never, and why" (word for word), exit codes, tests. [notes/trade_commands.md](notes/trade_commands.md): when you touch `routes` with SC CargoDeck's finder, `sell`, `margins` or `market` |
| `scbot.py` | `python tools/scbot.py status`, `queue`, `check`, `install`, `meter`, `crew`, `close` | [notes/scbot.md](notes/scbot.md): before you change the guard, a hook or the queue: "The lead compacts instead of closing", "The queue's overlap rule", the labels. The setup itself is `../prompts/AGENTS.md` |
| `guide.py`, `scguide/` | `python tools/guide.py kb build`, `build`, `check`, `patch [--online]`, `status` | [notes/guide_pipeline.md](notes/guide_pipeline.md): the run of the game tables, "`guide.py build` and `check`: the compile", "The Changes files", "Patch day", "Retired at the cutover" |
| the store | `python tools/guide.py build`, then `check` | [notes/guide_store.md](notes/guide_store.md): **before you write `guide/data/user/`** (after a log check): every file's shape and the rules a write must keep, on one page |
| `scguide/kb/` | `python tools/guide.py kb build --only <table>` | [notes/guide_kb.md](notes/guide_kb.md): when you add or change a game table's extractor, or a census does not add up |
| `scguide/display*.py`, `boards.py` | (part of `build`) | [notes/guide_display.md](notes/guide_display.md): when you change what the app shows of a record, a custom block, the boards or the guilds |
| `guide/app/` and its tests | `python tools/test_guide_app.py` | [notes/guide_app.md](notes/guide_app.md): before you change the app's frame or its browser tests |
| `guide_window.py` | `python tools/guide_window.py open [--side]`, `shortcut`, `close`, `status`, `icon-link` | [notes/guide_window.md](notes/guide_window.md): the window, its profile and place, the shortcuts, the icon |
| `guide_catalog.py` | `python tools/guide_catalog.py dashboard`, `blueprints`, `scmdb`, `build` (each `--check`) | [notes/guide_catalog.md](notes/guide_catalog.md): after a patch or an edit to the tool (both tables move with its hash) |
| `pages.py`, `alone/` | `python tools/pages.py build`, `check` | [notes/pages.md](notes/pages.md): after a change to a marked part of the dashboard's page, and for "A new page", "Whose file is what", "On the web alone" |
| `install.py`, `scinstall/`, `Install.cmd` | `python tools/test_install_<part>.py`; the Sandbox runs in `install_fixture/sandbox/RUN.md` | [notes/installer.md](notes/installer.md): before any change to what a stranger meets: a question, a sentence, a copied file, "Two bases, an AB6 or an AB9" |
| `scsdk.py` | `python tools/scsdk.py check`, `status`, `update`, `build`, `clean` | `../scsdk/AGENTS.md` and `../scsdk/notes/tool.md` |

Elsewhere: the catalog's refresh and why it is read from the game's files, the root notes' §7; the cards'
internals, §8; the two-step check of the actionmaps and its state after each load, §10.

Tests sit beside their tools as `test_<tool>*.py`, each run with `python tools/<file>` or
`python -m unittest discover -s tools -p "<pattern>"`; every notes file names its own, with counts and times.

`test_notes_index.py` holds every always-loaded file to its size, every index to files that exist, and
`../reference/BINDINGS.md` to `MOZA.xml`: run it after an edit to any of them.
