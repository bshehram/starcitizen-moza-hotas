# `tools/` — regeneration and validation scripts

The scripts that rebuild the generated parts of this repo — the **reference cards** and the
**keybind action catalog** — and check the profile against the game. None is needed to *use*
the profile, only to maintain it. All are plain **Python 3**, so they run on Windows, macOS or
Linux, and all are written to be **run from the project root** (one level up), not from inside
this folder.

## Files

| File | What it does |
| --- | --- |
| `gamedata.py` | **Reads the game's own control definitions out of `Data.p4k`** (read-only, about a second). `check` pre-flights [`../MOZA.xml`](../MOZA.xml) against the installed build: unknown action names, actions in the wrong actionmap, actions given more than one binding (the game keeps only the last), and game-default joystick bindings the profile doesn't override. `catalog` regenerates the action catalog in [`../reference/`](../reference/README.md). Run both when a new SC patch ships. `actions` writes the dashboard's list of every action of the game, each marked bound to a control of the rig or not (`dashboard/data/rig/actions.json`, described in `dashboard/RIG.md`); the dashboard's service is to run it by itself when it starts (not built yet), and `--check` says whether the file is current without writing it. The archive is opened with read, write and delete sharing and read in bounded pieces (about a third of a second): while it is held, another program can still overwrite it, truncate it, rename it away, delete it or replace it with `ReplaceFileW`; renaming another file over it is the one thing refused (seen 2026-11-28, on a scratch file). |
| `validate_actionmaps.py` | **Confirms the game holds exactly what the profile declares.** Diffs [`../MOZA.xml`](../MOZA.xml) against the game's own normalized export (`…\Profiles\default\actionmaps.xml`) and flags any action the game files under a different map (`MISMATCH`), holds on a different input (`INPUT-DIFF`), still has bound although the profile no longer mentions it (`LEFTOVER`), or doesn't list at all (`NOT-IN-EXPORT`). It compares each action's joystick and gamepad bindings; keyboard and mouse changes made in the game are left out. Load the profile in-game and quit the game first so the export is current. |
| `regen_cards.py` | **Rebuilds the reference cards.** Takes the manufacturer art in [`../diagrams/`](../diagrams/README.md) plus binding tables embedded in the script, crops and recolors the diagrams, composites them with the lookup table in SVG, and rasterizes to PNG with a headless Chrome, Edge or Chromium. Writes all four files in [`../cards/`](../cards/README.md). Re-run after any binding change. The same run also writes the data and diagram images for the dashboard's rig reference section (`dashboard/web/rig/`), reading [`../MOZA.xml`](../MOZA.xml) and the action catalog for it. Everything is made and checked first; when the card tables and the profile disagree it writes nothing at all. A write that fails part way (another program holding a file for more than two seconds) can leave a mixed set: the dashboard's rig test catches it, and a rerun repairs it. The dashboard data is described in `dashboard/RIG.md`. `--dashboard-only` writes just the dashboard files, without a browser; `--sheets <folder>` and `--fingerprints` are for re-reading the button numbers on the diagrams by eye after new art. |
| `headless.py` | **The one place a headless Edge or Chrome is started**, for `regen_cards.py`, `gameplan.py shots` and the dashboard's tests. On 2026-12-05 the tests' browsers, each on a fresh profile folder, tried blank-password Windows sign-ins and locked the account; the helper seeds each profile so the browser asks nothing, builds the command line itself (headless, the GPU off), and on Windows guards every launch with the account's bad-password count (read only, never a sign-in): nothing starts unless it is 0, and a rise sets a latch that stops every launch until a person removes it. `python tools/headless.py status` prints the guard's state and starts nothing; `prove` is run only by the stage that owns the proof. Standard library only. |
| `test_headless.py` | The tests for `headless.py`. `python tools/test_headless.py` runs them; they start no real browser. |
| `test_validate_actionmaps.py` | The tests for `validate_actionmaps.py`, on invented profiles and exports in temporary folders (never the game's files). `python tools/test_validate_actionmaps.py` runs them (under a second). |
| `cockpit_preset.py` | **Keeps the MOZA AB6's "Star Citizen" force-feedback preset in the repo** ([`../cockpit/`](../cockpit/README.md)) and checks that MOZA Cockpit and the base hold the same. `check` compares the repo's copy with Cockpit's preset, Cockpit's device file for the base and, with `--base`, the base itself (read through MOZA's SDK, read-only), and writes nothing: one line per setting that differs (`PRESET-DIFF`, `DEVICE-FILE-DIFF`, `BASE-DIFF`), a count of the rest, and a line when the repo's copy is missing (`NO-REPO-FILE`), Cockpit has no such preset (`NO-PRESET`), Cockpit has another preset loaded (`NOT-LOADED`) or Cockpit will load its idle preset at its next start (`IDLE-AT-START`); each of those exits 1. Settings the base has no parameter for are counted on one line (`NOT-ON-BASE`) and change no exit code. `pull` copies Cockpit's preset into the repo, byte for byte, and refuses a file that holds anything but numbers in its settings, a name, path or id in any field, or a key given twice. `install --yes` copies the repo's copy back into Cockpit's library after a dated backup, and refuses while Cockpit runs: **a trial, not yet run on the real Cockpit.** Prints no hardware id. Standard library only. |
| `test_cockpit_preset.py` | The tests for `cockpit_preset.py`, on invented Cockpit files (`cockpit_preset_fixture/`) in temporary folders; they never touch the real Cockpit folder or the base. `python tools/test_cockpit_preset.py` runs them (about a second). |
| `test_headless_scan.py` | Checks that no tracked `.py` file but `headless.py` and the test files builds a headless command line of its own, and that `regen_cards.py` renders through the helper. `python tools/test_headless_scan.py` runs it; it starts no browser. |
| `requirements.txt` | The Python packages the scripts need: Pillow, and zstandard on Python older than 3.14. |
| `scbot.py` | **Not about the game.** The guard, work queue and installer for the way Claude sessions are organized in this repo: a lead session, a crew of sub-agents, and limits on how full their contexts get. [`../prompts/`](../prompts/README.md) has the guide. Standard library only. |
| `test_scbot.py` | The tests for `scbot.py`. `python tools/test_scbot.py` runs them, entirely in temporary folders. |
| `gameplan.py` | **Not about the bindings.** Keeps the game plan page (a local HTML file the repo does not track, `gameplan/index.html`) in step with one state file and with the dashboard's reference tables: `build` rewrites the marked blocks of the page and writes the dashboard's plan (and writes nothing at all when the page it made would fail a check), `check` changes nothing and fails on anything wrong, `refresh` brings the page up to date after a game patch (the blueprint table, the build and the check, after checking that the dashboard's tables match the installed build), `shots` takes headless screenshots. Standard library only. |
| `test_gameplan.py` | The tests for `gameplan.py`, on the invented page and data in `gameplan_fixture/`. `python tools/test_gameplan.py` runs them, entirely in temporary folders. |
| `gameplan_window.py` | **Opens the game plan page in a window of its own**: an Edge app window (Chrome when Edge is missing) on the page's own file, from a browser profile of its own (`%LOCALAPPDATA%\scdash\gameplan`, never the dashboard's), so it gets a taskbar button of its own and needs no server. `open` opens it, or brings it forward when it is already open; the window comes back where it was last closed (on a display that is still there), else centered on the main display. `shortcut --desktop` writes `SC Game Plan.lnk` (pythonw running `open`, the game plan's icon) and stamps it with the open window's taskbar id, so the pinned button and the window share one button: open the window first, then run it, then pin the shortcut. `status` says whether the window, the shortcuts and the pinned button agree. `icon-link` prints the page's icon line (`--check` says whether the page holds it). Needs the dashboard's folder beside it (it uses the dashboard's window code); standard library only. |
| `test_gameplan_window.py` | The tests for `gameplan_window.py`. `python tools/test_gameplan_window.py` runs them, in temporary folders; they start no browser and write no real shortcut. |
| `gameplan_catalog.py` | **Every crafting blueprint in the installed game, as one data table** for the game plan page: `gameplan/data/ref/blueprints.json` (git-ignored, like the rest of `gameplan/`). One entry per blueprint record in the game's own data, with the item it makes, each slot of its recipe (what it takes, how much and in which unit, what the input's quality changes), the reward pools that hold it and the contracts or event tiers that hand those pools out, plus an index per ore (what each ore is used for) and one per item name (what a "Received Blueprint" line of the game log points to). `build` writes the table, `build --check` says whether it is current without writing it, and `scmdb --from <folder>` compares the game's data with an SCMDB snapshot saved in that folder and prints the differences. `dashboard` writes the side-screen dashboard's crafting table, `dashboard/reference/crafting.json` (tracked: what each ore crafts, from the game's data alone), and `dashboard --check` says whether it is current without writing it; any edit to this script makes that check fail until the table is written again with the game closed. `blueprints` writes the dashboard's blueprint table, `dashboard/reference/blueprints.json` (tracked: one row per player blueprint, from the game's data alone), and `blueprints --check` says whether it is current; an edit to this script makes both checks fail until both tables are written again. Needs the game installed (it reads `Data.p4k`, read-only, about 20 seconds) and zstandard on Python older than 3.14. |
| `test_gameplan_catalog.py` | The tests for `gameplan_catalog.py`, on the invented records in `gameplan_catalog_fixture/`. `python -m unittest discover -s tools -p "test_gameplan_catalog.py"` runs them (about a second: 100 tests in 1.2 s on 2026-12-10). |
| `guide_app_support.py` | The helper SC Guide's app tests share: a temporary copy of the app beside data built from the invented fixture, and a headless Edge started through `headless.py` and driven over DevTools. It starts no browser while Star Citizen runs. |
| `test_guide_app.py` | The tests of SC Guide's app frame (`guide/app/`): the page's safety rules read from its files, then the frame in a headless browser at three window sizes: its routes, its states and bands, its lists, its search and its refresh. `python -B -m unittest discover -s tools -p "test_guide_app.py"` runs them (33 tests, about a minute); the browser tests skip while the game runs. |

## Running

From the project root:

```sh
python -m pip install -r tools/requirements.txt   # one-time setup
python tools/gamedata.py check                    # pre-flight MOZA.xml against the installed game build
python tools/gamedata.py catalog                # regenerate the action catalog for the installed build
python tools/gamedata.py actions                  # the dashboard's list of the game's actions, bound or not (--check: compare only)
python tools/validate_actionmaps.py               # after loading MOZA.xml in-game: does the game hold exactly these bindings?
python tools/regen_cards.py                       # rebuild the reference cards
python tools/headless.py status                   # the test-browser guard's state: count, latch, proof (starts nothing)
python tools/gameplan.py build                    # the game plan page: rewrite its blocks, write the dashboard's plan, check
python tools/gameplan.py check                    # the same checks, changing nothing
python tools/gameplan.py cards                    # the ore catalog's shells: the index, a group per way of mining, every missing card (then build)
python tools/gameplan.py refresh                  # after a patch: check the dashboard's tables' build, then the blueprint table, build, check
python tools/gameplan_catalog.py build            # every blueprint of the installed build -> gameplan/data/ref/blueprints.json
python tools/gameplan_catalog.py build --check    # exit 0 when that file is current, 1 when it would change
python tools/gameplan_catalog.py dashboard        # the dashboard's crafting table -> dashboard/reference/crafting.json
python tools/gameplan_catalog.py dashboard --check   # exit 0 when that table is current, 1 when it would change
python tools/gameplan_catalog.py blueprints       # the dashboard's blueprint table -> dashboard/reference/blueprints.json
python tools/gameplan_catalog.py blueprints --check  # exit 0 when that table is current, 1 when it would change
python tools/gameplan_window.py open             # the game plan in its own window (or bring it forward)
python tools/gameplan_window.py shortcut --desktop   # SC Game Plan.lnk with the open window's taskbar id (exit 3: open it first)
python tools/gameplan_window.py status           # the page, the profile, the next window's place, the Taskbar line
python tools/gameplan_window.py icon-link --check    # exit 0 when the page holds its icon line, 1 when not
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
- **`gameplan.py`** needs nothing beyond Python for `build` and `check`, and the dashboard's own
  `plan.py` beside it (it checks the plan with the dashboard's loader). `shots` needs Edge, Chrome
  or Chromium, run headless at below-normal priority with a profile of its own, started through
  `headless.py`; set
  `GAMEPLAN_BROWSER=<path>` to choose one.
- **`gameplan_window.py`** needs Windows for the window, the shortcut and the taskbar id, Edge or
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
- **Cards are not auto-derived from [`../MOZA.xml`](../MOZA.xml).** The function text lives in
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
  `python dashboard/reference/build_reference.py`, then `python tools/gameplan_catalog.py dashboard`.
  `gameplan.py refresh` runs neither; it only stops when the dashboard's tables are from another build.
