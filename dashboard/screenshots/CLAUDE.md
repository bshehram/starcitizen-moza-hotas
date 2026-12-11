# `dashboard/screenshots/` — working notes for Claude

The SC Dashboard's screenshots for the two READMEs, the script that makes them and the manifest
both read. Designed in T204 (`.claude/scbot/notes/T204/DESIGN.md`, sections 6 to 8, git-ignored),
built in T205 (2026-12-03). The human page is [`README.md`](README.md).

| File | What it is |
| --- | --- |
| `shots.json` | The manifest: one entry a shot, read by `capture.py` and by `../tests/test_screenshots.py` (which never imports the script). Its fields are below. |
| `capture.py` | Makes the images: `--list`, `--find`, `--session`, `--out`, `--only`, `--install`, `--live`. Its docstring has the whole of how. Standard library and Pillow; Windows (Edge, the stand-in game). |
| `plan.screens.json` | The invented plan the shots draw beside a log, in `../plan.example.json`'s shape. Never a player's own `data/plan.json`. |
| `terminal-screen.txt` | The staged Claude panel: an invented exchange with a few ANSI colors (raw ESC bytes). No logo, banner, account line or path, and no `{` (the test reads a `{` as the stand-in's probe line). Lines of 56 columns at most: the landscape panel wraps a longer one mid-word. |
| `*.png` | The 26 images, named `<id>.png`. |

`capture.py` takes its browser from `../tests/test_page_browser.py`, so it starts Edge through `../../tools/headless.py`, which seeds the profile so the browser tries no blank-password Windows sign-in and guards the launch (unseeded test browsers locked the user's account on 2026-12-05, T345, T347), and it carries the tests' browser tripwire (`../tests/browser_gate.py`): it refuses to start Edge when `SCDASH_BROWSER_TESTS` is set to any value but empty or `1` (T350).

## The manifest

`shots.json` has `folder_budget_kb`, `slots` (each real-session slot with the kind of moment it
needs) and `shots`. Each shot:

| Field | Meaning |
| --- | --- |
| `id`, `file` | The id, and `<id>.png`. The READMEs use the file names: renaming one breaks their links (T206 writes them; `test_screenshots.TheLinks` checks them). |
| `size` | The page's size, `[1080, 1920]` or `[1920, 1080]`. A crop keeps the width and is at most that high. |
| `source` | `{"kind": "session", "slot": <slot>}` (a real session, given by `--session`; `"cut": "end"` takes the whole log, `"game": false` runs no stand-in game), or `{"kind": "sample", "file": <tests/samples file>, "until": <the log's own time, or null for all of it but the quit line>}`. |
| `plan` | `"screens"`, `{"name": "screens", "current_run": <run id>}`, or null (no plan: the feed then says "there is no plan.json yet", as it does for a player without one). |
| `expect` | `view`, and `rule` where it matters: the rules' choice read from `/api/state` before anything is taken. A shot never picks its view by hand (except the rig shots, which open the rig reference over the rules' view). |
| `terminal` | The Claude panel on, running the stand-in's `screen` mode on `terminal-screen.txt`. |
| `telemetry` | The game's stream on, played by `test_service_helpers.PlayedStream` (always staged: a `stream` step). Off, `telemetry.enabled` is false. |
| `settings` | Merged into the scene's `config.json` (`theme`, `page`); `telemetry`, `terminal` and, for the actions list, `live` are the script's. |
| `staged` | What is staged, each word said in the caption ("staged"): `stream`, `mode`, `terminal-screen`, `click`, `type`, `quick-timer`, `stop`, `sample-log`. A sample source is always `sample-log`. |
| `steps` | What the script does on the page, in order (below). |
| `crop` | null, `band` (the strip's top to the band's bottom and 8 px: T187's box), `alerts` (the alerts region and 8 px around it) or `offline` (the red banner and 8 px around it). |
| `budget_kb` | 150 for a page, 60 for a crop. The folder's total is `folder_budget_kb` (2,600). |
| `caption` | One sentence for the READMEs: what it shows, and whether it is real or staged. |

**Steps** (`capture.py`, `Shooter.step`): `stream` (`balance`, `readings`: `test_readouts.ship_msg`'s
keywords, `"power": "all"` for `POWER_ALL`), `mode` (`word`: the MODE cell's word, set through
`test_page_browser.EDIT` before the page loads; it shows once the stream sends), `rig` (opens the
rig reference on Grip front), `rig-row` (`row`: a row id, clicked open), `find` (`text`, typed;
none: Find alone), `actions` (the scene starts the actions list's real builder, `SCDASH_ACTIONS`
empty, with `live` set: it reads `Data.p4k`), `actions-list` (Find's Actions list), `quick-timer`
(`label`, `button`: the desk panel's button text), `panel` (opens the desk panel), `gear` (opens the
settings pop-up), `fitnote` (waits for the forced layout's note), `stop` (stops the service and waits
`seconds` with the banner up). A new step is code in `Shooter.step` and a word here.

**Plan times.** Every time in `plan.screens.json` is moved so that its `_cut` falls on the moment the
shot's log is cut at; the scene then moves the log and the plan to now together. So the plan's
update is an hour before the cut, and its refinery timer, started 30 minutes before, is ready 45
minutes after, in every shot. `--find` puts `_cut` on the log's first line.

**Slots** are kinds of moment, never a session: the session and the minute go on the command line
(`--session <slot>=<name or path>@<ISO time>`), and in a lead's notes. `--find` gives the minutes:
it reads a log through the board in-process with the screens plan and prints each view's spans in
the log's own times. Two things it showed (2026-12-03): the screens plan's legs run MIC-L2 (refinery),
ARC-L4 (mining), MIC-L2 again, because a run's progress only goes forward (`rules.LEG_WINDOW`) and the
mining session begins at MIC-L2; and the samples that start at New Babbage hit the plan's sell list
there, which is why the Mission shot has no plan.

## The privacy procedure (T204 design section 8)

The capturing Worker, on every image, before `--install`:

1. **The page's text.** `capture.py` saves `document.body.innerText`, every `title` and
   `aria-label`, and the terminal's rows as `<id>.txt` in `--out` and checks them against
   `tests/test_privacy.identifiers()` with its `matcher`. One hit: no image for that id, and the run
   exits 1. The `.txt` and `run.json` stay in `--out`: `--install` copies only the PNGs.
2. **The metadata.** After the re-encode (Pillow, `quantize(256, MEDIANCUT, no dither)`, `info`
   cleared, `optimize=True`) the chunks must be IHDR, PLTE, IDAT and IEND, nothing else.
3. **By eye.** Every image opened at full size and read: the strip, the feed, every contract and
   notice line, the terminal panel, the rig pages.
4. **The repo scan.** `python dashboard/data/handoff/privscan2.py <repo root> dashboard/screenshots
   dashboard/tests` with the new files in place: 0 hits.
5. `python -m unittest discover -s dashboard/tests -p "test_privacy.py"` and `-p
   "test_screenshots.py"`: pass.

A reviewer repeats 2, 4 and 5 on a frozen copy, 1 by running `capture.py --only <two ids>` into a
folder of its own and reading the `.txt`, and 3 on every committed image.

**Known blind spot:** text inside raster art is not in the page's text; the only raster art is the
rig diagrams (MOZA's, public in `cards/` already). `test_privacy.py` scans a PNG without its image
data (`scannable`, privscan2's rule), so it cannot see what pixels show: step 3 can.

## Traps

- **The game.** `capture.py` stops before every scene while `StarCitizen.exe` runs: a scene runs a
  service, a browser and (for `rig-actions-portrait`) the builder that reads `Data.p4k`. Seen on
  2026-12-03: the user started the game in the middle of a run, and the run stopped at the next
  shot. Its finished shots stay in `--out` with their `run.json`; a rerun into the same folder keeps
  them.
- **A real session's name or time in a tracked file.** `test_screenshots.NothingPersonal` catches a
  backup's name ("dd Mon yy (hh mm ss)"), a profile path and an e-mail address; it cannot catch a
  bare time, so keep the README's example times invented.
- **A log's own telemetry announcement** would send a scene to the real game's port: the script
  removes that line from every log (`without_stream`), and a staged stream announces its own port.
- **The first click on the switcher** came too soon in the first full run: its three rig shots
  failed with "the rig reference did not open" (2026-12-03), why not seen (no toast was read then).
  `rig` now waits for no `aria-busy` and the harness's settle time before it clicks, and its error
  names the view, a toast and the rig section's text; the two runs since made all three.
- **Find's word** is "target" (ten controls), not the design's "quantum", which matches one control
  and makes a thin picture.
- **The clock** in every image is the capture's own, so a recapture rewrites the file. Git keeps
  every version: recapture with `--only` the ids a change touches, the whole set only when the look
  itself changes.
- **Other crews' unfinished files in the tree** would show in the shots: a scene runs the service and
  the page from the checkout `capture.py` sits in. T234 (2026-12-04) recaptured all 26 after T221
  took the status rings and keys off the page, from `git archive HEAD` unpacked in its scratchpad
  with this folder copied in (and `SCDASH_LIVE` set), then ran `--install --out <that run>` from the
  main tree. The images then show `main`'s page and nothing uncommitted.
- **A caption that calls a staged shot real**: `test_screenshots` wants "staged" in the caption of
  every shot with something staged, and no "real session" in a sample's.
- **The fleet in the shots is the tests' fleet, on purpose** (plan T442, T5c, Dec 7). `capture.py`
  imports `../tests/test_page_browser.py` and `../tests/test_service_helpers.py`, and through them
  `../tests/scdash_testlib.py`, which sets `SCDASH_TEST_FLEET` to `../tests/fleet_fixture.json` for
  the run and every service it starts. So a scene's ship, its job and the view that job brings up
  come from that fixed test fleet (the eleven ships of 2026-11-23), not from the user's fleet in
  `../reference/ships.json`: the images do not change when the user buys or melts a ship. Nothing in
  `capture.py` sets or clears it (`../DECISIONS.md` BP-14). **Except `--find`:** it imports none of
  the test files and builds its State in its own process without the test library, so it reads the
  user's real fleet while the shots use the test fleet. Once the two fleets differ (a ship's job, a
  ship one has and the other lacks), the view times `--find` prints for a log can differ from what a
  shot of that moment shows (review T445, P2).
- **The prices in the shots are the tests' prices** (T368, Dec 8). `ShotScene` starts its instance
  through `test_service_helpers.Instance.spawn`, which sets `SCDASH_TEST_PRICES` to
  `../tests/prices_fixture.json`: every price a shot shows (Selling's rows, a Mining card's `sell`
  where no hook rewrites it, Salvage's and Cargo's lines) comes from that invented table, not from
  the PC's `data/reference/prices.json`, so a shot no longer changes when the prices are fetched
  again, and a capture run from a worktree draws the same prices as from the main checkout. Captures
  made before T368 showed this PC's real UEX prices of 2026-11-27.
- **No Crafting shot** (T434, Dec 11). The Crafting view is picked by hand only (`plan.LEG_VIEWS` has no
  `crafting`, so the rules never choose it), and its cards are the blueprints the player picked, which no
  log holds: no real session shows a Crafting card, and `../README.md` has no Crafting paragraph for an
  image to sit under. A shot of it would need a step that picks the view and some blueprints (a staged
  `click`), which `Shooter.step` does not have. Now's lines for picked blueprints are missing from
  `view-now-portrait` for the same reason, and its injury line because that session logged no injury.
- **A worktree at `main` works as the source too** (T434, Dec 11): `capture.py` run from
  `.claude/worktrees/<task>`, a branch at `main` with no page file changed, `SCDASH_LIVE` set, drew
  `main`'s page, and `--install` from there wrote the images into the worktree. Compare each new image
  with the installed one before installing: that run's `offline-banner` differed only in its time, and
  was left as it was.
