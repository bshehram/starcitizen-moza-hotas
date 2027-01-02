# Where the build stands, what exists, and the build's stage names

Moved word for word from this folder's old long notes file: lines 2 to 301, as it stood at commit `dce95bd`
(2027-01-01). A section this text calls "above" or "below" and that is not in this file: the index in the
folder's short notes file names its file, or
`grep -rn "<its name>" dashboard/notes/`. Keep it true: correct the part a new fact touches.

In this file: Where it stands (2026-12-20) · Where the rest is · The build's stage names · The first build · The base color · The game's actions list · Settings · The mode indicator, the launcher, the rig reader · The session recorder · The dashboard without a game plan · The type scale · Every activity · Everything 5.0's telemetry offers · Beside phases 3 and 4.

**Where it stands (2026-12-20).** Every stage of the dashboard's plans is built and on `main`, but
the base color's stage B, which the settings pop-up overtook (*The build's stage names* below). The whole suite (`python dashboard/tests/run_parallel.py`,
*Running*) ran on 2026-12-20 over everything of Dec 19 (ce98784): 6,628 tests, three stale ones failed and were set right (f262131, b0cb0f3);
on b0cb0f3 every test that is no page test, and the pages it touched, pass (5,683). It ran again on Dec 23 with the daylight clock: 6,771 tests, two failed for one
missing test switch, set right (05e6624). Built and tested, not
yet seen in a session: the first wave of plan T1049 (next list), the Crafting view, the blueprint table,
Now's two lines, Idle's fleet block, and four page parts of Dec 9 (*Only the user can check*). Open
tasks, each with its brief and notes: `python tools/scbot.py queue list`. Keep this block true by
correcting the part a new fact touches; `git log` has the order things happened in.

- **Still owed from stage 5:** as chances come, the contract and law lines not yet seen in the user's
  logs (a hauling contract, a salvage contract, a bounty, a contract allowed to fail; *Only the user
  can check*).
- **Star Citizen 5.0 is LIVE since 2026-12-18** (build 5.0.205.33738; the hotfix 5.0.205.51942 since
  2026-12-23 changed nothing in the tables but their build stamps): the tables, the actions list and
  the rig data are 5.0's. What is still open is in *Known limits and open points*, under "Star Citizen 5.0".
- **Everything 5.0's telemetry offers goes on the dashboard** (the user, Dec 19: "i want you to add
  everything the 5.0 telemetry now offers"; plan T1049, `.claude/scbot/notes/T1049/PLAN.md`, git-ignored,
  after plan T1009's "5.0's fields on the page"). Its first wave is live since 9:16 AM that day: every
  field the game fills is in the model but the four private ones ("The whole frame in the model"), the
  band has the DOORS and G-SAFE rows, and ten readings raise alerts. The Ship, Me and Game pages are live since 11:40 AM ("The status pages"); and the readings in the free lower part of
  seven views since that afternoon ("The free space of the live views"). The wave ran through one session, 10:24 to 11:28 AM
  that day, with no fault: one alert came, thirst at 11:12, and it was right [seen, the recording]. No reading
  has been compared with the cockpit.
- **The game's telemetry stream comes through CIG's own SDK alone** since 2026-12-19 (plan T1009 stage
  S7): the bridge `../scsdk/bin/scbridge.exe` reads it, and nothing in Python speaks its protocol or reads
  the game's passphrase. The way from the game to the page, step by step, is in one place: "How the stream
  reaches the page" ("Stage 6 in the service"). Why, and the way back: [`DECISIONS.md`](../DECISIONS.md) TM-30.

**Where the rest is.** What was decided while the dashboard was built, and why, is in
[`DECISIONS.md`](../DECISIONS.md), whose §13 is the list of the dashboard's questions still open for
the user (none since 2026-12-02, when the user answered the last five).
The plans the dashboard was built from (`BUILD-HISTORY.md`, `UPDATES.md`, `SURVEY.md`) and the
designs and captures of its features (`design/`) left the tree on 2026-12-11. They are in the
repo's history at the tag `dashboard-build-plans`: `git show
dashboard-build-plans:dashboard/UPDATES.md` prints one.
How a crew build is run, and its traps, is in
[`../prompts/AGENTS.md`](../../prompts/AGENTS.md#how-a-crew-build-is-run). What is still open (checks
only the user can make, known limits) is in [What is still open](open-checks.md#what-is-still-open) below.

What exists, each with its section below:

- **Stage 1** reads `Game.log` into events, a state and a printed timeline. **Stage 2** is the
  background service and its local web server. **Stage 3** is the logic behind `board.build` (the
  view rules, alerts, timers, the plan, one model per view), wired into the service ("Stage 3 in
  the service"; the message and the endpoints are in [`STATE.md`](../STATE.md)), and the page that
  draws every view in both orientations, the alerts, the hand pick, quick timers, the scan readings
  on Mining and Salvage, and the rig reference, whose Find has the rig's controls and the game's
  actions ("The page (stage 3)"). The actions list is built by the service at its start ("The
  actions list's start-up step").
- **Stage 4:** `open` and the shortcut show the page in Edge's app mode, shaped by the Layout
  setting on the main screen and full screen on a side display; the service can open the window
  when the game starts and close the one it opened (`window.with_game`, off by default) and, since
  stage L1, when the RSI Launcher exits (`window.close_with_launcher`, off by default; since T452 the
  dashboard's window whoever opened it, found by its profile folder, as the launcher's last process
  ends) ("Stage 4:
  the window"). The logon task (`install`, `uninstall`, `start` through it) was registered on this
  PC at 8:08 PM on 2026-11-28, and the live service runs through it ("Stage 4: the logon task").
- **Stage 4b, the Claude terminal:** the program in a pseudo-console and a job (4b-A), its service
  side (4b-B), the window's key, so only the dashboard's own window reaches it (4b-C), and the
  panel (4b-D, xterm.js 6.0.0 vendored). Its switch is `terminal.enabled`, off by default, read
  while the service runs ("Stage S4-A") and set from the settings pop-up's Claude terminal Off / On
  ("Stage S4-B"); its session carries `SCBOT_SESSION_KIND=dashboard`, so the SCBOT guard labels it
  DASH (DASH-N until `fa8c3d9`, Dec 9).
- **Stage 6:** the service reads the game's telemetry stream through CIG's bridge, once this run of the
  game announced it in its log or the game's files say Game Telemetry is on ("Stage 6 in the
  service"), and the page draws it as the ship band and the
  balance in the strip (6b-C; 6b-D added Lights, LAMP and QT fuel).
- **Settings:** the base color, the light look (S1), the frame and its forced layout (S2), the
  gear and its pop-up (S3) and the terminal's switch (S4) ("The base color", "The light look", "The
  frame", "The settings pop-up").
- **The session recorder** (T220's design, its four stages built 2026-12-04): the writer
  `scdash/recorder.py` with its switch `record.enabled` (stage R1, "The session recorder"), the
  rig reader's part, every press and release with a sink (stage R2, "The rig's inputs", "The
  recording"), the service's part, which opens a recording when the game starts and closes it
  about 5.5 minutes after it exits (stage R3, "The session recorder in the service"), and the
  reader `scdash.py record` with the retired flight checklist's 54 items as checks (stage R4, "The
  session recorder's reader"). The switch is off in the code and in `config.example.json`, so only
  a `config.json` that turns it on records. It has recorded the user's sessions with the game since
  2026-12-04 [seen: root `../AGENTS.md` §2.3 counts presses from those recordings].
- **The dashboard without a game plan** (plan T277, stages P1 to P6, 2026-12-05 to 12-07; the user
  asked on 2026-12-04 that the dashboard not be "beholden to our game plan"): the user's picks, up to
  six ores, each with an optional lowest quality, and a place picked by hand, kept in the user block
  and changed through three routes; the catalog of every ore and mining spot (`GET /api/catalog`); the
  place suggestion ("Last seen"); two view rules that bring up Selling and Refinery with no plan run
  current; the crafting table (`reference/crafting.json`, written by `tools/guide_catalog.py`);
  what every view says with no plan; and on the page the ore table, the place chooser, the desk
  panel's "Picked", the picked-ore cards on Mining (full and half) and the other views' new blocks
  ("The dashboard without a game plan" below, and its part of "The page"). Built and tested; not yet
  seen on the side monitor.
- **The stats panel** (plan T658, Dec 12; `.claude/scbot/notes/T658/PLAN.md`, git-ignored): the
  service samples the PC's load, temperatures, power and memory with the game's frame rate and
  settings once a second while a page is open (`scdash/sysstats.py`, stages S1, S2 and S5), and the
  page splits the bottom row into the Events feed and the panel (stage S3). Its switch is
  `stats.enabled`, off by default, set from the pop-up's System stats Off / On ("The stats panel"
  below). Built and tested; not yet seen on the side monitor.
- **Force feedback** (plan T693, Dec 13; `.claude/scbot/notes/T693/PLAN.md`, git-ignored): the service reads the
  force feedback service's files into `service.ffb` and runs that service's own `set` for a change (stage B3b-1),
  and the page draws an FFB row under LAMP in the ship band, a Force feedback part first in the settings pop-up
  and a window of its own for the strengths and the effects (stage B3b-2) ("Force feedback" below). Built and
  tested; not yet seen on the side monitor.
- **The trade desk** (plan T943, Dec 17; `.claude/scbot/notes/T943/PLAN.md`, git-ignored): on a press on Cargo
  the service runs the trade reader, `tools/trade.py`, as a child, keeps its trimmed answer in
  `data/trade/desk.json` and a pinned row in the user block (stage TD2, the service's half: "The trade desk"
  below); the views (TD3) and the page (TD4, after the design) are their own stages. `trade.enabled`, on by
  default since Dec 17 (the user's choice; a bad value means off). TD2 built and tested with a stand-in for the reader. Since the evening of Dec 17, plan T964 (`.claude/scbot/notes/T964/PLAN.md`, git-ignored): the desk's
  "To sell" block, what the log says was bought at a kiosk and not sold (`scdash/hold.py`) and where it sells
  (`trade.py sell`), asked on the same press, on foot too; "Not carrying" (`POST /api/trade/gone`). Built,
  reviewed (T977) and tested; not yet seen on the side monitor.

A plain browser tab at `http://127.0.0.1:<port>/` is a full client but for the terminal ("A
browser tab instead of the window"). The human-facing page is [`README.md`](../README.md), with the
set-up list for a fresh Windows install.

Four rules that hold for everything in this folder:

- **Portrait on the side monitor comes first** ([`DECISIONS.md`](../DECISIONS.md) PG-9, the user,
  2026-12-02). The user runs the dashboard full screen in portrait on the 15.6" side monitor, a
  1080x1920 page at 100 %, so every change to what the page shows is designed, measured and
  captured there first, with the terminal's band on and off. Landscape is still kept working.

- **The repo is public.** The user's handle, Windows user name, PC name, account id, player id,
  session ids, server addresses and other players' names never go into a tracked file: not code,
  not docs, not test samples. Play data goes in `dashboard/data/`, which git ignores.
  `tests/test_privacy.py` checks every publishable file under `dashboard/`.
- **Read-only toward the game.** Nothing under `LIVE\` outside this folder is written, moved,
  renamed or locked, and `Game.log` is never held open between polls.
- **Play data stays in `data/`.** It is the only place the program may write private data.

## The build's stage names

The code's comments and this file's headings name the stage that built a thing ("stage 3", "stage
4b-C", "stage FW3", "stage CG2 part A1"). The plans that defined the names left the tree (*Where the
rest is* above), so this table defines them: one row per name, in build order, grouped by plan. The
date is the day the stage reached `main`; `git log` has the commits. Stages of the crew's own plans,
which live in git-ignored notes (T277, T390, T539, T544, plan DX), are named here with their plan, as
the code names them. A part of a stage keeps the stage's row ("CG2 part A1", "CB2 part B1").

**The first build** (Nov 26 to Dec 2):

| Stage | What it built | On `main` |
| --- | --- | --- |
| 1 | the log reader: follower, records, events, state, the printed `timeline` | Nov 27 |
| 2 | the background service, its local server and request guard, `start`/`stop`/`status`, `replay` | Nov 27 |
| 3 | the logic behind the page (`board.build`, the view rules, alerts, `plan.json`), its wiring into the service, the page's views and the rig reference section | Nov 27 to 28 |
| 4 | the window that opens and closes with the game (`open`, `shortcut`), then the logon task (`install`, `uninstall`) | Nov 28 |
| 4b | the Claude terminal, in the four parts 4b-A to 4b-D | Nov 28 to 30 |
| 4b-A | the terminal's program under a pseudo-console, in a job object | Nov 28 |
| 4b-B | the terminal in the server and the service: the output stream and its four routes | Nov 29 |
| 4b-C | the window's key: only the dashboard's own window reaches the terminal | Nov 30 |
| 4b-D | the terminal panel in the page (xterm.js) | Nov 30 |
| 5 | a flown session and the user's verdict (a session, not a commit) | Dec 2 |
| 6 | the telemetry stream's reader (its first half) | Nov 27 |
| 6b-A, 6b-A2 | the stream's readings on the board, behind a gate | Nov 28 |
| 6b-B | the reader run by the service | Nov 29 |
| 6b-C | the ship band and the balance cell | Nov 30 |
| 6b-D | the band's Lights, LAMP and QT fuel cells | Dec 1 |
| 7 | the docs and the fresh-install list | Dec 1 |

**The base color** (Nov 28):

| Stage | What it built | On `main` |
| --- | --- | --- |
| A (the base color's) | one base color colors the page: `theme.base`, `scdash/theme.py`, `/theme.css`, the masked diagrams | Nov 28 |
| B (the base color's) | a field on the desk panel; overtaken by the settings pop-up and never built | - |

**The game's actions list** (Nov 28 to Dec 1):

| Stage | What it built | On `main` |
| --- | --- | --- |
| 0 (the actions list's) | `tools/gamedata.py` reads the activation mode in any letter case | Nov 28 |
| A (the actions list's) | the builder, `python tools/gamedata.py actions` | Nov 28 |
| B (the actions list's) | the service's start-up step keeps the list current (`scdash/actions.py`) | Nov 28 |
| C1 | Find's second list, the game's actions, inside the rig reference: rows, Room, the bridge | Nov 29 |
| C2 | the list's states, notices and narrow layout | Dec 1 |

**Settings** (Nov 29 to 30):

| Stage | What it built | On `main` |
| --- | --- | --- |
| S1 | the light look (`theme.appearance`): a second `Look` record, the status inks at 4.6:1 | Nov 29 |
| S2 | the frame (`page.orientation`): a forced layout drawn smaller and whole | Nov 29 |
| S3 | the gear, the settings pop-up and `POST /api/settings` | Nov 30 |
| S4 | the Claude terminal's switch, in the two parts S4-A and S4-B | Nov 30 |
| S4-A | the Claude terminal's switch, the service's side (`terminal.enabled` read live, the gate) | Nov 30 |
| S4-B | the switch in the pop-up | Nov 30 |

**The mode indicator, the launcher, the rig reader** (Dec 2, after stage 5's verdict):

| Stage | What it built | On `main` |
| --- | --- | --- |
| M1 | the master mode from the stream (`ship.mode`) and the seat-entry count | Dec 2 |
| L1 | the window closed when the RSI Launcher exits | Dec 2 |
| M2 | the rig's inputs (`scdash/riginput.py`) and the operator tracker (`scdash/operatormode.py`) | Dec 2 |
| LW | the RSI Launcher's window closed after a quit | Dec 2 |
| M3 | the band's MODE cell (design AB) and the key ring's shown set | Dec 2 |
| H1 | the rig reader's HID backend in place of winmm's, the game gate, 20 Hz | Dec 2 |
| H2 | a press made while another window is in front shown as unknown | Dec 2 |

**The session recorder** (T220's design, Dec 4):

| Stage | What it built | On `main` |
| --- | --- | --- |
| R1 | the writer, `scdash/recorder.py`, and its switch `record.enabled` | Dec 4 |
| R2 | the rig reader's part: every press and release, with a sink | Dec 4 |
| R3 | the service's part: a recording opened when the game starts, closed about 5.5 minutes after it exits | Dec 4 |
| R4 | the reader, `scdash.py record`, with the retired flight checklist's 54 items as checks | Dec 4 |

**The dashboard without a game plan** (plan T277, Dec 5 to 7; phase 0 of the activities plan):

| Stage | What it built | On `main` |
| --- | --- | --- |
| P1 | the picks in the service: up to six ores, each with a lowest quality, and a place picked by hand | Dec 5 |
| PC | the crafting table (`reference/crafting.json`) | Dec 5 |
| PR | Selling and Refinery brought up by themselves with no plan run, and "Last seen" | Dec 5 |
| P2 | the catalog of every ore and mining spot (`GET /api/catalog`) | Dec 5 |
| PG | the place chooser's planet groups | Dec 5 |
| P3 | what every view says with no plan | Dec 5 |
| P4a | Mining's picked-ore cards, with the controls' type steps | Dec 6 |
| P4b | the ore table, the place chooser, the desk panel's "Picked" | Dec 6 |
| P5 | the other views' new blocks | Dec 7 |
| P6 | the docs | Dec 7 |

**The type scale** (plan T390, DECISIONS PG-15, Dec 6):

| Stage | What it built | On `main` |
| --- | --- | --- |
| W1 | a view's main names are never cut: they step down the type scale until whole | Dec 6 |
| W2 | the next step and the current objective as sentence leads | Dec 6 |
| W3 | the chosen type look: no name starts above `--t-4xl` | Dec 6 |

**Every activity** (the activities plan, Dec 5 to 11: phase 1 the FW stages, 2 TR, 3 CB, 4 CG, 5 AC,
6 RC; a "-D" stage is a design the user chose):

| Stage | What it built | On `main` |
| --- | --- | --- |
| FW4 | the state's push events (`objective_upserted`, `mission_ended_push`), `worked_t`, `unknown_states`, the `bought` fact, the cargo-deck and hostile-territory alerts, the summaries' new fields | Dec 5 |
| FW1 | the pick groups (`contracts`, `goods`, `crafts`, `pin`): storage, the routes `picks/group`, `picks/group/show`, `picks/pin`, the payload keys (`scdash/pickgroups.py`) | Dec 5 |
| FW2a | the brief table without sites and encounters (`reference/briefs.json`, `briefs.hand.json` `shapes`, `localities`) | Dec 5 |
| FW5 | the ledger of earlier sessions (`scdash/ledger.py`), the hints `ledger` and `carried_ids`, the dismiss route | Dec 5 |
| FW6 | the rules `contracts` (behind `rules.TRACKER_ON`), `operator` and `bought` | Dec 5 |
| FW2e | SCMDB's pay estimates (`build_reference.py --fetch-pay`, `data/reference/pay.json`) | Dec 6 |
| FW3 | `RefData`'s brief lookups, the contract and goods catalogs and the three catalog routes | Dec 6 |
| FW3b | FW3's follow-up: group content from three scales, the site cell's `no_list` | Dec 6 |
| FW2b | the sites of on-foot contracts (`sites`, each family's `site`, the faction reactions) | Dec 6 |
| FW2c, FW2c-b | the encounters: ship groups, people, the `classes` kept for check K14 | Dec 6 |
| FW2d, FW2d-b | `reference/law.json` and `ships.json`'s stock `fit` | Dec 6 |
| TR1 | the contract tracker's model (`contract_row`, `leading_contract`, the brief on every contract block) | Dec 6 |
| TR-D | the tracker's design (DECISIONS VW-19, VW-20) | Dec 6 |
| TR2 | the tracker's page, the pin, dismiss, the contract line on every view; turned the `contracts` view on | Dec 8 |
| CB1 | Combat's model in a ship and on foot (part L the lookups, part M the model) | Dec 8 |
| CB-D | Combat's design (DECISIONS VW-36) | Dec 8 |
| CB2 | Combat's page and the contract table (parts A, B1, B2) | Dec 9 |
| CG1a | Cargo's model for contracts: the manifest, Cargo's brief, the pickup line, Travel's `stops_there` | Dec 9 |
| CG1b | Cargo's model for trade (part L the lookups, DK2, DK3, part M the model) | Dec 9 |
| CG-D | Cargo's design (DECISIONS VW-41) | Dec 9 |
| CG2 | Cargo's page, Travel's and Selling's goods, the goods table (parts A1, A2, B1, B2) | Dec 9 to 10 |
| AC1 | `reference/blueprints.json`, `families_awarding`, the blueprint catalog | Dec 10 |
| AC2b | Idle's fleet block and Now's health line | Dec 10 |
| AC-D | the design of Crafting, the blueprint table, Now's and Idle's new lines (DECISIONS VW-44, VW-45) | Dec 10 |
| AC2a | the Crafting view's model, Now's digest of picked blueprints, Idle's "Picked" line | Dec 10 |
| AC3 | the page of Crafting (parts T the blueprint table, V the view, which turned `crafting` on, L Now's and Idle's lines) | Dec 10 |
| RC1 | the recorder's new page keys and log kinds, checks K1 to K7 (parts P and R) | Dec 10 |
| RC2 | checks K8 to K15 | Dec 11 |
| DOC | the docs brought up to date for phases 5 and 6 (task T601) | Dec 11 |

**Everything 5.0's telemetry offers** (plan T1049; plan T1009's page stages before it, BM to B7, are in
"5.0's fields on the page"):

| Stage | What it built | On `main` |
| --- | --- | --- |
| EM | every other field of the stream in the model, the warnings' limits and timing, the recorder's names for them, the tests of toggle A's check in 5.0's words | Dec 19 |
| EN part 1 | `reference/ship_weapons.json` and `RefData.ship_weapon`: a ship weapon by the name the game shows | Dec 19 |
| EV | the models of the Ship, Me and Game pages, the band's `doors` and `ifcs`, the `free` of seven views | Dec 19 |
| EA | the stream's warnings as alert boxes, with `alerts.stream` | Dec 19 |
| EP2 | the band's DOORS and IFCS rows on the page; a quantum fuel of 0 % drawn | Dec 19 |
| EP1 | the three pages on the page | not yet |
| EP3 | the readings in the free lower part of seven views | not yet |

**Beside phases 3 and 4** (Dec 9; on-foot sites, plan DX, T544, T539):

| Stage | What it built | On `main` |
| --- | --- | --- |
| BUILD | on-foot sites read "In the open", "Partly indoors", "Indoors" or "?" from cited entries; the place reader `reference/site_places.py` | Dec 9 |
| MIX | an on-foot site partly indoors reads "Partly indoors" and is never toned (T468) | Dec 9 |
| DX-S | the service's side of dismissing a box by its key (`POST /api/dismiss`) and the controls setting | Dec 9 |
| DX-P1 | the settings pop-up's Rig controls switch (DECISIONS ST-11) | Dec 9 |
| DX-P2 | the x that dismisses an alert, the plan note or a pop-up message (DECISIONS PG-20) | Dec 9 |
| R, M (T544's) | each ore's mining modules: the table (`reference/mining.json`) and the model (`scdash/modules.py`) | Dec 9 |
| D, P (T544's) | the MODULES line's design and its page, on Mining's cards and in the ore table's open row (DECISIONS PG-22) | Dec 9 |
| K1 (T539's) | the closing state and its reader, `scdash.py last` | Dec 9 |
| K2 (T539's) | the idle view's "Last known" block and the strip's hand-over of the last balance | Dec 9 |

A bare letter names a stage of the plan its text is about: beside the terminal, "stage C" and "stage
D" are 4b-C and 4b-D; in the base color's or the actions list's text, that plan's own (above); beside
the retired plan page tool and its tests (removed 2026-12-15), that tool's own stages (task T055); T350's
stages E, S and P are the headless browser helper's (*Running*). "Check K5" is a check of the
recorder's reader, not a stage.
