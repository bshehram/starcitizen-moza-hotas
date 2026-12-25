# `tools/` — regeneration and validation scripts

The scripts that rebuild the generated parts of this repo — the **reference cards** and the
**keybind action catalog** — and check the profile against the game. None is needed to *use*
the profile, only to maintain it. All are plain **Python 3**, so they run on Windows, macOS or
Linux, and all are written to be **run from the project root** (one level up), not from inside
this folder.

## Files

| File | What it does |
| --- | --- |
| `gamedata.py` | **Reads the game's own control definitions out of `Data.p4k`** (read-only, about a second). `check` pre-flights `MOZA.xml` against the installed build: unknown action names, actions in the wrong actionmap, actions given more than one binding (the game keeps only the last), and game-default joystick bindings the profile doesn't override. `catalog` regenerates the action catalog in [`../reference/`](../reference/README.md). Run both when a new SC patch ships. `actions` writes the dashboard's list of every action of the game, each marked bound to a control of the rig or not (`dashboard/data/rig/actions.json`, described in `dashboard/RIG.md`); the dashboard's service is to run it by itself when it starts (not built yet), and `--check` says whether the file is current without writing it. The archive is opened with read, write and delete sharing and read in bounded pieces (about a third of a second): while it is held, another program can still overwrite it, truncate it, rename it away, delete it or replace it with `ReplaceFileW`; renaming another file over it is the one thing refused (seen 2026-11-28, on a scratch file). |
| `validate_actionmaps.py` | **Confirms the game holds exactly what the profile declares.** Diffs `MOZA.xml` against the game's own normalized export (`…\Profiles\default\actionmaps.xml`) and flags any action the game files under a different map (`MISMATCH`), holds on a different input (`INPUT-DIFF`), still has bound although the profile no longer mentions it (`LEFTOVER`), or doesn't list at all (`NOT-IN-EXPORT`). It compares each action's joystick and gamepad bindings; keyboard and mouse changes made in the game are left out. Load the profile in-game and quit the game first so the export is current. |
| `regen_cards.py` | **Rebuilds the reference cards.** Takes the manufacturer art in [`../diagrams/`](../diagrams/README.md) plus binding tables embedded in the script, crops and recolors the diagrams, composites them with the lookup table in SVG, and rasterizes to PNG with a headless Chrome, Edge or Chromium. Writes all four files in [`../cards/`](../cards/README.md). Re-run after any binding change. The same run also writes the data and diagram images for the dashboard's rig reference section (`dashboard/web/rig/`), reading `MOZA.xml` and the action catalog for it. Everything is made and checked first; when the card tables and the profile disagree it writes nothing at all. A write that fails part way (another program holding a file for more than two seconds) can leave a mixed set: the dashboard's rig test catches it, and a rerun repairs it. The dashboard data is described in `dashboard/RIG.md`. `--dashboard-only` writes just the dashboard files, without a browser; `--sheets <folder>` and `--fingerprints` are for re-reading the button numbers on the diagrams by eye after new art. |
| `headless.py` | **The one place a headless Edge or Chrome is started**, for `regen_cards.py`, SC Guide's app tests and the dashboard's tests. On 2026-12-05 the tests' browsers, each on a fresh profile folder, tried blank-password Windows sign-ins and locked the account; the helper seeds each profile so the browser asks nothing, builds the command line itself (headless, the GPU off), and on Windows guards every launch with the account's bad-password count (read only, never a sign-in): nothing starts unless it is 0, and a rise sets a latch that stops every launch until a person removes it. `python tools/headless.py status` prints the guard's state and starts nothing; `prove` is run only by the stage that owns the proof. Standard library only. |
| `test_headless.py` | The tests for `headless.py`. `python tools/test_headless.py` runs them; they start no real browser. |
| `test_validate_actionmaps.py` | The tests for `validate_actionmaps.py`, on invented profiles and exports in temporary folders (never the game's files). `python tools/test_validate_actionmaps.py` runs them (under a second). |
| `cockpit_preset.py` | **Keeps the MOZA AB6's "Star Citizen" force-feedback preset in the repo** ([`../cockpit/`](../cockpit/README.md)) and checks that MOZA Cockpit and the base hold the same. `check` compares the repo's copy with Cockpit's preset, Cockpit's device file for the base and, with `--base`, the base itself (read through MOZA's SDK, read-only), and writes nothing: one line per setting that differs (`PRESET-DIFF`, `DEVICE-FILE-DIFF`, `BASE-DIFF`), a count of the rest, and a line when the repo's copy is missing (`NO-REPO-FILE`), Cockpit has no such preset (`NO-PRESET`), Cockpit has another preset loaded (`NOT-LOADED`) or Cockpit will load its idle preset at its next start (`IDLE-AT-START`); each of those exits 1. Settings the base has no parameter for are counted on one line (`NOT-ON-BASE`) and change no exit code. `pull` copies Cockpit's preset into the repo, byte for byte, and refuses a file that holds anything but numbers in its settings, a name, path or id in any field, or a key given twice. `install --yes` copies the repo's copy back into Cockpit's library after a dated backup, and refuses while Cockpit runs: **a trial, not yet run on the real Cockpit.** Prints no hardware id. Standard library only. |
| `test_cockpit_preset.py` | The tests for `cockpit_preset.py`, on invented Cockpit files (`cockpit_preset_fixture/`) in temporary folders; they never touch the real Cockpit folder or the base. `python tools/test_cockpit_preset.py` runs them (about a second). |
| `hud_hints.py` | **Puts the keyboard shortcut into the ship HUD's control hints**: "Activate Jump Point [Left Mouse]", where the game shows only the stick's circled button number. It adds two files to the game folder (a copy of the game's language file with 41 lines changed, and `user.cfg`), so it is run on purpose: `show` lists the changes, `install` writes them, `check` compares, `remove` takes both files out. Game closed; made anew after each game patch by `guide.py patch`. |
| `test_hud_hints.py` | The tests for `hud_hints.py`, on invented files in temporary folders. `python tools/test_hud_hints.py` runs them (under a second). |
| `scsdk.py` | **Pins Cloud Imperium Games' Star Citizen SDK** ([`../scsdk/`](../scsdk/README.md)). `check` compares the copied files, and the bridge's pins and its build, with the pin in `scsdk/sdk_manifest.json`, and writes nothing; `status` prints the pin, and with `--online` the SDK releases newer than it (one anonymous request to GitHub); `update --tag sc-X.Y.Z` takes a new release (its sum checked, what changed in the protos and `fields.toml` printed, then the copies and the pin rewritten; `--dry-run` writes nothing); `build` builds the bridge (not written yet) and refuses while the game runs. Standard library only (Python 3.11 or newer). |
| `test_scsdk.py` | The tests for `scsdk.py`, on invented files (`scsdk_fixture/`) in temporary folders; no test opens a socket. `python tools/test_scsdk.py` runs them (under a second). |
| `test_headless_scan.py` | Checks that no tracked `.py` file but `headless.py` and the test files builds a headless command line of its own, and that `regen_cards.py` renders through the helper. `python tools/test_headless_scan.py` runs it; it starts no browser. |
| `requirements.txt` | The Python packages the scripts need: Pillow, and zstandard on Python older than 3.14. |
| `scbot.py` | **Not about the game.** The guard, work queue and installer for the way Claude sessions are organized in this repo: a lead session, a crew of sub-agents, and limits on how full their contexts get. [`../prompts/`](../prompts/README.md) has the guide. Standard library only. |
| `test_scbot.py` | The tests for `scbot.py`. `python tools/test_scbot.py` runs them, entirely in temporary folders. |
| `guide.py` | **SC Guide's one command line**: `build` after a play session, `patch` after a game patch. `kb build` writes SC Guide's game tables from the installed game (`guide/data/game/`, git-ignored; the game closed), `build` compiles the app's data from those tables and the user's own store (`guide/data/user/`) and writes the dashboard's plan (`dashboard/data/plan.json`), `check` changes nothing and says what is stale or wrong, `status` reads the installed build, the tables and the store, and `patch` runs the whole patch day in order (the binding check, the action catalog, the dashboard's tables, SC Guide's tables and what changed in them, then `build` and `check`), stopping at the first step that fails (the binding check only reports). Its code is the package `scguide/`, its invented test data `scguide_fixture/`. |
| `guide_window.py` | **Opens SC Guide in a window of its own**: an Edge app window (Chrome when Edge is missing) on the app's own file (`guide/app/index.html`), from a browser profile of its own (`%LOCALAPPDATA%\scdash\guide`, never the dashboard's), so it gets a taskbar button of its own and needs no server. With `--side` it opens a second window for the side screen, from `%LOCALAPPDATA%\scdash\guide-side`, with its own place and button. `open` opens it, or brings it forward when it is already open (`--route "#/ores"` opens a view); the window comes back where it was last closed (on a display that is still there), else centered on the main display (the side screen's maximized on the side display). `shortcut --desktop` writes `SC Guide.lnk` (with `--side`, `SC Guide (side screen).lnk`: pythonw running `open`, SC Guide's compass icon) and stamps it with the open window's taskbar id, so the pinned button and the window share one button: open the window first, then run it, then pin the shortcut. `status` says whether the window, the shortcuts and the pinned button agree. `icon-link` prints the app's icon line (`--check` says whether the page holds it). Needs the dashboard's folder beside it (it uses the dashboard's window code); standard library only. |
| `test_guide_window.py` | The tests for `guide_window.py`. `python tools/test_guide_window.py` runs them, in temporary folders; they start no browser and write no real shortcut. |
| `guide_catalog.py` | **The dashboard's crafting and blueprint tables, from the installed game.** `dashboard` writes the side-screen dashboard's crafting table, `dashboard/reference/crafting.json` (tracked: what each ore crafts, from the game's data alone), and `dashboard --check` says whether it is current without writing it; any edit to this script makes that check fail until the table is written again with the game closed. `blueprints` writes the dashboard's blueprint table, `dashboard/reference/blueprints.json` (tracked: one row per player blueprint, from the game's data alone), and `blueprints --check` says whether it is current; an edit to this script makes both checks fail until both tables are written again. Both are made by its catalog of every crafting blueprint in the game's own data: the item each makes, each slot of its recipe (what it takes, how much and in which unit, what the input's quality changes), the reward pools that hold it and the contracts or event tiers that hand those pools out. `scmdb --from <folder>` compares the game's data with an SCMDB snapshot saved in that folder and prints the differences, and `build --out <file>` writes the whole catalog to a file, for research. Needs the game installed (it reads `Data.p4k`, read-only, about 20 seconds) and zstandard on Python older than 3.14. |
| `test_guide_catalog.py` | The tests for `guide_catalog.py`, on the invented records in `guide_catalog_fixture/`. `python -m unittest discover -s tools -p "test_guide_catalog.py"` runs them (about a second: 100 tests in 1.2 s on 2026-12-10). |
| `guide_app_support.py` | The helper SC Guide's app tests share: a temporary copy of the app beside data built from the invented fixture, and a headless Edge started through `headless.py` and driven over DevTools. It starts no browser while Star Citizen runs. |
| `test_guide_app.py` | The tests of SC Guide's app frame (`guide/app/`): the page's safety rules read from its files, then the frame in a headless browser at three window sizes: its routes, its states and bands, its lists, its search and its refresh. `python -B -m unittest discover -s tools -p "test_guide_app.py"` runs them (33 tests, about a minute); the browser tests skip while the game runs. |
| `guide_test_support.py` | The helper the tests of SC Guide's game tables share: each table's tests read only that table's own part of the invented fixture, and expected values frozen at the cutover of December 15, 2026 are read from the fixture folder's top level. |
| `test_guide_*.py` | The other tests of SC Guide, one file per part: the game tables (`test_guide_kb*.py`), the compile, the display, the change reports, the store, patch day and the app's views. `python -B -m unittest discover -s tools -p "test_guide*.py"` runs them all, on invented data in temporary folders; the browser tests skip while the game runs. |
| `trade.py`, `sctrade/` | **Trade prices and routes from open community data**: `prices` at a place, `find` the best buyers or sellers of a commodity, `routes` for a ship (SC CargoDeck's own route ranking first, asked once from its open route finder and checked row by row against the other sources, then the tool's own one-leg routes and two-leg circuits, by profit an hour), `list`, `status` and `refresh`. It reads sc-trade.tools' open player reports, UEX's open API and SC CargoDeck's open player reports over plain HTTP (no browser, and never the site's licensed route and price tools), keeps them in a git-ignored cache (`guide/data/ref/trade/`), and labels every figure with its source and age; what it cannot know prints as `?`. Prices are players' reports, not live stock. Standard library only. Its tests, `test_trade_core.py`, `test_trade_routes.py`, `test_trade_fetch.py` and `test_trade_cd.py`, run on invented data (`trade_fixture/`) and open no socket: `python -B -m unittest discover -s tools -p "test_trade*.py"`. |

## Running

From the project root:

```sh
python -m pip install -r tools/requirements.txt   # one-time setup
python tools/gamedata.py check                    # pre-flight MOZA.xml against the installed game build
python tools/gamedata.py catalog                # regenerate the action catalog for the installed build
python tools/gamedata.py actions                  # the dashboard's list of the game's actions, bound or not (--check: compare only)
python tools/validate_actionmaps.py               # after loading MOZA.xml in-game: does the game hold exactly these bindings?
python tools/regen_cards.py                       # rebuild the reference cards
python tools/hud_hints.py show                    # the ship HUD hints that get their key (install, check, remove)
python tools/headless.py status                   # the test-browser guard's state: count, latch, proof (starts nothing)
python tools/guide.py build                       # SC Guide: compile the app's data and the dashboard's plan, then check
python tools/guide.py check                       # the same checks, changing nothing: what is stale or wrong
python tools/guide.py status                      # the installed build, SC Guide's tables and store, what is stale
python tools/guide.py patch                       # after a game patch, game closed: every table in order, then build and check
python tools/guide_catalog.py dashboard           # the dashboard's crafting table -> dashboard/reference/crafting.json
python tools/guide_catalog.py dashboard --check   # exit 0 when that table is current, 1 when it would change
python tools/guide_catalog.py blueprints          # the dashboard's blueprint table -> dashboard/reference/blueprints.json
python tools/guide_catalog.py blueprints --check   # exit 0 when that table is current, 1 when it would change
python tools/guide_window.py open                 # SC Guide in its own window (or bring it forward; --side: the side screen's)
python tools/guide_window.py shortcut --desktop   # SC Guide.lnk with the open window's taskbar id (exit 3: open it first)
python tools/guide_window.py status               # the page, the profile, the next window's place, the Taskbar line
python tools/guide_window.py icon-link --check    # exit 0 when the page holds its icon line, 1 when not
python tools/trade.py prices "everus harbor"    # trade prices at a place, each with source and age (also find, routes, list, status, refresh)
python -B -m unittest discover -s tools -p "test_guide_app.py"   # SC Guide's app frame (headless Edge; skips while the game runs)
```

(On a Mac, use `python3` if `python` isn't on your path.)

`gamedata.py check` and `validate_actionmaps.py` answer different questions. The first works
before you ever start the game and knows about **every** action in the build; the second is the
proof that the running game really kept each binding.

## Requirements

- **`gamedata.py`** needs a zstd decoder: Python 3.14+ has one built in, older Pythons get
  `zstandard` from `requirements.txt`. It needs no internet, but it does need the game: it reads
  `Data.p4k` from the install this repo sits in. Pass `--p4k <path>` for another one (e.g. PTU),
  or when running from a clone outside the game folder.
- **`guide.py`** needs nothing beyond Python for `build` and `check`. `kb build` and `patch` need
  the game installed and closed (they read `Data.p4k`; both refuse while Star Citizen runs), and
  zstandard on Python older than 3.14, as `gamedata.py` does.
- **`guide_window.py`** needs Windows for the window, the shortcut and the taskbar id, Edge or
  Chrome, and the dashboard's folder (`dashboard/scdash/`) beside `tools/`. It starts the browser
  only after preparing the profile so that the browser tries no Windows sign-in, and starts nothing
  when that does not hold.
- **`validate_actionmaps.py`** needs nothing beyond Python — it reads two local XML files. Load
  `MOZA.xml` in-game first so the game's export reflects it; pass `--profile <path>` to point at
  a different export.
- **`regen_cards.py`** needs **Pillow** and **Chrome, Edge or Chromium** (found automatically on
  Windows, macOS and Linux; set `CARD_BROWSER=<path>` to choose one). The browser runs headless,
  started through `headless.py`,
  to rasterize SVG → PNG at 2×, ≈330 DPI. This is the one tool that works without the game, so
  cards can be rebuilt from a clone on any machine.

## Gotchas

- **Game-default joystick bindings stay live under a custom profile.** The game's stock layout
  binds a number of actions to "joystick button N", and those land on joystick 1 (`js1`) unless
  the profile rebinds or clears that action. `gamedata.py check` lists them as `GHOST`; the ones
  that share a button with something the profile binds fire **both** actions. Clear an unwanted
  one with `<rebind input="js1_ "/>`.
- **One binding per action and device type.** The game keeps a single joystick input for each
  action, and a single gamepad input beside it. If the profile gives an action two `<rebind>` lines
  of one device, the last one wins and the other is lost without any error. `gamedata.py check`
  reports this as `MULTI-BIND`, naming the device; a joystick rebind and a gamepad rebind on one
  action are not one. When the profile has gamepad rebinds (`gp1_...`), `check` also lists them
  after its `GHOST` lists: each with the action's mode and the stock controller input it replaces,
  and, under it, any on-foot action that already uses the same controller input (`shares on foot:`,
  information only). A gamepad input with a part no stock controller binding of the game uses (a
  typing mistake the game would drop) is a `PAD-INPUT` error. A `<rebind>` whose input does not
  start with a known device prefix (`js1_`, `gp1_`, `kb1_` or `mo1_`, any number, in lower case) is
  a `BAD-PREFIX` error, one line each with the actionmap, the action and the input as written: an
  upper-case or mistyped prefix (`GP1_y`, `gp_y`, `jsl_x`), an empty input, or a `<rebind>` with no
  `input` at all. Such a rebind fills no slot the tools read, so it would otherwise pass unseen.
- **One profile file in the whole folder tree.** The game lists control-profile `.xml` files it
  finds in subfolders of the mappings folder as well, so a backup copy of `MOZA.xml` anywhere
  below it appears in the game's profile menu as a second "MOZA (1)". `gamedata.py check` reports
  such a copy as `STRAY-PROFILE`. Keep backups outside the folder, or give them another extension.
- **Loading a profile is an overlay.** An action the file doesn't mention keeps whatever binding
  the game already had, including one from an earlier version of the profile. After removing a
  binding from `MOZA.xml`, `validate_actionmaps.py` shows the old one as `LEFTOVER` until it is
  cleared in the game's Keybindings menu. The overlay reaches a binding's activation mode too: a
  `<rebind>` written without one does not remove a mode the game already holds. Seen once, on
  December 8, 2026: a clear went in with the old hold's `delayed_press` still on it. A clear has
  no input to press, so `validate_actionmaps.py` counts it as the clear and lists it apart.
  A clear can also leave the slot empty (seen December 15, 2026: a controller clear, with the
  action still listed for its joystick input): where the action has no stock input on that
  device that is stock, so the validator counts it as the clear too and lists it apart; whether
  the action has one, `gamedata.py check` knows.
- **Cards are not auto-derived from `MOZA.xml`.** The function text lives in
  hand-maintained tables inside `regen_cards.py`, so when I change a binding I edit the matching
  row there too. The XML is the source of truth; the card tables are a view of it.
- **Card fonts depend on the machine.** The cards ask for Segoe UI, then Arial. Rendered on a Mac
  they use Arial, which runs slightly wider, so check the PNG for clipped table text.
- **The game spells one attribute three ways.** Its file writes an action's activation mode as
  `activationMode`, `ActivationMode` or `activationmode`; `gamedata.py` reads all three. Catalogs
  made before 2026-11-28 left the *Activation* cell blank on the 22 actions with the rarer
  spellings, most of them salvage controls.
- **After a catalog refresh**, the SC version may change; update the version stamp where the
  repo records it.
- **After a game patch, the dashboard's game tables come first**, with the game closed:
  `python dashboard/reference/build_reference.py`, then `python tools/guide_catalog.py dashboard` and
  `blueprints`. `python tools/guide.py patch` runs them, and SC Guide's own tables after them, in order,
  and stops at the first step that fails.
