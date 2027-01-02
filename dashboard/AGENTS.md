# `dashboard/` — working notes for Claude

The side-screen dashboard: a local service (`scdash.py`, package `scdash/`) that follows `Game.log` and the
game's telemetry stream, and a page (`web/`) for the side monitor. Every planned stage is built and on
`main`. This file is the rules and an index; the detail is in `notes/`, read only when needed.
The human page is [`README.md`](README.md).

```sh
python dashboard/scdash.py status                        # what is running: read it before a stop
python dashboard/scdash.py stop                          # then `start`: after a commit that changes the service
python dashboard/tests/run_parallel.py -p "test_cli.py"  # the test files a small change touches
python dashboard/tests/run_parallel.py                   # the whole suite: before a stage or fix round goes on main
```

## Rules

- **Portrait first.** The user runs the page full screen on the side monitor, 1080x1920 at 100 %: design, measure and capture every change to what the page shows there first, terminal band on and off, and look at the captures. Landscape is kept working (DECISIONS PG-9). Never ask for the monitor to be rotated.
- **The repo is public.** The user's handle, Windows user and PC names, account, player and session ids, server addresses and other players' names go in no tracked file, test samples included (`tests/test_privacy.py`). Play data is written only under `data/` (git-ignored).
- **Read-only toward the game.** Nothing under `LIVE\` outside this folder is written, moved, renamed or locked, and `Game.log` is never held open between polls.
- **Other players' names are hidden before anything reaches the page or a saved file,** and the hiding fails closed (`scdash/law.py`; limits: `notes/known-limits.md`).
- **Python never reads the game's telemetry passphrase and never speaks the stream's protocol:** only CIG's bridge does (DECISIONS TM-30).
- **Every headless browser starts through `../tools/headless.py`** (`Edge` in `tests/test_page_browser.py` does), never a command line of your own: unprepared test browsers locked the user's Windows account. A test class that starts `Edge` carries `@browser_gate.real_browser`. On `GuardTripped`, `GuardUnavailable` or a latch file: stop all browser work and report; nobody removes the latch but on the user's word (`../prompts/notes/CREW-BUILD.md`, "Browser tests and the guard").
- **Say so when browser tests did not run:** any value of `SCDASH_BROWSER_TESTS` but empty or `1` switches them off.
- **Nothing heavy while the game runs:** no suite, browser, `Data.p4k` read or reference generator (the PC lost power under that load).
- **A test never touches port 47826, `data/` or the real Task Scheduler:** it passes a temporary folder, a free port and a log of its own.
- **The live service runs the code on disk.** After a commit that changes the service: `status`, `stop`, `start`, without asking, then tell the user what was running (a stop ends the panel's Claude conversation). A change under `web/` alone needs no restart. Unreviewed service code never runs live.
- **`install` and `uninstall` change a Windows setting** (the logon task): only with the user's OK.
- **The server is security code.** Every `route()` and `stream()` names its guard, the token is never accepted in a URL, the page has no inline script or style, nothing is written through a link, and data files are written through a temporary file (`notes/service.md`). Plan a change there as properties to hold, and have it reviewed.
- **The service words, the page draws.** `scdash/views.py` makes one ready-to-draw model per view; the message and the endpoints are in [`STATE.md`](STATE.md), changed in the same commit as the code.
- **The page may not have:** text under 18 px; type scaled with the window; a live view that scrolls by design (a view drops its least important blocks and says how many rows it cut; its main words are never cut); a color from outside the stylesheet's tokens; red, amber or green without a shape and a word; sound, motion while idle, or the focus; a guess where a value is unknown (it shows "?"). Before a design: `notes/page-layout-rules.md`.
- **Built is not seen.** "Built and tested" says nothing about the side monitor or a flown session. What only the user can check, and what was seen, is in `notes/open-checks.md`: keep it true.
- **Generated files are never edited by hand:** `web/rig/` (`../tools/regen_cards.py`) and `reference/*.json` (`reference/build_reference.py`, `../tools/guide_catalog.py`); the `*.hand.json` files are the hand-kept inputs.
- **A setting** has bounds on both sides (`config.BOUNDS`) and its default in `config.example.json`.
- **Decisions** go in [`DECISIONS.md`](DECISIONS.md) (its §13: the questions open for the user), not here. **Keep this file short:** current truth, one line a rule. Detail goes in the `notes/` file of its topic, and a new file gets a row below.
- **The terminal and the window's key** are held by security tests, one for each rule: read their four files below whole first. Nothing typed or shown reaches a log line or an exception.
- **The service ends no process** and opens no process handle outside `winutil` (`NothingEndsAProcess` in `test_service.py`): write no kill, signal or `OpenProcess`.
- **Nothing in Python connects to the game or takes its passphrase:** the bridge is the one way in, `telemetry_auth.py` the one reader of `attributes.xml` (`test_telemetry_static.py`).
- **`config.DEFAULTS` is deliberate:** `rig_input`, `record`, `frames`, `stats`, `terminal` off and `window.with_game` "off", or every test instance would touch the real PC. A bad block reads as off.
- **What reaches outside has a tests' fence** (`SCDASH_TEST_NO_GAME`, `SCDASH_SCHTASKS`): no test reads a device, the bridge, `ffb/data/`, the trade reader or the real scheduler. A new one gets the same.
- **Other tools keep their rules:** force feedback changes only through `python ffb/scffb.py set` (never import `scffb`); trade runs `tools/trade.py` as a child, on a press only, and the balance stays on this PC (`--local-budget`).
- **One opener** (`window.open_window`), never `--kiosk`. The service closes only a window it opened, except at the RSI Launcher's exit (the user's rule).
- **The rig reader only reads,** and finds the devices by ids, never by name or order.
- **The recorder's writer drops a field it does not take:** add its shape in `recorder.py` first; no path or name in a line.
- **A settings write refuses, never repairs,** one key a write. `theme.py`'s vectors are exact: do not tidy it.
- **Test samples:** real log lines through `tests/sanitize.py`, then read every line before a commit (the repo is public).

## Index

A name quoted in a comment or a doc ("The fit", "Stage S4-A") is a heading or a bold paragraph lead of the old long file: where no row names it, `grep -rn "The fit" dashboard/notes/`. Read a big file in parts (`grep -n`, `sed -n`).

| Open | When | Holds (old headings) |
| --- | --- | --- |
| `notes/files.md` | you need the file that holds a thing | one line a file, and where its long row is |
| `notes/modules-service.md` | you change a module and need its functions, rules and tests: also `notes/modules-stream-rig-recorder.md`, `notes/modules-page-log-reference.md`, `notes/modules-logic.md` | "Module map" |
| `notes/modules-tests-1.md` | a test fails, or you add one: which test file covers what (grep both halves: `notes/modules-tests-2.md`) | "Module map", its `tests/` row |
| `notes/running.md` | before you run tests, a browser, a replay or a service command | "Running", "telemetry-facts", "The tripwire", "The parallel runner" |
| `notes/open-checks.md` | before you ask the user to check a thing, or call one seen | "What is still open", "Only the user can check", "Settled by stage 5" |
| `notes/known-limits.md` | before you fix an odd behavior (it may be a known limit or the user's choice not to show a reading), and what waits on evidence from play | "Known limits and open points", "Star Citizen 5.0", "Waiting on evidence from play" |
| `notes/build-stages.md` | a comment names a stage ("4b-C", "FW3"); where the build stood on Dec 20 | "Where it stands", "The build's stage names" |
| `notes/reference-data.md` | after a game patch; before you read or rebuild a table in `reference/` | "Reference data: what a reader must know", "After a game patch" |
| `notes/log-reader.md` | you change how `Game.log` is read, or call the reader | "Interfaces from stage 1" |
| `notes/service.md` | you change the service's life cycle, its data files, the server or its guard | "Stage 2: the service, the server, the page", "The request guard", "Liveness follows the main loop" |
| `notes/service-board.md` | you change the board's wiring, the user block or a changing route | "Stage 3 in the service", "The changing routes", "`start` returns before the first read is done" |
| `notes/no-plan.md` | you change the picks, the catalog, best spots or mining modules | "The dashboard without a game plan", "The picks", "The catalog" |
| `notes/page-layout-rules.md` | before you design or change what a view shows | "The layout rules a design works inside", "The keys beside the controls", "The hands block" |
| `notes/page-drawing.md` | you change how the page draws, arranges or fits a view | "The page (stage 3", "The arrangements", "The fit", "Dismissed boxes" |
| `notes/page-views.md` | you change Contracts, Combat, Cargo or Idle on the page | "The Contracts view, the contract tracker", "Combat's records", "Cargo with trade" |
| `notes/page-picks.md` | you change the ore table, the place chooser, the switcher or the desk panel | "The dashboard without a game plan on the page", "The switcher and the desk panel" |
| `notes/page-ship-band.md` | you change the ship band or the balance cell | "The ship band and the balance", "When the VTOL row is drawn" |
| `notes/page-rig-reference.md` | you change the rig reference section (its data: [`RIG.md`](RIG.md)) | "The rig reference" |
| `notes/page-5.0-fields.md` | you change a reading 5.0's stream added, or the Ship, Me and Game pages | "5.0's fields on the page", "The status pages", "The free space of the live views" |
| `notes/page-daylight-guild.md` | you change the daylight clock, the Daylight section or the guild jobs | "The daylight clock on the page", "The Daylight section", "The guild jobs on the page", "The pages that stand alone" |
| `notes/page-measured.md` | you need what was measured of the page or the band | "Measured (the page, 2026-11-28)", "Measured (the ship band, stage M3", "Open points (2026-11-28" |
| `screenshots/AGENTS.md` | before you make the READMEs' screenshots again | |
| `notes/window-open.md` | `open`, where the window lands | "Stage 4: the window", "One way to open the window" |
| `notes/window-with-game.md` | it opens, closes or is minimized with the game | "The window with the game", "The window during the game" |
| `notes/window-launcher.md` | the RSI Launcher's exit or its window | "Closing with the RSI Launcher", "Closing the RSI Launcher's window" |
| `notes/window-shortcut-tests.md` | `test_open.py` fails; the shortcut, a tab | "The taskbar identity", "A browser tab instead of the window" |
| `notes/logon-task.md` | `install`, `task.py`, no start at sign-in | "Stage 4: the logon task" |
| `notes/terminal-program.md` | **before you touch** `terminal.py`, winutil's terminal block, the terminal's routes | "Stage 4b-A", "Stage 4b-B" |
| `notes/window-key.md` | **before you touch** `windowkey.py`, `check_guard`, a ticket | "Stage 4b-C: the window's key" |
| `notes/terminal-page.md` | **before you touch** the terminal in `app.js` | "Stage 4b-D" |
| `notes/terminal-switch.md` | **before you touch** `terminal.enabled` or its pop-up part | "Stage S4-A", "Stage S4-B" |
| `notes/telemetry.md` | the stream, the bridge, a new reading | "Stage 6 in the service", "How the stream reaches the page", "The frames", "The bridge in the service", "The whole frame in the model" |
| `notes/telemetry-service.md` | the gate, `status`'s `telemetry` | "The service's side" |
| `notes/rig-inputs.md` | `riginput.py`, the operator mode | "The rig's inputs" |
| `notes/recorder.md` | a recording's file, a new line or field | "The session recorder (stage R1" |
| `notes/recorder-rig.md` | what the rig reader records | "The recording (stage R2" |
| `notes/recorder-service.md` | the service's emits, the closing glance | "The session recorder in the service", "The closing state on the page" |
| `notes/recorder-reader.md` | `scdash.py record`, `last` | "The session recorder's reader", "The closing state's reader" |
| `notes/recorder-checks.md` | a check's verdict, a new K check | "The checks K1 to K7" |
| `notes/frame-capture.md` | `frames.py`, `scdash.py frames` | "The frame capture" |
| `notes/stats-panel.md` | the stats panel, its pop-up rows | "The stats panel" |
| `notes/ffb-page.md` | `scdash/ffb.py`, `/api/ffb`, its window | "Force feedback" |
| `notes/trade-desk.md` | `tradedesk.py`, the desk, the view Trade | "The trade desk" |
| `notes/look-colors.md` | `theme.py`, a color, the light look | "The base color", "The light look" |
| `notes/actions-and-keys.md` | `actions.json`, `keys.py`, the hands block | "The actions list's start-up step", "The keys and the hands block" |
| `notes/frame-and-settings.md` | Layout, the pop-up, `/api/settings` | "The frame (2026-11-29", "The settings pop-up" |
| `notes/log-findings.md` | a new log line shape, a test sample | "What the logs showed", "Line shapes not yet seen", "Making test samples" |
