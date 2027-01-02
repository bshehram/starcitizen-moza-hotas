# `dashboard/` — working notes for Claude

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
  reaches the page" ("Stage 6 in the service"). Why, and the way back: [`DECISIONS.md`](DECISIONS.md) TM-30.

**Where the rest is.** What was decided while the dashboard was built, and why, is in
[`DECISIONS.md`](DECISIONS.md), whose §13 is the list of the dashboard's questions still open for
the user (none since 2026-12-02, when the user answered the last five).
The plans the dashboard was built from (`BUILD-HISTORY.md`, `UPDATES.md`, `SURVEY.md`) and the
designs and captures of its features (`design/`) left the tree on 2026-12-11. They are in the
repo's history at the tag `dashboard-build-plans`: `git show
dashboard-build-plans:dashboard/UPDATES.md` prints one.
How a crew build is run, and its traps, is in
[`../prompts/AGENTS.md`](../prompts/AGENTS.md#how-a-crew-build-is-run). What is still open (checks
only the user can make, known limits) is in [What is still open](#what-is-still-open) below.

What exists, each with its section below:

- **Stage 1** reads `Game.log` into events, a state and a printed timeline. **Stage 2** is the
  background service and its local web server. **Stage 3** is the logic behind `board.build` (the
  view rules, alerts, timers, the plan, one model per view), wired into the service ("Stage 3 in
  the service"; the message and the endpoints are in [`STATE.md`](STATE.md)), and the page that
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
browser tab instead of the window"). The human-facing page is [`README.md`](README.md), with the
set-up list for a fresh Windows install.

Four rules that hold for everything in this folder:

- **Portrait on the side monitor comes first** ([`DECISIONS.md`](DECISIONS.md) PG-9, the user,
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

## What is still open

Moved here on 2026-12-02 from the plan's "Only the user can do these", "Questions waiting for the
user", "Left open by reviews and builders" and the live items of "The work queue, in order",
together with this file's own open points and unverified list.
Only what is still open came over: what was settled stays in git history. Correct an item when a new
fact touches it, and take it out when it is settled.

**Questions for the user** live in one place each: the dashboard's in [`DECISIONS.md`](DECISIONS.md)
§13 (none open: the user answered the last five on 2026-12-02, about 4:30 to 4:32 PM, each in the
entry it changes: the look's default turning blue in ST-1, the light look's toast shadow following
the look in ST-9, the crew's two defaults in BP-5 and BP-3, the builders' choices kept as built in
their own entries, toggle A's rows kept undated in RG-3), the
crew's in [`../prompts/AGENTS.md`](../prompts/AGENTS.md#questions-waiting-for-the-user), and the
bindings' in the root [`../AGENTS.md`](../AGENTS.md) §6.

### Only the user can check

Most of these were steps of the user's final test session (stage 5, the git-ignored
`data/stage5-checklist.md`), flown on 2026-12-02: what it settled is under *Settled by stage 5*
below, and what it left is here. The profile's own flight reports are in the root `../AGENTS.md` §6.

- **A service started mid-flight** opens nothing by itself (`OPEN_AT_SERVICE_START`, since T041):
  check that case with the game in front before switching it on (`fg_log.py`, read only, no window;
  steps in `.claude/scbot/notes/T008/`). The launch case is settled (below).
- **Stick and throttle while another window has the keyboard** (on the ground): whether the game
  still takes them. It decides how the Claude terminal may be used in flight.
- **With the game running:** what stage 5 left of the ship band's checks (the ten steps in
  `.claude/scbot/notes/T029/briefs/6b-C.brief.md`): QT fuel under H2 (4.10 never sent it;
  5.0 does, and the band drew it in both sessions on 5.0, Dec 18 and 19 **[seen, the recordings]**), MAIN
  against the master power rocker, SHD going off in NAV, the speed's dash in a quantum
  jump and H2's with the power off, a decoy and a noise launched (each count drops), a seat change (stand up and sit down: the ship's name comes back; leave the ship: "On
  foot"), no VTOL row under Gear in a ship without VTOL, a turret seat (whether the band shows at all), and
  whether "No new readings" shows in a loading screen or a jump; typing into the real terminal panel
  (a question, a snowman and an emoji); the scan readings against a real scan, in Mining and Salvage
  (the user means to test them on their next Golem mining session); a window held open by a busy
  terminal.
- **The MODE cell (stage M3): what the flight of 2026-12-03 left.** The mode knob and the NAV key
  are settled (*Settled since stage 5* below), with this report beside them: **during many
  combinations of knob and stick-toggle presses, at some point the MODE cell did not reflect the
  game** (the user, about 11:22 AM on 2026-12-03, of that session: "there was some strangeness with
  the SC Dashboard when selecting the mode selector and switching with the knob vs the button
  missile/gun on the stick - the SC Dashboard was not showing the correct change i think only after a
  refresh of redoing the button action"; then "honestly i am not exactly sure" and "i did alot of
  combos of button presses and i just noticed that at some point the SC dashboard did not reflect
  correctly"). The case is not pinned down (their closest guess when asked: the stick's missile
  toggle, AB6 4, with the knob on Scan or Mining); under investigation, task T216. The toggle is
  under the same `operatormode.CHECKED` as the knob, now True; `operatormode.TOGGLE_REPORTED` stays
  False. Also left: a quantum jump and a ground vehicle showing what the MODE cell's design says, and the master
  word in a ship other than the Golem. The payload's `verified` stays false in every ship, for MAIN
  (the ship band's item above), not for the MODE cell; since T221 (2026-12-03, [`DECISIONS.md`](DECISIONS.md)
  VW-10) the page draws no ring for it. The day MAIN is checked, `verified` turns true for a MSL the
  toggle set too, and for a master word in any ship (`readouts.MASTER_RULE_CHECKED` covers ships
  other than the Golem): a test fails then until the toggle is reported right
  (`operatormode.TOGGLE_REPORTED`) or gets a check of its own (review T212).
- **The side monitor:** the rig reference there (the five drawings above their rows, quiet rows
  under Mining and Salvage: T144; on the user's next Golem mining session) and in portrait; the
  views; a "+N more" line where a view cut rows (T142); full screen in landscape (the side monitor
  stands in portrait, where it was seen).
- **The terminal and the window:** the S4 switch worked on and off in the user's own use on
  2026-12-01 (their report of 2026-12-02: "from the testing i did yesterday with the terminal claude
  switch, it was working fine"), but the design's six checks for the user were not walked one by
  one: left are those plain use does not
  cover, no `claude.exe` left after Off (Task Manager), `/resume` after On listing the conversation
  from before the switch, the switch from a plain tab, and the pop-up at the side monitor (all four
  parts in sight, the switch readable from the seat). Also: the panel's Claude with no working
  folder and no prompt suggestions (T110); a second panel conversation closing the first (T105);
  `open --main` with Layout forced each way (T059); the message box under pythonw (the tests patch
  it). (Pinning the shortcut to the taskbar was seen on Dec 11, 3:39 PM: plan T627's stage R, one
  pinned button for SC Dashboard and one for SC Game Plan, each with its own icon and running; the
  capture is in the crew's notes, `notes/T627/R/`.)
- **Not yet looked at by the user:** the theme's captures (`data/design/theme/`, `index.html` lists
  them); the light look; the game's actions in Find (`data/design/actions/c1/fix1/index.html`); the
  4K tab by eye.
- **Stages AC1 to AC3, RC1 and RC2, built and not yet seen in a session** (on `main` Dec 10 and 11; nothing
  for the user to do: a session with the page open shows them, and the recording checks what it
  can): the Crafting view with its two actions ("Pick its ores", "Start a timer"), the blueprint table
  and "Picked"'s BLUEPRINTS group, Now's lines for the picked blueprints and for an injury, and Idle's
  fleet block. Parts V and L reached `main` after the last session of Dec 10 ended; part T during
  it, and whether the blueprint table was opened then is not known **[verify]**. Of
  the checks K1 to K15, six came up in the two recordings that hold RC1's keys, Dec 10 at 5:18 PM and
  6:08 PM (`run-2026-12-11T01-18-41-169Z`, `run-2026-12-11T02-08-19-289Z`) **[seen, the reader run
  on Dec 10 and 11]**: K3 agreed, K1, K2, K13 and K15 noted, and K9 noted in the second. K4 to K8,
  K10, K11, K12 and K14 have not come up; K10 cannot in the fleet of Dec 10 (no seat mines and
  salvages). Beside them on main: AC3's follow-up (task T595, `7b77c9d`; Idle's 11 px in landscape at a
  balance of a billion aUEC or more accepted by the user, [`DECISIONS.md`](DECISIONS.md) VW-46), and
  the fix of check c9 (task T600, `3b3ab45`).
- **Four page parts of Dec 9 with no record of being seen on the side monitor** [verify]: each ore's
  best spots (PG-21) and its MODULES line (PG-22) on Mining's cards and in the ore table's open row, the
  x that dismisses a box (PG-20), and the idle view's "Last known" block with the strip's hand-over
  (TM-21). Each is built and tested in a headless browser; no report of the user's, capture or recording
  check in these docs says it was seen in a session, and no real pointer has opened a spot list, hovered a
  MODULES title or clicked an x. Nothing for the user to do: a session with the page open shows them.
- **The actions list's start-up step, timed three times:** right after a Windows restart (a cold
  cache), while the game is loading, and in the PU. Each: `python dashboard/scdash.py stop`, delete
  `dashboard/data/rig/actions.state.json`, `python dashboard/scdash.py start`, then read
  `actions.took_ms` from `status --json` and the "actions list: built" line in
  `dashboard/data/service.log`. Targets: under 3 s and 100 MB (over 3 s is reported, not a failure).
- **The contract and law lines not yet seen** (*Line shapes not yet seen in the user's logs*, under
  *What the logs showed that the plan did not say*): after a session with one of these, grep its
  `Game.log` for the line that settles it. A contract that fails or is withdrawn (`Contract Failed:` /
  `Withdrawn:` and the `CompletionType` and `Reason` of its `<EndMission>`; whether a haul's time-out
  reads `Delivery Window Expired`); `<MissionEnded>` and `<ObjectiveUpserted>` near an `<EndMission>`;
  a haul in the Golem OX (a `Deliver 0/<N> SCU` objective per drop, its completion, no pickup notice,
  `<CreateHaulingObjectiveHandler> Dropoff created`, the freight elevator's `FillUnstowRequest`);
  `Awarded <n> aUEC` after a haul, a courier run and a salvage contract; an RMC sale's
  `quantity[...]` against the SCU sold; a salvage contract's generator and contract names; a ship
  the user destroys (`killer` with the user's id, the `reason` word, one line or two); a crime, a
  fine and an attack by a player; a death on foot; a bounty's objectives; an insurance claim
  (`<CWallet::ProcessClaimToNextStep>`); monitored space going down.

**Settled by stage 5**, flown on 2026-12-02 from 8:00:57 to 8:25:54 AM in the Golem OX, MIC-L1 to
New Babbage with a quantum jump (arrival 8:10:50 AM **[seen in `Game.log`]**), the dashboard running
and its window on the side monitor; the
user reported at about 8:27 to 8:31 AM (the lead's notes, `.claude/scbot/notes/STAGE5/NOTES.md`):

- **The focus at launch.** The foreground log [seen]: the service opened the window at 8:00:58,
  which held the foreground for under a second, and the game took it back in the same second and
  held it to the end of the log, 8:14:05. The user, launching with their hands off: "nothing
  noticed". They flew the session with the window open; the checklist's step 5 (a key in the menu,
  stick and throttle on the ground) was not reported on its own.
- **The ship band against the cockpit, in part:** the user ticked H2; gear, VTOL, Lights; speed
  and Decoupled; the WPN, THR and SHD lamps, LAMP and the balance ("the gauge indicators all seemed
  to work, except i did not see gauge for QT", "all the switches seemed to work"). So 12 readings
  are checked and in `telemetry_readings.VERIFIED` since then: `fuel_hydrogen_frac`, `speed_mps`,
  `coupled`, `gear`, `vtol`, `lights_on`, `light_amplification`, `power_weapons`,
  `power_engines`, `power_shield_generators` and `power_shield_emitters` (the one SHD lamp), and
  `balance_auec`. Not checked: QT fuel (it never showed), MAIN, the speed's dash during a jump,
  H2's dash with the power off, the decoy and noise counts dropping, and SHD going off in NAV
  (above). The payload's `verified` is still false, because MAIN and the MODE cell's readings are
  not checked (since stage M3 it counts only what the band shows; since 2026-12-03, MAIN alone:
  below). Until T221 (2026-12-03) the band's key said so, "Not yet checked in a ship" with a ring;
  since then the page draws neither ([`DECISIONS.md`](DECISIONS.md) VW-10).
- **MTQ toggle A** (doors and ports): "Worked" (root `../AGENTS.md` §6 and `reference/ISSUES.md`
  item 32).
- **The verdict:** "Done, with changes I want": a mode indicator, the dashboard ending when the RSI
  Launcher exits, and why QT never showed are task T164's.

**Settled since stage 5:**

- **The MODE cell against the mode knob and the NAV key** (2026-12-03): the user flew from 7:41 AM
  for 30 min 28 s **[seen: `timeline --list`]**, in the Golem on Daymar with the rig's reader on for
  the first time, and reported (relayed by the lead, by 8:20 AM) "when i switched modes the dashboard
  updated"; asked which switches, the mode knob and the NAV key. So the operator rule
  (`operatormode.CHECKED`) and the master rule's word (`readouts.MASTER_RULE_CHECKED`, T209) count
  as checked in a ship, and `verified` no longer waits on the MODE cell
  ([`DECISIONS.md`](DECISIONS.md) TM-10). The rule's readings each stay as unchecked as they were:
  `warn_qdrv` is not in `telemetry_readings.VERIFIED`, MAIN still keeps `verified` false, and SHD going off
  in NAV is still open. Not said: which of the knob's detents were turned. Beside it, from later
  that morning: during many combinations of knob and stick-toggle presses, at some point the MODE
  cell did not reflect the game [user]; the case is not pinned down (task T216; *Only the user can
  check* above). The missile toggle is not settled.

Not to ask for: **a rotation while the window is open,** by the user's choice (2026-11-30, about
11:28 AM: setting portrait just right took a while, and they don't want to change it). Settled: a
`stop` stays stopped for ten minutes through the task's relaunches (2026-12-02, by the lead, three
relaunches **[seen in `data/service.log`]**), and a sign-in brings the service back (2026-11-29
**[seen]**).

### Known limits and open points

None of these blocked a commit. Grouped by the part they are in.

**The service and the logic:**

- **The rig's inputs are on in the live config since 2026-12-02, about 9:20 PM** (the user's approval, 6:58 PM: "if the new rig reader is optimized and ready to go, we can turn it switching on", read as on once H1 and H2 are reviewed and on `main`): the HID backend (stage H1, `32d7d43`) at 0.18 to 0.25 % of one core by the PC's load, game closed (T174, review T188), and stage H2 (`9b856a6`, a press made while another window is in front shown as unknown). Seen with the game running since the flight of 2026-12-03 (7:41 to 8:11 AM): with the mode knob and the NAV key, "when i switched modes the dashboard updated" (the user's report; *Settled since stage 5* above), the reader logged "reading (MTQ found, AB6 found)" at 7:41:27 AM and "idle" at 8:11:52 AM in `data/service.log` **[seen, T208]**, and `status --json`'s `rig_input.outside` read 0 after the session (read by the lead at 8:14 AM **[seen]**; the first game-running run's counters). Still open: the missile toggle in the MODE cell (at some point in many knob and toggle presses the cell did not reflect the game [user], the case not pinned down: task T216; *Only the user can check* above), and presses made outside the game in real use beyond that one session (`data/flight-checklist.md`).
- **Liveness costs a little at idle** (T141, measured by its review T143 **[seen]**): about 3 more
  wake-ups a second, 0.16 % of one core quiet against 0.08 % before, within "effectively zero". One
  timer doing both jobs would take one back ("Liveness follows the main loop").
- Rare disk writes still run under the main lock (`unmapped.json`, a session summary, `run.json`, a
  damaged file's rename): none was measured. A change in flight at the moment of a stop is saved,
  but its client may see a dropped connection (read in the code, not seen).
- Documented limits of the name hiding: an overlapping pair of names still reads "another
  player-Jones" (in a text with no gap character; in one with a gap character overlapping names
  are hidden together, T391); duplicate keys in `plan.json` are not counted; in a contract against
  a player, every objective outside the known tables is withheld (it fails closed, by design); a
  name glued to a word with no character between them is not a whole word and shows
  ("EscortBob_Pilot"). And, stated with T391 (none changes what the user sees today):
  - **L2, a text already cleaned when the name is learned.** `unmapped.json` keeps cleaned contract
    titles and scrubs them again at every write, and the summaries on disk (with the ledger made
    from them) were cleaned in an earlier session. If a dropped character stood beside a name the
    scrubber did not know yet, the kept text has the name glued to its neighbor, and the later
    scrub does not find it. Leaving a U+200B where dropped characters sat between two word
    characters would close it, but would make the published text differ from `clean_text` of the
    text, and change a title's `contract_key`; not done (the Architect's call in T391, for the lead
    to confirm).
  - **L3, a character that shows as nothing and is not in `words.INVISIBLE_CHARS`.** The list is
    fixed (Unicode 15.0's default-ignorable code points less what `clean_text` drops). If
    `clean_text` is ever changed to drop more, `test_scrub_gaps.TheGapSet` makes it a gap character
    or fails. `catalog.cut` still takes out only the five zero-width ones.
  - **L4, the search's bound.** With seen names of more than 32 different lengths (a crafted flood
    of names) and a text of more than 200 characters that holds a gap character and is dense with
    places where a name may start and end (`. . . .`, or gap characters all through), the text from
    where the bound is reached reads "another player". It hides more, never less; in a held text
    the replaced tail does not come back.
  - **L5, dict keys** are cleaned and not matched, as before.
  - **L6, the seven white-space gap characters in a notice** (T416; L6, L7 and L8 are as before
    T416, apart from L8's marker-name part, which is new with it, as is L9).
    U+000B, U+000C, U+001C to U+001F and U+0085 are white space to `events.notice_text`, which makes
    each a space before any shape is tried, and the page shows that space. So in a notice they act
    as a typed space does: a name split by one is two words (`Bob _Pilot`), and one inside a fixed
    word breaks the shape (`Vic tim: Bob_Pilot` is a plain notice, shown), as any visible character
    put there would. Outside a notice (a marker's names) they are gap characters like the rest.
  - **L7, a gap character where a shape has its space.** `Rescue<U+200B>Bob_Pilot` reads bare as
    `RescueBob_Pilot`, which is no shape: in a player's contract it is withheld; in a contract not
    placed it is published as written, and the scrubber hides the name there only if it is seen. A
    notice is the same (`Bob_Pilot<U+0007>connected.` is published as written). Where a family's cue
    or a player's contract is there, the text is withheld. It is the limit of a name glued to a word
    ("EscortBob_Pilot") above.
  - **L8, lines other than notices, and the frame of a notice's line.** A gap character in a line's
    tag or in `Added notification "`: the line is not read, nothing is shown. In `MissionId: [..]`:
    the notice goes to the newest active contract, as a notice with no mission does. In a marker
    line's own words: the marker is not read and the contract stays not placed. In a marker's
    generator or contract name: read bare, with one bound: a name still longer than 200 characters
    after its runs of gap characters are cut to one character each is cut there, as a plain name of
    that length is, and what is behind the cut is not read (no real name is over 80). For such a
    name, what stood behind a long run, which was cut away before T416, is now part of the stored
    name and published where a marker name is (the 'Contract ended' line of a contract with no
    title), scrubbed as any kept text; and a name taken for a bounty only because the old cut fell
    right after `_PVP` is no longer one, as its plain name is not.
  - **L9, a notice that is one shape as written and another without its gap characters** (new with
    T416). `Con<U+200B>tract Accepted: Bob_Pilot has joined the party` is, as written, a party
    notice, which was withheld before T416; bare it is a contract titled `Bob_Pilot has joined the
    party`, and that is how it is read now: the title is published as written, and the name in it
    shows unless it is seen. The same for `Ent<U+200B>ered Bob_Pilot's party Jurisdiction`, and, in a
    contract of another kind, `New Obj<U+200B>ective: Bob_Pilot committed theft`. Each is read
    exactly as its plain text is, which publishes the same words, so nothing shows that the same
    notice without gap characters does not show. The class is narrow: the bare view must be a kind
    with a free-text field and the text as written a family's cue. `test_learn_gaps` C19 pins it.
- `timeline`, the local console tool, still prints shard names, by decision.
- Left by 6b-B's review (read from the code on
  2026-12-02, not run): a misspelled top-level key such as `"Telemetry"` in `config.json` is only an
  unknown setting, so the reader stays on (`config.telemetry_setting` looks for `"telemetry"`
  alone); and no test pins that the reader's reason is cleaned and cut to 120 characters before it
  is logged (`Service._ro_reason`; `tests/test_readouts_service.py` has no 120).
- **A list whose devices are all absent and no joystick line at all** (T207, read from the code):
  the check gives its verdict at the first event after the joystick lines, so a launch that logs no
  `Connected joystick` line keeps Preflight on "Waiting for the joystick list" and raises no alert.
  Unchanged from before; whether the game logs no line when no controller is connected is
  **[verify]**.
- **Two log lines for one MOZA device** (T207, read from the code; no sample has them): each listed
  joystick now stands for one entry at most (`state.match_joysticks`), so the second line reads
  "other device" on the Preflight view, where before T207 both read "Found".
- **The Liberator draws no VTOL row** (T265, 2026-12-04; T461 and DECISIONS TM-19, 2026-12-08): its
  `vtol` reading never moves. Four recordings of 2026-12-07 **[seen, read by T461]**: DEPLOYED after
  a retrieval and in flight, RETRACTED after a bed respawn (through the power-up, quantum travel and
  a landing); seven presses of the MTQ's VTOL switch in its DEPLOYED stays that day, and four at
  5:49:40 to 5:49:42 AM on 2026-12-05 while it read RETRACTED (recording `run-2026-12-05T13-24-39`)
  **[seen]**, moved neither. Its four VTOL thrusters are
  fixed maneuvering thrusters, always on, not a mode it switches (`FixedThruster`, `onlyActiveInVTOL`
  false **[game, Game2.dcb]**), unlike the Golem's turning nacelles, whose reading moves even at
  power-on **[seen 2026-11-27 and 2026-12-07, recordings]**. Until TM-19 a stay begun RETRACTED
  counted as a move, and on 2026-12-07 the band drew the row ("Out") from 8:14 PM for the rest of
  that service's run (the recording's check U1 read `differed`); since TM-19 only a change within one
  stay counts, so no rule read from the stream gives the Liberator a row ("When the VTOL row is
  drawn" above). Whether the VTOL switch does anything else in the Liberator is **[verify]**.
- **The faction "Salamanders"** keeps its tag words (`catalogs.FACTION_NAMES`): the game has no text of
  that name [game, build 4.10.201.48085], and its "Claw Salamanders"
  (`factions_clawsalamander_displayname`) is likely the same gang [verify]. "People's Alliance" rests on a
  match by key (the tag lacks the s) [verify], as the code's comment says.

**The page:**

- **A custom list's long Preflight title can still be cut, at three lines** (T211, 2026-12-03).
  Until T211 the verdict was clamped at two lines (app.js `t()`), and that cut the default words
  too: "Stick base and throttle connected" and "Stick base and throttle not detected" read "STICK
  BASE AND THROTTLE..." on the side monitor in portrait with the terminal off (112 px, three lines
  needed), and a default title was cut in 141 of 1,274 page shapes swept (760 to 2560 px wide, 720
  to 2100 high, terminal on and off). `style.css` now gives the title three lines (over `t()`'s
  two), steps it to 72 px in a tall region under 960 px wide (where 112 px needs four lines) or under
  1,300 px high (where three lines at 112 px beside a refused list's line made the view scroll), keeps
  "Do this" a step under it in a tall narrow region (both were 52 px there), and gives the notes
  under the head three lines too (a refused list's line needed three in narrow regions). In all
  1,274 shapes every default verdict and note is whole and the verdict is the view's largest text,
  and no shape scrolls that did not before (`tests/test_preflight_title.py` holds 14 of them).
  Since T210's fix round another list's title names one device or counts them ("8 devices not
  detected" fits), so only a single label long enough to need four lines can still reach the clamp,
  with the whole text as the tooltip. Older than T211 and left as it is (review T212): a one-word
  label of 24 characters (the most a label may have), such as "ThrustmasterWarthogThrot", is not
  clamped but breaks mid-word ("THRUSTMASTERW / ARTHOGTHROT") at 1080x1920 with the terminal off and
  five other shapes, from `.clamp2`'s `overflow-wrap: anywhere`; and the tooltip does not help on
  the side monitor, which has no touch.
- With three alerts and a hand pick, Idle (1080x1920, terminal on) scrolls by 11 px and Preflight
  (1920x1080, terminal on) by 4 px (review T100; scrolling is the designed fallback). At 760 to 820
  px wide with the longest names and no balance, the strip's ship takes a fourth row; nothing paints
  past its box (T142).
- The ship band's figures are tabular since T202 (2026-12-02), so the cells after Speed hold still
  while the speed's digits change within one length. A change of length still moves them: 999 to
  1,000 m/s by 14.36 px (a figure and a comma; 11.58 px with the proportional figures before).
- **The mockup's icons in the strip's place and ship cells** are not drawn, by T142's choice
  ([`STATE.md`](STATE.md), "`strip`"), kept by the user on 2026-12-02 ([`DECISIONS.md`](DECISIONS.md)
  PG-6).
- Fixed but not looked at again: nine quick timers in the panel (the list scrolls at 280 px), a
  change that is never answered (an 8 s limit).
- Salvage has no real data: no log of a salvage session exists, so it is seen only as a hand pick.
  No real mouse beyond the user's own use (which found the rig head's overlap, fixed in `6fa5dd9`).
- **The toast over the terminal band** [verify: seen in the design's mockup on Dec 9, not re-checked on
  the built page]: in portrait with the terminal's band on, the toast (bottom 24 px, right-aligned under
  the switcher's menu button) is drawn over the band, so its x sits a hand's width from the terminal's
  "Click to type". A near miss only gives the terminal the focus. Whether the toast should stand above
  the band is open (the design left it to the lead; no ruling is recorded).

**The rig reference:**

- Nothing seen on the real panel, and not shown to the user in both orientations; no real three-line band (a 48 px alert stood in). Since T144 (headless, band on): Grip
  front's rows are all in sight on the side monitor with the terminal on under Flight, Mining and
  Salvage (with 80 px or more less height, 19 to 22 of 22, beside the diagram: T150), and still
  scroll on the main screen with the terminal on (accepted); the small tabs (1280x720,
  820x1000) scroll as a whole with the diagram at its floor or larger.
- Left by review T148, low: on the main screen with the terminal off, a page's first layout at a new
  size takes 260 to 440 ms where the wide fallback searches widths (9 to 20 ms before; the side
  monitor 5 to 42 ms), so dragging a window's edge can stutter: stop the search once rows in sight
  fall, or search by halves. The scroll arrangement's scale is not monotonic with height (Right
  module larger at a 120 px alert than at 100). Tall's last fallback draws at exactly `p.least`
  where the width would allow more.
- Kept by decision: text inside the art stays raster (the device's own engravings; every fact is
  also in type at 18 px or more); diagrams at 2x stay soft; Grip front on the main screen with the
  terminal on scrolls by a few rows.

**The window and the logon task:**

- One case left by reasoning: between the last look at the process table and `WM_CLOSE`, the
  window's process could end and its id go to a new process with a window of the same handle value.
- **The dashboard's browser by its profile folder** (T452): that Chromium titles its singleton
  window with the profile folder exactly as given on its command line is seen for the default
  folder (T452's probe, 2026-12-07) and for a temporary one under headless Edge
  (`test_headless_browser.ProfileSingleton`); for any other `window.profile` it is **[verify]**. A
  miss fails safe: the window this run opened is closed, else nothing (line L3), never a wrong one.
- **The launcher's children** (T452): that ending only the launcher's parent process takes its
  children with it is Chromium's behavior **[ref, not produced here]**. The exit is taken only when
  no process of the name is left, so a child that stayed would keep the launcher running ("A
  launcher that stays"); line E at the first real quit shows it.
- **A second live instance** (T452, case 22): an instance run from an export on another data
  folder, with the default profile, finds the user's dashboard window too and asks it to close at
  the launcher's exit (two requests, one window). Unreviewed code is not run that way while that
  window is open (`prompts/AGENTS.md`, the run-from-an-export routine).
- **Displays at other scales** (the side-screen fix's review T099, findings 6 and 7, left open by
  the lead: both of the user's displays are at 100 %). `_scaled_rect` places another display against
  the primary's near edge; Chromium's own rule [ref: `ui/display/win/scaling_util.cc`, fetched
  2026-11-30] keeps a display lined up by its far edge when the far edges meet and keeps the offset
  as a share of the edge. Under the code's estimate the window lies on the side in all 6,432 made-up
  layouts the reviewer ran; under Chromium's rule 6,414, with 18 ties (main 100 %, side 200 %, ends
  lined up) that a nearest-display tie-break could send to the main screen; with the main at 125 to
  200 %, full screen still lands on the side but the window after F11 runs off the side's bottom.
  Whether Chromium reads the switches in physical or scaled pixels is still open ("Stage 4: the window"): read in physical pixels, 1,440 layouts would go full screen on the
  main screen. If the user ever changes a display's scale: make `_scaled_rect` follow Chromium's
  rule, and check on the real displays.
- The task's accepted limits (T051): "Stage 4: the logon task", **Known limits**.

**Tests:**

- Flaky under load, each passing alone: `test_page_browser` "travel overflows its region by 15 px"
  (seen by four builders before the fit fix `48f769a`; not seen since),
  `test_page_rig.test_every_number_sits_on_its_mark` (before a wait fix landed), and
  `test_terminal_switch.OnAndOff.test_2_off_with_the_standin_running` ("the stand-in outlived the
  switch": once in a whole-suite run at -j 6 on 2026-12-01, 3 of 3 alone right after), and
  `test_task.StartThroughTheTask.test_the_stop_marker_is_removed_first` ("Started through the
  logon task" missing from the output: once in a whole-suite run at -j 10 on 2026-12-02 with LW
  applied, which touches neither `task.py` nor `scdash.py`; the class 13 of 13 alone and the next
  whole run OK), and
  `test_page_browser.PickerInTheBrowser.test_the_catalog_is_fetched_when_a_home_shows_and_after_another_revision`
  (its 20 s wait for `#layer .vfail`: once in a whole-suite run at -j 4 on 2026-12-07 beside another
  build's browser tests, T455; the class 25 of 25 alone right after)
  `PickerInTheBrowser.test_use_in_the_chooser_closes_it_once_the_message_carries_the_pick` ("Failed to fetch" in its
  setUp: once in the whole run at -j 10 of 2027-01-01; the class 28 of 28 alone right after), and
  `test_telemetry_sdk.Check.test_a_run_that_lasted_a_minute_clears_the_exits_and_a_shorter_one_does_not`
  ("restarting" not seen in its 3 s, `lasts=60.0`: in a whole-suite run and again beside 5 other test files on
  2026-12-23, T1135; the file 3 of 3 alone). And, fixed by T444 (2026-12-08):
  `test_wiring.PickGroupRoutes.test_guarded_refused_unchanged_then_accepted_over_http` read status
  0, the connection reset, for its 413 (once in a whole-suite run at -j 10 with the game running,
  2026-12-07; 3 of 3 alone): the server, not the test, was at fault (the request guard).

**Tools and reference:**

- Left by T014: `free_port()` in the test helpers closes its socket before the instance binds
  (narrow, never seen to fail); no test checks `_meta.generator`, which any edit of
  `build_reference.py` moves in every table (only `--check` says so); no real launch in the default
  suite takes the breakaway path (a mocked test covers it); the test run's job cannot hold what the
  Task Scheduler starts **[verify]**, so no test may use the real task (the seam `SCDASH_SCHTASKS`
  makes sure of it, `test_task.Net`); the catalog reader follows `gamedata.py`'s writer, not strict
  Markdown, for a backslash right before an escaped pipe (no row has one).
- The rig data's code hash agrees across Python versions by construction only: Python 3.12 is the
  one version it was run on.
- The guard, by its review (T035): a sub-agent can write its own `.wrote` record and so open any
  file at its cap; `check` never reads a transcript.
- The privacy scan helper does not catch text inside an APNG frame's image data, on purpose
  ([`../prompts/AGENTS.md`](../prompts/AGENTS.md#how-a-crew-build-is-run)). It and
  `tests/test_privacy.py` learn the user's handle and ids from the local logs: on a PC with no logs
  they know only the Windows user and PC names. The test also learns other players' names, but
  never a word of the game's own text (`player_names`, T365: the game wrote one where a name stands,
  and 11 files quoting its notices failed). It finds the game's `LIVE` folder through its own
  `find_live` (T368): `SCDASH_LIVE`, else the checkout's place in the game install (the fifth folder
  above it), else, in a linked worktree under `.claude/worktrees/`, the main checkout's place, which
  `git rev-parse --git-common-dir` names. A common git folder not named `.git` (a repo made with
  `--separate-git-dir`) names no checkout, and nothing is found through it. A clone or export
  outside the game install still finds no log, and then its three log tests skip with the places
  looked at in the reason and on stderr (`*** test_privacy: the log tests SKIP, ... ***`).
- **The actions list during a game patch.** How the launcher holds `Data.p4k` and orders its writes
  while it patches, and whether the archive's last-write time moves while a writer still has it
  open, are not known [verify]. The builder's before / after check (exit 15) rests on that time: if
  it does not move, a read in the middle of a patch can pass the check, and opening the archive with
  full sharing is what is left.
- **The scan readings are not seen in a ship.** Each row rests on the sum rule (a cluster reads one
  rock's value times the rocks, Iron x4 = 17,080), which is [ref] (the Salvage readings' row in
  "Reference data: what a reader must know"). Also not known: whether a cluster someone has mined
  part of reads less; what a 1,700 to 3,000 "derelict" reading is when found; and the lone readings'
  values (a lone hull piece 2,000; a lone Legendary or Epic rock its bare value, Quantainium 3,170).
  A value read off the ship's scanner, in a screenshot or a report, settles each [verify].

**Star Citizen 5.0:**

- **What no 5.0 recording has shown yet:** the Liberator (two or four shield faces), the Golem OX's
  tractor view (its operator word), an accepted contract (the stream's tracked contract, the log's marker
  line and banner), a jump point, a station or a city as the place, and hull damage. Plan T1009's stage B0
  read the rest from the first whole capture (Dec 19, 5:37 to 6:26 AM, the Golem Teach's Special, Levski and
  Nyx I): what it corrected is [`DECISIONS.md`](DECISIONS.md) VW-68, the whole answer
  `.claude/scbot/notes/T1044/FIELDS-5.0.md` (git-ignored).
- **A 5.0 destination logged as a bare entity id is named by what was learned of it** (T1109, "A quantum target given as a
  number" below), built and not seen on the live page yet. Two things a jump with the page open settles: whether the stream
  names the stop or the target on the first leg of a route with a stop, and whether it names a gateway as the table does [verify].
- **The stream's alerts are built, not seen** (stage EA, Dec 19): no value in a capture has crossed a limit,
  so each of the ten has its first real lighting still to be read from a recording: the page line's
  `alerts` (`Vitals:warn`, `Fuel:bad`, `Missile:bad`) beside the reading. The hunger and thirst limits (25 and
  10 percent) and hydrogen's red (10 percent) are ours [verify: the game's own HUD levels are not read].
- **The band's DOORS and G-SAFE rows are built, not seen** (stage EP2, Dec 19). What the one door state stands
  for on a ship with ramps (any door, or all) is not known [verify]. It follows toggle A both ways within a second
  [seen, Dec 19, 4:58 PM, the M80].
- **The stream's lock state is not shown, nor judged** (the user, Dec 19, 7:40 PM: the page said UNLOCKED in amber with everything locked). `vehicle.state.doors.lock_state` stood still in
  every recording on 5.0, UNLOCKED on the M80, M60 and Pisces and LOCKED on the Golem, through toggle A's lock too [seen]. The model and the recorder keep it; show it again only once a recording has it
  change (`views._sx_doors`, DECISIONS TM-32).
- **The IFCS row shows the pilot's switches since T1083** (`views.IFCS_BAND` = G-SAFE and LIMIT): both lamps read the stream's `.enabled` (`g_safe_available`, `speed_limiter_available`), which followed three presses each of js2 16 and js2 13 within a second, off, on and off [seen, Dec 19, the recording of 2:07 PM]. CIG's comment on `.enabled`, "installed and can be toggled", does not say that; for the other ten assists it is not known whether theirs is a switch too. `.active` is whether the assist acts now: G-safe's goes off in a jump, a boost and with the engines off; the limiter's is on through a jump with the switch off [seen]. DOORS and the two lamps are still not seen on the user's own screen.
- **What the page showed before:** G-SAFE dark with the switch on in every quantum jump, in each boost and on the ground with the engines off; with the switch off the whole IFCS row went away (Dec 19, 2:14 PM to the end of the flight). LIMIT never. The Ship tab's Assists had `N/I` ("not installed") for both once switched off; they read ON or OFF by the switch now.
- **No assist is ever said to be "not installed"** (review T1084, Dec 20): `coupled_available` read False for one second in flight (Dec 19, 10:47 AM, the Golem) [seen], so `.enabled` False does not say it; the ten that are no rig switch show `.active` alone, ON or OFF, and `N/I` is gone from the model and the page. `cruise_available` reads False in the Golem, M80 and Pisces all the time [seen]: what that says is not known.
- **5.0 changed the login line (T1083).** 4.10: `<Legacy login response> ... User Login Success - Handle[...]`; 5.0: `<CLoginSession> [CompleteAuthentication] {success} Fully authenticated : handle[...]` [seen, all five 5.0 logs]. `events.LOGIN_RE` reads both. With no handle read no name is the user's (`state._mine`); until T1083 every name was. `State.handle_missing()` (in a world, no handle) is warned of once a session in the service's log (`service._handle_look`, "the user's handle was not found ...") and is a `Handle` line in `scdash.py timeline`'s summary.
- **5.0 adds a thirteenth seat record,** `SalvageTurret` (two boarded Ironclads, Salvage alone) [game]: no
  operator mode is in every record now, so a press on foot or in a seat whose record is not known
  reads "?".

**Waiting on evidence from play.** None of these blocks anything: each shows as "?" or is not used
until its evidence comes. `python dashboard/scdash.py record --checks` prints what each check has
gathered.

| Open | What settles it |
| --- | --- |
| The unit of a contract's `expected` and `deadline` figures, and whether the delivery window counts from the accept [verify] | Check K8, from two timed-out contracts that agree on the unit and on counting from the accept. An Architect then writes the unit into `briefs.hand.json` `units` and turns `views.DEADLINE_CHECKED` true in the same change; until then no time figure is worded and nothing counts down. |
| Whether a timed-out contract's `<EndMission>` line prints the time-out text (`recordread.TIMEOUT_REASONS`) or a key [verify] | The first such line in a log; if it prints a key, an Architect corrects K8's list. |
| Whether a held contract outlives a launch [verify] | Check K9, from the logs of two launches with a contract held between them. |
| `ACCEPT_BURST_S` (60 s): that a contract's first objective always comes within it of the accept [verify] | Check K13's notes; the constant is set from what the recordings show. |
| Which ship classes answer a spawn option's tags (`briefs.json` `classes`, "tags, unverified") [verify] | Check K14's notes; no view names a class until an Architect has read them. |
| What a hauling order's `max_scu` of 0 means (read as "no upper bound") [verify] | Check K5's notes: the SCU a recorded haul asked for beside its record's least. |
| Whether a haul prints every drop at the accept or one at a time [verify] | Check K5's notes; until then the manifest's `short` keeps a total from reading whole. |
| Whether "You have joined channel '<ship> : <owner>'" marks walking aboard [verify] | Check K15's notes; if it does, an Architect adds it as evidence of boarding. |
| The site of the 32 on-foot contracts whose search finds no site (a parent location or produced tags) [verify] | A further read of the game's files, when a family the user picks has such contracts. |
| That an interior type tag means indoors, and that a site group's faction is read rightly [verify] | Narrowed by the sites' review (Dec 6); the hand entries of `site_places.py` read the rest from the level data. |
| The med bed's surgery line [ref: another tool's parser] | The first log of the user's that holds one; nothing is built on it before. |
| What a race logs | A recording of one race, if the user flies one. |

Seen so far [seen, Dec 10]: K9's, K13's and K15's notes came up (one held contract named again by a
marker line, five accepts each followed within 1 ms by its first objective notice, five own-ship
channels joined before the pilot's seat); none settles its point yet.

## Module map

| File | What it does |
| --- | --- |
| `scdash.py` | Command line, run from the project root: `run`, `start`, `stop`, `status`, `replay`, `timeline`, `open`, `shortcut`, `install`, `uninstall` (the logon task, with `scdash/task.py`). `start` and `open` share `_ensure_running()`, which asks the scheduler to start the instance when the task is installed (`_through_the_task`); with the instance's terminal on, `open` hands the window a one-time ticket (stage 4b-C, `windowkey.write_ticket`). `HAS_CONSOLE` is read at import, before `__main__` points missing streams at the null device; `_Out` sends `open`'s messages to the console, or (none, under pythonw) to a message box and `data/service.log`. The game's LIVE folder comes from `config.live_folder()` alone (T248; `_live_folder()` until then), in one order (`--live`, config.json's `live`, `SCDASH_LIVE`, the repo's place): `_resolve()` (run, start, stop, status, open) and `timeline`, `replay` and `record` through `_live_for_logs()`, as do `open`'s profile check, the service's actions step and the window that follows the game; the force feedback service calls `config.live_folder()` with no settings (`SCDASH_LIVE`, else the repo's place: no `--live` and no config.json there). `LIVE_DEFAULT` is every `--live`'s help (T222). Only `screenshots/capture.py`'s wrapper `default_live()` calls `config.default_live()` itself (its `--live`, else `SCDASH_LIVE`, else the repo's place: it skips config.json on purpose). `test_live_folder.OneFunction` reads the code of every module under dashboard/ (not tests/, data/ or tools/) and fails on any mention of `default_live` (a name, an attribute, an import, a string), any use of the word `"live"` as a string (a constant or one built of constants: a key read by any method or subscript, a variable, a comparison, a `match`), any mention of `LIVE_ENV` or `SCDASH_LIVE`, `REPO_ROOT.parents` and `gamedata.LIVE`, outside a named allow list (`ALLOWED` in the test: `config.live_folder`, `config.default_live`, the messages that name the variable, the few places where "live" is another word, capture.py's wrapper and its call, and `reference/build_reference.py`'s `--p4k` default, which finds Data.p4k as tools/gamedata.py does); "live" as a key written (a dict literal, an assignment), compared with a mode, a `mode` parameter's default or `getattr(args, ...)` reads no setting and is let through. Each allowed place must still be found. It reads names, not values: a folder worked out through a name it does not know (a module's own copy of the repo's place under another name, say) passes it, and `EveryCallerUsesIt` and the order's tests are what catch a caller that drifts. A plain `timeline` reads the joystick list before the LIVE folder; `--list` reads only the folder. `record` (T220 stage R4: `recordread.command`; `--data`, `--live`, `--captures`; `--checks` runs the validator unless `--no-validator`; "The session recorder's reader"). `last` (plan T539 §5.6: `lastread.command`; `--list`, `--all`, `--json`, `--data`; "The closing state's reader"). |
| `scdash/theme.py` | The base color (stage A) and the light look (stage S1): `parse_base` (what `theme.base` and `--base` accept), `derive(base, look=DARK)` (the 13 derived color tokens: luminance fixed per token, hue and saturation from the base, a pale accent near a status color), the light look's record `LIGHT` (the dark one mirrored in contrast, `MIRROR_K`; its status inks are `fit(INK_Y, INK_C, hue)`), `SCHEMES` / `APPEARANCES`, `sheet(dark, light, appearance)` (the text of `/theme.css`: every token a `light-dark()` pair under the appearance's `color-scheme`, and its revision); pure. |
| `scdash/config.py` | Paths (`live_folder(settings)`, since T248 the one function for the game's LIVE folder: the `live` setting, which holds `--live` over config.json's, else `SCDASH_LIVE`, else the repo's place, through `default_live()`), read sizes, caps, the expected joysticks; the service settings `DEFAULTS` (with `window.browser` and `window.profile` for `open`, `window.with_game` and `window.close_after_game_minutes` for the service, `window.close_with_launcher` and `window.launcher_process` (stage L1, the second checked by `bare_file_name`), and `theme.base` and `theme.appearance`, `page.orientation` (stage S2: `ORIENTATIONS`, `page_setting`), and the twelve `terminal` settings (stage 4b-B; `TERMINAL_RULES` for its list, its path-or-null and its bounded text); `CHOICES` for settings that take one of a few words) and `load_settings(data_dir, overrides)`, which judges a block key by key, the theme too (a refused key takes its default with a note and leaves the others; an unknown key inside a block is noted); the one reader of `config.json` (`read_config`, with `config_signature` and `theme_setting` for the live look; its `doubled=` list, settings stage S3, gets every key written twice); stage 3's service constants (plan look, catch-up, the lock waits of a change and of the last save, the last save's write, user ops, the user block's other keys, the largest data file read, the damaged copies kept, error repeats, rig file bounds). Stage M2: `rig_input` (`{"enabled": False}`) and `rig_input_setting`, which judges the block alone and fails closed as `telemetry_setting` does ("The rig's inputs"). The session recorder (stage R1): `record` (`{"enabled": False}`) and `record_setting`, judged alone in `load_settings` and failing closed as `rig_input_setting` does ("The session recorder"). T207: `joysticks` (`{"expected": [...]}`, the MOZA pair `EXPECTED_JOYSTICKS` by default) and its judges, `judge_joysticks` (a list of at most `JOYSTICKS_MAX` = 8 entries, each `label`, `name`, `guid_prefix`: bounded, a prefix of 8 hex digits or null, labels unique; refused whole), `joysticks_setting` (the block judged alone in `load_settings`, one note per refused value), `expected_joysticks(settings)` (the service's list), `load_joysticks(data_dir)` (`timeline`'s), `default_joysticks()` and `is_default_joysticks()` (the MOZA pair keeps its words), `joysticks_refused(settings)` (a refused block is marked `"refused": true`, for the Preflight view's quiet line: review T210 N1). Stage EA: `alerts` (`{"stream": True}`) and `alerts_setting`, judged alone and failing closed, read when the service starts, not in the settings pop-up. |
| `scdash/winutil.py` | Windows-only calls, each with a fallback: `open_shared()`, `InstanceLock` (named mutex), `process_list()`/`process_table()` (pid, name and creation time from one `NtQuerySystemInformation` call, no handle to any process; Toolhelp as the fallback), `process_created()`, `below_normal_priority()`, `exclusive_address()`, `own_memory()`; for stage 4 `monitors()` (bounds, work area, primary, scale, in physical pixels, read on a per-monitor-DPI-aware thread), `app_path()` (App Paths in the registry), `message_box()`, `close_windows()` (`WM_CLOSE` to one process's visible top-level windows: the service's close of the window it opened, and since T452, at the RSI Launcher's exit, of the dashboard's browser found by its profile folder), `visible_window_count()` (stage L1: how many visible top-level windows some processes have, read only), in a block of its own after it (stage LW) `launcher_look()` (read only: one process snapshot and one `EnumWindows` pass: the game's and the launcher's processes, the launcher's main windows shown, the foreground window through the seam `_foreground_window()`) and `close_launcher_window()` (`WM_CLOSE` once to the launcher's main window when a fresh look finds it the foreground window, not minimized, of a process with the launcher's name, no game process running; the second and last caller of `PostMessageW`), in a block of its own after that (T452, DECISIONS TL-13) `profile_browser(profile)` (read only: the ids of the processes that own Chromium's singleton window for a profile folder, a message-only `Chrome_MessageWindow` titled with the folder; never 0, 4 or this process; called from `GameWindow._found` and, since plan T627, `window.app_identity` alone) and the wait's handle API, `open_to_wait(pid)` (`OpenProcess` with `SYNCHRONIZE` and nothing else, the one place `OpenProcess` is named, called from `window.EndWatch` alone), `new_event()`, `set_event()`, `wait_any()` (`WaitForMultipleObjects`) and `close_wait()` (the wait's handles are closed with it, never with the terminal's `close_handle()`), `boot_time()`, `desktop_folder()` (`SCDASH_TEST_DESKTOP` first), `startup_folder()` (`SCDASH_TEST_STARTUP` first; the logon task's fallback), `write_shortcut()` / `read_shortcut()` (the shell's ShellLink COM object through ctypes, no PowerShell; since plan T627 with the link's taskbar identity, `app_id`, set through the link's own property store, the only `SetValue` and `Commit` in scdash, after `check_app_id()`), in a block of its own after them (plan T627, DECISIONS WN-9) `window_app_ids(pids)` (read only: each visible top-level window's AppUserModelID through `SHGetPropertyStoreForWindow` and `GetValue`, COM opened and closed around the reads), `taskbar_pins()` (the pinned `.lnk` files, listed only; `SCDASH_TEST_PINS` first) and `show_window(hwnd)` (restore, then `SetForegroundWindow`: SC Guide's launcher's, called nowhere in scdash, the one place `SetForegroundWindow` and `ShowWindow` stand, `test_service.NothingEndsAProcess`), `current_user_sid()` (from this process's own token, through its pseudo-handle) and `account_sid(name)`; for stage 4b, in a block of its own at the end ("the terminal"): `pseudo_console_available()`, `pseudo_console()` (the console and its two pipes as descriptors), `resize_pseudo_console()`, `close_pseudo_console()`, `kill_on_close_job()` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` and nothing else), `end_job()` (`TerminateJobObject`), `job_accounting()`, `start_in_pseudo_console()` (`CreateProcessW` with the console and the job in the start-up attribute list), `wait_for_process()`, `process_exit_code()`, `process_in_job()`, `close_handle()`, `handle_count()`, `stored_environment_names()` (registry value names only), `PRIORITY_CLASSES`. Only `terminal.py` calls the functions that start or end anything (`test_service.NothingEndsAProcess`). T1243: `dashboard_look()`, whether the dashboard's window is minimized, covered or shown (read only), and `bring_back()`, which shows it again without the focus. |
| `scdash/window.py` | Stage 4's window: `find_browser()` (a named one, else Edge, then Chrome: App Paths, install folder, PATH; a bare name never in the current folder, a drive-relative `C:name.exe` not at all), `profile_dir()` (refuses a relative folder, one in the repo or the game folder, a browser's own profile; a `\\?\` prefix taken off first), `profile_in_use()` (Chromium's `lockfile`, not older than the Windows start), in a block of its own at the end (plan T627, DECISIONS WN-9) `icon_link()` (pure: the page's icon line for an `.ico`'s bytes), `app_identity(profile)` (the open window's taskbar identity, read only, never raising, fenced for the default folder under `FENCE_ENV`) and `taskbar_state()` (pure: `one`, `unpinned`, `two`, `closed`, `unknown`, with `status`'s whole `Taskbar` line), `placement(monitors, portrait, main, landscape, layout)` (pure: a centered window on the main screen, shaped by a flag, else by a forced Layout setting (T059), or a window lying wholly on the second display, `side_rect()`, and full screen), `command()` (the exact command line), `batch_problem()`, `launch()` (below normal, out of the caller's job, no console window), `describe()` (with `layout_note()`, T059), `opened_text()` (`describe()`, or `HANDED_TEXT` for a launch handed to a running browser, T098, or `ENDED_TEXT` when `ended_at_start()`: the started browser had ended by the end of the opener's wait, `LOCKFILE_WAIT`, with a code other than 0, T099), `needs_telling()` (whether `open` also puts its line in a box under pythonw); T647's `headless_module()` (`<repo>/tools/headless.py` loaded by its file, or the one already imported from it) and `seed_for_launch(profile)` (seed, read back, the reason or None, never raising), with `SEED_REFUSED` and `SEED_FENCED`; `open_window()` (the one way to open it: the opener lock, the decision, the seed of a profile not in use, the launch, ownership, `handed`; stage 4b-C: `ticket=`, asked for under the lock only when a launch follows, the address then `<url>#t=<ticket>`, `res["ticket"]` a yes or no), and `GameWindow` (the service's half: open with the game, close the window it opened; stage 4b-C, through its constructor: `ticket` handed on to `open_window`, `drop_ticket` for a ticket no launch carried, `hold` keeps a due close while the terminal is in use, `HOLD_SECONDS`, `status()`'s `held`; T059: `orientation`, the service's live Layout setting, for a window on the main screen; stage L1, in a block of its own at the end: `launcher_seen(pids, waited=False)`, the RSI Launcher's exit (since T452 the first look that finds none, DECISIONS TL-13) asking the dashboard's window to close once: the one `_found()` finds by its profile folder when the close is made (`winutil.profile_browser`, never stored; under the tests' `SCDASH_TEST_NO_GAME` never looked up for the default folder, nor for the user's real one however LOCALAPPDATA is set: `FENCE_ENV`, `profile_fenced()`, `real_default_profiles()`, line F), else the one it opened, else nothing (line L3); the line for a launcher with no window (`LAUNCHER_BARE_SECONDS`), `status()`'s `launcher` with `watched`); T452, in a block of its own at the end, after stage LW's: `EndWatch` (the wait on the launcher's processes: `watch(pids)`, `clear()`, `stop()`, `status()`; wait-only handles, at most `END_WATCH_MAX` (62); ids remembered at most `END_WATCH_REMEMBER` (256); one daemon thread, `scdash-launcher-end`, calls `on_end()` when the last held process ends; the process table alone decides the exit); stage LW, in a block of its own at the end: `LauncherWatch` (after a game quit read live in the log: a thread looking every `AFTER_QUIT_LOOK_SECONDS` for at most `AFTER_QUIT_WATCH_SECONDS`, `QUIT_FRESH_SECONDS`, `AFTER_QUIT_GAME_GONE_SECONDS`, `AFTER_QUIT_LINES`; the setting `window.close_launcher_after_quit` in `config.py`; made by the service's `_setup_after_quit` and fed by its `_quit_look`, in a block of their own after stage L1's) and `GameWindow.after_quit` (its `status()` as the `window` block's `after_quit`, its `stop()`). T215: after a close, `_look_after_close` looks every `CLOSE_LOOK_SECONDS` (1 s) until the window has gone (its process, or its visible windows through the seam `browser_windows`), at most `CLOSE_CHECK_SECONDS` (15 s), and its line says how long after the request. Stage R3: `on_event=` on `GameWindow` and `LauncherWatch`, the recorder's marks (window opened, close asked, held, closed, launcher gone, launcher post), each through the guard `_event` (a raise counted in `event_errors`) ("The session recorder in the service"). `close_profile(folder)` (plan T1194, Dec 28): the same find and the same WM_CLOSE for the commands `scdash.py close` and `tools/guide_window.py close`, which wait until the browser has ended; Setup runs both before it takes a part away. No process is ever ended. Tests: `tests/test_close.py`. `WindowWatch` (T1243, `GameWindow.watch`): the window during the game, said and brought back ("The window during the game" below). |
| `scdash/task.py` | Stage 4's logon task, for the commands only (the service never imports it): `task_name()`, `action()` and `task_xml()` (pure: the definition), `intended()`, `fields()`, `compare()`, `verify()` (the read-back, by value), `run()` (the one place `schtasks` is started; `SCDASH_SCHTASKS` is its seam), `exists()`, `create()`, `query_xml()`, `delete()`, `run_task()`, `left_alone()` and `another_checkout()` (which existing task of our name may be touched), data/task.json (`read_info`, `write_info`, `make_info`) and `autostart()` (`status`'s block) ("Stage 4: the logon task" below). |
| `scdash/terminal.py` | Stage 4b-A, the Claude terminal's program (no server, no page, no setting read): `find_program()` (`claude.exe` in the PATH's absolute folders, never the working folder, or a full path from the setting; `.exe` only, any case), `compose_brief()` (the note, an empty line, the brief: a plain file inside the root reached through no link, one name, at most 256 KB, UTF-8, no NUL), `DEFAULT_NOTE`, `command()` (CONTRACT's command line, with `lead` words for the tests; a best-effort refusal of approvals-off, other kinds of run and the options the dashboard sets itself; the settings are trusted as the user's own), `child_environment()` (pure: no `CLAUDE*`, `MCP_*`, `VSCODE_*` unless stored in the registry; `TERM`, `COLORTERM`; `ENV_DEFAULTS`, `CLAUDE_CODE_HIDE_CWD=1` and `CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false`, unless a stored name gives the value; and always `SCBOT_SESSION_KIND=dashboard`, which the SCBOT guard reads to label this session DASH, T105; DASH-N until `fa8c3d9`), `persistent_environment_names()`, and `Session`: one run of one program in a pseudo-console and a job, with a reader, a writer and a finisher thread ("Stage 4b-A" below); stage 4b-B, in a block of its own at the end: `key_bytes()` (pure: a typed text as UTF-8, or with `"key_records"` each UTF-16 unit at or above 0x80 as `ESC[0;0;<unit>;1;0;1_`; a lone surrogate refused) and `Terminal`, the part that decides (one per service, its own lock and a timer thread: the stream's status, at most one Session, when the program starts and ends, `terminal.json`, `busy()`) ("Stage 4b-B" below). Stage R3: `Terminal(..., on_event=)`, the recorder's marks (terminal on, terminal off, terminal started, terminal ended with `code` and `job_empty`), through the guard `_event` (a raise counted in `event_errors`) ("The session recorder in the service"). |
| `scdash/windowkey.py` | Stage 4b-C, the terminal's window key (standard library only): `write_ticket()` and `remove_ticket()` (`open`'s ticket: its hash and the time in `ticket.json`; removed when nothing was opened, only if the file is still its ticket), `WindowKey` (the service's half: `attach(server, stream)` reads `window.json` at the start, `make_ticket()` for a window the service opens itself, kept in memory, and `drop_ticket()` when that window's launch failed; `enter(ticket)` the route's answer: one lock from the read of a ticket to its use, a good one used up first, a new key whose hash goes to `window.json` (or, when that cannot be written, the old file removed; when neither, a 503 and no key: `_keep`) and to the server's guard, the old key's stream readers ended; five refused in a row drop both tickets), `cookie_name()`, `READ_FAULTS`. Its other halves: in `server.py` the guards `WINDOW_PRIVATE` and `WINDOW_CHANGE`, `window_ok()` (the cookie `scdash_term_<port>` once, its SHA-256 against `window_key_sha256`; fails closed), `ByteStream`'s `admit` and `end_readers()`, `serve_xterm()` and `page_csp(nonce)`; in `service.py`, in a block of its own after the terminal's routes, `_setup_window_key`, `_register_window_key`, `_terminal_enter`, and `PrivateFiles.remove` ("Stage 4b-C" below). |
| `make_icon.py`, `scdash.ico` | The shortcut's icon and its generator (Pillow, which only this script imports, inside the functions that draw): the ink-blue ground, the panes' corner brackets and a cyan segmented meter, each size drawn on its own pixel grid. Since plan T627 it also writes the page's icon line (`page_with_icon`, `write_page_line`: the one line of `web/index.html` starting `<link rel="icon"` becomes `window.icon_link` of the `.ico`, as bytes, line endings kept); `tests/test_identity.py` fails when the two differ. |
| `scdash/server.py` | The web server: `Server` (its file table `files`: the page's three `FILES` plus `rig_files()`, built once; registered routes), the request guard (`READ`, `CHANGE`, `PRIVATE`; stage 4b-C's `WINDOW_PRIVATE`, `WINDOW_CHANGE` and `window_ok()`: the window's key as the cookie `scdash_term_<port>`, its SHA-256 against `window_key_sha256`, failing closed), `Hub` (one event stream, with its own cap; `stalled`, T141: while it says True the stream ends and new ones get 503), `ByteStream` (stage 4b-B: a `Hub` subclass with its own `serve()`, the terminal's output in order: the first 16 KB and the last `replay_kb` kept, pieces under 4 KB joined so the bound holds in memory, one reader, `reset` / `out` / `live` / `taken`, the status beside the bytes; stage 4b-C: `admit`, the key looked at again when a reader attaches, and `end_readers()`), `serve_xterm()` and `page_csp(nonce)` (stage 4b-C, only with the terminal on: `VENDOR_FILES` in the table and a fresh style nonce in each page), `json_text()` / `encodable()` / `scrub()` (JSON that always encodes and parses; `scrub` and `_finite` stop at `MAX_DEPTH` = 64 levels, deeper becomes null, so neither can raise `RecursionError`), `json_depth_over()` (a depth check without recursion, for values read from a file), `_plain()` (no junction, link or other reparse point, and a file with a single name), `error_key()` / `remember()` (a repeating fault logged once). |
| `scdash/service.py` | The service: `Service` (life cycle, main loop, data files; stage 3: the plan look, the board, the changing routes, the user block and its late merge, the saves as snapshots, unmapped contracts; the base color: `Theme`, the live look `_refresh_theme`, `/theme.css`; the page's layout: `page_orientation`, `_take_page` (in the live look), `orient` in `_page_vars`, `service.page`; stage 4b-B: the terminal's settings, stream, deciding object and four routes, made in every live instance since stage S4-A (`_setup_terminal`; before, only with `terminal.enabled`), the switch `term_on` and `_take_terminal` ("Stage S4-A" below), `status`'s `terminal` block, the terminal ended first at the stop; stage 4b-C, in a block of its own after the terminal's routes: the window's key (`_setup_window_key`, the `WindowKey`; `_register_window_key`: `enter`, `window.json` read, the stream's `admit`, `serve_xterm`), and `GameWindow` made after the terminal so that it gets the key's `ticket` and `drop_ticket` and the terminal's `busy` as `hold` through its constructor, `PrivateFiles.remove`; stage 6b-B, in a block of its own: the game's stream, `readouts.Readouts` made only in a live instance with `telemetry.enabled` (`_setup_readouts`, the program file it looks for beside the followed log), the gate (`_ro_gate`), one sample a turn (`_readouts_turn`), the bridge's log lines (`_ro_bridge_turn`), `status`'s `telemetry` block, and `state.json` saved only when the state or the user block changed); T141, in a block of its own after `_server_gone`: the main loop's heartbeat (`_beat` at each turn and each read piece, the watchdog `_watchdog_run` / `_watch` and its verdict `_stalled`, `_loop_stalled` as the state Hub's `stalled`, `LOOP_STALE_SECONDS`, `LOOP_CONFIRM_SECONDS`, `WATCH_SECONDS`, `_wait`'s `WAIT_SLICE_SECONDS`, `status`'s `loop`; a start-up warning when the tests' `SCDASH_TEST_NO_GAME` fences the probe), `user_block_from_file()` (the block as stored, bounded), `ProcessProbe` with `fenced_game_name()` (T141: under the tests' `SCDASH_TEST_NO_GAME` a probe never looks for the real game's name), and with `fenced_launcher_name()` (stage L1: the RSI Launcher's name fenced the same way, `Service.launcher_process`; `ProcessProbe(launcher=)` gives its processes' ids from the game check's own snapshot, `launcher_pids`, which `Service._launcher_look`, in a block of its own after the summaries, hands to the window; T452: `Service._launcher_ended`, called by the window's wait on the launcher's processes, sets `_l_now` and `_wake`, so the main loop makes the whole process check at once, the game's change first, and the exit is never taken on a stale game state), `apply_user_op()`, `visible()` (a label's test), `shown_path()` (paths in `status`), `private_folder()` and `PrivateFiles` (the terminal's own folder, `SCDASH_PRIVATE` or `%LOCALAPPDATA%\scdash\instances\<hex>`, never through a link); settings stage S3, in blocks of their own: the settings pop-up's write (`setting_value`, `unwritable`, `settings_text`, `replace_if_unchanged` before `Service`; `_api_settings`, `_write_setting`, `_look_now`, `_theme_block` with `fixed` in it); clocks and the replay feeder, and the helpers the commands use to talk to an instance (`instance_info`, `probe_health`, `launch_background`). Stage M2, in a block of its own after `_telemetry_status`: the rig's reader and the operator mode (`_setup_rig`, `_rig_model`, `_rig_at_start`, `_rig_turn`, `_rig_condition_of`, `_rig_note`, `_rig_detail`, `_rig_status`, `_stop_rig`, `_join_rig`; `RIG_JOIN_SECONDS`, `RIG_LOG_LINES`, `RIG_PRESS_WAIT_SECONDS`), with one line each in `_run`, `_tick`, `_board_inputs`, `_build_board`, `_api_view`, `_next_wait` and `status` ("The rig's inputs"). Stage R3, in a block of its own (`_setup_record` to `_rec_status`, `page_projection`, `iso_ms`, `REC_OFF_WORDS`, `REC_LOOK_SECONDS`, `REC_KEYS_SECONDS`, `REC_EVENT_WORDS`): the session recorder's wiring: the switch read at the start and live (`_rec_take_switch`), the rig reader made again to follow it (`_rec_follow_reader`), the emits, open and close by run of the game with the tail, the marks of window.py and terminal.py (`_rec_event`), the stop and join, `status.record` ("The session recorder in the service"). T207: `expected_joysticks`, from the settings at the start, handed to the reader; a list other than the MOZA pair is said once in the log at the start ("preflight: the joysticks expected are ..." or "... the joystick check is off"). Plan T277 ("The dashboard without a game plan" below): the picks routes `POST /api/picks/ores`, `/api/picks/place` and `/api/picks/show` (stage P1), `GET /api/catalog` with the catalog built once at the start (`_build_catalog`, stage P2), and `board_hints`, what the service works out beside the state and hands to `board.build` as `hints`: T277's `last_seen`, the place suggestion (`last_seen()` over at most 20 session summaries, worked out at the start and at each session start by `_refresh_last_seen`, stage PR), and `catalog_rev` (stage P2); its other keys are the FW stages'. |
| `scdash/telemetry*.py` | The game's stream through CIG's bridge ("How the stream reaches the page" below): `telemetry_sdk.py` (`SdkReader`: the bridge as a child process, its check, its lines, its status), `telemetry_layout.py` (`scbridge layout`'s line as tables, and `sparse()`), `telemetry_readings.py` (the one table from the stream's names to plain readings, and the private paths that never leave it), `telemetry_auth.py` (the one reader of the game's settings file: `read_switches`, the telemetry switches and port, and `read_profile`, the attributes named; never its passphrase), `telemetry_facts.py` (the `telemetry-facts` command). Held for the service by `readouts.py`. |
| `scdash/actions.py` | The actions list's start-up step: `switch()` (`SCDASH_ACTIONS`, read once), `Step` (the record's rule, the builder run as a child on the `scdash-actions` thread, its exit code turned into the page's reason word, the record written), `serve()` (the route `GET /rig/actions.json`, rig.json's rules), `list_facts()` (the three facts taken from a list), `replay_block()`. Standard library only; the game's files are read in the child. "The actions list's start-up step" below. |
| `scdash/readouts.py` | The stream held for the service: `Readouts` (the gate: a valid announced port and the game running; `sample()` once a second; `status()`) and `clean()`, the whitelist model. Since stage M3 the rule of the payload's `verified` (the band key's ring until T221, which the page no longer draws, `DECISIONS.md` VW-10): `shown()` (the names of the readings the band shows, from `BAND`, the balance, QT's and VTOL's rows, the speed or the jump rule's six readings (`JUMP_RULE`: since T292, 2026-12-05, the limiter on and ESP off with the quantum drive's light lit, the engines powered and both shield flags off, seen to hold only in the recordings of 2026-11-27, 2026-12-04 and 2026-12-05, in three ships [seen, T292], where the short hops to a marker, which log no arrival, count as jumps by inference [inferred]; `jump` None, the speed's dash, when the pair holds and one of the other four is not sent; since T761, 2026-12-13, `Readouts` also needs the drive's mark at a spell's first snapshot: `JUMP_MARK`, `JUMP_EDGE_S` 2.5 s, `JumpMark`, the force feedback service's mark at the sampler's once a second, so Arena Commander's NAV with ESP off all flight reads no jump; `clean()`, one snapshot, stays the rule alone; over the 60 recordings with readings of Dec 4 to 13, 199 of the 200 PU spells that read a jump still do, the one not a boost with G-safe on on Dec 8, and Arena Commander's 3 none [seen, T761]), and, while the MODE cell draws a master word, `MASTER_FIELD`, or `MASTER_RULE` while `MASTER_RULE_CHECKED` is not True (True since T209, 2026-12-03: the rule's word counts as checked, its readings only where `BAND` draws them); `NEVER_SHOWN` never) and `verified()` (every shown name in `telemetry_readings.VERIFIED`, and `operatormode.CHECKED` while the cell draws an operator part). Stage B2 (plan T1009, 2026-12-18; `DECISIONS.md` TM-29): 5.0's own words first, the rules as the fallback: `_master` is `_master_field` (`MASTER_MODES`, STEALTH with them) or `_master_rule`, `_qt_jump` (`JUMP_FIELD`, `qt_state` TRAVELING) comes before the jump rule, and `JumpMark.step` follows the rule underneath; on the SDK path the ship part says which (`master_from`, `jump_from`, `master_spooling`, `operator`), and `shown()` counts `qt_state` alone for a jump the stream said. The only non-telemetry file that imports a telemetry module. The stream's text never reaches the page: a ship's name comes from the reference table, the log, or the fixed word "Ship". Stage R3: `Readouts.readings()`, the newest snapshot's readings dict, its withheld `vtol` and (T539) its `other` tree from one `latest()`, for the recorder's `tel` line ("The session recorder in the service"). Stage EM (plan T1049): `_stage_e`, `LIMITS`, `Warnings` and `level` ("The whole frame in the model"). |
| `scdash/sysstats.py` | T658 (stages S1, S2, S5; DECISIONS ST-11), the stats panel's sampler, standard library and `ctypes` only, no handle to any process: four sources, each alone (one that fails gives nulls, is closed and is tried again after 60 s): `CpuSource` (`GetSystemTimes`), `MemSource` (`GlobalMemoryStatusEx`), `GpuSource` (NVML) and `CpuPowerSource` (the Energy Meter counter); `read_settings` (the attributes the settings line words, of the game's `attributes.xml`, through `telemetry_auth.read_profile`) and `settings_parts`; the pure `level`, `limit_pair` and `build` (the `stats` event's data, `dumps` its one line); and `Sampler`, one thread `scdash-stats` that reads nothing while no page is on the state stream and publishes the event through `server.Hub.publish_side`. Wired in `service.py` by `Service._setup_stats` and the `_st_` methods: `_st_turn` hands it a snapshot of the game each turn, under the lock and with no I/O; `_st_apply` starts or stops its thread to match `stats.enabled`, outside the lock; `_st_block` is the message's `service.stats` (the switch, the limits' rows, `custom`); `_st_status` is `status.stats`. Shapes: `STATE.md`, "The stats event". Tests: `test_sysstats.py`, `test_stats_service.py`, `test_stats_limits.py`. The page's side is "The stats panel" below. |
| `scdash/riginput.py` | Stage M2, the rig's own buttons, read only; since stage H1 as USB HID devices (ctypes on cfgmgr32, hid and kernel32; standard library only): the backend interface `find(names)`, `buttons(key)` (a mask, `NOT_YET` or a failure), `release(key)`, `close()`, `fenced`; `HidBackend` (MOZA paths only, by the path's text; opened shared, read only; one overlapped `ReadFile` a poll, the newest report of the watched buttons' report id the state, the watched buttons' changes inside a batch handed on in order (fix round 1); the DLLs loaded at the first `find()` through its `loader` seam, every signature in `_SIGNATURES`; cancelled reads that never complete kept in `_LEAKED`, at most `MAX_LEAKED`; since stage H2 `foreground()`, the foreground window's process id through user32, loaded at the first look through the same seam), `FencedBackend` and `default_backend()` (the fenced one under the tests' `SCDASH_TEST_NO_GAME`), `RigReader` (the thread at `POLL_HZ` 20, lookups every `LOOKUP_SECONDS` while a device is missing, a baseline over `SETTLE_SECONDS` from a device's first state, rising edges of `WATCHED` into a queue of `MAX_PRESSES`, each with its poll's foreground look (stage H2: one look at a poll with an edge, none at any other), the backend closed once at its end; `start`, `stop`, `join`, `take`, `pending`, `status`, and for a measurement only `interval_stats()`) ("The rig's inputs"). `WinmmBackend` is gone (its code: `5f0e1d5`). Stage R2 (the session recorder), only with a sink (`RigReader(..., sink=, classify=, clock_ns=, say=)`): every button's press and release of both devices in report order (`HidBackend.record_all()`, `changes(key)`, `recorded(key)` giving `(words, axes, why)`, `axis_value(key, name)`; the span finder `_take_span` over one run of 128 bits, `RECORD_BUTTONS`, `_ALL_BUTTONS`; a backend without `changes` gives its masks' edges), the settle window's `held` line, `found` and `lost`, axis spans (`AXIS_QUIET_SECONDS`), `rigstat` (`RIGSTAT_SECONDS`), the mute (`MUTE_EDGES`, `MUTE_WINDOW`, `MUTE_QUIET`) and the rate bound (`RECORD_BTN_RATE`), the stamps (`REPORT_NS`), `fg` a word from `classify` (`FG_WORDS`), all in `_Recording`; the recording's three functions in `_RECORD_SIGNATURES` (looked up at the first open with a sink); `take(with_seq=True)`; `status()["record"]` and `say_once` (`LEARN_FAULT`, at most 50 kinds). Without a sink the reader runs as before ("The rig's inputs", "The recording (stage R2)"). `HidBackend(watched=, loose=)` and `unwatched(key)` are the force feedback service's alone (plan T1220, Dec 29): the dashboard gives neither, so its two devices are checked in full. |
| `scdash/recorder.py` | The session recorder's writer (T220's design; stage R1, "The session recorder" below): `Recorder(data_dir, log, clock, mono_ns)` with `emit(kind, mono_ns, fields)`, `open(why, head_fields)` and `close(why)` (each only an append to a deque under its own lock: never blocks, never raises), `stop()`, `join(timeout)`, `status()` (`open`, `file`, `lines`, `bytes`, `dropped`, `errors`, `refused`, `wakeups`, and since T539 `closing_written`) and `closing()` (T539: the closing state as last written); the writer thread `scdash-record`, started at the first `open()`, the only code that touches `data/record/`: one JSON-lines file per run (`run-<UTC ms>Z[-n].jsonl`, `O_EXCL`, never through a link), every line judged by its kind (`RIG_FIELDS`; the reading whitelist `TEL_*` and `keep_readings`; the page's `_page` with `PAGE_KEYS` and `BAND_KEYS`; the service kinds' `_generic` with `KEY_RE` and `WORD_RE`; `PATH_RE` for words and page texts), `tel` and `page` as changes with a keyframe, `sync` lines, the bounds and the rotation, `index.json` through `atomic_write`; since T539 every reading of the table as a value (`TEL_BALANCE`, `TEL_STEPS` with `_stepped_moved`, `TEL_CIRCLE`, `TEL_MAX`) and the `other` tree's numbers and flags under `o.` names (`keep_other`, `OTHER_*`, `TEL_OTHER_STEPS`), and the closing state (`_start_closing`, `_take`, `_end_closing`, `_read_last`, `_save_last`, `_append_closing`, `_cut_closings`; `last.json`, `closings.jsonl`, `RECORD_LAST_SECONDS`, `LAST_MAX_BYTES`, `CLOSINGS_MAX_BYTES`, `RECORD_CLOSINGS`, `KEEP`); the constants `RECORD_TAIL_SECONDS` to `RECORD_MAX_AGE_DAYS`, `RECORD_WRITE_SECONDS` (the beat), `RECORD_FAILED_WRITES` and `RECORD_COMMANDS`. Standard library only; `service`'s helpers are imported inside the writer's functions, so that the service can import this module (it does since stage R3). Since stage RC1 (ruling U126) `PAGE_KEYS` holds 29 keys: the twelve contract and cargo keys (`held`, `pinned`, `obj`, `ended`, `tally`, `brief`, `site`, `manifest`, `trades`, `bought`, `cards`, and `run`), counts, bools and the board's own words only; `PAGE_FIELDS` (40) held. Since stage B2 of plan T1009 the kept readings take in 5.0's numbers, flags and states (`qt_*`, `operator_mode`, `game_state`, `menu_open`, `armistice`, `crime_stat`, the ten `debug_*`), never a text (R-B3). |
| `scdash/recordread.py` | The session recorder's reader (T220 stage R4, "The session recorder's reader" below): `recordings`, `find_recording` (a name or a piece of one, an exact name or stem first, the newest by default), `read_index`, `Recording` (one file read whole: its lines in `m` order, `problems` (a torn last line, unreadable lines, lines of the wrong shape (`SHAPES`), no head, no end with the index's `why` (only the writer's words, `INDEX_WHYS`, else "other"), each clock step), `steps`, `wall(m)`, `place(walls)` (a log's times in order), `to_m(wall)` (a capture), `covers(wall)`, `length_ms`, the series `tel` and `page` (band keys as `band.<k>`) that `value_at` and `changes` walk, `presses` paired with their releases, `orphans`, `axes` and `mutes` with `cut`, `rules`, `resets`, `masters`, `svcs`, `logs`, `held`, `found`, `lost`, `rigstats`, `drops`), `log_for` (the matching Game.log or backup: by the recording's `log` lines, else by time), `log_entries` (`timeline.run` cut to `LOG_FIELDS`), `captures` (Game Bar names, `CAPTURE_RE`, `TITLES`), `entries` (the merged timeline), `capture_context`, `stats`, `render_list`, `render_text`, `render_checks`, `as_json`, `command` (what `scdash.py record` prints; `tz` for the tests; `validator` for item 28), `vtol_history` (the classes whose VTOL reading went out in earlier recordings), `run_validator` and `parse_validator` (item 28: `tools/validate_actionmaps.py` as a child process, no window, 30 s, its counts line and NOTE alone kept), `SVC_WORDS`. `TEL_SHOWN` (the 44 readings a TEL line shows without `--all`: the writer's names before plan T539, fixed; `entries(..., all_names=)`). Read only. Since stage RC1 part R the log is read by `_FactReader` (the facts of `LOG_FIELDS`' new kinds, from the state before and after each event) and `SHAPES["page"]` knows RC1's keys; `PLAIN_HIDDEN` keeps "objective upserted" out of the plain printout (review T591 G1). Since stage RC2 the facts of checks K8 to K15 are `K_FIELDS`, kept only in the checks' log (`log_read`'s third value), with `TIMEOUT_REASONS`, `_log_before`, `_tracker_now`, `load_briefs` and one new printed kind, `channel_joined` ("The session recorder's reader" below). |
| `scdash/recordcheck.py` | The checks (T220 DESIGN §7, §8; "The session recorder's reader" below): `BINDINGS` (21 controls against their readings; `confirmed` False on Flight Ready; `differed_ok` False on boost), `preconditions` and `unseen` (DESIGN §7.2's shared preconditions, the window observed whole), `guard` (T262 R10: a power-plant change or a master flip near a press, `OWN`, `GUARD_WHY`; round 3: from `SLOW_MS` before it, and `SLOW`, `SLOW_WHY`: a press of power off, Flight Ready or the NAV key that long before), `muted` (a listed control muted near a press), `evaluate` (§7.2's verdicts, on the recording's clock; a press of the same control again inside one window by T262 R5), `no_change` (what a no-change verdict needs: T262 §1, the watch to `WATCH_MS`; the rule's `nochange`), `watch_why` (T262 R9: the page fresh and the recording unbroken to `FRESH_GUARD_MS` past a moment, for every verdict that rests on a reading not changing), `Context` (one recording, its log and captures placed on its clock, `master_series` by `readouts._master`, every listed press evaluated, `taken` for item 21(a)), `CHECKS` (the 54 items: the 28, U1 to U13, M1 to M13, each `bucket` as §8), `run_checks` (with `validator` for item 28), `rollup` (a toggle agreed only both ways), `binding_verdicts` (§7.3, with `note`), `covering` (a capture of the game's window covering an ask's moment), `knob_skips`, `knob_unjudged` (`KNOB_SKIP_CONFIRMED`), `flips` (T262 R6: each master flip, judged or not, explained or not; `FLIP_NONE_MS`), `unexplained_flips`, `flips_unjudged`, `stays` (spells in one vehicle, begun inside the recording or not), `vtol_went_out` (the classes whose VTOL reading made an outgoing move, the ship powered at both values: `_vtol_moves`, `_outgoing`), `vtol_stats`, `stats_extra`, `moment_after`, `word_after` and `page_why` (a page word is read only when page lines exist and the page was fresh with the band drawn then: M1, U3). Since stages RC1 and RC2 `CHECKS` has 69 rows: the checks K1 to K15 after M13 (`k1` to `k15`, bucket "Auto"), each reading the page within `K_MS` of its log moment, asking `unseen` first and then `k_why`, and `not yet` on a recording without RC1's keys (`_rc1`); K7 reads the pin on the pinned contract's own block (`_pin_read`, `LEAD_VIEWS`, `OWN_VIEWS`). A K name is a check, not plan T539's stage (ruling U117). Stage B2 (plan T1009, DECISIONS TM-29): `not_ours(ctx, rule)`, the changes of a rule's reading with no rig press in the `WINDOW_MS` before them (a Stream Deck key, the keyboard, a game default): evidence lines after the rule's press lines and `Context.not_ours`, never a verdict. |
| `scdash/closing.py` | The closing state's fold (plan T539 §5.4), pure, standard library only (`math`, `re`), importing nothing of the service: `Closing(base)` with `take(line)` (the eight rules in its docstring: `head`, `tel` while running, `page`'s `PAGE_ITEMS` as `page.<key>` while running, `svc` "game gone" stopping all and the fold, "game appeared" / "service started" running it again, `end`; never raises), `items(at=None)` (`{name: {"v", "t", "s"}}`: a stopped item with the time it stopped, a held one with `at`, by default the last line's `t`; since stage K2 `s`, since when the value holds), `glance(items, recording)` (stage K2: the page's few figures, or None; "The closing state on the page"), `recording()` (`name`, `start`, `tz`, `game_gone`, `end`, `why`), `set_name`, `as_dict(written_ms)` (the object of `last.json`, items in name order) and `changed`; `load(obj)` (a parsed `last.json` judged, each bad part dropped alone; `({}, None)` for anything else), `merge(a, b)` (per name the newer `t`, equal: b's), `fold(lines, base, name)`. Bounds: `MAX_ITEMS` 1024 names (a new name past it replaces the oldest carried name not seen, review K1 F1), `MAX_TEXT` 120, `NAME_MAX` 160, times and int values within 2**53; `full` counts only as the int 1, a bool is never a count or a time. `NAME_RE` is a copy of `recorder.NAME_RE`'s pattern (a test holds them equal). The writer (`recorder.py`) and the readers (`lastread.py`) share it, so `last.json` and a fold of the recording agree by construction. Tests: `tests/test_closing.py`. |
| `scdash/daylight.py` | Plans T1108, T1144: day and night on every planet and moon that turns. The sun's math (pure), `Sites` (places with a position on the ground, from the names table's `local` or daylight.json's `places`; its `grounds`: a place's own `land` in locations.json stands before `lands`, and the catalog has `g`, `t` (1 stand, 2 can grow) and `m`; a new ground word must be in `LANDS`, or the page shows none), `Sightings` (data/daylight.jsonl), `judge` (each body's clock, by its own sightings alone), `jobs` (each active contract's site, by its map marker: T1119), `block` (`board.daylight`), `view` (the Daylight section's model), `catalog` (`GET /api/catalog/daylight`), `listing` and `local_time` (`scdash.py sun "<planet>"`), `picked` (its `--region`, `--halls`, `--hostile`, `--ground`), `spread` (which 60 of a long list are shown: the first of each region in turn, in the list's own order), `at_local`, `local_listing` and `hour_of` (`--local`, T1178). Shapes: STATE.md, "`daylight`". Tests: `test_daylight.py`. |
| `scdash/killtargets.py` | T1138: was the target of a guild's kill job ever made, and (T1186) a generator job's generators? One `Targets` or `Generators` per contract, fed by the state's objective lines; the evidence for their times is at its top |
| `scdash/guildjobs.py` | The Mercenary Guild jobs' strategy (plan T1127): cleans `reference/guild_jobs.json`, makes `board.guild` and the bytes of `GET /api/guild` |
| `scdash/lastread.py` | `scdash.py last`, the closing state's reader (plan T539 §5.6; "The closing state's reader" below): `read_last` (`last.json` through `closing.load`: missing, a link or a second name, unreadable), `read_closings` (`closings.jsonl`, the last line of a name winning), `find_summary` (the session summary in `data/sessions/` whose `start` is within 60 s of one of the recording's `log` lines' `first`, the newest first, and that did not end more than 60 s before the recording began), `summary_part` (the log's part, texts cleaned), `gather` (the data: `recording`, `items`, `summary`, `problems`, and since T555 `vtol_moved`), `vtol_moved` (T555: the classes whose VTOL word changed within one stay of the lines read), `render` (the text), `list_rows` and `render_list` (`--list`), `command` (`(text, exit code)`; `tz` and `now_ms` for the tests). Read only; console only. Tests: `tests/test_lastread.py`. |
| `scdash/operatormode.py` | Stage M2, the operator rule, pure; master- and seat-aware since T218 and its fix round T252: worlds per open point (`LIST`, `KEEP_ON_SWITCH`, `TOGGLE_BACK`, `SCM_RETURN`, `TOGGLE_ENTERS`, each None until settled), per seat record and per master while it is not known, "?" where they disagree: `step()` and `master()` (the events in its docstring), `Tracker` (`press`, `master`, `reset`, `outside` (stage H2: a press made while another window is in front, as `reset`, the master word kept), `seat`, `state` (the rule's whole model), `model` (the board's part, `{"operator", "laser"}`)), `CHECKED` (True since T209: the user's flight of 2026-12-03, the mode knob; the missile toggle not settled, task T216), `TOGGLE_REPORTED` (False: the toggle's GUN/MSL flip not yet reported; `test_readouts` fails when MAIN enters `VERIFIED` while it is False, review T212), `LASER_TRACKING` (False, Q7) and `LASER_START` (unset). Stage B2 (plan T1009): `STREAM_WORDS` and `stream_word` (5.0's operator modes in the dashboard's words; FLIGHT and COMBAT both GUN until a 5.0 recording says [verify]) and `Tracker.stream(word)`, called each turn by `_rig_turn`: the game's word is the model's while it is sent, the rule runs underneath (`state`), `source` says "stream" or "rule". Named so because `operator.py` shadowed the standard library's `operator` for any Python started in `scdash/` (seen 2026-12-02). |
| `web/` | The page: `index.html` (the frame `.stage` around `.app`, the regions, the icon sprite, the switcher and the settings gear in the strip's last cell, the desk panel, the fit note and the settings `<dialog>` outside the frame; it links `/theme.css` after `/style.css`), `app.js` (the stream, the one-second timer, the strip, the alerts, one renderer per view in `RENDERERS`, the fit, the rig reference section, the desk panel, `request()` / `window.scdash.post()`, `applyTheme`, the frame's `applyPage`, `writeFitNote` and `drawnScale()`, the settings pop-up's block: `openSettings`, `renderSettings`, `fillSettings`, `sendSetting`, `windowWords`), `style.css` (the design system, every view's arrangement and the rig section's, every page-level query a container query on the frame `page`, and the fit of a forced layout; its `:root` colors are the default base's and the fixed tokens; since plan T277 the design's `picks.css`, taken in whole). Since plan T277 `app.js` also holds the ore table (one component, `otab*`, fed by a column list, `ORE_TABLE`), its two homes and its draft (`pk`), since stage CB2 part B1 the contract table (the same component over `CONTRACT_TABLE`, its state `ct`), since stage CG2 part B1 the goods table (the same component over `GOODS_TABLE`, its state `gt`: a layer, kind "goods", opened by `gtOpenTable()` from "Picked"'s button "Goods table"; the catalog `GET /api/catalog/goods` held by `picks.catalog_revs.goods`; the here line and the filters "Sold here" and "Bought here" by `picks.goods.here`; no door and no table without a `picks.goods` group or a `goods` key in `picks.catalog_revs`; since part B2 its other ways in, Cargo's quiet "Goods table" in the head with nothing else on the view (no contract, no trade, no card, no buy-here) and the same control in buy-here's head, both through `gtFromView` and only while `picks.catalog_revs.goods` is not null (`gtCatalogNamed`; the service sends it null before the catalogs are built and when the goods catalog could not be), and "Picked"'s GOODS group whole (`goodsGroup`: the keys, `text`, the left-out line, "Goods table", Clear as the group sent with `[]`, and part A2's switch through `cgSwitchFor` while `can_switch`)), since stage AC3 part T the blueprint table (the same component over `BLUEPRINT_TABLE`, its state `bt`: a layer, kind "blueprints", opened by `btOpenTable()` from "Picked"'s button "Blueprint table"; the catalog `GET /api/catalog/blueprints` held by `picks.catalog_revs.blueprints`, fetched when the table is shown and the page holds none or the rev names another, never again after a failure but by "Try again"; the filters the kind (All, the four kinds some row has, Other), the name search (one input an opening, `bt.find`: a draw keeps its focus, text and caret, its keys reach no other handler, a letter redraws the heads and rows only, `btRows`) and "Has a contract family", all on all at every opening; at most `picks.crafts.max` (4), the fifth refused in its row with the spec's word `most: "Four"` (a spec without `most` reads "Six"); no door, no group and no table without a `picks.crafts` object) and "Picked"'s BLUEPRINTS group (`blueprintsGroup()`, after the goods group: the names, `text`, "Not in the blueprint table" with `left_out`, "Blueprint table" and "Clear"), since stage AC3 part V the Crafting view (`vCrafting` and its `crf*` helpers; picked by hand only: `crafting` is in `VIEW_LIST` and `plan.VIEWS`, and no rule chooses it; the model is `views.crafting_view`'s, every word and figure drawn as sent: the cards, full with one or two and half cards exactly from three (`.bpcs--half`), each its head, its needs (a need with `alt` true drawn as a choice: the ring, the tag "A choice" and its title), FOUND and REFINE, "Quality moves", FROM and the two actions; a kind of line leaves every card at once at `CRF_CUT`'s levels (REFINE 2.9, FOUND 2.8, "Quality moves" 2.7, FROM's rows past the first 2.6, the whole FROM 2.55, a card after the first 2.1, counted on "+N more picked"); `table_missing` the empty block; `nothing_picked` the blueprint table in the view's place (`bt.viewRoot`, `btViewOpening`, `v--table`, no Back: `btTop(inView)`; the desk panel's door then opens no second table, `btFromPanel`); "Pick its ores" (`POST /api/picks/ores`: the message's own `picks.ores`, then the card's `pick_ores` not among them, while that stays within `max_ores`; past it the words "Pick its ores in place of yours" and the card's alone; disabled when every ore of the card is picked) and "Start a timer" (`POST /api/timers/add` with the card's name and `timer_min`; its words carry `time`); a FROM row opens the contract table with its family's row first (`ctOpenTable(view, family)`, below); the head's quiet "Blueprint table" opens the blueprint table as a layer (`headBlock`'s tool "blueprints", only with a `picks.crafts` group); `writeMoreOne` counts, in a `data-more-scope` that holds others, only the rows whose nearest scope it is, as a card's FROM and needs sit inside the cards'), since stage AC3 part L Now's `health` and `crafts` and Idle's `fleet`, each drawn only when its key is there (an older service's views draw as before): the injury line is Combat's own (`healthLine`, which `vCombat` calls too), on Now a block of its own right after the top row (`.now__health`, `data-cut` 3.1); the craft lines (`nowCrafts`, `craftLines`, `craftKind`) are lines of the "Picked" block (the icon `doc`, one line, whole in the title, then "+N more" with the model's `more` alone), one kind (`data-group` "crafts") at 6.7 that is also `data-fresh`, so it comes back only when nothing more important stays dropped; with no ore or place picked the block holds them alone, with no "as of", and is the kind itself, so it never stands as an empty head; the fleet block (`fleetOf`, `drawFleet`, `.fleet`) between "Last known" and the bottom row: a row's mark by `state` (check, x, ship; the titles "Retrieved", "Destroyed", "Seen"), the ship on one line, the text on at most two (never cut: the time is its end), no row toned, rows past the third (`FLEET_FOLD`) at 3.5 and rows 2 and 3 at 2.5, under "Last session" (the user's choice of Dec 10, 7:36 PM), the last first, counted on "+N more" with `more`, the head and the first row (`FLEET_KEEP`) never; while it is drawn "Last session" leaves out its "Ships" entry (the user's answer of Dec 10), the place chooser (`placesDraw`), the desk panel's Picked (`renderPicked`), the picked-ore cards (`oreCard`) and the other views' new blocks, and since plan T539 stage K2 the idle view's "Last known" block (`lastKnown`, `drawLastKnown`) and the strip's hand-over (`roHandOver`, `roBalKey`), and since T552 the cards' and the open row's MODULES line (`modWords`, `modValue`, `oreMods`) ("The page", "The dashboard without a game plan on the page"). No framework, nothing from outside. |
| `config.example.json` | Every setting with its default and an explanation; copied to `data/config.json` to change one. |
| `scdash/tail.py` | `Follower`: each poll opens the log, compares its first line, reads past the saved offset in pieces of at most 1 MB, closes it. Holds a partial last line; cuts lines over 64 KB. Part adapted from CSR. |
| `scdash/records.py` | Line to `Record`: fixed-width time, level part, tag; joins continuation pieces; the one cheap table lookup that drops most lines. Part adapted from CSR. |
| `scdash/events.py` | Record to typed event, one kind per marker; the key table; `EventParser`; `session_id()`. Several line patterns and the notice cleaning adapted from CSR. |
| `scdash/state.py` | Events to state (`State.apply`, `build_state`), `clock_facts(state, now)`. Part adapted from CSR. Since T207 `State(names, ref, joysticks=None)` holds the preflight check's devices (`expected_joysticks`, never in `to_dict()`); `match_joysticks(joysticks, expected)` (one listed joystick per entry at most, augmenting paths, a free joystick taken first; the MOZA pair's match as before), `expected_of(state)`, `JOY_OFF_TEXT`, and the word helpers `_and`, `_all_of`. T215: `place_word(code, short=False)`, a location code in words (a parked ship's marker by the ship this state saw at its id, "your parked Anvil Liberator"), used for every feed text, `to_dict()`'s and the summary's place names, the views' place names (`views.alone` gives it a capital where it stands alone) and the downed alert; and the refinery kiosk's answer (`refinery_result`), tied to the newest request only, when it has no answer yet and is at most `REFINERY_ANSWER_SECONDS` old (never an older one: a doubled answer would turn a sale into a refusal, review T224): a refusal is kept in the row's `result` and changes that request's feed line in place. Plan T277: `stay` (stage P1), the unbroken time at one place key, `{"place", "t", "docked_t"}`, whose `docked_t` is its arrival, a landing made in play (`_arrive`; a log-in at a station, a return from the menu and a respawn are none), ended when the location is left, when the user leaves the world and at every respawn (which starts a new one at its own time); and `mined_t` (stage PR), the event time of the session's first mining evidence, never moved once set ("The dashboard without a game plan" below). Stage CB1 (ruling U83): `tally_recent(n=3)`, copies of the tally's rows at crippled or more (`{"t", "class", "level", "side"}`, one row per vehicle at its highest level, with the time of the line that raised it), the newest first, at most `n`; never in `to_dict()`. T555: `_drop_far_body(code)`, called where `_arrive` sets a location, drops `body` (a physics stats block's planet or moon) and `near` (a terrain line's) when the place is in another star system by the location table, and `_respawn` drops either when read before the death, as it does the location; `tests/test_stale_body.py` over `tests/samples/stale_body/nyx_respawn.log` (the Dec 9, 2:40 PM session's lines, sanitized). |
| `scdash/names.py` | `LocationNames`: display names from `reference/locations.json` (owned by another agent), raw code when unknown, a fixed name for the codes made per mission or player (`DYNAMIC_NAMES`). T215: a parked ship's marker, `UnattendedVehicleMarker_<id>` (`MARKER_PREFIX`), is "your parked ship", never its id, and `marker_vehicle(code)` gives the id of the vehicle it stands for (its own less one, a pattern read from 38 log-and-marker pairs), which `State.place_word` names. |
| `reference/` | Generic game data, generated by `reference/build_reference.py` from the installed game's files (`--check` says whether it is current; a run takes about a minute and peaks near 520 MB). `<name>.json` is output only, `<name>.hand.json` is the only place anything is typed. Tables: `locations` (codes, names, positions), `resources`, `ores` (each cluster preset's `clustering`, and `alone`: the reading of a ship rock that does not always cluster), `salvage` (since T063: what the same placement presets put out for salvage, and the readings a scan can give at each spot of `ores`; no hand file), `refineries` (yields, and `places` with a refinery), `controls` (per operator mode, from the card tables), `ships` (classes as the log prints them, cargo, the fleet's jobs), `contracts` (kind, view and on-foot or in-ship per contract; **`_meta.lookup` is the order a reader must follow**), `shops` (kind, and a place only when the name is unique to one), `mining` (plan T544: the Pitman laser, the 29 ship mining modules, and per ore the default module pair, the pairs to change to when a rock reads impossible with how much heavier a rock each breaks, and a gadget note; the rule's constants are in `mining.hand.json`), `daylight` (plans T1108, T1144: per planet and moon that turns, the hours of one turn and the direction of its sun from the game's files, and the angle a turn starts from, by the body, from `daylight.hand.json`; and in `places` where the landing zones and outposts on its ground stand, in the body's own frame; 27 bodies, 523 places, Nyx I's own in `locations.json`), `guild_jobs` (plan T1127, stage D: every hostile named site of Nyx I with its size, the size of each turret, generators, guard spots and our rating per kind of step (`rate_site`), and the Mercenary Guild jobs' words from `guild_jobs.hand.json`). Two tables here are not this script's: `crafting.json` (plan T277 stage PC, what each ore crafts) is written by `python tools/guide_catalog.py dashboard`, and `blueprints.json` (stage AC1, one row per player blueprint) by `python tools/guide_catalog.py blueprints`. Prices are built too but live in the git-ignored `data/reference/prices.json`; only `--fetch` (UEX's prices) and `--fetch-pay` (SCMDB's pay estimates into the git-ignored `data/reference/pay.json` and `data/reference/scmdb/`, joined by internal name; nothing written under its floor of 95 % of the calculated contracts; DECISIONS DP-11) go online. Loaded sizes after `json.load`: ships 1.1 MB, contracts 2.3 MB (1.2 MB slimmed), shops 0.3 MB, prices 1.0 MB. `scdash/refdata.py` loads the second-round tables, each when first needed. Each table's caveats: "Reference data: what a reader must know" below. |

| `scdash/refdata.py` | `RefData`: loaders for the second-round reference tables, each read when first needed and kept slim (contracts by the lookup order in `_meta.lookup`, ships, shops, resources, controls, ores, salvage, refineries, and prices when the git-ignored file exists, or the file the environment's `SCDASH_TEST_PRICES` (`refdata.PRICES_ENV`) names when it is set and not empty: only the tests' `Instance.spawn` sets it, T368). About 2.5 MB in all. `spot_scan(spot)` and `salvage_scan(spot)` (T063) are the scan readings lists' lookups, cached per spot: salvage.json read slim is about 110 KB (146 KB peak while read, 3 ms, 2026-12-01), and `spot_scan` over all 79 spots 15 ms. The Salvage view now loads the ores table too, to find its spot (`views._spot`). Plan T277: the pick lookups (`ore_pick`, `spot_info`, `spot_by_places`, `spot_by_body`, `mining_spot`); the one index of the slim ore table that the catalog and `mining` read (`ore_names`, `spot_keys`, `ore_spots`, `spot_mix`, `ore_reading`, stage P2-fix); `system_planets` and `planet_moons` (stage PG); `best_refinery`; the price table's only readers, `price`, `best_prices`, `best_price` (the first entry of `best_prices`) and `pays_most` (stage P3-fix: no view reads prices any other way, and a price is dated by its own row); and `crafts(ore, card=False)` (stage PC: `reference/crafting.json` worded for the catalog's rows and for a Mining card, read at the service's start). Plan T442 (Dec 7): `ship_fit(name, cls)`, the one name rule for ships (2 for the class's own name in `ships.json` by `names.norm`, else `words.fit`), which the state, `rules.same_ship` and `views._seat_ship_name` ask; and the fleet's source, settled in `__init__` into `fleet_file`: `RefData(fleet=<path>)` reads that fleet file, `fleet=refdata.OWN_FLEET` the table's own `fleet` block, and the default the file the environment's `SCDASH_TEST_FLEET` (`refdata.FLEET_ENV`) names, else the table's block; a fleet file that cannot be read, or has no `fleet` object, gives an empty fleet and `"fleet (missing)"` in `loaded`, never the table's block (`DECISIONS.md` BP-14). Stage CB1 (Dec 8, ruling U83): `stock_fit(cls)`, ships.json's `fit` for a class (found as `ship()` finds it, a new object each call, None for a class the table lacks or a row without one; never in `ship()`'s dict, which reaches the state's snapshot). The slim ship table keeps each `fit` frozen as the brief table freezes its objects, rows with equal fits sharing one object (169 over 1,008 rows): about 156 KB more once the ship table is read, which the service does not do at its start. Its hook keeps a mount (an object with a `size`) as it is, because the cargo-grid rule (an object whose values are all numbers) would make it None. And `family_contracts(key, up_to)`: with `up_to`, exactly the rows `family_span(key, up_to)` covers (`_span_names`, the one selection `family_span`, `family_group` and `family_contracts` read). Stage AC1 (Dec 10): the blueprint lookups `has_blueprints`, `blueprint`, `blueprint_keys` and `families_awarding`, over `reference/blueprints.json`, read at the first of them (STATE.md, "The blueprint catalog"). Stage EN (Dec 19): `ship_weapon(name)`, over `reference/ship_weapons.json`, read at the first lookup. |
| `scdash/catalogs.py` | The contract and goods catalogs (stage FW3), each built once per service run and served whole. Since stage CB1 (rulings U83, U86, U89) also the Combat view's picked-family card, `family_card(ref, key, up_to)`: every figure over `RefData.family_span(key, up_to)`, worded by the functions the catalog's row uses (`_family_words`, `pay_cell(fam, ref, up_to)`, `scale_cell`, `group_word`, `site_cell`), so a card and a row never differ in a word; it sets no tone and no `up_to` (Combat's model adds them). The wording functions the row, the card and Combat's held contract share: `tag_words` (a group's name or a faction in words, 40 characters), `own_text` (the site cell's new `own_text`), `harm_text` (the row's new `harm`), `offered_text` (whole pieces within `CARD_CHARS` = 160, then "; +N more"), and the card's own, private: `_encounter_text` (a people count of the part that is unknown is said: "People: up to 20, some ?", "People: ?") and `_needs_text`; `faction_words` (a faction tag by the game's own name, `FACTION_NAMES`, else in tag words; Combat's lines use it too) and `GROUP_WARN` (the row's `group_tone`, which `views.COMBAT_WARN["card.group"]` reads). The catalog also says `families_text`; a card `contracts_text`. `CARD_CHARS` equals `views.MAX_LINE`, by a test of the views. The contract catalog's answer: 115,572 bytes with no pay table, 120,028 with this PC's (Dec 8, after fix 2; 108,636 and 113,092 before CB1). Since stage CG1b (T520, on `main` Dec 9, `c5818c3`) the goods catalog's `at` entries carry `buy_date` and `sell_date` (DK2), its `prices_from` counts those days, and it says `goods_text` (DK3). `goods_row` and `goods_card` give the row and a Cargo card from one maker (`_goods_row`), so the two cannot differ, and `prices_from(days)` gives the words. Since stage AC1 the blueprint catalog: `build_blueprints` and `blueprints_doc` over `RefData`'s blueprint table (`reference/blueprints.json`), a row by `blueprint_row`, its kind in words by `kind_text`, its craft time by `time_text` ("28 min", "2 h 05 min"), its needs by `blueprint_needs_text`; served at `GET /api/catalog/blueprints`. AC2a's Crafting cards take the same words. |
| `scdash/shops.py` | The shops and services of the game's places (T1079): Now's rows, Travel's line, the shop catalog, over `RefData.place_services` and `stock_rows`. After a patch that changes shops or prices, set its `PATCH`. Tests: `test_shops.py`, `test_page_shops.py`. |
| `scdash/taken.py` | T1076: where a contract is taken (the mobiGlas, or a guild hall's board on Nyx I) and what its guild asks and gives, in words, the one place for the contract table's row, a picked family's card, "Picked" and a held contract's block. Over `RefData.boards`, `guild`, `board_wheres`; `family_span` works `board` and `guild` out again for a tier (`refdata._board_part`, the builder's `family_board`; a test holds the two equal on the committed table). A table with no `boards` words nothing and gives no filter. Tests: `test_taken.py`, `test_page_taken.py`. |
| `scdash/law.py` | The shapes of the notices and contracts that can name a player (law, comms, party and group, the party and friend toasts, money transfers, service beacons and their objectives, player bounties), read from the game's own text and marked seen or not; the game's crime names; the game's nameless texts of these families (`NAMELESS_TEXTS`, keyed by `global.ini` key); which contracts name a player (`player_contract()`: "beacon", "bounty", False or None when nothing is known) and how their titles and objectives are worded (`PLAYER_TITLES`, `PLAYER_OBJECTIVES`, `NEUTRAL_OBJECTIVES`); and the rules for what may be learned as a handle: `learnable()` for a name slot (handle-shaped, `HANDLE_CHARS`, which the scrubber's lookup of forgotten names uses too; not a word of the game or a plural of one; not on a short stoplist), `guessable()` for a guess (also no word of the game's notices). A text with gap characters is read by its bare view (`words.bare`, T416): `token()` takes them out of a word, so `learnable()` and `guessable()` give the name without them, and `player_contract()` reads a title and a marker name both as written and bare. The parser's patterns are `events.NAMED_NOTICES` (worded without the name), `events.TOAST_TITLES` (every title's family) and `events.FAMILIES` (an unknown shape: the family's neutral text, counted). |
| `scdash/notice_words.txt` | The words of the game's notice texts (3,189, from `global.ini` of 4.10.3, lower case): a word only guessed to be a name is never learned when it is one of them (`law.NOTICE_WORDS`). Regenerate after a patch from the notice keys its header names. |
| `scdash/plan.py` | `PlanStore(path).refresh()` and `normalize()`: `data/plan.json` read with bounds on everything, the last good copy kept, and a short notice that counts what was left out. `clean_user()` for the user block. `plan.example.json` has one run of each kind. |
| `scdash/picks.py` | Plan T277 stage P1, the user's picks in the user block's `picks`: up to `MAX_PICK_ORES` (6) ores, each with a lowest quality from `QUALITY_STEPS` (600 to 950) or none, the plan key the switch shows them over (`over`), and the place picked by hand with its anchor. `clean` (shape and bounds, for `plan.clean_user` and the service; keys this build does not know are carried through), `plan_key`, `place_record` and `place_dropped` (the place pick goes on a docked arrival, `state.stay["docked_t"]`, never at a log-in, a return from the menu or a respawn), `ores_from_request` (the checks of `POST /api/picks/ores`), and `block`, the payload's `picks` block for `board.build`. Whether a name is an ore or a spot is judged only by an ore table that was read: a missing one judges nothing. The pick groups and the pin beside these keys are `pickgroups.py`'s (stage FW1). |
| `scdash/catalog.py` | Plan T277 stages P2, P2-fix and PG, the catalog: every ore and every mining spot worded for the page's ore table and place chooser. `make(ref, names)` builds it once per service run, as bytes with a 12-character `rev`, served whole on `GET /api/catalog`. It opens no file: every figure comes through the `RefData` the views use, from its one index of the slim ore table (`ore_names`, `spot_keys`, `ore_spots`, `spot_mix`, `ore_reading`, `spot_info`), the places grouped by planet with its moons in orbit order (`system_planets`, `planet_moons`), `best_refinery`, the first dated entry of `best_prices`, and `crafts`, so the table and the cards cannot show two figures for one thing. An ore table that judges nothing raises `TableError`, and the route answers 503 naming it; a missing price or crafting table only nulls its fields. The answer's shape is in [`STATE.md`](STATE.md), "The endpoints". |
| `scdash/rules.py` | The view rules as a table (`RULES`, first fit wins), the hand pick and the context that keeps or drops it, and the "reference" pick, which nothing drops. Plan T277 stage PR: `sold_here` and `refinery_here`, in that order below every older rule (stage FW6's `bought` follows them, then `else`), with Now's context key, fitting only with no plan run current ("The dashboard without a game plan" below). Plan T943 stage TD3: `trade_pin` (a pinned trade run leads Cargo until its last step is done) right after `bought`. |
| `scdash/alerts.py` | Alerts (held while their condition holds, or timed from their event's own time) and timers (the plan's and the user's quick ones; a completion notice clears the earliest refinery timer it can belong to). Since T207 `preflight_alert(pf, state)`, `missing_labels`, `missing_why`, `JOY_OFF_WHY` and `JOY_REFUSED_LINE`: the MOZA pair's words as before; any other list names one missing device by its label and counts two or more (review T210 S1). Stage EA (plan T1049 5.4): `stream_alerts(model, health_status)` words the model's lit `warnings` (`STREAM_ALERTS`; the limits are `readouts.LIMITS`' alone), the missile first, and `stream_over(model, keys)` names the dismissed stream keys the service forgets. Tests: `tests/test_alerts_stream.py`. |
| `scdash/gamepad.py` | T630, the Xbox controller's row on the Preflight view ("The preflight's gamepad row"): `judge` (pure: USB, then a Bluetooth collection, then any XInput pad, else absent), `clean`, `row` (the model's `gamepad`, `WORDS`), `pick_usb` and `bluetooth_pad` / `pick_bluetooth` (pure, over device ids), `Reader` (the service's; never raises; nothing under the tests' fence but `TEST_ENV`'s reading), and the Windows side loaded at the first read: cfgmgr32's present-node lists (USB, HID) and xinput1_4's `XInputGetState`, read only, no handle to any process. Standard library only. Tests: `tests/test_gamepad.py`. |
| `scdash/ffb.py` | Plan T693 stage B3b-1, force feedback's side in the dashboard, standard library only and nothing imported from `ffb/`: `installed` (one stat of `ffb/data/lock`, never opened), `status_look` / `read_status` (`status.json`, strict: the 10 s rule, 5 s ahead, one retry after 50 ms, the last good parse over one unlucky read only: a read that fails twice, or bytes that are not JSON), `read_settings` (`settings.json`, invalid by `scffb.settings.load`'s rules, only what the file names), `block` (pure: `service.ffb`, the words of `ROWS` and `EFFECT_WORDS`), `look_words` (`status.ffb`), `parse_change` (a request's key and value to `set`'s arguments) and `Writer` (runs `python ffb/scffb.py set`; never raises). Wired in `service.py` by `_refresh_ffb`, `_ffb_read`, `_ffb_set` and `_api_ffb`. Shapes: `STATE.md`, "Force feedback". Tests: `test_ffb.py`, `test_ffb_service.py`. |
| `scdash/dismiss.py` | Plan DX, stage DX-S (Dec 9; DECISIONS PG-20): the keys of the boxes the user can dismiss. `key(kind, *parts)` is `"a"` (an alert) or `"n"` (the plan's note) and 24 hex digits of a SHA-256 (`KEY_RE`): for an alert over its `id`, `level`, `kind` and `title`, and for the preflight alert the missing devices' names and labels; for the note over its text; never over `text` or `do`. `clean` reads the user block's `dismissed` with bounds (the last `KEY_TAIL` entries, at most `MAX_KEYS` 200 kept, newest last); `added` and `notes_kept` are the lists of the operations `("dismiss", key)` and `("dismiss_notes", key)`. Pure and standard library only. Tests: `tests/test_dismiss.py`. |
| `scdash/views.py` | One ready-to-draw model per view, already worded and in display units. Since stage M3 `readouts(ctx)` also words the MODE cell (`_mode`: the master part from the stream's model, the operator part from `ctx.rig`, through `MASTER_WORDS`, `OPERATOR_WORDS`, `MODE_WORDS` for the joined words such as "SCM/GUN", and `LASER_WORDS` while `operatormode.LASER_TRACKING` is on) and sets `verified` from `readouts.shown()` and `readouts.verified()` over what the band draws. `preflight_view` words the check from the state's list (T207): the MOZA pair as before, another list by one label or a count with an order note that makes no claim, an empty one as verdict "off", and a refused one with the quiet `setting` line (review T210 S1, S2, N1). Plan T277 stage P3: every view's model with no plan run current, looked up by `effective_place(ctx)` (the plan leg's spot, the place picked by hand, the log's place as a spot, through a spot's `places`, or through its body) and the picks in `ctx.picks` ("The dashboard without a game plan" below). Stage CB1 (rulings U85 to U91): Combat's `brief` beside the contract block (`caption`, `group`, `expect` with `expect_more`, and on foot `site`, `marks`, `harm`), `after` with `after_more` and `after_est_from` (the picked combat families' cards: `catalogs.family_card` over the pick's part, with its `up_to` words and four tones added), `tally.recent` (`State.tally_recent`), `ship.fit` (`RefData.stock_fit`) and `law.crime` (on Combat's law block only), each in a guard of its own; which facts carry "warn" is one table, `COMBAT_WARN` (the user's answer of 2026-12-08 and the lead's rulings, U87), with `CARD_INDOORS_WARN`, and since stage MIX (T468) `WHERE_WARN` and `CARD_PARTLY_WARN`, by which a "Partly indoors" site is never toned. `_site` reads its lookup through `_site_lookup` and words it with `_site_words`, which Combat's `brief.site` shares, so the two say the same three words. Since stage CG1a (T497; on `main` Dec 9, `512361f`) Cargo's model gains `manifest` (every held cargo contract's stops by place, `total`, `left`, the seated ship's grid against what is still to deliver, the counts `no_stops`, `short`, `unsized` and `no_pickup` and their worded `notes`; `unsized` counts an open drop-off whose SCU is not known, in boxes or with no unit and no item, ruling U116), `brief` (the shown contract's haul from its record) and `pickup` ("Pickup: ?"); Travel's gains `stops_there`, whose figure reads "at least" when a drop-off counted in boxes is among them (review T501, F-C). Cargo's one caution is `CARGO_WARN` (`"grid"`, DECISIONS VW-38). Bounds `MAX_MANIFEST_STOPS` 16, `MAX_MANIFEST_PLACES` 8, `MAX_STOPS_THERE` 3. Tests: `tests/test_views_cargo.py`; [`STATE.md`](STATE.md) (`cargo`, `travel`) describes every key; the samples' digests are unchanged (the four paths are in `tests/views_baseline.py`'s `STRIP_TABLE`). Drawn since stage CG2 part A1 (Dec 9). Since stage CG1b (T520; on `main` Dec 9, `c5818c3`) Cargo's model gains `goods` (a card per picked good: `catalogs.goods_card`'s key, buy, sell and margin, `for_ship` "est. ... for 64 SCU", `at_here` from `RefData.goods_prices`' `at`), `goods_from`, `goods_line` ("Your picks · 4:11 PM"), `buy_here` (what the terminal here sells that pays more elsewhere, `RefData.sells`) and `trades` (this session's counted commodity buys and sales, the sums, `open`, `last_session` from the ledger hint); Travel's gains `goods_there`, Selling's `goods`. Each in a guard of its own (`views._cargo_trade`). Bounds `MAX_GOODS` 6, `MAX_BUY_HERE` 8, `MAX_TRADE_ROWS` 6, `MAX_OPEN` 3, `MAX_GOODS_THERE` 6, `MAX_SELL_GOODS` 7. Tests: `tests/test_views_trade.py`; [`STATE.md`](STATE.md) (`cargo`, `travel`, `selling`) describes every key; the seven paths are in `tests/views_baseline.py`'s `STRIP_TABLE` (`CG1B_*_PATHS`). Drawn since stage CG2 part A2 (Dec 9). Stage AC2b (rulings U122 to U125): Idle's `fleet` (`fleet_block`, in a guard of its own: where each ship of the fleet was last seen, from the state's own vehicles and the ledger hint's `ships`; only a class `RefData.ship` marks `fleet`, one row a class by the newest, the state's on a tie, the words in `FLEET_WORDS`, at most `MAX_FLEET` = 6 rows with `more`) and Now's `health` (`injury_words`, the newest injury in the words Combat's `health` also takes from it; null with no injury). Neither was drawn until AC3; both are drawn since its part L (`30147ed`). Since stage AC2a (rulings U120, U125) `crafting_view` is the Crafting view's model (`MODELS["crafting"]`; in `plan.VIEWS` since stage AC3 part V, picked by hand only and chosen by no rule): a card per picked blueprint (`craft_card`, each in a guard of its own), its name, kind and time in the blueprint catalog's own words (`catalogs.kind_text`, `time_text`), its needs with Mining's `found` and refine words, its contract families (`RefData.families_awarding`: null for a missing table, `[]` for none), and what its two actions would send (`pick_ores` for `POST /api/picks/ores`, `timer_min` for `POST /api/timers/add`; `CARD_PICK_ORES` and `CARD_TIMER_MAX` are the routes' bounds, and `test_views_crafting` holds them equal). Now's `crafts` is `now_crafts`; Idle's "Picked" entry names the picked blueprints after the ores and the place. `_fleet_candidates` leaves out a place that names the user's own parked ship (T582; `PARKED_WORDS`). `test_views_crafting.py` (stage AC2a, 37 tests, about 1 s): the Crafting view's model, Now's `crafts`, Idle's "Picked" line and the fleet row's parked-ship rule, over invented tables in a temporary folder (a blueprint table, `test_catalogs.briefs_doc` with six families added, an ore table and a refinery table); its `Case.view` checks every model it builds against `MAX_LINE` and the four words of owning ("owned", "you have", "missing", "still needed"). Idle's entry with no blueprint picked, and Now's `picked`, are held to literals taken from an export of 57285f3. `views_baseline.AC2A_NOW_PATHS` takes Now's `crafts` out of the samples' digests. |
| `scdash/board.py` | **Stage 3's entry point:** `board.build(state, plans, user, now, game_running, tz=None, readouts=None, rig=None, hints=None)` (stage 6b-B's stream model; stage M2's operator mode, put in the views' context as `ctx.rig` and nothing more; plan T277 stage P1's `hints`, the service's `board_hints`, read by the payload's `picks` block) returns the chosen view and why, its model, the strip, alerts, timers, the plan notice and the unmapped contracts. Pure, no clock, scrubbed, every text bounded; a part that fails is left empty and named in `problems`. `pick()`, `add_quick_timer()` and `remove_quick_timer()` make what the service saves in the user block. Since plan T1049 also `stream_alerts=` (the config's `alerts.stream`), and `ctx.stats_limits` from the hint of that name, by which the Game page judges. **[`STATE.md`](STATE.md) describes the payload exactly, with what is unverified:** the page is built from it. Called by the service (`Service._update_board`). |
| `web/rig/` | The rig reference section's data and diagram images, written by `../tools/regen_cards.py` (root [`../AGENTS.md`](../AGENTS.md) §8.5): `rig.json` (schema 2; every field is described in [`RIG.md`](RIG.md)) and eight PNGs named after their views (`grip_front`, `grip_side`, `base`, `keypad`, `dials`, `levers`, `right_module`, `left_module`). `tests/test_rig.py` fails until they are regenerated after a card change. Served under `/rig/` by the folder's own contents (`server.rig_files()`): **a new or renamed image needs a restart of the service**. Read by the page's rig reference section, which fetches `rig.json` when it is first opened and an image when its page is drawn. |
| `scdash/words.py` | Local time, durations, money, ship class names, `fit` and `compatible` (channel name against class; Mk forms normalized), `clean_text`/`clean_all` (control and bidi characters out). |
| `scdash/summary.py` | `build_summary(state, complete, last_line_t)`: the compact session record for `data/sessions/`. No player names. Its `preflight` carries `"off": true` only while the joystick check is off (T207, review T210 N4). |
| `scdash/hold.py` | Plan T964 stage SW2b ("sell what you carry", Dec 17), pure, importing only `words`: the hold, what the log says the user still carries from kiosk buys. `build(trade, kiosk_lists, lost, vehicles, carried, gone, now)` (H-H7: the open lots with what is left of each and how sure, `more`, `gone`, `lost`, `notes`, `whole`; a sale takes from the oldest lot of its resource, the kiosk's ship first; the kiosk's box list only confirms a lot or puts a doubt on it, never makes, names or ends one; a ship logged destroyed ends its lots), `lot_id` ("h" and 24 hex digits), `summary_block` (the summary's `hold`), `clean_block` (the ledger's digest of it), `carried_lot` and `carry` (lots of earlier sessions, at most 7 days, `HOLD_CARRY_S`). A lot's `paid` and `per_scu` are the buy line's logged price, before the kiosk's loading fee. Shapes: `STATE.md` (the summary's `hold`, the ledger hint's `lots`). Tests: `tests/test_hold.py`. |
| `scdash/pipeline.py` | `LogReader`: follower -> records -> events -> state. What the stage 2 service drives. `read_whole()`. Both take `joysticks=` (T207), and `LogReader` `joysticks_refused=` (review T210 N1), handed to every `State` they make. |
| `scdash/timeline.py` | The `timeline` text and JSON, and the session list (`--list`). `run(path, names, joysticks=None)`: None is the default list, so an in-process call never reads a config.json; the command (`scdash.py`'s `cmd_timeline`) passes `config.load_joysticks(config.DATA_DIR)`'s list, a refused one said on stderr. The header prints `OFF:` with the check off. |
| `THIRD_PARTY_NOTICES` | CSR's MIT license and what was adapted where. `tests/test_credit.py` keeps it honest: a file with a "From CSR" mark must be listed, and a listed file must carry the copyright line. |
| `tests/` | `unittest` suite, sanitized samples in `tests/samples/` (kept byte-exact by their `.gitattributes`), `sanitize.py` to make new ones. Stage 2's are `test_server.py`, `test_service.py`, `test_cli.py`, `test_replay.py`, with `test_service_helpers.py` (helpers, no tests; on import it puts the run in its job object, see "Stage 2" below); stage 3's wiring is `test_wiring.py` (and `RigFiles`, `RigFolderRule` in `test_server.py`); a refused body's drain is `test_refused_body.py` (T444, 25 tests, about 20 s: clients that read late get their 413, 403 or 415 whole, in the cases that lost it before T444; which lengths drain; and the drain held to its bytes, its time and the request's deadline, with the worker slots given back, at the drain's time for clients silent after the head and at once for half-closed ones and ones that sent their whole body); stage 4's window is `test_open.py` (a stand-in browser behind a `.cmd` records its command line; no real browser is started) and `test_window_game.py` (the service following the game, with a stand-in window started directly). Stage 4's logon task is `test_task.py` (70 tests, about 70 s, one skipped where the account cannot make a symbolic link: no real scheduler, a stand-in that records its calls; "Stage 4: the logon task" below). Stage 4b-A's is `test_terminal.py` (91 tests since T131, about 20 s): every program it starts is `terminal_standin.py` (a stand-in for Claude Code that prints its arguments, environment names, terminal state, size and priority as JSON, a color line and a non-ASCII line, then echoes keys, floods, starts two children or exits by mode; stages B and D start it too), never the real `claude`; the first six checks and the priority run twice, in the test process and in a helper parent started the way the service is (this file run as a script under pythonw); the helper writes its progress as it goes, so a helper that hangs or ends early is named with its scenario, that scenario's output and its threads' stacks, and its rename is tried again while the test reads the file (`TheHelpersProgress`, T131: on Windows a rename onto a file another process has open fails, and before T131 that ended the helper, the test then waiting out its 180 s: 4 runs in 170 on an idle PC, by the builder and the review T132 **[seen 2026-12-01]**). Stage 4b-B's is `test_terminal_service.py` (73 tests, about 75 s): the stream alone on a `Server`, the endpoints off and on, the guard, the program a request cannot choose, keys and output end to end, the life cycle, resume, interrupted and the clean stop in instances of their own (`terminal_host.py`, which gives the service the stand-in's lead in code and runs `scdash.py`'s command line; `Instance.spawn(terminal=...)` starts one), the brief, missing, `status --json`, nothing kept at DEBUG, stage A's ordering and the deciding object's rules one by one with a made-up `Session` and a clock the test moves (`StageAOrdering`, `TheRules`), the stream's two callbacks with real readers (`CallbackOrder`), the settings and the private folder; with `KeyBytes` and `TheStuckWriter` in `test_terminal.py`. Stage 4b-C's is `test_window_key.py` (41 tests since its fix round, about 40 s, two of them in headless Edge, skipped without it): the key on every route from outside (raw requests), `enter` (the cookie's exact attributes, used once, 120 s, five in a row, a `ticket.json` that is a junction, too large, not a record or holds a time too large for a float, twenty posts of one ticket at once), a second window, the service's wiring of the stream's second look (`NewKey.test_5b`), a restart, a `window.json` that cannot be written (`NewKey.test_6d`), only the private folder, the key in no file, log, status or stream, `window_ok` and the stream's second look alone (`GuardAlone`, with a static check for `hmac.compare_digest`; `StreamKey`), the keeper with no server (`WindowKeyAlone`), off and a replay, the nonce, the vendor files with a web folder of its own; with `OpenerTicket` and `TicketThroughOpen` in `test_open.py` and `TicketWithTheGame`, `HeldWithTheGame`, `Hold` and `OwnTicketOfAFailedLaunch` in `test_window_game.py`. Stage B's tests get the key the way a window does (`test_service_helpers.window_cookie`, `TermCase.cookie`). `scdash_testlib` sets `SCDASH_PRIVATE` to a temporary folder for the whole run, and drops every PATH folder holding a `claude.exe`, so no test can reach the real one through `terminal.program` null (`TheRealClaudeIsFenced`); since T141 it also sets `SCDASH_TEST_NO_GAME`, so no test instance (in process, spawned or run, with or without `--process`) can take the user's running game for its own: its probe looks for a name no program has instead of StarCitizen.exe, and a stand-in game is looked for by its own name (`test_service.GameFence`; before, about two dozen instances started without `--process` looked for the real game). Since T442 (Dec 7) it also sets `SCDASH_TEST_FLEET` to `tests/fleet_fixture.json`, the fixed test fleet (the eleven ships of 2026-11-23, each by the game's name of its class), so every `RefData` a test or a process it starts builds without a `fleet` argument reads that fleet and not the user's, and a fleet change breaks only the tests about the fleet; `tests/views_baseline.py`, which imports no `scdash_testlib`, names the file itself, and `screenshots/capture.py` runs on it too. Since T368 (Dec 8) `test_service_helpers.Instance.spawn` also sets `SCDASH_TEST_PRICES` (`refdata.PRICES_ENV`) to `tests/prices_fixture.json`, a tracked price table of invented figures under the game's own commodity and place names, for every instance it starts (a caller's `env` may name the variable itself), so a scene's service draws the same prices in every checkout: before, it read the checkout's git-ignored `data/reference/prices.json` (RefData takes `config.DATA_DIR`, not the instance's data folder), and a browser class could pass in the main checkout and fail in a worktree or a fresh clone. No `pay.json` sits beside the fixture, so those instances have no pay table. Tests in the test process that build `RefData()` still read the checkout's file (`test_catalog`'s real-table tests want it). `test_page_browser.ScenePrices` holds the seam (unset or empty: the old path), a scene's Selling drawn from the fixture alone, and a caller's `env` naming a table of its own. Stage CB1's Combat model is `test_views_combat.py` (about 1 s: invented tables in a temporary folder, and the tracked `reference/` folder with a price path in an empty temporary folder, never `data/`; `views_baseline.STRIP_TABLE["combat"]` takes CB1's seven paths out of the samples' digests, `CB1_COMBAT_PATHS`). `test_fleet.py` holds the seam (`SeamTest`), the cases of the one name rule on a two-ship fleet of its own (`VariantTest`, `ShipFitTest`), and `RealFleetTest`, which ties every ship of the user's real fleet by its own name (`RefData(fleet=refdata.OWN_FLEET)`) without naming one; `test_reference.py`'s fleet tests read the real fleet from the JSON files, as before. The base color's are `test_theme.py` (pure: what a base may be, the vectors, a sweep of 723 bases against every contrast and distance floor), the `Theme*` classes at the end of `test_wiring.py` (the one reader, `/theme.css`, the live look's every case, the first look before the server answers, a file held then let go, a start that could not use the file, `--base` on `run`, `start` and `replay`), `BaseColor` in `test_page_static.py` (also which rule takes each new token), `ThemeInTheBrowser` in `test_page_browser.py` (colors read through a probe element's computed `color`, never `getPropertyValue`, which returns a later `light-dark()` as text; requests counted through the Network domain, a load held with the Fetch domain; each test closes its tab, since from the fifth the service refuses the stream) and the two mask tests in `test_page_rig.py`. Stage 6b-B's is `test_readouts_service.py` (44 tests since its fix round, about 70 s): the service in this process with a stand-in for `Readouts` (`Scripted`, or the real one holding `test_readouts.StandIn`), and two kinds of background instance with the real reader against `test_service_helpers.PlayedStream` (a stand-in for CIG's bridge that prints invented frames, an empty program file at `<log's folder>/Bin64/<FakeGame.name>`, the log line that announces its port; `seat()`, `foot()`, `silent()`, `resume()`, `close()`, `reopen()`), which stage 6b-C's page tests use too ("Stage 6 in the service" below). The actions list's start-up step is `test_actions_step.py` (with `actions_standin.py`, a stand-in builder that reads no game file and does what a plan file named in `SCDASH_STANDIN` says) and `ActionsRoute` in `test_server.py`. `EdgeHarness` in `test_page_browser.py` tests the harness with no browser: the port file read while Edge holds it, and a launch that fails after `Popen` leaving no process and no profile; `LightLookHarness` beside it, the light-look pixel test's tolerance, its alerts' fixed time and its retakes. Stage 3's page is `test_page_static.py` (the three files read as text: a renderer for every view, the content policy, no markup from text, the 18 px floor through the stylesheet's tokens), `test_page_browser.py` (headless Edge over the DevTools protocol on a real instance: every view draws, no computed type under 18 px in any view either way up with the terminal region on and off, markup in a plan stays text, the hand pick, Live, a quick timer and the rig switcher with real pointer events, a refused change shown, the red screen and alert for a missing stick base; its `Edge`, `Scene` and `shift_log` are what the capture scripts use; `Scene(..., settings={...})` merges settings into the scene's `config.json`, its `terminal` argument still setting `terminal`, and `Edge.new_page(url, before=(script, ...))` runs scripts ahead of the page's own on every load) and `test_page_rig.py` (the rig reference in the browser: fetched only when opened, all 96 rows under each filter against the reading rule written again in Python, pointer, filter and Find, the 18 px floor across pages, filters and the four shapes; since T144 each row's words on its page against `row_as_drawn`, and `RigLayoutWithTheBand`: the floor and the numbers' gaps in eight shapes, the rows in sight with the band and without, the five drawings above their rows, the one-line gray rows, Grip front with less room (48, 80 and 120 px alerts, 1080x1700), Right module scrolled with less room (T151), the terminal-off give-way at 1280x1024 and 1000x1200 (T151), the scrolled section's place (opened row, a new layout, each page at its top); `TheLayoutHelpersInOrder` reads the floor helpers' comments as text). Its last block is the Actions list (stage C1): `TheListAsThePageReadsIt` (the cases the list holds, no browser) and `ActionsInTheBrowser` (41 tests, about 3 minutes): a list built, when a test of it first runs (not at import), from test_actions' invented game part (as build B of its patch path, plus a few actions the page needs: one with no trigger and no analog value, a long name, a second "On Foot - All" group, an emote, a gamepad group with all three of its states), test_actions' profile and the real `web/rig/rig.json`, served by a real instance whose `SCDASH_ACTIONS` names `actions_standin.py` (`ActScene`; the instance gets an empty `live` folder in its `config.json`, because a service started from a worktree finds no LIVE folder from its own place and reports `no-game` without starting the stand-in). Expected values come from the file through small Python copies of the page's rules (`act_matches`, `act_dead`, `act_mark`); lists the builder never writes (a group named "constructor", text with no space, no group, schema 2, room on a gamepad group, a rail of 71 groups) are written over the instance's list for a second page (`alt_page`), and a fetch that never answers is a stub put in with `Edge.new_page(url, before=(...))`. `test_page_static.ActionsList` reads the section as text: one fetch of the list, made only where Find is drawn; no room computed; never "free" or "cannot fire"; only `--fill` set as a style; no `append()` of a child that can be null; the rules' floor and colors. The two browser files skip without Edge (`SCDASH_EDGE` names it). Stage M2's are `test_riginput.py` (the operator rule's table, the reader's edges, baseline, reacquire and lookups driven step by step, the new interface, the thread, the HID backend over fakes of its three DLLs and, since stage H2, user32's two calls (`World`, `Fn`: a fake refuses a call without the probe's signature, and a function it does not define is a fault), the loader seam, the fence, the foreground look (`TheForegroundLook`, `TheLookOverFakes`)), stage R2's `test_riginput_record.py` (112 tests, about 6 s: test_riginput.py's reader and HID classes run again with a recorder sink that checks every line against T220's DESIGN §4.4 table and every `take()` edge's `seq`, subclassed, the old file untouched; three tests whose premise a sink changes are replaced in the subclass, each saying so; then the recording over `RecWorld`, the fakes with the three value functions: every button in report order, the stamps, `held`, the AB6's run that starts inside a byte (`TheAB6sRun`), no span (`NoSpan`), axis spans and a value that cannot be read, the bounds, the contract, one finder (`OneFinder`), the order of the `btn` lines before `take()`'s edges (`TheOrder`), the no-sink path (`TheNoSinkPath`), the foreground word, a sink that raises, the learning fault said once, `say_once`'s rules (`TheSayOnce`), the words for a backend of another form (`TheRecordedWords`)) and `test_riginput_service.py` (the setting, the thread following the game, the resets, the press reaching the page with the stream held still, `status` and the log, the fence in a service; stage H1's game gate, `TheGate`, and no key anywhere, `NoKeyAnywhere`; stage H2's presses made outside the game, `PressesOutsideTheGame`, and the probe's game ids, `TheProbesGameIds`) ("The rig's inputs"). T207's is `test_joysticks.py` (the default pinned by digests made with the code before it, a list of invented devices passing and failing, the check off, refused values, `timeline` and its command with `config.DATA_DIR` patched). T211's is `test_preflight_title.py` (the Preflight verdict's title for nine outcomes: the default words, the check off, and a refused list's two, drawn whole with their note lines and the title the view's largest text, at the eight shapes of its brief and six between them, one where the view must not scroll; the models from `board.build` over invented logs, put on a real page through `test_page_browser.EDIT`; skips without Edge). T466's is `test_page_mining_mixed.py` (2 tests, about 13 s, skips without Edge): Mining's fit with one ore priced and one not (a copy of the price fixture without Tungsten, through SCDASH_TEST_PRICES), both orders of the two ores, the four shapes: each unit's level against the order (a control past the sixth at 2.45 since Dec 8), PG-13's block and first six controls drawn and no control given way while a card line is drawn, every unit that gave way tried back with all that goes before it gone and the text at 12 px (it must still not fit), PG-14's text no smaller than fits; in the tall shape with the terminal off, all eight controls drawn and both cards' MOST and QUALITY lines gone. Stage CB2 part A's is `test_page_combat.py` (23 tests, about 8 minutes, skips without Edge): `MarksByAKeyTest` reads the section "Combat's records" of `web/app.js` as text (no model word as a string of its own, no comparison with a word, no class built from a model value, model text only through `h()`/`t()`); `CombatRecordsInTheBrowser` shows the design's screens (`s1` to `s8-*`, `f1` to `f5`, `f1-bare`, `f2-bare`) through `__trk.show`, from models of `views` made in-process (test_views_combat's tables, with the design's words in their keys, three objective rows and the ship's controls as the design draws them): every line in the model's order, a tone and only a tone moving a line between the band and the records pane (U87), the "+N more" figure the model's and the fit's together (U86), `after_est_from` once, a card's facts, a crime alone (no jurisdiction, no marks) drawing the law pane, no empty foot block beside picked cards, the cards as the region shrinks (a kind of fact or untoned line leaves every drawn card at once, "+N more picked" the model's and the cut cards together, the estimates' source in sight exactly while a drawn card's PAY estimate is), Combat's counted objective lines giving way at 1.9 and every other view keeping them, and `test_the_frames`: each screen in the four frames, the bar off and drawn (the page's own hand-pick bar, the window made as tall as gives the tightest region), no text under 18 px, nothing past its box, nothing scrolls, the objective whole (the 300-character one only in L-off, at the design's sizes elsewhere, as in the design's captures) and nothing as large as it, the records pane's lines per frame not below the design's measured table (`DESIGN_RECORDS`), its "+N more" in every frame, and no empty side column drawn; `CB2_CAPTURES=<folder>` saves a capture of each frame and `CB2_MEASURED=<file>` the measured rows; `OldAndNewMeetInTheBrowser` serves main's `app.js` and `style.css` at the commit part A began from (read with `git show`, served through the Fetch domain to a second page; skips without git) and compares the two drawings of a model without CB1's keys, element by element. Stage CB2 part B1's is `test_page_contracts_table.py` (14 tests, about 4 minutes, skips without Edge): the contract table as a layer, its catalog never the scene's own but `catalogs.contracts_doc` over test_views_tracker's invented tables (with the invented pay table, so a pay reads "est."), given a revision of the test's own and fed for `GET /api/catalog/contracts` by a fetch stub (`CT_FEED`, U95), which also answers `POST /api/picks/group` (an answer held until `release()` is the one set at the release); the picks group put over the board's through `TRK_FEED`. It checks one table function with three specs (static; the third, the goods table's, since CG2 part B1), the desk panel's door and Back, `window.scdash.openContracts("combat")` starting the view filter on Combat and the door on all, "Solo" hiding exactly the rows whose `group` is "all" and a ticked row staying under every filter, a draft of two families (one with a tier) through three messages and a view change, the send's one request and exact body, a click under way sending nothing, a 400 and a 409 showing the toast and keeping the draft, a tick past `max` refused in place, the group mark toned by `group_tone` alone (a row with the setting "On foot" and `group_tone` null plain), "est." and `est_from` once, loading, failed (the service's words), an older service (no door, nothing opens), a failed catalog fetched again only by "Try again", a catalog of a revision other than the message's fetched once per revision (T533; `PickerInTheBrowser` holds the same for the ores), an ore draft and a family draft not mixing, and `test_the_frames`: T2 and T4 with the design brief's longest values (`long_doc`), T3 and T6's loading state, in the four frames with and without the hand-pick bar: no text under 18 px, nothing past the layer, only the rows scroll; `CB2_CAPTURES=<folder>` saves each frame and `CB2_MEASURED=<file>` the rows wholly in sight. Stage CB2 part B2's is `test_page_contracts_ways.py` (7 tests, about 7 minutes, skips without Edge): the desk panel's CONTRACTS group (each picked family's `giver`, `shape` and `up_to_word` joined by " · ", the group's `text`, the left-out line "Not in this build's table: N" only above 0, in the group and in the table; empty, "Nothing picked" and "Contract table" alone), "Clear" sending one `POST /api/picks/group` with `items: []` and none while a change is under way, the three ways in (Combat's quiet "Contract table" on the view filter Combat, the empty tracker's "What I'm after" and the desk panel's on all, each opened from a screen where another is drawn, Back to the view under the layer), Combat's control drawn only with no contract, no card and a `catalog_revs.contracts` (none on `s1`, `s3`, `s6`), no way in against an older service, a static count of the one opening function's callers, and `test_the_frames`: every T screen (`t1` to `t8`, `t6-loading` and the failed state) in the four frames at both regions with the catalog built from the tracked `reference/briefs.json` (170 families; an invented pay table whose `_meta.change` is copied from `reference/contracts.json` at test time, so rows read "est.") and with the design brief's longest values (`t2`, `t4`), each on a fresh page: nothing under 18 px, nothing past the layer, only the rows scroll, the rows wholly in sight at least the design's figure on the real table (two on the longest values); then the group in the open panel (`c-full`), the empty tracker (`a1-empty`), `s4` and `s6`; `CB2_CAPTURES` and `CB2_MEASURED` as part B1's. Stage CG2 part A1's is `test_page_cargo.py` (13 tests, about 4 minutes, skips without Edge): Cargo with contracts from models made in-process by `views` over test_views_cargo's invented session, with the design's words (H1 to H8) in the keys: the hero's Still to deliver ("at least" by `left.at_least` alone, `left.text` alone where `left.scu` is null, absent with `left` null) and the manifest's grid in the top-level one's place, toned exactly when its `tone` is "warn" (the same model with the key null draws it plain), `contract_total` drawn nowhere with a manifest; the manifest's places, stops, figures, contract tag (from two contracts), state looks and notes (the `no_pickup` line left out exactly with `pickup` set and one contract); the record's line and orders, `orders_line` nowhere; "+N more" the stops not drawn and `more` together; the card's title giving way only on Cargo, in `h6` L-on with the bar (none on Combat's and Mission's card); every A1 screen (`h1` to `h8`, `v1`, `v2`) in the four frames with and without the hand-pick bar: nothing scrolls or is painted past the view, nothing under 18 px, no figure, "at least" or "?" cut, the objective, the stop under way and the grid's line in sight, the design's `st` and `th` met from below; Travel's "Your stops there"; and an older service (no `manifest`, `brief`, `pickup`, `stops_there`) drawn exactly as main's page at 2ef88de (served from git through the Fetch domain) and as a literal pinned from it. `CG2_CAPTURES=<folder>` writes every capture under the design's names, `CG2_MEASURED=<file>` the counts (`st`, `rec`, `nt`, `th`). Stage CG2 part A2's is `test_page_cargo_trade.py` (15 tests, about 7 minutes, skips without Edge): Cargo with trade, Travel's and Selling's new lines from the same models with the design's words (G1 to G7, H6, V1 to V4) in CG1b's keys: each card state, half cards exactly from four, `goods_line` as sent and never made from `picks.goods.text`, the margin muted by its value alone, "here" by `here` true alone, every estimate the model's "est.", buy-here, the trades (quantity, sums only when sent, `last_session` alone), the switch's exact body through a spy on fetch and nothing new drawn until the next message, the user's empty line; every A2 screen in the four frames, bar off and on, at the design's regions (bare ones for G1 to G4 bare, V3, V4), with the design's `cd`, `bh`, `tr`, `th`, `sr` (and `st` on H6) met from below, the trade blocks giving way before the controls under a haul, no estimate clamped, and no screen saying "aboard" or "loaded"; old models (and Cargo's keys sent empty) drawn as main at `b5cf74d` with the text pinned. `CG2_CAPTURES` and `CG2_MEASURED` as above. Stage CG2 part B1's is `test_page_goods_table.py` (14 tests, about 11 minutes, skips without Edge): the goods table as a layer, its catalog `catalogs.goods_doc` over a price table invented in the file (with a place-name stub; `GT_FEED` serves it for `GET /api/catalog/goods` and answers `POST /api/picks/group`). It checks the third spec (static), the door and Back, the top line (`goods_text` as sent, " · at " and `here_name` only with `picks.goods.here`, `prices_from` once), the opening order (the margin from the highest, no margin last), a margin below 0 muted with its text as sent, the here line (each figure with its day, a null half left out) and from 1700 px its two columns with quiet heads, "Sold here" and "Bought here" on the row `{"buy": "7,300", "sell": null}`, the system filter on either side, a ticked row under every filter, a draft through three messages and a view change, the send's exact body with one and six goods, a seventh refused, a row that cannot be picked, a click made before a message re-sorted the rows ticking no other row (through `Input.dispatchMouseEvent`), loading, failed (the answer's own `error`), an older service (no door: no goods group, no `goods` key in `catalog_revs`, no `catalog_revs`), no price table (the heads and the fixed line), `left_out` above 0 only, and a catalog without the addendum's keys (no count, no day, never "()" or "undefined"); then every T screen over Cargo and over Now in the four frames, bar off and on, with the design's `rows` met from below, nothing under 18 px, nothing past the layer, only the rows scrolling and no figure or day cut. `CG2_CAPTURES` and `CG2_MEASURED` as above (`t2_P-on.png`, `t4-now_L-off_bar.png`). Stage CG2 part B2's is `test_page_goods_ways.py` (9 tests, about 14 minutes, skips without Edge): "Picked"'s GOODS group with six goods (the keys joined by ", " on up to two lines, whole in the title), with `left_out` 1 (the fixed caption and its figure) and empty ("Nothing picked" and "Goods table" alone; Clear with `left_out` above 0), the switch's words by `showing` and drawn exactly while `can_switch`; Clear's one `POST /api/picks/group` with `items: []` and none while it is under way; the switch's exact body from "Picked" with nothing new drawn until the next message; each of the three ways in (the desk panel, Cargo's quiet control on g6 and g7, buy-here's head on g3) opening the table with the stored pick ticked and Back returning to Cargo; the quiet control on g6 and g7 only, not with a contract (h1), a trade (g4, g5-plan), cards (g1) or buy-here (g3), and neither control while `picks.catalog_revs.goods` is null; an older service (no goods group, or no `goods` key in `catalog_revs`) with no way in anywhere; one opening function (static); then p1 and p1-leftout (the panel over Now, scrolled to the group where the built panel is taller than the window), g6, g7, g3 and g3-bare in the four frames, bar off and on (nothing under 18 px, nothing past its box, no view scrolling, the control in sight, g3's `bh` met from below). Its second class runs part B1's frames test again over a catalog of 124 rows (part B1's price table grown by the same rule), so that the T captures show the design's catalog size; part B1's other tests are not run again. Cargo's models are part A2's; the stubs are part B1's `GT_FEED` and part A2's spy. `CG2_CAPTURES` and `CG2_MEASURED` as above (`p1_L-on_bar.png`, `g6_P-on.png`). Stage AC3 part T's is `test_page_blueprints_table.py` (12 tests, about 5 minutes, skips without Edge): the blueprint table and the BLUEPRINTS group over an invented catalog fed by a fetch stub (`BT_FEED`); `AC3_CAPTURES=<folder>` writes the design's T screens (`t1_P-on_bar.png`, `t1-seat_...`, `t1-now_...`, `p1_...`), `AC3_MEASURED=<file>` the rows wholly in sight per screen and frame. Stage AC3 part V's is `test_page_crafting.py` (9 tests, about 4 minutes, skips without Edge): the view on (the view picker offers it, its own renderer draws it, the head's "Blueprint table" opens the layer and Back returns, no such control against an older service); the cards (full with one or two, half cards exactly from three, the column heads on a full card only, a need's lines, `needs_more`, a null drawing nothing, the left-out caption and its figure, "+N more picked"); the three states (`c5`: the table in the view's place with no Back, the desk panel's door opening no second table, a tick there sending the crafts list; `c6`: the empty block; a model with no `cards`: the head alone); a choice (the ring, the tag and its title, a quieter name); each kind of line at its level, and in L-on with the bar two cards and "+2 more picked" with no drawn card keeping a kind another lost; FROM three ways and its door (the family first though "Solo" would hide it and a sort was chosen, Back to Crafting, the desk panel's door then in the table's own order, rows as text with no contract catalog); "Pick its ores" (adding, replacing past six, disabled, absent) and "Start a timer", each one request with exactly its body, recorded by a fetch stub (`CR_FEED`); then every C screen (`c1` to `c8` and their `-seat` twins) with the hand-pick bar in the four frames: nothing under 18 px, nothing past its box, no figure cut, the view never scrolling, and the cards, needs and actions drawn no fewer than the design's (`c5`: the table's rows wholly in sight). `AC3_CAPTURES` and `AC3_MEASURED` as above (`c2_L-on_bar.png`, `c3-seat_P-on_bar.png`). Stage AC3 part L's is `test_page_now_idle_lines.py` (5 tests, about 2 minutes, skips without Edge): Now's craft lines (a line each after the ore and place lines, "+N more" with the model's `more` alone, the kind's level, group and fresh mark, the block alone with no "as of", none with `crafts` null or missing); Now's injury line right after the top row at 3.1, and Combat's block with the same markup and no level; the top row's box the same with and without the two keys; Idle's fleet block (between "Last known" and the bottom row, the marks and their titles, any other state the ship, no row toned by computed color, rows 4 to 6 at 3.5 and "+2 more", no "Ships" entry beside it, the entry and no block with `fleet` null, missing or without a row, no fleet row on Now); then `n1` to `n3`, their `-bare` twins and `i1` to `i3` in the four frames at the design's regions: nothing under 18 px, nothing past its box, the view never scrolling, the craft lines among whatever of Now gave way and the injury line and contract standing (`n3`), three fleet rows on `i1`, no fewer than three on `i2` and all six with "+2 more" and nothing gone in P-off, the 60-character place's row on two lines in portrait and whole everywhere; and the longest Idle (a one-column "Last known", the plan's next step, six rows) at L-on and lower: no scroll at 891 px, and rows 2 and 3 giving way last, the last first, after rows 4 to 6 and "Last session". `AC3_CAPTURES` (`n3_P-on.png`, `i2_L-off.png`) and `AC3_MEASURED` as above. T222's is `test_live_folder.py` (31 tests since T248, about 6 s): the LIVE folder's order place by place, `_live_for_logs` against `_resolve`; T248's `OneFunction` (the `ast` of every module under dashboard/ but tests/ and data/, what it catches under `scdash.py` above, its finder tried on review T275's probes) and `EveryCallerUsesIt` (each caller run with `config.live_folder` replaced: the service's actions step and its window, `GameWindow`'s open, `profile_dir` with no folder, `open`); `timeline`, `replay` and `record` (its reader's `live`, T275 S1) through `main()` with `config.DATA_DIR` and `config.REPO_ROOT` patched (a replay is stopped by the live port, which it refuses only after finding its log); the same from a copy of the code in a temporary folder outside any game install, a real replay included; and a refused `live` read from a real instance's log against `timeline`'s stderr. `test_timeline.FindByNameTest.test_the_command_line_finds_the_current_session` runs its SCDASH_LIVE case in this process with `config.DATA_DIR` an empty folder (review T236 S1: a `live` in the checkout's own config.json now comes before the variable). R1's is `test_recorder.py` (78 tests since T539 K2, about 10 s: the writer with a clock the test moves and a temporary data folder: every kind's line as T220's DESIGN §4.2 writes it, the `sync` re-base, `tel` and `page` changes and keyframes, refused fields and the `refused` count apart from `errors`, the path-like texts (every form of `PATH_RE`), the page's keys, an alert's kind that reads as a path or holds a bidi character, a band of the wrong shape, an emit of no known kind or one that cannot be judged, a failed fsync or close; the folder's junctions, a taken name, a name taken between the look and the open, two opens in one millisecond, a recording read while written, the index; each bound; the drop line's place; the canaries; `os.open` held on an event while two threads call, the bounded stop, no wake-up with nothing open, the disk on the writer thread only; the setting; since T539 `TheValues` (the balance and the stepped readings against the value last written), `TheOtherTree` (`keep_other`'s walk, its bounds, a tree of every kind at every depth writing no string) and `TheClosingState` (the file read back folding to `last.json`, its three moments, the items carried forward within a recorder and across one, `closings.jsonl` with the line of a recording the service died in and its cut, a failed write said once and closing nothing, junctions, no value in `status` or the log, no text of the stream in any of the three files)). R3's is `test_recorder_service.py` (22 tests since T539, about 22 s; T539: the `other` tree's canaries, the balance only in the recording and `last.json`, `closing_written`, the triple of `readings()`, and nothing read or written with the switch off: the recorder in the service, its switch, emits, marks, `status.record` and stop, in this process with a stand-in stream that hands out readings dicts and a real `RigReader` over `test_riginput`'s `Live` backend, never the real stick or throttle; "The session recorder in the service"). R4's is `test_recordread.py` (131 tests since T539 K2, with `ListReadings`: a list of numbers in a `tel` line's `r`, 5.0's `shield_faces`, read with its line, review K1 F2; about 2 s: the outputs pinned on `samples/record/` (an invented recording, a log with canaries, empty files named as Game Bar names them; `.gitattributes` keeps them byte-exact), no canary in any output, the log's whitelist, the captures, a torn line, no end, a cut span, a clock step forward and back, a recording made by `recorder.Recorder`; every rule of `BINDINGS` agreed, differed and each precondition broken; the 54 items' buckets, each came up and not yet; MODE 11 and 12; review T258's findings; T262's rulings with their numbered tests, the validator run with a stand-in script, never the real one; review T272's findings, and a test for each mutation T272 found no test catching, but two no recording can tell apart; T452's items U12 and 27 after TL-12 (`QuitAfterTL12`); "The session recorder's reader"). Plan T539 K1A's are `test_closing.py` (52 tests since stage K2, under 1 s: the fold's eight rules, its times, its base, `load`, `merge` and hostile input; K2's `Since`, `Glance` and the cap's F1 cases) and `test_lastread.py` (20 tests since T555, about 1 s: `scdash.py last` over recordings, `last.json` files and session summaries made in temporary folders, one recording made by `recorder.Recorder` and the sample of `samples/record/`; two run the real command line), with `TelShownNames` in `test_recordread.py`. Plan T539 stage K2 part B's is `test_page_last.py` (12 tests, about 55 s, skips without Edge): `LastKnownInTheBrowser`, one service on `run_a.log` with no game and `RUN_A_PLAN`, the `last` object put on the page through `test_page_browser.EDIT` (the same object at the top level and as the idle model's `last_known`, invented values): the design's states (none and objects the page does not take, each leaving the idle view's nodes exactly as with no key; Fresh; Old with mixed ages and the warn tone; balance only, ship without fuel, ship only, each alone at full width; cut short with the bad tone and with no time; Longest, and `lastk--long` exactly past 11 characters), values the page does not take, a block kept when the same object comes again, the hand-over as a sequence (no game: no cell; "menu": the cell with `si--last` and its key, the cut-short words in amber; the stream with no balance yet; the live balance in place; the game gone: no cell) and what it does not take, and K2-R8 measured in the four frames with Fresh and Longest (texts at 18 px or more, nothing wider than its box or past the block, the view's scrollHeight within `overflows()`'s 1 px and nothing past its bottom padding, the block never given way; the figures printed); `TheServicesOwnPayload`, a scene with `record.enabled` on and a `last.json` in its data folder, the block drawn from the service's own payload with no edit, the idle model's copy equal to the top-level one and the hello's `last` still a string. `K2B_CAPTURES=<folder>` saves a capture of each state in each frame. And `test_page_dismiss.TheX` (two fixes, T551): its set-up waits until the page draws Now before the tests start, and `test_dx_r51_a_click_the_band_moved_under_is_not_taken` draws another band before B1, so that B1 at its t0 is a rebuild whatever an earlier test left. Both failed in every checkout without the base commit 511969a (an export, a frozen copy: no base page, so nothing gave the Now message time to come, and with r47 skipped r46 left B1 drawn), from the test's own commit 84b3dea on. T552's is `test_page_modules.py` (11 tests, about 60 s, skips without Edge; taught design option B, the ladder, by T559): the MODULES line on Mining's cards and in the ore table's open row against the words `want()` makes from the block the page was given in each form (the design's invented blocks put on the page through `test_page_browser.EDIT` and `PICKER_HOOK`, and the model's own): the ladder at the end of a one-pick card's first column, under SELL, in P-on, the set on its line and each rung on a line of its own; the ladder made narrower two pixels at a time down to its widest name, tag or figure, every rung in sight, whole and below the one before, no piece cut or past the box, and a rung wrapping on the way; the FIRED tag (one after a twin pair both fired, one after a single fired name, none for an always-on pair; the label type in a 1 px box); half cards with the set alone after BEST and the rungs in the title; a hand, ROC and unknown ore, a mass and no rung; the hover text with the Sabir in it and never on the line; the four frames with one to four picks (kinds a leading part of the order with MODULES at 2.75, the ladder whole on a full card and the set alone on a half card, no text under 18 px outside the controls block, nothing scrolls; one pick in P-on draws the ladder with both rungs); the open row (under the list, above LOWEST, a picked ore's own block, the line form narrowed as A's line was: the rungs on the line a leading part, each whole, the set whole, two, one and no rungs met); an older payload with no `modules` key drawn as before (no node, the facts' other nodes and the grid's columns the same, LOWEST right under an open row's list); with no SELL, MODULES alone in the first column, the card one column when it gives way; and the measured cost (test_11): in the four frames with one pick and with two, the model's blocks and the design's two-rung ones, the controls' type step and every other kind of card line the same as without the key, where the line shows printed. `T552_CAPTURES=<folder>` saves the frames, the cost test's frames (`cost<picks>_<frame>`) and the open rows. `test_wiring.ThemeSettings`' two tests of a damaged or unreadable `config.json` leave `record` out of the settings they compare with `DEFAULTS`, as `telemetry` and `rig_input`: it fails closed there with a `refused` key. `test_views_fleet.py` (stage AC2b, 25 tests, about 3 s): Idle's `fleet` and Now's `health` over an invented fleet file (`RefData(fleet=<path>)`) and invented places; its `Case.fleet` checks every block it builds against `MAX_LINE` and the five words the design rules out. Combat's `health` for five states is held to literals printed from `main` at `02c4271`. `test_views_crafting.py` (stage AC2a, 37 tests, about 1 s): the Crafting view's model, Now's `crafts`, Idle's "Picked" line and the fleet row's parked-ship rule, over invented tables in a temporary folder (a blueprint table, `test_catalogs.briefs_doc` with six families added, an ore table and a refinery table); its `Case.view` checks every model it builds against `MAX_LINE` and the four words of owning ("owned", "you have", "missing", "still needed"). Idle's entry with no blueprint picked, and Now's `picked`, are held to literals taken from an export of 57285f3. `views_baseline.AC2A_NOW_PATHS` takes Now's `crafts` out of the samples' digests. |
| `screenshots/` | The two READMEs' 26 screenshots (T204's design, built by T205 on 2026-12-03), made again by `screenshots/capture.py` from the manifest `shots.json`: each shot a `test_page_browser.Scene` (a real session given on the command line by slot, never named in a tracked file, or a sample log) with the invented `plan.screens.json`, drawn by the harness's headless Edge, its view checked against `/api/state`, re-encoded to 256 colors with only IHDR, PLTE, IDAT and IEND, held to its budget, and its page text checked against `test_privacy.identifiers()`; `--find` prints when each view shows in a log; `--install` copies a checked run's images in. The Claude panel there runs `tests/terminal_standin.py` in its `screen` mode on `terminal-screen.txt`. Checked by `tests/test_screenshots.py` (no browser: the manifest, the images' sizes, chunks and budgets, the READMEs' image links, nothing personal in the folder's files, the stand-in's `screen` mode); `test_privacy.py` reads a PNG without its image data (`scannable`). Its [`screenshots/AGENTS.md`](screenshots/AGENTS.md) has the manifest's fields, the privacy procedure and the traps. Nothing in `scdash/` or `web/` knows it. |

`scdash.py` sits beside the package folder `scdash/`. With `dashboard/` on `sys.path`, `import
scdash` finds the package because a package directory wins over a module file of the same name;
that needs `scdash/__init__.py` to exist. `tests/test_timeline.py` runs the script from the root
and from inside `dashboard/` to prove it.

## Reference data: what a reader must know

The caveats of each table `reference/build_reference.py` writes (moved here on 2026-12-02 from the
plan's section of the same name). Everything
committed is read from the game's own files, except the UEX yield rows named below.

**After a game patch**, with the game closed: `python dashboard/reference/build_reference.py` first
(its `--check` says whether a table is stale), then `python tools/guide_catalog.py dashboard`,
which writes `reference/crafting.json` and names each ore as the new `ores.json` does, and
`python tools/guide_catalog.py blueprints`, which writes `reference/blueprints.json` (about 20 s);
each has `--check`. Then, online, `python dashboard/reference/build_reference.py --fetch-pay` fetches
SCMDB's pay estimates for the new build into `data/reference/pay.json` (git-ignored: nothing of
SCMDB's goes into the repo, [`DECISIONS.md`](DECISIONS.md) DP-6 and DP-11). It reads no archive and
needs the game neither closed nor running, only `contracts.json` and `briefs.json` already rebuilt for
the installed build; it writes nothing while SCMDB has no dataset for that build, so run it again
later. Until it succeeds no estimate shows: one fetched for another build is never used
(`RefData.pay_estimate`). `python tools/guide.py patch` runs the offline ones in this order
(`tools/AGENTS.md`, patch day).

Then `python dashboard/reference/site_places.py --check` (the place reader behind `briefs.hand.json`
`sites`, about 30 s): when it fails, run it without `--check`, read what it says changed (a word, a new
place, a new folder in `_meta.open_folders`), and correct its vocabulary, its `TWINS`, or the hand file's
`sites` entries (with each entry's `n` and `expect.counts`' four site figures) and the pins in
`tests/test_site_places.py`, before committing `reference/site_places.json`. A changed `briefs.hand.json`
moves the reference tables' input hash, so run `build_reference.py` again after it. Both were done for 5.0 on
its LIVE day (Dec 18, T988 and T1038).

| Table | The caveat |
| --- | --- |
| All of them | A generator run took about 80 s and 520 MB before 2026-11-28 (35 s that day). It goes online only with `--fetch` or `--fetch-pay`, never with `--check` or a plain run. `_meta.inputs` covers every hand file but `keys.hand.json` and `daylight.hand.json` (which counts in daylight.json's alone) and the card tables of `tools/regen_cards.py` (as Python parses them, so a comment there moves nothing), and for `controls.json` alone also the rig rows' actions in `web/rig/rig.json` (since plan T781 stage K2: *Controls per mode* below); `tests/test_reference.py` fails while it is stale. On 2026-11-28 a rebuild took 35 s and `--check` 37 s, game closed (memory not measured). |
| Day and night (`daylight.json`, plans T1108, T1144) | 27 bodies: every planet and moon of Nyx, Stanton and Pyro that turns and has a landing zone or an outpost on its ground. `hours`, `star_lon` and `star_lat` are the game's [game]; the same reader gives VerseTime's directions for Hurston, Daymar, ArcCorp and Monox to 0.004 degrees (T1111). `start_deg` is in no game file we know of: it is VerseTime's figure for that body [ref], kept by the body's place id in `daylight.hand.json`, because bodies whose turns are as long need not turn together. Nyx I, which VerseTime does not have, has the angle of Hurston and Daymar, checked there on builds 13468618 and 13486822. On every body VerseTime has, the clock made of these equals its own to 0.001 degrees (T1144). `checked_change` null: a body never checked by us, `err_min` 30. After a patch a body is unchecked: when a sighting on it agrees, set its `checked_change` and run the generator; a sighting counts for its own body alone. `places`: the 523 landing zones and outposts on the 26 other bodies, [x, y, z] in whole meters in the body's own frame (`in_frame`: microTech's container is turned by half a turn, Pyro's all by -85.230 degrees). On the ground means within 5 km of the median distance of the body's places from its center, which leaves out what hangs in space (Grim HEX). They are not written as `local` into `locations.json`: `names.py` and `put_log_numbers` read that as "a place of the planet's own file". A body with no row stands in `_meta.left_out` with its reason: Fuego does not turn, Pyro V has no place on its ground. It also has the ground of each place, worked out by `build_grounds` from the planets' own files (plan T1150): `lands` (one word a place), `mixed`, `trees` (scattered trees stand there) and, for Nyx I alone, `trees_fit` (trees can grow there by the plants' ranges, which is not that they stand there). A body whose files are not as the reader knows them goes to `_meta.left_out_land` with its reason and the rest is built; Crusader is there as a gas giant. A patch that adds a surface name stops that body until `LAND_SURFACES` has it. |
| Places from slot presets (`ores.json`, T655) | An ore no spawn table places can sit in a location's own harvestable slots: a slot preset (`SubHarvestableMultiConfigRecord`, its configs written in it or named `SubHarvestableConfigRecord`s) bound by a HarvestableComponent in a container's `entdata/*.entxml`, which the generator scans in every container the hierarchy reaches [game]. In 4.10.3 that places Sadaryx at the QV Breaker Stations (five on the star map, BRK-127, -204, -320, -425, -546, each a spot; 36 hidden, in two groups) and Carinite, Carinite (Pure), Jaclium and Saldynium in an Orbageddon cave preset under Aberdeen and Daymar (whether that event cave spawns outside its event is [verify]); Vlk Limpet is still nowhere. A slot row's `share` is of its config's slots, not of a place's spawns; how many slots a place has is not read. Ores the spawn tables place (Aphorite, Hadanite, Janalite, Dolivine, in about 60 cave, facility and station presets) are left out on purpose (`only_unplaced`). That a hidden place is reached by contract is inferred. A hand-only spot has `ores` null in the catalog's place chooser (`_spot_ores` counts ship ores). |
| Salvage readings (`salvage.json`, T063) | Made from the mining placement presets' four `Salvage_` groups (22 of 49 presets): 25 classes, readings at 56 of the 86 ore spots (79 until T655 added the seven spots of slot presets, none with a salvage group), and every preset's in `any`. That a group reads the sum of its pieces is [ref], not seen. `clustering` (`probabilityOfClustering`) is kept as the record gives it: 25 and 40 on the Legendary and Epic rock presets, 0.1 to 0.8 on the hull pieces', whose scale is not known [verify]. The one test made of it is "under 100", which gives the lone rows: a hull piece at 2,000, and in `ores.json` the `alone` reading of 10 Legendary and Epic rock classes, never in `sizes[]`. The cargo containers' 1,700 is listed because it equals the Avenger Titan derelict's; whether a ping shows a container that way is [verify]. Terminus lists Stanton's salvage and belt rocks because the game's own `pyro6.socpak` binds Yela's belt preset there [game]; whether that ring spawns in play is [verify]. No hand file. |
| Contract kinds | **The lookup order is in the file's `_meta.lookup`, and readers must follow it** (`refdata.contract()` does): the contract name, then the generator when all its contracts agree, then the title, then the rules, then "mission" and the unmapped list. Unverified: that a legacy contract prints its generator's name in the marker line. |
| Ships | Cargo is counted in 1.25 m grid cells. Many ships carry their grid outside the default loadout, in a vehicle definition this build stores encrypted; there the cargo comes from the one cargo-grid record named for the class (`cargo_how` says which) **[verify]**. All 5 fleet ships of 2026-12-07 resolve (the 11 of 2026-11-23 did too). 226 classes have several grids named for them and carry no figure. `operator_modes` (T218, fix round T252): the name of the pilot's seat's record, a key of the table's top-level `operator_records` (each record's lists once: `SCM`/`NAV` from `masterModes`, `by_master` from `operatorModeByMasterMode`); `pilot_seat` the seat item. The pilot's seat is the loadout's seat item on a port named hardpoint_seat_pilot, hardpoint_pilot_seat, hardpoint_seat_pilot_left or hardpoint_pilot_chair; with no such port, the seat item whose name ends in `_Pilot` (not a co-pilot's: the Ironclad and Ironclad Assault, the CRUS Starfighter Ion and Inferno); with none, one record carried by every seat not named for a turret (no class in 4.10) **[verify: the vehicle definitions that name the seats are encrypted]**. 1,008 of 1,099 classes have one, 14 records; the Ursa Medivac (a ground vehicle) has none. ships.json: 343 KB before T218, 713 KB with T218, 455 KB now; held in memory by RefData 0.22 MB before T218, 2.58 MB with T218, 0.26 MB now (load 16 / 70 / 19 ms; tracemalloc, T235's mem.py). |
| Ship weapons (`ship_weapons.json`, stage EN of plan T1049) | The stream names a weapon by its class with an entity id behind it, not by the display name CIG's `types.proto` promises [seen, the capture of Dec 19]; this table gives the class the name the game shows (the record's `AttachDef.Localization.Name` in `global.ini`), its size and its kind [game]. 425 classes on 5.0.205.33738, the ones no player can fit among them. 21 typed as a weapon have no entry, each with its reason in `_meta.left_out`: 15 have no name in `global.ini` (the Hyūn's own mining laser and the Perseus's two torpedo racks among them), 6 lack the component that makes them a weapon (caps on rack ports). A size 3 tractor beam is typed SalvageHead in the records; its fire actions make it a tractor beam here. Only guns have been seen in the stream's list (the Golem Teach's two, not its Pitman or its racks); the tools and racks are in the table in case another ship sends them. |
| Shops | Of 310 shop names, 110 are shared across a chain, so for those the place is the last inventory location in the log. |
| Refining | The game's records hold no numeric cost or time for a method, only a speed and a yield grade with text; nothing was invented. Levski has the shop but not the amenity. `refineries.json` carries UEX yield rows in git, and the user decided on 2026-11-27 that they stay. |
| Prices | `data/reference/prices.json`, git-ignored because prices age by the day: built from UEX's tables saved on 2026-11-27. A copied snapshot file gets a new date, and `--check` then says the prices would change. |
| Controls per mode | The choice of controls is in `controls.hand.json`, each marked flown, unverified or trial as root [`../AGENTS.md`](../AGENTS.md) has it. The wording is read from `tools/regen_cards.py` without running it. Each part names the actions its words describe (`parts[].actions`, `[actionmap, action]` pairs in the rig row's order; plan T781 stage K2), read from `web/rig/rig.json`: the row's actions of the part the wording was taken from (the mode's card variant where the row has one, else the primary job, the game's default left live on the trigger, *Weapon Preset - Fire*, included; for a tap or hold item, that job's); `[]` on an unbound control. A control `rig.json` lacks, or a `rig.json` that cannot be read, stops the run. Of `rig.json` only what is read (each row's id, its actions' part, map and action, its jobs' press and actions) is hashed, into `controls.json`'s `_meta.inputs` alone: after an action moves on the rig (`python tools/regen_cards.py`), rebuild the tables, as `--check` and `tests/test_reference.py` then say; a status, a wording or a disc moves nothing. `tests/test_reference.py` (`StripActions`) checks every part against `rig.json` and `MOZA.xml`. |
| What an ore crafts (`crafting.json`, plan T277 stage PC) | Written by `python tools/guide_catalog.py dashboard` from the game's blueprint records (`Data\Game2.dcb` and `global.ini` in `Data.p4k`), never with the SCMDB extract, so it is game data alone and the same on a clone with no private data. Per ore, over the player blueprints that take it: how many, of which kinds (the dashboard's words for the category records: armor, personal weapons, ship weapons, ship components; a category with no word keeps its record name and is listed in `_meta.unmapped_kinds`), up to four stats its quality moves, and up to three items that take the most of it (`top`); an ore no player blueprint takes has no entry. An item with no name, or with a name made from its record, is never in `top`. 18,433 bytes for build 4.10.201.48085 (36 ores, 4,341 uses; the Yormandi eye is listed as no ore) [game, written 2026-12-05]. `--check` answers 0 when the table is current and 1 when it would change, and writes nothing; `_meta.generator` is the hash of the whole tool, so **any edit to `tools/guide_catalog.py` makes `dashboard --check` answer 1 until the table is written again with the game closed**. `RefData.crafts` reads it at the service's start and words it; a missing or damaged table only leaves the crafts lines out. `tests/test_reference.py` checks it. |
| The blueprint table (`blueprints.json`, stage AC1) | `reference/blueprints.json` is the dashboard's blueprint table, written by `python tools/guide_catalog.py blueprints` from the game's records alone, never with the SCMDB extract (game closed or not; about 20 s, 42 s seen on Dec 10 with the game running); `RefData` reads it at the first blueprint lookup (`has_blueprints`, `blueprint`, `blueprint_keys`, `families_awarding`) and the service builds `GET /api/catalog/blueprints` from it at its start (`_build_catalogs`; the route's body is `_api_catalog_blueprints`, its revision in `board_hints["catalog_revs"]`: ruling U121). Its row and the lookups are in STATE.md, "The blueprint catalog". Game data alone: it is built with `Builder(src, ores, {})`, so nothing of SCMDB's and nothing private reaches it (ruling U119). **A second file has the same name:** SC Guide's `guide/data/game/live/blueprints.json` (git-ignored, written by `python tools/guide.py kb build`) is the Guide's whole catalog, from the same `Builder` with no extract; the dashboard never reads it. Which blueprints the user owns (SC Guide's store, `guide/data/user/state.json`) is private and read by nothing in the dashboard: no blueprint is marked owned. After a patch: `build_reference.py`, then `dashboard` and `blueprints`. `--check` answers 0 when the table is current and 1 when it would change, and writes nothing; an edit to `tools/guide_catalog.py` moves the `_meta.generator` of this table and of `crafting.json` alike, so after one run both commands. 1,627 rows, 1,038,277 bytes for build 4.10.201.48085 [game, written 2026-12-10]. The service with it, measured on Dec 10: 39.0 to 40.8 MB private working set, against 37.3 to 39.1 MB on `main` at 02c4271 (the slim table about 1.5 MB, its read's peak 4.2 MB, the catalog's bytes 0.53 MB). `tests/test_reference.py` checks it; the tool's own tests read five invented player blueprints, `tools/guide_catalog_fixture/blueprints_records.json` ([`../tools/AGENTS.md`](../tools/AGENTS.md)). |
| Mining modules (`mining.json`, plan T544) | The laser's and the 29 modules' figures are the records' [game]; the formulas (resistance walk, reach, window, seconds) were read in `StarCitizen.exe` for plan T544, not seen in play (`_meta.lookup` has them). The rule's constants are typed in `mining.hand.json`: the fitted laser by its record (`laser`: since Dec 10 the Golem Teach's Special's Pitman, DECISIONS PG-26; the Prospector's Helix I and Hofstede-S1 earlier that day, PG-25 and PG-24; the MOLE's Hofstede-S2 from Dec 9, PG-23; the Pitman before), and under `rules` a rule for each head the user can fit (the Pitman's alone since PG-26), so a switch changes `laser` once the head's rule is there: the default set (a set names one module for each of its laser's slots: Rieger-C3 + Focus III in the Pitman, which has two, since Dec 19, DECISIONS PG-36; two Rieger-C3 from Dec 12, PG-28), the harder rungs in order (two Rieger-C3 since Dec 19, the spare in the Focus III's place; one Overrun and one Deluge, the pair the user crafts, since Dec 13, PG-28's amendment, two Overrun before; then two Surge, fired), and the optional `trip` (Overrun + Deluge since Dec 13, two Overrun before: the set fitted on the ores where the laser alone keeps under its `under` of its power), and the optional `by_ore` (a set of the user's own for an ore, keyed as in `ores.json`, which takes the default's place there whatever the trip rule says, `trip` false, and the rungs are measured against it: two Rieger-C3 on Taranite and two Focus III on Hephaestanite since Dec 21, DECISIONS PG-38); `build_reference.py` lists a rung on an ore only when its reach over that of the set before it on the ladder, as the table rounds a ratio, is `MINING_RUNG_MIN` (1.05) or more, the set before it being the fitted set (since Dec 13, T689) or the rung listed last (since Dec 19, T1073): a smaller gain is noise in an unproven reach (Laranite's Overrun + Deluge, x1.0025 as far as two Rieger-C3, is left out for it); then the gadget (the last resort, on top of the last rung) and its threshold, the target mass, `mass_proven`, `tools` (the user's tool for each rock class, whose records each build checks: the ship, the ATLS GEO and its laser, the Pyro RYT Multi-Tool with the OreBit) and `flown` (the user's reports per ship ore). A `laser` with no rule, a rule with a key other than `default`, `harder`, `trip` and `by_ore`, a `by_ore` that is not a map or names an ore `ores.json` does not have or no ship mines, a bad `tools` or `flown`, a name that is no module (the menu name without " Module"), a set that is not one name for each of its laser's slots or an empty `default` stops the run, nothing written; the rule of a head not fitted is checked against that head's own record at every build. `reach`, `bare_reach` and `computed` are rock masses and **unproven** while `mass_proven` is false (the player met rocks that read impossible below the computed reach): show the `ratio`s, which need no mass. A ship ore's figures are those of its least-reach ship rock at the middle of each composition part (no ship rock's part has a `chance` under 1 in 4.10.3; the rule does not read it). The rule is pure (`mining_table` and below): `tests/test_reference.py` `MiningTable` and `MiningRule` run it with no `Data.p4k` and hold plan T544's expected figures. |
| The guild jobs (`guild_jobs.json`, plan T1127) | Sizes, turrets, generators and guard spots are the game's, read with the planet's own file (`tools/scguide/kb/surface.py`, `turret_sizes`, `generators`); the ratings are ours [inferred], the words are cut from SC Guide's plan and say less than it. **The ratings say how to go in** (T1142, DECISIONS PG-43): green and yellow by air, red better on the ground. A target: a size 6 is yellow over desert or grass (`land`, the game's word for the place) with at most 10 guard spots outdoors and else red, a size 8 red; in a forest or a swamp a size 3 is yellow (T1136: turrets shoot through trees, the user's shots do not [told, Dec 23]). Generators (T1256, PG-43): green with nothing over size 1; with more the user goes in on foot and shoots the machine from outside, so one machine and no size 8 is green over desert or grass and yellow elsewhere, all the rest red: give it back. A terminal: green with no turret, or with one size 1, at most 3 spots and no forest or swamp. A step's `red` is said for the `rule` at a site rated red; `board` is `go`, `harder` and `ground`, each a phrase or names, with a reason each in `why`; `words`: what a job calls the three in place of the page's words; `on_foot`: no clock of the turrets for it; `way_in`: the way with the Clipper and the Pulse, over `opening`, the M80's by air. A job whose prize is owned is `leave` with `why` and nothing of how it is flown; as it was it stands in `tests/samples/guild/jobs_flown.json`, which the tests put back. `halls`: where to fly to; `board` is for the first, `at` for the second. The builder refuses a name the build does not have, a name in `board.go`, `harder` or `ground` that is not green, yellow or red for the job's first step, and a text over its bound (`GUILD_BOUNDS`); `tip` is said at the board, `drop` in place of the plan at a held job's site rated red; a site note whose `is` no longer equals the site is left out, printed and named in `_meta.left_out`. After a patch: run the builder, read what it refuses or leaves out, then the words. From a worktree the builder needs `--p4k`. |

**Positions and nearest refineries (T534).** `locations.json` `pos` (meters, system coordinates [game]) is
read by `RefData` once, for distances only (`place_pos`, `spot_pos`, `refinery_places`): 166 places have
one. A spot's position is its one place's; a spot that lists several places (the asteroid-base groups) has
none, nor have belts and clusters (10 of 86 spots since T655, with its two hidden breaker-station groups; 8 of 79 before). `refinery_places` is refineries.json's `places` with a
position, less the nine PYAM-FARSTAT stations (DECISIONS VW-42); in 4.10.3 that is exactly the 20 places with
`refinery_shop` true. The bonus per station is never in the game's files (T532): an ore with no report has
an unknown bonus, not 0 (Aslarite, Ouratite, Riccite and Stileron have none anywhere).

**A planet laid out in one file (Nyx I, T1074).** The log has no codes for its places. `<Update Inventory Location>` gives a number instead: `Landing [0] -> Location [planet]` over it, then one non-zero number per step in (region, town, site) and back out [seen, three flights, Dec 18 and 19, 2026]. The planet's number is worked out (`log_id` in locations.json: CRC-32C of the star-map record's guid, each 8-byte half reversed; 39 of 39 known pairs [seen]); the others are in no table: how the game makes them is not known, but they last (region Planters Claim was 2368285478 on Dec 18 and 19 [seen]). `state._ground_moved` takes the depth from the numbers; `_name_ground` takes the names from the sites the game loads around the user (`site_loaded`, the `InitializeSlotMetadata` lines): a region or town needs 5 of the newest 60 and twice the next one's, ground with no name of its own (it loads only close by) or somebody in a town's zone (`town_zone`) settles the town, and a town already given to another number is never taken again. SURROGATE lines are not used: they come for towns all over the planet at once. `location.how` is then "surface", its code the town's entity name (else the region's, else the planet's). The game's stream stops at "Nyx I" [seen]. A quantum target given as a number is named as "Each number is a place of the star map (T1080)" says; `planet_seen` comes at sign-in too and is never an arrival. A jump down to a town ends at its hub site, whose name the star map shows: `surface["at"]` holds it until the numbers give another region or town, or the planet alone (`_site_at`).

**A town's name on the star map (T1081)** = the name of its guild hall's site (25 of 99 towns: every one a hub a quantum jump can end at); a town with no hall takes its largest site by radius, marked as a guess (47: the four outlaw strongholds and 43 lone sites, most with one site); a town with no named site has none (27). Generator: `surface.map_site`, so `surface_sites.json` (`map_name`, `map_site`, `map_guess`) and `locations.json` (`map_name`, `map_guess`) both hold it; `build_reference.put_map_names` puts it on the towns of `ores.json`'s `nyx-i`. That the map shows site names and not town names is the user's word [told, Dec 19, 2026]; that a guessed name is on the map was not seen.
`locations.json`: 742 places from `tools/scguide/kb/surface.py` (`build_surface`; kinds region, settlement, outpost, terraformer; `local`, `region`, `town`, `run_by`, `stance`, `armistice`, `pads`, `freight`, `guild_hall`, ...), `unnamed` (town -> its unnamed ground). `ores.json` `nyx-i`.`towns`: each town's share of each ground within 15 km.
Mining: cards word the ore's ground near the town ("arid ground, 87% near Rocky Hold"), with no town its region and three towns ("arid ground: Planters Claim (Amity Gables, Green Ward, Happy Crossings, ...)"); ores whose ground is near come first. Best spots: Nyx I's `body` words its ground, region and two towns (`bestspots.ground_text`).

## Running

```sh
python dashboard/tests/run_parallel.py                  # the whole suite, in parallel (-j 10): the usual way
python dashboard/tests/run_parallel.py -p "test_page*.py"   # some files, in parallel
python -m unittest discover -s dashboard/tests -p test_cli.py   # one file; without -p, the whole suite in one process
python dashboard/scdash.py timeline                     # the current Game.log
python dashboard/scdash.py timeline "26 Nov 26 (15 11 12)"   # a session by a piece of its name: a backup, or Game.log until the next launch
python dashboard/scdash.py timeline <log> --json        # the same as data; --all adds minor lines
python dashboard/scdash.py places                       # every log read for the places 5.0 logs as a number (T1109)
python dashboard/scdash.py sun ["<place>"]               # is it light there and until when: here, the jobs, the 25 guild halls (T1108)
python dashboard/scdash.py sun "<place>" --time "9:00 PM" [--date 2026-12-24]   # ... and at that time
python dashboard/scdash.py sun "Nyx I" [--region planters] [--halls] [--hostile] [--ground desert | no-trees] [--all]   # some of a body's places (T1178)
python dashboard/scdash.py sun "Nyx I" --halls --local 22:00   # when it is 22:00 there by the place's own sun; --time is this PC's clock
python dashboard/scdash.py sun saw sunrise [--at "<place>"] [--time "7:20 AM"] [--date 2026-12-23]   # what was seen sets the clock
python dashboard/scdash.py timeline --list --since 2026-11-26   # sessions: local start, length, how it ended
python dashboard/scdash.py telemetry-facts [--log PATH] [--live DIR] [--data DIR]   # the game's telemetry facts, files only
```

**`telemetry-facts`** (plan T981 stage A7, `scdash/telemetry_facts.py`; plan R15) is what tells the lead, after
a session, whether the game's telemetry stream worked and why not, with no question to the user: run it once
after the user's first 5.0 session, and read the result against the plan's LIVE-day table (plan T981 section 6,
`.claude/scbot/notes/T981/PLAN.md`, git-ignored). It reads files only and is light enough to run while the game
runs. It prints four parts under a `Source: sdk` line: the session (the log's size, write time, first and last
line times, and its start-up block's build and branch lines); every log line holding one of its phrases
(`Local services`, `GameTelemetryService`, `telemetry passphrase`, `New telemetry passphrase`,
`SERVER_GAME_TELEMETRY`, `GRPC_CLIENT_SERVER`, `server.game.telemetry`, `grpc.client.server`, `Client
disconnected`, case ignored; at most 200, each cut at 240 characters), with its line number and the phrases no
line holds (`Client disconnected` on a line that names a passphrase shows a Regenerate in the game's Options); the
game's side as `telemetry_auth.read_switches` gives it (the switches, the port, the profile's state and each
file's write time, the profile's against the session's times: "written before / during / after the session");
and our side, `service.log`'s `telemetry:` lines since the log's first line (its rotated copy first) and
`status`'s telemetry lines, or "The service is not running". The passphrase is not read here: whether one was
found, and its length and shape, is what `scsdk/bin/scbridge.exe facts --live DIR` says. A line that
names a passphrase is not shown, whatever else it says (T1060, after review T1057): its number, its time and the
phrases it holds are, since Python does not know the passphrase and so cannot look for it; our own service's
lines that say the word in the reader's fixed reasons are shown. One holding `Bearer ` is cut there, before the
cut to 240. It connects to nothing but the dashboard's own status call
(`cmd_telemetry_facts`, to the dashboard's port); as a `telemetry*.py` file it is under
`tests/test_telemetry_static.py`'s rules. Exit 0, or 2 with no log. Tests: `python -m unittest discover -s
dashboard/tests -p "test_telemetry_facts.py"`.

**The routine (the user, 2026-11-30):** for a small change, run the test files it touches; the
whole suite, through `tests/run_parallel.py`, before any stage or fix round goes onto `main`.

**Real-browser tests run by default (T350 R22, stage E).** On 2026-12-05 the test browsers locked
the user's Windows account 13 times: each headless Edge started with a fresh profile, which tried a
blank-password Windows sign-in (T345). Since T347's fix, every test browser starts through
`tools/headless.py` (the next paragraph), which prepares the profile so the browser makes no sign-in
and guards the launch; stage P of T350 proved it on 2026-12-05 (no failed sign-in in any step, the
check seen answered by the prepared profile in Edge and in Chrome). Every test class that starts a real Edge
carries `@browser_gate.real_browser` (`tests/browser_gate.py`), which runs it when
`SCDASH_BROWSER_TESTS` is unset, empty or `1`. **Any other value** (`0`, `false`, `off`, `no`,
` 1 `, anything) switches them off: the class skips with a reason that names the variable, and the
tripwire refuses every browser start. A session or crew member that switched them off says in its
report that the browser tests did not run. With them on:

- **The first browser of a run may wait ten seconds.** A start is the canary (the next paragraph)
  when there is no proof from the last ten minutes for that browser and that version of the helper;
  only a canary or `prove` writes one. So in a long run a start waits ten seconds about once every
  ten minutes.
- **Nothing starts while the account's bad-password count is not 0.** A count that is not 0 is an
  earlier failed sign-in that Windows still counts, and it would hide the next one: when the last
  failure is more than ten minutes old Windows sets the count to 1 again instead of adding, so 1
  stays 1 [ref: MS-SAMR; verify: not seen here, it needs a failed sign-in; the ten-minute window is
  seen in `net accounts`, 2026-12-06]. It clears at the user's next good sign-in (locking and unlocking the PC once does it).
- **A run with the latch set, or with a count that is not 0, fails loudly instead of skipping.**
  The latch is `%LOCALAPPDATA%\scdash\testbrowser\TRIPPED.json`. Each browser class then errors
  (`headless.GuardTripped`, `headless.GuardUnavailable`), and a latch at the end fails the run.
  `python tools/headless.py status` shows the count and the latch, and starts and writes nothing.
  What a session does then is in `prompts/AGENTS.md`, "Browser tests and the guard".

**The tripwire.** The same module's tripwire, armed with the gate on or off, wraps `subprocess`, `os.startfile`, `os.system` and the `os.spawn*` / `exec*` calls,
and they refuse a browser start before a process exists (`BrowserLaunchRefused`, a `RuntimeError`, also said on
stderr): a program that is a browser (`browser_gate.BROWSERS`: msedge, chrome, chromium, ..., or the
path in `SCDASH_EDGE` or `CARD_BROWSER`); a launcher (cmd and its `start`, PowerShell, explorer,
rundll32, a shell, or shell=True) whose words name a browser or a web address or page, the default
browser's routes; a batch file (`.cmd`, `.bat`) whose words name a browser (a web address passes:
the stand-ins are batch files given URLs); and a web address or page handed to `os.startfile`. Other
programs pass whatever their words say. With the gate on, the one start let through is one made
inside `tools/headless.py`'s own launch call, in that thread (`browser_gate.from_helper()`, which asks
the repo's own helper's `in_launch()`; T350 R19); with it off, none. So a test with a browser command
line of its own is refused whether browser tests are on or off. Not covered: a process started through ctypes `CreateProcessW` or
`_winapi.CreateProcess` directly, a child started with -I, -E or -S, a Python with a `._pth` file, a
child given an environment without `PYTHONPATH`, and children that are not Python. It is loaded in
the test process by `scdash_testlib`'s import (every test file loads it, directly or through a helper,
which `test_browser_gate` checks, with a plain `python -m unittest` run too), and in every Python
process a test starts through `tests/browser_tripwire/sitecustomize.py`, which it puts first on
`PYTHONPATH`. `run_parallel.py` imports it as well (so every unit's process has it before unittest
starts), prints whether browser tests are on, and fails the run when the run folder's
`browser-refusals.txt` has a line: a refusal a child process swallowed. A new test class that calls
`Edge(...)`, itself or through a base class in the same module, needs the gate, or
`test_browser_gate` fails; a real browser started another way (a module-level helper, `setUpModule`,
a direct `Popen` of `find_edge()`'s path) is not found by that check, and the tripwire refuses it at
run time, as an error. A stand-in browser must not carry a browser's name. Capture scripts that use the test pages' `Edge` (`screenshots/capture.py`) import
`scdash_testlib`, so they start their browser through the helper, and refuse to start one while the
variable switches browser tests off.

**Every test browser starts through `tools/headless.py` (T350, stage S).** `test_page_browser.Edge`
makes its profile with `headless.new_profile("scdash-edge-")`, starts Edge with `headless.start`
(the class's own switches as `args`; `Edge.command` returns `headless.command(...)`, the helper's
shared part first: `--headless=new`, the profile, `--disable-gpu`, `--no-first-run`,
`--no-default-browser-check`, one merged `--disable-features` that always holds
`msWindowTabManagerPublic`), and its `_end` calls `headless.ended()` last, after the browser is gone
and the profile removed, which raises when the guard finds a failed sign-in. The helper seeds each
profile's `Local State` with an answer to the browser's blank-password question, dated 2100, before
every launch, reads it back and starts nothing when it does not hold, so the browser makes no
Windows sign-in. Its guard, on Windows: no browser starts unless the account's bad-password count
(read with `NetUserGetInfo`, never a sign-in) is 0; a count that moves off 0, or a locked account,
writes the latch `TRIPPED.json` in `%LOCALAPPDATA%\scdash\testbrowser\` (`SCDASH_TESTBROWSER_STATE`
moves it; tests point it at a temp folder), which stops every later launch from every process until
a person removes it, on the user's word; and a browser started without a proof made in the last ten
minutes is the canary: it runs alone under a machine-wide lock for ten seconds, the count read every
half second, so the first browser class of a run waits ten seconds. The helper starts every browser without Windows' `__COMPAT_LAYER`, under which Edge relaunches
itself (T473, T475), so the process started is the browser; a canary whose started process ends
inside its hold raises `CanaryEnded` after the full ten seconds (count 0, no latch, no proof).
`Edge._end` waits up to 5 s after the kill for the profile's `lockfile` to go; one still there fails
the test and leaves the folder. `test_headless_browser.py`'s `ProfileSingleton` starts the browser
with the variable unset and set and asserts each time that the process started is the browser
DevTools names. `python tools/headless.py status`
prints the count, the latch, the last count read and the proof, and starts and writes nothing.
`tools/headless.py prove` is run only by a task whose brief gives it the proof (T350 stage P did;
after a latch is removed on the user's word, the first launch is a `prove`), never by a crew member
otherwise. Every test that drives `Edge` or the helper with a stand-in (`EdgeHarness`,
`tools/test_headless_scan.py`, `test_run_parallel.Guard`) uses a fake account
read, a temp state folder and no canary hold (R14). `test_headless_browser.py` (a gated browser class)
asks a real test browser over DevTools whether GPU compositing is off, whether its profile's
`Local State` holds the seed or an answer the browser wrote back over it (blank false, a real date
not in the future: the browser's check writes its own value, and that write-back is part of a pass,
plan T350 §4 and §9), and whether the count stayed put. With browser tests on (the default), on
Windows, `run_parallel.py` prints the guard's state before the first unit and the count before and
after in its summary; a latch at the end fails the run, and its last lines say to stop all browser
work, tell the lead and leave the latch.

Measured with the gate off [seen 2026-12-05, T349, the game running]: the whole suite in about
2.6 min at -j 10, 267 tests skipped by the gate, no browser process from the run, the account's
bad-password counter unchanged.

Measured with the gate on, its default since stage E [seen 2026-12-06, the review of stage E, a
frozen copy of `main` with E's files, the game running]: the whole suite, 3189 tests in 23.1 min at
-j 10, OK with 15 skips (none by the gate) and 1 expected failure. `test_page_browser.py` ran as one
unit for 1267.5 s ("66 units (0 split)"): the runner splits a file into classes only when the timing
record holds a long time for it, and a run with the gate off writes its short time back (9.0 s, seen
the same morning), so the file is split only after a gate-on run that no gate-off run has followed.
The account's bad-password count was 0 before, after and in each of 287 reads every 5 s, and no
latch was written.

`timeline` reads `joysticks.expected` from `dashboard/data/config.json` (it takes no `--data`); a
refused list is the default, said on stderr so `--json` stays JSON. `timeline` and `replay` find the game's LIVE folder in the order every command uses (T222; one function, `config.live_folder`, since T248): `--live`, else `live` in `dashboard/data/config.json`, else `SCDASH_LIVE`, else the repo's place in the game install. `--live ""` skips config.json's `live`; an empty `live` in config.json counts as unset. A `live` the file holds and `load_settings` refuses, and a config.json that cannot be read, are said on stderr in the words `run` logs (`config: <note>`), once each (`timeline` of a log leaves the unreadable file to its joystick read). A log path given to either wins. Before T222 both skipped config.json (review T219). Also since T222 (review T236 N2): a plain `timeline` reads the joystick list before the LIVE folder (so its notes come first, and before a "LIVE folder unknown"); both "LIVE folder unknown" texts now also name `"live"` in dashboard/data/config.json; and `timeline --list` never reads the joystick list (it never did).

**The parallel runner** (`tests/run_parallel.py`, standard library only, not named `test_*`, so
`discover` never runs it; its own tests are `tests/test_run_parallel.py`, 27, about 30 s; built by
T113, its review's findings 1 and 2 fixed by T141):

- **Units.** Each test file runs as its own `python -m unittest discover -s dashboard/tests -p
  <file>`; a file whose last run took 150 s or more (`SPLIT_ABOVE`: today the three page files) is
  split into one unit per class with `-k <module>.<Class>.*` (a file's `setUpModule` and
  `tearDownModule` run once in every unit's process). At most `-j` at once (default 10), longest
  first, from a timing record in `%TEMP%\scdash-tests\timings.json` (only units that reached
  unittest's summary are recorded; read back, only finite numbers of 0 or more are kept: a string
  or a null there crashed every run until the file was deleted, T141) and the script's estimates
  before one exists. `-p` may be given more than once (a file matching any pattern), `--list`
  prints the plan, `--serial` runs the same units one at a time; the rest is in `--help`.
- **Output.** One log per unit in `%TEMP%\scdash-tests\run-<time>-<pid>\`; on the console a line per
  unit, each failing unit's blocks, the total in unittest's own form (with `units not finished=N`
  for a unit cut at its limit, crashed before its summary or not started), the wall time and what
  the run used, and after them every line of a unit's log that starts with `***`, with its unit
  (`said by the tests ...`; at most 40, the rest counted; T368's review, F1): a test's word to the
  reader, such as `test_privacy`'s when its log tests skip, which the console would otherwise not
  show. Only a line that starts with `***` counts: under `-v` a test's own print lands after its
  name unless it starts with a newline, as `test_privacy`'s does. Exit 1 on any failure, 130 after
  Ctrl+C or Ctrl+Break, wherever it comes (T141: during the listing too, and a second one while the
  running units are ended, which goes on; a unit whose log was being read when it came is still
  counted).
- **Processes.** Every test process is the runner's child, in its job object (kill on close, no
  breakaway); it ends only processes it started, through their handles (a unit past `--limit`, 45
  min, and every running unit on Ctrl+C). Killed, it takes everything with it **[seen: 70 processes,
  41 of them Edge's, gone at the first look]**.
- **Measured [seen 2026-11-30, an export of `6895cce`, the game not running]:** serial `discover`
  1692 tests in 2162 s; the runner the same 1692, same skips and expected failure, at every `-j`:
  -j 4 583 s, -j 8 302 s, -j 10 223 to 256 s, -j 12 212 to 227 s. From -j 10 the wall time is one
  class, `test_page_browser.FrameInTheBrowser` (212 to 231 s), not CPU (2.5 to 2.7 of 12 cores) or
  memory (5.3 to 5.8 GB committed at -j 10): the tests mostly wait.
- **Found under load:** `test_window_game.TicketWithTheGame` failed once in 9 parallel runs (and once
  in a serial run beside another suite): `GameCase.service` returned when the port answered, before
  `start_reading` had looked for the game. It now also waits for that first look (`probe.calls >= 1`).
- **The test browsers kept out of Alt+Tab** (T114, 2026-11-30): Edge hands its tabs to Windows'
  Alt+Tab list (`Windows.UI.Shell.WindowTabManager`), headless Edge included, and now and then a
  registration outlives its browser: Explorer then shows a dead "SC Dashboard" entry until it is
  restarted. The user's counts after an Explorer restart [seen]: a page run of the old harness added
  1, a run with 13 units cut at their limit added 1 more, and with the switch two page runs and two
  such cuts (28 browsers killed) added 0. Every test Edge starts with
  `--disable-features=msWindowTabManagerPublic` (`test_page_browser.Edge.NO_SHELL_TABS`) and
  registers nothing; `EdgeTabsStayOutOfAltTab` reads Edge's own log for it. Since T350 the switch
  comes from `tools/headless.py`, which puts it on every browser it starts: the tests' Edge,
  the Guide's app tests and the cards' renders.

`--list` reads only each file's first 4 KB and last 64 KB (`<SystemQuit>` was always in the last
714 bytes), so it lists all 409 backups in about 0.2 s. A `PSOCacheGen ...log` is skipped by name:
its first line looks like a session's. A lookup by name (`timeline "<piece>"`, and `replay`) reads
the current Game.log's first line the same way, so a session is found while it is still Game.log;
a backup of the same session, there only while the next launch copies the log, wins (T193). `tests/test_reference.py` belongs to the agent that builds
`reference/`.

The suite is 1615 tests (counted, not run, with T098's second fix round on its tree on 201559f, 2026-11-30; its last whole run was 1611 in 1681 s) and took 6 to 31 min with the
browser tests (seen 2026-11-28: 406 s with the game closed, 373 to 409 s with it running, other test runs going;
488 s for 804 and 495 s for the 865, each with the game running and another whole suite going; 955 in 447 s, four skips, with 4b-A on ddb0aad; 1035 in 688 s, T041 on 30c841c; 1107 in 654 s with the game running, T041 on fe0aded; 1169 in 764 s, four skips, T022 on b218e0c; 1236 in 759 s, four skips, T022's fix round on 5ac04a7; 1285 in 965 s, 12 skips, the game closed at the start and running at the end, T050 on 2b6189f; 1363 in 1088 s, 12 skips (four of them `test_actions` 11 to 14: `Data.p4k` is not found from a worktree), the game running, T026 with its fix round in its worktree on bfd7c95; 1333 in 1269 s, 12 skips, the game running, T004's fix round on 5c904f4; 1411 in 1239 s, 12 skips, the game running, T004 on 6f461dd; 1438 in 1196 s, the same 12 skips, the game not running at the end, T031 in its worktree on 2109eb8; 1455 in 1216 s, the same 12 skips, the game not running, T031's fix round in its worktree on 2109eb8; 1441 in 1411 s, 12 skips, the game running, T042 (settings S2) in its worktree on 2109eb8; 1452 in 1457 s, 12 skips, the game running, T042's fix round in its worktree on 2109eb8; 1496 in 1527 s, the same 12 skips, the game not running, T042's merge onto c4975b2 with its fix round 2, in its worktree; 1531 in 1852 s, the same 12 skips, the game running at the end, T043 (settings S3) in its worktree on b0d3d11; 1541 in 1633 s, the same 12 skips, the game not running, T043's fix round 1 in its worktree on b0d3d11; 1560 in 1612 s, the same 12 skips, the game not running, T027 (stage 4b-C) with its fix round 1 in its worktree on b0d3d11; 1605 in 1679 s, 13 skips (the 12 and `test_open`'s shortcut test, which skips outside a git checkout), the game not running, T027's merge onto c185945 with the gear test's fix, on an export of its staged tree; 1611 in 1681 s, the same 13 skips, the game not running, T098 on an export of its staged tree on 201559f); `-p "test_page*.py"`
runs the page's 131 alone (547 s with T004 on 5c904f4, 566 s on 6f461dd; `LightLookInTheBrowser` about 135 s of them, its walk of every element about 70 s). Stage 1's part is about 10 s
(the 100 MB flood test, which `SCDASH_FLOOD_MB` makes smaller, and the privacy test, which learns
names and ids from the newest local logs for up to 4 s); stage 2's process tests start and stop
real background instances (`test_cli.py` about 85 s for its 24 tests and `test_replay.py` about
27 s, both seen 2026-11-28 with other test runs going, stage 4's
`test_open.py` about 90 s for its 56 tests and `test_window_game.py` about 100 s for its 43, both
seen 2026-11-28 with the game running); stage 3's
`test_wiring.py` took about 16 s for its 81 tests after the wiring review's two fix rounds (2026-11-28); it is 113 with the
base color's, whose `Theme` classes alone take about 30 s (they start real instances for `--base`; seen 2026-11-28, T039). With 64 GB (since 2026-11-28) the suite needs no
`SCDASH_FLOOD_MB` while the game runs; on a PC short of memory, set `SCDASH_FLOOD_MB=5`.

The service (stage 2):

```sh
python dashboard/scdash.py start            # background (pythonw, no window); waits until it answers
python dashboard/scdash.py status [--json]  # pid, port, game seen, log offset, memory, CPU, pages
python dashboard/scdash.py stop             # stops it and writes data/stopped.json; `start` removes it
python dashboard/scdash.py run              # foreground until Ctrl+C, logging to the console too
python dashboard/scdash.py replay "26 Nov 26 (15 11 12)" [--minutes 1.5 | --speed 40] [--terminal]
python dashboard/scdash.py replay <log> --plan dashboard/plan.example.json   # with a plan of its own
python dashboard/scdash.py open [--portrait | --landscape] [--main] [--browser <program>]   # the window (stage 4)
python dashboard/scdash.py page [<name>]                # a page that stands alone (T1160): the service's address when it answers, else the file; no name: the list
python dashboard/scdash.py shortcut [--desktop] [--folder <dir>]   # SC Dashboard.lnk, running `open` via pythonw
python dashboard/scdash.py install [--print]  # the logon task (a Windows setting: only with the user's OK)
python dashboard/scdash.py uninstall          # removes it; a running service keeps running
```

Every service command takes `--data <folder>` (default `dashboard/data`); `run` and `start` also
`--port`, `--log`, `--live` and `--process`. An instance belongs to its data folder: the mutex name
is a hash of the folder, so tests and replays run beside the live one. Tests always pass a
temporary folder, a free port and a log of their own, and never touch `dashboard/data`, port 47826
or the real `Game.log`. `replay` refuses the live port and any folder inside `dashboard/data`, uses
port 47827 and a temporary folder by default (removed afterwards unless `--keep` or `--data`), and
writes the past log into `<data>/replay/Game.log` as its clock reaches each line, so the normal
follower reads it. **A replay never reads `data/plan.json`:** `--plan <file>` copies a plan
(refused over 1 MB, never through a link) to `<data>/replay/plan.json` and the board uses that;
without `--plan` a copy left there by an earlier replay is removed, so there is no plan. The board
runs on the replay's clock.

## Interfaces from stage 1 (what the service calls)

- `LogReader(path, names, opener=open_shared)`:
  - `.poll(budget=None)` once a second returns `'missing'`, `'waiting'`, `'idle'` or `'read'`.
  - `.state` is the current `State`.
  - `.take_lines()` gives the feed lines new or changed since the last call, each once, scrubbed
    as `to_dict(private=False)` scrubs (other players' names read "another player", the
    handle "you"), as copies. About 13 µs a line with 1,000 names held, 40 µs after a
    forgetting pass (the builder's measurement, 2026-11-28). The scrub alone, 1,000 names held
    (T391's `checks/timing.py`, best of three runs each, 2026-12-06, the game possibly running):
    a plain line 7.4 µs (7.0 before T391), after a forgetting pass 19.2 µs (18.7); a line with a
    gap character, searched in code since T391, 26 µs with a BEL (7.6 before, when it could leak),
    30 µs with a zero-width character beside a name (7.9), 42 µs with a BEL after a forgetting
    pass (19.5); a crafted 10,000-character text at most 42 ms (5.9 ms before). Lines of a session that ended in
    the same file are scrubbed with that session's names before its state is replaced. The
    service uses the call only as a signal that something changed; the page's feed comes from
    `State.to_dict(private=False)`.
  - `.take_finished()` gives summaries of sessions that ended because a new one began in the
    same file (to write to `data/sessions/`).
  - `.summary(complete)` is the current session's summary. A session that simply stops (a game
    crash) never reaches `take_finished()`: when the game process is gone, stage 2 calls
    `.summary(complete=True)`, which ends the session at the time of its last line.
- **Feed lines** have `id`, `rev`, `t`, `session`, `offset`, `kind`, `level`
  (`alert`/`major`/`minor`) and `text`.
  - `id` is unique within the session and stable across rereads: the event's offset and a small
    index, so a recovery line and its event's own line differ.
  - A line can change after it was handed out: a jump's line gets its route and fuel a
    millisecond later. It then comes out of `take_lines()` again with the same `id` and a higher
    `rev`; the page replaces the line it has.
- `State.to_dict(private=False)`: the state as JSON, with every other player's name the session
  has seen replaced by "another player" in every text (contract titles included). The user's own
  handle is replaced by "you" the same way. **In a text that holds a gap character** (T391:
  `words.GAP`, a character `clean_text` drops or one a page shows as nothing and `clean_text`
  keeps, `words.INVISIBLE_CHARS`, Unicode's default-ignorable code points; 6,284 in all), every run
  of them is read both ways, as nothing (the characters on its two sides touch) and as the edge of
  the text, and every seen name (a known one, a forgotten one, the handle) that is a whole word in
  either reading is hidden in whole. Put without readings: in the text without its gap characters,
  a seen name is hidden when each of its sides is the edge of the text, a character that is not a
  word character (`[A-Za-z0-9_]`), or a place where gap characters sat. Seen names that overlap
  are hidden together, as one "another player"; "you" only for the handle overlapping no other
  name. Nothing else is replaced, and outside the replaced spans the text is exactly `clean_text` of
  it (a kept invisible character stays in its place, beside a replaced name too). Names and the
  handle are held without gap characters (`state.norm_name`). The search is in code
  (`state._gap_replace`), compiles nothing, and is bounded: max(32 lookups a character + 256,
  20,000) a text, reached only with seen names of more than 32 different lengths and a dense text
  of more than 200 characters; past it the rest of the text is replaced (fails closed). A text with
  no gap character takes the names pattern exactly as before. **What is learned from a text that
  holds a gap character** (T416): a name is seen once a notice, an objective or a contract title of
  a known shape is read and its slot passes the handle test (`law.learnable`, `law.guessable`).
  Every shape test and the handle test read the text's **bare view** (`words.bare`: its gap
  characters out, and the spaces this leaves side by side or at its sides made as `notice_text`
  leaves them; for a whole notice also the own characters of markup that a gap character had split,
  and a trailing colon), so the same names are learned as from the text without gap characters, and
  held without them (`law.token` takes them out of every word). What is kept stays **as written**:
  a plain or nameless notice's text, a contract's title, an objective's text and the other kept
  fields of a notice (`events.KEPT_FIELDS`) are cut from the notice, by an index map from the bare
  view, from their first character to their last with the gap characters between them, so the
  scrubber still reads every run both ways; of split markup only its own characters are taken out,
  its gap characters stay (the notice's "cut text"). The bare reading is asked first and stands when
  it is a shape; when the bare view is no shape at all, the notice text is read again as written,
  exactly as before T416, so nothing hidden then for want of a shape is newly shown. A notice that
  is no shape in either reading is a tip, never shown, when the tip test says so for its bare view
  or for the text as written (T438). A contract is a player's when its title or a marker name says
  so as written or bare; a marker name over 200
  characters with gap characters in it has each run of them cut to one character before it is cut
  to 200 (`events._marker_name`). A text with no gap character takes the code it took before
  (`bare` gives back the same object). Tests: `tests/test_scrub_gaps.py`, and for what is learned
  `tests/test_learn_gaps.py` (the T416 design's cases C1 to C19, and C20 of T438);
  what this does not reach: *Known limits*, "Documented limits of the name hiding". `private=True`
  keeps them and adds `me` (handle, player id), for memory only. `build_summary` scrubs the same
  way. Either way, and in everything `timeline` and `status` print or dump, no text carries a C0 or C1
  control character or a bidi control (U+202A-202E, U+2066-2069, U+200E/200F/061C):
  `words.clean_text` takes them out where text leaves the state, so nothing in the log can steer a
  console or reorder the page's words.
- `LogReader.all_lines` (only with `keep_events=True`, for `timeline` and the tests) is a
  property: names forgotten since it was last read are taken out of it when it is read, in one
  pass, instead of at every forgetting pass. Its lines of the current session are as read
  (`timeline` scrubs each one it prints); lines of a session that ended are scrubbed when the
  session ends.
- `session.withheld` in `to_dict()` (and `withheld` in the summary) counts notices and contract
  objectives of a family that can name a player (law, comms, party, money transfer, beacon, a
  beacon's or a player bounty's objectives) in a shape the parser does not read, and one-word
  notices that can be a handle; each was shown as a neutral text. `session.withheld_tips` (and
  `withheld_tips`) counts the tip-shaped ones, which are never shown. `status --json` carries
  both; its text form prints `withheld` when it is above zero.
- `to_dict()`'s `server` is `{joined, count}`; `to_dict(private=True)` adds `shard` and
  `shards`.
- `State.unmapped()`: location codes with no name, for `data/unmapped.json`.
- `clock_facts(state, now)`: everything that needs "now" (session length, time in the world,
  hangar queue waited and stuck). The state itself never reads the clock; a test walks the source
  of records, events, state, summary, words and names for clock calls.
- `State.apply(event)` is for log events only. Telemetry readings never enter `State`; they are
  an input of `board.build` (T029's design: the service hands it the stream's model beside the
  state, "Stage 6 in the service" below), so they cannot move the session's last-event time or
  event count.
- **No line can stop or stall the reader.** A line that cannot be read becomes an `unreadable`
  event, counted in `state.session["unreadable"]` (for `status`); a failure while applying an
  event is counted there too. A time outside 2015-2099, and a number that is not finite or longer
  than 30 characters, also make a line unreadable. The follower settles its offset before handing
  lines on. `to_dict()` carries the count as `session.unreadable`, and `status` reads it there.
- **The preflight check** (`state.preflight`: `ok`, `text`, `order` "usual" or "differs",
  `missing`; and `"off": true` only while the check is off). The devices are a setting since T207,
  `joysticks.expected` in `config.json` (`config.example.json` explains it; read when the service
  starts, as `timeline` reads it), the AB6 and the MTQ by default. The check passes when every
  device of the list appears in the `Connected joystick` lines, in any order: a different order is
  a note, not an alert. The keyboard, MTQ, AB6 order worked on 2026-11-27 by the user's report; why
  is seen since 2026-11-28 (root `AGENTS.md` §1: the saved profile keeps each instance on its
  device by Product GUID). It fails red only when a device is missing, as in the twelve AB6-missing
  launches in logbackups. Each listed joystick stands for one entry at most (`match_joysticks`), so
  two identical sticks take two entries. With the MOZA pair every word is the one before T207
  (`tests/test_joysticks.py` pins it); another list names one missing device by its label and
  counts two or more, and its order note makes no claim (review T210 S1, S2); a refused list falls
  back to the MOZA pair, and the Preflight view says so in one quiet line (N1). An empty list turns
  the check off: `ok` null until the first joystick line and true from it (so the rig reader's
  gate, which waits for `ok`, still opens), no failure, no alert, the Preflight view's verdict
  "off". The board builds the red alert and the Preflight view from it; the page's strip shows Pass
  or Fail from `ok`, a quiet "Off" with the check off, and a quiet "other order" when `order` is
  "differs".
- **The preflight's gamepad row** (T630, Dec 11; [`DECISIONS.md`](DECISIONS.md) VW-57). The Preflight
  view also says whether the Xbox controller (the user's on foot and in ground vehicles) is
  connected, and how: "Connected by USB cable", "Connected over Bluetooth", "A gamepad is
  connected; how is not known" (an XInput pad with neither, such as an emulated one), or "Not
  connected. Only needed off the ship" with a quiet dashed "Not found". A notice, never a failure:
  the row is added after the verdict is decided, never read by it, raises no alert and moves no
  strip word. It is read live from Windows, not from `Game.log`: the log's `Connected xinput0:
  Gamepad` line comes at start-up and on a later connect, but there is no disconnect line, no link,
  and the Razer keyboard's emulated pad took a line of its own while it was enabled [seen, every log
  Nov 27 to Dec 11]. `scdash/gamepad.py` reads, every `process_check_seconds` and outside the lock
  (`Service._refresh_gamepad`, about 2 ms, the first read about 14 ms): USB = a started USB node with
  the Xbox One / Series pad's driver (`dc1-controller`, `xboxgip`; never by Microsoft's vendor id
  alone, which the Razer's disabled "Xbox 360 Controller for Windows" child also has); Bluetooth = a
  present HID collection `HID\{00001812-...}&Dev&VID_045E...&IG_`, made only while the pad talks over
  Bluetooth; else an XInput slot (xinput1_4) = connected with the link not known; else not found.
  USB is judged first, so the Bluetooth pairing Windows keeps listing while the pad is on its cable
  never makes it read "Not found". Each state was seen on Dec 11 with the user's pad (Series X|S, USB
  PID 0B12, Bluetooth LE PID 0B13): on the cable, over Bluetooth after it paired by itself, switched
  off (the Xbox button held about 10 s), and plugged in while off (it switched itself on over USB).
  No battery figure: XInput gives none on either link, and Windows' 79 % does not move on the pad's
  regulated lithium cells (the user's word). The reading reaches the board as `board_hints["gamepad"]`
  (`{"link": ...}` or null) and the model as `gamepad` (STATE.md, "`preflight`"); with no reading (a
  replay, another platform, a failed read, the tests' fence) the view has no row and its model no
  key, so every model pinned before is unchanged. Under the fence a spawned instance can be given a
  reading as JSON in `SCDASH_TEST_GAMEPAD` (the captures use it). Tests:
  `python -m unittest discover -s dashboard/tests -p "test_gamepad.py"` (26 tests: the link rule on
  the ids seen, the words, the notice rule over three samples, the service's pace, the fence).
- Stage 3 slots: `state.plan`, `state.timers`, `state.alerts`, `state.view` exist and are empty.

Every event is a frozen dataclass with `session` (the backup name the game gives the log) and
`offset` (byte offset of its first line): together its identity. `Event.to_dict()` and
`events.event_from_dict()` round-trip.

## Stage 2: the service, the server, the page

**Life cycle** (`Service.run()`, the docstring of `service.py` has it in full):

1. `run --background` with `data/stopped.json` present exits 0 at once: a `stop` stays stopped
   until `start` removes the marker. A foreground `run` ignores the marker.
2. The named mutex (`Local\scdash-<hash of the data folder>`) or exit 1. The OS drops it when the
   holder dies, so a crash never blocks a start; a stale `run.json` decides nothing.
3. Something answering on 127.0.0.1:<port> before the bind, or a failed bind: exit 2, with the
   health answer saying whether it is another dashboard or a foreign program. The pre-bind check
   matters: a program bound to 0.0.0.0 does not stop an exclusive bind to 127.0.0.1 [seen].
4. Below-normal priority, stale temporary files of a dead instance swept, a new token,
   `run.json` (pid, port, start time, token, and the process's own creation time), the server.
5. The `user` block of `state.json` is read before anything is saved over it. A `state.json`
   that cannot be opened (held without sharing, or a folder in its place) is never saved over
   until it has been read: one warning, and a new try every `state_save_seconds` and before each
   save. One that opens but is damaged (not UTF-8, not JSON, nested deeper than `json` reads,
   not an object, or over 32 MB) is moved aside first (stage 3 section). No game: read the last
   log once, write its summary if it has none. Game running: read from the top (a restart
   arrives at the same state). **Nothing in this step ends the service:** a read or write that
   fails is logged (`error in the first read`) and redone by `tick()`: the last log's read on
   the next turn, a summary (kept in a bounded queue) and the state save after
   `state_save_seconds`.
6. The loop: game running, poll the log every second (16 MB per turn while catching up); always,
   look for the process every 10 s. Process gone: read the rest, `finish()`, write the summary
   (a crash is only visible this way). A summary's file name is its start time and build, and an
   existing file is never rewritten, so no summary is written twice, across restarts too.
7. Shutdown: changes from the page refused (503) from the moment the stop is asked for, the
   front end stopped, the last state saved under the lock (so after a change already in flight;
   each wait bounded at 30 s: stage 3 section), `run.json` removed (only if it is ours), mutex
   released.

Exit codes: 0 done, 1 another instance holds the lock, 2 the port is taken, 3 a setup failure,
4 the web server's front-end thread has ended.

- A failed save of `state.json` or of a summary is not a setup failure: those are retried.
- `run.json` is different, because without it no command can find the instance, read its
  token or stop it. Its write is retried every 2 s, and after 20 s the service logs why and
  exits with 3. Until then `status` and `stop` see a held lock and nothing to talk to.
- The main loop looks at the front-end thread every turn, and at least every 10 s. When it
  is gone the service shuts down in the usual way and exits with 4, so the next start or the
  scheduled relaunch brings up one that works.

`start` launches the background process through `service.launch_background()` (pythonw,
detached, out of the caller's job), or, with the logon task installed, asks the scheduler to start
it (`_through_the_task` in `scdash.py`, stage 4: "Stage 4: the logon task" below).

**run.json is trusted only as far as the live process confirms it.** Healthy means the named
mutex is held *and* the health answer carries run.json's pid and start time. The mutex is the
truth: with nobody holding it, whatever answers on the port is not ours, even a program that
repeats run.json's answer. `status` reports it as another program, and no command sends it a
token (`stop` removes the stale run.json). A run.json without `created` matches no process.
When the lock is held but nothing answers,
`status` checks run.json's process: a live python(w).exe created at the recorded time (to the
millisecond, both read from one snapshot of the process table) is "ours, not answering" (hung,
suspended or busy), and `stop` and `start` refuse to act on it. No handle is opened to another
process but one kind (since T452, DECISIONS TL-13: `winutil.open_to_wait`, `SYNCHRONIZE` and nothing else, to the RSI Launcher's processes, so it can only wait for their end; never kept to the game's), and nothing in scdash ever signals, suspends or ends one (the messages it sends other programs' windows are three: T1243's, which shows the dashboard's own minimized window again without the focus, `winutil.bring_back`; and two `WM_CLOSE`: the service's to the dashboard's window, the one it opened itself (stage 4) or, at the RSI Launcher's exit, the one found by its profile folder (T452), and one to the RSI Launcher's main window after a game quit read in the log, with `window.close_launcher_after_quit` (stage LW); a `schtasks` that `task.run` started itself and that has not ended within 30 s is ended by `subprocess.run`'s own timeout, through the handle it holds); a test scans the source for
both. The tests end only processes they started, through their Popen handles, and stop `start`ed
instances through the shutdown endpoint; one that will not stop fails the test.
A killed run runs none of that (no tearDown, cleanup or atexit), and `start` launches out of the
caller's job, so on Windows the test run holds a job object (`tests/test_service_helpers.py`,
`contain_the_run`, done on import) with kill-on-close and no breakaway. Every process the run starts
is in it (a `start`ed or spawned instance, a replay, a stand-in game, a headless Edge); `start` and
`open` take their launch-without-breakaway fallback there; and the system ends them all when the
run's handle to the job closes, at the run's end, killed or not. Nothing is ended by its number, and
only the run and what it starts are in the job. `SCDASH_TEST_NO_JOB=1` runs without it: then `start`
and `open` really leave the caller's job, and a killed run can leave their processes behind.
`test_cli.Breakaway` keeps the first, breakaway attempt tested with a mocked launch either way;
`test_cli.Containment` checks the job (a killed run's instance and stand-in game end with it); it is
skipped only off Windows or with the opt-out set, and otherwise fails when the job is not on. In
`test_cli.py` and `test_replay.py` each clean-up is registered the moment its thing exists
(`addCleanup`), and the clean-up of an instance (`end_instance`) keeps asking while the folder's lock
is held, so one still coming up is stopped as soon as it answers (since 2026-11-28). Both modules
end with `assert_only_the_run_left()` (`tearDownModule`): the run's job must hold the run alone
again within 15 s, or the error names what is left, so a missing clean-up is not hidden by the job.

**Settings** are bounded on both sides (`config.BOUNDS`); a value outside is a mistake and takes
the default with a note in the log. `joysticks.expected` (T207), a list, is judged whole by
`config.judge_joysticks`: at most 8 entries, each a label (1 to 24 characters, unique), a name (1
to 128) and a GUID prefix (8 hex digits, or null for the name alone); a list that breaks any rule
is refused whole and the MOZA pair stands, with one note that names no value from the file.
`replay` copies the past log into its own folder first
(`<data>/replay/source.log`) and feeds from the copy, so replaying the live `Game.log` never holds
it open.

**Files in the data folder**, all written to a temporary file (`.scdash-tmp-<pid>-<hex>-<name>.tmp`,
a prefix only the service uses, swept at start when its writer is gone) and renamed: `run.json`, `stopped.json`, `state.json` (the public
state plus the `user` block: the quick timers and the view picked by hand; loaded at start, saved
at most every 10 s and only on change, and at once after a change from the page),
`places.json` (T1109: the places 5.0 logs as a number alone; "A quantum target given as a number" below),
`unmapped.json` (`locations`: codes with no name, at most 2,000; `contracts`: contracts the
contract table could not place, at most 500, keyed by a hash of contract, generator and title;
both merged across sessions, the oldest first seen going first), `state.damaged.json` and
`unmapped.damaged.json` (a damaged file moved aside; later ones `state.damaged-2.json` to `-5`,
the first copy never replaced),
`sessions/<start>_<build>.json` (newest 500 kept; an undated `session-<hash>` name counts by its
file time), `service.log` (1 MB, one rotated copy), `config.json` (the user's: read, and since
settings stage S3 one key of it written on `POST /api/settings`, "The settings pop-up" below),
`plan.json` (Claude's, read only). Every JSON file goes through `server.json_text()`,
so no text it holds can make it unsaveable (a lone surrogate becomes U+FFFD, a NaN null).

**Nothing is written through a link.** No write, sweep or prune goes through a junction or
symbolic link below the data folder: `service.link_on_the_way()` checks each part of a path with
`lstat`, following nothing. Such a write is skipped and logged once, and the service runs on.
`service.log` itself is checked (it is appended in place), and `replay` refuses a linked
`replay/` folder or file. The start-up sweep takes only names `atomic_write` makes: an ASCII pid
of 1 to 10 digits, 8 lower-case hex digits, an ASCII file name. A hard link is not covered by
these writes: it is not a reparse point. (The rig files served from `web/rig/` do exclude hard
links: stage 3 section.)

**The request guard** (`server.py`): every request needs exactly one `Host` of
`127.0.0.1:<port>` or `localhost:<port>` and an origin-form target, reads included; a
`Sec-Fetch-Site` other than `same-origin` or `none` is refused on every route. `CHANGE` routes
also need `X-SCDash-Token`, an `Origin` of this server, exactly one `Content-Type:
application/json`, a `Content-Length` of ASCII digits (at most 64 KB) and a JSON object (one
nested too deep is a 400). A longer body is answered 413 from its head alone; the worker then
ends its side of the connection and reads and drops the declared body, at most
`REFUSED_DRAIN_BYTES` (1 MiB) for at most `REFUSED_DRAIN_SECONDS` (1 s), never past the request's
5 s deadline, one read at a time (`Handler._drain_refused`, T444). The guard's 403s and its 415,
all given before the body is read, drain it the same way when there is exactly one
`Content-Length` of ASCII digits (`Server._unread`); a 411 (a missing, doubled or invalid length)
never drains. Before T444 the worker closed with the body unread: a socket closed while its
client's bytes are unread or still coming answers with a reset, and on Windows a reset that
reaches the client before it has read the answer throws the answer away, so a client late to
read (under load) got no answer (seen once, 2026-12-07, a 413 in `test_wiring.PickGroupRoutes`
at -j 10). Not drained: the front end's own refusals (431, its 403 for a wrong Host, 503), which
drain only what has already arrived (`_drain`), and a worker's 400 "bad target", 404 and 405.
Tests: `tests/test_refused_body.py`. `PRIVATE` routes and streams need the token
header and a `Sec-Fetch-Site: same-origin` that must be present; the token is never accepted in a
URL. Every `route()` and `stream()` call names its guard (no default), and `route()` refuses a
non-GET route without the token, so a later stage cannot register an unguarded endpoint by
mistake. The token reaches the page only inside the served HTML (`<meta name="scdash-token">`);
`/api/health` carries the program's name, pid and start time and nothing else. The page has a
strict Content-Security-Policy (no inline script or style).

**A connection takes a worker only with a complete head** (`_FrontEnd` in `server.py`, since
the fix round of 2026-11-27). One thread with `selectors` reads every new connection's head
without blocking:

- the first byte within 1 s and the whole head within 5 s;
- at most 16 KB and 40 header lines, refused with 431 the moment it goes over, before the rest
  is read;
- `Host` checked there (403);
- only then one of the 16 worker slots, or a 503 when all are busy;
- at most 64 connections waiting for their head, the oldest dropped beyond that.

The worker still runs the whole guard itself, and a changing request's body must arrive within
what is left of the 5 s (a watcher thread cuts it). A failed front-end turn is logged at
WARNING: the first in full, then at most one line a minute with a count. The `requests` and
`refused` counters are bumped under a lock.

Endpoints: `GET /` (`/app.js`, `/style.css`), `GET /theme.css` (the base color), `GET /daylight`, `/ores`, `/blueprints` and `/contracts`, each with a slash at its end too (`server.PAGES`: a page that stands alone, `docs/<name>/index.html` byte for byte, a 404 until it is built, no token in it, its own policy; `config.PAGES_DIR`, T1160; tests `test_pages_route.py`), `GET
/rig/rig.json` and `/rig/<name>.png` (stage 3), `GET /rig/actions.json` (the actions list, from the
data folder: "The actions list's start-up step" below), `GET /api/health`, `GET /api/status`, `GET /api/state` (the last payload), `GET /api/stream`,
`POST /api/shutdown`, stage 3's four `CHANGE` routes `POST /api/view`, `/api/view/live`,
`/api/timers/add`, `/api/timers/remove`, settings stage S3's `POST /api/settings`, and plan DX's `POST /api/dismiss` (a box dismissed by its key, stage DX-S). [`STATE.md`](STATE.md)'s last section has each one's
body, answer and error codes. At most 16 requests at once (once their head is in), 64
connections waiting for a head, 5 s to send one. The shutdown reason is logged through `repr()`,
cut at 80 characters.

**What the page gets** (one JSON line per event-stream message, `event: state`): `service` (mode,
pid, game running and since, log found, replay info, terminal on, and `theme`: the base color's
revision, no color), `clock` (`rate`, `real`,
`virtual`: the page's now is `virtual + (Date.now() - real) * rate`, which is the system clock in
live mode and the replay clock in a replay; `session_end` once the game is not running), `flags`
(clock-dependent facts the service computes: `hangar_stuck`), `state` (`to_dict(private=False)`),
and since stage 3 `board` (`board.build`'s payload, never null; [`STATE.md`](STATE.md)).
Sent only when it differs from the last one, merged to at most two a second, `retry: 3000` and a
keepalive event (`event: keepalive`, its data the interval in seconds) first, then a keepalive
whenever nothing was written for 15 s (`keepalive_seconds`), at most 4 pages; a closed page is
noticed within a second by peeking at its socket. Nothing half-read goes out while the service
catches up on a large log (stage 3 section below).

**Liveness follows the main loop** (T141). The keepalives come from each page's own thread, so
before T141 a loop stuck while the server answered looked live to the page for good. The loop
stamps a heartbeat (`_beat`) at each turn, under the lock, and at each piece of a read. A watchdog
thread (`_watchdog_run`, a look every `WATCH_SECONDS`, 1 s, `_watch(now)`) holds the one verdict,
`_stalled`, that the state `Hub`'s `stalled=self._loop_stalled` and `status`'s `loop.turning` both
read, so they agree and the first page to connect during a stall is refused too (review T143: each
page's thread judged for itself before). It says stalled once the stamp is older than
`LOOP_STALE_SECONDS` (30 s: the loop's longest healthy gap is its 10 s wait, capped by
`SERVER_CHECK_SECONDS` whatever the settings, plus one turn's work, about 15 s at worst) and has
stayed so, unmoved, for `LOOP_CONFIRM_SECONDS` (2 s); the next `_beat` clears it at once. After the
PC wakes from sleep `time.monotonic` (GetTickCount64 on Python 3.12 here) has counted the sleep and
a wait's time-out has not [ref: Microsoft Learn, WaitForSingleObject], so `_wait` waits in slices of
at most `WAIT_SLICE_SECONDS` (1 s) against its monotonic deadline: the loop turns within about a
second of the wake, inside the confirm window (review T143). `scdash.py open` opens nothing while
`loop.turning` is false: no page could connect, and the window would be a second one. While the
verdict holds, each stream ends within a second and a new one gets 503 before anything is written:
a reconnect gets neither a keepalive nor the stale state, so the page keeps its banner up instead
of flapping. Seen in headless Edge (T141's probe, with the bound patched to 4 s and a loop held 45 s):
before, no banner at all; with streams ended but reconnects accepted, the banner flapped every
few seconds; as built, the banner went up 4.5 s plus the page's 2 s after the bound and stayed up
until 3 s after the loop turned again. The stall is logged once (`the main loop has not turned
for N s`) and so is its end (`the main loop turns again`); `status` has a `loop` block (`STATE.md`)
and its text prints `Warning   main loop not turning for N s` then. A loop that has ended (a stop)
is not a stall. Tests: `test_server.EventStream.test_a_stalled_source_*`, `test_service.HungLoop`
(the loop held on purpose through its lock). `_beat` writes the stamp and clears the verdict in one
hold of `_stall_lock`, so a turn landing between the watchdog's check and its set cannot leave the
verdict on a fresh stamp (review T143's confirming round, shown with a forced interleaving).
**What it costs at idle [seen, T143, a real `run`, no game, no page]:** about 3 more wake-ups a
second (the watchdog's look and the wait's slices): over 60 s quiet, 0.08 % of one core and 6.2
context switches a second before, 0.16 % and 8.9 after; over 240 s with tests running beside it,
0.15 % against 0.18 %. Still within the build's budget of "effectively zero"; one timer doing both jobs (a
watchdog that notices its own gap after a sleep, instead of the slices) would take one wake-up back.

**Where later stages hook in:**

- Stage 3, the page: built ("The page (stage 3)" below). A new view is a renderer in
  `RENDERERS` in `web/app.js`; a new changing endpoint goes in `Service._register()` behind
  `CHANGE` and through `_locked_change()`, which gives it the lock, the 503s and the save before
  the answer. The page reloads itself when the payload's `service.pid` or `service.started`
  changes, so it never posts with a dead token.
- Stage 4: `open`, `shortcut` and the window with the game exist ("Stage 4: the window" below),
  and so do `install`, `uninstall` and `start` (and so `open`) through the task, with the
  moved-interpreter check read from `data/task.json` ("Stage 4: the logon task" below). The switch
  is in `scdash.py`'s `_ensure_running`, not in `launch_background()`, whose docstring still says
  it belongs there.
- Stage 4b: built through stage B ("Stage 4b-B" below): a subclass of `Hub` with its own
  `serve()` (`server.ByteStream`; `publish()` keeps only the newest payload, right for a state and
  wrong for a terminal) registered with `server.stream("/api/terminal/out", stream, PRIVATE)`,
  read on the page with `window.scdash.openPrivateStream(path, onData)` (fetch with the token
  header over the close-delimited response, reconnecting by itself), and four `CHANGE` routes
  (keys, size, start, stop); the `terminal.enabled` setting already lays the page out with the
  region (`data-terminal` on `<html>`). Stage C put the window's key in front of them ("Stage 4b-C"
  below).

**The page** (direction B, "Avionics"; the working folder with all three directions and their captures is the git-ignored
`data/design/`): the strip (time and date, state,
joystick pass or fail with a quiet "other order" note, session, location, ship), alerts across the
top of the view, the view region (a "Now" placeholder in stage 2, the views since stage 3), the
feed (major and alert lines; how many depends on the view and the window, stage 3 below; minor
ones stay out, `SHOW_MINOR` in `app.js`), and the terminal region when the setting is on. Nothing below 18 px; texts that can come from the log carry `unicode-bidi: isolate`. One
event stream, one one-second timer, only changed text redrawn. When the stream has been gone 2 s,
the red banner takes the strip's place (its figures are stale then) and the rest is dimmed; it
covers nothing else. A stream that stays open but carries neither a state nor a keepalive for
33 s (two keepalive intervals and 3 s) counts as gone too: the banner goes up at once and the
page opens a new stream 5 s later.

**The follower across a real game launch** (stage 2) was proved with the stage 1
follower on 2026-11-27 at 12:57 PM, and with the service itself that evening: it followed a
first launch that began with no `Game.log` at all, and a second launch at 6:13 PM where the game
emptied the log in place under the same file id and the backup appeared at the old session's
full size. The service logs what the proof needs to `data/service.log`: `log facts (...)` lines with the log's size, file
id, volume, created and modified times and first line, at start, when the game appears and ends,
when the log is emptied and when a new session begins; `the session ... ends in the same file,
read to offset N`; `a new session starts in the log at offset 0: first line ... (was ...)`; and
30 s and 120 s after the game appears, `newest backup (...)`, which compares the newest backup's
first line and size with the session that ended in place and says `same size, rotation
undisturbed` when they match. To run it: `start` with the game closed, launch the game from the
launcher, stay at least two minutes, quit, wait ten seconds, then read those lines.

### Measured (stage 2, 2026-11-27, game not running) [seen]

Taken from the real service started with `start` (pythonw, below-normal priority), through its
own `/api/status`: `cpu_s` is `os.times()` user plus system, memory is `GetProcessMemoryInfo`.
Windows' own counters (`Win32_PerfFormattedData_PerfProc_Process`) gave the same private working
set to the kilobyte. Each run used a temporary data folder, a free port and a stand-in "game"
process (a renamed copy of `PING.EXE`). Scripts were scratch files.

| What | Measured | Budget |
| --- | --- | --- |
| Idle, no game, one page connected, 10 min | 0.47 s CPU = **0.078%** of one core; **23.4 MB** private working set, 35.0 MB working set, 25.2 MB committed | effectively zero; 30 MB |
| Game "running": the afternoon log of 2026-11-26 written at its real pace (766 KB, 47 events, 30 state sends in the window), one page, 10 min | 0.69 s = **0.115%** of one core; **21.6 MB** private working set, 33.2 MB working set | 0.2%; 30 MB |
| Replay of that session in 2 min (about 43x) | **0.46%** of one core over the replay; 24.4 MB private working set at peak | none set |
| 100 MB of junk appended twice to a followed log | first flood 21.3 -> 24.3 MB (a one-time step: the 1 MB read pieces), second 24.3 -> 24.3 MB; peak working set 37.9 MB; about 1 s CPU and under 1 s each | must not grow |

**After the fix round of 2026-11-27 (evening), by the builder and again by the reviewer
[seen]:**

| What | Before | After |
| --- | --- | --- |
| Idle, one page connected, 5 min | 0.067% of one core, 22.2 MB | 0.060%, 23.2 MB (the gap is noise: every version landed on 21.5, 22.2 or 23.1 MB across runs) |
| Connections sending 6.5 MB request heads for 10 s | 2 connections: 8.2 s of CPU, and a 10 MB step that stayed | 16 connections: 1.3 s of CPU, memory flat |
| A foreign page's preconnect flood (64 waiting, plus the stream) | the real page and a separate client got 3 of 16 answers | 16 of 16, and the stream stayed up |
| 300 idle connections | threads 3 to 19 and back | no thread added; at most 64 wait, each dropped after a second |
| 3,000 dropped or refused connections | - | threads 3 to 3, handles 175 to 175 |

One limit left as it is: under a local flood of about 290 connections a second, a client that
waits 200 ms before sending its head was pushed out of the waiting list 14 times in 41. Clients
that send at once, as browsers and the command line do, always got through.

Most of the idle cost is the process check (about 5 ms every 10 s, see below); the rest is the
server's half-second poll and one wake-up a second per connected page. Not yet measured: the same
with the real game running, and the window (stage 4).

### Learned in stage 2 (2026-11-27, this PC) [seen]

- **A refused connect to 127.0.0.1 takes about 2 s on Windows** (4 s to `localhost`, which tries
  ::1 first). A listener accepts at once, so every probe connects with a 0.5 s timeout and reads a
  timeout as "nothing there"; the HTTP answer then gets 3 s.
- **A program bound to 0.0.0.0:<port> does not stop an exclusive bind to 127.0.0.1:<port>**, so
  `run` first checks whether anything answers on the port. Two binds to 127.0.0.1 are refused
  (10048), with or without the other side asking for address reuse.
- **A Toolhelp process snapshot costs about 5 ms** with about 270 processes: 2.9 ms for the
  snapshot, the rest walking it through ctypes. The `NtQuerySystemInformation` table that
  replaced it costs 2.6 ms (3.9 ms for Toolhelp in the same run, 266 processes), with the same pids
  and names and creation times equal to `GetProcessTimes` to 100 ns.
- **Windows' monotonic clock moves in steps of about 15.6 ms**: a test that sets a 1 ms interval
  and checks at once sees no time pass (tests set `Service._next_probe = 0` instead).
- **The page's Content-Security-Policy forbids inline `style` attributes.** The mockup's hidden
  icon sprite (`style="position:absolute"`) took a line of height and pushed the feed off the
  bottom until it got a class. Its meters (`style="--v:.62"`) are set with
  `element.style.setProperty("--v", ...)` instead (stage 3's `meter()`), which the policy allows.
- **Headless Edge:** `--virtual-time-budget` never finishes while an event stream is open. A plain
  `--screenshot` works, because the server sends the current state the moment the page connects.
  Add `--force-prefers-reduced-motion` to see an alert without its 160 ms fade (the stylesheet
  honors reduced motion).
- **`start`'s detached process outlives the shell that started it** (DETACHED_PROCESS plus
  CREATE_BREAKAWAY_FROM_JOB, falling back without breakaway if a job forbids it). Under pythonw the
  standard streams are None; `scdash.py` points them at the null device first.

## Stage 3 in the service (2026-11-28)

Built in the third session, finished, measured and replayed in the fourth, then reviewed (the
wiring review, findings A to K, 2026-11-28) and fixed the same day; the findings are named where
they changed something below. What the page gets and can ask for is in [`STATE.md`](STATE.md)'s
last section; this is how the service does it.

**The board.** `_publish()` calls `_update_board(now)`, which calls `board.build(state, plans,
user_data, now, game_running)` only when `_board_due(now)`: the inputs signature
`_board_inputs()` changed, or `now` reached the last payload's `next_change_ms`. A payload with no
`next_change_ms` (one that failed) is retried in 60 s, not before. `board.build` is guarded: if it
raises, `fallback_board()` goes out (problem `"service: <type>"`, the keys of any other payload),
and the error is logged once. A payload that `json` cannot write (a set in it: a fault in
`board.build`) is replaced by the fallback board in `_publish()` the same way and built again in
60 s (the wiring review's finding H: the page got no message at all).
`problems` are logged once per distinct set (at most 100 sets). The loop's wait ends at the next
change, converted through the clock's `rate` (the replay clock; none when it is frozen).

- **`_board_inputs()` is complete.** It is (`_resets`, session id, `events`, `unreadable`,
  `_plan_version`, `_user_version`, game running). Read from the code: the state changes only in
  `State.apply`, which counts every event in `events` or `unreadable` (a failure while applying is
  counted in `unreadable` by the reader), and in a reset, which `_resets` counts; names are
  learned only inside `apply`; the reference tables and the location names never change while
  the service runs; `user_data` changes only through `_change_user` and `_load_user`, which bump
  `_user_version`. Shown by `test_wiring.BoardInputs` [seen 2026-11-28]: all 16 sample logs fed in
  random pieces with the clock moving, a plan, a quick timer and a pick on the way and the game
  ending, and at every turn the board was not rebuilt, a board built afresh was the same payload.
  Not an input, and unverified: a change of the PC's time zone, which changes the worded times
  only at the next rebuild.

**The plan.** `_refresh_plan()` runs in `_after_read`, at most every `PLAN_CHECK_SECONDS` (1 s): once
a second while the game runs, every loop turn (about 10 s) when not, so it adds no wake-up. A true
`PlanStore.refresh()` bumps `_plan_version` and logs the notice. `Service(plan_path=)` points it
elsewhere (`replay --plan`).

**The user block** (`user_data`, saved in `state.json`). Changes are operations, `("view", pick
or None)`, `("add", timer)`, `("remove", "quick:<id>")`, applied by `apply_user_op()` through
`_change_user()`, which bumps `_user_version` and asks for a save on this turn.

- **Read before anything is saved over it.** `_load_user()` runs at the first read, then every
  `state_save_seconds` and before each save until it has worked. `_read_data_file()` tells four
  cases apart: no file (a new block); a file that cannot be opened now (held without sharing, a
  folder in its place: one warning, tried again); a damaged file; a JSON object. Damaged means
  not UTF-8, not JSON, nested deeper than `json.loads` takes (about 2,900 levels on Python 3.12),
  not an object, or over `MAX_DATA_FILE_BYTES` (32 MB). A UTF-8 byte-order mark is not damage:
  both files are read as `utf-8-sig`, as `plan.json` is (Windows PowerShell 5.1 saves with one).
  A damaged file is renamed beside it (`_move_aside`, never through a link) and the block starts
  empty: to `state.damaged.json`, or, when that copy exists, to the first free
  `state.damaged-<n>.json` up to `MAX_DAMAGED_COPIES` (5). The first copy is never replaced: it
  is the one most likely to hold what the user entered (the review's second round: a second
  damage replaced it). With all five taken, the last is replaced, and the log says so. While the
  rename fails, nothing is saved over the file.
  The block is marked read only after it has been taken, and `_load_user` never raises (a fault
  is logged and the block stays unread), so a file is never saved over unread. Before the fix
  round (the wiring review's finding A), a value nested about 2,000 deep raised `RecursionError`
  in `scrub` after the block was marked read: the user's timers and pick were saved over, and the
  first read ended before the last log was read.
- **What is kept from the file** (`user_block_from_file()`):
  - `timers` as `plan.clean_user` reads them (at most 10, each with a label, a ready time and a
    unique id), stored under the ids the page is shown: a doubled `q1` becomes `q1-2`, an odd id
    gets a new one, so removing by the shown id always finds the timer (finding B). A timer the
    board cannot show (no label or no ready time) is dropped.
  - `view`: the pick as `clean_user` takes it, else none.
  - Any other key, kept for a later stage, only if its name is a text of at most 64 characters
    and its value nests at most `MAX_USER_EXTRA_DEPTH` (16) deep, and all such keys together are
    at most `MAX_USER_EXTRA_KEYS` (32) and `MAX_USER_EXTRA_BYTES` (16 KB) of JSON (finding D: a
    20 MB key was rewritten at every save).
  - What is left out is named in one warning per load, and the bounded block replaces the
    file's at the next save. The block goes through `scrub()`, so a lone surrogate typed into
    the file becomes U+FFFD. [seen 2026-11-28 on a running instance with a temporary data
    folder: a key nested 20 deep, a 70-character name and a 20 KB value were left out in one log
    line, an unshowable timer and an unusable pick were dropped, and `q1`, `q1`, `bad id!` were
    shown and stored as `q1`, `q1-2`, `q2`.]
- **Saved at once after a change** (it is the only record), **except while saves are
  failing**: then only the loop tries again, every `state_save_seconds` (`_save_due`). Before,
  each change retried the save under the lock; a file held without delete sharing costs a save
  about 2 s of `atomic_write` retries, so changes made one after another waited on each other,
  three long enough for a 503 [read from the code; the fix is tested in `TheLock`].
- **A `state.json` read late is merged, not overwritten.** While it cannot be read, the ops are
  also kept (`_user_ops`, at most `MAX_USER_OPS` = 100; past that the oldest are dropped, a known
  limit) and replayed in order over the file's block when it can be, keeping its other keys. So
  Live and a removal record their op even when the block held now has nothing to drop: the
  file may hold it (their answer's `had_pick` and `removed` describe the block held now).
- **A pick is dropped** when the payload says `pick_dropped` (`_update_board` deletes it and builds
  once more), never while catching up, and never for the reference pick (the board never says so
  for one).

**The changing routes** (stage 3's `_api_view`, `_api_live`, `_api_timer_add`, `_api_timer_remove`,
and every later route registered in `_register()` behind `CHANGE` that runs its change through
`_locked_change()`, plan T277's picks routes among them). Each checks its body exactly (`body_fields`: an
unknown or missing field is a 400), then runs in `_locked_change()`:

1. The main loop's lock (an `RLock`), taken with a `CHANGE_LOCK_SECONDS` = 5 s timeout, else 503.
2. Under it, two more 503s: `_closing` (a stop asked for; set by `_halt()` and in `_run`'s
   `finally`: finding F, a change answered 200 at the stop could be lost) and `_first_read_done`
   still false (below, finding G).
3. The change, then `_after_change()`, which rebuilds and publishes (nothing while catching up)
   and takes the snapshot of what `state.json` is to hold (`_take_snapshot`). So the answer and
   the next message already show it.
4. The lock released, `_write_snapshot()` writes the snapshot, and only then does the answer go
   out: a 200 means on disk, outside the exceptions in [`STATE.md`](STATE.md).
5. `_wake` set (below: it runs no turn).

- **Saves are snapshots, written outside the lock** (finding E: each change wrote and fsynced
  under the lock, so with a 1.5 s save six changes sent at once took 1.5 to 6 s, two got a 503,
  and the loop stalled 5.8 s). `_take_snapshot()`, under the lock, numbers each snapshot; the
  objects it refers to are never changed in place afterwards (each change makes a new user block,
  each message a new state). `_write_snapshot(seq)`, under `_save_lock` (one writer at a time),
  writes the newest snapshot unless one at least as new is on disk already, so changes made
  together share one write and an older snapshot is never written after a newer one. `tick()`
  and `start_reading()` write their saves the same way, after releasing the lock. An answer
  waits for at most the write in flight and its own. [The builder's measurement with a mocked
  1.5 s save: six changes at once all answered 200 within 3.0 s, and the loop's longest turn was
  0.0 s; `SlowDisk`, which also covers the loop's own save.] Writes still made under the lock,
  all rare: `unmapped.json` (when something new is first seen), a session summary, `run.json`,
  and a damaged file's rename. A change can wait behind one: 2.7 s behind a mocked 3 s write of
  `unmapped.json` (the review's second round, `r2_bounds.py`).
- **A failed write does not change the answer.** The change is made, kept in memory and sent,
  and written when a save next succeeds; `STATE.md` says so beside the endpoint table.
- **The last save** (`_last_save_at_stop()`): `_closing` set, the lock taken (waiting up to
  `SHUTDOWN_LOCK_SECONDS`, 30 s, for a change in flight to finish; past that the last save is
  skipped and logged, and the change saves itself), the last snapshot taken, then written after
  any write in flight. Before, the final save ran without the lock and could write an older
  state after a change was answered 200 [`StopAndChanges`]. The write runs in a thread of its
  own, joined for at most `SHUTDOWN_SAVE_SECONDS` (30 s): a write that never returns is logged
  and left behind, and the stop goes on (the review's second round: the wait on `_save_lock` had
  no bound). The rename-based write leaves `state.json` as it was if it is cut off at the exit.
- **A change runs no turn of the loop** (`_wait()`, finding I): `_wake` only makes the wait
  recompute its deadline (a new quick timer can come due sooner), and the next turn comes at its
  usual time; the change has published and saved already. Before, every change ran a whole turn
  with a poll of the log: about 260 turns a second under a flood of changes. A stop still ends
  the wait at once [`LoopTurns`].
- **A page's connection cannot hold the lock up** [seen 2026-11-28, `TheLock`]: publishing only
  swaps the Hub's payload; each page writes in its own thread, outside the Hub's lock. A page that
  read nothing had its thread stuck in a write after about 53 KB, and 40 changes in a row each
  answered in under a second while another page got every new message.
- **What runs under the lock:** the main loop's turn (a read of up to 16 MB while catching up,
  the process check, building and sending the message, taking a snapshot) and each change. The
  longest holds are the loop's own: `_read_to_end()` when the game exits, and the last log's read
  at start with no game, both read the rest of a log in one turn. A change that waits more than
  5 s for them gets a 503 (in practice only behind a log of hundreds of MB; not measured). A slow
  disk no longer does it.
- **A quick timer's label:** lone surrogates are taken out at the endpoint (like control
  characters); nothing but spaces left is a 400; then it needs one visible character
  (`visible()`: a Unicode category L, N, P or S), so a label of zero-width, format, tag or
  combining characters only is a 400 too (finding C).

**Catching up.** While `_read` is busy (a read used its whole budget), `_tick` sends nothing for
`CATCH_UP_PUBLISH_SECONDS` (2 s), then one half-read message every 2 s, so a restart mid-session
cannot flash an old Dead or Downed alert; `start_reading()` sends nothing while the game runs (the
first tick does). Picks get a 503 meanwhile (their context is not known yet). **A read that raises
ends the catch-up** (`_busy_since` cleared, then the loop logs it and waits a second): left set,
it refused every pick and held back every change for as long as reads failed. A read that fails
every turn leaves the page with what it had; changes from the page still go out.

**The first read** (`_first_read_done`, finding G). It is set in the first turn whose read
reached the end of the log, right after the read (game running; after a restart mid-session, the
end of the whole catch-up), after the last log's read at start (no game), or when a read raises
(with no game, once the next turn's retry raises too). Set right after the read, it holds
whatever a later step of the turn does: the review's second round had `_flags` raise on every
turn, which kept every change at 503 for good; nothing can be published in between, because the
turn holds the lock. So neither a failing log nor a failing later step locks the page out. Until then the
changing routes answer 503 "still reading the log: try again in a moment". Before, a change
in that window published a board built on an empty state, and a pick made then was dropped the
moment the read came in. The window is between `server.start()` and the end of the first read:
milliseconds with a small log [`FirstRead`].

**Unmapped contracts.** `_note_unmapped(state, board)` merges the board's `unmapped_contracts`
into `data/unmapped.json` under `contracts` (keyed by `contract_key()`, texts cut to 300, at most
`MAX_UNMAPPED_CONTRACTS` = 500, the oldest first seen dropped), beside `locations` (at most
`MAX_UNMAPPED` = 2,000). Like `state.json`, the file is never saved over unread (finding J: it was
marked read before a read that failed, and the next write replaced every earlier session's
entries). `_load_unmapped()` reads it once, when something new is first seen, through
`_read_data_file()`: a missing file is a new one; one that cannot be opened now is warned about
once, the new entries wait in memory (`_unmapped_dirty`) and the read is tried again with the next
message and at least every `state_save_seconds` (`_after_read`); a damaged one is moved aside to
`unmapped.damaged.json`. A write that fails is logged and retried the same way. An entry read back
keeps only its own fields, each a cleaned text of at most 300 characters, and the whole file goes
through the state's name scrubber (`State.scrub`) each time it is written, so a player's name
learned after an entry was first seen is hidden there too. [read from the code; tested in
`UnmappedFile`. Seen 2026-11-28 on a running instance: an `unmapped.json` holding `[1, 2]` was left
as it was, because that session had nothing new to note.]

**The rig files.** `server.rig_files(web_dir)` lists `web/rig/` once, when the `Server` is made:
`rig.json`, and every `[a-z0-9_]{1,48}\.png` that is a plain file (`_plain()`: no junction, link
or other reparse point, the folder itself neither, and for a file a single name: a hard link is
not served, finding K, since its data can be any file on the volume, `data/run.json` with the
token included) of at most `MAX_RIG_FILE_BYTES` (1 MB), at most `MAX_RIG_IMAGES` (64) by name,
the folder's first `RIG_SCAN_MAX` (10,000) entries looked at. What is left out is logged once. The
table is then fixed: a request
path is only looked up in it, and each request checks the same rule again (`_plain()` on the
folder and the file, and the size) before it opens the file, so a folder swapped for a junction
after the start is not followed. **A card regeneration that adds or renames an image needs a
restart** (`stop`, `start`); a changed file under a name already served is read fresh.

**Text that cannot be encoded.** Every JSON text the service writes or sends goes through
`server.json_text()` (`write_json`, the message, the server's answers): a lone surrogate becomes
U+FFFD and a NaN or infinity null, so nothing from a plan, `state.json`, `unmapped.json` or a
request body can make the message, a file or an answer fail (stage 3 review: `"\ud800"` in
`plan.json` raised `UnicodeEncodeError` at the first encode, after which the page got nothing and
`state.json` was never saved again). `Hub.publish()` passes its text through `encodable()` too,
`status()` through `scrub()`, and `service.log` is written with `errors="backslashreplace"`. The
other half of the fix, taking them out where text enters (`words.clean_text`, `plan._text`), is
the stage 3 fix round's.

**The service's own log** (the two faults of the last stage 2 review). `server.error_key()` names
a fault by its type and the file and line it was raised at; `server.remember()` keeps when each
was last logged in full. `Service._error()` logs a kind in full once, then again at most every
`ERROR_FULL_AGAIN_SECONDS` (an hour), counting repeats in between (a line at 10, 100, 1,000 and
every 10,000). The front end logs a fault of a kind not logged in the last hour at once, after
flushing any count it holds, and flushes its count on a timer in `_run`.

**`status`** gained `board` (view, auto, rule, why, picked, builds, next change, problems), `plan`
(path, loaded, notice, updated, run), `user` (read, quick timers, pick), `reference_tables` and
`session.withheld` (notices of a shape that may name a player, not read) and
`session.withheld_tips` (tip-shaped ones, never shown); the text form prints View, Plan, Notice
and Problems, and the withheld count when it is not 0; since T141 also `loop`, the main loop's
last turn (the text form says so only when it is old: "Stage 2" above). Every path in it goes
through `shown_path()`, the user's profile folder written as `%USERPROFILE%`: the interpreter's
full path carried the Windows user name (the review's privacy check). [seen 2026-11-28: `python`
and `data_dir` both began with `%USERPROFILE%` on a temporary instance.]

**`start` returns before the first read is done.** It waits for a healthy instance (the health
check and `run.json`), and the server answers before `start_reading()` has read the last log,
written its summary and logged the plan's notice [seen 2026-11-28: 7 log lines when `start`
returned, 9 at the first message, none more in the next 10 s]. A test or script that reads
`service.log` or the state right after `start` waits for `/api/state` to answer first: a test
calls `first_state(port)` (`tests/test_service_helpers.py`), which waits for that first message
and returns it (`test_replay` was failing now and then on exactly this, and `test_wiring`'s
`ThemeFlag` three times, until T618 gave the tests the one helper). `Instance.spawn` returns at
the same point as `start`. A change sent before then gets a 503 ("still reading the log").

### Measured (stage 3 wiring, 2026-11-28) [seen]

Taken the way stage 2's were (`/api/status`'s `cpu_s` and private working set), **with the game
running on the PC** and other agents' test suites running at times, so the CPU figures are noisy.
"Before" is `main` at `0b513d5` exported to a scratch folder (stage 2's service, stage 3's logic
not called); "after" is this tree. The scripts are in the git-ignored
`data/handoff/session4/wiring/` (`replay_run.py`, `rig_mem.py`) and `data/handoff/review/fix-stage2/`
(`measure_idle.py`).

| What | Before | After | Budget |
| --- | --- | --- | --- |
| Idle, no game for the instance, one page connected, 300 s (both at once) | 0.39 s CPU = 0.130% of one core; 24.4 -> 24.3 MB private | 0.25 s = 0.083%; 24.2 -> 24.1 MB | effectively zero; 30 MB |
| Replay of the 5:20 PM session of 2026-11-27 (744 KB, 46 min) at 20x, one page, both at once | 0.46% of one core over 138 s; 23.8 MB at start, 25.1 peak | 0.59%; 24.5 MB at start, 26.8 peak, 26.0 at the end (the Mining view's tables loaded) | none set |
| Replay of the 7:14 PM session of 2026-11-27 (687 KB, 55 min) at 20x, one page, beside another replay | - | 0.35% of one core over 167 s; 24.5 MB at start, 26.6 peak, 25.9 at the end | none set |
| Every rig file (the 7 of the first schema, 89 KB) asked for 1,000 times, 7,000 requests in 28 s | - | 23.6 -> 23.9 MB, the same 5 s later; 9.2 s of CPU in all (1.3 ms a request) | must not grow |
| `board.build` on the 7:14 PM session's end state (`build_cost.py`) | - | first build 25 to 27 ms (loads the ships table), then 0.13 to 0.6 ms; with `plan.example.json` 0.4 to 0.6 ms. `to_dict` and its JSON, which every message has always paid, cost 1.3 to 2.7 ms | - |

The board adds little: a build is cheaper than the state's own serialization, and it runs only
when an input changed. The Mining view's first build loads the ores, refineries and controls
tables (8 to 19 ms once, by the third session's builder; about 1 MB, the replay's 1.7 MB higher
peak). Still to measure: a whole session with the game running and the page drawing the views
in the app window (stage 5); the page's own cost in headless Edge is under "The page (stage 3)".

### Replayed through the service (2026-11-28) [seen]

Each real log of 2026-11-27 and 2026-11-28 replayed with `scdash.py replay` at 20x, the board's
view read from the event stream as a page gets it (`replay_run.py`), compared with the board
built over the same log in one process (`data/handoff/real_session_views.py`):

| Session (backup in `logbackups`) | The views the page got, in order | In one process |
| --- | --- | --- |
| 5:20 PM, 2026-11-27 (744 KB) | preflight, now, mining, travel, mining, idle | the same |
| The same, `--plan dashboard/plan.example.json` | the same; every board had the plan loaded, its current run and 2 timers | the same views, 2 timers |
| 6:13 PM, 2026-11-27 (365 KB) | preflight, now, idle | the same |
| 7:14 PM, 2026-11-27 (687 KB) | preflight, now, mining, travel, mining, travel, mining, now, idle | the same, with preflight between the last now and idle: the disconnect and the quit are in the same second (8:10:20 PM), so the stream's merge to two messages a second drops it at any speed |
| 6:19 AM, 2026-11-28 (162 KB) | preflight, idle | the same |

At 20x the shortest view (31 s of log time) lasted about 1.5 s on the page. Every message parsed
as strict JSON, no board had a problem, the service logged no error, and each replay was
stopped through its shutdown endpoint with exit 0 (no `--exit-at-end`, which can end the server
before the last message is read). Stage 3's "done when" also names Refinery, Combat, Cargo and
Salvage: no rule chose any of them in these sessions (no contract rule fired, and Refinery comes
from a plan leg; the example plan's legs name other places), so those are judged on the built
samples and on the user's next sessions.

## The dashboard without a game plan (plan T277, 2026-12-05 to 12-07)

The user, on 2026-12-04, seated in a mining ship with no plan run, found Mining saying "No ores to
show" and asked for every known ore in a table, a pick of one or several shown as the normal large
cards, the same for the other views, so that the dashboard is "not beholden to our game plan" [user].
Plan T277 (git-ignored notes) answered it in nine building stages and one of docs: P1, PC, PR, P2,
PG and P3 here in the service, P4a, P4b and P5 on the page (its part of "The page" below), and P6,
these docs. Each was built in a worktree and reviewed before it landed; PG and P3 were built side by
side on Dec 5, and P6 was written while P5 was in its confirming review. The design the user chose is
[`DECISIONS.md`](DECISIONS.md) PG-10 to PG-14; the user's answers to the plan are VW-21 to VW-25,
and the plan's own choices that shape what the user sees VW-26 to VW-31, DP-12, DP-13 and PG-16 to
PG-18. Every
shape below is in [`STATE.md`](STATE.md) ("`picks`", "The endpoints", each view's keys); this
section says what exists and why. Built and tested; not yet seen on the side monitor.

**The picks** (stage P1, `scdash/picks.py`). One list for the whole dashboard, not one per view, in
the user block's `picks` beside the quick timers: up to six ores (`MAX_PICK_ORES`), each with a lowest
quality to take or none (the page offers Any, 600, 700, 800, 900 and 950; a stored one is a whole
number from 1 to 1000), and a place picked by hand. Three changing routes set them, each through
`_locked_change()` like the older ones: `POST /api/picks/ores` (the whole list in one request: the
page keeps a draft and sends it once, so six ores are not six waits), `POST /api/picks/place` (a
spot's key, or null to clear it) and `POST /api/picks/show` (the switch). A refused change changes
nothing, and no pick touches `data/config.json`. Whether a name is an ore or a spot is judged only
by an ore table that was read: with none, nothing is refused or dropped for it, and nothing but the
user ever deletes the ore list.

- **The switch** (DECISIONS VW-21). With a plan run current that gives targets and ores picked,
  Mining shows the plan's targets, and a switch over the cards shows the picks instead; `over` keeps
  the plan key (`run:<id>`, else `objective:<id>`, `plan_key`) the picks were shown over, so a new
  run starts on the plan again.
- **The place pick** stands above the log's place and is recorded with its anchor, the log's place
  key when it was made (`place_record`). It goes (`place_dropped`) when the log's location has a
  place key other than the anchor, when the stay's arrival (below) or a quantum target selected is
  later than the pick, or when the ore table has no such spot. A log-in at a station, a return from
  the menu and a respawn are no arrival, so they keep it at the anchor's own place; a jump point is
  no condition of its own (reaching one takes a quantum target). The strip never shows a hand-picked
  place as the location: the strip says what the log says (a choice of the plan's Architect, open to
  change).
- **The effective place** (`views.effective_place`, stages P1 and P3): the place every view looks
  things up by, the first of five that gives a spot of `reference/ores.json`: the current plan leg's
  spot, the place picked by hand, the log's place as a spot or a spot's field, the spot whose
  `places` list holds the log's place (asteroid bases), and the log's body when that planet or moon
  is a spot (so New Babbage gives microTech). One rule names it at the head of Mining and Salvage
  (round 5c): a pick is always named, a body only when it changes what the view shows.

**The place suggestion** (stage PR, option O1, DECISIONS VW-24: `service.last_seen`). At the
service's start and at each session start (`_refresh_last_seen`), the service walks the session
summaries in `data/sessions/` newest first, the current session's own left out, at most 20 files of
at most 1 MiB each. The first summary with a place ends the walk with its last place; one with a jump
and no place ends it with nothing (the user moved, nobody knows where). A last place that gives no
spot gives no suggestion, never an earlier spot (round 5a). The hint (`board_hints["last_seen"]`)
reads "Last seen: <place>, <date>, <time>" in the build's zone, and the page shows it, with a Use
button, only while no place is known: it is never the place itself, only a pick made from it is.

**The stay, the arrival and `mined_t`** (`scdash/state.py`; stages P1 and PR, with the fix rounds
T321, T373 and T377). `state.stay` is the unbroken time at one place key, `{"place", "t",
"docked_t"}`. Its `docked_t` is the stay's **arrival**: a docked location reached by a landing made in
play (`_arrive`, DECISIONS VW-27). A log-in at a station, a re-join after the menu and a respawn
write a docked location too, and none of them is an arrival, so `docked_t` stays None after them.
The stay ends when the location is left and when the user leaves the world, and every respawn starts
a new one at the respawn's own `Spawned!` time with no arrival; a landing id changed straight from one
landing to another keeps the standing of the one before it. `state.mined_t` is the event time of the
session's first mining evidence (the user's own ship aboard with the ship table's job "mining", or a
seat left in a vehicle of a class with that job: log facts only, the stream's seat never sets it), and
it never moves once set. Mining in the Hyūn is no evidence while its table job is null.

**The two rules** (stage PR, option O3, DECISIONS VW-24, VW-25, VW-28; `scdash/rules.py`). `sold_here`
brings up Selling and `refinery_here` Refinery, in that order (a sale just made is the newer
evidence), below every older rule and above stage FW6's `bought` and `else`. Five limits hold them to the
place of Now: they stand below every older rule; they carry Now's own context key (`now:<here>`), so
a view picked by hand outlives them; each needs evidence, not a location, and no plan run current (the
user's answer, Q7); each needs the user in the game world, on foot, at a known place; and each ends by
itself. A missing fact never makes one fit.

- `sold_here`: a commodity sale logged at this place that went through, or whose result the log did not
  give, at most `SALE_HOLD_S` (900 s, 15 minutes) before the session's last event, and **in the stay it
  was made in** (round 5a): so Selling does not come back after a jump and back, the menu or a respawn.
- `refinery_here`: docked at a place with a refinery, the stay's arrival at most `STATION_HOLD_S` (1,200
  s, 20 minutes) before the session's last event, a pilot seat left at or after that arrival
  (`state.ship_left`, round 5f, NP-R63: a flight through a gateway to its jump point, or into any
  station's zone, never brings it up, and at a real stop it comes up as the seat is left), no sale here
  since the arrival, and evidence: mining earlier in the session than the arrival (`mined_t`), else a
  refinery order the log saw complete at this station. **A completed order counts at any time in the
  session** (round 5a), so a later arrival at that station in the same session shows Refinery again for
  its 20 minutes.
- Their limits are counted in the log's event time (`session["last_t"]`), never the wall clock, so a
  replay chooses the same views. The times in `view.why` ("A sale was logged here at 4:05 PM") are in
  the build's `tz` (`_why_time`, round 5a, NP-R50), with the day before the clock when its date is not
  the last event's.

**The catalog** (stages P2, P2-fix and PG; `scdash/catalog.py`, `GET /api/catalog`; DECISIONS DP-12).
Every ore (39)
and every mining spot (79), worded by the service once, built at the start (`_build_catalog`, outside
the lock) and served whole as bytes, never inside the message: the message carries only its short
hash, `catalog_rev` (`board_hints`), and the page fetches the catalog the first time the ore table
or the chooser is on screen, never at page load, and again when the hash changes, once per hash the message names (T533: an answer
of another hash is held as it is; before, every draw fetched again, so a hash the fetch never returned was asked back to back while
the table was on screen). One build per service run, like the tables it
reads (`RefData` reads each once), so the table and the cards cannot disagree. Each ore's row carries
its modes, tier, where it is found, one rock's cluster reading, its best price and refinery, and what
it crafts; an ore listed twice at one spot counts with the larger share (round 5b). The places are
grouped as the chosen capture draws them: a planet with its moons in orbit order, then "Belts and
bases" last, per system (Stanton, Pyro, Nyx; DECISIONS PG-18), from each spot's `planet` and each
system's planets and moons that `reference/build_reference.py` writes into `ores.json` from the game's
star map (stage PG; no new command after a patch). A failure answers 503 with why; the hint stays null.

**Each ore's best spots** (T525; the model by T534, `scdash/bestspots.py`; DECISIONS PG-21, VW-42, VW-43).
One function, `bestspots.block(ref, ore, floor, system)`, gives an ore's top three spots, ranked by rule A
(share times the low end of the odds at the floor; ties by the nearest refinery's distance, then the name),
the place's system first; each spot with its share, odds (a range), grade, and nearest refinery in its system
with distance and bonus. Three places carry it, all named `best_spots`: the catalog's rows (at 800, under
`""` and each system), the picks block's `ores` (at the pick's floor) and Mining's cards (at the card's
floor). Shapes: STATE.md, "Best spots". Tests: `tests/test_bestspots.py` (34 tests, invented tables, and the
committed tables against T525's worked examples). The page draws it (T536, "The page", the ore table's and
the cards' best spots).

**Each ore's mining modules** (T544 stage M; `scdash/modules.py`; the plan is `.claude/scbot/notes/T544/PLAN.md`
6.4). One function, `modules.block(ref, ore)`, gives an ore's `modules`: the set to fit in the laser the table
is worked out for (`setup`, the table's fitted set, one or two names: Rieger-C3 + Focus III in the Golem Teach's
Special's Pitman by the user's rule since Dec 19, DECISIONS PG-36 (two Rieger-C3 from Dec 12, PG-28), and Overrun + Deluge on the four hardest ores (two Overrun until Dec 13), PG-28 and its amendment; two Rieger-C3 on Taranite and two Focus III on Hephaestanite since Dec 21, the rule's `by_ore`, PG-38; one name in a laser of one slot, as the
Hofstede-S1 of PG-24), the harder
sets for a rock that reads
impossible cut to at most two (the first that fires nothing, if any, and the last: two Rieger-C3 and two Surge
since Dec 19, so the Overrun + Deluge the table has between them on seven ores is not shown; on Taranite the Overrun + Deluge
and two Surge, on Hephaestanite two Rieger-C3 and two Surge, since Dec 21), the mass the default
breaks (`reach`, null while the table's `mass_proven` is not true) and a gadget (with the set its `with`
names, the last resort since PG-28); `{"mode": "hand", "setup": null, "modes": [...], "tool": "ATLS GEO"}`
(or "vehicle") for an ore no module applies to, `tool` the table's `tools.vehicle.name` or null (T657 stage
W, T668); null for an ore the table does not have or cannot
give whole. It carries no words: the page writes the line. It reads `reference/mining.json` (stage R)
through `RefData.mining_entry` and `RefData.mining_tools`, once per run; a table that is missing, unreadable or of another build than

`ores.json` (`_meta.build`, read from the head of `ores.json`) gives null for every ore, and the reason is
noted once in `RefData.loaded` ("mining (stale: built for ..., ores.json for ...)"), which `status --json`
lists under `reference_tables`; nothing is written to `service.log`. The same three places carry it as
`best_spots`, each as `modules` beside it: the catalog's rows (null for a row that cannot be picked), the
picks block's `ores` and Mining's cards (each in a guard of its own). Shapes: STATE.md, "Mining modules".
Tests: `tests/test_modules.py` (invented table `tests/mining_fixture.json`; `RealTable` reads the committed
table and skips while it is absent). `tests/views_baseline.py` takes each card's key out before hashing
(`ores.*.modules`). Drawn since T544's stage P (T552, Dec 9; DECISIONS PG-22).

**What each view says with no plan** (stage P3 and its fix round; `scdash/views.py`; the page's part is
stage P5's, below). The views read the price table only through `RefData`'s lookups, and a price is
dated by its own row (DECISIONS DP-13); a view names its spot by one rule (VW-29).

- **Idle, and every view's bottom row, for a person who has only just installed it** (T1210): no plan note, because most
  people never make a plan (`plan.page_notice`; the log and `status` still say "there is no plan.json yet"), and with no
  session known either, "Start Star Citizen. This page fills in as you play." under "Nothing running" (the idle model's
  `do`). Tests: `tests/test_first_look.py` (7, about 12 s; one of them in Edge, both layouts, then a session played).
- **Mining**: the picked ores as cards, or with a place known and nothing picked, the place's ores the
  rarest first, by name within a tier (Q3, DECISIONS VW-23); each card gains where else it is found,
  its sell price, what it crafts and the most-used item (`crafts`, `found`, `sell`); "Rocks here" in
  Mining's order, six names and a count of the rest; "Refinery best: " over the three best bonuses;
  and with no place known, the states the readings list draws without one.
- **Travel**: `arrive_from` "place": what the destination holds of the picks.
- **Refinery**: `refine_from` "picks" (the picked ores' bonuses here, and a station better by two
  points or more: `better`) or "place" (with nothing picked, the eight best bonuses here; their rows carry `better` too,
  which the page does not draw).
- **Selling**: `rows_from` "picks" or "place" (what, this place's price and the best price elsewhere,
  `best`, on every row; with no place known, `best` alone), and `prices_note`, one line when there is
  no price table.
- **Salvage**: its scan readings list by the effective place (NP-R43),
  and `sell.lines`.
- **Cargo**: `trade.best`, the three best dated prices for the commodity the log saw bought, with the
  gain. **Now**: the digest `here` (at most four lines on the effective place: its rocks, its refinery
  and prices) and `picked`. **Idle**: the picks in one line.

### Measured (the dashboard without a game plan, the service, 2026-12-05) [seen]

- **The crafting table** (stage PC's fix round): `reference/crafting.json` 18,433 bytes (36 ores,
  4,341 uses by player blueprints); the run that writes it 23.8 s, peak working set 737 MB, the game
  closed.
- **The catalog** (stage P2): the answer 45,850 bytes with the price table of the checkout it was
  measured in, 43,612 without one (the plan had guessed 55 to 60 KB); built in 26 to 34 ms over three
  runs; under `tracemalloc` a peak of 2.56 MB, 1.05 MB kept; the process's private bytes 2.6 MB higher.
- **The catalog from the one index** (stage P2-fix, the same day): built in 15 to 18 ms (P2's code 17 to
  18 ms in the same runs); private bytes 1.6 MB higher; under `tracemalloc` a peak of 1.44 MB, 1.13 MB
  kept. After its first two steps (the one index as the source) the answer, parsed, was equal to P2's
  (45,850 bytes, 43,612 without prices), `rev` aside; its last two steps changed Nyx's groups,
  `refine_from` and `prices_from`, and left it at 45,784 bytes (43,539 without prices).
- **The catalog grouped by planet** (stage PG): 45,295 bytes, 43,050 without prices; 13 groups in
  place of 31. `tests/test_catalog.py` pins the size measured, with a quarter more as its bound.

## The page (stage 3, 2026-11-28)

Built from [`STATE.md`](STATE.md) alone, in the chosen mockup's look, with
nothing under 18 px, then reviewed (the page review) and fixed the same day. The renderers, the
arrangements and the choices are all in `web/`; the scratch scripts that drove it (captures,
replays, the probe, the cost measurement, the mutations) are in the git-ignored
`data/handoff/session4/views/` and `views-rig/`, the captures in `data/design/views/`.

**How a message is drawn** (`render()`). Each part is drawn through `guarded()`, which notes a
fault once in the console and lets the others, the tick and the next message go on: the strip
(from `board.strip`, with the joystick block from `state.preflight` as in stage 2), the switcher,
the alerts (from `board.alerts` only), the feed, the plan notice, the view, the desk panel. A
message that is not an object is ignored, a clock that is not usable keeps the last good one, and
an unusable feed time shows a dash (`timeText()`).

**How a view is drawn.** `RENDERERS[name](model, board)` returns a list of blocks,
`B(key, classes, data, build)`; a block is rebuilt only when its data (as JSON) changed, the
others are left alone. A builder registers the texts that count (countdowns from `ready_ms`,
count-ups from `since_ms`, the hangar wait from an alert's `since_ms`) on its block; the
one-second timer runs those and the strip's, and nothing else, and sets its next turn before it
runs any of them. A view's live text that changes its length on a tick (a countdown going from
"10:00:00" to "9:59:59", a count-up gaining a digit) changes what the view holds but not its region,
so no `ResizeObserver` fires: `setText` notes the change of length while the tick runs the view's
texts (`liveResized`), and the tick asks for one fit at the next frame (`queueFit()`); a tick that
changed no length fits nothing (T142, 2026-12-01; `test_page_browser.TickRefit`). Under load that
test failed 3 of 10 runs beside 17 other test processes (review T147 F6): a fit the view region's
`ResizeObserver` asked for, its report coming seconds late (frames starved; once, none for 8 s after
the switch), read as a fit on a tick. Waiting for the fit count to stay still for a second did not
cure it (3 of 10 again); the test now also counts the observer's reports of the view region
(`FIT_COUNT`'s `window.__ro`), and each rise of the fit count while the length holds needs a report
of its own (T149: 0 of 15 failed beside the load, the old test 10 of 25 in the same runs). The view's live figures (`.chip__fig`, `.count__fig`, `.trow__fig`, `.dest__fig`)
take tabular figures again after their `font` shorthand, as the clock does, so a tick that keeps the
length keeps the width (T149, review T147 F5; `test_page_static.LiveFigures`). Measured in the four
main shapes before the change: a tabular figure is never wider than the widest proportional one of
its length, and none leaves its box. A model with `unavailable` draws the view's frame and a quiet line; a renderer
that throws draws a "This view could not be drawn" pane, and the next message tries the view
again. Every text from the log or the plan goes in as a text node (`h()` turns strings into text
nodes, `t()` adds a one-, two-, three- or four-line clamp and the whole text as the title; the Preflight
verdict and its notes get three lines from the stylesheet over `t()`'s two, T211; four lines only for
Now's "Here" line, the plan's instruction for the place the user is at, plan T390 TY-R11, and two for a
Travel leg's reason, `.leg__why`, TY-R9), and
everything inside the view, the panel and the pick bar has `unicode-bidi: isolate`. A view's
main words are a *lead* instead (plan T390, DECISIONS PG-15; stage W1): `lead(tag, cls, text,
role, lines)` builds the node as `t()` does, the whole text as its title, but with no clamp class:
it gets the class `lead`, `data-lead` (its role, a key of `LEADS`), `data-built` (the lines it is
built with) and `data-lines` (the lines it is drawn on, which the stylesheet's `.lead[data-lines]`
rules clamp, 1 to 4). The leads are the three names, Travel's destination (`.dest__name`, one
line), Refinery's station (`.refhero__name`, one line) and Now's place (`.place__name`, two lines),
and since stage W2 the two sentences: the plan's next step (`.next`, three lines, on Now, Cargo and
Idle) and the current objective of every contract card (`.obj--now .obj__t`, three lines; the
compact card's stand-in row `c.current` too, while the objectives that are not current keep `t()`
on two), and since stage W3 Combat's ship name (`.fig__name`, two lines, with and without a contract;
TY-R15, ruling T417). Every other text keeps `t()`. A name's role steps down to `--t-2xl` and may then take a
second line (`LEADS.name`); a cell's name (a name in a column of figures, the role `cell`) steps
down to `--t-m` and may then take one line more than built (`LEADS.cell`), which is never taller than
its two built lines at its own size (three lines at 21 px against two at 32, 24 against 38 in the
*tall* region), so no block of Combat moves for a ship's name; a sentence's steps down to `--t-xl` and may then take one line more
than built (`LEADS.sentence`); where its own size is `--t-xl` already (Now's next step and Now's
compact card outside P-off, the objective of Cargo's and Salvage's cards [seen, W2]; Mining's
compact card by the stylesheet, `.obj--now` at `--t-xl`) it
only gains the fourth line. Since stage W3 no name starts above `--t-4xl` (92 px, 112 in the *tall*
region; DECISIONS PG-15, the user's pick of the type design): `.dest__name` and `.refhero__name`
take it in every region, and `--t-5xl` is gone from the scale (`:root`, the *tall* and *large wide*
blocks); `.dest__name--none` stays at `--t-3xl`. In portrait (keyed by `@container page (orientation:
portrait)`, the page's orientation, not the view's shape: P-on's region is wider than tall) Travel's
pane is a column: the name, its sub lines, then the clock on one row under a hairline (label, figure,
"since ..."), so the name has the pane's whole width; in landscape the clock stays beside it. The
picked sizes [seen, W3's tests]: "Levski", "Mission beacon", "Nyx Gateway (Stanton)", "People's Service
Station Alpha" at 112, 112, 72, 72 px in P-off; 92, 92, 92, 60 in P-on; 92, 92, 60, 60 in L-on; 92 for all
four in L-off; in portrait no name the corpus has is cut. The game's longest ship name (53 characters) is
drawn at 32 px on two lines in L-on and P-on, 30 in P-off and 44 in L-off without a contract, and with one
at 21 on two lines in L-on, 21 and 24 on three in P-on and P-off, 32 on two in L-off (`LeadsWhole`, TY-R15).
A function that calls `lead()` must not hide it behind a local of that
name (vCargo's `lead` did, and its renderer threw until it became `step`; `test_page_static.Leads`).

**The alerts.** At most `ALERTS_SHOWN` (3) are drawn, the most severe first: the first
`FULL_ALERTS` (1) in full, the next as one line each, and past three the rest are a single
"+N more" line naming their kinds. Each shows its time (`t_ms`) beside its kind. The Preflight
view with a failure does not repeat the "Preflight failed" alert above itself
(`HIDE_ALERT_THE_VIEW_SHOWS`).

**Dismissed boxes** (plan DX, stage DX-S, Dec 9; DECISIONS PG-20). Every alert has a `key`
(`scdash/dismiss.py`: `"a"` and 24 hex digits of a SHA-256 over its `id`, `level`, `kind`, `title`,
and for the preflight alert the missing devices' names and labels; never its `text` or `do`). The
plan's note has one too (`board.notice_key`, `"n"`). The user dismisses a box with `POST
/api/dismiss`; the key goes to the user block's `dismissed.keys` (newest last, at most 200).
`alerts.build_alerts(..., dismissed=)` leaves a dismissed alert out before the sort's cut to six;
`alerts.alert_keys` and `alerts.dismissed_now` read the same full list (`_all_alerts`). A key hides
only the box with that very key (H1); whatever is lost shows a box again (H2). The log's alerts' keys are
removed only by the cap; note keys are forgotten by `_update_board`'s fourth step when
`plan.notice_dropped` is true; a stream warning's keys by its fifth, once its reading is good again
(`alerts.stream_over`, stage EA): its id names no occurrence, so one dismissal would otherwise hide it for
good. `board.held_keys` is given the stream's model as `build` is. Tests: `tests/test_dismiss.py` (DX-R1 to R19). The page's x is stage
DX-P2 (`84b3dea`, T523; `tests/test_page_dismiss.py`, DX-R40 to R51): `dismissButton`
puts one button, `.dismiss`, as the last child of each drawn alert that has a `key` (in full or as a line),
of the plan note with a `notice_key`, and of the toast; a click asks the service through `change()`
(`POST /api/dismiss`), and the box goes when a message without it arrives, while the toast's x only hides
the toast. The glyph is the page's `#i-x` at 24 px with a 2 px stroke (as `.set__x`), gray
(`--c-text-3`) on every box, a red alert's included, with no cell at rest (option A); under the mouse a
cell (`--c-pane-2`, a 1 px `--c-br` line) and the glyph in `--c-text`; pressed `--c-line-2`; busy the
page's `[aria-busy]` dimming; keyboard focus a 2 px accent ring inside the cell. Its hit area is 44 px
wide and placed where no text of the box is, so no box grows and no word moves: on a full alert in the
top padding above the title, on a line alert in its right padding (24 to 44 px, so the already cut title
ends 20 px sooner), on the toast in its right padding (the toast 20 px wider, 640 px at most, so its
words keep their lines), at the plan note's end. Every rule that moves anything holds only while the
box has its x (`:has(> .dismiss)`).

**The arrangements.** The page layout (strip, alerts, view, feed, terminal) is chosen by
orientation as in stage 2: since settings stage S2, the frame's orientation ("The frame" below),
which is the window's unless `page.orientation` forces a layout. With the terminal on, its region is a
column down the right in landscape (`--term-w`: 41 % of the frame's width, at most 780 px) and a band
across the bottom in portrait, a quarter of the frame's height (`--term-h: max(25cqh, 300px)`, the one
value to change for another share: 480 of 1920, which leaves the view region 1080 px wide and 1,103
tall with the strip, the alerts and the feed, 1,006 in a seat (under the ship band), 1,017 with the hand-pick bar and
920 with both, still *square* [seen 2026-12-05, measured in the built page; the four frames'
regions, landscape too, are "The regions" under *Measured (the dashboard without a game plan on the
page, stages P4a to P5, 2026-12-06 and 12-07)* below]). The band was 720 px (37.5 %) until T108 (2026-11-30): the user found it too large and asked
for 20 to 25 %. Its floor of 300 px (T142, 2026-12-01) holds only in portrait frames under 1200 px
tall: there a quarter cut the "missing" state's "Enter: look again" by 13 px (900x1000, 700x1000;
`test_page_terminal.PortraitBand`). The side monitor's band is 480 px as before.
The view region is a size container named `view`, and its arrangement
follows its own shape: *square* (terminal on, either way up; the mockup's), *wide* (aspect 1.7 or
more: terminal off in landscape, three control columns, larger figures), *tall* (aspect 0.85 or
less: terminal off in portrait, the view's type tokens a step larger, blocks one after another from
the top, the controls straight after them), *narrow* (under 860 px: one column). On top of these
(since `6fa5dd9`), the room goes to what is acted on, view by view and never by a scale that
follows the window: in a *tall* region panes that sat side by side take one column (Now's next
step and its countdown, which grows to 240 px; Idle; Cargo's lead), and a *large wide* region
(aspect 1.7 or more, at least 2200 x 860 px: the 2560 x 1300 tab) takes type tokens a step larger,
larger countdowns and four control columns. A full contract's objective and Combat's leading one
are a step up in a wide region 700 px high or more, and a step down in a short one: under
1200 x 700 px (a plain tab with the terminal on, an alert and a hand pick) Mission keeps "Go next"
beside its contract, and under 600 px high the leading objective steps down in every view. On Now
a running countdown more than `FAR_TIMER_HOURS` (3) away steps back and the next step leads; the
tick flips it once when it comes within 3 h, and the view is fitted again. The strip takes
two rows in portrait and in landscape windows under 1554 px (1500 until the settings gear of stage
S3 took 54 px of the row), three under 1000 px. No strip text paints past its box (T142, 2026-12-01;
review T100 found the session's label drawn past its cell at 1800 to 1890 px with a 43-character
place, the clock over the state at 1048 px with "Quantum travel" and "other order", and, without the
balance, the switcher's buttons and the joysticks' note out of their cells from 1554 px): every
label, the state word and the "other order" note end in an ellipsis with the whole text as their
title (`setTip()`, and `title` in the markup for the fixed labels); in one row only the place and the
ship give way (the clock, the state, the joysticks, the session and the switcher have
`flex-shrink: 0`); in two rows the clock's cell keeps its clock (`min-width: min-content`, its date
going under it) and the state and the joysticks take the rest up to their own width (`flex: 100 1
96px; max-width: max-content`), so the row never wraps (before, with the balance and those two
texts, row one wrapped at 1000 to 1020 px). The clock takes tabular figures again after its `font`
shorthand, so its block keeps its width from minute to minute (T050). Measured over 760 to 2090 px
with 43- and 53-character places and the table's longest ship, with and without the balance (T142's
probe, a scratch script not kept in the repo): 232 of 1,184 cases painted past a box before, none
after; `ReadoutsInTheBrowser.test_no_strip_text_paints_past_its_box` holds it, and
`test_the_strip_keeps_two_rows_from_1000_px` holds the two-row rule (without it the strip wrapped to
three rows at 1000 to 1090 px in 65 of 106 shapes: review T147, T149). Left as
it was: at 760 to 820 px with a 43- or 53-character place, the 43-character ship and no balance, the
ship wraps to a fourth row (nothing painted). A window of
3000 x 1700 and more (a 4K screen at 100 %) is zoomed 1.5 as a whole: the same layout as 2560 x
1300; every smaller window keeps its sizes. The feed is 3 lines in landscape on an activity view
(`SHORT_FEED`), 4 on Now, 6 in portrait, 3 in a portrait window 1400 px high or less, and 1 under
the rig reference (`RIG_FEED_LINES`).

**The fit.** After each change and each resize of the view region (a `ResizeObserver`, never on
the tick), `fit()` first steps a row of large figures (the Mining view's scan readings,
`fitFigures()`) down together when one is wider than its column, never under 18 px. Next, with
every block still drawn, `fitText()` fits the leads (plan T390 §5): each starts from the
stylesheet (no inline size, `data-lines` back to `data-built`, no `data-cut-text`); one that is not
whole takes the next smaller step of its ladder until it is (the ladder: its own size, then each
`--t-*` token of `LEAD_TOKENS` (`4xl` down to `m`) under it and not under its role's floor, all read on the element, so
the *tall* region's larger tokens apply; written to `data-ladder`), then its extra lines at the
floor, and only then is it left cut, marked `data-cut-text`. "Whole" is one measure,
`wholeLead()`: on one line the painted width of the text (a `Range` over its contents, which an
ellipsis does not shorten) against the lead's box, both divided by the drawn scale; under a clamp,
less than half a line hidden. A lead in a block that is not drawn is skipped and sized at the next
fit that draws it. `window.scdash.leads()` reports every lead in the view (`cls`, `role`, `text`,
`size`, `lines`, `cut`, `drawn`), and `test_page_browser.LeadsWhole` holds the rules (TY-R1 to R6,
R8 to R11) over the corpus of plan T390 §4, with the sentence leads drawn in models of the test's
own (`sent_*`), the net (TY-R6: no text of 32 px or more cut without `data-cut-text` in any view's
fixture in the four shapes, `CUT_BY_DESIGN` empty; and the game's longest ship name in Combat's
`.fig__name`, which W2's build cut in L-on, P-on and P-off both with a contract and without, and
which since stage W3 is a lead of the role `cell`, drawn smaller and whole: `NET_CORPUS_CUTS` is
empty, and a cut there is news for the Architect), and the inline sizes (TY-R5: only `.lead`, `.read__fig` and the rig reference's discs
`.dn`, `SIZED_BY_SCRIPT`). A drop can widen a lead's line (`.act__main`, `.duo` and
`.travel__body` become one column when their second child is dropped), so the height pass ends,
only when it dropped something, with `growLeads()` (TY-R4): each drawn lead under its stylesheet
size tries the next larger step of its `data-ladder` on its built lines and keeps it only while it
is whole and the view does not overflow, else takes back the size and lines it had and stops; a
lead still marked cut that is now whole loses the mark. No height pass follows it, so nothing
loops. Seen in Combat with a contract, whose objective (`--t-2xl`) is stepped down beside the law
pane: when the pane is dropped the card spans the row and the objective grows back from 32 to 44 px
in P-on and L-on, on its built lines, and in L-on with eight controls the larger step would overflow
the view, so it stays at 32 (`GROW_SCENES`). Cargo's and Salvage's objective is at its floor there, so a
drop cannot grow it; but S-long in Salvage's card in P-on with the pick bar is cut and marked on four
lines beside the sell pane and whole once the pane is dropped, and the grow-back takes the mark off. With the service's clock label ("Since the target was
set") Travel's clock column is as wide as the label, so a count-up gaining a digit does not narrow
the destination's line in landscape [seen, T399], and in portrait the clock is under the name; the
tick's refit is tested in L-on under a shorter label, where it does ("Nyx Gateway (Stanton)" at 92 px,
whole beside "9:59:59", stepped to 60 beside "10:00:00": `LEAD_AT_LIMIT`). Then, while
the region overflows, it drops the block with the highest `data-cut` (later ones first), then puts
back, most important first, any dropped block the region has room for. The order, high to low: a
control past the first six (7; in Mining 2.45, after every card line: DECISIONS PG-13, Dec 8), the head's timer chip and the haul's "unverified" lines (6), notes
and other contracts (5), reference panes and the keys line (4), the controls strip and the compact
contract (3), the main pair of panes and objectives other than the current one (2). At one value
a block later in the page goes first, so the objectives go before the pane that holds them
(Salvage's and Cargo's `act__main`, also 2, which comes earlier); inside a list the rows' own order
(`data-drop`, set by `countRow()`) takes their places: those after the current objective the last
first, then those above it the first first, so each side's cut rows are a run at its end (T149,
review T147 F1: T142 had put the rows above at 1.99, below the pane, and in 15 of 180 Salvage shapes,
1920 x 1080 with the terminal on among them, the fit dropped the pane, the current objective and its
whole contract with it, before trying them). In Combat
with a contract the contract comes first and has no `data-cut`, its objective the largest type on
the view; the tally follows in smaller figures and is dropped at 4, before the controls (3).
Without a contract the tally is the hero. A downed view draws no controls and drops its tally at 3.
The scan readings list (T063; `scanBlock()`, block key `scan`) is 2 on Mining,
after the hero and before the main pair, so the pair goes first and the list before the second and
third ore; its foot is 5, and the one-line note at a spot the ore table lacks (`scanNote()`) is 2.
On Salvage it is 3 (with `scan--words`), after "Next": the sell pane (4) and the controls (3,
later) go before it. While the list or its note is drawn, Mining draws no look-alike pane. The
list's key names two plan targets that read alike (`scan.pairs`, "Gold, Bexalite within 1%"), so it
never says "none within 1%" while two do; the key wraps at the right inside its pane while the title
keeps its own width (up to 60%); on Salvage the number column is 3.8em, not 3.3em, for a
Pyro scrap field's "10,000+" (review T134).
What has no `data-cut` (the head, the hero, the current objective, a countdown) is never dropped;
if a very small window still cannot hold it, the view scrolls (`is-over`) rather than cut a block
in half. A row of a list that the fit drops is counted (T142, 2026-12-01: "a view picked by hand
cuts objectives without saying how many it cut"; the pick bar was only where it was seen, by the 86
px it takes from the region: at 1920 x 950 with the terminal on a Mission of six objectives lost two
with the bar and none without it, and a 1280 x 720 window lost five either way). `countRow()` marks
the row, `moreLine()` makes the quiet line of its list, and `writeMore()` writes every line before
each of the fit's measures, so the room a line takes is counted: the objectives' "N more above" and
"+ N more" (the service's `before` and `after` with the fit's own), the controls' "+ N more" in their
head (no line of its own), the other contracts' "+ N more" (the ones the service did not list too;
said by the head alone when every listed one is dropped), the sell lines' and the Idle notes' "+ N
more", and an ore the fit drops named on the Mining view's "Also:" line before the ones past
`MAX_ORES` (`test_page_browser.CountedRowsInTheBrowser`, which also holds that a view overflowing
with its lines drawn says so, `is-over`). The put-back keeps each list's cut rows one run beside its
line: once a counted row stays cut, the rows of its run (its list, and the side of the current
objective it is on) dropped before it stay cut too (T149, review T147 F2: a short row put back above a
taller cut one left a gap, "1 more above" over a drawn row, in 44 of 600 Mission shapes; held by
`test_cut_objectives_of_mixed_lengths_stay_runs`). A control's name and job wrap and are never cut
(since T221, 2026-12-03: a 2-line clamp on the job and a 1-line one on the name cut Combat's "Left
wing 1 / 2 / 3" third job and three of Cargo's rows in portrait, seen by the README review T219), so
a long row takes more height and the fit drops whole rows past `CTL_KEEP` sooner; Idle's figures'
labels take two lines ("aUEC from sales" was cut at 143 px in portrait). Held by
`test_page_browser.ChecksAreNotDrawn.test_every_control_and_idle_figure_drawn_whole` (the controls of
Travel (since review T231), Mining, Salvage, Combat and Cargo, and Idle, in the four shapes). The page draws no "not yet confirmed" marking (T221,
[`DECISIONS.md`](DECISIONS.md) VW-10, the user's choice): the controls' key ("not yet confirmed in a
ship"), the ring and the dimmer words on a row whose `status` is unverified or trial, the ring on
Cargo's drop-offs and its "This stop" caption, Cargo's foot note of `unverified` and the ring after
Combat's "Destroyed" all went; the payload keeps every one of those fields
(`test_page_static.NoCheckMarks`, `test_page_browser.ChecksAreNotDrawn.test_no_check_marking_anywhere`).
Selling's `unverified` note (how to read a sale's quantity) is still drawn. The rig reference is
not fitted: it scrolls its own rows.

**Rig controls (plan DX, stage DX-P1).** `service.page.controls` hides the controls block on Travel,
Mining, Salvage, Combat and Cargo. `applyPage(pg)` keeps the word in one variable, `ctlWord`, set
there before the layout's early returns (only the text `"show"` shows, since Dec 12, T673: a message
without `service.page` or without `controls` hides the block, the service's default since then), and `controlsBlock()` returns null while it is
`"hide"`, so no call site changes and a renderer added later follows by itself: `drawBlocks` drops the
block and `fit()` gives its room to the view in the render of the message that carries the word (no
reload; `applyPage` runs before `renderView`). The two single lines about the rig go with it since Dec 25 (the user's yes),
through `rigHidden()`: Cargo's "At a stop" line (`m.keys`, a block of its own) and Travel's step "Turn the mode knob to ..."
(`KNOB_STEP`, the exact sentence of `views._arrive_list`: change both together); the rig reference is not touched. Tests: `tests/test_page_controls.py` (`Static`: DX-R33 and the
part's markup; `SwitchInTheBrowser`: DX-R30 to R32 and R34 to R36, one real service, a hook that
writes the word into each message). Run alone with
`python -m unittest discover -s dashboard/tests -p "test_page_controls.py"` (about 125 s).

**The room the fit uses (task T524, Dec 9).** Two rules in `fit()`, in every view. A block of the
view the fit left with nothing to draw (every element in it dropped or itself left with nothing, and
no text of its own: `hollow()`, class `is-hollow`) takes no room, so the gap before it and the height
it grew to count as room. And when something stays dropped, the view's bottom padding may give up to
`SNUG_PX` (8 px: 24 to 16) so that a dropped block or line comes back whole, never for nothing (a type
step alone does not count) and no more than it must (the lead's ruling, Dec 9): the snug pass tries
the blocks and lines still dropped back once more with the padding given, the most important first,
with the same runs, the last one dropped tried too. It only adds: nothing drawn is dropped and no type
step moves, so the controls' text keeps its size (a first version re-ran the whole second pass and, in
`test_page_mining_mixed`'s tall shape, traded the controls' 18 px for a QUALITY line). It keeps the
padding given only when one comes back, then raises it a pixel at a time while the view still fits;
otherwise the padding is put back. The view's `ResizeObserver` watches
its border box, so the padding given is not a change of the region. On the test scene (run_a,
Laranite 600+ and Titanium) [seen, Dec 9]: Mining, 1080x1920, band on, Hide brings MOST back on both
cards with the padding at 23 px (before, the row of panes with its Refine pane dropped stood 21 px
tall after a 16 px gap, and MOST was 18 px short); with the controls shown in that frame SELL now
stands on both cards and the Readings foot gives way, by the kinds' level; Show with the band off
(1080x1920 and 1920x1080) brings the Readings foot back. Travel and Cargo with the block hidden drop
nothing, so their spare room stays empty. Tests: `SwitchInTheBrowser.test_t524_*` in
`tests/test_page_controls.py`.

**The Contracts view, the contract tracker** (stage TR2; DECISIONS VW-19, VW-20; the model is STATE.md,
"`contracts`"). The section "the contract tracker (stage TR2)" of `app.js` draws the model and words
nothing but the fixed captions. The leading contract (`held[0]`) is one full card, whose objective is the
view's main words (PG-15: it steps down the type scale, then takes a line, then is cut); every other held
contract is a row of one pane with its number, title and objective line, drawn whole or not at all. The
title is never a lead (clamped to two lines on the card, one on a row). Strong words come from keys,
never from words: `brief.law` while `brief.unlawful` is true, `brief.group` whenever set, an ended row's
end word colored by its `tone`. What gives way, highest first: the history 9; ended rows 8.5, then the
ended group 8; carried rows 7.6, then the carried group 7.5 (never while one of its rows is pinned); the
rows' short brief 7 and meta line 6 (each one kind of line); the card's payout parts 5, site 4.8, brief
4.6, place 4.4; last of all the held rows after the first at 1, the last first. A carried, `last` or
ended group is drawn with its first row or not at all (U79). The head's count is the held rows drawn plus
the "+N more held" figure (the model's `more_held` and the rows the fit put away), so it always adds up.
Its classes are prefixed (`.trk__*`, `.trk-trow`, `.trk-crow`, `.trk-erow`): `.trow` is Idle's timers.
"WAITING" stands only on a carried row, from `picks.pin.waiting`. The Pin and Dismiss buttons take a
click through `notTaken()` (review T453, finding 4). Its region figures are held by
`test_page_browser.py` (`TRK_DESIGN_HELD`: held rows drawn of eight at the longest and usual values,
P-off 8 and 8, L-off 8 and 8, P-on 7 and 8, L-on 5 and 6, in a seat).

**Combat's records (stage CB2 part A, Dec 8 and 9; DECISIONS VW-36 and VW-40, rulings U85 to U90):** the section "Combat's records" of `app.js` draws CB1's keys and words nothing: a line is toned exactly when its `tone` key is "warn" (or "bad"), never by its words. Toned lines stand in the caution band (`ul.cwarn`) under the contract card and never give way; the same lines untoned stand in the records pane (`section.ref.cbr`, "From the game's records"), beside the contract in a ship and first in the reference row on foot, which gives way at 2.7, unless it holds an untoned site line: then it is held and its other lines go one by one, the last first, counted on its "+N more" with `expect_more` as the base. Past the third `expect` line a line goes at 6.5, the partial-pay line at 6.6; FIT 6.4, RECENT rows 6.3 (the oldest first), `law.crime` in the law pane, which a crime alone draws too (`lawShown()`: a jurisdiction, a mark or a crime; the lead's ruling on review T489, fix round T499). On foot with the cards drawn, the block beside them is drawn only when it holds something (`ship_left`, `health` or a law pane); without the cards a `law` object keeps main's "No contract" block. The cards (`.fams`, with no contract) take a kind of fact off every card at once (OFFERED 6.9 to PAY 6.0), then the untoned card lines (5.5 to 5.3), then the cards after the first (2.9, counted); the estimates' source (`after_est_from`) is in sight only while a drawn card's PAY estimate is drawn (`style.css`, `.fams:not(:has(.fam:not(.is-cut) [data-est]:not(.is-cut)))`); a card with its eight fact keys null carries the held line "?: solo, risk, rep, pay, marked". PG-15's cap is built in `fit()` (`uncap()` first, `capBelow()` after `fitText()` and again after `growLeads()`, Combat only): a tally figure, the ship's name, the contract title or Health's and Your ship's big line as large as the current objective drops to the largest type token below it, never under 18 px, and carries `data-capped`. Combat's contract card's counted objective lines ("2 more above", "+ 1 more") give way at 1.9, one level after the rows they count (`cbCounted()`, the lead's ruling of Dec 8: "Objective N of M" already says where the player stands); every other view's card keeps them. While they stood, an on-foot contract in L-on with the hand-pick bar overflowed by 5 to 51 px; with them gone the spare is 12 px (f2, f3), 28 px (f3-open) and 16 px (f5) [seen, Dec 8]. With a contract at 1920 x 1080, the terminal and the readings band on, the tally (4) gives way and the records pane (2.7) stays, the design's order (`test_page_browser.ReadoutsOnCombat`; DECISIONS VW-40). A model without CB1's keys draws Combat as before (`OldAndNewMeetInTheBrowser`).

Combat's caution band (`ul.cwarn`) holding four lines or more stands two to a row from a view region of
1,000 px, and from 1,050 px (every landscape frame) flows instead: each line as wide as its words, short
lines sharing a row, 4 px apart (`style.css`, the two `@container view` rules; one to a row lost a line in
L-on with the bar, and two to a row ran over there). With no contract, the picked families' cards stand
above the tally, as a contract does (the tally first is kept only with nothing picked), and two to a row
where the view region is 1,500 px or wider (`.fams__cards`, a container query, never the window).

**Cargo with contracts (stage CG2 part A1, Dec 9; DECISIONS VW-41, PG-19, rulings U98 to U104, U115):** the section "Cargo's manifest and record" of `app.js` draws CG1a's keys and words nothing but its captions. With `manifest` set (from one contract on) the hero's middle figure is Still to deliver (`cgLeftFig`: `left.scu` and "SCU", "at least" before it on the figure's own line exactly when `left.at_least` is true, `left.text` alone where `left.scu` is null, "In all" and `total.text` under it; absent with `left` null) and its third the manifest's own grid (`cgGridFig`; the top-level `grid` and `contract_total` are not drawn), whose answer is the records' toned line (`.fig__sub--warn.cln--warn`) exactly when `grid.tone` is "warn". With no stop under way the two stand in the built lead's `.cargo__figs`. The row (`.act__main.cg-main`, no level: it holds the current objective) holds the contract card, drawn without its stop list (its objectives as for a contract with no stops; its title a fit unit at 1.9, on Cargo only, PG-19), and the side pane `.act__ref.cg-side`: the manifest (`cgManifest`, `.cman`: "Pickup: ?", the places in the model's order with "?" for a null place and "you are here", each stop by `cgStop` in the built `.stop` row's three columns, its look by its `state` word alone, the contract tag only from two contracts; "+N more" with `manifest.more` as the base; the notes but the `no_pickup` line while `pickup` stands and one contract is held) and the record under it (`cgRecord`, `.cbr.cg-rec`: the line, then one line per order; `lines` and `orders_line` not drawn). The built trade pane's lines (`trade`, `earned`), when the model sends them with a manifest, stand in the side pane after the record as one unit at 4 (a state the design did not draw). What gives way: the record's orders 6.6, counted on its "+N more" with `orders_more`; its line 6.5; done and failed stops 6.4, counted; the notes 6.3; open stops 2.4, counted; the card's title 1.9. The hero, the stop marked "now", "Pickup: ?" and a place's name while one of its stops is drawn never go (the stylesheet hides a place whose stops all went). Travel draws `stops_there` as the small block "Your stops there" (the destination's name as its asof, the box icon, one line each) in `.cg-there`, after the plan's list and before the place's own "On arrival", at 7.3. A model without these keys draws Cargo and Travel as main did (`test_page_cargo.OldAndNewMeetInTheBrowser`).

**Cargo with trade (stage CG2 part A2, Dec 9; DECISIONS VW-41, PG-17 as widened, rulings U106 to U109):** the section "Cargo with trade" of `app.js` draws CG1b's keys and words nothing but its captions. `cgTradeBlocks` makes, in this order, the goods cards (`.act__hero.gcards`: the line `goods_line` with `goods_from` once at its right and the switch while `picks.goods.can_switch`; one to three full cards, half cards (`.gcards--half`, `.ore--half`) exactly from four; a card by `cgCard`: the name, `margin.text` at the head's right, muted (`.gc__m--neg`) exactly when `margin.value` is below 0, `for_ship` whole and unclamped, then BUY AT, SELL AT, BUY HERE, SELL HERE from `buy`, `sell`, `at_here.buy`, `at_here.sell`, each through `cgPrice` (datedLine: the figure, its day and the accent "here" when `here` is true never shrink, the place and system after them do), a row absent where its source is null), or with no card the switch alone (`.cg-sw`); then `buy_here` (`cgBuyHere`, `.selltab.cg-bh` with `.bhr` rows: "Sold here, pays more elsewhere", `from` once, WHAT with `for_ship` under it, BUY HERE, SELL AT, MARGIN as the model's text; "+N more" with `more`). With no haul (no `contract` and no `manifest`) they stand before the built trade pane; under a haul after the contract row. Then the trades (`cgTrades`, `.cg-trades`: "Trades this session" and "as logged", a `.trow2` row per `rows` entry with the quantity `scu` "SCU", else `logged`, else nothing; "+N more" with `more`; Spent, Earned and Net each only when sent, no `.tsum` line when all three are null; `open` as "what: text" and `last_session`'s text alone, as `.cln` lines). The switch (`cgSwitch`) reads "Show my picks" while `picks.goods.showing` is "plan" and "Show the plan" while it is "picks", and sends one `POST /api/picks/group/show` with `{"group": "goods", "show": ...}` through `change()`: the page changes on the next message. The empty block's second line is the user's ("Stops come from contracts and trades from the log; the log cannot see the cargo grid.") and stands with the trades but not with a card, buy-here or the switch. What gives way, with no haul: buy-here rows past the third 6.8 and the trades' rows past the third 6.0, counted; on every card at once (`data-group` `cg-here`, `cg-est`, `cg-buy`, `cg-sell`) BUY HERE and SELL HERE 5.9, the estimate 5.7 (a buy-here row's too), BUY AT 5.6, SELL AT 5.5; the cards after the first 2.9, the last first, counted on "+N more picked". Under a haul (D4): the same rows and kinds, the cards after the first 4.6, the cards block (or buy-here, or the switch alone) 4.5, the trades 4.4, all before the controls (3). Travel draws `goods_there` beside "Your stops there" in `.cg-there` as the small block "What terminals there buy and sell" (asof "each dated", the sell icon, two lines each), at 7.4. Selling draws `goods` as "Your goods" (`.selltab.cg-goods`) right after the head, each row the built picks row (`sellPickRow`, which the place's table also uses now) with "Bought" or "Picked" (`.sr__why`) under the name by `why`; while it stands, the rows of both tables past the second give way at 4, counted (`sellCut`), and the plan's figure (`.sellhero`) at 4.5. A model without these keys draws the three views as main did (`test_page_cargo_trade.OldAndNewMeetInTheBrowser`). One count of the design is not met: g4-nosum in P-on with the bar draws 5 trade rows where the mockup measured 6.

**The idle view's "Last known" block** (plan T539 stage K2, the design's variant 2,
the user's choice of Dec 9). With no game running, `vIdle` draws one block after the facts and before
the bottom row (which keeps `margin-top: auto`, so the block takes room from the empty band, never from
the bottom row), from the idle model's `last_known` (the payload's `last` object; the model's `last`
stays the hello's since line). Its head is always "Last known"; its right side reads "Cut short
<when_text>" with the warn icon only when `cut_short` is true. Then the balance at the facts' figure
size (`--t-2xl`, `--t-3xl` in the tall shape) with "aUEC" and "As of <as_of>", and the ship's name
with its time, then an H2 row and a QT row, each only when sent, as the band words them (key,
segmented meter through `meter()`, value, its own time; the band's warn and bad tones). A balance over
`LK_LONG` (11) characters puts the block in one column (`lastk--long`), the ship under it; under 900
px of region the same by a container query. The page takes a value as `renderReadouts` does: a figure
of `RO_FIGURE`'s form, a percent of `RO_PERCENT`'s, a time of 1 to `RO_WORD_MAX` characters, a ship's
name of 1 to `LK_NAME_MAX` (64), a fill a number from 0 to 1, a tone "warn" or "bad" or none; a part
with anything else (a value with no time of its own included) is not drawn, and with neither a
balance nor a ship there is no block at all, the view's nodes exactly as with no key. The block has
no `data-cut`: the fit drops the bottom row's lists before it. Its rules are the design's,
moved into `style.css` after `.idle__last` as they are. Measured by
`tests/test_page_last.py` (headless, 2026-12-09): 145 px high in P-on, L-on and L-off and 175 px in
P-off with the design's Fresh values; 284 px (339 px in P-off) at the longest values; no text under
18 px (20 px in the tall shape); nothing wider than its box; at the longest values in landscape with
the terminal on, the bottom row reaches 1.33 px into the view's bottom padding (scrollHeight 892
against 891), which `overflows()` counts as fitting.

**The strip's aUEC cell while the game starts** (plan T539 §5.8 part 5, the user's yes of Dec 9).
`renderReadouts` draws the last known balance from the payload's top-level `last` in the aUEC cell
(`#b-bal`) exactly when the game runs (`view.rule` is not "no_game"), no live balance is drawn (the
readouts block is null under its rules, "menu" included, or its `balance` is null) and
`last.balance.text` is a figure with a time (`roHandOver`). The cell then has the class `si--last`
(the figure in `--c-text-2`, one step down from live text) and its key reads "aUEC · <as_of>", or
"aUEC · CUT SHORT <as_of>" with the two words in `.si__cut` (amber) when `cut_short` is true; the key's
title says "aUEC, last known ...". The CUT SHORT span is made once (`roUi.balCut`). When the live
balance comes, the cell is the live one in place: the key back to "aUEC", the class off, never two
figures. With no game there is no cell: the idle block has the figure. The compared JSON is now
`[block, hand]`, so a change of `last` alone redraws the cell, and nothing else does.

**The dashboard without a game plan on the page** (plan T277 stages P4a, P4b and P5, 2026-12-06 to
12-07; the service's side is "The dashboard without a game plan" above). Built from
the chosen design and nothing beside it: its classes and markup, its
`picks.css` taken into `style.css`, no new color, type size or line width. The mockup's `fit.js` is not
the page's code: the page's `fit()` keeps its own second pass. A message with no `picks` block (an
older service) draws every view as before ("No plan loaded" on Now).

- **The picked-ore cards on Mining** (stage P4a; DECISIONS PG-10, PG-12 to PG-14,
  PG-16, PG-17; `oreCard(o, half)`, `oreFacts`). One to three picks are full cards; four to six are
  half cards, and only picks are ever half cards. A full card's new lines are kinds: SELL and FOUND in
  its first column, CRAFTS, QUALITY and MOST in its second; a half card carries SELL, FOUND and CRAFTS
  in one column. A line whose key is null is not drawn. Full cards stand two to a row where the view
  region is 1,500 px wide or more (`.ores--grid`, a container query, never the window's width); in
  portrait always one to a row. The line over the cards holds the switch (the plan's targets or my
  picks, `POST /api/picks/show`) when a plan run gives targets, and its short form when not; the head's
  "Ores" button opens the ore table. With no place known the readings list and the line over the cards
  say so (`noPlaceBlock`), with a "Pick a place" button.
- **The fit's rule for a kind of line** (stage P4a; PG-16). Each kind is a unit (`data-group`) that
  `fit()` drops from every card at once and puts back on every card at once, at its level
  (`FACT_CUT`: MOST 2.9, QUALITY 2.8, FOUND 2.7, CRAFTS 2.6, SELL 2.5), and the kinds are one run, so
  whatever stays is a leading part of SELL, CRAFTS, FOUND, QUALITY, MOST (NP-R46). Mining's controls
  block outlasts the kinds and gives way at 2.15 (PG-13); before it gives way it takes its type steps
  (PG-14: `data-shrink`, `CTL_STEPS` "18 16 14 12", each a unit at `CTL_SHRINK` (8), above every
  `data-cut`; taken largest first, given back last in the second pass, smallest first, the stylesheet
  re-scoping the block's type tokens by `data-step`).
- **The ore table** (stage P4b; PG-11). One component, the `otab*` functions, fed by a
  column list (`ORE_TABLE`, `ORE_COLUMNS`): its builders name no column, and each column carries its
  head, its sort, the region width from which it stands on the first line and its cell (the comment
  `<otab>` in `app.js` has the whole spec). Two homes: in Mining's place while Mining has nothing to draw
  cards from (`picks.showing` null), and a layer over the view region (`#layer`) opened from Mining's "Ores" or the desk
  panel's Picked part, with Back; one table on screen at a time. A click on a column head sorts by it
  (rows with no value after the rest, ties by name); the filters are "here" and the mode. The **draft**
  (`pk`: ticks and lowest qualities) is page state: it survives messages, a view changing under the
  layer and the table being left and opened again; a draft the user has not touched follows the
  message's picks; one request sends it; Back drops it, keeping the filters and the sort. A seventh tick
  is refused in place, the draft keeping its six: the count reads "6 of 6 picked" in its full color and
  the row says "Six at most: untick one to pick <ore>."; a ticked row is never hidden by a filter. The catalog is
  fetched the first time a home is on screen, with a loading state and, after a failure, "Try again"
  (NP-R48), and again once per revision a message names (`catEnsure`, `pk.asked`; T533). A send refused
  or unanswered sets the send button's words back ("Show N ores"; T533, as the contract table's). Only the rows scroll.
- **Mining's picked cards, the rules the code holds** (stages P4a to P5; PG-10, PG-12 to PG-14, PG-16).
  Mining's whole order of giving way, the highest first (`vMining`, `FACT_CUT`, `controlsBlock(m.controls,
  2.15, 2.45)`): Nyx I's ground strip (`spare()`, `SPARE_AT` 20: it comes back last, in the room the rest leaves, and only
  the controls' type steps make more), the controls' type steps (8), the head's chip (6), the readings list's foot (5), the
  refine pane (4), the card kinds MOST 2.9, QUALITY 2.8, MODULES 2.75, the spot list or FOUND 2.7, CRAFTS
  2.6, SELL 2.5, a control past the sixth (2.45), the compact contract (2.4), the goal pane (2.3), the row
  that holds them (2.2), the controls block (2.15), the readings list (2), the cards after the first, the
  last first, named on "Also:" (1). Never dropped: the head with "Ores" and the switch, the line over the
  cards, and the first card's name, tier line, Take / Skip and readings. Half cards (four to six picks)
  stand two to a row, and three to a row where the view region is 1,500 px or wider (`.ores--half` in
  `@container view (min-width: 1500px)`; the Designer's choice, open to change). The cards of one row line
  up: full cards two to a row and half cards each span three rows of the cards' grid as a `subgrid`, so
  heads, readings and lines start at one height across a row. A card's label column is
  `minmax(calc(4.5 * var(--t-cap)), max-content)` (`.ofact`): a floor of four and a half label sizes that
  grows with a longer label, so no label paints past its box. Every crowd figure (a price, a refinery
  bonus, a "here" figure) keeps its date beside it (`.fdate`, `nowrap`), and the place after it is what a
  clamp cuts, with the whole value in `title`. The ore table opens (`oreOpen`) with a place's ores first
  (its ship ores, then its ROC and hand ores, each by share, the largest first), then every other ore, the
  rarest tier first, an ore with no tier after those with one, the rows that cannot be picked last, ties
  by name; without a place the same without the first run. With no place the "Here" filter is drawn and
  cannot be chosen, and the Here column's head cannot be chosen either (`can: (ctx) => !!ctx.spot`).
- **Each ore's best spots** (T536, the page's part of T525; design option B;
  DECISIONS PG-21; the shapes in STATE.md, "Best spots"). One element, the spot list `.bsl` (`spotList`): a
  head (BEST SPOTS, the model's `count`, GRADE with its range, and a spot's own range beside it where a
  location changes it), "Not in <system>: the best spots elsewhere" when `in_system` is false, then one row
  per spot on seven subgrid columns: the spot and its body (two lines at most, never cut by width, whole in
  its title), the system, the share, the floor and the odds, the nearest refinery (the one cell that
  truncates, whole in its title), its distance, its bonus with its date (`.pos` / `.neg` by `bonus_value`).
  A null refinery is "?" (its title says why) with the distance and the bonus empty, a null bonus "no
  report", a null odds an empty cell, fewer spots fewer rows: never another figure in their place. The page
  ranks and words nothing but its labels. The list is a `div` holding a `dt` and a `dd`, so it stands in a
  card's `dl`. On Mining's full cards it takes FOUND's place under the two columns, a kind
  (`data-group="spots"`) at FOUND's level, 2.7 (`FACT_CUT`); a half card has the design's compact BEST line
  there instead (`bestLine`, kind `best`, 2.7, two lines, whole in its title). `bsOf` judges the block: a
  null, a missing key or no spot leaves the card as it was (FOUND), so a payload from before T534 draws as
  before. In the ore table a chevron (`.ochev`) after an ore's name marks a row with a list; a click on the
  name (`oreToggle`) opens it under the row's second line and above LOWEST (the component's `under` hook),
  one row at a time (`pk.open`, page state like the draft), and a second click closes it; the open row is
  `.orow--open`. The list a row opens is a stored pick's own (`picks.ores[i].best_spots`, at its lowest
  quality), else the row's `best_spots` for the place's system, else its `""` entry (`oreSpots`); a new place
  with a list open draws the rows afresh. Tests: `tests/test_page_bestspots.py` (skips without Edge): the
  lists against their models on one and three cards, each unknown, a null list and an older payload, the
  half cards' BEST line, the order of giving way in the four frames with one to four picks (no text under 18
  px, nothing cut or scrolling), and the table's one open row; `T536_CAPTURES=<folder>` saves the frames.
- **Each ore's mining modules, the MODULES line** (T552, Dec 9; design option B "ladder" since T559, the user's
  choice of Dec 9 over A "across"; DECISIONS PG-22; the block in STATE.md, "Mining
  modules"). The model's `modules` carries no words: the page writes them (`modWords`, `modRungTitle`, `modPair`,
  `modValue`, before `oreFacts`). The value (`.omod__v`) has three forms (`modValue(w, form)`, the class
  `omod__v--<form>`), each first with the set (`setup`, the two names joined by " + ", never cut; "to 8,800 mass"
  after it, quiet, when `reach` is a number). Each rung of `harder` (two at most) is a box of its own
  (`.omod__rung`): the pair, every name a box of its own, with a FIRED tag (`.omod__fire`) after each fired name
  (one after a twin pair both fired; an always-on module carries none), and the ratio rounded to one decimal as
  "×1.4". **The ladder** (`ladder`, a full card): the set on its line, then each rung on a line of its own, "if
  impossible" before the first and "then" before the second; a rung too long for the column wraps between words,
  never inside a name, a tag or a figure, and every line stays in sight. **The line** (`line`, the ore table's
  open row): one line high (`overflow: hidden`), "if impossible:" inside the first rung and "·" before the
  second; a rung the width cannot hold wraps out of sight, the last first. **The set** (`set`, a half card): the
  set alone, the rungs in the title. The title holds the whole line in words, the rungs as "breaks a rock 1.3
  times as heavy, against Rieger-C3" (a default of two of one name reads "against two Rieger-C3"), and the gadget (the Sabir) only there: "Last resort: a Sabir on the rock, with Surge + Surge fired, breaks a rock 2.9 times as heavy." from the block's `with` (DECISIONS PG-28), "A Sabir on the rock: N times." for an older block with none. A hand ore draws "None mined by
  hand" (title "Mined by hand (the Multi-Tool with the OreBit), or with the ATLS GEO at reduced power: no module
  applies", the second half only when the block has a `tool`), a vehicle ore "None mined with the ATLS GEO" (the
  block's `tool`, never a name in the page; an older block with no `tool` keeps "None mined with a ROC"; T657 plan
  5.5, stage W, T668), and a null block or one of another shape "?" with the reason in
  the title, never the default pair in its place. On every card the line is an `.ofact` (kind
  `data-group="modules"`, 2.75 in `FACT_CUT`: after QUALITY, before the spot list) and the first column's last
  line: after SELL (and FOUND, on a card with no spots) on a full card, after BEST (or FOUND) on a half card. With
  no SELL the first column holds MODULES alone; given way, such a card keeps the one-column grid it has without
  the key (a rule in `style.css`). In the ore table the open row draws the line under its spot list and above
  LOWEST (`oreMods`, `oreUnder` through the component's `under` hook): the label in the list head's type
  (`.cap`), the line with its rungs, a picked ore's own block (`picks.ores[i].modules`, `orePickedMods`) else
  the row's. A model without the key (from before T544) draws no line anywhere, the card and the row as before.
  Measured in the four frames (`tests/test_page_modules.py`, Dec 9, run_a at ARC-L4, the model's own blocks and
  the design's two-rung ones): with one pick and with two, the controls' type and every other card line are what
  they are without the key (test_11); the ladder shows with one pick in portrait with the terminal on, both rungs,
  and the set on half cards with four picks in portrait with the terminal off; in the other one- and two-pick
  frames it gives way, with two picks in portrait with the terminal off while the spot list stays. Option A, as
  T552 built it, cost the controls' type in the two frames with the terminal on (18 to 12 px in portrait, 16 to
  12 in landscape).
- **The contract table** (stage CB2 part B1; U93, U95). The ore
  table's component over a second spec (`CONTRACT_TABLE`, `CONTRACT_COLUMNS`), with the contract catalog's own state
  `ct` beside the ores' `pk`: the catalog held, its fetch, the draft, the sort, the filters and the send are per catalog,
  and the ores behave as before. Both catalogs are fetched through `catFetch` and show their loading and failed states
  through `otabState`. The catalog comes from `GET /api/catalog/contracts` when `picks.catalog_revs.contracts` is new
  (fetched only while the table is open), once per revision the message names (`ctEnsure`, `ct.asked`; T533). A layer only (`#layer`, kind "contracts"), with Back, opened by one function,
  `ctOpenTable(view)` (`window.scdash.openContracts` for the tests): from the desk panel's "Contract table" it starts on
  all views, as from the empty tracker's "What I'm after" (`a1-empty`), and from Combat's quiet "Contract table" in the head (stage CB2 part B2, `s4`; drawn with no contract and no card, only while `picks.catalog_revs.contracts` is not null: `s6`, the brief table missing, draws none) on "combat". Filters: the catalog's `filters` (view, setting, law,
  system) and "Solo", on when the table opens, which hides a row whose `group` is "all"; a ticked row is never hidden.
  A cell places the row's worded value and words nothing; the one tone is the group mark's, by the row's `group_tone`
  alone. A row's own lines under its first line (the site lines) come from the spec's `lines(row)`, and the tier choice
  ("Any" first, then the row's `tiers` with their counts) from `spec.choice`. A column with `head: null` has no head or
  cell on the first line, and `line2.field: false` gives it a head on line 2 only (Site). The draft is
  `[{id, q}]`; the send is one `POST /api/picks/group` with exactly `{"group": "contracts", "items": [...]}`, an item
  `{"key": k}` or `{"key": k, "up_to": tier}` (the tier's key). A tick past `picks.contracts.max` is refused in place,
  as the ore table refuses a seventh. Against a payload with no `contracts` group (an older service) the table is not
  drawn and no way in is (not the desk panel's, the tracker's or Combat's: `ctWay`, `ctCatalogNamed`). Picks the table no longer has are said under the bar by the fixed caption "Not in this build's table" with `left_out` as its figure, only above 0 (`ctLeftOut`, `.otab__left`; the brief's ruling over the mockup's sentence). Since stage AC3 part V a
  Crafting card's FROM row is a fourth door: `ctOpenTable(view, family)` with a family key sets `ct.lead`, which clears
  the sort, puts that family's row first (before the ticked rows) and keeps "Solo" from hiding it; Back clears it, so
  the other doors open the table in its own order. Since stage AC3 part T a spec may carry `most`, the refused row's
  word (the blueprint table's "Four"; a spec without it reads "Six"), and a cell whose class holds `clamp2` has its
  whole text in its title (only the blueprint table's Needs cell uses it).
- **The place chooser** (stage P4b; PG-18; `placesDraw`): a second layer, the places of a
  system grouped by planet with its moons, then belts and bases; a system with one group (Nyx) flows its places into the columns (T670); a click sends `POST /api/picks/place`,
  "Clear" sends null. While no place is known it offers the suggestion, "Last seen: <place>, <date>,
  <time>", with Use (`pkSuggest`).
- **The desk panel's "Picked"** (stage P4b; `renderPicked`): the picks as a list of groups
  (the ores with their lowest quality, the place with where it comes from: `PICK_SOURCE`, "picked by
  hand", "from the log", "nearby, from the log", "from the plan"), each with its way to the table and a
  "Clear", drawn to grow with stage FW1's pick groups. Since stage CB2 part B1 a CONTRACTS group stands after the place,
  before the pin, while the payload has a `picks.contracts` group (`contractsGroup`; stage CB2 part B2): one line per picked family, its `giver`, `shape` and `up_to_word` joined by " · " (a null part left out), the group's `text` and the left-out line in the muted `.ppick__when`, then "Contract table" and "Clear" (one `POST /api/picks/group` with `items: []`); empty, "Nothing picked" and "Contract table" alone, with Clear while `left_out` counts stored picks the table lacks.
- **The other views' new blocks** (stage P5; `fresh(node, n)`). Now: with a `picks` block
  and no place, "Place not known" and "Pick a place"; a place picked by hand and none from the log under
  "Place", its name, and "<system> · picked by hand"; Here (`here`, at most four lines, a line of
  `.pieces` when it holds several figures) and Picked side by side in `.now__duo`, stacked below 1,100
  px. Travel: "On arrival" (`arrive_from` "place", up to five lines). Refinery: `.prow` rows in place
  of "Refine here" (`refPickRow(x, place)`), "better:" or "best:" only on picked ores, never on the
  place's eight best bonuses; the first three rows always stand and every row after them is a counted
  row at level 6, the last first, under a "+N more" line, and a row goes whole. Selling: the What /
  Here / Best elsewhere table (`.sr__grid`, each row on its columns by `subgrid`) and `prices_note`; with
  a `picks` block, no plan loaded and nothing to list, "No sell list here" with only the price note
  under it (the user's words, 2026-12-07). Salvage: the sell lines block (`.hblk`). Cargo: up to three
  `trade.best` lines under the Bought line, taking no room when every line is cut. Idle: the Picked
  line, on two lines. Levels: Now's Here 6.5 and Picked 6; Travel's, Salvage's and Cargo's blocks 7.5;
  Idle's 5; all under `CTL_SHRINK` and above each view's highest older level. A block the tables gave a
  view is marked `fresh` (`data-fresh`): it goes first, and in the fit's second pass it is not put
  back once anything else stays dropped (found by P5's order test: Salvage's block came back while the
  controls stayed dropped).
- **Tests**: `test_page_browser.py`'s `PicksOnMiningInTheBrowser` (P4a), `PickerInTheBrowser` (P4b),
  `SmallBlocksInTheBrowser` and `SmallBlocksModelKeys` (P5; its captures only with `SCDASH_P5_SHOTS`
  set), each in the governing and the tightest region of the four frames ("The regions" under *Measured (the
  dashboard without a game plan on the page, ...)*); `test_page_static.py`'s checks of the table component and the controls' steps.

**The switcher and the desk panel.** "Live" (pressed while the rules choose), a menu button, "Rig
reference". The menu opens the desk panel: the twelve views to pick by hand (Contracts since
stage TR2; the one shown pressed, the rules' choice tagged "auto"), "Back to Live" when a view is
picked, the quick timers with a remove button each (the list scrolls past 280 px, so the add
buttons stay in sight), a name box and the 5 min to 2 h buttons. A view picked by hand puts a
quiet bar above the alerts with the way back. Every change goes through `change()` and
`request()` (the token header, `{status, answer}`), one at a time:

- The clicked button is marked busy, and nothing changes on the page until a message carries the
  change. A change that was taken keeps the controls busy until a message has been drawn, plus
  `MOVED_MS` (450 ms), `CHANGE_HOLD_MS` (2.5 s) at most, so a second click lands on what the user
  then sees.
- The second click of a double click is ignored, and `notTaken()` drops a pointer click at the
  place of the one before it within `MOVED_MS` of the list under it being redrawn (the timer
  list; the rig reference's rows, numbers and Actions list; the picks' ore table, its ticks and
  its sorting, and the place chooser; the tracker's Pin and Dismiss buttons). A click from the
  keyboard is always taken.
- A refusal (503: the service is reading the log; 403: the page is out of date; 400: the
  service's reason) or no answer within `REQUEST_SECONDS` (8 s) is said in a toast at the bottom
  right for `TOAST_SECONDS` (7 s), and the controls are free again.

`window.scdash.post()` is kept for later stages ([`STATE.md`](STATE.md), "From the page");
`window.scdash.views` lists the renderers and `window.scdash.rig()` returns a copy of the rig
section's counts and state, both for the tests and changing nothing.

**Choices kept as constants at the top of `app.js`:** `FULL_ALERTS`, `ALERTS_SHOWN`,
`TOAST_SECONDS`, `QUICK_MINUTES`, `QUICK_LABEL`, `MAX_OTHER_TIMERS`, `MAX_ORES`, `CTL_KEEP` (6),
`HIDE_ALERT_THE_VIEW_SHOWS`, `REQUEST_SECONDS`, `CHANGE_HOLD_MS`, `MOVED_MS`, `SHORT_FEED`,
`QUIET_INTERVALS` (2) and `QUIET_EXTRA_MS` (3000: the stream counts as gone after two keepalive
intervals and this, 33 s at the default; the interval is read from each keepalive's data), and
`FAR_TIMER_HOURS` (3).

**The ship band and the balance** (stage 6b-C, 2026-11-30; `renderReadouts` in `app.js`, after the
strip's block; the stylesheet's section of the same name). `board.readouts` ([`STATE.md`](STATE.md),
"`readouts`" and "How the page draws `readouts`") is drawn guarded, after the strip and before the
view, so the view's fit measures the region with the band in it; the view region's
`ResizeObserver` fits it again when the band wraps on a resize (`test_the_band_takes_its_room_from_the_view`).
The balance is a cell of the strip (`#b-bal`, "aUEC"); the band (`#band`) is a row of its own in the
shell's grid between the strip and the alerts, across the terminal's column in landscape, with
its cells made once (`makeBand`) and kept: a message whose block is the same JSON as the last one
drawn changes nothing, and a new one sets only the texts and classes that differ, so a speed that
changes every second rebuilds no node. Nothing of it runs on the tick. A value that is not of the
form the payload sends (`RO_FIGURE`, `RO_PERCENT`, a word of at most `RO_WORD_MAX` = 24
characters) is a dimmed dash, and a block that is not an object is no block. With `view.rule`
"no_game" or "menu" nothing of the block is drawn (`RO_OFF_RULES`: the block is left-over data
there, review T048). Stale: the band and the balance at opacity .45 and the key's words
`RO_KEY_STALE` ("No new readings") with the triangle; otherwise no key, and the band's line ends at
its last cell (as it did before for checked readings). Until T221 (2026-12-03) a fresh band whose
readings were not all checked drew `RO_KEY_UNCHECKED` ("Not yet checked in a ship") with the ring;
the user had both removed ("can we also remove that stupid 'NOT YET TESTED IN GAME' label",
[`DECISIONS.md`](DECISIONS.md) VW-10), and the page no longer reads `verified`. The service still
sends it: since stage M3 "checked" is the service's `verified` over the readings the band shows (`readouts.shown` and `readouts.verified`, called
by `views.readouts`; [`STATE.md`](STATE.md), "`verified`"), not over every reading the model uses: QT
counts only while its row is drawn, the jump rule's readings (`readouts.JUMP_RULE`, six since T292) only while the speed's dash stands for a jump or a jump not known, VTOL only while its row is,
the master rule's readings only while the MODE cell draws a master word and the rule is not yet
checked in a ship (since 2026-12-03 it is, `readouts.MASTER_RULE_CHECKED`, so they count only as
Pwr's lamps; 5.0's own reading still counts), the rig's own check only while it draws an operator
(`operatormode.CHECKED`, True since the same flight), and the seat and class readings never. With
today's checks `verified` is false in a ship for MAIN alone, and for QT or the jump rule while drawn. The band goes under the "no
connection" banner (`body.is-offline .band`) and stays with the rig reference open. Layout: cells
wrap whole. Everyday values take one line of 52 px at 1920 wide and two of 48 px at 1080, a VTOL
ship's too, and since M3's rework (below) so do the longest values measured, with every MODE word.
From stage 6b-D (T135, 2026-12-01: Lights, LAMP and QT) until that rework the longest values
(decoupled, gear and VTOL moving) took two lines at 1920, with cells on both, and with wide digits
(1,888 m/s, 188 / 188) three at 1080 (145 px): the user chose (2026-12-01, before noon) to let
the band wrap when its values are long, and it still wraps for a value wider than any measured.
Review T136 then found a VTOL ship's everyday states (VTOL In at 1,236
m/s, landing with VTOL Out, the gear moving, gear and VTOL moving together) taking a second line
that held the key alone, and the user chose (early afternoon) to tighten the cells and let the key
shrink away: the cells' side padding is `--rd-pad`, 20 px at 1920 (no token is 20 px) and 24
(`--s-5`) in the narrow block, with the band's own padding `calc(var(--pad) - var(--rd-pad))` so the
first cell's words stay at `--pad`; and the key (`flex: 1 1 0`, no padding of its own, a container named
`rd-key`, which `frame_problems` allows beside `page`) never forces a line: it takes what its line leaves, shows its words with an ellipsis
above 142 px (at least "NOT YET..." when measured, "NO NEW..." since T221), its icon alone from 45 to
142 (the ring until T221, the stale triangle), and nothing at 44 or less, with `--rd-pad` on its last
shown part so its words end at `--pad` (measured with the ring, "Measured (the ship band, stage
6b-D)" below: its "ring" column is the key's width, the same for the stale key; the tests hold the
line counts, fresh with no key and stale with the key's three widths, each seen,
`test_the_band_s_lines_at_1920_and_1080_nothing_cut`, and the rules as text,
`test_page_static.ShipBand`).
The MODE cell (stage M3, 2026-12-02, the user's choice of place) is the
band's first, made once with the others and always drawn while the band is: `mode.text` as the block
sends it ("SCM/GUN", "MINING", "NAV"), or the band's dimmed dash; it takes no tone and no triangle
(a mode is never a fault: it is not a `word()` cell, and `drawBand` sets no class on it), and it dims
with the band when stale. With the rig's reader off (`rig_input`, until an HID backend) the block
carries the master part alone, so the cell shows SCM, NAV or the dash. As first built, a cell of its
own (116 px with the dash at 1920, 195 with FRACTURE) cost a VTOL ship's everyday states a line at
1920 and most of them one at 1080; the user chose (2026-12-02, about 4:20 PM) to redesign it to fit,
and then (about 5:52 PM) design AB: Flight
is a row under MODE in the first cell, and VTOL a row under Gear, both in the H2 cell's form. Each of
the two cells (`.rd--mode`, `.rd--gear`) is a grid of two columns, label and value, with H2's row gap
and the cell's own `--s-3` between the columns, so its labels share a column and its words start at
the same x; a row is a span of class `rd__row` with `display: contents` (`row()` in `makeBand`), and
`drawWord` puts a row's tone class on the row, never on its cell, so `.rd--warn > .rd__v` colors
Flight's word and never MODE's, Gear's and never VTOL's. VTOL's row is shown and hidden as its cell
was; hidden, the Gear cell is Gear alone, exactly as wide as before. Every count measured is then one
line at 1920 and two at 1080, the longest included ("Measured (the ship band, stage M3)" below), so
the band never changes height with today's values; the tests hold the counts with MODE's dash and
with FRACTURE, its widest word, the longest values at 1,888 m/s and at 1,444 ("4" is this face's
widest proportional digit, not "8": review T187; since T202 every figure is 10.00 px wide)
(`test_the_band_s_lines_at_1920_and_1080_nothing_cut`), and the
rows' geometry and tones (`test_the_two_row_cells`, `test_page_static.ShipBand.test_two_cells_of_two_rows`).
Measure any new MODE word over T177's matrix before it ships: a
word wider than Flight's value (81 px coupled, 132 with the triangle and Decoupled, at 1920) widens
the first cell, and the coupled states' least room in portrait is 54.8 px (T202, tabular figures:
gear and VTOL moving with H2 at 100%, FRACTURE; 64.8 with H2 under 100%, where review T187 measured
66 with proportional figures).
Lights and LAMP are words drawn as Flight is (`drawWord`, no triangle). Since plan T693 stage B3b-2 LAMP's cell takes
a second row, FFB, while the force feedback service is installed ("Force feedback", "The page"; DECISIONS TM-27). QT is stacked under H2 in
the H2 cell, as the user asked ("a QT fuel bar underneath it"): the cell is a grid of three columns
and QT's row (`.rd__qt`, `display: contents`) shares H2's columns, so it adds no width and, the two
rows fitting one line, no height; it is shown only while `qt_fuel` is not null. A "0%" is an
empty tank and is drawn as H2's is, in the block's tone (`drawGauge`). A tone colors only its own element's value and meter (`.rd--warn > .rd__v`),
so H2's red never reaches QT's row. Every figure of the band (the speed, H2 and QT, the two counts,
each one element with the classes `rd__v rd__v--num`) takes tabular figures since T202 (2026-12-02, the lead's
decision under [`DECISIONS.md`](DECISIONS.md) TM-8): the `font` shorthand of `.rd__v` resets the
page's `tabular-nums`, so the rule sets it again after the shorthand, as the clock's does
(`test_page_static.ShipBand.test_the_band_s_figures_are_tabular`), and the cells after Speed hold
still while its digits change within a length (`test_the_cells_after_speed_hold_still_as_its_digits_change`).
Proportional, they moved up to 10.08 px from 1,000 to 1,111 m/s and 7.25 px from 100 to 111, every
second in flight. Until then only H2 and QT were tabular (`.rd--h2 .rd__v`, folded into `.rd__v`).
T142 (2026-12-01) had kept the figures proportional after measuring every band value in tabular
figures on the band before M3 (a scratch probe not kept in the repo): the longest values grew by 7
px, typical ones by 2 to 28 px, and at 1080 px "1,887 m/s" in the longest state took three lines
instead of two. Its reason, tabular digits wider than "8", does not hold for this face (the extra
width comes from "1": 6.53 px proportional against 10.00 tabular; review T187), and with AB the band
has the room: "Measured (the band's figures tabular, T202)" below. With the balance shown the
place takes the room that is left (`flex-basis: 0`, only then) and the strip takes its two rows
below 1800 px instead of 1554 (a block of its own, held equal to the two-row rules by
`test_page_static.ShipBand`): at 1554 with a 15-digit balance the place had no room and its
label ran into the balance's. An `<svg>` has no `hidden` property, so the band's icons are shown
and hidden through the attribute (`roShow`). The tests are `ReadoutsWithoutAStream`,
`ReadoutsInTheBrowser` and `ReadoutsOnCombat` in `test_page_browser.py` (on `Scene(stream=True)`,
stage 6b-B's `PlayedStream`) and `ShipBand` in `test_page_static.py`.

**When the VTOL row is drawn** (the service's rule, `readouts.Readouts._from`; [`DECISIONS.md`](DECISIONS.md)
TM-7, TM-17 and TM-19). The block's `vtol` is sent only for a vehicle whose class the stream has shown
moving since the service started: since 2026-12-08 (the user's choice, TM-19) a change of the `vtol`
word within one stay, between two messages read past the stay's settle second (a reading UNSPECIFIED
is no word). The stay's first word alone moves nothing, so a reading that never changes draws no
row, whatever its word: a ship without VTOL always reads DEPLOYED, and the Liberator's reading never
moves (RETRACTED after a bed respawn, DEPLOYED otherwise **[seen 2026-12-07, T461]**). Before, any
word other than DEPLOYED counted, so a stay begun RETRACTED marked the Liberator. A Golem powered up
in its seat changes DEPLOYED to RETRACTING and gets its row. The cost, accepted by the user: a VTOL
ship sat in with its VTOL already in, of a class not yet seen changing in this run, draws no row until
its VTOL moves. Only such a change remembers a class. Since 2026-12-04 (the user's choice,
TM-17) `Readouts` keeps those classes for its whole life, which is the service's run: the row
survives leaving the seat and sitting down again with VTOL out, a seat of another role in the same
ship, one message without the vehicle's name (the settle second still blanks the band, then the row
comes back with it), a lost stream and a restart of the game, and another ship of the same class gets
it at once. Before, the flag went with the vehicle's key and the row came back only when the VTOL
moved again (T265). The key is the class as the band names the ship by (`_class`), never an entity's
or a player's id; the classes live in the object alone, nothing is written to disk or to `status`,
and at most `MAX_VTOL_CLASSES` (64) are kept, the one whose VTOL moved longest ago going first. A
vehicle with no class keeps the old rule: the row once its VTOL has moved since its part appeared,
gone with the seat. `SHOW_VTOL` False hides the row everywhere. Tests: in `test_readouts.py`,
`test_vtol_only_after_it_has_moved`, `test_the_stream_lost_forgets_the_vehicle`, eight for TM-19 (a
reading that starts RETRACTED and never moves, the Liberator of 2026-12-07; a word read in the settle
second; another vehicle's last word; only a change shows the row and remembers the class, these four
failing on main at `8ac7522`; a power-on change; a class remembered shows its row at once; a change
on a message without the class, remembered from the next; each change makes the class the newest),
and six for TM-17
(VTOL out with the seat left and taken again, a message without the vehicle's name, another class
that has not moved, a class that never moved, a vehicle with no class, the cap) and one that only a
class-shaped name is kept, each failing on main at `13e3713`; the one for no class keeps the old
rule, so on main its behavior part passes and only its last line, which reads the memory, errors;
and in the browser
`ReadoutsInTheBrowser.test_vtol_absent_until_it_moved_then_it_stays` (a seat change at the end).
Because the service remembers classes, a browser test that needs no VTOL row on a ship uses a class
no test of its service moves (`TEST_Vtol_Probe`, `ORIG_m80`): the default Golem's VTOL moves in
others. A browser test that needs the row moves the VTOL within its own stay first (since TM-19 a
reading that never changes in a stay draws none), so it holds whatever ran before it, and checks
that the row is drawn: through `_StreamPage.vtol_out_first`, the three that seat the ship of
`LONGEST` (`test_the_band_s_lines_at_1920_and_1080_nothing_cut`,
`test_nothing_under_18_px_with_the_band`, `test_mining_combat_and_now_still_fit_with_the_band`) and
`test_the_two_row_cells`; and in `test_page_rig.py`, `RigLayoutWithTheBand.band("on")` (its Golem's
VTOL out at 185 m/s, then in at 186). The Liberator draws no row (*Known limits*, "The Liberator draws no VTOL row").

**The rig reference** (`app.js`, after the views and before `RENDERERS`; schema in
[`RIG.md`](RIG.md)). `vReference` returns one block whose node is made once and kept, so the
page, the filter and the open row survive a trip to Live. `rigModel(json)` reads `rig.json`
schema 2 with no guess (a file of another schema, or a failed fetch, shows a "Try again" button);
`rigJob(row, filter, model)` is the schema's reading rule for a row's job under a filter.
`rig.json` is fetched on the first open (`cache: "no-cache"`), an image when its page is drawn,
and nothing in the section runs on the tick.

- Eight pages, one per view of the file, and Find. A row and its number on the diagram light
  each other on hover; a click opens the row (its job in every mode, each line with its own
  mark). A mark's tooltip is the clause of `rig.json`'s `_meta.status` before its first ":" or
  ";" (at most 160 characters), else the page's own words in `RIG_MARKS`.
- The filter (All, Flight, Mining, Salvage) takes the live `view.mode` each time the reference
  opens. Under Mining or Salvage a control that changes job is cyan, one that keeps it white, one
  that does nothing there gray; under Flight nothing is cyan and a missile or scan job carries its
  mode's name.
- Find opens on what the filter changes (under Flight the missile and scan jobs, nothing first
  under All), then everything else; a number matches button numbers, words
  are tried as a phrase first, then each word anywhere in a row's texts.
- **Off the rig** (plan T781 §4.11 surface 5, stage P3, [`DECISIONS.md`](DECISIONS.md) RG-9): one
  button, "Off the rig", on the head's second row at its left, before the marks' key (`kxOpen` in
  `drawHead`, `.kx-open` inside `.rig__left` with the key, `data-page` "kx", `aria-pressed` on any of
  the four pages), one line tall in the filter buttons' look, so the row of tabs keeps today's height
  and the diagram pages their room (the user's choice of Dec 14; beside Find it did not fit with the
  All or Flight filter). Where the head is one row (landscape, terminal off) it rides with the key and
  the filter at the right. It opens the page shown there last (`st.kx`, at first Keyboard only), and each of
  the four pages carries the four as its own tabs above its body (`kxTabs`; `.kx-page` is the tabs
  and `.kx-body`, which scrolls). The four, picked by hand, are each the complete
  list of `/rig/actions.json`'s `lists` ([`RIG.md`](RIG.md)): Keyboard only (five panes, Travel,
  Mining, Salvage, Combat, Cargo), Ground vehicle and On foot (one pane each, the items with a
  controller input first), Hand tools (one pane, a group per tool family, tractor, mining,
  salvage_repair, other, under the context's title and the game's names of its tools and heads). A
  page asks for the list as Find does (mounting the reference fetches nothing); a page's own tab's
  second line is its count once the list is read ("4 lists", the ground list's `total`, "3 tools", the
  on-foot `total`), an empty line (its box kept) before that. The pages are bare (`drawKeys`, `kxPanes`, `kxPane`; no
  diagram, so nothing of `fit()` or the layout memory), P1's list rows at the section's 18 px, never
  stepped, two columns and three in a region 1,500 px wide or more, scrolling inside the section.
  One rule makes a list input a press (`kxPress`, KY-V25): the tag of `_meta.activation[<the input's
  mode, else the action's act>]`, `changed` for `src` "user", `was` the replaced bindings' words,
  `cleared` as sent, `shared` when two actions of one pane hold the same `dev` and `raw`. The states
  in words: Find's own panes while the list is read, missing or damaged (`actPane`); "No lists in
  this actions list" for `lists` null; "?" with "This list was made before the keys were read" for a
  list with no `_meta.saved`; a quiet "None" for a list of no items. A test holds that the head is
  no taller with the button than without it, in the four shapes and the four filters, but one: at
  1920x1080 with the terminal off and the Flight filter the one-row head has no room for it, and the
  key, the filter and the button go to a row of their own (66 px less for the diagram there; the
  lead's call, RG-9), which the test pins.
- **Find's Keys line** (stage P3, KY-V26): an opened action shows "Keys", its keyboard, mouse and
  controller presses in force (P1's `keyPress`, the user's changes and removals marked), or the quiet
  "none on keyboard, mouse or controller", then "Stick default" only when the game's stock layout
  gives it a joystick input. A collapsed row's hint is the keyboard key in force, else the mouse one,
  in the builder's words ("Keyboard Left Alt + N"). The page has no key words of its own any more;
  a list with no `_meta.saved` shows "?" and no hint. `actProblem` words every problem kind the list
  can send, the multi-bind one by device type. Tests: `tests/test_page_rigkeys.py` (its last class
  builds the real list from the installed game, and skips with the reason without it).
- **The layout** (built by T144 on 2026-12-01, with the lead's
  three decisions on it). The diagram's floor (`p.floor`) is the largest of `RIG_ART_MIN` and the
  smallest scale at which every two numbers the page draws keep apart, each mark at the size
  `fit()` draws it: two bound round numbers `RIG_DISC_GAP` (14 px), two bound numbers of which one
  is a box `RIG_BOX_GAP` (3), a pair with an unbound number `RIG_UNBOUND_GAP` (2; unbound numbers
  never set it beyond that). The file's `scale_18` no longer counts (the page draws its own discs,
  at least `RIG_DISC_MIN`, over the art's; the page no longer reads it). The stylesheet names the
  view region's arrangement in `--rig-arr` (`duo` terminal on, `wide` landscape terminal off,
  `tall` portrait terminal off, `narrow` under 860 px), and `fit()` lays out each page once per
  page and room (the view region's size and the head's height, `layouts`), with the rows as each of
  `RIG_FITTED` (Flight, Mining, Salvage) draws them, none opened, so a filter, an opened row, a
  pointer or a message never moves a page. In `duo` the rows column beside the diagram takes up to
  `RIG_ROWS_GROW` (160 px) while rows would scroll under a filter, never past the floor; if rows
  are still out of sight there, it grows on down to `p.least` (round numbers `RIG_DISC_GAP_LEAST`,
  8 px apart) only when that brings every row into sight (state `gave`), else it stays at the floor.
  With every row in sight and the diagram under its floor, it gives width back down to
  `RIG_ROWS_MIN` (400), never while a row is out of sight, and stops where a row would go out of
  sight (`gave` again: Grip front on the side monitor with the terminal on). Review T148 found the
  first version narrowing with rows already out of sight (a 48 px alert there: 114 to 188 px of rows
  hidden). Still under its floor after that, it stays beside at `p.least` or above (`gave`): with
  every row in sight where it can, else (no width brings them all in) at the rows width, from
  `RIG_ROWS_MIN` to its own plus `RIG_ROWS_GROW` by 20 px, that leaves the most rows wholly in sight
  under the worst of the three filters (then under all three, then the larger diagram: `most()`); only
  when no width holds `p.least` does `rigChoose()` scroll the section. Review T148's second round
  found the fix of its first round scrolling Grip front on the side monitor at 2x with all 22 rows
  below the diagram (an 80 or 120 px alert, a 1080x1700 window); now 1.128x, rows 470 px, 19 to 22
  rows in sight. It also measures the diagram above its rows (`rig__body--stack`, the rows in two columns
  from a 900 px region, hints whole on a line of their own, the page's notes under the rows), drawn
  at the smallest of the three filters' scales and held there (`--dg-h`, the rows `--rows-h` the
  rest). `rigChoose()` (pure; `window.scdash.rigChoose` for its test) keeps it when it is
  `RIG_STACK_GAIN` (1.1) times the side-by-side scale under the best filter and no smaller under the
  worst (the lead's Q-C as amended after T148), and, since T151, whenever side by side leaves rows
  out of sight and stacking holds the floor (`beside.all`: rows in sight outrank size). `tall` holds
  its diagram the same way; under its floor (T151) it gives way to `p.least` with every row in sight
  (`gave`), else draws the diagram at `p.least` with the rows scrolling under it when each filter
  leaves a row in sight. `wide` keeps its 40 / 60 split (`--rows-w` on `.rig`, `calc(60% -
  var(--s-6))`) while the diagram holds its floor; under it, the same search as `duo`'s side by side
  (`besideFit()`: the rows give the diagram width, then `p.least`). Where no arrangement holds the
  floor, not even at `p.least` (and always under 860 px), the section scrolls as a whole
  (`rig--scroll`, its head clipped sideways as before): the diagram at the largest scale that leaves
  the most rows in the section's sight under it (as many as at its floor, each fitted filter, the
  section at its top: every row where they fit), never under its floor and never larger than the
  section shows whole (the old size, kept where no row is in sight even at the floor: the small
  tabs); its row held at the art, the rows under it. Before T151 it was drawn as tall as the section:
  Right module on the side monitor with a 100 px alert at 2x with 3 of 13 rows in sight (7 now, at
  1.64x), 1 with 160 px (5), none at 1080x1600 (3); with the terminal off, 7 of 8 pages scrolled at 1280x1024 (6 of 8 beside now) and
  at 1000x1200 (all above their rows now, 3 to 8 rows in sight). `fit()` keeps the rows' scroll position, and the section's, through a new layout
  (review T148: an opened row dropped out of sight when the band went and came back). A scrolled
  section starts each page at its top and stays where it was when its page is drawn again (a row
  opened, a filter); `draw()` brings an opened row into sight in the section there, not in the rows'
  list, which does not scroll (review T148's second round: at 1280x720 a row opened from Find stayed
  out of sight, and a page opened 1,144 px down). The roomy landscape shape (large rows, 40 / 60) applies only in a
  view region 640 px high or more; under that the 1280x720 tab with the terminal off is laid out as
  with it on. `window.scdash.rig()` gives each page's `floor` and `least`, and the state's `arr`
  (`beside`, `stacked`, `scroll`; null on Find) and `gave`. `draw()` runs the page's `fit()` as soon
  as the page is in place (`pageFit`), so an opened row is brought into sight in the layout it is
  shown in; the region's `ResizeObserver` runs it again on a resize. Measured with the band on (T144's
  `cap_build.py`): on the side monitor with the terminal on Grip side, Base, Levers, Right module
  and Left module stack (Base 1.61x), Grip front gives way at 1.18x with every row in sight
  (T150's probe, 2026-12-01: 1.128x with a 48 px alert, every row; with 80 or 120 px, 20 to 22 of 22;
  in a 1080x1700 window 19 to 22; on the main screen 1.278x as before, and 1.170x beside, `gave`,
  with a 120 px alert). Since T395 (names and gray jobs never cut, below) Grip front there gives way at
  1.128x (rows 470 px) with every row in sight, and with a 48 px alert Salvage leaves 16 px of its last
  row out (21 of 22), as the user chose on Dec 7 ("Whole words, list scrolls").
- Under Mining or Salvage a part page's row that does nothing there (gray, `rr--quiet`) shows no
  place and no mode's name (`rr--line`); its job takes one line where it fits and more lines where it
  does not, never cut, and its title is its job; opened, it is drawn with them. Before T395
  (DECISIONS RG-7) the job was held on one line and cut (js1-17 and js1-19 under Mining, in every
  shape). Find's rows keep their place (a typed word may match it).
- A control's name (`.rr__h`) sits on its job's line when it is whole there, else on a line of its
  own; a name wider than the row's whole line wraps (Levers' js2-31-43 on the main screen with the
  terminal on). It is never cut since T395 (DECISIONS RG-7): before, it stayed beside its job while
  7em were free there and was cut when it was wider, 5 to 30 names a shape over the eight pages and
  four filters, and 54 to 61 in Find's control list. The layout search was not changed: it measures
  the rows as drawn, so a name on a line of its own is a row 20 px taller to it. What moved, measured
  on 336 states before and after: Grip front drawn 2.7 to 4.2 % smaller in portrait, Dials 4.1 % on the main
  screen with the terminal on and the band off, no arrangement changed, and on the main screen with
  the terminal on Grip front's list scrolls by one or two more rows under Mining and Salvage (the
  user's choice, Dec 7). Dials is drawn 8.2 % smaller (1.742x to 1.599x) on the side monitor with the
  terminal and the band on and a 120 px alert, or the pick bar with a 48 px alert; and there, with an
  80 px alert, Grip front keeps 20 of 22 rows in sight under Salvage (21 before) and 12 under All (13
  before), covered by the user's \"Whole words, list scrolls\" (Dec 7) by the lead's ruling. Find's list of the game's actions keeps its one-line hints (`.ar .rr__h`).
  Held by `test_page_rig.RigLayoutWithTheBand`'s `test_no_control_s_name_is_cut_on_any_page_under_any_filter`,
  `test_a_gray_row_s_job_is_whole_and_takes_a_second_line_only_when_it_must` and
  `test_no_row_text_is_cut_in_parts_or_in_find` (one sweep: every page and filter in eight shapes with
  the band on and four with it off, and Find's control list with nothing typed, "button" and "mode
  knob"; `ROW_TEXTS` is the measure of "whole"), and
  `ActionsInTheBrowser.test_the_actions_list_keeps_its_one_line_hints`.
- Under 1500 px the head takes two rows.
- The head's key and filter travel together in `.rig__tools` (`display: contents` in the grid
  shapes, so nothing changes there). In landscape with the terminal off and a region 1500 px wide
  or more, the head is a wrapping flex row whose parts never shrink: one row when the tabs, the
  key and the filter fit, else the key and the filter on a second row, right-aligned. Before
  `6fa5dd9` the key slid over the Find tab at about 1920 wide (found by the user).
- The section's taste choices are the 23 `RIG_*` constants at its head, each commented.
- **Find's second list: the game's actions** (stage C1, 2026-11-29).
  A switch in Find's bar, Controls (the rig's 96) and Actions (`/rig/actions.json`, schema 1,
  every action the game lists: 772 on 4.10.201.48085); the switch carries both counts, and the bar
  has no other count (with one, the hint was cut in three of the four shapes: review T064). The
  list is fetched with `cache: "no-cache"` and the page's time limit for a request
  (`REQUEST_SECONDS`) the first time the Actions list, or text typed on Controls, wants it; a
  failed fetch is tried once more after `ACT_RETRY_MS` (600 ms: the service may be replacing the
  file, review T047), one that ran out of time is not, then the plain pane "The game's actions
  could not be read", with the reason ("the dashboard service did not answer within 8 s" for the
  time limit) and Try again. Nothing of it runs on the tick or in `render()`. Every lookup by a
  name from the file is a `Map` or an own property (a group named "constructor" lost the whole
  list: review T064). Actions has the state keys (with "New in this build" when the
  list has a new action) and the source line on one wrapping row; a rail of the game's groups in
  three parts (in a ship; other seats and cameras; on the gamepad, folded at first); the rows,
  each with the control's label as the diagram prints it in the badge, the game's label, the
  device and place in the hint, and the mark of the action's own job (`rig.json` `jobs`, then the
  variant of the action's `part`, then the row). An opened row has What, Press, Game default,
  Name, On the rig, and, when nothing is bound, Room: the file's `room` drawn as it is (the page
  computes none, says "not known" for a `maybe`, never "free"), its chips grouped by device; a
  chip opens its control's page with the row open; a drag that selects text in a row (its
  internal name, to copy it) does not close it. Names that repeat are told apart by the game's
  internal names: two groups that share a menu name show the internal name after it ("On Foot - All ·
  player"), a group with no menu name shows its internal name alone, and an action whose label
  repeats in its group shows its internal name after the label, in the row and in its tooltip (the
  game names both `v_pitch` and `v_pitch_mouse` "Pitch" [game, 4.10]). With text typed, the list
  shows every group's matches and no rail entry is marked until one is clicked, which narrows the
  list to that entry. The rail moves only when the chosen entry changes
  or the fold line is clicked (it stays in sight with the groups it showed); a key, a row, the mode
  filter leave a rail the user scrolled where it is. Hiding the gamepad's groups while one of
  them is chosen chooses "On foot, ground, menus". An empty list says why: no action matches the
  text, N match but none in the entry clicked, N match but none in the key's state (one match is
  "it", with its own state), or the list holds none. Typing on Controls adds the bridge: up to eight of the game's actions that match,
  and "Show in Actions"; it, and a click on one of its rows, open Actions on key All with no entry
  clicked, so every match is there (review T064). `rigModel` now keeps each row's
  `actions` (with their `part`) and each job's `actions`, and `M.devName`. The state `st` gained
  `list`, `grp`, `key`, `fold`, `asel` and `qgrp`, kept while the reference stays mounted; the
  typed text is shared by both lists. `window.scdash.rig()` reports `actions` (the list's totals,
  or whether it is loading or failed; since C2 also `wanted`, the `rev` it was fetched under, and
  the service's last word, `heard` and `version`).
- **The list's states** (stage C2, 2026-12-01). `vReference`
  hands each message's `service.actions` and `state.session.version` to the section (`rigHear`,
  then the mounted section's `hear`, `actHear`): nothing is added to `render()` or the tick, and a
  message that changes neither redraws nothing. Nothing is fetched while the service says it has
  no list (`has_list` false) and is checking, building or failed. A `rev` other than the one the
  last fetch was made under fetches the list again (and a fetch that ends after `rev` moved is
  made again); the new list keeps the group, the clicked entry and the open action where it still
  has them, and the key and the text always. A fetch that fails drops the list for the pane. In
  the list's place: "Reading the game's actions…" (fetching, or the service still reading for a
  first list); for `failed` with no list a pane with the reason's sentence and "It is tried again
  when the dashboard's service next starts.", and no button (the page cannot start the step); for
  a failed fetch the pane with Try again. The source line is one of "Checking against the game's
  files…" (checking, building), "Not checked · build X" (failed), "Out of date · build Y" (the log's
  build is another; not said while the list is checked, when "checked again when the service next
  starts" would not be true), or "Game files · build X", with " · kept" when `game_read` is false;
  the amber ones carry the triangle. Under the keys (`.act__notes`, at most 40 % of Find's height,
  scrolling): the failed notice, the out-of-date notice, and one red notice with the octagon per
  `_meta.problems` entry (`actProblem`: the design words `unknown` and `no-row`; the other five
  kinds' sentences are this stage's, from root `AGENTS.md` §2.5 and §10 and
  `gamedata.slot_state`; inputs read as the builder reads them: a joystick one starts `js<n>_`, one
  with nothing after it is "a clear of js1"; `other-device` names only the other inputs, and says
  the slot is the game's only when no joystick rebind is among them, review T133). "Gone from the
  game since build X: N actions, in every group" ends the list under All ship groups, the labels
  in its tooltip (it counts every group's, and says so: review T133). The reasons' sentences are `ACT_REASON`; a word the page does not know
  reads as `error`'s.
- With text typed, the Controls list starts with "25 of 96 controls match “hat”": the bar has had
  no count since C1's fix F3 (review T064, round 2).
- A dimmed rail entry is at .70 opacity: the user's choice of 2026-12-01 (about 7:47 AM), from a
  sheet of the rail at .55, .70 and .85 in both looks (`data/design/actions/c2/sheets/dim_compare.png`,
  git-ignored), because at .70 it is clearly dimmed beside a live group: 4.22:1 dark and 3.69:1
  light at the default base, 3.47:1 at worst over 4,096 bases (light, on `--c-pane-2`). It was .55
  until C2 (2.6:1 light, 3.0:1 dark: review T064) and .85 in between. The page's 7:1 rule for text
  cannot hold for an entry that has to look dimmed. `test_page_static` checks 3.4:1 over eleven
  bases in both looks, the worst of the 4,096 among them.
- Under 860 px the rail is a strip above the list, at most five entries high, with the notices
  above it, and the section scrolls (built in C1, checked and captured in C2). Find's bar wraps
  there, so the hint takes a line of its own, whole (C2's captures found it cut at 820 px, and at
  1280 x 800 with the terminal on, where the view is 755 px). The notices keep their own height
  (`flex: none`): shrinking, they were squeezed to 2 px by the list in C2's first captures.
- Its tests (`test_page_rig.py`): `ActionStatesInTheBrowser` says each state in the page's own
  copy of the service's messages (`ACT_STUB` wraps the page's EventSource ahead of its script and
  counts the list's fetches), and `ActionStepInTheBrowser` has the service's own step make three
  (a list checked while the page is open, then replaced; exit 13; exit 11) with the stand-in
  builder. The test list's build is run_a.log's, and it has no problem (`act_list`; the builder's
  own six are kept in `BUILDER_PROBLEMS`, and one test draws them), so C1's tests see the plain
  state. `ACT_STUB` can also hold the list's answer (`hold`, ms) to make a rev move during a fetch.

### The layout rules a design works inside

Every view and every change to one is designed inside these rules. Most are decisions with an
entry of their own; the rest are stated here.

- **A glance from the seat.** The page is read at arm's length and beyond, by someone whose hands
  are on a stick and throttle: if a view cannot be read in about two seconds, it has too much on
  it. The numbers the user acts on (scan readings, quality figures, countdowns) get the largest
  type (DECISIONS PG-5).
- **The regions** are the strip, the alerts, the view, the feed and the terminal's region, laid out
  as *The arrangements* above says; alerts sit across the top of the view and timers live inside
  the views (VW-6); the terminal takes a column in landscape and a band in portrait (TL-9).
- **Portrait first** on the 1080x1920 side monitor, terminal band on and off; landscape kept
  working (PG-9, PG-4). Type sizes are set per layout, never scaled with the window (PG-5).
- **Nothing under 18 px** (PG-2), but for a forced layout drawn smaller (ST-8).
- **What a view may carry:** what fits whole. A view drops its least important blocks first and
  says how many rows it cut (PG-5); its main words are never cut (PG-15). The live views do not
  scroll by design: scrolling is only a fallback when nothing else fits. The rig reference is the
  one section built to be operated with the mouse, so it may scroll, page and filter (RG-2, RG-4).
- **One design system:** colors, type and spacing come from the stylesheet's tokens, and no view
  names a color of its own (PG-3; `tests/test_page_static.py`, `COLOR_LITERAL`). Red, amber and
  green always come with a shape and a word (PG-1). The faces are Bahnschrift for the page and
  Cascadia Mono, then Consolas, for the terminal (`--f-ui` and `--f-mono` in `web/style.css`).
- **Nothing that asks for attention by itself:** no sound (PG-8), nothing moving while idle (PG-3),
  and the window never takes the focus (WN-8).
- **Times are local, dates month first**, in American spelling, as everywhere in the project.
- **Looked at, not only tested.** Every view a change touches is captured in both orientations,
  with the terminal on and off, and looked at by its builder and its reviewer: alignment, spacing,
  hierarchy, nothing clipped. A view that works but looks rough is not done.

**The keys beside the controls (plan T781 stage P1, Dec 14; DECISIONS PG-29 to PG-31).** With the
controls block's `keys` "ok" or "old" (stage K4's payload, `STATE.md`), a row whose actions hold other
inputs gains one key line under its job (`.kl`, made by `rowKeys`), one group (`.kg`) per action with a
press, labeled by the action's label when its part has more than one action, else by the part's job when
the item has more than one part. A press is `keyPress(input)` (`.kp`: the `dev`'s icon `#i-pad`, `#i-kb`
or `#i-mouse` from the sprite, one `.kc` cap per word joined by "+", the tag; `.kp--yours` with "was" and
dashed `.kc--old` caps for a changed key, `.kp--cleared` with "removed" for a cleared one, nothing for a
cleared one that replaced nothing; `.kp__tag--shared` boxed); `keyPresses(inputs)` looks at the first `KEYS_SCAN` (64) inputs, orders them
controller, keyboard, mouse, and then keeps `KEYS_MAX.inputs` (six; ordered first, so a controller press late in the payload is drawn: review T803 F4; the hands block passes its items' inputs the same way), and `keyLine(inputs)` makes one group of them (the keyboard-only list's rows,
and stages P2 and P3). The keyboard-only list (`keysList`, `.ctl__extra`, its own "+N more" scope, a
sub-head `h3.ctl__sub` with "+N more in the rig reference") (N at most `KEYS_MORE_MAX`, 9,999, plus the rows the fit drops: an absurd `total` prints a plain figure) sits under the rows, in two columns, three in
a view region 1,500 px wide or more. Each new part is drawn in a guard of its own and only from the
payload's shape (a malformed part is left out, the row and the block still drawn); `KEYS_MAX` bounds what
is drawn. With `keys` "none", absent or unknown the block is the one drawn before. **The fit's levels**
are named beside `CTL_SHRINK`: the list's rows `CTL_LIST_AT` 8.5 (before the type steps), a keyed block's
rows past the sixth `CTL_KEYED_ROWS_AT` 7.95 (a view's own `rowAt` kept: Mining's 2.45), and every key
line at once `CTL_KEYS_AT` 7.9, as one empty element `i.ctl__keysunit`, made only when the block draws a
key line; while it is dropped the stylesheet hides every key line, the list and the "old" note and shows
"keys in the rig reference" in the head. A block with no key line keeps rows past the sixth at
`CTL_ROWS_AT` 7. The list's box and its sub-head are hidden by the stylesheet while no row of it is drawn,
so the fit's second pass cannot leave a sub-head alone. `fit()` is unchanged. A keyed row wraps only while
its line is drawn, and its job keeps the box it has without the line (KY-V7). Tests:
`tests/test_page_keys.py` (the fifteen row states, the list, the crowded scenes of the five views in the
four shapes at the design's regions, hostile shapes, `keys` none and absent against main's page; that test reads main's page from git (commit a647275) and, in a copy with no `.git`, skips saying KY-V8 was NOT checked; `KEYS_MAIN_GIT` naming a git directory (the main checkout's `.git`) lets it run there, read by that test alone as `git --git-dir` (never set GIT_DIR for the suite); the real-service test `KeysFromTheService` (and `test_page_hands.HandsFromTheService`) runs a service with an invented actions list in its data folder and picks views from a page of its own, since TRK_FEED answers POST /api/view in the page; about
6 min); captures of the built page in the git-ignored `data/design/keys/built/`.

**The hands block (plan T781 stage P2, Dec 14; DECISIONS VW-58).** With "Rig controls" on and the
message's top-level `hands` (stage K4, `STATE.md`) of `context` "ground", "tool" or "foot", one block
(`handsBlock`, `div.ctl.hands.frame`, key `hands`) shows the controller's and the keyboard's controls in
hand: the head (`#i-pad`, `title`, "+N more in the rig reference" counting `total` (at most `KEYS_MORE_MAX`, 9,999, as the keyboard-only list's) less the rows drawn plus
the rows the fit drops, `keys may be out of date` for "old"), the name line (`.hands__name`, the
multi-tool's head after it in `.hands__head`), then each group (`.hands__g`: `h3.ctl__sub`, a
`dl.ctl__list` of rows made as the keyboard-only list's, with `keyLine`), or "?" (`.hands__q`) with `keys`
"none" or unknown or no group. `handsData` reads the payload into a clean copy (a shape not §4.7's: no
block; at most `HANDS_MAX` 2 groups and 16 rows; `since_s` left out, so a message that changes only it
rebuilds nothing). **Where:** `handsHere(prio, rowAt)` at each of the five activity views' strip call
sites (`m.controls ? controlsBlock(...) : handsHere(...)`, the strip's block level and row level; Combat
not when downed), and `footHands` in `renderView`, which appends it once after the own blocks of
`HANDS_FOOT_VIEWS` (Now, Mission, Contracts, Refinery, Crafting, Selling), never with an `otab`, a `.ctl`,
or a view drawn as its frame only; never on Preflight, Idle or the reference. **How it gives way:** in the
strip's place the type steps at `CTL_SHRINK`, a later group's rows at `HANDS_LATER_AT` 7.5, the first
group's rows past `CTL_KEEP` at the view's `rowAt` or 7; on the six other views every unit is in
`HANDS_BAND`, above every `data-cut` of the views' own: steps 9.8 (the block's `data-shrink`), later rows
9.5, first-group rows past the sixth 9.3, the head timer chip 9.2 while the block is in the view (6,
`CHIP_AT`, otherwise), the block 9.1. The first group's first six rows have no level. A group with no drawn
row is hidden by the stylesheet. **The held height:** `fit()` calls `handsBeforeFit()` first (every chip's
level, both ways; the block's `min-height` from `handsHold` only while the view, the region's border box,
`ctlWord` and every other block's JSON are as at the last fit, else cleared and forgotten) and
`handsAfterFit()` last (keeps the block's height on the layout's 1/64 px grid, `HANDS_GRID`, or forgets it
when no block is drawn or the fit dropped it). A head's timer chip is known by the property `__chip`, not an
attribute, so with no hands block the page is as it was before P2. Tests: `tests/test_page_hands.py`.

### 5.0's fields on the page (plan T1009, stages B3 to B7, 2026-12-18)

Drawn while the model has the keys (stage BM: `STATE.md`); with no stream, a stream that says none of them, and in a replay every
part below is the page of before, held by an `OwnIsTodays` class in each stage's tests (named for the reader of ours that gave none).
The views' side has run over the real capture of Dec 19 (T1044, T1048); nothing here has been seen on the side monitor **[verify]**.
The server numbers of the stats panel are in "The stats panel".

- **Travel's quantum part** (plan T1009 stage B3, 2026-12-18; DECISIONS VW-65): with the model's `qt` (STATE.md, "`travel`")
  the "Heading to" frame gains the drive's line (`qtLine`: `QT` and the state's word, in the accent while `busy`)
  and, in the clock's place, the drive's figures (`qtColumn`): two segmented meters whenever the model gives `spool` and `calibration`, the time left
  and the distance while traveling. The drive spools and calibrates in the game's IDLE and COOLDOWN, in NAV; its ALIGNING is the 0 to 1.6 s between the key and
  the jump with both at 100 % [seen, the capture of Dec 19, T1044], so `views._qt` gives the two by their ratios, and the jump starting keeps the clock (T1048, DECISIONS VW-68). The stream's name for the target leads the log's; with no target in the log it stands alone. Stale: the frame's parts at .45 and "No new
  readings" at its foot (`qtStaleKey`, `.dest > .stale-key`). With no `qt`, or null, the frame is as before (`test_page_qt.OwnIsTodays`, its markup's
  hashes pinned from the page before the stage). Built and tested on invented models; the model's side run over the real 5.0 capture of Dec 19 (T1048); not yet seen on the side monitor.
- `tests/test_page_qt.py` (23 tests, one service, one browser, about 60 s): `B3_CAPTURES` names a folder for its captures, `B3_MEASURED` a file for the figures.

**5.0's fields in the band** (plan T1009 stage B4, Dec 18; design T1012 D2, option A; keys: `STATE.md`, "5.0's fields in the
band"). Drawn only while the block has their keys, so without them the band is today's, node for node
(`test_page_band_fields.OwnIsTodays`, pinned on 12d4c6c). `fightCell` makes, once, the cell right after MODE (SHLD over HULL:
key, 96 px meter, percent) and the cell Decoy and Noise share (`rd--cm`); `fightDraw` puts both in and takes them out again;
`facesMark` draws the faces' mark (`.qd`, four bars, two with `qd--two`) and the weakest face stands beside it as text;
`bandLaw` and `bandCs` the LAW row under Speed (the armistice lamp, the CrimeStat with the triangle or the octagon), there only
while one is lit; `bandSpool` the master part of MODE's word in amber with the triangle while `mode.spooling`, with the title
"Spooling into ...". A text not sent is a dimmed `?` (the hull then has no meter); no shields message is no SHLD row. Tones are
the payload's: the page compares no number. The shields' 0 % is red only with their power on and outside NAV (`views._fight`, T1048, DECISIONS VW-68). Lines: 2 at 1080 and 1 at 1920, but `busy` 3 / 2 and, at 1920, the two law marks
together 2 (counted without the FFB row but in `busy`; with it drawn, every count is the same but the spooling STEALTH/TURRET state at
1920, 2, and four faces with VTOL's row at 1920, 2: measured Dec 18). With a faces' mark the line is 61 px, not 48. `test_page_static` holds that no style rule but
`.rd__row`'s names that class and that `.rd--mode` has the one grid rule, so this block's selectors name neither. Tests:
`test_page_band_fields.py` (27, about 75 s; `B4_CAPTURES` naming a folder writes the captures and `measured.jsonl`).

**The band's DOORS and IFCS rows** (plan T1049 stage EP2, Dec 19; DECISIONS VW-69; keys: `STATE.md`, "5.0's fields in
the band", `doors` and `ifcs`). Two states the rig has no light for, each a second row in a cell that exists: DOORS under
Lights' word (`bandDoors`: `OPEN`, and until Dec 19 `UNLOCKED` (TM-32), amber with the triangle at `warn`, `?` dimmed with a null text, no row while
`doors` is null), IFCS under Pwr's lamps (`bandIfcs`: the list's first two entries as lamps, lit, unlit, or the label with `?`
and no square, `.lamp--q`; never a tone; no row with none). The page is built for one lamp and for two; how many come is the
service's (`views.IFCS_BAND`, G-SAFE and LIMIT since T1083). `makeBand` makes both rows once, and each goes into its cell with the first
block that has its key, null or not, then is only shown, hidden and worded again: a block without the keys leaves the band node
for node what it was (`test_page_band_fields.OwnIsTodays`). Stale, the rows' parts are dimmed by a rule of their own, since a
`rd__row` has no box. Lines, with one lamp or two: as before (2 at 1080, 1 at 1920, `law` 2 / 2, `busy` 3 / 2), but at 1920 the
row costs a second line on a four-face ship with `UNLOCKED` (plain or amber) or an amber `OPEN`, and with an amber `UNLOCKED`
beside the VTOL and FFB rows (1,880.4 px of the line's 1,880). Stale with an amber `UNLOCKED` at 1920, 9 px are left, so the key
"No new readings" has no room: the shade alone says it there. Not seen on the side monitor. Tests: `test_page_band_rows.py`
(26, about 2 min; `EP2_CAPTURES` naming a folder writes the captures and `measured.jsonl`).

- **The contract the game tracks** (plan T1009 stage B5, design T1012 D3, 2026-12-18; 5.0's path only). `tracked`
  (`STATE.md`, "`now`") is drawn by `trackedCard(x, log, live)` in `web/app.js`, above `contractCard`: on Now in the
  place of the log's compact card (the block `con`, its data `{tracked, contract}`, `data-cut` 3), on Combat (in a ship
  and on foot) and Cargo as a block of its own right after the head (`trackedBlock`, key `tracked`, `TRACKED_CUT` 1.8, under every
  other level of the two views, so the last to go), the view's own card unchanged under it. The pay (`trackedPay`, which
  `contractCard` calls too) and the `also` line are Now's alone, the pay only with `same`. The giver, title and objective
  are the game's own texts: `t()` and `lead()` only. `?` with `wait`; "No giver", "No objective shown in the game";
  "Time is up" with `out`; at .45 with "No new readings" when `stale`. "New" stands beside an objective for `CON_NEW_MS`
  (15 s, counted on the page's one-second tick) when the revision and the objective both differ from the ones drawn
  last (`trackedNew`, one memory for the page, so it outlives a change of view); `wait` and nothing tracked forget it.
  Missing or null: the three views are the page before the stage. While it is drawn, Now's "No plan loaded" block is
  not (as with a contract of the log's). Tests: `tests/test_page_tracked.py`; `B5_CAPTURES` names a folder for captures.

**Shops and services on the page** (T1079, Dec 19).
- *Now:* at any place with services or shops `site` (T1075's block) carries Services, Beds, Trade, then its shops, a row a deck (Levski) or one row "Shops" (no source gives the decks elsewhere). A bed is "your wake-up point" only where a note of `shops.json` says so [game], else "wake-up point: ?". "Loads a stored ship by itself" the same way: only the four places of Nyx with a note [ref UEX]. "Shops here" in its head opens the Shops table at that place. It is the first of the view's own to give way (`SITE_LATE`): its shop rows all at once (19.9), then the block (19.8), before the hands block, Here and Picked, so the view keeps what it had; only the free blocks (Vitals, Surroundings) go before it. On foot all of it stands in the user's frame (portrait, no terminal). A planet's town (T1075) keeps 5.9.
- *Travel:* "On arrival" ends with the destination's services on one line (`shops.arrival_line`); Nyx I keeps T1075's line.
- *The Shops table* (`app.js`, "the shops table (T1079)"; layer kind `shops`, state `sh`): opened by the desk panel's "Shops table" (after Goods) or by "Shops here". Two lists, Things and Shops, one search box, each list's count in its switch; a system and "At <place>" narrow both, and a thing's price is then the cheapest inside them. A shop opens its goods (price here, the cheapest elsewhere, how many sell it); a thing opens its sellers, the user's place first. 120 rows at most, then "+N more". It picks nothing and sends nothing. Every price has its report's day; "before 5.0" comes from `shops.PATCH`.
- **After a patch that changes shops or prices: set `PATCH` in `scdash/shops.py`** to the new version and its first day on LIVE.
- *The loading fee, est.* (`tools/sctrade/fees.py`): 150 and a figure a box [game]; that they add up is inferred, and the one trade it could be held against does not fit (Dec 17, on 4.10: 2,595 taken at the buy where it gives 1,855, and no fee seen at the sale [seen]; the module's docstring), so the page says "rough est." (T1084). Hold it against the first auto-loaded trade on 5.0. `routes` prints it as a column of its own and gives `loading_fee` per leg and row; the desk's rows and the pinned run say "loading fee, rough est. 3,020, both ends" (with "CargoDeck took off N" beside it on CargoDeck's rows); the trade view's fee line starts with `MG_FEE_OWN`. Never inside a net or a margin.
- Tests: `test_shops.py` (the models), `test_page_shops.py` (the page, an invented catalog), `tools/test_trade_fees.py`.

**A planet's ground on the page** (T1075, Dec 19). Nothing of it is sent, or drawn, away from such a planet: the keys `ground`, `site` and `go` are absent there (`views._with`), so the other models and `views_baseline.json` did not move.
- *Mining:* `groundBlock` (`.grnd`), unframed, right under the head: "Ground within 15 km of Rocky Hold", then each ground with its share and its ores, the picked ones with the readings list's diamond. A soil and the rock under it are two layers of the same land, so one town's shares may add up to 200 %. It costs no block and no line in any frame (`spare()`, T1139): fit() fits the rest first and draws the strip last, with the padding's 8 px and, where the controls are shown, their type steps (PG-14); where that is not enough it is not drawn. `test_page_surface.py` checks it with the invented price table and with none, since the cards' SELL line decides the room (until Dec 24 the test read this PC's own `prices.json`: it passed in a worktree and failed in the main tree). `ores_line` ends with "each rock stands alone, half the usual number" when every reading is of one rock at a ground spot (the rocks of Nyx I's own classes carry half the signature, within 1 % [game]). `.ore__tier` wraps to two lines inside its card: until T1075 a long one ran past the card, the view counted as too full and every block but the first card was given up.
- *Now:* `_where_on_ground`: the stream stops at "Nyx I" [seen], so there the log's town leads ("Rocky Hold", "Eastern Expanse, Nyx I"), with the stream's law; any other place the stream names stands. `siteBlock` (`.now__site`): the town's people, weapons, pads and freight elevators, and "No ship services on the surface: refuel and claim at Levski" (`GROUND_SERVICES`, hand-kept per planet [game: T1068 read every site's tiles]). The log does not say which site of a town the user is at, so the lines are the town's. "Hostile" is the records' default reaction of a group's guards, not seen in play, and the line says so. It gives way at 5.9.
- *Travel:* toward the planet, "On arrival" says which towns are good for all the picked ores (`bestspots.ground_towns`: the town whose scarcest of their grounds is largest first), then each ground's region and towns, then the services line. With no destination, in the planet's system (Levski), the same lines stand under "Where your picks stand" (`go`).
- *The place chooser* lists ore spots, not places: none of the 742 names reaches it. A group of twelve spots or more may break between columns (`.pgroup:has(> .spot:nth-of-type(12))`), else Nyx's list (1 and 12) scrolled in portrait with the terminal on.
- Tests: `test_surface.py` (the models), `test_page_surface.py` (the page). `test_page_hands.py` and `test_page_keys.py` leave the free blocks of stage EP3 out: they are `test_page_free.py`'s.

**The names the star map shows (T1081).** The star map shows the sites of Nyx I and not its towns [told, Dec 19, 2026], so whatever sends the user to a town says its main site's name first and the town after it: "Burchard's Main Site (Liar's Ford)" (`names.town_text`; a guess has a "?", a town with no named site says "no name on the map"). `LocationNames.town(code)`, `towns(body)`, `town_code(key, body)`. `bestspots.ground_text` and `ground_towns` name the towns a user can find first: a hall's site, a guess, then none; `GOOD_GROUND` (a third of the land near the town) is what makes a town worth the trip, there and in the chooser. Near a town the words have no "?" (`views._near_town`, `_ore_ground`): the site stands there whether the map shows it or not. Now: "At <site>" only where the log has the site they jumped to (`surface.at`), else "Near <the town's main site>" (`_ground_names`); the block's `town` is drawn small (`.site__town`). The cards and the lines near a town name the map's name alone ("arid ground, 87% near Baltz's Main Site"): the view's head has the town's own after it. Mining's strip reads "Ground near Baltz's Main Site" with "Rocky Hold" small (its land is that within 15 km of the town); with two picks in portrait it is not drawn: 88 px needed, 56 left with prices (their best spots go too), 16 without. Now's caption is "You are" before a name that starts with "Near" (`youAre`), else "You are at". A board's hall: "a guild hall on Nyx I (25 on the map, such as Rayari Embleton Hub)" (`taken.hall_text`).

**The place chooser's second level (T1081).** A spot of the catalog listed by its ground has `ground` {"regions": [{"name", "towns": [{"town", "name", "map", "guess", "hall", "ores"}]}], "sites": [[site, town key]]}. Its button opens that level (`groundDraw`, `pk.gspot`, `pk.greg`, `pk.gq`) instead of picking: the regions as a segment, the region's towns by map name, "All of Nyx I", and one search field over the towns (both names) and the 634 sites in them, 24 results drawn; a site picks its town. The regions wrap on a line of their own (`.seg--wrap`, `flex: 1 1 100%`: the segment's own `flex: none` ran them past the page's edge), a search's "+45 more" stands above its results, and a town's ores are four names and a count (`catalog.TOWN_ORES`), what its button holds in one line; `test_nyx_i_s_towns_stand_whole_in_every_frame` holds all eight regions to it in the four frames. Back goes up one level. The pick is the place pick with `town` (a place key): POST /api/picks/place {"spot", "town"}; it wins over the log's town while it stands and goes by the place pick's own rules.

`.bsl__grade`: a spot's own range wraps inside the card (it ran past the edge in landscape).

**Where a contract is taken** (T1076, Dec 19; DECISIONS PG-37). Table: a flag line under line 1 (text, job, where), second-line fields GUILD RANK and GUILD REP, the filter "Taken at" beside the others (reset at each opening, kept over messages, a ticked row never hidden). Combat's card: the flag line first (gives way last of the lines, 5.2), GUILD beside NEEDS, the guild's rep in REP. "Picked": `taken` under the family's name. Tracker's card: "Taken at". Now, Mission, Cargo: the site's word after the shape on the contract's brief line (for any on-foot contract with a known site, not only a board's); not on Combat, whose band says it.
No board contract has been accepted in a log we have [seen, Dec 19]; the held-contract tests use an invented log.

**The status pages** (plan T1049 stage EP1, Dec 19; DECISIONS PG-34). `vShip`, `vMe`, `vGame` in `web/app.js` ("the status
pages", prefix `sx`; CSS: the last block of `style.css`) draw `board.model.status` (`STATE.md`, "The status pages"): the head
(title, sub, "No new readings"), a note, and one block of sections. Picked by hand only: no rule chooses one.

- **Nodes once, values live:** the block's data is `sxShape` (keys, titles, tiers, the cells' `k`, kind and label), so a message
  that changes values writes texts (each through its one text node), classes and a meter's fill. No value moves a height: a
  figure's line keeps its step's height (`--sx-f`) when `sxFigures()` steps its type down, a meter with nothing to show keeps
  its place, Events keeps two lines. So the fit, which runs at every message, lands on the same step and cuts.
- **The fit:** `data-shrink` (the controls' level) with the steps `m s` under the block's own size (l); then the sections by
  tier, the last of the page first: `data-cut` is the tier plus the place in the page as its fraction (2.06 = Weapons), since in
  landscape the two columns part the page's order in the document. Settings (tier 3) is `fresh()`: it does not come back while
  a tier 2 section stays dropped. `sxFoot()` (from `writeMore()`) says "+26 more: Assists, Settings". `sxFigures()` runs at the
  **end** of `fit()`, not in its head: the step is chosen by the pass.
- Landscape with the terminal off (the view 1500 px or wider): two columns (each renderer names its right column's keys). A
  short region (three alerts in landscape): Doors and Ship share a line, and Me's four vitals stand on one.
- Tests: `tests/test_page_status.py` (21, about 2 minutes, Edge). `EP1_CAPTURES=<folder>` writes the captures and
  `measured.jsonl`, `EP1_ONLY="ship P-off"` picks some (a start or an end of the name). Built and tested in headless Edge: not
  yet seen on the side monitor, and the light look was neither designed nor captured.

**The free space of the live views** (plan T1049 stage EP3, Dec 19; DECISIONS PG-35). A view model's `free` (`views._free`; `now`,
`travel`, `combat`, `mining`, `salvage`, `cargo`, `mission`) is drawn by `freeBlocks()` in `web/app.js`: one block a section
(`free-<key>`, class `blk--free`), after everything of the view's own, by the status pages' `sxPage` at step m. The block's data is
the shape, its values are written live.

- `freeFit()` runs in `fit()` before the general pass, which never sees these blocks (no `data-cut`). It shows them one at a time in
  their order and stops at the first that does not fit whole: the last goes first. **After it, either no free block is drawn or the
  view does not overflow, and no block of the view's own has moved or changed its height.** The overflow test alone is not enough: a
  pane that grows (`.act__main`, `.travel__body`), Now's timers and the controls at the foot would give way without overflowing, so the
  step also compares every own block's top and height, and the host's height (`overflows()` lets 1 px pass).
- **One exception (the lead's ruling, Dec 19):** `.empty`, the words that say there is nothing to show, gives up the height it
  stretches to in the user's frame; its words stay whole, at their size, in the middle of the room left, and go back to the pixel
  without `free`. The user chose the picture that shows these blocks between jobs. Now's other timers and notes keep the foot: the
  free blocks stand above them (one `:has` rule in `style.css`).
- No flicker: the decision is kept while the view's name, its region's size, its own blocks' data and the free nodes are the same (a
  live text that makes the view overflow decides it again); a block not drawn at the last decision must fit with 48 px to spare
  (`.is-back`, a class there for the measure only). Another view, or seat to foot, starts from none drawn. `handsSig()` leaves the free
  blocks out, so the controls block's held height does not depend on them.
- What draws nothing in the user's frame: a view its own blocks fill (Combat with a contract, Cargo with a haul, Mining at a place).
- Tests: `tests/test_page_free.py` (18, about 100 s, Edge). `EP3_CAPTURES=<an existing folder>` writes every state in the four frames, with
  and without `free`. `AsBefore` pins the markup of seven views on a payload without `free`: a stage that changes how one of those views
  is drawn makes them again (`EP3_PINS=<file>`). Built and tested in headless Edge: not yet seen on the side monitor.

**Now's place and law (stage B7).** Since stage B7 of plan T1009 (Dec 18; design T1012 D5) Now's place cell draws the game's own place while the model has
the key `where` (the SDK path, a fresh stream that names a place): "You are at", the name (a lead of two lines, as the
log's: 48 characters step down to 72 px in portrait, 60 px elsewhere, 44 px beside a countdown, and are never cut), the
system, and the law line (`.place__law`): the key "Law" and the jurisdiction on one line (neither without a name), the
armistice lamp (the band's `.lamp`, only when lit), and the CrimeStat with its icon and tone (`placeCs`: amber and the triangle
for "warn", red and the octagon for "bad"); nothing to say is no line. The functions are `whereBlock`, `lawLine` and
`placeCs`, above `vNow`; the block's data holds `where` as `game`, so a change redraws it. Who wins: a plan's next step (no
place cell), then the place of the `picks` block while the log names none (picked by hand, or the plan's), then the
stream's, then the log's, then "Place not known" with "Pick a place" (`else if (!d.loc && d.picks && !d.game)`: with no
place from the log and none picked, the stream's place stands there; the lead's ruling of Dec 18). On foot the law line is
the only place the two marks are drawn. The three texts the game sent are text nodes (`h`, `t`, `lead`), whole in their
titles. With no `where`, or a null one (no stream, a replay, a stale stream), the cell is
the page's of before, byte for byte.

The law line makes the top row 39 px taller (43 px in portrait with the terminal off); beside a countdown it adds nothing
but in that frame, and under 5 px with the longest texts in the narrow columns.

Tests: `tests/test_page_where.py` (19 tests, about 3.5 min, Edge; `B7_CAPTURES` and `B7_MEASURED`): `OwnIsTodays`
(SHA-256 of `.now__place` and `.now__top` and the row's box, taken on the page of `12d4c6c`, never changed), `States`,
`NoPlaceFromTheLog`, `PickKeepsItsBlock`, `TextIsPlainText`, `Frames` (the four frames at the design's regions, on foot and
seated, beside a countdown, and with the fullest Now).

### The daylight clock on the page (plan T1108, stage P)

`board.daylight` (`STATE.md`) says whether it is light where the user is, where they are heading and at their jobs: on Nyx I for the
strip's word and the panel, on every other body for the word alone (`panel` false). All in `web/app.js` under "the daylight clock";
the look is DECISIONS PG-39, the drawing the git-ignored `data/design/daylight/`. Every other place is the Daylight section's (next heading).

- **When.** `dayHear(b)` reads each message once, before the strip, into `dayNow`, a clean copy (a part of a wrong type is left out). Null
  without a block, with a `turn_min` that is no turn, and outside the game (`RO_OFF_RULES`, as the ship band): then no word, no
  panel, no room taken, and the page is the one without the key. A job on Nyx I held from Levski gives the panel
  and no word (plan R1).
- **The strip's word** (`dayWord`, `#s-day` in `.si__top`): on the label's line of the place cell, over the name, which does not move;
  only when the first row is where the user is heading or stands.
- **The panel** is a block `day` that `dayPut()` adds to the view's own (after `footHands`, before `freeBlocks`): Travel after `dest`; Now
  after the last of `top`, `health`, `here`, `mats`, `con`; Combat, Mission and Cargo before `ctl` or `hands`, else last. Travel and Now
  draw the rows as they come and three halls (`dayPick`: the first two not dark and the first dark one, in the service's order). A
  job's view with no `model.contract` draws them too (on foot they go for Vitals, the last first: `freeFit`'s `is-given`); with one it
  draws no halls: the large row is the row whose `contracts` holds `model.contract.id`, with that contract's title, then the
  other `job` rows; while a jump is under way, or no row holds the id, the rows as they come; with no row, no panel. A row is never
  known by its `place`: that is null for a spot with no name of its own ("Near Spinebreak Farm"), and two rows may have it so.
- **Time.** `dayLight(place, now, turn)` is pure: each change comes next at `now + ((ms - now) mod turn)`, a whole turn later at its very ms,
  and the first one says the state. So a page that slept, a clock that jumped and a lost service are right at the next tick.
  `dayGap()`: near a pole a place has sunrise and sunset alone (never fully dark) or light and dark alone (never fully light), and
  dusk turns to dawn there with no change to say. So the words ("Twilight, 24 min", with the change that comes), the mark (a half
  sun with no arrow) and the bar (a flat band, no slope) are one for both, in the panel, the strip, "Job site" and the section. The
  words are written each tick (`setText`: a changed length refits the view, as any live text), the bars and the half hours at a
  new minute or state only. No request comes of time.
- **Time rebuilds nothing.** The block's data holds only what stands still (names, towns, jobs, how many halls, the trust, `ask`); the
  rest is written live from `dayNow` and `dayShown`, the halls' names too, and no word changes a row's height (one line, an ellipsis,
  the whole text in the title).
- **What gives way** (`DAY_CUT`): the game's readings first (`freeFit`), the halls' rows 7.6 (their head with the last), the views' own lists
  at 7.5 to 7.3, the places after the large one 6.9 and "+N more", the panel 6.8; halls and places are `data-fresh`. Nothing at 6.7
  or under goes for the panel; the strip's word never goes. In the user's frame, with a time limit and three places, "+N more" comes at
  four objectives in Combat and Mission and at six in Cargo, and one objective later the whole panel goes. A reading that was not
  drawn needs 48 px to spare (`freeFit`): Travel opened with three places shows Flight alone, and Doors stays only when it was there.
- **The two buttons** (`dayAsk`): `POST /api/daylight` through `change()`; the page notes nothing itself, "Noted, 7:47 AM" comes with the next
  message. With the service gone (`body.is-offline`) they are hidden and their room stays. `refusal()` says a 503 whose `error` starts
  with "it could not be saved" in its own words (the other 503s are the log being caught up).
- **"All halls"** (`dayAll`; here, and in "Job site" always) picks the view "Daylight" and sets `ds.want`, so that its next opening is
  Nyx I with "Guild halls" chosen, wherever the user is; a refusal forgets it. Until Dec 25 it was a layer of its own over the view.
- **Tests:** `tests/test_page_daylight.py` (34, about 120 s, Edge), and the two of `Captures`, which run only with
  `DAYLIGHT_CAPTURES=<folder>`: the design's pictures by its names, the light look too, and `measured.jsonl` (45 s). On Dec 23
  every panel in them was within 1 px of the design's height in all four frames, with the same readings left on the page [seen].
  A click by the real pointer waits 0.8 s after a redraw (`MOVED_MS`), and a scene that is to show which readings *stay* is drawn
  without the block first. The page's clock is the test's (`go`), minutes ahead of the last message: so each `go` sends the page a keepalive first
  (`gone` holds it back). Without it a second tick in the same minute took the service for gone, and its banner hid the ship's band
  over the panel, 97 px, in 2 of 60 runs; the page itself was right. On `main` and live since the afternoon of Dec 23. One real dawn was compared with the clock that day, before the page was live:
  it said sunrise 12:23 PM at two sites, and the user saw daybreak there at almost 12:23 [told]. No sunset yet.

### The Daylight section (plan T1144, stage C)

The view "daylight", by hand only (`VIEW_LIST` and `plan.VIEWS`, after Travel; no rule shows it): pick one of 27 planets and moons and
see for each place on it light or dark, for how long, when it changes, the local time and the ground. In `web/app.js` under "the
Daylight section" (`ds*`), `.ds` in the sheet; the look is DECISIONS PG-44, the drawing the git-ignored `data/design/daylight-section/`
(its `list`; `halves` and `board` were not chosen).

- **Data.** `GET /api/catalog/daylight` (`dsModel`), fetched when the view is first drawn, then kept. The view's model
  (`daylight.view`, read by `vDaylight`) brings what moves: the body to open on, every body's clock (`shift_ms`, `trust`) and the
  user's own rows. Time asks for nothing.
- **One block that is never redrawn.** `vDaylight` gives `B("ds", "ds", null, dsBuild)`; a message and a second both go through its one
  live writer, `dsTick()`. Each part (`frame`, `picker`, `head`, `own`, `bar`) has a key of what stands still in it (`dsKeyed`)
  and is built again only when that differs; the lines are kept by `dsStill`. With another view shown nothing of it runs.
- **What is picked is page state** (`ds`): the body, Nyx I's chip, the ground, the local time, the search, an opened region, how many rows. No request,
  nothing saved, and no message changes it. The view opens on `start.body` when its `why` is not null, else on the last body
  picked on this page, else on Nyx I.
- **A place's light** is `dsLight()`: the four times of the body's day in the catalog and the clock's `shift_ms`, equal to `daylight.light` to
  the ms (the test holds 440 of them against it). The mark, the words, the bar and the hours are the panel's functions. `dsLocal`:
  the local time by the place's own sun, down to ten minutes. A search spans bodies with days of 109 to 386 minutes, so all its
  bars are three hours, and `dsSpread` repeats a change on a shorter day.
- **The order** (`dsRank`): in light first (dusk and dawn count): always light, then the ones that never get fully dark, then the most light
  left; always twilight closes them; then the dark ones, the first to get light first. Among the halls that is the
  service's own order (`daylight._order`). Worked out at a new minute, at a moved clock and at each choice, never while the pointer or
  the keyboard's focus is in the list (`dsHeld`): nothing slides away under a click. The texts go on.
- **Lines.** 30 a group, then "Show 30 more". The right column is 20 times the small type for every kind of line, so the bars and
  the minutes stand in one column and nothing in it is cut. Under the name: the ground with its drawing (trees filled,
  open ground in lines), the local time, then the quiet line, whose end is cut first: "scattered trees" (`t` 1: models that
  stand there) or "trees can grow" (`t` 2: a climate where trees live), "mixed ground" (`m`), the job's title, the town. A ground
  that is the whole body's is said once in the head ("Desert everywhere"), and one no place has reads "Ground ?" there.
- **The chips.** Nyx I's four (regions, guild halls, hostile sites, all); then the grounds, where the list has two or more. "No trees"
  keeps the places with a known ground that is neither Forest nor Savanna and has no `t`.
- **A local time wanted** (`ds.hour`, 0 to 23, or null: ask with `=== null`, for 0 is midnight; T1180, the drawing the git-ignored `data/design/daylight-time/`).
  `dsHours()` makes the control (`.dst`) and, while `ds.hours` is true, the 24 hours; both are in the key of the `bar`. `dsWhen()` is `daylight.at_local`'s sum
  and rule, held to the ms against it for every place of three bodies and all 24 hours (`STATE.md`, "When it is a wanted hour there"); an item's `when(now)`
  gives it, `dsSoon()` its words, `dsNear()` its place in the order, `dsOdd()` the mark after the figure where the hour promises another light, and
  `dayBar`'s last argument the frame. With no hour the line, the order and the bar are as they were. The chip, a search and another body keep it; the ground goes with the
  body, as before; `dsBuild` (the section opened anew) starts with none. Time changes a line's words in place and no node, and the order by the same rule as ever.
- **What gives way:** only the list scrolls. In a region under 900 px tall (the terminal shown) go the notes under the bodies, the sentence about
  the day and the own rows after the first ("+1 more"). From 1500 px of width the bodies and the own rows (four at most) stand
  left of the list, 880 px wide.
- **Cost** [seen, Dec 25, Edge headless on this PC, layout included]: a new order of Nyx I's 635 places with 60 lines drawn, once a minute, 31 ms (40
  at most); a second's tick with 60 lines, 0.7 ms (1.4 at most). A place's line is 66 px upright, a region's 71.
- **Tests:** `tests/test_page_section_daylight.py` (37, about 90 s, Edge, by class: `Opens`, `Light`, `Order`, `Picks`, `Hour`, `Words`, `States`, `Room`):
  an invented catalog of four bodies, the real places where it says so. `DAYSECTION_CAPTURES=<folder>` takes the design's scenes
  by their names (`DAYSECTION_ONLY="nyx halls"` some of them), the light look, `measured.jsonl` and the cost. Built and
  tested; not yet used in play.

### The guild jobs on the page (plan T1127, stage P)

`board.guild` and `GET /api/guild` (`STATE.md`) on the page: is the job's site worth it, what shoots there and since when, the plan of
the step; at a guild hall the jobs worth taking; the highlights of the whole strategy. All in `web/app.js` under "the guild jobs on
Nyx I"; the look is DECISIONS PG-40 (way B, one panel "Job site", the user's pick of Dec 23). The drawing is the git-ignored
`data/design/guild-jobs/`. The words are the message's; the page words only its labels, and what is not known reads "?".

- **When.** `gjHear(b)` reads each message into `gjNow`, a clean copy, null outside the game. `gjPut()` stands after `dayPut()` in
  `renderView`. In Combat, Mission and Cargo the job is the one whose `contract` is `model.contract.id`; its panel takes the daylight
  panel's place and Combat's records block is not drawn. With none in the block (a job elsewhere, or more than three guild jobs held)
  the daylight panel stays. Travel: a line a site of the first job, over the daylight panel. The hall's list: only while the strip's
  place is that hall, in those three views, Now and Contracts. The highlights: in the open in Contracts with nothing held and nothing
  carried over, where there is room (*What gives way*), else a layer (kind `guild`, `gjHome`) behind the "Guild jobs" button in the
  view's head, the panel's and the list's. They are fetched once a page, when first drawn (`gjEnsure`); a failure says why and offers "Try again".
- **The clock** (`gjClock`) is one line, as tall in every state, written by the page's own timer from `clock.in_ms`; `fire_s` comes in
  the block whether the clock runs or not. Amber with the seconds before it, red from it, the words alone past 60 s, "No turret here"
  where there is none, "may be shooting" where the turrets are not known. It is not in the block's data: no message or second
  rebuilds the panel. The light of every site is the block's own, turned by `dayNow.turn`.
- **The words** (T1142, DECISIONS PG-43; `GJ_WORD`): "By air", "By air, harder", "On the ground" for a site; "Leave" (`GJ_LEAVE`) for a job alone. A job with `words` has its own three
  (`gjWords`, T1256: Generator Strike's "Take it", "Take it, trees", "Give back"), wherever a site of it is rated. In the panel's large type yellow is the part before the comma with
  the part after it ("harder", "trees") beside it, and red stands on two lines (`gj__big--two`), as tall as one word. A group of names is one text with its reason after it (`gjGroups`, `gj__for`). The turret card whose `do` is the red word is drawn red.
- **A job on foot** (`on_foot`, T1256: Generator Strike) has no clock in its panel, whatever the log says: a man on foot is nothing to a turret, and whether
  they fire at the bike is not known, so nothing on the page says either.
- **The highlights' two blocks** are one drawing (`gjWay`): the way in, which goes as a whole and last (`way`), and the opening by air.
- **What gives way** (`GJ_CUT`): the readings; under a job's panel the hall's list (7.7 to 7.77, the last job first, "+ N more"); the plan's lines 7.2, the other sites 6.95, the panel 6.75. The rating, the rule and the clock go only with
  the panel. In Now and Contracts the list is what the view is for (6.6), and the place's record, its rocks, the daylight panel and the
  tracker's ended contracts go before it.
- **The highlights in Contracts** (the lead's ruling, Dec 23). **In play the tracker's rows come first:** held, ended and picked rows
  are as many as without the highlights, which stand in the open only where they fit whole beside all of that (`fresh`, 9.5). With no
  game running (`gjIdle`: the view's rule is "no_game", also on a view picked by hand), or with no row in the tracker, they come first,
  once they are read: the tracker gives way (7.9, its rows before it), then their own lines, and in a region too short for them they go
  too (7). The head always holds the "Guild jobs" button, hidden by the style sheet while the highlights are drawn. It makes the head no
  taller: it stands on the first line, its height taken back by its margins, and in a narrow region the kinds go on two small lines.
- **Vitals on foot** (`freeFit`): where it does not fit beside the panel, the contract card's record line and then the plan's lines
  (`data-give`), the last first, are hidden (`is-given`) until it does; where that does not help, they all stay. In the user's frame
  Vitals stays with one and two jobs, by the test; with three it goes when the first is a two-site job.
- **A target the server never made** (T1138, DECISIONS PG-41; a job's `missing`): `gjWord`, the first line under the head, in Travel's panel
  too; the view's own job first, another one's with the job's name. It never gives way. The service sends "leave" with the firm one, so the verdict
  and the rows need nothing of their own. The objective's words can name the wrong site: "Rashad Arrieta Located at Lulu's Lab" had its
  marker 231 km away, "Tyler Yamada Located at Battlefall Bunk" 7 km [seen, Dec 23, 2026]; the panel goes by the marker. Two faults of the panel in a
  job with several computers were mended with it: "Located at" ended the work at the site it announces, and a second "Use Computer to
  Get Intel" kept the first one's id and time, so the panel stood at the computer. **A generator job's generators** (T1186) come by the same
  key, the firm word only, 10 s after the arrival: the page has nothing of its own for them. Tests: `tests/test_killtargets.py` (the service, no browser), and
  `ATargetNeverMade` in `tests/test_page_guild.py`.
- **A site rated red** has the rule and the table's `drop` alone: the service sends that for the plan and no note, so the page knows
  nothing of it. The rule there is the step's `red` where it has one. **The first site** is the one the view's large line names, by the service too (`job_sites`), unless one is reached.
- **Tests:** `tests/test_page_guild.py` (54 and two of pictures, Edge, each class under 30 s): every scene's message is made by the real parser, state and
  board from invented lines, stage S's samples and the real table, with the three jobs that are done as they were flown but in the scenes "s-" and "x-" (T1256). `GUILD_CAPTURES=<folder>` writes the design's pictures by its names,
  the light look too. The design's state f (a site not known yet) has no message: the service leaves such a job out. **Not seen on the
  side monitor, nor in play.**

### The pages that stand alone (plan T1160, 2026-12-25)

Some sections are also a page of their own: one HTML file with everything in it, `docs/<name>/index.html`, which opens from
disk, from a web host and at this service's `/<name>`. Which ones there are, how one is made and how one is added:
[`../docs/AGENTS.md`](../docs/AGENTS.md). What it means for whoever edits this page:

- **The marks.** What stands between `// [alone: <part>]` and `// [alone: end]` in `web/app.js` (in `web/style.css` the same
  words in `/* */`) is also cut into those pages. The code there may use nothing from outside the marks but what
  `web/alone/host.js` gives; the build names each fault with its file and line. A rule for a section goes inside its marks too.
- **After a change inside the marks,** in `web/alone/`, in `tools/alone/`, in the default color or in a table a page shows, run
  `python tools/pages.py build` and commit `docs/`. `tools/test_pages.py` fails until then.
- **Where a page must do otherwise than this one,** `app.js` has a hook outside the marks (`const dsAlone = null;`), the cut code
  asks it (`dsAlone ? dsAlone.x() : ...`), and the page's own script gives it. This page draws what it drew.
- `web/alone/` holds the frame (`page.html`, `host.js`, `alone.css`), the front page (`front.html`), the worker for a day without
  a network (`sw.js`) and each section's own script and style. The service serves none of it, only the finished page.
- **Tests,** in a browser: `test_page_alone.py` goes over every page and the frame, `test_page_alone_<name>.py` holds a section's
  own, `alone_page.py` is their base class; `test_pages_route.py` is the service's side.

### Measured (the page, 2026-11-28) [seen]

By the page's builder: headless Edge (`--headless=new`, a profile of its own) showing the page of
a real instance that follows `samples/run_a.log` moved to now (a countdown and the clock ticking,
the stream connected), 60 s, the whole Edge process tree read from Windows' process table before
and after (`data/handoff/session4/views/measure_idle.py`), with the game running on the PC and
other agents at work:

| View | CPU | Private working set, whole tree | Budget |
| --- | --- | --- | --- |
| Now | 0.41 s = 0.63% of one core | 132 MB (9 processes; 302 MB private bytes) | 250 MB |
| Mining | 0.59 s = 0.93% of one core | 133 MB | 250 MB |

The page review's own run (one tab, 60 s, game running): Now 133 MB and 0.8 to 1.6% of a core;
the rig reference 137 MB and 0.07%. All of these were taken before the review's fix round. Headless is
not the app window: the window's figures (stage 4) are still to take. The page loads three files
and nothing else until the reference is opened.

**Learned in stage C1 (2026-11-29, headless Edge) [seen]:**

- `Element.append(null)` writes the text "null" (`h()` and `add()` skip it): the first captures'
  keys read "NULL ALL 431" and a bound action's chip "null". Append through `add()` when a child
  can be missing; `test_page_static.ActionsList.test_no_null_appended` looks.
- `offsetWidth` is the layout width rounded (31.08 px reads 31, 55.58 px reads 56), so the
  floor check `SMALL_TYPE` (drawn size = computed size x the box's drawn width over its
  `offsetWidth`) read a 19.5 px wide count as type drawn at 17.5 px. It now takes a gap of half a
  pixel or less as that rounding (`tests/test_page_browser.py`; the counts' `min-width: 1.5em`
  that worked around it is gone, review T064);
  `test_page_rig.ActionsInTheBrowser.test_the_floor_check_reads_half_a_pixel_as_rounding` holds it.
- A click right after a change through the service is dropped: `change()` holds every control
  (`aria-busy`) until the service's answer and `MOVED_MS` more, and the view's class changes with
  the stream's message, which can come first. A test waits for no `[aria-busy]`, then `SETTLE`,
  before such a click (`RigInTheBrowser.unbusy`; the same race was in the test on `1858d1f`).
- A drag that ends on the element it started on is a click; `getSelection()` is not collapsed at
  that click, which is how a row tells the two apart.
- Resource Timing listed no entry for the two 404 answers to `fetch("/rig/actions.json")`; the
  test counts the fetches with a wrapper put in with `Edge.new_page(url, before=(...))`.
- The first page's image is fetched after `window.scdash.rig()` answers, when its page is drawn,
  so a resource list read at once can lack it on a slow answer: `RigInTheBrowser.setUpClass`
  waits up to 10 s for the `/rig/grip_front.png` entry, then `SETTLE`, then reads (review T064, round 2).

### Measured (the dashboard without a game plan on the page, stages P4a to P5, 2026-12-06 and 12-07) [seen]

- **The regions** [seen, measured in the built page through a test instance with a played stream,
  2026-12-05]. The view region is the part of the page a view draws in: below the strip and the ship
  band, above the feed and the terminal band. Its size in the four frames (width x height, in px):

  | Frame | Bare | Bare + hand-pick bar | In a seat | In a seat + bar |
  | --- | --- | --- | --- | --- |
  | P-on (1080 x 1920, terminal band on) | 1080 x 1103 | 1080 x 1017 | 1080 x 1006 | 1080 x 920 |
  | P-off (1080 x 1920, band off) | 1080 x 1583 | 1080 x 1497 | 1080 x 1486 | 1080 x 1400 |
  | L-on (1920 x 1080, terminal column on) | 1140 x 891 | 1140 x 805 | 1140 x 838 | 1140 x 752 |
  | L-off (1920 x 1080, column off) | 1920 x 891 | 1920 x 805 | 1920 x 838 | 1920 x 752 |

  Now's feed is one line longer in landscape (`SHORT_FEED`), so Now's landscape regions are 27 px lower
  (in a seat 811, in a seat + bar 725, bare + bar 778); a layer opened over Now is measured in Now's
  regions. A screen is checked in the region it is met in (its governing region) and again in its
  tightest: Mining with picks, Travel, Salvage, Cargo, the ore table, the place chooser, Now and the desk
  panel over Now are met in a seat (tightest: in a seat + bar); Selling and Refinery bare (tightest: bare +
  bar); Refinery with no place known only bare + bar (it is reached by hand only); Idle bare. The tests
  hold these as `PICK_REGIONS`, `NOW_REGIONS`, `P5_GOVERN` and `P5_TIGHT` in `tests/test_page_browser.py`.
- **Which kinds of line each frame keeps** (measured by stage P4a's fix round 2, 2026-12-06). The
  design's table, cards in sight, the kinds every card keeps and the controls' step for one to six
  picks in the four frames, was the design's "Measured" table. With one plan target and the mockup's card values
  set on the page, the built page keeps exactly what the design's table says in all eight frames (four, each with
  and without the bar, in a seat); with the test scene's own data in four of eight, because its CRAFTS
  line wraps to two lines (46.8 px against the mockup's 23.4). With three picks it matches in P-on, L-on
  and L-off, and differs in P-off (eight controls at their own 21 px, the design's 18) and in the four
  frames with the bar, where the test scene, unlike the mockup, has a plan (its line over the cards
  holds the switch: 48 px against 27). The table P4a's first build measured on Dec 6 predates PG-13
  and PG-14 and no longer holds.
- **Table rows wholly in sight as it opens** (measured by stage P4b, 2026-12-06; in a seat / in a seat
  with the bar; the page, then the design):

  | Case | P-on | P-off | L-on | L-off |
  | --- | --- | --- | --- | --- |
  | In Mining's place, place from the log, nothing picked | 9/8, 9/8 | 14/13, 14/13 | 7/6, 7/6 | 11/9, 11/9 |
  | A layer over Now, two picked | 9/7, 8/7 | 15/14, 14/13 | 6/5, 5/4 | 10/8, 9/7 |
  | A layer over Now, six picked and a seventh refused | 8/7, 6/5 | 14/13, 11/10 | 5/4, 4/4 | 9/7, 6/5 |

  The first row matches the design exactly. The layer shows one to three rows more than the mockup
  because the real catalog's order puts fewer picked rows, which are taller (their LOWEST line), at
  the top than the mockup's invented data. The test asserts only a floor of three rows and prints the
  table.
- **Refinery's rows in the tightest landscape region** (1140 or 1920 x 805, measured by stage P5's fix
  round, 2026-12-07): with six two-line rows three stand and "+ 3 more" counts the rest; with eight
  one-line rows six stand under "+ 2 more". In portrait the fit keeps all six.
- **The whole suite after stage P5** (P5's worktree after its fix round; the browser guard's count 0
  before and after; whether the game ran was not recorded): `python dashboard/tests/run_parallel.py` "Ran 3603 tests
  in 1593.953s", OK (9 skipped, 1 expected failure) [seen 2026-12-07, measured by stage P5's fix
  round].

### Measured (the ship band, stage 6b-C, 2026-11-30, 9:48 to 9:53 AM, the game not running) [seen]

By the stage's builder (T032): headless Edge on the Now view of a real instance that follows
`samples/run_a.log` moved to now, with a played stream (`Scene(stream=True)`) cycling 14 messages
at 15 a second, so the service's one sample a turn finds a new speed every second and the page
redraws the band once a second (59 and 60 redraws counted in the two windows); then the same page
with the stream silent past its hold (no band, no balance). 60 s each, two runs each, the whole
Edge process tree read with psutil (user plus system CPU, private working set as its USS), another
builder's tests running beside it:

| Page | CPU | Private working set, whole tree (private bytes) | Budget |
| --- | --- | --- | --- |
| Now, the band changing once a second | 0.77 s = 1.28%, then 0.55 s = 0.91% of one core | 135 MB, 139 MB (344, 347 MB) | 250 MB |
| Now, no readings | 0.23 s = 0.39%, then 0.36 s = 0.60% | 140 MB, 140 MB (352, 351 MB) | 250 MB |

The difference is a message a second rather than the band: each message is drawn whole (the
strip, the alerts, the feed, the view's blocks compared as JSON, and the view's fit), and with a
stream whose speed changes that is one a second. The script is in T032's notes
(`.claude/scbot/notes/T032/`).

### Measured (the ship band, stage 6b-D, 2026-12-01, the game not running) [seen]

By T135's builder, headless Edge on the Now view of a real instance on `samples/run_a.log` with a
played stream, each cell's box read with `getBoundingClientRect`; `drawnScale()` is 1 in all four
shapes (the root's zoom read as 1 and no frame transformed). The final layout was measured at 1:25 PM
(after review T136's fixes), the same values in the dark and the light look, the terminal on and off:
all four gave the same figures. The room is 1,880 px at 1920 (the band's padding 20 a side) and
1,056 at 1080. At 1920 every cell is 8 px narrower than with the 24 px padding; the fuel cell is as
wide with QT's row under it as without; the key takes what its line leaves. "Ring" is the key with its words dropped (45 to 142 px), "none"
the key shrunk away (44 or less).

| Values | 1920 x 1080: lines, cells, key | 1080 x 1920: lines, key |
| --- | --- | --- |
| Typical, no VTOL (gear up, coupled, 186 m/s) | 1, 53 px; 1,629 px; words, cut, 251 px | 2, 97 px; words, cut |
| The same with QT 0.42 under H2 | the same (nothing moved) | the same |
| VTOL In, gear up, coupled, 1,236 m/s, 96 / 96 | 1; 1,767; ring, 113 | 2; ring, 106 |
| VTOL Out, gear down, 12 m/s (landing) | 1; 1,787; ring, 93 | 2; ring, 106 |
| The same with Lights and LAMP on | 1; 1,770; ring, 110 | 2; ring, 123 |
| VTOL In, gear moving, 88 m/s | 1; 1,793; ring, 87 | 2; ring, 106 |
| Gear and VTOL moving, coupled, 187 m/s | 1; 1,849; none, 31 | 2; ring, 106 |
| The same at 1,236 m/s | 1; 1,863; none, 17 | 2; ring, 106 |
| VTOL Out, gear down, decoupled, 12 m/s | 1; 1,838; none, 42 | 2; ring, 106 |
| VTOL In, gear moving, decoupled, 88 m/s | 1; 1,843; none, 37 | 2; ring, 106 |
| The longest (decoupled, gear and VTOL moving, 1,888 m/s, 188 / 188), QT or not | 2, 105 px; 1,807 then Noise (137) with the key, words | **3, 145 px** (1,887 m/s: 2, 97 px, the first line 1,055 of 1,056) |

Before review T136's fixes (24 px padding, the key's base 44) the four VTOL states from "VTOL In,
1,236 m/s" to "gear and VTOL moving" took a second line holding the key alone at 1920 (T136's
`probe_lines.json`), and the key at 1080 in the longest state read a lone "N". Before stage 6b-D the
longest values took one line at 1920 (1,754 px of 1,888). With QT as a cell beside H2 (226 px; the
first build, replaced the same day) typical values with QT took two lines at 1920. The first cell's
words start at `--pad` (40 px at 1920, 36 in portrait) and the key's words end there. The captures
(both looks, both shapes, the terminal on and off) are in `data/design/band/6b-d/` (`index.html`
lists them with the band's height); the scripts are in T135's notes (`.claude/scbot/notes/T135/`).

### Measured (the ship band, stage M3, 2026-12-02, the game not running) [seen]

**As built, with M3's rework (design AB), 6:05 to 6:25 PM**, by the rework's builder, as 6b-D was
measured (headless Edge, `samples/run_a.log`, a played stream, each cell's box read with
`getBoundingClientRect`), in 6b-D's states, with each of the MODE cell's 16 words written into the
messages through the tests' EDIT hook (a test instance has no rig): the dash, SCM, NAV, GUN, MSL, SCN,
SCM/GUN, SCM/MSL, SCM/SCN, NAV/GUN, NAV/MSL, NAV/SCN, MINING, FRACTURE, EXTRACT, SALVAGE. 1,536 probes,
both looks, the terminal on and off: the looks and the terminal changed nothing, no cell was cut, the
first cell's words start at `--pad` (36 px in portrait, 40 at 1920) and the key's end there, and the
key never took a line of its own. "Room" is the least room left on a full line over all 16 words.
Portrait first:

| Values | 6b-D's (1080 / 1920) | 1080 x 1920: lines; room; key | 1920 x 1080: lines; room; key |
| --- | --- | --- | --- |
| A ship without VTOL, gear up, coupled, 186 m/s, QT or not | 2 / 1 | 2; 127 px; words | 1; 241 px; words |
| VTOL In, gear up, coupled, 1,236 m/s, 96 / 96 | 2 / 1 | 2; 114 px; words | 1; 222 px; words |
| VTOL Out, gear down, coupled, 12 m/s (landing) | 2 / 1 | 2; 109 px; words | 1; 217 px; words |
| The same, Lights and LAMP on | 2 / 1 | 2; 118 px; words | 1; 234 px; words |
| VTOL In, gear moving, coupled, 88 m/s | 2 / 1 | 2; 88 px; words | 1; 196 px; words |
| Gear and VTOL moving, coupled, 187 m/s | 2 / 1 | 2; 83 px; words | 1; 190 px; words |
| The same at 1,237 m/s | 2 / 1 | 2; 69 px; words | 1; 177 px; words |
| VTOL Out, gear down, decoupled, 16 m/s | 2 / 1 | 2; 68 px; words | 1; 176 px; words |
| VTOL In, gear moving, decoupled, 89 m/s | 2 / 1 | 2; 48 px; words | 1; 156 px; words |
| The longest (decoupled, gear and VTOL moving, 1,888 m/s, 188 / 188), QT or not | 3 / 2 | **2**; 16 px; words | **1**; 106 px; ring |

The first cell is 200 px at 1920 when coupled (SCM/SCN 201, SCM/MSL and SCM/GUN 202, FRACTURE 210)
and 251 when decoupled, whatever the word; 8 px more at 1080. Beyond the states above, with wide
digits in coupled states (gear and VTOL moving at 1,888 m/s with 96 / 96 and with 188 / 188; VTOL In
at 1,888 m/s, 188 / 188, Lights and LAMP on; no VTOL, gear moving, decoupled, 1,888 m/s, 188 / 188;
128 probes, the dark look, the terminal on): 1 line at 1920 and 2 at 1080 for every word, with 116 px
or more of room at 1920 and 26 or more at 1080. These are the figures T177 measured on its AB mockup
(the design's "Measured"), to the pixel. Review T187 (2026-12-02, evening) then found "4"
this face's widest digit (10.72 px against 10.43 for "8"): the longest with QT keeps 15 px at 1080
at 1,444 m/s (16 at 1,888), and the coupled states' least room in portrait is 66 px with H2 under 100 % (gear and VTOL
moving, 1,444 m/s, FRACTURE; 56.1 px with H2 at 100 %: T202); every count held, at 1,111, 1,236, 1,444 and 1,888 m/s, with counts
of 444, in both forced layouts and at 4K. The captures (both looks, both shapes, the
terminal on and off, portrait first, beside the mockup's) and the scripts are in the rework's notes,
`.claude/scbot/notes/T173/rework/` (`captures/index.html`, `measure-rework.json` and `.md`).

**As first built (3:42 to 3:54 PM, by T173's builder; 960 probes over ten words):** the MODE cell a
cell of its own, 116 px with the dash at 1920 to 195 with FRACTURE, 8 px more at 1080. A ship without
VTOL kept 6b-D's 1 / 2 and the longest values their 2 / 3, but every VTOL state took a second line at
1920 (Noise alone, 128 px, with the key) for every word, the dash included, and at 1080 most of them a
third: the user chose to redesign it to fit (above). T173's notes keep that measurement and its
captures (`.claude/scbot/notes/T173/`, `measure-after.json`, `captures/index.html`).

### Measured (the band's figures tabular, T202, 2026-12-02, the game not running) [seen]

Its rows are at H2 99 % unless they say 100 % (the longest rows are at 100 %). By T202's Worker, 9:03 to 9:38 PM, as M3's band was measured (headless Edge, `samples/run_a.log`, a
played stream, the 16 MODE words written in through EDIT, each cell's box read with
`getBoundingClientRect`), on two frozen copies side by side: 44208af as it was (proportional figures,
H2 and QT already tabular) and 44208af with the change. 21 states (M3's, and the wide-digit states of
T173's rework and of review T187), each with the 16 words, both looks, the terminal on and off: 2,688
probes a side. On both sides every state took 2 lines at 1080 and 1 at 1920, no cell or text was cut,
the key never took a line of its own and showed its words only at 87 px or more, the first cell's
words started at `--pad` and the key's ended there, and the looks and the terminal changed nothing;
after the change every figure shown read `tabular-nums`. "Room" is the least room left on a full line
(the first at 1080, the one at 1920) over the 16 words, proportional, then tabular. Portrait first:

| Values | 1080 x 1920: lines; room | 1920 x 1080: lines; room; key |
| --- | --- | --- |
| A ship without VTOL, gear up, coupled, 186 m/s, QT or not | 2; 128.0, 124.6 px | 1; 241.4, 239.3 px; words |
| VTOL In, gear up, coupled, 1,236 m/s, 96 / 96 | 2; 114.3, 110.2 | 1; 222.1, 215.0; words |
| VTOL Out, gear down, coupled, 12 m/s (landing) | 2; 109.2, 105.5 | 1; 217.0, 210.3; words |
| The same, Lights and LAMP on | 2; 117.6, 114.0 | 1; 233.9, 227.3; words |
| VTOL In, gear moving, coupled, 88 m/s | 2; 88.3, 89.1 | 1; 196.0, 193.9; words |
| Gear and VTOL moving, coupled, 187 m/s | 2; 82.7, 79.1 | 1; 190.5, 183.9; words |
| The same at 1,237 m/s | 2; 69.0, 64.8 | 1; 176.8, 169.5; words |
| The same at 1,888 m/s, 96 / 96 | 2; 66.9, 64.8 | 1; 174.7, 169.5; words |
| The same at 1,887 m/s, 188 / 188 | 2; 67.9, 64.8 | 1; 157.8, 149.5; words |
| The same at 1,444 m/s, 444 / 444, H2 at 100% | 2; 56.1, 54.8 | 1; 136.5, 139.5; ring or words |
| VTOL Out, gear down, decoupled, 16 m/s | 2; 68.1, 64.2 | 1; 175.9, 169.0; words |
| VTOL In, gear moving, decoupled, 89 m/s | 2; 47.7, 47.8 | 1; 155.5, 152.6; words |
| VTOL In, gear up, coupled, Lights and LAMP on, 1,886 m/s, 188 / 188 | 2; 121.6, 118.7 | 1; 220.1, 211.9; words |
| The same at 1,444 m/s, 444 / 444, H2 at 100% | 2; 110.0, 108.7 | 1; 198.9, 201.9; words |
| No VTOL, gear moving, decoupled, 1,885 m/s, 188 / 188 | 2; 25.8, 23.4 | 1; 115.8, 108.2; ring |
| The same at 1,444 m/s, 444 / 444 | 2; 24.8, 23.4 | 1; 105.2, 108.2; ring |
| The longest (decoupled, gear and VTOL moving, 1,888 m/s, 188 / 188), QT or not | 2; 15.6, 13.4 | 1; 105.6, 98.2; ring |
| The longest at 1,444 m/s, 444 / 444, QT or not | 2; 14.8, 13.4 | 1; 95.2, 98.2; ring |

Tabular figures cost the longest state 2.2 px of its room in portrait (1.4 at 1,444 m/s) and 7.4 px
at 1920; with them 1,444 and 1,888 m/s are as wide as each other, as are any two speeds or counts of
one length. The least room in portrait is now 13.4 px (the longest) and, in a coupled state, 54.8 px
(gear and VTOL moving with H2 at 100%, FRACTURE).

**The reason, measured** (T202's shift probe: an everyday state and the longest, both shapes, the dark
look, the terminal on): proportional, the cells after Speed moved up to 10.08 px between 1,000 and
1,111 m/s and 7.25 px between 100 and 111, and the cells after Decoy up to 14.50 px (the key, counts
100 to 111); tabular, 0.00 px in every step within one length. A change of length still moves them:
999 to 1,000 m/s by 14.36 px tabular (11.58 proportional). The scripts, the JSON and the two tables
(`matrix.md`, `shift.md`) are in T202's notes (`.claude/scbot/notes/T202/`).

### Measured (the band with no key while fresh, T221, 2026-12-03, 1:10 to 1:40 PM, the game not running) [seen]

`test_the_band_s_lines_at_1920_and_1080_nothing_cut` over its 11 pinned states, each with MODE's dash
and with FRACTURE, each stale and fresh, in the four shapes (1920x1080 and 1080x1920, the terminal on
and off): 1 line at 1920 and 2 at 1080 in every case, nothing cut, the first cell's words at `--pad`.
Fresh, no key is drawn and the band's line ends at its last cell; stale, the key never took a line
of its own, and it showed its words or the triangle alone: in no pinned state was it 44 px or less,
so "nothing" was not reached (before T202's tabular figures and M3's rework some VTOL states left it
17 to 42 px, the table above). The key had a base of 0 and never forced a line, so taking it out of
the fresh band could only leave the counts as they were. Captured (the band over Mining and Salvage,
the stale band, the rig reference, Combat, Cargo and Idle, at 1080x1920 off and 1920x1080 on) in
T221's notes (`.claude/scbot/notes/agent-a701e460b1b9dab2d/captures/`, git-ignored): the band 97 px
in portrait, 53 at 1920.

### Replayed with the page open (2026-11-28) [seen]

By the page's builder: `scdash.py replay` with headless Edge on its page, the views read from the
page's own DOM in order (`views/replay_page.py`):

| Log | The views the page drew |
| --- | --- |
| logbackups, 5:20 PM of 2026-11-27, `--plan dashboard/plan.example.json`, 20x | preflight, now, mining, travel, mining, idle (the example plan's legs are elsewhere: no Refinery) |
| `samples/run_a.log` with a plan written for it (`views/run_a_plan.json`), 30x | preflight, now, selling, travel, mining, travel, refinery, travel, cargo, idle |
| `samples/built_bounty.log` [built] | preflight, now, combat (the red "Attacked" alert), idle |
| `samples/built_hauling.log` [built] | preflight, now, cargo, travel, cargo, idle |
| `samples/built_onfoot.log` [built] | preflight, now, combat (on foot), idle |
| `samples/built_unknown.log` [built] | preflight, now, mission, idle |
| `samples/preflight_fail.log` | preflight (the red screen), idle |

### Open points (2026-11-28, brought up to date 2026-12-01)

Settled on 2026-12-01 by T142 and taken out: a view picked by hand cutting objectives without a
word (every list the fit cuts says how many now, "The fit" above); the five review mutations not
run again (each is caught by a test of its own now: `no-feed` and `no-plan-note` by
`NoLogInTheBrowser.test_the_feed_and_the_plan_notice_are_drawn`, `no-reconnect` by
`StaysAliveInTheBrowser.test_a_stream_refused_with_an_http_error_is_tried_again_after_5_s`,
`rig-mark-dropped` by `RigInTheBrowser.test_each_row_carries_the_mark_of_the_job_it_shows`,
`rig-fetch-on-load` by the fetch count in `test_fetched_only_when_opened_and_opens_on_the_live_mode`:
Resource Timing lists no entry for a fetch whose body is never read, so the fetches are counted by a
wrapper put in before the page's script); the payload's fields the page did not draw
([`STATE.md`](STATE.md) now says for each whether and where it is drawn; `service.log_found` is
drawn in the feed's empty line).

Settled on 2026-12-02 and taken out: a hung main loop whose web server still runs looking live
(T141's change is on `main`, `bb4caad`: "Liveness follows the main loop", in "Stage 2"). The
points still open, this section's among them, are in "What is still open" at the top of this file
(since 2026-12-02).

## Stage 4: the window (`open`, `shortcut`, the window with the game), 2026-11-28

The window half of stage 4: `open` and
`shortcut`, and since T007 the service opening the window when the game starts and closing the
one it opened itself after the game exits. The logon task
(`install`, `uninstall`) is not part of it.

**One way to open the window** (`window.open_window`). `open` and the service both call it, so
the two cannot disagree about whether a window is open.

1. **One opener at a time** for a profile folder: a named mutex,
   `Local\scdash-open-<sha256 of the folder>` (`window.OpenerLock`, as `InstanceLock` does it),
   taken before the decision. It is held until the started browser's lock file has appeared, or
   `LOCKFILE_WAIT` (5 s) has passed, or the started process has ended (nothing more can come from
   it: a step past T007's brief, with the same outcomes, sooner). A second opener waits for it as
   long as the first can hold it (`opener_wait`: the reconnect wait, 5 s, and 5 s more), then
   decides afresh; still held after that, it opens nothing ("busy"). Nothing that waits for the
   user happens while the lock is held. Before T007, two `open` at the same moment started the
   browser twice (T019 probe F).
2. **The decision.** The profile is in use when Chromium's `lockfile` is in it and its
   modification time is not before the last Windows start (`winutil.boot_time()`: the creation
   time of the `System` process, id 4, in the process table; an absolute time, where a tick count
   may or may not include sleep). A lock file a power cut or a hard reset leaves behind no longer
   reads as "already open" for good (probe G; delete-on-close is not carried out then [ref:
   Windows; not produced here]).
   - In use and a page connected: already open, nothing started.
   - In use and no page: it waits `reconnect_wait(retry_ms)` = `retry_ms` / 1000 + 5 s (`app.js`'s
     own retry) + 1 s, 9 s at the default, whatever the service's age, and stops waiting when the
     page comes or the lock file goes. Then already open, or it opens (a launch then goes to the
     running browser, whose placement switches are dropped). **[seen 2026-11-30, T008: the
     handed-over process ends in 0.1 s with exit code 0, and the new window opens where the running
     browser's own start-up line puts windows: at a `--main` browser's rectangle, not full screen;
     full screen on the main screen for a browser started with the line from before T008; full
     screen on the side, the page 1080x1919 (a pixel short), for one started with T008's line.]**
     `open_window` then says `handed` (the profile in use, the started process ended with exit
     code 0, no fresh lock file of its own: T099), and `open` gives `HANDED_TEXT` (printed, or without a console an
     information box, as "already open"; the log line either way) instead of where the window went: the
     running browser placed it itself, and to move it, close the dashboard window and open it
     again (the lead's decision, 2026-11-30: no refusal, the window not moved). A started browser
     that had ended by the end of the wait (`LOCKFILE_WAIT`, 5 s) with another code is not handed:
     `open` gives `ENDED_TEXT` (no window may have opened; "within 5 s of being started", and no
     backticks, since the box shows them as plain characters: T141) the same way. The log line is written before the box, which waits (T099). Before, the wait happened only while
     the service was younger than 8 s, so an `open` while the first window was still loading
     started a second one at once (probe E).
   - Not in use: it opens. A connected page is a tab elsewhere: said, with the `max_pages` warning.
3. **The seed** (T647, Dec 11; [`DECISIONS.md`](DECISIONS.md) WN-10). Just before the launch, after
   the placement and the batch-file check and before the ticket, the profile is read again: a
   profile folder not in use then is seeded against Chromium's Windows sign-in check
   (`window.seed_for_launch`: `tools/headless.py`'s `seed_profile`, then `seed_ok` reads it back,
   the same two calls as the test browsers and SC Guide's window, T632). A Chromium browser
   whose profile's `Local State` holds no answer newer than the Windows password tries one sign-in
   with an empty password (T345): the window's own profile held only Edge's answer from the day it
   was made, so a Windows password change, or a new folder, would have cost one counted failed
   sign-in. A seed that does not hold (a `Local State` that is not a JSON object, a folder that
   cannot be made or written, the helper not loadable, the two keys not reading back) ends with
   "refused" and `window.SEED_REFUSED`, which names the profile and the reason: nothing is started,
   and no ticket is made. `open` prints it and exits 1 (an error box under pythonw); the service
   logs "the window was not opened (refused): ..." and shows it in `status`. Not seeded: a profile
   in use (its browser keeps `Local State` and rewrites it; the launch is handed to it). Under the
   tests' fence (`FENCE_ENV`) a browser is never started on the user's real default profile folder,
   however it is spelled (`window.launch_fenced`, T649, review T648 F1): `open_window` ends with
   "refused" and `window.FENCE_REFUSED` before anything else, in use or not (no lock, no seed, no
   ticket, no launch); a real folder that cannot be worked out is refused too. The real folder is
   `real_default_profiles()`, the start environment's and Windows' known folder's, less one case:
   the start environment's when it lies inside the temporary folder and is not the known folder's,
   which is a process a test started with LOCALAPPDATA moved there (test_open's `scdash.py open`).
   Every other folder, a test's moved default included, is seeded and launched as without the
   fence. The helper is loaded by its file, `<repo>/tools/headless.py`
   (`window.headless_module`): the `headless` already imported when it is that file, else loaded
   under that name; the dashboard's package puts nothing on the import path for it.
   **What it writes into the real profile** (`%LOCALAPPDATA%\scdash\browser`): in `Local State`,
   `password_manager.os_password_blank` false and `password_manager.os_password_last_changed`
   "15746918400000000" (2100-01-01, a JSON string), every other key kept in its order; and an empty
   `First Run` when there is none (the real profile had none). Nothing under `Default` (the
   window's place, the page's theme and settings), no other file. The file is written whole through
   a temporary file, so Edge's own number form (`1.797027025065656367e+12`) comes back in
   Python's (`1797027025065.6562`), the same double **[seen 2026-12-11, on a copy of the real `Local State`
   in the crew's scratch: one value changed, `os_password_last_changed`, from the date Edge had
   stored there to the seed's; 283 values and the key order otherwise equal]**. While Edge runs it writes
   its own answer back over the seed, so every launch seeds again.
4. **The launch** (`window.launch`), then the wait of step 1. The window is the started process's
   own (`owned`) only if a fresh lock file (modified at most `FRESH_SLACK`, 1 s, before the
   process's creation time) appeared while that process was still running, and the lock file had
   not been there before the launch. A launch handed to a browser already running from the
   profile ends within seconds and is never the service's to close.
   Since stage 4b-C a launch can carry the terminal's one-time ticket: `open_window(ticket=)` calls
   the function under the opener lock, after the placement and the batch-file check, only when a
   launch follows, and starts `<url>#t=<ticket>`; `res["cmd"]` stays the command line without the
   fragment, `res["ticket"]` says whether the command line started carried one, and no line it says
   names the ticket. A function that raises (or gives something that is not a ticket) starts the
   window without one, with one line naming the fault's kind.

**`open`** (`cmd_open`, which wraps `_open` in the net below):

1. **The browser** (`find_browser`), so nothing is started when there is nothing to show it in:
   `--browser`, else the `window.browser` setting, else Edge, then Chrome (App Paths, HKCU then
   HKLM; their install folders; PATH). On this PC App Paths gives
   `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` [seen]. A named browser that is
   missing is an error, not a reason to use another.
   - Only something with a folder in it (absolute, or with a `\` or `/`) is a path, and it must
     be a file. A bare name is only ever a name: App Paths, then the absolute folders of PATH
     (`window.on_path`), never the current folder, which is the repo root from the shortcut. On
     Windows `.exe` is added to a bare name without a suffix. Before, `--browser msedge.exe` in a
     folder holding a file of that name took that file, and `shutil.which` looks in the current
     folder first and takes `.bat` and `.cmd` through PATHEXT (probe H). The crew's shell sets
     `NoDefaultCurrentDirectoryInExePath`, which hides the second: the test unsets it.
   - A drive with no folder after it (`C:name.exe`) is not found: Windows reads it in the current
     folder on that drive, and until T041 it was found there (T037 probe P3). A relative path
     with a folder in it (`.\name.exe`) is a path, taken against the current folder, as T007's
     brief has it.
   - A value the lookups cannot take (a NUL character, for one) is "not found", not a crash.
2. **The profile** (`profile_dir`): refused, with a message naming `window.profile`, when the
   value is not a full path, lies inside the repo or inside the game's `LIVE` folder (compared
   after `resolve()`, so `..` and a junction count, and in Windows' letter case), or is a
   browser's own everyday profile: `User Data` under `Microsoft\Edge*`, `Google\Chrome*`,
   `BraveSoftware\Brave-Browser*`, `Vivaldi` or `Chromium` (`window.EVERYDAY_PROFILES`), any
   `User Data` folder that holds `Local State` (the file every Chromium browser keeps there), or
   a folder inside one. A `\\?\` or `\\.\` prefix is taken off first (`window._plain`): with it,
   `resolve()` kept the prefix and `\\?\<repo>\browser` was accepted, and so were Brave's,
   Vivaldi's and Chromium's own profiles (T037 finding 8). Before T007, nothing checked it, and
   `"profile": "browser"` from the shortcut was `<repo>\browser` (probe H). The default is
   checked too.
3. **The service:** `_ensure_running()`, the code `start` uses (it clears a stop marker too).
   Nothing is opened unless the instance is healthy (probes A, B and C held). With a console, a
   failed start prints its reason once: `_Out.fail(detail=)` puts the reason in the log and the
   box, and does not print it again.
4. **The opener** above, at the running instance's own port (not the settings'), with the
   displays read from Windows (`window.placement()`) and, since T059, the page's Layout setting
   (`page.orientation`) read from that instance's `/api/status` (`scdash.layout_of`): the live
   value, the one the new page is drawn with, not `config.json` (which can be a moment ahead of
   the service, or name a layout an instance from before the setting does not draw). Anything it
   cannot read (no status, no `page` block, a word not in `config.ORIENTATIONS`) is "auto", with
   no error and no line. The same `/api/status` read gives the window key (stage 4b-C). Since
   T059 that one read comes before the displays are read (still one read, the same timeout), and
   an answer that is not a JSON object counts as no status: the window opens without a ticket.
   Before T059 such an answer ended in the net (exit 1, an error box). Both accepted by the review
   T124 (F4).

- **A batch file as the browser** (`batch_problem`, checked in the opener and in `launch`
  itself): refused, with a plain message, when any argument holds one of `& | < > ^ %` or `"`.
  cmd.exe parses a batch file's arguments again, and an `&` in the profile path ran a second
  command (probe I). The tests' `.cmd` stand-in has none of them in its arguments.
- **The net:** an unexpected exception anywhere in `open` is caught. Its kind goes in an error box
  (with a console: printed, and the traceback on stderr) and its traceback in `data/service.log`,
  never through a link. Before, under `pythonw` from the shortcut, `"browser": "a\u0000b"` ended
  with exit 1 and nothing shown or logged.
- **The boxes:** a problem has the error icon; "already open" is information
  (`MB_ICONINFORMATION`, 0x40), not a warning. `MB_SETFOREGROUND`: the user started the command.
- Exits: 0 opened or already open; 1 a refusal, a failure or the net; the service's code when it
  did not start (2 for a port taken). One `INFO open: started ...` line goes to
  `data/service.log`.

**The exact command line** (Edge on this PC, one display at 3840x2160 and 100 %, taskbar 48 px):

```
msedge.exe --user-data-dir=%LOCALAPPDATA%\scdash\browser --app=http://127.0.0.1:47826/
           --window-position=952,496 --window-size=1936,1119 --no-first-run
           --no-default-browser-check --disable-background-networking
           --disable-component-update --disable-sync
```

(the profile path is passed expanded). With `--portrait`: `--window-position=1372,76
--window-size=1096,1959`. With a second display: `--window-position=<x>,<y> --window-size=<w>,<h>
--start-fullscreen`, the display inset by `INSIDE_MARGIN` (`side_rect`; on this PC, the side
monitor left of the main screen in portrait: `--window-position=-980,340 --window-size=880,1720`)
**[seen 2026-11-30, T008]**. Never `--kiosk`.

**With the Layout setting forced (T059)**, computed on this PC with `winutil.monitors()` read-only
(2026-11-30, about 7 PM: main screen 3840x2160 at 100 %, work area 3840x2112; the side monitor at
-1080,551, 1080x1920, so the window without `--main` goes there), not launched:

| `open` | Follow the window | Landscape | Portrait |
| --- | --- | --- | --- |
| `--main` | `--window-position=952,496 --window-size=1936,1119` | the same | `--window-position=1372,76 --window-size=1096,1959` |
| `--main --landscape` | the same as Follow the window | the same | 952,496 / 1936,1119, and the note (56 %) |
| `--main --portrait` | 1372,76 / 1096,1959 | 1372,76 / 1096,1959, and the note (56 %) | the same |
| no flag | `--window-position=-980,651 --window-size=880,1720 --start-fullscreen` | the same | the same |

- **One display:** the window is the page's size plus `window.FRAME` = (16, 39), centered in the
  primary's work area, in the browser's scaled units (physical / scale). When the work area is
  smaller, the window is capped to it and the output says so. `FRAME` is exact for Edge on this PC
  **[seen 2026-11-30, T008: `--main` gave a 1936x1119 window and a 1920x1080 page, `--main
  --portrait` 1096x1959 and 1080x1920, and a 1905x2092 window a 1889x2053 page; Windows 11 build
  26300, 100 %]**.
- **Its shape (T059, the user's "yes" to the settings design's question 4, 2026-11-29):** `--portrait`
  (1080x1920) or `--landscape` (1920x1080, new; the two are refused together) shapes it whatever
  the setting says; without a flag, a forced Layout setting (Landscape or Portrait) does, so the
  forced page fills its window at full size; with "Follow the window" it is 1920x1080, as before.
  A forced Landscape is today's `--main` window, a forced Portrait today's `--portrait` one. With
  the setting at "auto" (or anything `open` cannot read) every command line is the one from
  before T059, byte for byte: `test_open.LayoutSetting` holds the sha256 of 8,000 lines (2,000
  made-up arrangements of none to three displays, each with and without `--portrait` and
  `--main`) made with the code before the change (`.claude/scbot/notes/T059/golden.py`).
- **The note** (`window.layout_note`, added to `describe()`): when the page will be drawn smaller
  than its window, because the forced layout is not the shape of the page it gets
  (`place["smaller"]`, `window.drawn_at`: the page's own rule, portrait when the height is at
  least the width, so the exact square is portrait as in `web/style.css`'s fit, and its
  percentage, `min(W / frame width, H / frame height)` rounded half up as `Math.round` does; the
  page's 1.5 zoom is left out, no window `open` makes being that large, and at an exact half the
  page's own figure may differ by one, not compared in a browser), it says "The Layout setting is
  Portrait, so the page is drawn smaller in this landscape window: about 56 % of full size."
  - **"Without --landscape the window would be portrait."** is added only when the flag did it:
    the flag is against the setting (`place["against"]`) and the window without it would hold
    the page at full size (`place["fits_without"]`). Before the review T124 (F1) it came with any
    flag, and on a 1920x1080 screen Portrait plus `--landscape` named a portrait window that would
    in fact be 1096x1032, landscape, and as small.
  - **A box** under pythonw (`needs_telling(res, place)`, the log line first, as for the
    handed-over line) only when a flag shaped the window against the setting and the page is drawn
    smaller: the case the design names. Since T124 (F3) the note without a flag, on a screen with
    no room for the forced shape (Portrait on a 1080p screen: a 1096x1032 window, the page
    1080x993, about 52 %), is printed with a console and logged, never boxed: the page shows its
    own note, and a box at every start from the shortcut would be in the way.
  - When the setting alone chose the shape, the printed line ends "The window is portrait because
    the Layout setting is Portrait." (no box). A launch handed to a running browser, or one that
    ended at once, says only that.
- **A second display:** a non-primary display of 1920x1080 or 1080x1920 if there is one, else the
  first (for `open`; the service's "side" takes only the first kind, see below). The window has to
  lie wholly on the display, not only start inside it: Edge takes `--window-position` as the
  window's top-left, gives a window without `--window-size` the size it would have on the main
  screen, and full screen fills the display the window overlaps most **[seen 2026-11-30, T008: the
  line before T008 (the side display's center, no size) gave a 1905x2092 window, 1365x960 px of it
  on the main screen and 540x960 on the side, and full screen went to the main screen, from a fresh
  profile and from one remembering the real profile's placement]**. So `side_rect()` gives the
  overlap of both readings (the scaled one estimated by placing the display against the primary's
  edge at its own scale), or the scaled one alone when they do not overlap, inset by
  `INSIDE_MARGIN`, as position and size; it is also the window's size after F11. With it the window
  went full screen on the side display and the page got 1080x1920, from a fresh profile and from
  profiles remembering a window on the main screen (normal or maximized) or the real profile's
  placement **[seen 2026-11-30, T008]**. Whether Chromium reads the switches in physical or scaled
  pixels is still open: both displays were at 100 %, where the two readings
  agree. `--main` keeps a window on the main screen. `inside_point()`, the point it used before,
  was removed (T098). The Layout setting changes nothing here (T059): the window is the display,
  full screen, the setting only picks the page's layout, and "Follow the window" is the one that
  fits it; `--portrait` or `--landscape` prints that it is for the main screen.
- **Priority:** the browser is started below normal priority, out of the caller's job (falling
  back without breakaway when a job refuses it), with `CREATE_NO_WINDOW`, working folder the home
  folder, and not waited for. Below normal is the browser's own process only: Chromium sets the
  priority of the processes it starts itself **[seen 2026-11-28 (T019), headless Edge started
  with `launch()`'s flags: the browser's own process below normal; of its 15 processes 5 below
  normal, 6 normal, 1 above normal, 3 idle; the same started at normal priority: 6 normal, 1
  above normal, 1 idle]**. Before, this file said the whole tree inherited it.
- **No console** (pythonw from the shortcut): `_Out` puts a problem in an error box and in
  `data/service.log` (`ERROR open: ...`), and "already open" in an information box; progress is
  not shown.

**The lock file, with real headless Edge** **[seen 2026-11-28 at 1:10 PM, by T007:
`.claude/scbot/notes/T007/tools/edge_lock.py`, `--headless=new` added to `open_window`'s command
line, a profile in a scratch folder, one browser at a time, ended through the handle held]**:
`open_window` returned after 0.16 s with the lock file there (well inside the 5 s it allows), its
modification time 0.09 s after the started process's creation time, and `owned`. Ten seconds
later the same process (id, creation time, `msedge.exe`) still ran: the process started is the
browser's own, not a launcher that hands over. Ended, the lock file was gone at the first look. A
lock file dated three days back was rewritten when Edge started (modification time 0.08 s after
the process's creation), so a left-over file does not spoil ownership.

**The window with the game** (`window.GameWindow`; the service calls it from `start_reading`,
`_game_appeared`, `_game_gone`, `_tick`, `_next_wait`, `status` and its stop):

- **Settings** (`window` in `data/config.json`, read when the service starts): `with_game` is
  `"off"` (the code's default: hundreds of tests start a stand-in game, and each would start Edge
  on the user's screen), `"side"` (open only on a display besides the primary that has the side
  monitor's size, `window.SIDE_SIZES`, 1920x1080 either way up; otherwise one log line and
  nothing opened) or `"always"` (also on the main screen with one display). Until T041, "side"
  took any second display: with the side monitor as Windows' main display and the game on a 4K
  screen beside it, the window went full screen on the 4K screen, over the game (T037 finding
  1). `open` by hand still takes any second display: the user chose to open it. An unknown word
  is `"off"` with a note. `close_after_game_minutes`: 5 by default, 0 never, allowed 0 to 240. A
  bad key in a settings block takes its own default with a note and keeps the rest of the block
  (`config._check`); before, the whole block took its defaults. A key a block does not have
  (`"with_gmae"`) is ignored with a note, as one at the top level is; before T041 it was dropped
  without a word (T037 finding 5). The user's choice (yes
  to both) is set in the live `data/config.json` by the lead. With one display: the user's answer
  (2026-11-28, about 2:15 PM, through the lead) is "Only on a side display", so the live config
  gets `"side"` once this stage is reviewed; on one screen they open the window with the
  shortcut.
- **Opening:** live mode only (a replay starts nothing). When the game process appears,
  `game_started()` runs the opener in a thread of its own. The main loop never waits on it: no
  reconnect wait, mutex wait or browser start under the main lock or in the loop's turn. The
  service never shows a box and never prints: a refusal is one line in its log (`window: ...`)
  and `status`'s `window.last`.
  - **The displays are read at the launch:** the opener passes `open_window` a function
    (`GameWindow._where_for_game`), which it calls under the opener lock after every wait, just
    before the launch; a `Refused` from it is the outcome "refused". The opener also looks once
    first, so "side" with no side display is one line and nothing else. Until T041 the displays
    were read once, before waits of up to a minute (the opener lock, the reconnect wait), and the
    launch used that placement whatever the displays were by then (T037 finding 2).
  - **The Layout setting, the same way (T059):** the service gives `GameWindow` its live
    `page.orientation` (`orientation=lambda: self.page_orientation`, read at each look), so with
    "always" and one display the window takes a forced layout's shape, by `open`'s rule; with
    "side", or "always" beside a second display, nothing changes (full screen on that display). No
    function (the constructor's default), one that raises (logged once) or a word that is not a
    forced layout is "Follow the window": today's landscape window. The live config has "side"
    and no `page` key **[seen 2026-11-30, about 7:05 PM]**, so this changes nothing on this PC
    today.
  - **A service that starts with the game already running opens nothing by itself**
    (`window.OPEN_AT_SERVICE_START = False`, one line in the log): only a game start the service
    sees opens a window. T037 recommended it: whether a window opened then takes the focus from
    the game has not been checked, and after minutes of flying Windows' foreground lock may have
    run out; the lead restarts the live service after commits. It is put to the user; `True`
    brings back the opening, with its reconnect wait for the old page, and the tests
    of that path run with it switched on (`GameCase.open_at_service_start`).
  - **"An opener is deciding"** is a flag (`_opening`), set by `game_started()` and cleared in
    the opener's own last locked step (or, on an early way out or an error, in its `finally`,
    which then sets the close if the game has gone). Until T041 it was the thread being alive,
    so the game ending just after that last step, while the thread was still ending, set no close
    (T037 note 10), and an early way out never set one.
- **Ownership,** in memory only: (pid, creation time, name) of the process started, when the
  opener says `owned`. A restarted service owns nothing; since T452 the RSI Launcher's close needs no
  ownership (it finds the dashboard's window by its profile folder, "Closing with the RSI Launcher",
  DECISIONS TL-13), and the game's own close still goes only to a window this run opened. A record on
  disk was considered and
  dropped: `data/` is writable by every account, and the record would choose whose
  windows get closed. A launch that is not its own leaves an earlier record as it was.
- **Closing,** `close_after_game_minutes` after the game process went; the game coming back drops
  the pending close. `tick()`, each turn of the main loop (which wakes for it: `next_due()`):
  1. The record looked up in one snapshot of `winutil.process_table()`: same id, same creation
     time to the millisecond, same name. Anything else: forgotten, nothing sent.
  2. `winutil.close_windows(pid)`: `WM_CLOSE`, the request Alt+F4 makes, posted to that process's
     visible top-level windows, found with `EnumWindows` and `GetWindowThreadProcessId`, never by
     title, after a second look at the process table; each window's process id is read again
     just before its message. No handle to any process. Never to this process, to ids 0 and 4,
     or to a process with the game's name.
  3. Never ended: a look every second (`CLOSE_LOOK_SECONDS`, T215) until it has gone, then one
     line, `has closed, N.N s after the close request`; 15 s after the request
     (`CLOSE_CHECK_SECONDS`), if it is still there, one line that leaves it alone; either way the
     record is forgotten. Gone is its process gone, or, when `WM_CLOSE` went to at least one
     window, its process showing no visible top-level window (`browser_windows`, the seam over
     `winutil.visible_window_count`; a count that fails tells nothing). Until T215 the one look
     was the one 15 s after the request, so the log said "has closed" 15.0 s after it whenever the
     window went (seen twice on 2026-12-03, `test_window_game.CloseSeen`). (Ending it was
     considered and dropped: a browser that is killed treats it as a crash.) The look is for the
     record the close went to (`_check_rec`; a newer close takes the looks over), and
     forgets the current record only when it is that one: until T041 it looked at whatever was
     recorded by then, so a window opened inside the 15 s (the game back, the old window gone)
     was forgotten and never closed, and the line named the wrong window (T037 finding 3).
  - What is left [by reasoning]: between that second look and `PostMessageW` the process could
    end and its id go to a new process owning a window with the same handle value. Without a
    handle to the process, which would pin the id, it cannot be closed off entirely.
- **Held while the terminal is in use** (stage 4b-C: the window must not close under a
  conversation): the service gives `GameWindow` the terminal's `busy()` as `hold`, through its
  constructor (the window is made after the terminal); since stage S4 in every live instance, the
  terminal's switch on or off, and `busy()` says no while it is off (a replay has no `hold`). A
  close that is due while it says yes sends nothing, is looked at again `HOLD_SECONDS` (60 s)
  later, and writes one note when the hold begins (`the game has exited, but the terminal is in
  use: the window stays open`); the first look that finds it free closes the window with the usual
  note. The game back drops the close. A `hold()` that raises holds (logged once). The hold is told
  by `_held_due`, the `_close_due` the hold set, so `game_started()` and `_schedule_close()` needed
  no change. `status()` has `held`. **Not the RSI Launcher's close** (T447, the user's decision of
  Dec 7, DECISIONS TL-12): the close the launcher's exit makes is never held (below, "Closing with
  the RSI Launcher").
- **Closing with the RSI Launcher** (stage L1, 2026-12-02; the user's words: "SC Dashboard should exit when RSI Launcher exits only at that time"; Q3
  and Q4 decided that morning). Built (T168), reviewed (T170: "commit after three small fixes")
  and fixed in a worktree; seen working with the real launcher at two real quits (below), its
  timing cut to 5 to 10 s since (T191). **Since T452** (plan in `.claude/scbot/notes/T452/`, git-ignored;
  DECISIONS TL-13; the user, Dec 7: "exits at the exact same time we kill the RSI launcher", and "Yes,
  always close" for a window opened by hand): the dashboard's window whoever opened it, asked to close
  as the launcher's last process ends.
  - **Settings:** `window.close_with_launcher`, true or false (false, the code's default, looks
    for no launcher at all; anything but true or false is false with a note: `config._check`'s
    rule for a switch); `window.launcher_process`, default `"RSI Launcher.exe"`, a bare file name
    (`config.bare_file_name`: no folder, drive or stream part, no control character, 1 to 64
    characters). The lead sets the live value to true after review. Read at the start.
  - **Seeing it:** the game check's own snapshot of the process list (`process_check_seconds`,
    10 s) also gives the ids of the processes with the launcher's name, any case, no process opened
    (`service.ProcessProbe(launcher=)`, `launcher_pids`, None for a look that failed), only in a
    live instance with the setting on. `Service._launcher_look()`, after the game's change in
    `_tick` and once in `start_reading`, hands them to `GameWindow.launcher_seen(pids)`. Since T191,
    between the game checks, a look for the launcher alone (`Service._launcher_alone`, the probe's
    `look_for_launcher`: the same kind of snapshot, the game's part unused, its check left at
    `process_check_seconds`) whenever `GameWindow.launcher_look_due()` says one is due: while the
    launcher has been seen and its exit is not taken, `LAUNCHER_LOOK_SECONDS` (5 s) after the last
    look, and, once a look found none, no later than the moment the exit can be taken; `_next_wait`
    wakes for it (`Service._launcher_due`). A look that fails is tried again 5 s later
    (`_l_retry`), not at every turn. **What it costs** **[seen, T191, 2026-12-02 about 7:50 PM,
    the game closed]**: two instances side by side (`cfcca78` and this), a stand-in launcher
    running, no game, 300 s: 0.391 s of CPU (0.130 % of one core) against 0.234 s (0.078 %), about
    5 ms for each extra look and wake-up; with no launcher, 0.062 s (0.035 %) for both over 180 s.
    One look is 3.3 to 3.5 ms with 336 to 376 processes (`.claude/scbot/notes/T191/measure.py`,
    git-ignored). Under the
    tests' `SCDASH_TEST_NO_GAME` the launcher's real name is fenced as the game's is
    (`service.fenced_launcher_name`, `FENCED_LAUNCHER`), and a run with the fence says so once in
    its log. `Service.launcher_process` is the fenced name, the one place every look at the
    launcher takes it from (stage LW reuses it).
  - **The wait on its end** (T452, `window.EndWatch`; DECISIONS TL-13): after each look that found
    the launcher, `launcher_seen` hands the ids to `EndWatch.watch(pids)`, which opens each new id with
    `winutil.open_to_wait` (`SYNCHRONIZE` and nothing else: the handle can only wait) and keeps it only
    when one fresh snapshot of the process table lists that id under the launcher's name, never the
    game's; a look that finds none `clear()`s it. One daemon thread, `scdash-launcher-end`, waits
    with no time-out on the held handles and a wake event (`WaitForMultipleObjects`); when the last
    held process ends it writes line E (`window: the RSI Launcher's last process ended (7 watched, the
    first of them 0.3 s before the last): looking now`) and calls `Service._launcher_ended`, which
    wakes the main loop for a whole process check at once. The handle asks for a look and decides
    nothing: the process table says the launcher is gone. A handle to the game is never *kept*; one
    can be *opened*, wait-only, only when a launcher process's id goes to another process in the few
    milliseconds between a look and the open, and it is closed after the one snapshot that follows
    (the plan review's confirming read). Ids are remembered (an id whose handle was signaled, whose
    open was refused or whose handle was not kept is not opened again while the looks still list
    it, and forgotten once one does not): a new launcher process that gets a remembered id while
    every look still lists that id is never opened, and is left to the looks every 5 s (fail-safe:
    at most 5 s late). One handle to each process, one rule for closing them: a handle leaves the
    held set once, under the watch's lock, and is closed once, by whoever took it out, never while
    the thread's wait holds it. An open refused (access denied): one line, that process seen by the
    5 s looks. The wait failing, or its thread dying: one line with the traceback, every handle
    closed, the 5 s looks go on. `status --json`'s `window.launcher.watched` is the number of
    handles held (0 then). **What it costs** **[seen, T457, 2026-12-08, the game closed]**: a test
    instance with seven stand-in launcher processes watched, against the same instance before the
    launcher started (`status --json`'s `memory`, medians of 10 samples, two runs): the private
    working set (Task Manager's figure) +44 and +50 KB, committed memory +52 KB, the working set
    +530 and +582 KB (shared pages included); one more thread, which stays, blocked, after the
    launcher's end; 10 more handles while seven are held, 3 once they are released. A control run
    with no launcher moved by at most 8 KB and no thread or handle. Method and figures:
    `.claude/scbot/notes/T452-W/NOTES.md` (git-ignored).
  - **The exit, once** (since T452, DECISIONS TL-13): this service saw the launcher at least once,
    then the first look that finds none takes the exit, with no further wait. The wait above makes
    that look as the last process ends, so the close is asked within a second of it (0.02 to 0.11 s
    in `test_launcher_window.LauncherExitTiming`, three runs of each of its three timed cases
    **[seen, T457's build, 2026-12-07]**); a process the wait does not hold is seen by the looks every
    5 s (`LAUNCHER_LOOK_SECONDS`). A launcher that closes and comes back (it does so by itself at its
    start: 3.4 s seen on 2026-12-02) is an exit when a look falls in the gap and the game is not
    running: the window closes, and comes back with the game. **History:** from T191 (2026-12-02) to
    T452, `LAUNCHER_GONE_LOOKS` (2) looks in a row had to find none, the last at least
    `LAUNCHER_GONE_SECONDS` (5 s) after the first: 5 to 10 s after the launcher's last process
    ended, and an absence under 5 s was ridden through (review T170, F3). Until T191 it was 10 s
    since the last look that found it, 10 to 20 s at the default; the user asked at 7:10 PM on
    2026-12-02, after the first real quit, to cut it in half. `test_window_game.LauncherTiming`
    (every phase through the service; and a look for the launcher alone that finds none as the game
    ends: the same turn makes the whole check, the game's end first) and
    `test_launcher_window.LauncherExitTiming` (a real service
    in its own thread on the real clock, three stand-in launcher processes, a look every 30 s and a
    game check every 10 s, so only the wait can bring the close in time: within a second of the
    launcher's end, also with the game ending in the same moment and for a window the service did
    not open) hold it. It is taken once; only a look that finds the launcher again arms the next. A
    service started after the launcher closed sees none (a window open then stays until a launcher
    is started and quits), and a failed look counts for nothing.
  - **What it does** (`_launcher_exited`, one mark `launcher gone` with `waited`, one note
    `window: the RSI Launcher has exited: ...`): with the game not running, the close is due now
    (line L1, `... the dashboard window, if one is open, is asked to close now`, with `, in place of
    the close set for the game's exit` when one was set), whatever `close_after_game_minutes` says (0
    included); the game running, nothing then (line L2), and the game's exit sets the close at once
    (`_l_close`, read by `_schedule_close`, line L4: `the game is not running, and the RSI Launcher
    has exited: ...`); an opener still deciding sets it when it is done, as for the game. The game
    back before the close drops it, as for any close. When the close is made, `tick()` asks
    `_found()` for the dashboard's window (T452): the one process that owns Chromium's singleton
    window for the profile folder (`winutil.profile_browser`: a message-only `Chrome_MessageWindow`
    titled with the folder, how a second launch of a Chromium browser finds the first), listed in
    one snapshot with a creation time, and not of the game's or the launcher's name; never by a
    title or a command line, so no other Edge window, and no dashboard tab in the user's own
    browser, can be taken for it. Not found: the window this run opened (`_own`), else line L3
    (`no dashboard window is open: nothing was closed after the RSI Launcher's exit`) and nothing
    sent. A browser that could not be told from its folder (two processes claim it, the setting
    refused, not in the process list, the game's or the launcher's name): one line per kind. The
    close's mark `window close asked` carries `own` (the record was the window this run opened) and
    `in_use`. Until T452 a window this run had not opened (one `open` or the shortcut started, or
    one a restarted service found open) was never closed (the user's answer to the mode design's Q3, Dec 2; replaced by
    their "Yes, always close", Dec 7). No hold applies (T447, the user's decision of Dec 7, DECISIONS
    TL-12; until then TL-9's hold did, with a note naming the launcher): the close is made with the
    terminal in use too, and in place of a close for the game's exit that a busy terminal holds.
    The close's note says "after the RSI Launcher exited", and ", with the terminal in use" after it
    when the terminal's `busy()` said yes at that turn (`_in_use_now`: yes or no only, never what
    was typed; a `busy()` that raises is not known, so no clause, logged once). The same `WM_CLOSE`
    path as every close: no new way of closing.
  - **The launcher running again undoes its exit** (the builder's choice where the design is
    silent, kept by the lead after review T170; `_launcher_back`): a close still waiting for the
    game's exit is dropped, and so is one the exit set that `tick()` has not made yet (T170, F1;
    until T447 a busy terminal could hold that one for as long as it was in use),
    each with one note (`the RSI Launcher is running again: ...`); the window then follows the
    game's own rule again (the delay counted from the game's exit).
  - **A launcher that stays** (review T166, finding 8): whether all seven `RSI Launcher.exe`
    processes end at a quit has not been seen, and any process of the name counts as running. When
    the launcher's processes have shown no visible top-level window for `LAUNCHER_BARE_SECONDS`
    (60 s) while one of its name still runs (`winutil.visible_window_count`, read only, 0.17 ms
    median by review T170's measurement, at each look while it runs), one line, once per such
    stretch: `window: the RSI Launcher
    has shown no window for 60 s, but N processes of its name still run: the launcher counts as
    running (in the tray, or a process that stays after a quit), so its exit is seen only once none
    is left`. A window shown again, or a look without the launcher, ends the stretch. So the user's
    first quit shows which it is. The wait (T452) does not change this: a process that has ended but
    stays in the process list (another program holding a handle to it) keeps the launcher running,
    and the wait does not open its id again, so nothing loops; the exit is taken by a 5 s look once
    its row goes **[not seen: T452's plan review found 18 of 18 ended processes gone from the table
    at the first look, a handle to each still held]**.
  - **Seen working at two real quits** (2026-12-02, `data/service.log` **[seen]**, both with the
    10 s rule):
    - **7:09 PM:** LW posted `WM_CLOSE` to the launcher's window 2.44 s after the quit (7:09:12.96;
      when the launcher itself ended is not logged), the game check saw
      the game gone at 7:09:16.8, and L1 took the exit at 7:09:26.8. That needed two looks without
      the launcher, so the look at 7:09:16.8 already found none [read from the code]: the exit came
      10 to 14 s after its last process ended (after 7:09:12.96, by 7:09:16.8). Its close found
      the window gone: the user had closed it by hand (their report, through the lead). Their
      words, about 7:10 PM: "yea i think we need to cut that timeout down in half" (T191).
    - **7:48 PM, end to end:** LW posted to the launcher 3.15 s after the quit (7:48:10.38); the
      game check saw the game gone at 7:48:09.76, and the launcher still running then [read from the
      code: an exit taken 20 s later, not 10, means that look found it; LW's own look at 7:48:09.85
      logged it running]; L1 took the exit
      at 7:48:29.76 and asked the window to close in the same turn (7:48:29.77), and the look 15 s
      later (7:48:44.78) found it closed (when, in between, is not logged). So the exit came 10 to
      19 s after the launcher's last process ended (after 7:48:10.38, by 7:48:19.76), and 22 s
      after the quit.
  - **The 15 s of 2026-12-03 was the log's look, not the close** (T215; `data/service.log`
    **[seen]**, the two quits of that day): the exit was taken at 8:11:57.17 and 11:01:05.96, and
    the window asked to close in the same turn (8:11:57.18, 11:01:05.97); the launcher's last
    process had ended after LW's post (8:11:50.27, 11:00:56.32) and by the first look without it
    (8:11:52.15; at 11:01:00.96 at the latest), so the request went 5.0 to 6.9 s and at most 9.7
    s after it, inside the 5 to 10 s rule. "Has closed" came at 8:12:12.22 and 11:01:20.97, 15.0
    s after the request, because the only look was `CLOSE_CHECK_SECONDS` later; when the window
    went was never looked at. Now a look each second says it within a second (step 3 above).
  - **Still to see** (read from `service.log` at the first real quit with T452 live): line E (`the
    RSI Launcher's last process ended (N watched, ...)`), the exit's line and the close's in the same
    second, and `has closed, N.N s after the close request` with a small N; whether ending the
    launcher's parent alone takes its children with it (Chromium's behavior **[ref, not produced
    here]**; line E's count shows it); and, with a window opened by hand, the close's mark with `own`
    false. Until T452 the check was the window gone 5 to 10 s after the launcher's last process ended.
- **Closing the RSI Launcher's window after a quit** (stage LW, 2026-12-02;
  the user's Q6: after a quit from the game's
  menu the launcher comes back to the front about a second later with the focus on Launch, so a stray
  spacebar starts the game again). Built by T172 in a worktree, reviewed by T176 ("commit after named fixes") and fixed there; seen working at two
  real quits (below). **A deliberate exception, exactly this wide:** the second message scdash sends another
  program, and, until T452, the only one to a window the service did not open (since T452 the
  service's own close also goes, at the RSI Launcher's exit, to the dashboard's window found by its
  profile folder, which it may not have opened: DECISIONS TL-13). **The cost the user accepted:**
  every quit closes the launcher, a quit meant to relaunch too.
  - **The setting:** `window.close_launcher_after_quit`, true or false; false, the code's default,
    posts nothing (`config._check`'s rule for a switch: anything else is false with a note). It shares
    `window.launcher_process` with L1, through `Service.launcher_process` (fenced under the tests). The
    lead turns it on in the live config after review. Read at the start.
  - **The trigger** (`Service._quit_look`, after each piece `_read` reads): a quit of the followed
    session (`state.session["ended"]["how"] == "quit"`, the game's `<SystemQuit>` line), each looked
    at once by (session id, log time), in a live instance (an explicit check, here and again in the
    watch), with the game followed (`game_running`; `_game_gone` reads the rest before setting it
    false) and past the first read (`_first_read_done` was set before the read: the catch-up after a
    restart, and the last log read at the start with no game, never trigger). The watch then takes it
    only when its log time (UTC) is at most `QUIT_FRESH_SECONDS` (10 s) before the wall clock
    (`time.time`, never a replay's clock; review T166, finding 8), and not more than 2 s ahead of it.
    A crash writes no quit: nothing happens.
  - **The watch** (`window.LauncherWatch`): a thread of its own (the main loop never waits on it),
    one at a time (a newer quit replaces it), a look every `AFTER_QUIT_LOOK_SECONDS` (0.25 s) until
    `AFTER_QUIT_WATCH_SECONDS` (20 s) after the quit: one read-only `winutil.launcher_look`, a process
    snapshot and one `EnumWindows` pass. It posts, through `winutil.close_launcher_window`, when in one
    look no process has the game's name, and none has for `AFTER_QUIT_GAME_GONE_SECONDS` (1 s), and
    the foreground window is one of the launcher's main windows, not minimized (review T166, finding
    1: a launcher minimized, behind the game or in the tray never qualifies). Then the watch ends.
    A game process that was not there at its first look (the game started again) ends it at once,
    with nothing posted. `close_launcher_window` looks again just before the post and refuses on any
    change (the watch then goes on).
  - **A launcher main window:** top level, visible, not owned, none of `WS_EX_TOOLWINDOW`,
    `WS_EX_NOACTIVATE` or `WS_EX_TRANSPARENT`, of a class beginning `Chrome_WidgetWin_`. Never by
    title; never this process, ids 0 or 4, or a launcher name equal to the game's. **The target is the
    foreground window itself** (the lead's direction after T172's probe, the builder's choice between
    the two readings): other shown main windows are counted in the lines but do not stop the post,
    since only the window in the front can take a stray key, and `GetForegroundWindow` names one
    window, so "exactly one" holds for the target by construction.
  - **Seen on the real launcher** (T172's read-only probe, 1:50 PM on 2026-12-02, the game not
    running; `.claude/scbot/notes/T172/probe_output.json`) **[seen]:** seven `RSI Launcher.exe`
    processes and one main window by the rule, `Chrome_WidgetWin_1` (1040x908 on the main screen);
    hidden beside it a second `Chrome_WidgetWin_1` with `NOACTIVATE | TOPMOST | LAYERED | TRANSPARENT`
    at the screen's bottom-right corner (a toast, by its look: the three styles keep it out even when
    it shows), tool windows of class `Chrome_WidgetWin_0`, a hidden `Chrome_WidgetWin_0` that is not a
    tool window, the tray's `Electron_NotifyIconHostWindow`, owned IME windows, and message-only
    windows, which `EnumWindows` does not list. Not seen: the launcher coming to the front after a
    quit, and what it does with `WM_CLOSE` (the user's checks below).
  - **What it saw, whatever the setting** (finding 1): at most `AFTER_QUIT_LINES` (20) lines of each
    watch in `service.log` (`window: after the quit: ...`): its start, one per change of what a look
    sees (seconds since the quit by the log's time; the game process running or gone; the launcher
    running or not; how many of its main windows are shown; what is in the front: its main window,
    minimized or not, another window, or none), and its end (posted, or why not); never a title. With
    the setting off it ends where it would have posted, so the user's next quit shows the timing.
  - **Status:** `window.after_quit` `{watching, last}`; `GameWindow.stop()` ends a watch that runs.
  - **Residual [verify]:** a Launch clicked in the quarter second between the window showing and the
    post (the launcher takes about 2 s from its launch line to the game's first line [seen 2026-12-02]),
    so the game is not yet a process: the launcher gets the close while launching. Whether it then
    refuses, as it does while the game runs, is not known.
  - **Seen working at two real quits** (2026-12-02, `data/service.log` **[seen]**): at 7:09 PM the
    quit read 0.3 s after its time in the log; at +0.32 s the game process running and another
    window in the front; at +1.38 s the game process gone; at +1.90 s the launcher's main window in
    the front; at +2.44 s `WM_CLOSE` posted to it. At 7:48 PM: read 0.5 s after; the game gone at
    +2.08 s; the launcher's main window in the front at +2.62 s; posted at +3.15 s. Each time the
    launcher then exited (L1 saw its exit, above). Whether it showed in the front visibly in those
    half seconds was not reported.
  - **The user's checks after it:** set the launcher's Window Behavior to quit on close; quit the game
    from its menu: the launcher does not come to the front (or goes at once), it exits, and the
    dashboard's window closes 5 to 10 s after the launcher's last process ends (L1, since T191);
    `service.log` has the watch's lines.
- **The ticket of a window it opens** (stage 4b-C): `ticket` (the key's `make_ticket`) is handed
  to `open_window`; a ticket that went on no command line started (`res["ticket"]` false: a launch
  that failed or was refused) is given to `drop_ticket` at once, so it does not stand for its two
  minutes (review T083).
- **Status:** a `window` block in `/api/status` ([`STATE.md`](STATE.md); since stage L1 with
  `launcher` `{seen, running, exited}`, null with the setting off; since stage LW with `after_quit`
  `{watching, last}`) and one line in
  `status` (which does not print `launcher`): `Window    with the game side; its own window open since 1:05:12 PM (msedge.exe,
  pid 1234); closes at 1:12:03 PM; last: ...`. `last` goes through `window.hide_home`: the
  user's profile folder written as %USERPROFILE% wherever it stands, in any letter case and
  with `\`, a doubled `\` (a repr) or `/` between its parts. A refusal's words can name a folder
  under it, and until T041 a refused `window.profile` put the Windows user name in
  `/api/status` (T037 finding 4). The log line keeps the full words (`data/` is local).

**The window during the game** (T1243, Dec 29; DECISIONS WN-11 has the user's words)
[built and tested over a stand-in user32 and on real windows of an unshown desktop; run on the real dashboard
window on the side monitor on Dec 30, 2026, the game closed and Python standing in for it: minimized, back after
7 s with Chrome still in front, minimized again 3 s later and left down; not yet seen during a game]. `window.WindowWatch`, made by every `GameWindow` as `watch`, told of the
game by `game_started()` and `game_ended()` in a live instance, turned by `GameWindow.tick()`. With no
game it looks at nothing.

- **The look**, every `LOOK_SECONDS` (2 s): `winutil.dashboard_look(pid)`, read only: one `EnumWindows` pass
  for the process's main windows, `IsIconic`, else the top window at five points (`LOOK_POINTS`: the center
  and near the corners), each judged by its root window's process. Minimized; covered when another process
  has more than half of the points told; shown. The program is the foreground window's when minimized, the
  covering one's when covered. The browser is the one the service started, else the one found by its
  profile folder (`GameWindow._watched`, `_found(say=False)`), looked for every `FIND_SECONDS` (10 s) while
  there is none. The windows are found afresh by process at every look, so no stored handle is trusted, and the
  process is checked by id, creation time and name at every change and right before a request. On the real
  window, read only, with the game running: "shown", `StarCitizen.exe` in front, 0.43 ms a look, the median of 50
  [seen 2026-12-29].
- **What is said**, once a change, in `service.log` (`window: minimized during the game, with brave.exe in
  front`, `window: covered by brave.exe since 5:14:02 PM`, `window: shown again, 12 s after it was
  minimized`) and as `svc` marks: minimized at once, covered after `STEADY_SECONDS` (5 s), shown at once.
  A window shown at the first look says nothing. The closing of the window is not said here.
- **Coming back:** minimized at every look for `STEADY_SECONDS`, with the game's process in a fresh snapshot:
  `winutil.bring_back(hwnd, pid, game_pids)`, ShowWindowAsync with SW_SHOWNOACTIVATE, asked once, and again only
  after the window was seen up. Seen on stand-in windows [seen 2026-12-29]: a full-screen window and a maximized
  one come back as they were, above the other windows, and get no activation. Minimized again at most
  `AGAIN_SECONDS` (60 s) after the request: left down until the game's next start (in memory: a restarted service
  starts afresh). Refused, and tried again every 10 s: the display is gone ("no display"), or a window of the game is on
  it ("over the game").
- **The setting:** `window.restore_during_game`, true by default, read at the start; false only says. A value
  that is not true or false takes the default, with a note. **Status:** `window.watch` ([`STATE.md`](STATE.md)), and
  in words on the Window line.
- **Tests:** `test_window_watch.py` (42 tests, about 3 s, no visible window; `Real` skips where no desktop
  can be made). 36 faults put in by hand were each caught (the 5 s, the 60 s, the game check, the focus flag and
  the wrong window among them). `test_service.NothingEndsAProcess` holds the call to its one place and its one word.

**The seed's tests** (T647, T649): `test_window_seed.py`, 37 tests, about 10 s, no real browser. The opener
with a recording launcher (the seed, its check, then the launch, in that order; the seed held when
the launcher was called; every launch seeds again; only the two keys and `First Run` change, a
`Default` folder left byte for byte; a `Local State` that is not JSON, a check that fails, raises or
answers oddly, a folder that cannot be made, no helper: "refused", nothing started, no ticket; a
batch problem refused first), a profile in use (no page: handed, not seeded; in use only at the
launch: not seeded; its browser ended during the wait, or a stale lock file: seeded), the fence (the
default folder with LOCALAPPDATA moved: seeded and opened; a stand-in for the real one, however
spelled, in use or not, or a real folder that cannot be worked out: refused, nothing seeded or
started; without the fence both seeded; another folder under it seeded), the user's real folder
itself (`TheRealFolder`: each spelling, each source alone, LOCALAPPDATA moved or not, refused, with the
seed and the launch replaced by recorders that touch nothing), a process started with LOCALAPPDATA
moved (`TheMovedStart`: inside the temporary folder seeded and opened; outside it, or the known
folder's, refused), the helper's loading, the service's opener
(`GameWindow._open_for_game_inner` with nothing reaching Windows: seeded before its launch; a
`Local State` with a BOM: nothing launched, no ticket, the `status` and log lines; the moved default
seeded; a stand-in for the real folder refused), and `open` as the
command against a real instance with a stand-in that records the `Local State` it found (seeded
before it started, the default moved too; not JSON: exit 1, the message, the stand-in never
started). Each rule of T649 was taken out by hand: 8 of 8 caught.

**The tests.** `test_open.py`: `open` through the CLI with a stand-in browser behind a `.cmd` (it
records its command line; `behave()` makes it hold the profile's lock file delete-on-close, as
Chromium does, connect one page and stay until released), the opener on its own with a fake
clock, placement (since T098 the whole window on the display under both readings, over 3,000
made-up pairs of displays), the browser lookup, the refusals, the net and the boxes (patched), and
the line for a launch handed to a running browser (`HandedOverLine`: `open` with every outside
call patched). T059's: `LayoutSetting` (no process: the three values on one display, the flags
against the setting with the note, a screen with no room, `drawn_at`, a second display unchanged
over the same made-up arrangements, and the default's 8,000 command lines against the digest of
the code before), `LayoutThroughOpen` (`open` with every outside call patched: the instance's
value, not the file's; unreadable values; the flags and the box; both flags refused; a second
display; no box without a flag) and two `Opening` tests against a real instance, `open` run in
the test's process with the displays given (`open_here`: a forced Portrait, a flag against a
forced Landscape), so they hold on any PC's screens. No T059 test of `open` can reach port 47826
or `dashboard/data`, whatever the code does: each gives a temporary `--data` and a port of its own,
and the patched ones also fail on a service start (T124, F2: the test of both flags once started a
service on the live port when the refusal was broken by a mutant). Each was shown to fail with its
piece taken out: 18 mutations, then 6 more for T124's fix round, all caught
(`.claude/scbot/notes/T059/mutate.py`).
`test_window_game.py`: the service in this process with the game check replaced, its displays
and launcher given, and a stand-in browser started directly (so the window belongs to the process
the service started), one pixel, off every display, `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`,
`SW_SHOWNOACTIVATE`, never activated; a second stand-in of another process with the same title
for the close tests; and an AST scan of every test file for a setting that turns `with_game` on
without naming a browser. Its `Race` class is T037's probe made tests: the service's opener
against a real `open` (test_open.py's `.cmd` stand-in) on one profile, at five offsets around the
game's start, and `open` before the game: exactly one window each time, and the service never
owns or closes one `open` started. `Uncaught`, `NotCovered` and `Findings` need no process:
everything that reaches Windows (`EnumWindows`, `PostMessageW`, the process table, the
opener) is mocked; they hold T037's tests for T007's uncaught mutations W42, U07, W40, U04 and
its N16, N25, N49, and one test per finding of the fix round (T041). T059's: `LayoutWithTheGame`
(no process: no function, a forced layout, read at each launch, a function that raises, a second
display) and two `Opening` tests through the service (the setting changed in `config.json` while
it runs gives a portrait window with "always" and one display; "side" is unchanged). Stage L1's:
`WithTheLauncher` (through the service with the stand-in window and `LauncherProbe`, a probe that
gives the launcher's ids per look: the exit closes the window once, the line and `status`; a window
`open` started is never closed; each exit closes the window of its own then open, once; T447's
`test_9`: closed with the terminal in use, the line saying so),
`LauncherExit` (no process, `_close` recorded: one look without it, never seen, fast looks over a
restart, the game running and its exit, the game back first, the launcher back (also before the
turn, the game's own close then held), the terminal in use holding nothing (T447), a pending close
replaced, an opener deciding (also across the game's exit), the close's note, off and a replay, the
line for a launcher with no window), T447's `LauncherInUse` (no process, `GameWindow`'s own `_close`
and its line: the launcher's close made with the terminal in use, the game running or not, in place
of a game's close a hold keeps, a busy check that raises; the game's close still held with the
launcher running) and `HeldWithTheGame`'s second test (through the service: the game's close held
with the launcher running), `LauncherSettings`
(the two settings, one snapshot for the game and the launcher, never a part of a name, for the game
check's look and the look alone, the window count, the first look at the start, the service off or
in a replay) and, since T191, `LauncherTiming` (through the service on a simulated clock at the
turns `_next_wait()` gives, `process_check_seconds` 10, 5, 2, 7 and 30: the window's close 5 to 10 s
after the launcher's end wherever it falls between looks, absences of 3.4, 4.0 and 4.9 s ridden
through and the next exit still in time, the game check's cadence kept, no look alone unless armed,
a failed look tried again 5 s later); `test_service.GameFence` has
the launcher's fence. Each piece was mutated (the builder's 42 mutations,
`.claude/scbot/notes/T168/mutate.py`, and review T170's own, `mutate2.py`).
Stage LW's are `test_launcher_window.py` (43 tests since T191, about 60 s; its two T191 tests,
`LauncherExitTiming`, time L1 with a real stand-in launcher process): a stand-in launcher that is a copy of
this Python under a name no other program has (beside its DLLs, with a `._pth` naming the standard
library), making the windows a test asks for (class `Chrome_WidgetWin_1` unless told otherwise, one
pixel off every display, disabled, cloaked, off the taskbar, shown with `SW_SHOWNOACTIVATE`: never
activated) and recording each `WM_CLOSE`; the foreground window is the seam
`winutil._foreground_window` (no test makes a window the foreground); a renamed PING.EXE for the
game. `TheRule` (`close_launcher_window` alone: the post, the game's name, the real foreground call,
not in the front, minimized, owned, hidden, tool, `NOACTIVATE`, `TRANSPARENT`, another class,
another process's name, a game process, two shown, the probe's toast), `TheWatch` (a fresh quit
posting once, off, old or ahead, a replay, the game through the whole watch, a game started during
it, no window, not in the front or minimized, in the front half a second after the game went, the
toast, two shown with the one listed last in the front, the watch's end counted from the quit, the lines' bound, a newer quit and a stop, a
failed look), `ThroughTheService` (a quit read live, a crash, a restart's catch-up, a late quit, the
last log at the start, a replay, the game unfollowed and an end that is not a quit (made by hand), a second quit of one session,
the wall clock against the service's, the code's default, the window's stop, the fence) and
`TheSetting`;
`test_service.NothingEndsAProcess` has the two posting functions and their one caller each (`close_windows` has
a second since plan T1194: `window.close_profile`, for `scdash.py close` and `guide_window.py close`, which Setup
runs. It ends no process either: it asks only the windows of the one process that holds the browser profile it is
given, `winutil.profile_browser`'s third caller, and the service never uses it;
`test_close_profile_asks_only_its_own_window` and `test_close.py` hold it. Since review
T176: any name beginning `PostMessage`, the closers' own bodies scanned, and `SendInput`, `keybd_event`
and `SetForegroundWindow` forbidden; since review T635 F2 also `ShowWindow` (`ShowWindowAsync` too),
`BringWindowToTop`, `SetActiveWindow` and `SwitchToThisWindow`, all of them allowed only inside
`winutil.show_window`, which nothing in scdash names, by an aliased import or an exact string either).
Mutations: `.claude/scbot/notes/T172/mutate.py`, and review T176's own. `scdash_testlib` sets `SCDASH_TEST_DESKTOP` to a temporary folder,
which `winutil.desktop_folder()` answers with, so no test can write to the real Desktop (and, for
the logon task, `SCDASH_TEST_STARTUP` and `SCDASH_SCHTASKS`: "Stage 4: the logon task" below). Since
review T635 F1 it also sets `SCDASH_TEST_PINS` and `SCDASH_TEST_REPO_SHORTCUT` to empty temporary
folders, so no test reads the user's pinned shortcuts (`winutil.taskbar_pins()`) or the checkout's own
git-ignored `dashboard/SC Dashboard.lnk` (`scdash.py`'s `_repo_shortcut_folder()`): a no-id one in
main's checkout had turned `test_identity.StatusLine`'s one button into two.

**`shortcut`** writes `dashboard/SC Dashboard.lnk` (the folder is `_repo_shortcut_folder()`, which
`status` reads too; `--folder` elsewhere, `--desktop` also on
the Desktop, from `SHGetKnownFolderPath`): target `pythonw.exe` beside the running Python,
arguments `"<repo>\dashboard\scdash.py" open`, working folder the repo root, a description, and
`dashboard/scdash.ico`. Written through the ShellLink COM object (`winutil.write_shortcut`); a
`.lnk` holds absolute paths (the Windows user name among them), so `*.lnk` is git-ignored and
`test_privacy` would catch one that is not. The user's hand-made Desktop shortcut (Edge app mode
pointed straight at port 47826, same profile folder) is replaced by the orchestrator, not by a
test: no test writes to the Desktop or to `dashboard/`.

**The taskbar identity** (plan T627, stage B1; [`DECISIONS.md`](DECISIONS.md) WN-9). A pinned
shortcut and a window share one taskbar button only when both carry the same AppUserModelID. The
rule: **the window's id is read, never set and never computed.** Edge gives its app window an id of
its own making; `shortcut` reads it with `window.app_identity(profile)` (the processes
`winutil.profile_browser` finds for the shortcut's profile folder, which is the default data
folder's `window.profile`, because the shortcut runs `open` with no `--data`; their visible windows'
ids by `winutil.window_app_ids`, `GetValue` on each window's property store) and writes it with
`write_shortcut(app_id=)`: `Taskbar identity: <id>` and exit 0. Exactly one distinct id gives it;
no window gives `why` "no window is open"; two ids, or windows with none, give `app_id` None and a
`why`, and it never chooses. Without an id the shortcut is written with none, the reason and "Open
the window (`scdash.py open`), run `shortcut` again, then pin." are printed, and the exit code is 3.
`status` prints one `Taskbar` line in each of its three branches (`window.taskbar_state` over the
window's identity, the Desktop shortcut, the repo's, and every pinned `.lnk` in `User
Pinned\TaskBar` whose arguments run this `scdash.py open`): `one button`, `not pinned yet`, `two
buttons` (with which shortcut and the cure), `the window is not open`, or `not known: <why>`; a fault
while reading is `Taskbar   could not be read (<kind>)`, and never changes the exit code. Not in
`--json`. Under the tests' `SCDASH_TEST_NO_GAME` the default profile folder is never looked up
(`profile_fenced`), so a test's `shortcut` exits 3 and its `status` line reads `not known`. The page's
icon line is `window.icon_link` of `scdash.ico` (an ICO of the 16 and 32 PNG frames, unchanged, as a
`data:image/x-icon` address: the form stage P saw sharpest), written by `make_icon.py`; the browser
asks the server for nothing (SV-7 untouched). Tests: `tests/test_identity.py` (30 tests, about 2 s:
the id on a real `.lnk` in a temp folder, the ids of a stand-in process's own windows, one pixel off
every display, tool windows, cloaked, never activated, the five states, the icon line against the
committed `.ico`, the two commands). Not yet seen: the pinned button and the open window as one button
on the real taskbar (stage R).

**Decisions to confirm** (made in this slice): a tab does not count as the window (the profile
test above); the reconnect wait; the window below normal priority; `--main`; the custom icon
rather than Edge's (`make_icon.py`); "already open" from the shortcut is a message box, not
bringing the window to the front (that would need finding the window by its title; not done).

**Checked with the side monitor** (T008, 2026-11-30, the game not running; its notes and scripts
are in `.claude/scbot/notes/T008/`):

- **Closing [seen]:** `winutil.close_windows(pid)` on real app windows of scratch profiles (22
  closes in T008's results, 5 of them a browser holding two windows) posted 1 to 3 `WM_CLOSE`; each browser ended within 0.25
  to 0.5 s, its lock file was gone within 0.5 s, and no process with the profile in its command
  line was left. `--disable-background-mode` was not needed. The user's profile has no
  background-mode setting either; its own window was not closed in the test.
- **Memory [seen]:** the window's whole tree (8 processes) had 117 MB private working set on Now
  and 130 to 132 MB on the rig reference (a scratch profile's window, full screen on the side,
  150 s each), the user's own window 130 to 140 MB over 335 s; private bytes 294 to 338 MB.
  The build's budget is 250 MB.
- **Online [seen]:** a fresh profile held TCP 443 connections to four outside addresses (listed
  in T008's notes; not in Windows' DNS cache, so their names were not read) from about 10 s to
  2 min after its start, and none later; the user's long-used profile had none over 335 s (only
  127.0.0.1:47826). Both bound UDP 5353 (mDNS).

**Unverified until checked by hand or with the side monitor** (each is also in "Only the user can
check", at the top of this file):

- With the game in front: that the window the service opens takes neither focus nor stick input
  (stage 4). Nothing in `launch()` is about focus (no start-up show state). **[seen
  2026-11-30, T008, the game not running: started from the crew's shell, every window took the
  foreground, from another Edge window and from a plain Tk window, also with a `SW_SHOWNOACTIVATE`
  start-up state, so that is not the remedy. The Tk window, started the same way, took it too:
  that shell's processes may set the foreground, and nothing is shown about the service under
  the Task Scheduler.]** The case with the game in front was seen in stage 5 **[seen 2026-12-02,
  the lead's foreground log]**: the window the service opened at 8:00:58 held the foreground for
  under a second, the game took it back in the same second and held it to the log's end (8:14:05),
  and the user, hands off at launch, noticed nothing ("What is still open"). The harder case, a
  service started mid-flight, opens nothing by itself since T041 (`OPEN_AT_SERVICE_START`): check
  that case before switching it on.
- The second display: full screen in landscape (the side monitor stood in portrait, where it was
  seen): the user's check. Whether a full-screen window follows a rotation made while it is open
  is not checked, by the user's choice (2026-11-30). Whether Chromium reads the
  switches in physical or scaled pixels (above).
- Pinning the shortcut to the taskbar, and the message box under pythonw (the tests patch it).

**Left in stage 4:** the user's checks above (full screen in landscape, a service started mid-flight; the game in front at launch was seen on 2026-12-02). The logon task was
installed for real on 2026-11-28 ("Stage 4: the logon task" below).

### A browser tab instead of the window

The user uses a plain tab on the main screen until the side monitor arrives (2026-11-28). Nothing
in the server or the page assumes the app window: a typed address or a bookmark sends
`Sec-Fetch-Site: none`, which every route accepts, and the page sizes itself from the viewport
(the frame is `100vw` by `100vh` unless a layout is forced on a window of the other shape: "The
frame" below). What differs [read from the code and the
browsers' documented behavior, not tried in a tab yet]:

- **The RSI Launcher's exit never closes a tab** (T452, DECISIONS TL-13): its close goes to the
  browser that runs from the dashboard's own profile folder (`window.profile`), and a tab in the
  user's everyday browser runs from another, so it is never found (line L3 when no window is open).
- **A link to the dashboard clicked on another site** (an artifact page, a document) sends
  `Sec-Fetch-Site: cross-site` and gets a 403 JSON answer: the guard refuses it on every route.
  Open it by typing the address or from a bookmark. Letting a top-level navigation to `/` through
  would be a change to the reviewed guard: a decision, not made here.
- **Tabs count against `max_pages` (4).** Each open dashboard tab holds one stream; a fifth gets a
  503 and the "No connection" banner, retrying every 5 s. Chromium also allows about six
  connections per address across all tabs of a profile, so many dashboard tabs can stall even
  the page's own requests.
- **A tab in the background is throttled** (timers to once a second, and to once a minute after
  five minutes hidden; Edge's sleeping tabs can freeze it). The clocks are computed from
  `Date.now()`, so they are right again the moment the tab is shown, and the stream reconnects by
  itself if the browser dropped it. Exempting `127.0.0.1` from sleeping tabs in Edge's settings
  avoids the freeze.
- **The viewport is smaller than the screen** by the browser's own bars (about 130 px of
  1080), and the user's extensions run in the page and can read it, token included.
  The page's builders captured it at tab sizes too (1920x950, 2560x1300, 1280x720, 820x1000 and
  a 4K tab, headless), and a window of 3000x1700 or more is zoomed 1.5 as a whole ("The page
  (stage 3)" below).

## Stage 4: the logon task (`install`, `uninstall`, `start` through it), 2026-11-28

The user agreed on 2026-11-27
that Claude registers the task once it is built and tested, tells them, and shows them
`uninstall`. `scdash/task.py` and four commands of `scdash.py`. Built and tested against a
stand-in scheduler (T022). **Registered for real on 2026-11-28 at 8:08 PM** ("SC Dashboard"): the
service runs through it, and on 2026-11-29 it started the service 12 s after the 5:00 AM sign-in
**[seen: the process table, parent `svchost.exe`]**. What the real scheduler does beyond that (the
read-back of this definition, the priority it gives, a `stop` that stays stopped) is still [ref] or
[verify] below unless marked.

**What `install` registers** (`task.task_xml`, printed by `install --print`):

- Name `SC Dashboard` for the checkout's own `dashboard/data`, `SC Dashboard <8 hex digits>` (a
  hash of the folder) for any other, so no other instance can replace the live one's task. Always
  derived from the folder, never read from `data/task.json` (every account can write `data/`).
- One `LogonTrigger` naming the user's account, with a `Repetition` of `PT5M` and no `Duration`
  (no end), `StopAtDurationEnd` false. The relaunch belongs to the trigger, so it begins at the
  next sign-in, not at `install`; `install` says so.
- `Principal`: the same account, `InteractiveToken`, `LeastPrivilege`.
- `Settings`: `ExecutionTimeLimit` PT0S, `DisallowStartIfOnBatteries` and
  `StopIfGoingOnBatteries` false, `MultipleInstancesPolicy` IgnoreNew, `AllowStartOnDemand` true
  (`start` needs `/Run`), `Enabled` true. No `Priority`: the scheduler's default is said to be
  below normal ([verify]); the service sets its own below-normal priority anyway.
- One `Exec`: `pythonw.exe` beside the running Python (no `pythonw.exe`: refused, since
  `python.exe` would open a console window at every sign-in), arguments
  `dashboard\scdash.py run --background` (plus `--data "<folder>"` for another data folder, quoted
  by `subprocess.list2cmdline`), working directory the repo root. The script is relative to it,
  so the repo's spaces are not in the arguments. `Command` and `WorkingDirectory` are not quoted:
  Defender's own tasks on this PC have an unquoted `Command` with spaces, and they run [seen
  2026-11-28]; no task here has a `WorkingDirectory` with a space, so that one is [verify].
- A path holding `%` is refused (the scheduler expands variables in these fields: Microsoft's own
  tasks use `%windir%` [seen]). Every value is XML-escaped (`&`, `<`).
- **The account is a SID** (`winutil.current_user_sid()`): what the scheduler stores for a user's
  task (the Principal of a task Brave registered as the user [seen]), read from this process's own
  token through `GetCurrentProcessToken()`'s pseudo-handle (-4), so no environment variable can
  change it; no quoting; survives a rename. `OpenProcessToken` is not used (and the source scan
  forbids the substring `OpenProcess`).

**The file and the scheduler.** `task.create` writes the definition as UTF-16 with a byte-order
mark (as its declaration says) to a `mkstemp` file in the user's own `%TEMP%` (it holds the SID and
paths: never under a tracked path), runs `schtasks /Create /TN <name> /XML <file> /F`, and removes
the file whatever happened. Every `schtasks` call is `task.run`: System32's `schtasks.exe` by its
full path (`%SystemRoot%`), an argument list, `CREATE_NO_WINDOW`, the null device as input, a 30 s
timeout (then `subprocess.run` ends it through its own handle and the call raises
`SchedulerError`). Decided by exit code only; its words are shown to the user (`task.said`, one
line, OEM code page), never parsed. Only the commands run it: no module of the package imports
`task.py`, and importing `scdash.service` does not load it (`test_task.Net`).

**The read-back** (`task.verify`): `schtasks /Query /TN <name> /XML`, compared with `intended()`
field by field (`FIELDS`), never as text. Seen on this PC [2026-11-28, read-only queries of other
tasks]: sent to a pipe it is single-byte text whose declaration still says UTF-16 (so it is decoded
first and parsed as a str: as bytes ElementTree refuses it); the child's console is code page 437
(OEM); element order varies freely (86 different `Settings` orders among 184 tasks). So the
candidates are tried in order OEM, ANSI, UTF-8 (a byte-order mark decides alone), an absent element
counts as the schema's default, durations compare in seconds, paths by `normcase` without quotes,
and an account given back by name is looked up (`winutil.account_sid`). Which code page carries a
non-ASCII path is [verify]: a path the scheduler cannot write back would read as a difference.

**`install`'s outcomes:**

- Registered and the read-back agrees: `data/task.json` (`name`, `how` "task", `python`, `script`,
  `workdir`, `arguments`, `installed`), an earlier Startup shortcut of ours removed, a note when a
  service started directly is running now (`stop`, `start` hands it to the task), and the
  `uninstall` command. Exit 0.
- The read-back differs (or cannot be read): each field named, intended against found; the task
  is deleted again and a `task.json` that names a task removed, so nothing half right stays
  registered. Exit 1.
- `/Create` refused (any non-zero exit: refused without elevation is the expected case, but
  the exit code cannot tell it from a definition the scheduler rejects): a shortcut
  `<task name> service.lnk` in the user's Startup folder (`winutil.startup_folder()`,
  FOLDERID_Startup, [seen] to be `%APPDATA%\...\Startup` here), same target, arguments and working
  directory; `task.json` with `how` "startup"; said plainly, with the scheduler's words, that it has
  no five-minute relaunch, and that `install --print` shows the definition if the words are not
  "access denied". Exit 0. Unless a task of that name still stands (an earlier `install`): then
  it is left as it is, nothing written, exit 1. Never elevates, never asks to.
- The scheduler blocked (the tests' seam), not answering, or no `schtasks`: nothing written, no
  fallback, exit 1.
- **A task of our name that is not this checkout's** (`task.left_alone`, before `/Create` and
  before `/Delete`): `install` and `uninstall` touch an existing task only when its read-back can
  be read and its one action's arguments start with `dashboard\scdash.py`; otherwise they refuse,
  name it, change nothing and exit 1 (the review T051, F1 and F2: a same-name task of another
  program was replaced and deleted, and an unreadable one was replaced, failed the read-back and
  was deleted). Every checkout also calls its own data folder's task `SC Dashboard`, and worktrees
  of this repo exist: a dashboard task whose working directory is another folder that still holds
  `dashboard\scdash.py` is refused too (`task.another_checkout`); one left by a repo that moved
  (its folder gone) is replaced.
- A path holding `$(` is refused as `%` is: the scheduler substitutes `$(Arg0)` to `$(Arg31)` in
  the arguments [ref, T051 F5].

**`uninstall`:** `/Query /XML` first; the task deleted if there is one and it is ours (the rule
above), and believed gone only when a `/Query` afterwards finds no task (here and in `install`'s
undo: T051 N14); the Startup shortcut of our name removed if present (also the one `task.json`
names, only when its file name is ours); then `task.json`, once nothing failed (so a failed run can
be repeated with the same facts). Nothing to remove: said, exit 0. A blocked scheduler: "nothing was removed", exit 1. It
does not stop a running instance, and says so.

**`start` through the task** (`_through_the_task`, called by `_ensure_running`, so `open` follows):
after the stop marker is removed and only when no instance answers, with `task.json` saying "task",
no `--port`, `--log`, `--live`, `--process` or `--base` (the task runs with `--data` alone), its
Python still there (the moved-interpreter check), and the scheduler still having the task:
`schtasks /Run`, then the same wait for health. The exit code of the instance cannot be read (the
scheduler started it), so a timeout looks at the instance's lock first: held, the instance is this
folder's own and slow or hung ("did not answer within N s", exit 1, no second start); not held, a
program on the port is said as before (exit 2); otherwise the scheduler took the run and started
nothing (with `IgnoreNew`, while it still counts an earlier start as running: T051 F3), and the
instance is started directly, which is said. Each other case starts directly as before and says
why, ending with "the scheduler does not know this instance". A Startup-shortcut install never
asks the scheduler (`test_task` N13).

**`status`:** an `autostart` block in `--json` (`installed`, `how`, `name`, `registered`,
`scheduler_note`, `shortcut` and `shortcut_present`, `python` and `python_present`, `script` and
`script_present`, `installed_at`, `problems`) and one `Autostart` line in every branch of the text.
The scheduler is asked (one `/Query`) only when `task.json` says "task". **The moved-interpreter
check** reads `task.json`'s `python` (run.json is gone exactly when it matters): gone, it says the
task points at a Python that is no longer there and that `install` repairs it. Every path goes
through `service.shown_path`.

**The seams, and why no test can reach the real scheduler.** `SCDASH_SCHTASKS`: unset, System32's
`schtasks.exe`; `refuse` makes every call raise `task.Blocked` before a program is started (and
`create` before it writes its file); a JSON list is a stand-in program with its first arguments;
other text, a program's path. `scdash_testlib` sets `refuse` on import, whatever was there, for
the test process and every process a test starts; `SCDASH_TEST_STARTUP` gets a temporary folder
like the Desktop's. What the Task Scheduler starts runs outside the test run's job object (T014's
review, [verify]), so a test through it could leave a service running, and one that ran
`uninstall` would delete the user's task. `test_task.Net` proves the net: with the library
imported, no scheduler call starts a program, the default without the seam is System32's
`schtasks.exe` (looked at, not run), and `install` and `uninstall` run as programs fail and change
nothing. The other tests name a stand-in (`STANDIN` in `test_task.py`, written into the test's
own folder) that records every call and answers from a script; its `/Query /XML` answers the way
the real one does here (single-byte, UTF-16 declared, reordered, elements added and a default left
out), and its `/Run` starts the task's own command line as its child, inside the run's job.

**Unverified until the first real `install`** (the lead's, with the user's OK; the checklist is in
the T022 notes): that `schtasks /XML` takes the UTF-16 file; that an unquoted `WorkingDirectory`
with spaces works; that a non-admin may register the self-naming logon trigger; what the read-back
looks like for this definition (an unexpected normalization would read as a difference, and
`install` would remove the task again and name the field); whether the scheduler lowers the task's
priority itself; whether a window the service opens stays inside the task's job. Only the user can
report the sign-out and sign-in test and that a `stop` is still stopped ten minutes later (both seen
since: a sign-in brought the service back on 2026-11-29, and a `stop` stayed stopped for ten
minutes on 2026-12-02; "What is still open").

**Known limits** (the review T051, accepted): a data folder or Python path with a letter outside
the console's code page reads back as `?` and fails `install`'s own read-back, so the task is
removed again (seen through the stand-in; what the real scheduler sends is [verify]; this PC's
paths are ASCII). The repo folder is writable by every account on the PC [seen by T051: Users
full control, inherited], so the script the task runs at sign-in can be rewritten by any of them
(one account here). The definition sets no `Priority`, so the task runs at the scheduler's default
7 [ref]: below-normal CPU, and also a low I/O and memory priority [ref, verify]. A program a
process starts takes its CPU priority class (the service's window browser is started below normal
anyway) and, it is said, its I/O and memory priority [verify]: then the window's browser would read
its disk and keep its memory at low priority while the game runs, so it could redraw more slowly
after it has been paged out. Helpers Chromium starts get the priority Chromium sets [seen, T019]. A
`<Priority>6</Priority>` (normal I/O and memory, below-normal CPU) is the change to try if that is
seen; the user's decision.

## Stage 4b-A: the terminal's program (2026-11-28)

`scdash/terminal.py` and the "terminal" block at the end of `scdash/winutil.py`. Nothing here reads
a setting, opens a socket or knows about the page; stage B decides what to start and calls:

```python
program, why = terminal.find_program(setting)          # (None, why) when there is none
text = terminal.compose_brief(root, brief, note)        # B writes it to its private folder
argv = terminal.command(program, brief_file, session_id, resume, arguments)
run = terminal.Session(argv[0], argv[1:], root, terminal.child_environment(os.environ,
                       terminal.persistent_environment_names()), cols, rows, priority, on_output, on_exit)
run.start(); run.write(b"..."); run.resize(100, 30); run.stats(); run.stop()
```

The program's environment (`child_environment()`, pure) is the service's without the `CLAUDE*`,
`MCP_*` and `VSCODE_*` names the user's or the system's stored environment does not define, with
`TERM`, `COLORTERM`, and since T110 (the user's ask, 2026-11-30) `CLAUDE_CODE_HIDE_CWD=1` and
`CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false` (no working folder in Claude Code's start-up logo, no
prompt suggestions [ref: code.claude.com/docs/en/env-vars]) unless a stored name already gives one
its value. The docs say prompt suggestions need Claude Code 2.1.238 or later; the `claude.exe` the
panel starts reports 2.1.332 **[seen 2026-11-30, `claude --version`]**. That the real Claude Code
honors them is not seen yet: the user's look at the panel.
Since T105 it also always carries `SCBOT_SESSION_KIND=dashboard`, every other spelling of the name
removed (never through `ENV_DEFAULTS`, which would keep an inherited value): the SCBOT guard's
hooks inherit it and label this session DASH (`tools/scbot.py`, `DASHBOARD_KIND`; DASH-N until `fa8c3d9`). Everything
the dashboard's Claude starts inherits it too; only the guard's hooks read it.

**What a `Session` does.**

- `start()` makes a job (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, no breakaway), a pseudo-console of
  the size asked for and the program, in one `CreateProcessW` whose start-up attribute list holds
  the console and the job: the program is in the job from its first instruction. What it starts
  itself, attached to its console or detached, was in the job too [seen]; a process started through
  the system's management service (WMI's `Win32_Process.Create`) was not, and outlived `stop()`
  [seen, T040]; a scheduled task or a service would be the same [verify]. It raises
  `TerminalError` with a reason that names the program's file only; then nothing is left open. The
  program must be a full path, and a NUL in it, an argument or the folder is refused (Windows cuts
  the command line at a NUL, and the dashboard's own options would be lost [seen, T040]). It
  takes 15 to 94 ms (below).
- Three threads. The **reader** owns the screen pipe: `on_output(data)` gets every piece it reads
  (at most 64 KB; about 4 KB in practice, the pipe's size), in order, on that thread, and closes the
  pipe when it ends. The **writer** owns the keyboard pipe: `write()` only appends to a queue of at
  most 1 MB and returns False when it is full or nothing runs, so it never blocks; the writer also
  applies the newest size `resize()` asked for. The **finisher** waits on the process handle.
- **Sizes.** `resize()` is held to 20..400 by 5..200, records the size and returns at once; the
  writer applies the newest one (a storm is one call). `ResizePseudoConsole` can block while the
  console host cannot deliver output [seen, T040: a reader held in `on_output` and about 700
  resizes], so it runs under the console handle's own lock only, never one `stop()` needs. A size
  asked for before or during `start()` is applied once the program runs (it was lost before,
  T040 finding 3). The finisher takes the handle out under that lock before closing it; a resize
  blocked inside Windows for longer than 3 s does not hold the close up.
- **The end.** When the program ends, the finisher waits until the console host has been quiet for
  50 ms (at most 200 ms), ends the job (whatever the program left behind), closes the console on
  its own thread, waits for the reader's last piece, then calls `on_exit(code, seconds)` once.
  Within half a second of the end, after the last output.
- `stop()` ends the job at once and returns when the tree is gone (at most 5 s), from any thread
  and any number of times. Called from `on_output` it does not wait for the finisher (which
  waits for the reader to drain): it waits for the job to be empty instead. Elsewhere it returns
  once `on_exit` has returned, or, when the finisher is held up past the timeout (a callback that
  does not return), as soon as the job is empty. `stopped` says that `stop()` ended the run; the
  processes then get exit code 1. A `stop()` that lands while `start()` runs ends the run once
  `start()` has it.
- `stats()` is the job's process count, CPU seconds and peak committed memory, the last figures
  once the run has ended.
- **The settings are trusted** (the user's decision, 2026-11-28, about 3:50 PM, relayed by the
  lead): `terminal.program`, `arguments` and `brief` stay in `config.json`, with no private
  settings file and no allow-list, and are taken as the user's own. `command()`'s refusal is a
  best-effort guard against a mistake in them, not a boundary: it refuses a NUL, a first argument
  that is not an option, `--`, the words bypassPermissions and dangerously-skip-permissions in any
  spelling, the options in `REFUSED_OPTIONS` (`--settings`, `--allowedTools`, `--permission-mode`
  with any value, `--mcp-config`, `--bg`, `--exec`, `--remote-control`, `--bare` and the rest of
  T040's list, with the aliases `--background`, `--remote` and `--from-pr` its reviewer found
  afterwards) and those the dashboard sets itself; an option it does not know passes. Its `lead`
  argument (words right after the program, never from a setting) is how the tests put the
  stand-in's path and mode first. **That changes `CONTRACT.md`, "The command line":** stage B's
  tests pass the stand-in through a constructor argument of the service, not through
  `terminal.arguments`.
- Nothing typed or shown reaches a log line or an exception: sizes, counts and type names only.

**Rules the code keeps, with the test that fails without each** [seen 2026-11-28: each taken out
in a copy of the folder, and the test failed]:

| Rule | Where | Fails without it |
| --- | --- | --- |
| `STARTF_USESTDHANDLES` with the three handles null | `start_in_pseudo_console` | `ThroughTheServicesParent` tests 1 to 6 (and `InThisProcess` when the run's stdout is a pipe) |
| `SetConsoleCtrlHandler(NULL, FALSE)` before the start | `start_in_pseudo_console` | `ThroughTheServicesParent.test_5_ctrl_c` |
| The job from birth (`PROC_THREAD_ATTRIBUTE_JOB_LIST`) | `start_in_pseudo_console` | `TheTree` tests 7 and 8 |
| The end from the process handle, not the pipe | `Session._wind_up` | test 6 in both classes |
| The console never closed on the reader's thread | `Session.stop`, `_wind_up` | `TheReaderThread.test_stop_from_on_output` |
| The quiet wait after the end | `Session._wind_up` | test 6 in both classes, in 6 of 8 runs: the last output can come after the process has ended |
| Nothing typed or shown in a log | `Session` | `NothingTypedOrShownIsLogged` (the reader, `write()` and a callback's exception text) |
| No breakaway; the finisher ends what is left | `kill_on_close_job`, `_wind_up` | `TheTree.test_the_job_allows_no_breakaway`, `test_what_the_program_leaves_behind_ends_with_it` |
| `stop()` during `start()`; a thread that cannot be made | `start`, `_abort_start` | `StartFaults` |
| No handle inherited; NUL and a short path refused | `start_in_pseudo_console` | `StartFaults` |
| Sizes on the writer, kept across the start, the close after a resize in flight | `resize`, `_apply_size`, `_wind_up` | `Resizing` (the storm with a stalled reader among them) |
| The brief changed between the check and the read | `compose_brief` | `ComposeBrief.test_a_file_swapped_between_the_check_and_the_read` |

Two of T040's mutations are equivalent: `CreateProcessW` without the program as its first argument
(with a full, quoted path Windows starts the same file; a short path is now refused before the
call), and a call through `getattr()` with a computed name (no reading of the source can see it).

A job assigned after the start instead of at birth would pass tests 7 and 8 (the stand-in starts
its children later); `NothingEndsAProcess` keeps `AssignProcessToJobObject` out of everything but
`winutil.py`, and nothing uses it.

**`NothingEndsAProcess` now** (`test_service.py`): still nothing signals, suspends or ends another
program's process, and `OpenProcess` appears nowhere (since T452 once: in `winutil.open_to_wait`, with
`SYNCHRONIZE` alone, called from `window.EndWatch` alone; `test_the_one_process_handle_is_a_wait_on_the_launcher`,
and `test_no_process_handle_is_ever_opened` rewritten as `test_no_process_handle_is_opened_outside_winutil`).
New: `TerminateJobObject`, `CreateProcessW`,
`CreatePseudoConsole` and `AssignProcessToJobObject` appear in `winutil.py` only, and the winutil
functions that reach them (found with `ast`, through module-level aliases and through each other)
are referenced from `terminal.py` only.

**Learned on this PC** (Windows 11 build 26300, Python 3.12.10, 2026-11-28) [seen]:

- **Typed non-ASCII arrives intact, but not always as a plain key.** "é" comes as one key-down
  record with its character. "☃" comes as Alt down, two numpad keys without a character, and the
  Alt key-up record carrying U+2603; an emoji as two such sequences, carrying its two UTF-16
  halves. A program that reads only key-down records loses them. The stand-in reads the Alt
  key-up too, as libuv's Windows console reader does [ref: libuv's `src/win/tty.c`, from memory,
  not re-read]. Whether Claude Code reads them is not shown: only typing into the real panel can.
  If it does not, the console host's own offer of win32-input-mode (`ESC[?9001h` at the start) is
  a way to send exact key records; a decision for stages B and D.
- **The console host rewrites the colors it passes on** (`ESC[31mRED ESC[0m` arrives as
  `ESC[31mRED ` with the reset merged into the next sequence, and a 24-bit foreground and ground
  as two sequences); the text bytes, box-drawing characters and the emoji arrive as written.
- **The last output can come after the process has ended**: with no quiet wait, `on_exit` came
  before the stand-in's last line.
- **Handle counts swing with the garbage collector.** CPython 3.12 on Windows backs each lock with
  a kernel semaphore, and a test's wrapper and its Session point at each other: without
  `gc.collect()` 30 runs moved the count by +44, -55, -11; with it 190 before and 190 after, every
  handle type equal. The first failed start in a process keeps about 11 handles for good (a
  registry key, a mutex, ETW registrations); later ones keep none.
- `shutil.which("claude")` looks in the working folder first unless
  `NoDefaultCurrentDirectoryInExePath` is set: the agents' shells set it, a start from the desktop
  shortcut does not [seen, T040], and the service's working folder is the repo root. So
  `find_program()` walks the PATH's absolute folders for `claude.exe` itself, never the working
  folder, and a `claude.cmd` earlier on the PATH does not hide a `claude.exe` further on.

**Measured** (2:48 PM, the game running, in the test process, 20 starts of the stand-in):

| What | Measured |
| --- | --- |
| `Session.start()` (job, console, `CreateProcessW`, threads) | median 47 ms, 31 to 94 ms (15 to 16 ms in two runs earlier, game not running) |
| From `start()` to the first output byte | median 73 ms (Python's own start included up to `READY`: 123 ms) |
| The console host (`conhost.exe`, a child of the parent), private working set | 1,004 to 1,016 KB, median 1,008 KB (5 readings, 1 s after the start) |

**Not proven here:** Claude Code itself in the pseudo-console (the research's §3 ran it once,
outside the repo); typed non-ASCII into Claude Code (above); Windows before 11 24H2, where
`ClosePseudoConsole` waits for the screen pipe (the code never closes it on the reader's thread,
but no such Windows was at hand).

## Stage 4b-B: the terminal in the server and the service (2026-11-29)

`server.ByteStream`, `terminal.key_bytes()` and `terminal.Terminal`, and in `service.py`
`_setup_terminal()`, the four routes, `private_folder()` / `PrivateFiles`, `status`'s block and
the order at the stop. **[`STATE.md`](STATE.md), "The terminal", describes the settings, the
endpoints, the stream, the status and the rules as built**; this section is how the code keeps
them. Built in a worktree (T026) beside settings S1; `terminal.enabled` stays false everywhere
but in tests until stage D is committed.

**Who runs where.**

- `Service.__init__` makes the stream and the `Terminal` when the mode is live (until stage S4-A,
  only with `terminal.enabled` true: "Stage S4-A" below); the block is filled from `config.DEFAULTS`
  and read once, but for `enabled`, which is live since S4-A.
  `Service(terminal_lead=(), private_dir=None)`: the lead goes to `terminal.command()` and
  nowhere else, and only code gives it (the tests through the constructor, or `terminal_host.py`).
  Since stage 4b-C every terminal route also needs the window's key ("Stage 4b-C" below); the
  tests get it the way a window does (`TermCase.cookie`).
- `_run` calls `terminal.begin()` once the lock is held (it reads `terminal.json`, sets the first
  status, starts the `scdash-terminal` thread) and `_close_terminal()` first in its `finally`,
  right after `_closing` is set, before the server stops (at most 5 s).
- The four routes check `self._closing` themselves and never take the main loop's lock
  (`_locked_change()` is not used: a key must not wait behind a long log read, test 7); the body
  is checked with `body_fields`, then `Terminal.keys/size/start/stop`.
- `Terminal`'s own lock guards its state; it is never held while a `Session` is started or
  stopped or a file is written (`_launch`, `_finish_end`, `_record` work outside it, with a
  token per run so a stop that came meanwhile wins). Lock order: the `Terminal`'s lock, then the
  stream's; the stream calls `on_attach` / `on_idle` outside its own lock, so a reloaded page's
  attach can be told before the old page's going: `_idle` drops a going told while
  `stream.attached`, the linger (`tick`, `_due`) asks `stream.attached` too, for an attach
  not told yet (T065 F2), and `_attached` counts a reader (and autostarts) only while the
  stream holds one, for an attach told after its reader and a newer one have gone (T065 N1). An exception in either callback is passed over by the stream and
  logged by its type once (`ByteStream(log=)`, the service's log).
- `_launch` wraps `_launch_steps`: an exception it does not turn into a reason (`TerminalError`,
  `OSError`) is logged by its type and leaves `failed`, "The program could not be started
  (<type>).", with a `Session` it made stopped (`_abandon`), never `starting`.
- `_finish_end` (a stop, the linger) writes `terminal.json` (`running` false) before it stops the
  tree, so a service killed during the stop's wait does not start `interrupted` (T065 F3). A
  `stop` with nothing running changes nothing.
- `ByteStream.feed` fills a newest piece under 4 KB (`JOIN_BYTES`, a `bytearray`) before it makes
  new pieces, so every piece but the newest holds 4 KB or more and what is kept is bounded in
  memory as well as in bytes (T065 F4); `_kept` and `_since` copy under the lock (the newest
  piece can grow after), and `_since` walks the tail from its newest piece. A reader behind the
  tail's start while the tail starts inside the head is sent the missing bytes from the head, with
  no `reset` (T065 F1); `reset` is for a reader behind what is kept.
- The `Session`'s reader thread runs `Terminal._output`: `stream.feed(data, run=...)` (the stream's
  lock only; a late piece of a replaced run is dropped there), the time noted, and at a run's
  first piece an `Event` set so the timer thread moves `starting` to `running`. It takes neither
  the `Terminal`'s lock nor the service's (rule 5, `ReaderThreadTakesNoLock`).
- The finisher runs `Terminal._exited`: a run that is no longer the current one, or that the
  `Terminal` stopped, changes nothing (`_Run.stopped`, the token); a resume that ended at once
  claims a new start and launches it outside the lock.
- The timer thread sleeps until the next moment due (`_due()`: two seconds of `starting`, the
  linger, the 120 s of `interrupted`) or a poke; `tick()` does what is due, and tests call it after
  moving `Terminal.clock`.
- Each stream reader writes in its own request thread, outside the stream's lock (rule 6,
  `StreamAlone.test_a_held_reader_is_reset_and_the_feed_never_waits`, which shrinks the server
  socket's send buffer so the page's write really blocks).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-29: each mutation
applied to a copy of `dashboard/` in the scratchpad, the test run there and failing;
the runs are in T026's notes]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| 1. No request chooses the program | the routes take any body (`dict(req.json)`) | `TheProgramIsTheConfiguredOne` |
| 2. Nothing typed or shown is written | `_output` logs the bytes at DEBUG; `keys` logs the text at DEBUG | `NothingKept` (both) |
| 3. Off means absent (until stage S4-A; since then off means refused after the guard: "Stage S4-A" below) | the terminal made whatever `enabled` and the mode say | `Off` (2 tests) |
| 5. The reader's thread only feeds the stream | `_output` takes the `Terminal`'s lock | `ReaderThreadTakesNoLock` |
| 6. A slow page cannot stall the program | the stream's write under its lock | `StreamAlone.test_a_held_reader_is_reset_and_the_feed_never_waits` (feed waited 5.0 s) |
| Stage A: `stop()` looks at the job after its wait | `return False` instead of `_wait_empty(0)` | `test_terminal.TheStuckWriter` |
| Stage A: the finisher's wait for the console's lock is bounded | `acquire()` with no time limit | `test_terminal.TheStuckWriter` |

The review (T065) and its fix round, 2026-11-29: each fix taken out of a copy of the worktree, its
test run there and failing (`.claude/scbot/notes/T026/fix1/without_fix.txt`):

| Rule | Taken out | Fails |
| --- | --- | --- |
| F1. A reader behind a tail that starts inside the head misses nothing | the head no longer fills `_since` | `StreamAlone.test_a_reader_behind_a_tail_that_starts_inside_the_head_misses_nothing` |
| F2. A going told after a newer reader's attach is dropped | `_idle` does not ask `stream.attached` | `CallbackOrder.test_a_reload_whose_attach_is_told_before_the_old_readers_going_keeps_the_run`, `TheRules.test_an_old_readers_going_told_after_a_new_one_came_is_dropped` |
| F2. The linger waits for an attach not told yet | `tick` does not ask `stream.attached` | `CallbackOrder.test_a_reader_whose_attach_is_told_late_holds_the_linger_off` |
| N1. An attach told after its reader and a newer one have gone counts no reader | `_attached` does not ask `stream.attached` | `CallbackOrder.test_an_attach_told_after_its_reader_and_a_newer_one_have_gone_lets_the_linger_end_it`, `TheRules.test_an_attach_told_after_the_readers_have_gone_changes_nothing` |
| F3. `terminal.json` says `running` false before the tree's stop | the file written after the stop | `TheRules.test_terminal_json_says_running_false_before_the_tree_is_gone` |
| F4. Small pieces joined: the bound holds in memory | no join | `StreamAlone.test_small_pieces_are_joined_so_the_bound_holds_in_memory` |
| F6. No test finds the real `claude` on the PATH | no PATH fence | `TheRealClaudeIsFenced` (both; on a PC with `claude.exe` on its PATH) |
| A stop with nothing running changes nothing | the old "Stopped." | `TheRules.test_a_stop_with_nothing_running_changes_nothing` |
| A callback's fault is logged once | not logged | `StreamAlone.test_a_callback_that_raises_does_not_end_the_stream_and_is_logged_once` |
| An unforeseen fault in a start is `failed` | not caught | `TheRules.test_an_unforeseen_fault_in_a_start_is_failed_and_logged` |
| `program` in the status is cleaned | not cleaned | `TheRules.test_why_and_program_are_cleaned_and_bounded` |

Not caught by a test, on purpose: `_due`'s own `stream.attached` (without it the timer thread
wakes every 10 ms until a late attach is told, and ends nothing: CPU only), and `_since`'s walk
from the newest piece (with the join, the tail holds at most (`replay_kb` + 48 KB) / 4 KB + 2
pieces, so a walk from the oldest is bounded as well; the walk from the newest is the cheaper of
the two).

**Learned on this PC** (Windows 11 build 26300, Python 3.12.10, 2026-11-29) [seen]:

- The console host writes `ESC[?9001h ESC[?1004h` (win32-input-mode and focus events asked of the
  terminal) before the program's own first byte, so `running` "at the first output" comes within
  about 10 ms even for a program that prints nothing. The two-second rule is tested with a
  made-up `Session` (`StageAOrdering`).
- With the reader held in `on_output` and the writer inside a resize, the finisher closes the
  console after its bounded 3 s wait, but the console host process stays until its screen pipe is
  drained, and goes once the callback returns. `TheStuckWriter` checks the close call while the
  callback is held, and the host's end after.
- A blocking `send` on Windows takes one write beyond `SO_SNDBUF` and blocks on the next: a page
  that stops reading stalls its reader's second write, not the first. With the feed far faster
  than the reader's turns (8 MB in 10 ms), a held reader is passed by the tail without ever
  blocking, which is why rule 6's test feeds over 1.5 s.
- A service stopped cleanly leaves `terminal.json` with `running` true (on purpose), so the next
  instance on the same data folder starts `interrupted` and does not autostart.
- F1 was seen in real output, not only by construction: in 40 floods through the console at
  `replay_kb` 16 with three busy threads in the process, 4 readers lost 20,704 bytes with no
  `reset`, all inside a run's first 16 KB; at 256, none in 40 (T065's probes).
- This account cannot make a file symbolic link (`os.symlink` fails with error 1314, the
  privilege not held); a junction it can. So the private files' link tests use a junction in a
  file's place.

**Measured** (5:40 to 5:46 AM, the game not running, two instances of their own side by side
through `terminal_host.py`, the stand-in in `raw` mode as the program, a reader attached; private
working set from `status`) [seen]:

| What | Measured | Budget |
| --- | --- | --- |
| The service, terminal on, no program yet | 23.4 MB (the terminal-off instance beside it: 25.9 MB; two processes differ by more than the terminal) | - |
| The same instance with the stand-in running and quiet, a reader attached | 23.6 MB (+0.2 MB) | the terminal adds 5 MB at most |
| After 10.7 MB of output through the stream (32 floods in 6.9 s) | 24.5 MB (+1.2 MB over no program) | within it |
| CPU over five quiet minutes | 0.19 s with the stand-in and a reader (the reader's thread wakes once a second to notice a closed page, as the state stream's does); 0.12 s with the terminal off | within noise: 0.07 s in 300 s |
| CPU per key (200 one-character posts, one after another, each echoed) | 1.85 ms (0.72 s of wall time for the 200) | - |

**Not proven here:** Claude Code itself behind the routes (only the stand-in ran); the page
(stages C and D); typed non-ASCII into Claude Code under either `non_ascii_keys`.

## Stage 4b-C: the window's key (2026-11-29)

Only the dashboard's own window may reach the terminal. **[`STATE.md`](STATE.md), "The
terminal", "The window's key", describes what a page must do to enter, each refusal and what the
key does not stop**; this section is how the code keeps it. Built in a worktree (T027) beside
settings S3, reviewed (T083: conformance, tests and mutations) and fixed the same day.

**Who runs where.**

- `Service._setup_terminal` ends with `_setup_window_key()`: a `windowkey.WindowKey` over the same
  `PrivateFiles` as the terminal. `Service.__init__` makes the window with the game (`GameWindow`)
  after the terminal, and gives it, through its constructor, `ticket=window_key.make_ticket`,
  `drop_ticket=window_key.drop_ticket` and `hold=terminal.busy`; in a replay all three are None
  (and, until stage S4-A, with the terminal off). (Until the fix round the window was made first and the two were set on it afterwards.)
- `_register` puts the four routes behind `WINDOW_CHANGE` and the stream behind `WINDOW_PRIVATE`,
  then `_register_window_key(srv)`: `enter` behind `CHANGE` (through `_terminal_route`: 503 at the
  stop, the body exact), `window_key.attach(srv, stream)` (window.json's hash to
  `srv.window_key_sha256`, before the server answers), `stream.admit = srv.window_ok`, and
  `srv.serve_xterm()`.
- `Server.check_guard` asks `window_ok(h)` right after the token, for a guard with `window`. It
  reads every `Cookie` header, splits on `;`, takes a pair's name before its first `=` (stripped)
  and counts the pairs named `scdash_term_<port>` (one with no `=` counts); exactly one, and the
  SHA-256 of its value equal to the hash (`hmac.compare_digest`). Any exception is a no.
- `WindowKey.enter` holds its lock from the read of a ticket to the key's issue: the service's own
  ticket first (memory), then `ticket.json`; a match is used up first, good or not (memory
  cleared, the file removed: a file that cannot be removed refuses the ticket); then the key and
  `_keep`: its hash into `window.json`, or, when that cannot be written, the old `window.json`
  removed (the key then lasts until the service stops); when that fails too, a 503 and no key, the
  old one staying in memory and on disk, so a replaced key never comes back after a restart (F3,
  the lead's decision: fail closed). Then `server.window_key_sha256` and `stream.end_readers()`.
  Lock order: the key's lock, then the stream's. `admit` runs under the stream's lock and takes
  none. A file whose time is a whole number too large for a float raises `OverflowError`, which
  `READ_FAULTS` holds since the fix round (F1: before, the service did not start, `enter` gave a
  500, and `open` showed its error box).
- `ByteStream.end_readers()` bumps `_ends`; a reader that attached before ends at its next turn
  with no last event, and `on_idle` is told as for a reader that went. `admit(handler)` is asked
  under the stream's lock at the attach, so a request let in with the old key a moment before an
  `enter` never becomes a reader. `StreamKey` proves the mechanism on a stream it wires itself;
  `NewKey.test_5b` proves that the service wires it (F2: the review's mutation M07, the wiring
  left out, passed every test before).
- `GameWindow._open_for_game_inner` remembers the ticket its function made, and when the command
  line started did not carry it (a launch that failed or was refused) hands it to `drop_ticket`,
  which forgets the service's own ticket if it is still the one in memory.
- `_open` (`scdash.py`) asks the instance's status once more before the opener: only with
  `terminal.enabled` true does it pass a ticket function (`windowkey.write_ticket` into
  `PrivateFiles(paths.data)`), and when the outcome is not "opened" it removes `ticket.json` if
  the file still holds its ticket.
- The page's nonce: `Server._file` fills `__SCDASH_STYLE_NONCE__` (index.html's meta line) with
  18 random bytes as base64 when `style_nonce` is set, and sends `page_csp(nonce)`; otherwise ""
  and `PAGE_CSP` as it is. The vendor files go through `_file` with `_plain` on `web/vendor`,
  `web/vendor/xterm` and the file, and a 1 MB bound (`MAX_VENDOR_FILE_BYTES`).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-29: each mutation
applied to a copy of `dashboard/` in the scratchpad and the tests run there; the runners and their
logs are in T027's notes, `mutations/` for the build and `fix1/` for the fix round; a control copy
with no change passed the same tests]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| Fail closed (rule 2) | a fault in `window_ok` is a yes; a doubled cookie is taken; no hash lets everything in; the guard's window check left out | `GuardAlone.test_a_fault_while_checking_is_a_refusal`; `GuardAlone.test_fails_closed`, `KeyOnTheRoutes.test_7`; `GuardAlone.test_fails_closed`, `KeyOnTheRoutes.test_1`; `KeyOnTheRoutes.test_1` |
| Constant time | `==` for `hmac.compare_digest` in `window_ok`, or for the service's own ticket (the same answers: only the code can show it) | `GuardAlone.test_every_hash_is_compared_in_constant_time` (a static check) |
| The key in three places only (rule 3) | `window.json` also holds the key; the key logged | `KeyStaysPut` (both) |
| The ticket handed over once (rule 4) | `res["cmd"]` holds the fragment; the address with the ticket is said | `OpenerTicket` (1; 3), `TicketThroughOpen.test_with_the_terminal_on_...` |
| Only the private folder (rule 6) | the key's files in `data/` | `NewKey.test_6b_only_the_private_folder_counts_never_data` |
| A ticket only for a launch (rule 8) | the ticket asked for before the decision | `OpenerTicket.test_never_asked_for_without_a_launch` |
| The hold | the hold left out; a `hold()` that raises counts as free; 6000 s between looks | `Hold` (3), `HeldWithTheGame`; `Hold.test_a_hold_that_raises_holds_and_is_logged_once`; `Hold.test_a_held_close_is_looked_at_again_60_s_later` |
| The window's three functions | `ticket`, `hold` or `drop_ticket` not passed to the constructor | `TicketWithTheGame` |
| One wins | no lock from the read to the use (with a slow remove) | `Enter.test_4_twenty_posts_of_one_ticket_at_once_one_wins` |
| Used up | the service's ticket not cleared; `ticket.json` not removed; one that cannot be removed counts as used | `WindowKeyAlone`, `TicketWithTheGame`; `Enter.test_2`, `TicketThroughOpen`; `WindowKeyAlone.test_a_ticket_file_that_cannot_be_removed_is_refused` |
| A failed launch's ticket dropped | not dropped; dropped also when the launch carried it; `drop_ticket` drops whatever is in memory | `OwnTicketOfAFailedLaunch`, `TicketWithTheGame.test_a_launch_that_fails_...`; `OwnTicketOfAFailedLaunch.test_a_launch_that_starts_keeps_its_ticket`; `WindowKeyAlone.test_drop_ticket_...` |
| 120 s, five in a row | no age check; no drop | `Enter.test_2b`, `WindowKeyAlone`; `Enter.test_2c` |
| A file that cannot be read is no key, never a fault (F1) | `OverflowError` not in `READ_FAULTS` | `Enter.test_2d` (a 500), `NewKey.test_6c` (the service does not start), `WindowKeyAlone.test_a_time_too_large_for_a_float_is_no_record` |
| A new key ends the old reader | no `end_readers()`; the stream's second look left out; the service not wiring it (F2); an ended reader sent `taken` | `NewKey.test_5`; `StreamKey` (2); `NewKey.test_5b` (also with its equality line taken out); `StreamKey.test_end_readers_...` |
| A replaced key never comes back (F3) | a failed write keeps the old `window.json` (the build's code); neither written nor removed still gives the key; the refusal a 403; the refusal said at every `enter` | `WindowKeyAlone` (the two F3 tests), `NewKey.test_6d`; `WindowKeyAlone.test_..._neither_written_nor_removed_...`, `NewKey.test_6d`; the same two; `WindowKeyAlone.test_..._neither_written_nor_removed_...` |
| A restart keeps the key | `window.json` not read at the start | `NewKey.test_6_...` |
| `enter` is a change | a ticket taken from the address; no origin check | `Enter.test_3` (both) |
| The nonce | none; one nonce for every page | `Nonce.test_14` (both) |
| The vendor files' rule | `isfile` in place of `_plain` | `VendorFiles.test_15_each_is_served_...` |
| Off means today (rule 9) | the vendor files and the nonce with the terminal off | `OffAndReplay` (2) |
| `open` | a ticket with the terminal off; the ticket of a failed launch left | `TicketThroughOpen` (one each) |

The build: 30 mutations, 30 caught. The review's own run: 46, 42 caught (its survivors M07, M08
and M33 are caught since the fix round; M35, the game coming back in a race no test drives, is
right in the code and was left). The fix round: 16, 16 caught.

**Learned on this PC** (2026-11-29) [seen]:

- The local name `cut` was already the kept-output flag inside `ByteStream.serve` (`head, pieces,
  cut = self._kept()`): a counter of the same name ended every reader at its first `reset`.
  Named `_ends` / `ends`.
- `OSError(13, ...)` is a `PermissionError` by its errno; a test that wants the kind named must
  raise something that keeps its name.
- Headless Edge stores the cookie as `httpOnly` true, `secure` false, `sameSite` "Strict",
  `session` true, path `/api/terminal`, and `document.cookie` at `/` shows nothing of it
  (`InTheBrowser`, `Storage.getCookies`).
- `json.loads` takes a whole number of any length up to Python's 4,300 digits, and
  `math.isfinite` raises `OverflowError` on one past a float's range (F1).

**Not proven here:** the real window opened from the real shortcut with its ticket, and a real
window kept open by a busy terminal after the game exits (both show a window: the lead does them
with the user, with the game closed); the page's own part of the trade, and what its terminal
region shows for each refusal (stage D).

## Stage 4b-D: the terminal in the page (2026-11-30)

The page's half of the Claude terminal: `web/app.js`'s block "the Claude terminal (stage 4b-D)"
(every function's name starts with `term`, its state is the object `tm`), the region's markup in
`web/index.html`, its rules and sixteen color tokens in `web/style.css` ("Claude terminal"; the
`--c-ansi-*` pairs in `:root`), and xterm.js in `web/vendor/xterm/`. What the service gives it is in
[`STATE.md`](STATE.md), "The terminal", whose last part, "The page's side", says what the page does
with it.

**The vendored files.** `@xterm/xterm` 6.0.0's `lib/xterm.js`, `css/xterm.css` and `LICENSE`, and
`@xterm/addon-fit` 0.11.0's `lib/addon-fit.js` and `LICENSE` (as `LICENSE.addon-fit`), copied from the
npm registry's published archives (the URLs and the registry's integrity values are in
`THIRD_PARTY_NOTICES`) and never edited; `.gitattributes` (`* -text`) keeps git from touching their
bytes. `tests/test_vendor.py` checks each file's size and SHA-256 and the notice. A new version is a
new fetch into an empty scratch folder, a check of the archive against the registry's integrity, new
hashes in the test and the notice, and the page tests again. **A patch that adds these files, applied
with `git apply --index` where `core.autocrlf` is true** (this PC's Git sets it for the whole system),
puts the right blobs in the index but writes the files with CRLF: the patch's own `.gitattributes` is
not in effect yet while they are written [seen 2026-11-30 in a fresh clone: `xterm.js` 488,664 bytes,
the ids right]. A later `git add` would then store the CRLF bytes. After the apply, `git checkout --
dashboard/web/vendor/xterm` writes them again from the index, exact; check with `git ls-files -s
dashboard/web/vendor/xterm` and `test_vendor`. An export with `git checkout-index` is exact (it reads
the attributes from the index), and so is a checkout of a commit.

**Only with the terminal on, in live mode.** `data-terminal="on"` and `data-mode="live"` on `<html>`
(the server fills them). Off, the page loads its three files and nothing else and installs no
wrapper; its one terminal request is the ticket's: since stage S4-B a `#t=<ticket>` fragment is
taken off the address and, in live mode, posted to `enter` whether the terminal is on or off, so the
window keeps its key when the switch turns the terminal on ("Stage S4-B" below). In a replay with
`--terminal` the region says "No terminal in a replay." and loads nothing.

**The order at the start** (`termStart`, `termBoot`), before the state stream connects:
1. `termTakeTicket`: a `#t=<ticket>` fragment is taken and removed with `history.replaceState` at
   once; the ticket lives only in that call and the post to `/api/terminal/enter`. A 503 there ("the
   window's key could not be kept") makes a later 403 read as `keyless`, with its own words.
2. `termWrap`, once: `Document.prototype.createElement` gives a `<style>` the page's nonce (from
   `<meta name="scdash-style-nonce">`); `Element.prototype.setAttribute("style", v)` becomes
   `element.style.cssText = v`. Why: the policy has no `'unsafe-inline'`, and xterm.js makes three
   `<style>` elements and colors every 24-bit cell through a style attribute [seen in T020's spike].
   Nothing else is wrapped. `test_page_static` takes the wrapper's body out of its `.cssText` checks
   (`without_the_terminal_s_wrapper`), and `test_page_terminal.StaticRules` holds it to exactly that.
3. `termFiles`: `xterm.css` (a `<link>` put before `/style.css`, so the page's rules win at equal
   specificity), then `xterm.js`, then `addon-fit.js`, each an element of its own (the two scripts end
   in a comment with no line break: joined, the second's first line would be swallowed). A file that
   fails is the state `broken`, with "Enter: try again".
4. `termMake` once the mono type is loaded, then the fit **measured without the words' strip**, the
   size posted, and only then the stream (`openPrivateStream`, which gained `opts.answer(status)` and
   `opts.lost()`): a program the connection starts starts at the size it keeps.

**What it does then.** Each `out` is base64 to bytes to `term.write`. A `reset` is a full reset
written into the terminal in the output's own order (`ESC c`, `TERM_RIS`, which xterm.js answers by
calling `term.reset()`), and starts a replay, which ends when `term.write` has drawn up to the `live`
(its callback, under a generation count): until then nothing xterm.js emits is sent, and after a
`cut` replay one Ctrl+L (0x0C) goes once a program runs. (Called at once, `term.reset()` leaves
xterm.js's write queue alone [read in 6.0.0], so bytes that came just before the reset were drawn
after it, over the replay [seen 2026-11-30, `NewRun.test_f5`].) Keys are `onData`'s text (never
`onBinary`), queued while one request is in flight and sent in pieces of at most 8,192 UTF-16 units
that never split a pair (`toWellFormed` for a lone surrogate); a 409 gives the number expected and the
piece goes again; five failures in a row drop what waits and say so in the toast. **The number**
(`seq`) carries on from the status's `in_seq`, but within one run only a higher one is taken: the
stream brings a status behind the program's output, while a key's answer comes on its own request,
so a status can be older than the last answer, and a number taken back by one made the next key one
the service answers 200 and does not write (review T103, F1: 14 of 20 keys arrived with the stream
300 ms late [seen]). A new run (a `running` status with another `since_ms`, which the service sets
once per run) starts from its `in_seq`, 0 at each start; a request whose answer comes after a new run
began neither sets the new run's number nor goes into it. Nothing waits while no program runs or
starts, and what waits is dropped with its count of failures (`termDrop`) when the program is gone,
the connection ends, a `reset` or a `taken` comes. A `taken` stops the stream until Enter, which
posts the size again and then opens the stream, as at the start (the other page had posted its own).
A 403 is `locked` (or `keyless`), asked again after 30 s.

**Keys** (`termKey`, xterm.js's custom handler): Shift+Enter sends 0x0A; Ctrl+C with a selection is
left to the browser's copy (xterm.js's own copy handler fills the clipboard), without one it is
xterm.js's 0x03; Ctrl+V is left to the browser's paste event; F11 is left to the window. Outside
`running` each choice is a key too (`termChoiceKey`, a capture listener on the region).

**The keyboard and the bar.** The region takes the keyboard when the window is given the focus and
nothing else holds it (the name box, the settings pop-up), or on a click; it never focuses the
window. The hint says "Typing here", "Click to type" or "Alt+Tab here to type"; the caution needs the
window's focus, the status's `caution`, `service.game_running` and `board.strip.ship` naming a ship.
**The bar is one line of one height** (`white-space: nowrap`, the folder hidden while the caution
shows): when the caution wrapped it, every focus change resized Claude [seen]. **Outside `running`
the fit does not post a size**: the strip of words takes rows, and before this the program started
one row short and was resized a moment later [seen].

**Colors.** xterm.js's theme is read from the probes in `#term-probes` (each `<i data-c="<xterm
key>">`'s computed `color`, as a hex string): the ground and text are `--c-term` and
`--c-term-text`, the cursor the accent, the selection `--c-accent-dim`, and the sixteen named colors
`--c-ansi-*`, fixed `light-dark()` pairs, each 4.5:1 or better on `--c-term` in its look under every
base but the ground's own kind (`test_page_terminal.Palette` sweeps 216 bases). They are read again
when a `/theme.css` link loads (a capture listener for `load`) and when `prefers-color-scheme`
changes. app.js names no token and writes no color.

**Learned on this PC (2026-11-30)** [seen]:
- The console host answers or drops DA1, DA2, DSR 5n/6n, OSC 10/11, DECRQM, DECRQSS, `?6n`, `=c`,
  `18t`, OSC 52 and XTGETTCAP itself, and passes on `ESC[>q`, `ESC[?u`, `ESC[?996n`, the palette
  query `ESC]4;1;?` and `ESC[?2004h`. xterm.js 6.0.0 answers the palette query; the console host then
  drops that answer on the program's input (the page sent it, the stand-in never read it). So the
  replay test counts the answers in what the page sends.
- The console host's own `ESC[?1004h` makes xterm.js send focus reports (`ESC[I`, `ESC[O`) on every
  focus change; the console host takes them (the program reads none). They are the first keys of
  every run: xterm.js sends one the moment the mode is switched on, with the focus as it stands
  [read in 6.0.0: mode 1004 fires `onRequestSendFocus`]. A test that counts key requests counts from
  just before its own keys.
- **A drag selects the wrong text when the frame is not at full size**: xterm.js maps the pointer in
  screen pixels onto cells it measures in layout pixels (canvas `measureText`). In a 4K tab (zoom 1.5)
  a drag over "READY" selected nothing (and "READY" only at coordinates divided by 1.5); in a portrait
  frame drawn at 0.5625 it selected "GRA". So while `drawnScale()` is not 1 a press in the screen only
  gives the terminal the keyboard and selects nothing (`test_page_terminal.Floor.test_13b`; 13c is the
  expected failure that names it). The vendored file is not edited; what to do beyond is open.
- `Emulation.setFocusEmulationEnabled(true)` makes `document.hasFocus()` true whatever happens; a real
  blur in headless Edge is `Target.activateTarget` on another tab. Offline network emulation does
  not drop an open stream: test 14 suspends its own instance (`NtSuspendProcess` on its handle).

**Measured** (2026-11-30, about 10:30 AM, the game not running, headless Edge, a real instance with the
stand-in; scratch scripts in the T028 notes) [seen]:

| What | Measured | Budget |
| --- | --- | --- |
| The Edge tree's private working set, the Idle view, terminal off | 123.3 MB (8 processes) | - |
| The same, terminal on and quiet | 139.5 MB: **+16 MB** | 40 MB added |
| The same, the scrollback full (two floods of 5,000 lines, `scrollback` 5000) | 164.4 MB: **+41 MB** | 40 MB added: at the line |
| Columns x rows: landscape 1920x1080 / portrait 1080x1920 / a 4K tab 3840x2160 | 67x43 / 95x18 / 67x60 | - |
| A layout forced on a window of the other shape | the forced layout's own size (95x18, 67x43) | - |

Each figure is the second of two readings 10 s apart (Windows' `Win32_PerfFormattedData_PerfProc_Process`
by the tree's pids); the first, taken while Edge still had 12 processes, read 159 / 175 / 254 MB.
**The portrait figures are T108's** (2026-11-30, about 3:40 PM, the game not running, the same way: the band
a quarter of the frame's height, 480 px; with the band of 720 px it was 95x30, and a forced portrait
layout 95x30 too). With the strip of words under the screen (an exit, missing) the portrait screen keeps
10 to 13 rows; in a portrait window 1300 px high the band is 325 px and the terminal 95x11
(`.claude/scbot/notes/T108/NOTES.md`). `test_page_terminal.PortraitBand` pins 95x18 and 67x43.

**The tests.** `test_page_terminal.py` (the stage brief's 15, by number; about 6 minutes, skipped
without Edge but for `TheScenesAreFenced`, `StaticRules` and `Palette`), `test_vendor.py`; and
named changes elsewhere: `test_page_browser.Scene(terminal=True | mode | (mode, code), term_settings=,
env=)` runs the stand-in (`program` the running Python, the lead through `terminal_host.py`), never
a program from the PATH; `terminal_standin.py` gained "Q" (the palette question), "B" (bracketed
paste on) and `SCDASH_STANDIN_KEYS` (every key read, as hex, to a file); `test_page_static.py` holds
the sixteen tokens in `FIXED`/`LIGHT_HALVES`, the probes in `TOKEN_USES`, the vendor stylesheet in
the allowed `href`s, and the wrapper's `.cssText`; `ThemeInTheBrowser`'s `THEME_LINKS` leaves out
xterm.js's stylesheet (`link.term-vendor`) and counts 30 fixed tokens (14 and the sixteen); and in
`test_window_key.InTheBrowser`, test 12 waits for the page's own `enter` (it takes the ticket off the
address itself) and test 14's nonce-less `<style>` drops the nonce the wrapper gives it. `TheScenesAreFenced` shows in a child process that
a Scene runs the stand-in whatever `claude.exe` the PATH holds, and that a `config.json` naming no
program finds none (scdash_testlib's fence), each failing with its fence taken out.
**The fix round of review T103** (2026-11-30) added six classes, one test per finding:
`LateStatus` (F1: 30 letters 200 ms apart, the stream on time and then 300 ms late, every key once;
C: two keys posted past the page's number, so its next one meets a 409 and goes again with the
`expected`), `TakenBack` (F3), `Links` (L: an OSC 8 link the stand-in prints, which xterm.js takes for
a link, clicked: no dialog, no window), `NewRun` (G and I: a new run on a reset screen and modes, and
keys typed while exited never sent; J: keys waiting when End stops the program never sent, and the
late answer of the last key does not set the new run's number; F5: a stream answered in the page,
whose second `reset` follows output in the same piece), `Pieces` (D, E) and `Failures` (H; F6).
Their faults are put in by scripts ahead of the page's own (`FAULTS`: the stream held back, a key's
answer held back or made up as a 503; `DIALOGS`; `served_instead`), never by a change to the page.
`terminal_standin.py` gained "L" (the link).

**Not proven here** (`.claude/scbot/notes/T028/ACCEPTANCE.md` is the walk for the lead and the user):
the real Claude Code in the panel, its first-run set-up, "☃" and "😀" typed (the console host hands
them over on Alt's release), Claude's own colors under the light look, a turned monitor, and whether
the game reads the stick while the dashboard has the keyboard.

## Stage S4-A: the terminal's switch, the service's side (2026-11-30)

`terminal.enabled` is live (what a page gets is in [`STATE.md`](STATE.md), "The terminal",
"The switch"). Built in a worktree (T106) from `main` at `6e396f5`. The page's half (the pop-up's
fourth part, the reload rule, the ticket posted whatever the switch) is stage S4-B, in "The settings
pop-up" below. Since S4-B (review T112's nits) the terminal logs no line of its own for a flip (the
service's "terminal off (was on)" is the one), and On clears the off's reason, so a terminal that is on
and idle no longer says "The terminal was switched off." in its status.

**Who runs where.**

- `Service.term_on` is the switch in force: `terminal.enabled` at the start, then the live look.
  `_page_vars()`, `_service_block()`, `_terminal_route()` and `_settings_in_force()` read it, never
  `self.settings`. `_setup_terminal` makes the stream, the `Terminal` (`enabled=term_on`) and the
  `WindowKey` in every live instance; `_register` registers every terminal route, `enter` and
  `serve_xterm()` at the start, then tells the server the switch (`Server.set_terminal`). The window
  with the game gets the ticket, the drop and the hold whenever the key exists (every live instance).
  A replay makes none of it, as before.
- The live look: `_look_at_theme` judges `config.terminal_switch(obj)` (only `true` is on; a value
  it cannot use is off with `refused`, fixed words, logged as a `config:` note except at the first
  look, where `load_settings`' own note stood for it) and calls `_take_terminal(on, from, refused)`
  after `_take_page`. A missing file gives no judgment (`term` None: the switch stays, said on the
  theme's own "is gone" line); a damaged or unreadable file returns before it. The first look runs
  before the server and `begin()`: `_take_terminal` then sets only `term_on` and the terminal's and
  the stream's switch, and `_register` does the rest from `term_on`.
- `_take_terminal`, when the value differs, in this order both ways: `terminal.switch(on)`, the
  stream's gate (`ByteStream.set_gate`), `term_on`, then `server.set_terminal` and `page_vars`
  replaced whole, the log line (`terminal on (was off)`), `_dirty`. `Server._file` takes one copy of
  `page_vars` and fills `data-terminal` and the nonce from it (a nonce only with `style_nonce` and
  that copy saying `on`); a vendor file is a 404 while `terminal_on` is false (False until told).
- `Terminal.switch(False)`: under its lock `_off`, then `_end_run(WHY_OFF, linger=True)` whatever the
  state, then `stream.new_run()`; a `scdash-terminal-off` thread, started under the lock, runs
  `_finish_end(rec)` (terminal.json with `running` false, then the tree). `switch(True)`: `_off`
  false, `interrupted` dropped (and, when it was pending, `running` false recorded, as the 120 s do),
  `_visit_used` false, published. A switch to the position it is in does nothing; before `begin()`
  only the flags are set. `start`, `stop`, `keys`, `size` answer 503 "the terminal is off" under the
  lock, `_attached` starts nothing, `busy()` says no. `close()` joins every off thread still alive,
  within its one `timeout` (T104's confirming read: quick flips leave more than one).
- `ByteStream.set_gate(open)` writes the flag before it takes the lock (an attach on another thread,
  holding the lock while `admit` runs, then sees it), and closing ends the readers attached now
  (`_ends`). `_join` refuses with 503 while it is closed, and the attach looks at it again after
  `admit`.
- The endpoint: `terminal.enabled` is the fourth `SETTING_KEYS` entry; `setting_value` takes `"on"`
  and `"off"` (400 `enabled must be one of: on, off` otherwise); `_write_setting` stores `True` or
  `False` and compares with `is`; 409 `a replay has no terminal` before any write.
- `_setting_digests` digests the `terminal` group without `enabled`, and skips it when nothing else
  is left, so neither a flip nor the pop-up making a group that holds only the switch logs "a restart
  is needed".
- `status`: `_terminal_status` gives `enabled` (the switch), `from`, `window_key` and `refused` (when
  `from` is "refused") in front of `Terminal.info()`; `scdash.py`'s `_terminal_words` is the one
  formatter of the `Terminal` line. `open` passes a ticket function whenever the instance's status
  says `terminal.window_key` true.
- The brief's defaults: `terminal.brief` `"prompts/SCBOT-DASHBOARD.md"`, `terminal.DEFAULT_NOTE`
  naming it (`config.example.json` too).

**Decisions made in the build** (none of them changes what the design says a user sees):
`Terminal(enabled=)`; `switch(True)` also writes `running` false when it drops a pending
`interrupted` (otherwise a service started off with a cut-off run, then turned on, kept
`running` true on disk until a run started); `settings["terminal.enabled"]` in the answer is `"on"`
only in a live instance (a replay runs no terminal, whatever `--terminal` lays out); the missing
file's line is the theme's own "is gone" line with "; the terminal stays on" (or off) at its end, so
one line says it (`test_wiring.ThemeLive` counts those lines); the off thread is started under the
terminal's lock (the design: outside it), so `close()` never meets one it cannot join, and it
writes nothing until the lock is let go; the tests' instances run in this process (real server,
real stand-in in a pseudo-console) rather than through `terminal_host.py` processes, so a test can
read `term_on`, the terminal's state and the log directly. T104's second optional point (off
before `begin()` clears `interrupted`, and `begin()` sets it again) needs nothing here: before
`begin()` nothing is read yet, so there is nothing to clear; `begin()` sets it from the file and an
On drops it.

**The tests.** `tests/test_terminal_switch.py` (the design's 1 to 13b but 13, which is
`test_cli.TerminalLine` and `test_cli.StatusOfInstances`; instances in this process
with a config.json the test writes, the stand-in as the program; the rules alone with
`test_terminal_service.FakeSession`; `SlowSession` stops in 3 s; `StreamGate` holds a request inside
`admit`). Changed on purpose: `test_terminal_service.Off.test_off_every_endpoint_refuses_after_the_guard`
(was `..._is_absent`: 403 without the key, 503 with it); `test_window_key.OffAndReplay.test_13_off`
(T083's M46, W1, R10: the key, ticket, drop and hold exist, vendor routes registered, 404 and no
nonce while off; the replay test unchanged) and `VendorFiles.server` (`set_terminal(True)`);
`test_open.TicketThroughOpen.test_with_the_terminal_off_the_address_carries_a_ticket_all_the_same`
(T083's P2) and the two `Opening` tests that pinned the command line (the address before `#t=`);
`test_window_game.TicketWithTheGame.test_with_the_terminal_off_the_window_carries_one_all_the_same`
(W1) and `Opening`'s command-line test (the same); `test_wiring.SettingsEndpoint` (the 400's key list
and the answer's fourth setting).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-30: each rule taken
out of a scratch copy of the worktree and the tests run there; `.claude/scbot/notes/T106/mutate.py`
and `mutations.txt`]:

| Rule | Taken out | Fails |
| --- | --- | --- |
| The look takes the switch (test 1) | `_take_terminal` not called | `OnAndOff.test_1` |
| No program running while off (test 2) | `switch(False)` leaves the run; the stream's gate not closed; the vendor files served; the nonce from `style_nonce` alone | `OnAndOff.test_2` (each) |
| A new conversation after off, on (test 3) | no `_visit_used` reset; off ends only a current run (`exited`, `failed` left); On keeps `interrupted` | `test_3_off_then_on...`; `test_3_from_a_standin_that_exited...`, `test_3_from_a_failed_start`; `test_3_on_lets_a_cut_off_run_go...` |
| Off writes `running` false first (test 4) | the off thread only ends the tree | `test_4`, `test_2` |
| The gate inside the terminal's lock (test 5) | `start`, `keys` not refused; the autostart while off | `TerminalAlone.test_5_off_refuses...`, `test_5_keys...` |
| Never ended under the caller's lock (test 5) | `switch` joins its off thread | `test_5_off_returns_at_once...`, `SlowStop` |
| `close()` joins every off thread (test 5) | no join; only the newest joined | `test_5_close_joins...`, `SlowStop`; `test_5_close_joins...` |
| The gate at the attach (test 6) | not looked at after `admit`; not refused at `_join` | `StreamGate` (one each) |
| `busy()` no while off (test 7) | `_off` ignored | `test_7_busy...`, `HoldWhileOff` |
| The same value by `is` (test 8) | `==` (a stored `1` is `true`) | `Endpoint.test_8_a_value_that_is_not_true_or_false...` |
| 409 in a replay (test 9) | not refused | `Endpoint.test_9_a_replay...` |
| The order in `_take_terminal` (test 10) | `page_vars` before `term_on` | `test_10_the_live_look_by_hand`, `test_10_the_endpoint_each_way...` |
| A missing file changes nothing; a refused value is off (test 10) | missing turns it off; a refused value on | `test_10_a_damaged_or_deleted...`; `test_10_the_live_look_by_hand` |
| The first look before the server (test 10) | `_take_terminal` needs the server | `test_10_a_start_with_enabled_true...` (run 1 missed it: the exception at the first look is caught by the look and logged, and `_register` then sets the same server state from `term_on`; the test now asserts no "error in" in the log) |
| The restart notice (test 11) | `enabled` digested; an empty remainder digested | both `test_11`; `test_11_the_endpoint_making_a_group...` |
| `enter` whatever the switch (test 12) | `enter` gated; `open`'s ticket only with the switch on; the hold not given while off | `test_12`; `test_open.TicketThroughOpen`; `test_window_key.OffAndReplay.test_13_off` |
| The `Terminal` line (test 13) | the processes clause dropped | `test_cli.TerminalLine` |
| The brief's defaults (13b) | `brief` back to `SCBOT.md` | `BriefDefaults` (both) |

Deliberately not caught alone: the route's own check (`_terminal_route` while off), since the
terminal's check under its lock gives the same 503 (the design: "this one only saves the work").
Run 1: 32 mutations, 30 caught as expected, one wrongly expected redundant (the terminal's own key
check: `TerminalAlone` calls `keys` directly, so it is caught), one not caught (M25, above). Run 2 (the three again, after the test's fix and with test 13 moved to `test_cli.py`): all three caught; the control (no change) passed both times.

**Measured** (test 14) [seen 2026-11-30]: live instances with the terminal off, `main` at `6e396f5` beside this
tree, each started with `scdash.py run` on a temporary data folder and an empty log, one page reading
`/api/stream`, figures from `/api/status` 20 s after the start and 300 s later, the game not running
(`.claude/scbot/notes/T106/idle.py`). Three of each side at once: private working set 26.28, 26.36,
26.45 MB before and 26.65, 26.64, 26.56 MB after (+0.26 MB on average, within the design's 1 MB);
CPU over the 300 s 0.15, 0.15, 0.11 s before and 0.12, 0.08, 0.06 s after, so the terminal's timer
thread, asleep with nothing due, adds nothing measurable. A first run with one of each read 28.81
against 30.06 MB (+1.25 MB), both sides about 2.5 MB above the three-each run: two single processes
differ by that much on their own, as stage 4b-B's measurement found.

**Not proven here:** the page's reload and the pop-up (S4-B); the real window and the real Claude
Code (the user's checks in the design); whether a conversation in which nothing was typed is listed
in Claude Code's `/resume`.

## Stage 6 in the service (stage 6b-B, 2026-11-29)

The service holds the game's telemetry stream through `scdash/readouts.py`, and the
page's message carries what it reads (`board.readouts`, the seat in the view rules and the
strip, Combat's `telemetry`; [`STATE.md`](STATE.md), "`readouts`"). With the stream off, unannounced,
refused or gone, the service does what it does without one: no connection, no error, no extra write.

### How the stream reaches the page (plan T1009 stage S7, 2026-12-19)

CIG's Star Citizen SDK is the one way in, for this service and for the force feedback service
(`../ffb/AGENTS.md`). Nothing in Python opens a connection to the game, speaks the stream's protocol,
decodes a message or takes the passphrase: `tests/test_telemetry_static.py` holds every module of both
services to that, and to starting the bridge in one place only.

**The passphrase and the game's files.** The game keeps it in its settings file (`attributes.xml`), beside
the telemetry switches and the graphics settings this code does read, so the file's bytes pass through
Python for as long as one read takes. `telemetry_auth.py` is the one module that opens and parses that file
(rule 6 of the static test): `read_switches` for the gate, and `read_profile(live, names, prefixes)` for the
stats panel's settings line and the frame reports' settings. Both give the attributes named and nothing
else; the parse builds no tree, an attribute with `passphrase` in its name is never given, and a read leaves
nothing of the rest in the process, a half-written file included (the canary tests: `test_telemetry_auth`,
`test_sysstats`, `test_frames`; review T1057 F1, T1060: until Dec 19, 2026 the stats sampler held the whole
file). A new reader of that file goes through `read_profile`.

1. **The game** serves the stream on this PC (port 2942 unless the game is told another) when its Game
   Telemetry option is on, to a client that sends the passphrase the game keeps in its saved profile.
2. **The bridge**, `../scsdk/bin/scbridge.exe` (ours, built from source on CIG's client crate at the
   pinned commit: `../scsdk/bridge/AGENTS.md`), reads that passphrase from the game's files under the
   folder it is handed (`--live`), connects to 127.0.0.1 and prints JSON lines: `hello`, `status`,
   `contract`, and a `frame` for each one the game sends. The service's reader asks for CIG's field
   catalog with each frame (`--fields text`).
3. **`telemetry_sdk.SdkReader`** runs it as a child process, only while the gate is open (below) and only
   after `check_program` passes: the program is there with a readable `build.json` beside it, its SHA-256
   is the one `build.json` gives, and its commit is the pin in `../scsdk/sdk_manifest.json`. A thread reads
   the lines and keeps the newest frame; nothing is worked out there.
4. **`telemetry_layout.Layout`**, made from the line `scbridge layout` prints, turns a printed frame into
   the sparse tree the readings are written against (`sparse()`: a field at its default absent, an enum by
   its short name, a float at a 32-bit float's precision), and **`telemetry_readings.Readings`** turns that
   tree into plain readings by its one table. Both run in the caller's thread, once per new frame.
5. **`readouts.Readouts`** is asked once a second (`sample()`): `clean()` builds the whitelist model from the
   readings, with 5.0's own fields and the tracked contract beside them (`fields()`, `contract()`).
6. **The service's turn** (`_readouts_turn`) keeps the model as a board input, and `board.build` puts it in
   the page's message as `readouts`, which `web/app.js` draws. The session recorder takes its readings from
   the same snapshot (`Readouts.readings()`).

There is no second reader and no fallback: with no bridge that may run, the condition is `no bridge`
and the page is the one without a stream. After an update of the SDK or a fresh checkout, `python
tools/scsdk.py build` makes the bridge again.

**The frames.** The game sends one about every 50 ms, whatever its frame rate. A frame's `sequence` rises by
1 for each frame the game *builds* (CIG's proto, `FrameHeader.sequence`), so the numbers step over the
frames that were built and not sent, and two clients are sent different ones **[seen 2026-12-19: 57,253
frames in one capture, 50 ms apart at the median, never more than 5 built frames from one sent to the next;
the last number 139,121, beside 139,120 frames rendered in that run's frame capture]**. The bridge's `gap`,
and the reader's `gap_total`, count those built and unsent frames: the stream's normal sampling, not loss,
which is why `scdash.py status` does not print the count. Whether an event on an unsent frame comes with
a later one is not known.

### The service's side

Built in stage 6b-B (T031) from `.claude/scbot/notes/T029/briefs/6b-B.brief.md`; 5.0's second way in is
plan T981's stage A4, the bridge plan T1009's S4a (`.claude/scbot/notes/T1009/PLAN.md` 4.3 to 4.6; all
git-ignored).

**The object's life.** `Service(..., readouts=None)`: a test hands one in; otherwise
`_setup_readouts` makes a `readouts.Readouts` only when the mode is live, `telemetry.enabled` is
true (the default; `config.example.json` explains it) and a log is followed, with the log's folder as
the game's folder (`Readouts(live_dir=...)`), never `config.default_live()`. The program file the gate
asks for is `<the followed log's folder>/Bin64/<the name of game_process>` (LIVE\Bin64\StarCitizen.exe
for the real service; `_ro_exe`), never `settings["live"]`. It is never opened: **the gate asks that it
exists** (one stat; below), and a test instance has no such file, so none starts the bridge by itself.
**The switch fails closed** (`config.telemetry_setting`, the user's decision of 2026-11-29): a
`telemetry` that is not an object, a key in it other than `enabled`, `capture`, `texts` and an old
file's `source` (a misspelling), a value of the first three that is not true or false, or a
`config.json` that cannot be read or is damaged at the start gives
`{"enabled": false, "refused": <fixed words>}`; `load_settings` judges the block alone (its loop
skips the key) and adds no note. The service logs the words once, at its start (`WARNING
telemetry: not read (...)`), and `status` gives them as `detail` ("off: ..."). Every other setting
still takes its default in those cases. A `config.json` that becomes readable later leaves the
stream off until a restart. `telemetry.source`, which chose between two readers until stage S7, is
accepted with any value and not read.
With none made, `_ro_why_off` is `"config"`, `"replay"` or `"no log"`. The start-up sweep covers
`data/telemetry` too (when it is not a link). `_run` starts the reader once the server listens, before
the loop (`_start_readouts`, two log lines: the source, and that it is on), stops it right after
`_closing` is set (never blocks; the bridge ends once its input is closed) and joins
it after the last save, for at most `READOUTS_JOIN_SECONDS` (2 s; a thread still alive then is one
warning, and the stop goes on). Neither is called under the lock. A `Service` driven in process
(`start_reading()`, `tick()`) never starts it.

**Each turn** (`_readouts_turn`, under the lock, after the turn's read and before a catch-up's
early return, one guarded step: an exception is `_error("the stream's readings")` and the model
None):

1. **The gate** (`_ro_gate`, the one rule the turn and `status` use): open only when the game
   process runs, the log's current session announced the stream (`state.stream`), that
   session began after the game process appeared (`follower.sessions > _ro_base`, set in
   `_game_appeared`; None for a service started with the game running, when the log read from
   the top counts), and the program file exists (`os.path.isfile(_ro_exe)`, made only when the
   other three hold: about once a second while the game runs). With no game the log is not
   followed, so `state.stream` is the last session's announcement until a poll sees the log
   emptied: without the third condition the gate would open on it the moment a new game process
   appears. Shut, `allow(False, None)`: `Readouts.allow` keeps an earlier port, so
   `allow(True, ...)` is never called without this session's port. Shut for want of the program
   file, the condition is `no program file` (the word was `no layout` until
   T1060: our own reader, gone since stage S7, took the stream's layout from that file), with the detail "the game's program is not in Bin64 beside its log".
   **5.0's second way in** (plan T981 stage A4, and the lead's ruling of 2026-12-18 in plan T1009; not
   used on the first LIVE session, whose log announced the service at start-up as 4.10's did [seen, Dec
   18; this PC has the old environment variable set]): with no announcement this run, the gate also
   opens when the game's side as last read (`_ro_side`, from `Readouts.game_side()`, below) says Game
   Telemetry is not off (`enabled` not False) and that the bridge may run (`built`: it passes
   `check_program`), and the program file exists (`_ro_side_port`); the port is the game's side's own
   (`user.cfg`'s `grpc.client.server.port` or the environment's `GRPC_CLIENT_SERVER_PORT`), else 2942
   (`READOUTS_DEFAULT_PORT`). Whether there is a passphrase is not asked here: the bridge looks for it, and
   its `no-passphrase` is the condition `refused`. With no announcement and `enabled` False the gate is
   shut with the condition `off in game` (detail "the game's side says Game Telemetry is off"); with the
   bridge not built it stays `not announced`, its detail "CIG's bridge is not built". The game's side
   is read by `_ro_side_turn` before the gate, only while the game runs and the gate was shut on
   the last turn, at most every `READOUTS_SIDE_SECONDS` (5 s); with no game it is dropped. Each
   value is checked again (`_side_words`: flags True, False or None, the port 1024 to 65535, the
   profile one of three words, `built` True or False), so nothing else can reach `status` or the log.
   The switches come from `telemetry_auth.read_switches`, which keeps the values of the four switches
   and the port and nothing else of the game's files, and opens a file only when `os.stat` shows it changed
   since its last kept read in this process (R16, plan T981 section 15); `built` is
   `Readouts.bridge_built()`, made again when the program's, `build.json`'s or the manifest's size or
   write time moved. A stand-in reader without `game_side()` gives the log's way alone.
   **5.0's log lines** [read on PTU build 13461600; none of them was in the first LIVE session's log,
   which had `<GameTelemetry> New telemetry passphrase made`, `Using the local services server started
   at launch` and `Client connected` [seen, Dec 18]]: `events.py` reads "Local services server
   is running on <address>" and "... listens on <address>: other computers ..." wherever a timed
   line holds the phrase (their tag and prefix are not known: `LocalLinesReader` hands such a line
   to the record layer as a level-less line that starts with `LOCAL_PREFIX`; one bytes search over
   each batch of lines); the address is 127.0.0.1, localhost, 0.0.0.0, `[::]` or `[::1]` and a
   port, or a bare port, 1024 to 65535, then nothing, a colon and words, or bracketed words. It
   makes `stream_announced` with `late_ok` true, which `state.py` takes after the start-up block
   too (the newest wins); "Local services server stopped" makes `stream_stopped`, which clears
   `state.stream`. 4.10's line keeps its start-up-only rule. The `timeline` over the largest log
   backup (8.8 MB) took 0.277 s against 0.272 s before (median of 10 runs each, A4, Dec 18); the
   line reader alone about 6 ms more on that file.
2. `nudge()` on the turn the log first says `in_game` (the stream is said to be silent until the
   spawn [ref], and the reader may be on its once-a-minute step).
3. `sample()`, every turn. The model is kept in `_ro_model`, replaced, never changed in place;
   when it changes `_ro_version` moves (it is the last of `_board_inputs()`) and the turn is
   dirty. It goes to `board.build` (`_build_board`) and to `board.pick` (`_api_view`, which uses
   the model the last turn left: only the loop samples) and nowhere else: it holds the vehicle's
   class text.
4. Two counters for `status`: turns whose model was stale (`stale_turns`), and models gone while
   the gate stayed open (`lost`).
5. The condition (`_ro_condition_of`, from the gate and the model, never from the stream's own
   state): `off`, `idle`, `not announced`, `no program file` (beside the log), `streaming` (a
   model, stale included), `no bridge` (the gate open and the reader's state of that name, its reason
   `not built`, `hash differs`, `pin differs`, `no layout` or `exits`: three exits inside a minute, after
   which it is tried once every 5 minutes until a run has lasted a minute), `refused` (the reader's state `refused`: the game refused the
   passphrase, wants one and none was found, or asked to slow down), `off in game` (the reader's state
   `off in game`, or the gate's own, above), `waiting`. The cautions (plan T981 5.6, `_ro_caution_turn`):
   one WARNING line each per run of the game, `telemetry: caution: the game's Trigger Actions option is on` (`triggers` True) and
   `telemetry: caution: the game's local services accept other computers` (`external` True), from
   the game's side as the gate last read it. A change is one INFO line in
   `service.log` (`telemetry: <word> (port N; <the service's detail or the reader's own reason>)`),
   at most `READOUTS_LOG_LINES` (20) for one run of the game (counted afresh in `_game_appeared`),
   then one line saying no more are logged. Never a reading value; the reason is the reader's own
   words and numbers, and is not quoted while the reader's state is still `idle` (`_ro_reason`: on
   the turn that opens the gate the reader has not taken it up yet, and its reason is "game not
   running"; the review T077, F1). The condition starts as `idle`, so a first turn with no game
   logs nothing: that turn runs after the first message, and `test_replay` counts the log's lines
   at that message (the review T077, A: it failed once in a whole-suite run). With the game running
   at the start, the first turn's line comes before the first message (the turn's step runs
   before its publish).
6. The bridge's lines (`_ro_bridge_turn`): one INFO line for each start and each exit of the bridge (its
   `starts` and `exits` moving), at most `READOUTS_BRIDGE_LINES` (20) for one run of the game. Counts
   and fixed words only.

**The save rule.** `_publish` sets `_unsaved` only when the new `state` dict differs from
`_last_state` (about 0.004 ms): a message that differs in a reading, the board or the clock alone
no longer makes `state.json` be written every `state_save_seconds`. A change of the user block
asks for its save itself (`_change_user`).

**`status`'s `telemetry` block** (`{enabled, why_off, announced, port, condition, detail,
stale_turns, lost, reader, source}`, and `game_side` once the game's side is known;
[`STATE.md`](STATE.md), the `GET /api/status` row): `port` is the one
this session's log announced (or, opened by the game's side, the gate's), `reader` the reader's own status nested whole (its own `port` is
None until set, so merged flat it would hide the log's). `detail` is the service's own fixed words
on why, else null (`_ro_detail`): a refused setting; "the log's announcement is from before this
run of the game" (`not announced` also covers that case, which otherwise read as if the launcher
variable were unset: T077, F2); "the game's program is not in Bin64 beside its log". `scdash.py status` prints
it as one line (`_telemetry_words`): `Telemetry streaming on port 2942`, `waiting: connect` (the
reader's own reason: nothing answers on the port), `waiting on port 2942: connected` (no
frame yet), `not announced by the game this
session[: <detail>]`, `off in config.json (telemetry.enabled is false)`, `off: <detail>`, `not in
a replay`, `no program file: <detail>`, `no bridge: CIG's bridge cannot
run: <reason>`, `Telemetry refused on port N: <the reader's reason>` and `Telemetry off in the game's
options`. Under the line come one `  Caution   <words>` line for each caution the block's `game_side` holds, then
`  Source    sdk (CIG's bridge feeds the page)` and `  Bridge    <state>; sdk <tag>; frames N; exits N`
(`_telemetry_source_words`). `game_side` is the gate's last read
(`{enabled, port, external, triggers, debug, profile, built}`, fixed words and numbers), absent until
the game's side is known (a stand-in reader, a replay, no game yet). `source` and the reader's
`telemetry_source` are always `sdk` (the keys stay from when there were two readers); the reader's
`bridge` is the `SdkReader`'s own status: state, reason, the `hello` line's words (`sdk_tag` among them),
`frames`, `gap_total` ("The frames", above), `starts`, `exits`, `bridge_lines`, `bridge_log` and the rest.
The passphrase is in no part of it: it never enters this process.

**The gate's residuals**, as they are: a service started in the moment between the game
process's creation and its emptying the log reads the old log from the top and takes its
announcement for a turn or two; and if the process check once misses a running game, the gate
stays shut until the game is started again (the game "appears" again while the same session
goes on, and only a session the follower starts after that counts). When the game empties
`Game.log` relative to its process's creation is not known [verify].

**For tests** (`tests/test_service_helpers.py`): `PlayedStream(folder, process)`, the game's
stream for one test instance: `tests/played_bridge.py`, a stand-in for the bridge, put where a fenced
instance looks for its program (`<data>/telemetry/`, `service.FENCED_BRIDGE`) by `stream_lib.Bridge`
with the `build.json` its check wants; an empty program file at `<folder>/Bin64/<process>`; `line()`
and `announce(log)` for the log. `seat(**readings)` (test_readouts' `ship_msg` keywords), `foot()`,
`silent()` / `resume()` (connected and sending nothing), `close()` / `reopen()` (the game's server gone
and back, as the bridge says it), `connections`, `starts`; `program=False` writes no program file. The
stand-in prints lines as the real one does and opens no connection. `stream_lib.py` holds the invented
layout and prints a frame from a dict by field name. **A seat that names no fuel carries hydrogen while
the engines are on** (`test_readouts.FUEL_RUNNING`) and 0 with them off, as the game sends it: with them
on a 0 is an empty tank, whose red alert box takes about 150 px from the view (on Dec 19, 2026 it failed
18 layout tests, T1061). `test_readouts_service.TheOrdinarySeat` holds `seat()`, `foot()` and
`stream_lib.snapshot` to lighting no warning, so a new warning that they light fails there first.
`STREAM_BALANCE` and `STREAM_SPEED` are values
chance cannot put in a file. The stream's speed is a 32-bit float that the layout's `sparse()` rounds to
7 significant digits, so a test speed has 7 (the brief's 271,828,182 arrives as 271,828,200).

**Rules the code keeps, with the test that fails without each** [seen 2026-11-29: each mutation
made alone in a scratch copy of this folder, its tests run there and failing; the unmutated copy
passes; the script and its output are in `.claude/scbot/notes/T031/`]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| The gate needs the announcement | the gate opened without it | `TheGate.test_no_gate_before_the_announcement_then_its_port` |
| The announcement must come after the game appeared | the third condition removed | `TheGate.test_the_last_sessions_announcement_never_opens_the_gate_and_the_next_ones_does` |
| No reader in a replay | the replay branch removed | `TheGate.test_no_reader_in_a_replay_or_with_the_setting_off` |
| The program file beside the log | taken from `config.default_live()`; from `settings["live"]` | `TheGate.test_the_program_file_is_beside_the_followed_log` (both) |
| A reading never saves the state | `_unsaved` set by a model change; `_publish` setting it on every message | `TheSaveRule` (both) |
| The model is a board input | the version left out of `_board_inputs` | `TheBoardInputs` (both tests) |
| The pick and the build get the model | `pick` given None; `build` given None | `ThePick`; `TheMessage`, `TheBoardInputs` |
| No reading in `status` | the balance added | `StatusAndLog.test_status_and_the_log_hold_no_reading_and_name_both_ports` |
| The reader's status nested | merged flat (its `port` over the log's) | the same |
| Stop and join outside the lock, the join bounded | `stop()` under the lock; `join()` under it; the join 10 s | `TheStop` (each) |
| `data/telemetry` swept | its sweep removed | `Sweep.test_the_start_sweeps_data_telemetry` |
| The gate set while catching up | the turn's step after the early return | `TheGate.test_the_gate_is_set_on_the_turns_of_a_catch_up` |
| One nudge at `in_game` | no nudge | `TheGate.test_one_nudge_when_the_log_reaches_the_game_world` |
| 20 condition lines a run of the game, then one | counted for the whole life; no cap | `StatusAndLog.test_thirty_flips_log_twenty_one_lines_and_a_new_run_of_the_game_logs_again` (each) |
| An error drops the model | the old model kept | `TheMessage.test_an_exception_in_the_turn_drops_the_model_and_the_turn_goes_on` |

**Added in the fix round** (T031 fix 1, after the review T077; the review's own mutations that
survived the stage's tests, and one for each fix) [seen 2026-11-29, the same way; the script and
its output are in `.claude/scbot/notes/T031/fix1/`]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| No save for a message that differs outside the state, with no model too | the old rule kept while there is no model (T077 R2d) | `TheSaveRule.test_with_no_model_a_message_that_differs_outside_the_state_saves_nothing` |
| A nudge each time the log reaches the game world | one nudge in the service's life (M26) | `TheGate.test_a_nudge_again_when_a_later_session_reaches_the_game_world` |
| The condition is never the socket's state | connected counted as streaming (M46) | `StatusAndLog.test_the_condition_is_never_the_socket_s_state` |
| No reading in the turn's error line | the model in it (M44) | `TheMessage.test_an_exception_in_the_turn_drops_the_model_and_the_turn_goes_on` |
| A pick takes the last turn's model | the pick samples (M34) | `ThePick` |
| Nothing swept through a junction | the link check of the sweep removed (M29) | `Sweep.test_the_start_sweeps_nothing_through_a_junction` |
| Stop first, the last save, then the join | the join before the save (M20); the stop after it (M21) | `TheStop.test_stop_first_then_the_last_save_then_the_join` (both) |
| The join waits | a join of 0 s (M39) | `TheStop.test_the_join_waits_for_a_reader_that_ends_soon` |
| The two counters | `lost` for any model gone (M10); `stale_turns` for any model (M10b) | `StatusAndLog.test_the_two_counters_count_what_they_say` (both) |
| No reader started in process | started when the `Service` is made (M18) | the same |
| No first `idle` line (A) | the condition starting as None | `StatusAndLog.test_a_first_turn_without_the_game_logs_nothing`, `test_every_condition_word_once` |
| The switch fails closed (C) | a damaged file on; an unknown key, a non-bool `enabled`, a block that is not an object taken; the generic note back; no log line; no `detail` | `TheSwitch` (each) |
| The gate looks for the program file (D) | the stat removed | `TheGate.test_no_program_file_no_gate` (and `NoProgramFileOrOff`, end to end) |
| No stale reason (F1) | quoted while the reader is `idle`: the log line; the status line | `StatusAndLog.test_the_turn_that_opens_the_gate_quotes_no_reason_the_reader_gave_while_shut`; `StatusLine` |
| An early announcement said (F2) | no `detail` for it | `TheGate.test_an_announcement_from_before_the_game_says_so`, `test_every_condition_word_once` |

`TheStop`'s limit (F4): the brief's "at most 2.5 s longer than without a reader" left 0.5 s for
everything but the 2 s join, which a loaded machine can take by itself. The test now checks that
the join was given `READOUTS_JOIN_SECONDS` and waited no longer than that and 0.5 s, and that the
rest of the stop cost at most 1.5 s more than a stop without a reader.

**The end-to-end runs** (`EndToEnd`, `NoProgramFileOrOff`: a background instance with the real reader over
`PlayedStream`'s stand-in bridge) hold the page to these limits: after `silent()` the block is `stale`
within 6 s and gone within 16 s; after `resume()` it is fresh within 4 s; after `close()` it is gone within
4 s with no stale step; after `reopen()` it comes back. With no program file, with `telemetry.enabled`
false and with a `config.json` damaged at the start, no bridge is started.

### The bridge in the service (plan T1009 stage S4a, 2026-12-18; the one reader since S7)

- **The capture** (`telemetry.capture`, `config.telemetry_capture`; default false): the bridge records each
  frame it prints to a file under `<data>/telemetry/capture/`, in CIG's capture format, at most 512 MB a
  file (`telemetry_sdk.CAPTURE_MAX`). Each start of the bridge has a file of its own, named by that start's
  UTC time (`<yyyymmdd-hhmmss>.sctlm`), so a new launch of the game does not write over the last one
  (before 2026-12-19 one name served a whole run of the service). The folder is made by the service, with no
  link on the way; the service deletes nothing there. A capture holds everything the stream sends, the
  user's handle and balance too: it stays on this PC and out of every tracked file. `scbridge dump --capture
  FILE` prints one as the bridge's lines.
- **The old captures.** Two files of our own older format (`SCDTLM1`, `<data>/telemetry/capture-*.sctlm`, Nov
  27, 2026) are the user's data: nothing reads them any more, and nothing deletes them. The tag
  `own-telemetry-reader` has the code that reads them.
- **The `SdkReader`'s check** (R-S2; review T1057 F2, T1060, 2026-12-19): asked before every start of the
  bridge. A pass (`check_program` and the `layout` call) holds while the program, `build.json` and the
  manifest keep their size and write time (`telemetry_sdk.files_key`), so a pin or a build that moves under
  a running service stops the next start, not the bridge that runs. A failure is never kept: check and
  layout are made again every `CHECK_S` (5 s) while the gate is open, so a program locked for a moment or a
  slow `layout` call at the game's start costs seconds. `Readouts.bridge_built()` follows the same rule.
- **The `SdkReader`'s lifetime** (R-P3, review T1022, built as T1028): after a fresh check and `layout` call
  (up to 5 s) the run loop goes round again, so a `stop()` or a gate shut during that call starts no
  `run`; a `start()` right after a `stop()` joins the old run thread before its first start, so two
  bridges of ours are never alive; a changed port restarts a running bridge once; a bridge that does not
  end within 3 s of its input closing is killed. An unexpected exit is followed by a new start 5 s later.
- **The exit rule** (plan T1009 4.3; review T1057 F3, T1060, 2026-12-19): the third unexpected exit inside 60 s
  is `no bridge` / `exits`, and from then on the bridge gets one try every 300 s. Only a run that lasted
  `RUN_GOOD_S` (60 s) clears the count, not `connected`: a bridge that connects and dies each time was
  started every 5 s for ever and never said so. An exit is the bridge's process ending while the gate is
  open. A stream the game cuts (its server restarts, a loading screen) is a `disconnected` line: the bridge
  lives on and connects again by itself, and nothing is counted. The gate shut and open again (the next run
  of the game), or a bridge built anew, gets its own try at once; with the count not cleared, one exit there is `exits` again.
- **A bridge never outlives its service** (T1060, review T1057 F4): on Windows each child the reader starts is
  put in a job object that ends it with this process (`SdkReader._hold`; `winutil.kill_on_close_job`,
  `hold_in_job`), one job for each run of the reader's thread. The closed stdin still ends the real
  bridge at once in every ordinary case; the job is for one that hangs while the service stops (the stop
  waits `READOUTS_JOIN_SECONDS`, 2 s, which is under the reader's 3 s before its own kill; the force
  feedback service does not wait at all), crashes or is killed. A job that cannot be made or joined is one
  WARNING in the service's log and changes nothing else. Between the start and the call that puts it in the
  job the bridge is for a moment in none.
- **What `status` keeps of its stderr** (the lead's ruling on T1022 F4): of each line only
  `telemetry_sdk.log_word`'s words, its level, its target and the gRPC code's name when the line carries
  one (`WARN sc_telemetry_client::stream Unauthenticated`), each from a closed set (`LOG_LEVELS`,
  `LOG_TARGETS`, `GRPC_CODES`; `other` for a line of no such shape), the last 5 in `bridge_log`, and the
  count of the lines in `bridge_lines`; never the message, whose text can be the game's. `_spawn` refuses a
  command outside `BRIDGE_COMMANDS`.
- **The tests' fence**: under `SCDASH_TEST_NO_GAME` a reader the service makes gets `FENCED_BRIDGE` (a name in
  the data folder's `telemetry/` that only a test puts anything at) as its program, so by itself it sits
  at `no bridge` / `not built` and starts nothing, with one start-up WARNING ("... the stream's bridge is
  never started (the tests' fence)"). A test that needs a bridge hands a `Readouts` in with a fake one
  (`bridge=`: `program`, `build`, `manifest`, `popen`, `waiter`), or uses `PlayedStream`.

Tests, each by `python -m unittest discover -s dashboard/tests -p "<file>"`: `test_telemetry_static.py` (what
the sources of both services may not do: name a call that makes the game act, start the bridge outside
`SdkReader._spawn`, import a network module in a telemetry file, name the place of the passphrase),
`test_telemetry_sdk.py` (the reader over a fake bridge), `test_telemetry_layout.py` and
`test_telemetry_readings.py` (the sparse tree and the table, held to frames our old decoder gave, kept in
`telemetry_sparse_golden.json`), `test_telemetry_auth.py` (the switches), `test_readouts*.py` (the model, the
gate, the service) and `test_telemetry_bridge_dump.py` (the tests' own printing, `stream_lib.printed`, held
frame by frame to the real `scbridge dump`; it skips, saying why, unless `scsdk/bin/scbridge.exe` passes
`check_program`). `tests/wire_lib.py` writes the protobuf captures this and `test_readouts_fields.EndToEnd` feed
the real programs; nothing in the dashboard itself reads or writes protobuf. The bridge's own tests are Rust's
(`../scsdk/bridge/AGENTS.md`, *Running*).

The cost of the stream in this service (processor time, memory) was measured on 2026-11-29 with our
old reader alone; it has not been measured with the bridge **[verify]**.

### The whole frame in the model (plan T1049 stage EM, 2026-12-19)

`telemetry_readings.TABLE` names every field of 5.0's frame but the repeated messages (the weapons list, the
place's hierarchy, the events), the tracked contract, the frame's game clock, the record ids, the force feedback
part and the four private paths; `readouts._stage_e` makes the model's keys of it ([`STATE.md`](STATE.md), "Stage
EM's keys"). They are read by the band's two rows, by the alerts, and by the models of the Ship, Me and Game pages
and of the views' `free` (`views.ship_status`, `me_status`, `game_status`; `STATE.md`, "The status pages"). All of it
moves once a second, with `sample()`.

- **A field that becomes a reading leaves `other`.** Before adding an entry to the table, look for who reads the
  field there: `../ffb/scffb/model.py` reads `atmospheric_density` from `other` and takes a missing one for 0.0 (no
  air), so that entry has the rule `in_other` and stays in both. `test_readouts_all.py`
  (`test_the_force_feedback_services_density_is_the_frames`) runs that service's own model over a built frame.
- **The warnings:** `readouts.LIMITS` is the one table of the limits, for the alerts and for the pages' tones
  (`level`); `Warnings` holds the timing (three samples on, five off; the missile one and three).
- **A fuel of 0 is an empty tank only while the engines' power is on** (`readouts._tank`, both tanks): with it off 5.0
  reads hydrogen at 0 in every frame [seen, Dec 19], so a 0 then is "not known" and raises nothing.
- **`g_limit` is the peak G endured** [CIG's proto], not a limit: the reading's name is kept for the old recordings,
  `scdash.py last` prints it under that name, and the model's key is `g_peak`.
- **The recordings** hold the heart rate, the network rates, the server's times and the rest under names of their
  own; those made before Dec 19 have them under `o.` names (`o.actor.vitals.heart_rate` is `heart_rate_bpm`).
- **The cost** [seen, Dec 19, on the capture's own seated frames, the game closed]: `Readings.build` 0.21 ms a frame
  (0.14 before), `clean()` 0.08 ms (0.03), a recording's `tel` lines 55 % smaller; `board.build` at most 1.65 ms at the
  median on a full invented model (Cargo; 0.83 before).

Tests: `test_readouts_all.py` (the whole sets of the model's keys are pinned there), `test_views_status.py`,
`test_alerts_stream.py`, and `test_recordcheck_doors.py` (toggle A's check in 5.0's words).

## The rig's inputs (stage M2, 2026-12-02; the HID backend, stage H1, the same day)

The operator part of the band's coming `MODE` cell (guns, missile, scan, mining, salvage), read from
the rig's own controls, as the user chose (the mode design's Q1): read only, shown only after
a press in the current seat, cleared at a seat change, marked not yet checked (until the user's
flight of 2026-12-03: `operatormode.CHECKED`). Built in a worktree
(T171) from `.claude/scbot/notes/T164/briefs/M2.brief.md`. Since stage M3 the band's MODE cell draws
it (`mode.operator`).

**Not to be switched on yet** (the user, 2026-12-02, about 2 PM): `rig_input.enabled` is false in the
code and in `config.example.json`, and stays false in the live config, "until a cheaper reader is
designed, built and measured". The first backend, Windows' joystick functions (winmm), cost about 2
to 4.5 % of one core while its thread ran: Windows' joystick layer's own cost, measured 2026-12-02
(below), not the poll rate's. Stage H1 (T174, reviewed
by T182) replaced it with `HidBackend` and removed `WinmmBackend` (its code is in `5f0e1d5`).
The hands-on check (the knob and AB6 4 and 24 pressed while a read-only probe prints
them, game closed) was done on 2026-12-02; switching it on was approved by the user (2026-12-02, 6:58
PM) once H1 and H2 are reviewed and on `main`, then a flight and the first game-running run's
counters. H2 (presses made with another window in front: "Show unknown") is built (T189,
below), not yet reviewed.

**Two modules.** `scdash/riginput.py` reads the buttons (`RigReader`, its thread, and a backend behind
five members, and a sixth since stage H2: `find(names)` for the names given only, a held
one answered with its key and never opened again; `buttons(key)`, a mask, `NOT_YET` (held, no state
yet) or a failure; `release(key)` at every drop; `close()` once at the thread's end; `fenced`; and
`foreground()`, the foreground window's process id or None. A key is any hashable
value but None; HID's is the device's interface path, never logged or shown); `scdash/operatormode.py`
turns rising edges into the mode, pure (its docstring has the rule's whole table). It is not
`operator.py`, the design's first name: that shadowed the standard library's `operator` for any Python
started in `scdash/` (`ImportError: cannot import name 'or_'`, seen 2026-12-02; the lead's decision).

**The HID backend** (`HidBackend`; ctypes on cfgmgr32, hid and kernel32, loaded at the
first `find()` on the reader's thread through its `loader` seam, each DLL its own instance with
`use_last_error=True`, every signature set from `_SIGNATURES`, pointer-wide handles). Finding:
cfgmgr32's list of present HID interface paths, read again when it grew between the size call and
the list call; a path is a candidate only when its text holds `vid_346e&pid_1101` or
`vid_346e&pid_1002` (any case), so the Razer keyboard's controller and every other device are never
opened; a candidate is opened with access 0, shared for read and write, and checked (its attributes'
ids, a joystick collection, page-9 buttons, every watched button in one report id's caps, each with a
single bit of its own in that report, found with `HidP_SetUsages` on a blank report), closed, then
opened for reading (`GENERIC_READ`, the same sharing, overlapped) and checked again; a failed check
counts its fixed words in `refusals`, never a path. Reading: one overlapped `ReadFile` per device per
poll with room for the handle's whole queue (`HidD_GetNumInputBuffers`: 32 [seen]); it completes at
once with every queued report (the devices send about 1,000 a second, so at 20 Hz the batch is
always full) or stays pending; a read completed since the last poll is taken and a new one started
in the same call. The newest report of the watched buttons' report id is the state (the AB6's
force-feedback reports, id 18, skipped; `HidP_GetUsages` only when its bytes changed). Since fix
round 1 (review T188, finding 1) every report of that id is read in order at the watched buttons'
places and each change is handed on in that order (`buttons()` gives a tuple, the state last), so a
press shorter than a poll is one rising edge, a double tap two, and a quick knob turn's detents
come in the order they were passed (before, 19 to 18 to 17 in one batch gave 17, 18 and showed MSL
on GUN). Releasing: every pending read cancelled (both devices' before any wait), waited for
within `RELEASE_WAIT_SECONDS` (0.5) in all, then the preparsed data freed and the event and handle
closed; a record whose cancel never completes stays whole in the module's `_LEAKED` (event open), and
while the records kept and the ones held reach `MAX_LEAKED` (4), `find()` opens nothing. Never
called: `WriteFile`, `HidD_SetOutputReport`, `HidD_SetFeature`, `HidD_GetFeature`,
`HidD_GetInputReport`, `HidD_SetNumInputBuffers` (not in H1, the lead's D7), `HidD_FlushQueue`,
`DeviceIoControl`. Known limit: what the full queue dropped (about 18 ms of
each 50 ms poll) is never seen, so a press, or a release between two taps, wholly inside it is lost.
A full leak list is said in `status`'s `detail` and logged once (`RIG_LEAK_WORDS`, review T188
finding 3).

**The reader** (`RigReader`): one thread, made and started from the service's turn only while the
game process runs, the game's joystick list is logged (below) and a reader exists (a live instance
with `rig_input.enabled`), stopped in the turn that sees the game gone or the gate shut (it ends
within one poll; the stop never blocks; the service's own stop joins it for at most
`RIG_JOIN_SECONDS`, after the last save; the backend's `close()` runs once in a `finally`). At
`POLL_HZ` (20: the thread's own wake-ups were most of the cost, and the backend's seen buttons catch
a press shorter than a poll) it reads the MTQ and the AB6, found by USB ids alone
(`DEVICES`), never by name or order; a device missing, or whose read failed (dropped with
`release(key)`), is looked up again every `LOOKUP_SECONDS` (10), only the missing one. Rising
edges only, of the knob's detents 17 to 21 and the AB6's 4 and 24 (`WATCHED`), queued (at most
`MAX_PRESSES`) for the service's turn; the service's own reader is made with `on_press` setting the
loop's `_wake`, and `_next_wait` gives a turn within `RIG_PRESS_WAIT_SECONDS` while a press waits.
`ThePressReachesThePage.test_end_to_end_with_the_loop_and_a_real_reader` holds it with the service's
own reader over a stand-in backend, `poll_seconds` and `process_check_seconds` 5 and a limit of 0.6 s,
so it fails without the wake or without `_next_wait`'s line (review T175 finding 2; its probe: 0.11 s
with the wake, 4.5 s without, the next regular turn).

**The game gate** (stage H1, `_rig_turn` and `_rig_condition_of`): the thread starts
only once the log session being read began after the game process appeared (the stream's rule:
`follower.sessions` past `_ro_base`, which `_game_appeared` sets whatever `telemetry.enabled`; a
service started with the game running has no base, and the log read from the top counts) and that
session has logged its `Connected joystick` lines (`state.preflight["ok"]` not None). So the game
opens its devices before our handles exist, and the last session's list, already in the state when
the game appears, never opens the gate. The gate is part of `want`, checked every turn. Meanwhile
`status`'s condition is "waiting for the game's joystick list", logged once (`TheGate`).

**The baseline: a settle window from the first state.** After every (re)acquire of a device, every
state for `SETTLE_SECONDS` (0.5) from the first state the backend gives replaces the baseline and no
edge counts, so a knob resting on a detent is never a press, at the start or after a USB drop, even
from a device whose first state comes late (`NOT_YET` until then is neither a failure nor a
baseline). The HID first report comes within about 1 ms of the open and carries the held buttons
[seen]; the window was first made for winmm, whose first `joyGetPosEx` in a fresh process
returned success with no button held in 4 of 5 processes [seen 2026-12-02, T171's probe], and it
still covers a device that sends odd reports after a reconnect [verify: not seen]. A press made
within half a second of a device's first state is lost with it.

**The operator mode in the service** (`_rig_turn`, under the lock, right after the stream's turn):
the thread started or stopped; the tracker made unknown when the game is gone, when the stream's
(seat, ship class) differs from the last turn's (a ship appearing or going, and the stream's model
going away, count), and when its `seat_entries` rose (an ACTOR_ENTER_SEAT, review T166 finding 8);
then the turn's presses in order. The reset comes first: a press in the second before a seat change
goes with it, and a press right after a seat entry the stream reports late is dropped by that report
[verify: how late the stream reports a seat]. With the stream off, only the game's exit resets it. A
change moves `_rig_version`, the last of `_board_inputs()`, so the board is rebuilt on a press even
with the stream held still (review T166 finding 3). The model (`{"operator", "laser"}`, the laser
null while `operatormode.LASER_TRACKING` is False: the user's Q7, "MINING until checked") goes to
`board.build` and `board.pick` as `rig` (`_rig_model`; None without a reader) and nowhere else:
`board.build` puts it in the views' context as `ctx.rig`. `operatormode.CHECKED` is True since the
user's flight of 2026-12-03 (the mode knob, T209; *Settled since stage 5* above): the rule was
checked, not that every value is right; and at some point in many knob and toggle presses the cell
did not reflect the game [user], the case not pinned down (task T216; *Only the user can check*
above).

**The seat's lists and the master word (task T218, 2026-12-04; fix round T252).** `_rig_turn` hands
the tracker, after a reset and before the turn's presses, the class's pilot seat record while the
stream's seat is the pilot's (`_rig_seat`, through `RefData.operator_modes`, kept out of
`RefData.ship()` because that dict reaches the state's snapshot), else every distinct record
(`RefData.operator_records`), and the stream model's master word (None in a class the ships table
calls a ground vehicle). Each of the rule's worlds keeps the record it was made with.
`Tracker.state` is the rule's whole model (master, worlds); `Tracker.model` stays the board's part,
`{"operator", "laser"}`, and moves only when that part does.
Tests: `test_riginput.TheSeatAwareRule` (every cell of T216
§1 for the Golem as literals, every master switch, the repro cases R1 to R6, each open point
settled, `test_presses_before_the_first_master_are_read_in_it`,
`test_a_seat_whose_record_is_not_known_follows_every_record`,
`test_the_fallback_s_toggle_in_nav_is_not_known`), `test_riginput_service.TheMasterAndTheSeat`
(every record, no table, the Ironclad Assault, a ground vehicle), `test_reference.Ships`
(`test_the_fleet_s_pilot_seats`, `test_the_pilot_seat_rule`, `test_refdata_keeps_each_record_once`),
`test_views.ModeCellWordsT218Test`, and the new words in `test_page_browser.py`'s
`test_the_mode_cell`. T252's 14 mutations each fail a test (re-run on T253's merged tree, 2026-12-04).

**A press made outside the game** (stage H2, the user's "Show unknown", 2026-12-02; built
by T189, not yet reviewed). Whether the game takes the stick's and the throttle's buttons while
another window is in front is not known (*Only the user can check* above), so such a press makes the
operator part unknown. At a poll that found one or more rising edges the reader's thread asks the
backend once for the foreground window's process id (`HidBackend.foreground()`:
`GetForegroundWindow`, then `GetWindowThreadProcessId(hwnd, byref(DWORD))`; user32 loaded at the
first look through the same `loader` seam, `use_last_error=True`, the HWND `c_void_p`; no handle to
any window or process, nothing sent; never at a poll without an edge) and queues every edge of that
poll with it, so `take()` gives `(device, button, pid)`. The probe's snapshot gives the game's own
ids (`ProcessProbe.game_pids`, beside `launcher_pids`, None from the start of each look until it has
read the list). In `_rig_turn` a press whose id is among them takes the table's step; any other (an
id not the game's, no foreground window, game ids not known) calls `Tracker.outside()`, which acts as
`reset()`: a knob detent made with the game in front sets a mode again, the missile toggle from
unknown stays unknown. The id is compared and dropped: `status`'s `rig_input.outside` counts such
presses since the service started, and the first of a run of the game logs `rig input: a press was
made while another window was in front: ...` with no id. That the game's window belongs to
`StarCitizen.exe`'s process is [seen 2026-12-02 8:00:59 to 8:14:05, T008's focus log]. Still to see
in the first flight: with the reader on, `outside` stays 0 while every press is made with the game in
front (`python dashboard/scdash.py status --json`, `rig_input.outside`).
Cost [seen 2026-12-02, game closed]: no call at a poll without an edge; a look
about 1 us (`GetForegroundWindow` 0.22 us, `GetWindowThreadProcessId` 0.52 us, each timed alone), so a
turn of the knob through its five detents costs at most four looks, about 4 us, against about 140
us for one poll of the HID read.

**The setting fails closed** (`config.rig_input_setting`, as `telemetry_setting`): a `rig_input` that
is not an object, a key in it other than `enabled`, an `enabled` that is not true or false, or a
`config.json` that cannot be read at the start gives `{"enabled": false, "refused": <fixed words>}`;
`load_settings` judges the block alone. The service logs one line at its start (`rig input: not read
(...)`, a WARNING for refused words; with a reader, `rig input: on; ...`), and a line per change of
condition (`rig input: reading (MTQ found, AB6 found)`, `devices not found (...)`, `idle`, since H1
`waiting for the game's joystick list`), at most
`RIG_LOG_LINES` (20) for one run of the game. `status`'s `rig_input` block is
`{enabled, why_off, running, found, condition, detail, outside}` ([`STATE.md`](STATE.md), the `GET
/api/status` row; `outside` since stage H2). No button state, no operator mode and no process id is in
`status`, `service.log`, `state.json` or a summary (`StatusAndLog`, `PressesOutsideTheGame`).

**The tests' fence.** Under `SCDASH_TEST_NO_GAME` (the game's fence, set by `tests/scdash_testlib.py`
for the whole run and every process it starts) `riginput.default_backend()` gives `FencedBackend`,
which finds nothing and loads no DLL; a service's own reader takes that default, says "the tests'
fence: no device is read" in `status` and a WARNING at its start. `test_riginput.TheFence` and
`test_riginput_service.ThePlainFence` show it with `ctypes.WinDLL` replaced by a recorder that
refuses (`no_dll` also refuses ctypes' own `_dlopen`, so even a loader bound before the patch loads
nothing). Every other test hands in a stand-in backend (`Live`, `Script`), a stand-in reader
(`StubRig`), or an `HidBackend` whose loader gives fakes of the three DLLs, and of user32 since stage
H2 (`World`): each fake function refuses a call unless the backend set the T174 probe's signature, and a function they do
not define (`HidD_GetInputReport`, `WriteFile`, ...) is a fault every test checks.

**Measured, winmm** (why it was replaced) [seen 2026-12-02, game closed; `.claude/scbot/notes/T171/measure.py`, a `Service` in
its own process with a stand-in probe saying the game runs, so the thread ran throughout; CPU from
`os.times`, the private working set from `winutil.own_memory`; the four runs side by side, 300 s
each after 10 s of warm-up; outputs in `measure300/`]:

| Run | CPU, % of one core | Private working set | Reads a second |
| --- | --- | --- | --- |
| No reader (the baseline) | 0.042 | 23.2 MB | 0 |
| A stand-in backend at 60 Hz (the reader's own cost: thread, queue, the service's turn) | 0.208 | 23.3 MB | 120 (60 a device) |
| winmm, both devices found | 3.76 | 23.6 MB | 120 |
| winmm, the AB6 looked for under an id no device has (a lookup every 10 s) | 3.61 | 23.8 MB | 60 |

Against the brief's line (0.3 % of one core and 3 MB over the service without the reader): the
stand-in is inside it (+0.17 %, +0.1 MB); winmm is 12 times over it in CPU (+3.6 to 3.7 %), and over
the build's budget of 1 %, while its memory (+0.4 to 0.6 MB) is inside. Shorter runs gave the same
picture: winmm at 1 Hz 2.0 to 4.3 %, at 10 Hz 3.0 %, at 60 Hz 2.3 to 4.8 %, and 4.2 % with no MOZA
device found at all; a bare process that made one `joyGetDevCapsW(0)` or `joyGetPosEx(0)` call and
slept spent 1.1 to 1.5 % (one `joyGetNumDevs`: nothing). So the cost is Windows' joystick layer's,
about 1 % for each joystick it has touched (a lookup touches all five on this PC), not the poll's
(`joyGetPosEx` takes 0.7 us). winmm has no call to close a joystick, so the cost would outlive the
thread too, for the rest of the service's life [inferred from the bare process; not measured after a
stop].

**Measured, the HID backend** [seen 2026-12-02, 6:32 to 6:38 PM, game closed; the same way, four side
by side, the built backend; `.claude/scbot/notes/T174/build/measure_hid.py`, outputs in `batch1/`]:

| Run | CPU, % of one core | Private working set | Reads a second |
| --- | --- | --- | --- |
| No reader (the baseline) | 0.052 | 23.5 MB | 0 |
| A stand-in backend at 20 Hz | 0.109 | 23.6 MB | 40 |
| HID, both devices found | 0.177 | 23.7 MB | 40 |
| HID, the AB6 looked for under a product id no device has (a lookup every 10 s) | 0.156 | 23.7 MB | 20 |

Against the lead's target (at most 0.43 points over the baseline beside it, and 0.5 %
absolute): 0.125 and 0.104 points over it, about twenty times cheaper than winmm. No error; 12,374 of
12,400 batches full (the normal case); the poll interval's 95th percentile 63 ms, its maximum 78 ms
(a measurement's counters, `RigReader.interval_stats()` and the backend's, never in `status`). After a
stop the backend has closed every handle it opened (6 of 6), and the process spends 0.0 % over the
next 20 s. Not measured: with the game running (the user's OK first; the first such run records
those counters and whether every designed open succeeded).

**Rules the code keeps, with the test that fails without each** [seen 2026-12-02: each mutation
alone in a scratch copy, both test files run there; `.claude/scbot/notes/T171/mutate.py` and
`mutations.json`; the unmutated copy passed]:

| Rule | Mutation | Fails |
| --- | --- | --- |
| Rising edges only | a held button counted every poll; falling edges instead | `TheEdges`, `TheBaseline` (11 and 7 tests) |
| The baseline over a settle window | the first read alone as the baseline | `TheBaseline.test_the_first_read_may_be_empty` |
| A baseline at an acquire | none (a found device compared with nothing held) | `TheBaseline` and others (12) |
| A new baseline at every reacquire | the state from before the loss kept | `TheBaseline.test_a_new_baseline_at_every_reacquire`, `test_a_failed_read_of_the_mtq_then_the_knob_moved` |
| The settle window at every reacquire (review T175 finding 3) | the window only at the first acquire | `TheBaseline.test_a_reacquire_whose_first_read_is_empty` |
| Reset at a seat or class change | that reset removed | `TheResets.test_a_seat_or_ship_change_resets` (each case) |
| Reset at a seat entry | that reset removed | `TheResets.test_a_seat_entry_from_the_stream_resets` |
| Reset when the game goes | removed | `TheResets.test_the_game_gone_resets`, the end-to-end test |
| The fence | the default backend ignores it | `TheFence`, `ThePlainFence` |
| The mode a board input | `_rig_version` left out of `_board_inputs` | `ThePressReachesThePage` (both), `TheResets` |
| The thread only while the game runs | started whatever the game | `TheThreadFollowsTheGame`, `TheResets`, the end-to-end test |
| A waiting press shortens the wait | the hook in `_next_wait` removed | `test_a_waiting_press_shortens_the_wait`, and the end-to-end test alone |
| The service's reader wakes the loop (review T175 finding 2) | made without `on_press` | `ThePressReachesThePage.test_end_to_end_with_the_loop_and_a_real_reader` |
| No reader with the setting off | the setting read as on | `TheSetting`, `StatusAndLog` |
| The reset before the turn's presses | after them | `TheResets.test_a_reset_comes_before_the_turn_s_presses` |

**Stage H1's rules** (the design's mutations, and a few of the thread's) [seen 2026-12-02: each alone
in a scratch copy, both test files run there; `.claude/scbot/notes/T174/build/mutate.py` and
`mutations.json`; 28 mutations, every one caught; the unmutated copy passed]:

| Rule | Mutation | Fails (among others) |
| --- | --- | --- |
| Only MOZA paths opened | the path filter removed | `Finding.test_01`, `test_04` |
| Shared for read and write | the share mode without write | `Finding.test_02` and 27 more |
| `release` at every drop; `close` at the end | either call removed | `Reading.test_09`, `TheNewInterface`; `Finding.test_02`, `Reading.test_07` and 11 more |
| The settle window from the first state | from the acquire again | `TheNewInterface.test_the_settle_window_starts_at_the_first_state` |
| `NOT_YET` is not a failure; is not 0 | treated as a failure; 0 before the first state | `Reading.test_08` and 6 more; `Reading.test_05`, `test_22` |
| The newest report of the button id | the newest whatever its id; the front of the batch | `Reading.test_05` |
| A held device never opened again | answered with None; opened a second time | `Finding.test_04`, `test_21` |
| The game gate, with its session rule | removed; the preflight alone | `TheGate.test_16_*`, `TheThreadFollowsTheGame.test_started_only_while_the_game_runs` |
| Nothing asked of the device | a `HidD_GetInputReport` call in `buttons()` | `Reading` (28 tests: the fake has no such function) |
| The batch's seen buttons, forgotten after a call | dropped; kept | `Reading.test_06a_*`, `test_22` |
| Fix round 1: the changes in order, the state last; said when the leak list is full | the changes dropped, kept, reversed, cut to the last; one look for a moving batch; the leak words removed (`fix1/mutate.py`, 33 mutations) | `InOrder`, `Reading.test_06a_*`, `TheLeakList` |
| Fix round 1: the single-bit check; the leak bound counts held devices | removed; held devices left out (review T188's `mutate2.py`) | `Finding.test_06b` (two bits in one byte), `Releasing.test_the_leak_bound_counts_the_devices_held` |
| The loader resolved at the first `find()`, `use_last_error` | `loader=ctypes.WinDLL`; dropped | `TheSeam.test_17`, `TheFence.test_14_without_the_fence_the_default_is_hid` |
| Every watched button in one report id | the check removed | `Finding.test_19` |
| Both cancels before any wait, one shared 0.5 s | a wait before the next cancel; a wait each | `Releasing.test_10`, `test_20` |
| A record whose cancel never completes kept whole, at most `MAX_LEAKED` | its event closed; the bound removed | `Releasing.test_20` |
| A completed read followed by a new one in the same call | left to the next poll | `Reading.test_22`, `test_09` |
| Rising edges; keys only for names asked for; lookups only for the missing; `POLL_HZ` 20 | level; every name; every device; 60 | `Reading` and `TheEdges` (22); `TheNewInterface.test_a_key_only_for_a_name_asked_for`; `TheBaseline` (3); `TheEdges.test_the_watched_lists` |

**Stage H2's rules** [seen 2026-12-02, 8:28 to 8:45 PM, game closed: each alone in a
scratch copy, both test files run there; `.claude/scbot/notes/T189/mutate.py`, `mutations.json`;
29 mutations of H2 and H1's 33 again, every one caught (X16 after its test was made able to see it,
`mutations_x16.json`); the unmutated copy passed]:

| Rule | Mutation | Fails (among others) |
| --- | --- | --- |
| A look only at a poll with an edge, one for the poll's edges | at every poll; one per edge (the builder's choice) | `TheForegroundLook.test_no_look_at_a_poll_without_an_edge`, `test_the_edges_of_one_poll_share_one_look` |
| Every edge carries its poll's look | the id dropped; only the first edge's | `TheForegroundLook.test_each_edge_carries_its_poll_s_look`, `TheLookOverFakes.test_a_quick_turn_is_one_look` |
| "Show unknown" (not B, not C) | a press outside taken as in front; dropped; `Tracker.outside` doing nothing | `PressesOutsideTheGame` (12, 6 and 6 tests) |
| Rule 1: no window, game ids not known, count as outside | either counted as in front | `PressesOutsideTheGame.test_no_foreground_window_counts_as_outside`, `test_game_ids_not_known_count_as_outside` |
| The turn's presses in order | those outside after those in front | `PressesOutsideTheGame.test_the_presses_of_a_turn_in_order` |
| Rule 3: user32 through the seam, `use_last_error`, HWND pointer-wide | `ctypes.WinDLL` directly; no `use_last_error`; a DWORD HWND either way | `TheLookOverFakes.test_user32_at_the_first_look_through_the_seam`, `TheSeam.test_17`, the fakes' signature check (17 to 19 tests) |
| No id from no window, a failed call or an id of 0; a look's odd answer or exception never stops the thread | the null check, the failed-call check, `or None`, the thread's check, its `try`, its count removed | `TheLookOverFakes.test_the_window_and_its_id`, `TheForegroundLook.test_a_look_that_raises_or_gives_no_id_gives_none` |
| The fence | the fenced backend's look reaching user32 | `TheFence.test_the_fenced_backend_has_the_whole_interface` |
| Rule 4: a count in `status`, no id in the log | the count not kept or not in `status`; the id logged; the line at every press; never again after a run | `PressesOutsideTheGame.test_no_id_in_status_or_the_log_a_count_only`, `StatusAndLog` |
| The probe's game ids from its one snapshot, None after a failed look | not taken without a launcher; kept from the look before; from the launcher's name | `TheProbesGameIds.test_one_snapshot_gives_the_game_s_ids` |
| The launcher's own look (`look_for_launcher`, T191) leaves the game's ids (review T201, fix round 1) | `look_for_launcher` also setting `game_pids` to None (T201's M1) | `TheProbesGameIds.test_one_snapshot_gives_the_game_s_ids` |

### The recording (stage R2, 2026-12-04)

The session recorder's rig part, built by T226 from T220's design (`.claude/scbot/notes/T220/DESIGN.md`
§4.4, git-ignored; reviewed by T223), reviewed by T232, fixed by T239, confirmed by T254, its low
findings fixed by T256 and reviewed by T257 [built and
tested over the fakes; measured with the real devices, game closed, 2026-12-04, both recording all
their buttons and 8 axes; not yet run with the game; in a service with R1's recorder since stage
R3, over the fakes and a stand-in backend only]. With a sink (`RigReader(..., sink=, classify=,
say=)`; since stage R3 the service hands it `_rec_sink`, which forwards to the recorder's `emit`
while a recording is asked for, `_rec_classify` from the service's game ids and its own window, and
the service's `log.warning`: "The session recorder in the service" below) the
reader hands on every button's press and release of both devices, and the rest of the design's
§4.4 table. **With no sink nothing of this runs:** no span finder, no axis work, no extra look, the
recording's functions never looked up (`TheNoSinkPath`), and `take()` gives today's 3-tuples.

- **Every button, one finder.** `record_all()` (the reader calls it when it has a sink) makes the HID
  backend learn, at each open, where usages 1 to 128 of report id 1 sit: each usage's place found
  with `HidP_SetUsages` on a blank report, all 128 in **one run of 128 bits**, usage n at the run's
  bit n-1. `dev.span` is (first byte, end, shift): 16 bytes and shift 0 when the run starts on a
  byte, as the MTQ's does (usage 1 at bit 0 of byte 17), 17 bytes with a shift of 4 when it starts
  inside one, as the AB6's does (usage 1 at bit 4 of byte 17 [seen 2026-12-03, the AB6's own
  preparsed data, read only]; the 13:29 measurement that day, under a 16-byte rule, showed the AB6 as
  "no buttons"). The bits beside the run in its first and last byte are no button (`_ALL_BUTTONS`
  masks them). The design's text said "the 16-byte span"; the rule is the run of 128 bits
  (`TheAB6sRun`, `BothWays.test_the_ab6_s_run_starting_inside_a_byte`). Then every button report's
  span is compared with the one before (a batch of equal reports takes one comparison); each changed
  bit is an edge, in report order, the lowest button first within a report. The watched steps
  `buttons()` gives are taken from the same finder, and with a sink `take()`'s watched rising edges
  come from those edges, so each carries its `btn` line's `seq` (`OneFinder`). A backend without
  `changes()` (a stand-in) gives its edges from its masks, at the poll's time, `est` 0.
- **A device whose button field is not that run records no buttons:** no `btn` or `held` line, and
  `take()` follows today's rule for it (`NoSpan`). `status()["record"]` says what each device records:
  `{"mtq": {"buttons": "all buttons" | "no buttons", "axes": n, "why": null | words} | null, "ab6":
  ..., "errors": n}` (`null` before the device is found). `why` is null with all buttons, else fixed
  words: `_learn_span`'s three ("the buttons are not in report id 1", "the buttons 1 to 128 are not
  all in report id 1", "the buttons are not one run of 128 bits in report id 1"), "no button run was
  found", "not told" (a backend that gives edges and no `recorded()`), or `LEARN_FAULT` with the
  error's class ("the button field could not be read (ValueError)") for a raise while learning.
  `HidBackend.recorded(key)` gives `(words, axes, why)`; a backend that gives two has `why` null.
  `errors` is `record_errors`: a sink, `classify` or `recorded()` that raised, and a learning fault
  (once at each acquire). A learning fault is also said once per device and why through `say`, a
  callable `(fmt, *args)` ("rig reader: MTQ records no buttons: the button field could not be read
  (ValueError)"), at most 50 kinds (`say_once`); without `say` nothing is said, the words stay in
  `status`. The reader has no logger of its own: the service's logger does not propagate, so a
  module logger would never reach `service.log`.
- **Numbering.** `seq` counts every edge found after the settle window, both devices, MTQ first
  within a poll; it never starts again within one reader. An edge the mute or the rate bound keeps
  from the sink still uses its number (so a gap in the `btn` lines' numbers is an edge not written,
  counted in the `mute` and `drop` lines), and a watched press muted for the sink still reaches
  `take()` with its number. Without a sink the numbers count the watched rising edges only.
  `take(with_seq=True)` gives `(device, button, pid, seq)`.
- **The settle window holds for every button:** no edge of any button in it; at its end one `held`
  line with the buttons down (the MTQ at rest: 17, 22, 26, 28, 30, 43, 49), at every acquire, after
  a `found` line; a drop is a `lost` line.
- **Stamps** (the design's §4.3): a `btn` line's `mono_ns` is the poll's less the report's place back
  from the newest at the device's report period (`REPORT_NS`: 1.0 ms MTQ, 1.036 ms AB6), `est` 1; a
  read left pending at the last poll is anchored at that poll plus a period per report; `gap` 1 when
  the change is at a full batch's first button report. **Not as the design reckons [seen
  2026-12-03]:** `time.monotonic` on this PC's Python 3.12.10 is GetTickCount64, resolution 15.6 ms,
  so the poll's own time is known only to a tick, and the error bound of an estimate is that tick
  plus two report periods, not two periods. `clock_ns` is injectable (the tests' clock).
- **Axes.** At the open, each axis of the button report with a place of its own (one page-1 usage X
  to Dial in one cap, one field, its bytes found with `HidP_SetUsageValue`'s largest value on a blank
  report, in a row, away from the report id and the button run; a usage named twice, a field that
  sets nothing, fails, lands in the buttons or has no range is left out). Each poll, the newest
  report's axis bytes against the last poll's: a change starts a span (`axis` `s` 1, with `fg`), 1 s
  (`AXIS_QUIET_SECONDS`) without one ends it, and only then is the value read
  (`HidP_GetUsageValue`, scaled by the cap's logical range, a signed field and a maximum written
  short handled), `pos` to three decimals, **null when the value could not be read** (the writer's
  one form for it; -1.0, the form before T239, is refused there). Nothing while the span runs;
  nothing in the settle window.
- **The look** stays one a poll, now at a poll with any edge or an axis start; `fg` is
  `classify(pid)` if it is one of `FG_WORDS`, else "unknown" (also with no `classify`, and counted
  when it raises). The id goes to `take()` as before and nowhere else.
- **Bounds that never touch `take()`:** a button with more than `MUTE_EDGES` (120) edges in
  `MUTE_WINDOW` (2 s) is muted (`mute` `s` 1) until `MUTE_QUIET` (5 s) passes with none, then
  unmuted (`s` 0, `n` the edges not written); at most `RECORD_BTN_RATE` (100) edges a second a device
  reach the sink, the rest in a `drop` line (`why` "rate") when the second is over. An encoder spun
  at 20 clicks a second (40 edges) is never muted (`Bounds`).
- **`rigstat`** every `RIGSTAT_SECONDS` (10) a device: polls, full batches, reports, the largest
  unseen gap (the poll interval less the reports taken, for a full batch) and the poll interval's
  95th percentile, in ms.
- **Faults and order:** a sink or `classify` that raises is counted in `errors` and `record_errors`
  and never stops the thread; a fault in a device's edges falls back to today's rule for its watched
  edges. The `btn` lines of a poll go to the sink before its `take()` edges are queued, on purpose,
  so that the service's `rule` line follows its `btn` (`TheOrder`); the cost is that the sink and
  `classify` delay the MODE cell's edge by their own time, so both must stay cheap (R3's `classify`
  reads two references the service already holds and walks no process table; if it ever must,
  queue the edges first and change `TheOrder` with the reason).
- **No new call to a device:** the three functions (`HidP_GetValueCaps`, `HidP_SetUsageValue`,
  `HidP_GetUsageValue`, in `_RECORD_SIGNATURES`) parse a blank report or one received.

**Measured** [seen 2026-12-04, 10:59 to 11:04 AM, the game closed, hands off the rig] as H1 was:
three processes side by side for 300 s after 10 s of warm-up (`.claude/scbot/notes/T226/run_measure.py`
and `measure_rec.py`; a stand-in sink, a deque append under a lock, as R1's `emit`): the service with
no reader 0.0156 % of one core, the HID reader 0.2187 %, the same with a sink 0.2240 %, so the
recording costs 0.005 points (the target was at most 0.05), about one tick of the process clock
(15.6 ms over 300 s), which is as fine as this run resolves. 40 reads a second in each, no error,
both devices `"all buttons"` with 8 axes, every batch through the span finder, `held` lines for both.
An earlier run at 10:49 went under other crews' suites (up to 46 processes, 82 % load) and gave noise
of the same size. Over the fakes (no device, `bench_poll.py`), the recording adds 9 us a poll with
every report alike, 11 us with force-feedback reports between, and 27 us (0.053 points) when every
report differs, as when an axis moves in each: the in-flight case, which the measurement at rest does
not show. The Dec 3 measurement (13:29) is void: the AB6 then recorded no buttons. T239's fix round
changed no span code.

**Rules the code keeps, with the test that fails without each:** T226's mutation run
(`.claude/scbot/notes/T226/mutate.py` on a copy, 2026-12-04 10:17 to 10:25 AM, before the fix round;
23 mutations, each caught by the three rig files): the settle window for buttons that are not
watched (`Held`, `AxisSpans`); one finder, not two (`BothWays`); `seq` in `take(with_seq=True)`
(`BothWays`); the mute kept off `take()`, and the unmute
(`Bounds.test_a_chattering_button_is_muted_then_unmuted`); no pid in `fg` (`AxisSpans`, `BothWays`);
the no-sink path with no span finder (`TheNoSinkPath.test_nothing_of_the_recording_runs`); the rate
bound (`Bounds.test_over_100_a_second_on_a_device_is_a_drop_line`); the mute (`Bounds`,
`TheContract`); the `held` line (`Held`, `BothWays`); a pending read's anchor and the `gap` mark
(`EveryButton.test_the_stamps_est_and_gap`); a sink that raises (`ASinkThatRaises`); `classify` that
raises and a word not in `FG_WORDS` (`TheForegroundWord.test_the_words`); an axis span ended only
after 1 s quiet (`AxisSpans.test_a_span_and_its_end`); the run's place check and the axis-overlap
check (`NoSpan`, `TheAB6sRun`); and the run of 128 bits that starts inside a byte. After the fix round
(review T254's run on the confirmed copy, 2026-12-04): the span read by the axis learner (before T239
a three-field span raised there, the raise was swallowed and both devices recorded nothing; now
`TheAB6sRun.test_the_run_is_learned_with_its_shift` also asserts `errors` 0), the AB6's shift (4
tests), the hidden learning fault (`test_a_fault_while_learning_is_counted_named_and_said_once`), the
null `pos` (`AxisSpans.test_a_value_that_cannot_be_read_ends_its_span_with_null`) and the line order
(`TheOrder`) are each caught.

**Closed by T256 (2026-12-04):** the rules review T254 found without a test have one each in
`test_riginput_record.py`: `TheSayOnce` (each kind once, at most 50, and a `say` that raises is
swallowed, also end to end with a learning fault, where without the `except` the reader's thread
would end: `_run` holds `_loop` in a `try` with only a `finally`) and `TheRecordedWords` (a
`recorded()` of the older 2-tuple form reads `why` null; one that returns nothing, a 4-tuple or a
list reads "no buttons", 0 axes, "not told"; one that raises is counted). The comment on
`_rec_info` in `RigReader.__init__` now says three.

## The session recorder (stage R1, 2026-12-04)

The writer and its setting, built by T225 from T220's design (`.claude/scbot/notes/T220/DESIGN.md`,
git-ignored, §4.2 to §4.8, §5, §6; reviewed by T223), reviewed by T232, fixed by T239, confirmed by
T254, its low findings fixed by T256 and reviewed by T257. Why it exists:
[`DECISIONS.md`](DECISIONS.md) TM-15 and DP-10. The rig reader's sink is stage R2 ("The
recording" above); the service's emits, the open and close by run of the game, the live look of
the switch and `status.record` are stage R3 ("The session recorder in the service" below); the
reader (`scdash.py record`) is stage R4 ("The session recorder's reader" below).

**The switch.** `record.enabled`, `false` in `config.DEFAULTS` and `config.example.json`, so a clone
and every test instance record nothing; the user's own `data/config.json` turns it on (their answer
of 2026-12-03, as `rig_input`). `config.record_setting` judges the block alone and fails closed: a
`record` that is not an object, a key other than `enabled` (a `_` comment aside), an `enabled` that is
not true or false, or a `config.json` that cannot be read or is damaged at the start gives
`{"enabled": false, "refused": <fixed words>}` (the words name no value from the file); no
`record`, or none with `enabled`, is the default. `load_settings` adds no note of its own for it.
Not in the settings pop-up (the user, the same day).

**The calls.** `Recorder(data_dir, log, clock=time.time, mono_ns=time.monotonic_ns)`. `emit(kind,
mono_ns, fields)`, `open(why, head_fields)` and `close(why)` each take the recorder's own lock, append
one entry to a deque and return: none blocks, none raises (a fault is counted in `errors`). `open()`
reads the two clocks for the recording's anchor; it starts the writer thread the first time; a
recording still open is closed first. An emit is refused at the door, counted in `dropped`, when no
recording is asked for (no `open()` since the last `close()`, or the open failed, or the recording
ended at a bound or after three failed writes: a generation number keeps a failure from refusing a
later open). Past `RECORD_QUEUE` (4,000) queued entries an emit is counted in `dropped`, and a
`drop` line ("queue full") says how many, placed where the first was lost, once the writer gets to
them; opens and closes have `RECORD_COMMANDS` (100) of room past that, and past it are refused and
counted in `errors`. `stop()` is a flag: the writer runs what is queued, closes a recording still
open ("service stopped") and ends; nothing is taken after it. `join(timeout)` waits at most
`timeout` (`RECORD_JOIN_SECONDS`, 2 s, by default) and, when the writer is still alive (a stalled
disk), says once in the log "the recorder's writer did not end within 2 s; its recording is left
without an end line" and returns False.

**The closing state** (T539, Dec 9; plan `.claude/scbot/notes/T539/PLAN.md` §5.4, §5.5). The writer
gives each line it wrote (the dict that was encoded, after the filters: the head, `tel`, `page`, the
rig's and the service's kinds, `sync`, `drop`, and the `end` line once written) to a
`closing.Closing` (`scdash/closing.py`, one fold shared with the readers), which keeps the last known
value of each item with the time it last held: each `tel` reading under its name, and the page line's
`state`, `where`, `ship`, `view`, `mode`, `master` and `op` as `page.<key>`. Since stage K2 an entry
also carries `s`, since when its value holds: kept while lines repeat the value (the same value of the
same type; a `full` line every 300 s does not move it), set anew when the value changes or holds again
after it stopped; an entry of a `last.json` written before K2 has `s` null. So the fuel last sent and
the ship last sat in can be told apart when they are two ships' (`closing.glance`, "The closing state
on the page" below). At most `closing.MAX_ITEMS` (1024) names are kept; since review K1's finding F1 a
new name past it takes the place of the oldest name carried from an earlier recording that this one
has not seen (the smallest `t`, then the first by name), so a recording's own names, the balance among
them, always reach `last.json` however full the carried state was; with no carried name left, a new
name is ignored. A line the disk refused is
not given to it, so nothing reaches the closing state that is not in the recording. It is kept in
`data/record/last.json` (`closing.Closing.as_dict`: `{"v", "written", "recording", "items"}`), through
`service.atomic_write`, never through a link (a junction there is said once and left), at the first
beat after a "game gone" mark, at the close after the `end` line (and at an abandon after a fault),
and every `RECORD_LAST_SECONDS` (30 s) while a recording is open and its state changed. A write that
fails is counted in `errors`, said once ("the recorder: the closing state could not be written
(<class>)"), closes nothing, and is tried again at the next beat. At the first open the writer reads
`last.json` (at most `LAST_MAX_BYTES`, 1 MiB, a plain file reached through no link, judged by
`closing.load`) and the new recording starts from its items; later opens start from the items of the
recording before, so an item a recording never sees keeps its old value and time. With
`RECORD_CLOSINGS` (True: the user's answer to plan Q2, Dec 9, keeps each session's closing state for
good; DECISIONS TM-21) each recording also gets one line in `data/record/closings.jsonl` at its end, before
`last.json` is written: the same object with only the items whose time is at or after the recording's
start; at the first open, the recording a stopped service died in (`last.json`'s `recording.end`
null) gets its line first, as it stood, once: since review K1's finding F5 it is not appended again
when the file's last line is already that recording's at that `written` (`_closing_kept`, which reads
only the file's tail), as after a service that died again before `last.json` was written anew. The
file is appended as a recording is (`O_APPEND`, a plain file, the same file as its name, never through
a link). Since finding F3 it is cut before an append when the file and the new line together would be
over `CLOSINGS_MAX_BYTES` (32 MiB, the readers' limit too): its newest half by lines is written back
through `atomic_write`, less its oldest lines while the new line would still not fit, so the file never
ends over the limit; a line that alone is over it is not kept (said once, "a closing line could not be
kept (ValueError)"). A reader takes the last line of a name. Neither file fits the recordings' name pattern, so the rotation never touches them.
`Recorder.closing()` hands over the object as last written, or None. No value of an item goes into
`status`, `service.log` or any message. With the switch off nothing of it is read or written.

**`status()`:** `open`, `file` (the open recording's path, or the last one's, as a full path: R3
passes it through `service.shown_path`), `lines` and `bytes` (that recording's), and since the
recorder was made `dropped` (entries lost: the queue full, no recording to take them, past a bound,
a failed write's lines), `errors` (faults only: a call that raised, an open, close or command the
queue refused, a failed open, write, fsync, close or index, an emit the writer could not judge),
`refused` (fields the filters refused; an emit of no known kind counts one, the head's fields too)
and `wakeups` (the writer's returns from its wait), and since T539 `closing_written` (the `written`
of the last closing state this recorder wrote to `last.json`, UTC epoch ms, or None: no value of an
item is in `status`). Each kind of refusal and fault is said once in
the log: "the recorder refused a field of a line of kind <kind> (later ones of this kind are only
counted: status refused)", "the recorder: a write failed (<class>)", "... could not be flushed
(<class>)", "... could not be closed (<class>)", "the recorder could not judge an emit (<class>); it
is lost", "the recorder: a recording could not be opened (<class>)", "the recorder: the index could
not be written (<class>)".

**The writer** (`scdash-record`, a daemon). With nothing open and nothing queued it waits on its
condition with no timeout: no wake-up without a recording. With a recording open it wakes once a
`RECORD_WRITE_SECONDS` (1 s) beat, or at once for an open, a close or the stop (an emit does not
wake it), and writes every line queued since the last beat in one `os.write`. It is the only code
that touches `data/record/`: the folder made, the link checks, the name, the open, every write,
`fsync`, the rotation and the index. A fault in one emit's judging loses that emit alone; any other
fault closes the recording as it stands, with no `end` line and `why` "fault" in the index, said
once ("the recorder's writer met a fault (<class>); the recording is closed").

**The file.** `data/record/run-<UTC start to the ms>Z.jsonl`, the start being the `open()` call's
wall time; a name that exists already (a file, a junction, anything) is passed over for `-1`, `-2`
and so on, and the file is opened with `O_WRONLY | O_CREAT | O_EXCL | O_APPEND | O_BINARY |
O_NOINHERIT`, then checked plain (`server._plain`) and the same file as its name (`fstat` against
`lstat`). The folder is refused when it, or anything on the way below the data folder, is a junction
or a link (`service.link_on_the_way(..., include_self=True)`), before and after `mkdir`. Python's
`os.open` shares read and write, so a recording can be read while it is written
(`TheFolder.test_a_recording_can_be_read_while_it_is_written`) [seen 2026-12-03, the test].
UTF-8, one JSON object a line, `\n` endings; every line starts `t` (UTC epoch ms), `m` (ms since the
anchor), `k`. The `head` line carries `v` 1, `why`, the head fields and `tz`, the PC's offset from
UTC at the start ("-08:00"); the `end` line `why`, and the `lines`, `bytes` and `dropped` before it.
An emit's `t` is the latest `sync` pair's wall time (or the anchor's) plus its `mono_ns` less that
pair's; a `sync` line every `RECORD_SYNC_SECONDS` (60 s) carries a fresh pair, and the lines after it
are re-based on it: a step of the wall clock shows as a `sync` whose `t` and `m` disagree with the
line before.

**What a line may hold.** The writer judges every line, whatever its emitter sent; a field it does
not take is dropped and counted in `refused`, never written. What the filters judge is shape, names
and, for words and page texts, that they do not read as a path (`PATH_RE`: a drive letter, `C:/` or
`C:\`; `//` or `\\`; `%NAME%`; `~/`; a part named `Users`, `home` or `Documents and Settings`, in any
case, so a bare "home" or "users" text is refused too). They cannot tell a place name or a ship's
name from a player's handle in the same shape: for `page` and the service's kinds, keeping such text
out is the emitter's (R3: the board's scrubbed words, fixed words in `svc`).

- the rig reader's kinds (`found`, `lost`, `held`, `btn`, `axis`, `rigstat`, `mute`, `drop`): exactly
  the design's §4.4 fields (`RIG_FIELDS`): `d` MTQ or AB6, buttons 1 to 128 (`held`'s list sorted, no
  repeats), 0 or 1, counts, the axis names, `pos` 0 to 1 to 0.001 or null, `why` "rate"; `fg` one of
  game, dash, other, none, unknown, and anything else (a process id) written "unknown" and counted;
- `tel`: `{"r": readings}`, the readings of the design's §4.5 only (`recorder.TEL_ENUMS`,
  `TEL_BOOLS`, `TEL_FRACTIONS`, `TEL_COUNTS`, `speed_mps`, `vehicle_class`, `weapon_preset`,
  `shield_level`, `shield_faces`): enum words only when the game's schema names them [game: T164's
  read of build 4.10.201's descriptors; `master_mode`'s from CSR's 5.0 notes, ref], bools as bools,
  fractions to 0.001, `speed_mps` to 0.1, `vehicle_class` only as `[A-Za-z0-9_]{1,64}` (else "?"),
  `weapon_preset` only as 8 hex digits of SHA-256 over a salt made at each open (`os.urandom(16)`,
  never written) and the text. Since T539 (Dec 9, the user's request: the game's state for after the
  game) also: `balance_auec` as a whole number from 0 to 2**53 (`_count`; a bool, a float, a negative
  or a larger one is no reading), the four other power flags (`power_coolers`, `power_life_support`,
  `power_gravity_generators`, `power_sensors`), and the stepped readings of `TEL_STEPS`
  (`{name: (digits, step, relative)}`: `health`, `hunger`, `thirst` to 0.1 by 1; `oxygen_frac` to
  0.001 by 0.01; `body_temperature_c` to 0.1 by 0.5; `g_force`, `g_limit` to 0.01 by 0.5;
  `altitude_m`, `radar_altitude_m` whole, by 5 m or 2 % of the value last written when that is more;
  `vertical_speed_mps` to 0.1 by 1; `heading_deg` whole, by 5 measured around the circle,
  `TEL_CIRCLE`; `hull_health` (5.0) to 0.001 by 0.01): a stepped reading is written again only when it
  moved by its step from the value last written (`rec.tel_last`, which holds the written value, so a
  slow drift is written each time it has moved a step), and always to or from 0 or null; a number not
  finite, or `TEL_MAX` (1e15) or more in size, is no reading (`_stepped_moved`). And beside `r`, the
  snapshot's `other` tree as `o` (`{"r": readings, "o": other}`): `keep_other` puts its numbers and
  flags in the same `r` under `o.` names (`o.actor.vitals.heart_rate`, a list of messages as
  `name[0]`, as `telemetry_readings.flatten` names them): a key must be `[a-z][a-z0-9_]{0,47}`
  (`OTHER_PART_RE`), a path at most 120 characters without the prefix, a leaf at most 8 steps deep,
  at most 256 leaves and 4,096 items looked at; a bool as it is, an int under 2**53 in size as it is,
  a finite float under 1e15 to 4 significant digits; **every string, an enum's word too, is dropped,
  and so is a text used as a key, null, and a list that is not a list of messages** (the writer cannot
  tell a word from a text by its value). An `o.` float is written again when it moved by 5 % of the
  value last written, at least 0.01 (`TEL_OTHER_STEPS` gives `o.actor.vitals.heart_rate` an absolute
  10), an int or a flag on any change; a dropped leaf is not counted in `refused`. Still dropped: the
  entity, the seat, the manufacturer (texts with ids, or always empty), the stream's events and every
  text of `other`. An enum word outside the
  schema's list is written as null, the same as a reading that is gone (a new game build's word reads
  null until `TEL_ENUMS` is updated). A line holds what changed since the last one written (a reading
  gone as null; `speed_mps` alone only by 1 m/s or more, or to or from 0), `r` null when the readings
  went, and a whole one (`full` 1) at the first, after a null, and every `RECORD_KEYFRAME_SECONDS`
  (300 s);
- `page`: the service's projection (the design's §4.6), only its keys (`PAGE_KEYS`: view, auto, rule,
  picked, state, where, ship, mode, master, op, stale, verified, balance, band, alerts, clients,
  scan, and since stage RC1 the twelve contract and cargo keys of "The session recorder in the service" (its `page`
  emit); any other key, a window title say, is refused). `scan` is the name the fix round gave the scan
  readings' figures (the design names no key): R3 emits them under `scan`.
  `balance` only a bool or null (shown or not, never the figure). `band` is the one key that may hold
  an object: of `BAND_KEYS` (fuel, qt, dash, gear, vtol, flight, lights, lamp, power, decoys, noise;
  any other key refuses the whole band field), up to 40 keys, each a plain value or a list (a dict
  inside it refuses the whole field, so `band.power` must be a list). A `band` that is neither an
  object nor null (a text, a list, a number, a bool) is refused (T256). Values: null, a bool, a number
  (rounded to 0.001), a text (cleaned of control and bidi characters, cut to 120 characters, refused
  when it reads as a path), or a list of up to 64 of those. `alerts` only as `kind:level` texts
  (cleaned of control and bidi characters first), the kind up to 40 characters and refused when it
  reads as a path (`PATH_RE`, T256), the level bad, warn or ok (an alert's id never fits). An emit's top-level
  keys update the projection, so `{"clients": 2}` alone is a change of `clients` only; an object value
  replaces the one before whole, and the line holds only its keys that changed (a key gone as null).
  A whole line (`full` 1) first and every 300 s;
- the service's kinds (`rule`, `master`, `reset`, `log`, `svc`) and the head's fields: names
  `[a-z][a-z0-9_]{0,23}` (not `t`, `m`, `k`, `full`), at most 16; values null, a bool, a number, a
  word of ASCII letters, digits, spaces and `_.,:;/()+%#=?!'-` up to 80 characters (no backslash) that
  does not read as a path, or a list of up to 16 of those. A `log` line with `what` "session" names
  its `first` in the index (at most 50 a recording).

**Bounds and rotation.** A recording ends with an `end` line ("bound") before it passes
`RECORD_MAX_BYTES` (64 MB, its end line included) or `RECORD_MAX_LINES` (1,000,000). After three
failed writes in a row (`RECORD_FAILED_WRITES`) it is closed with no `end` line (its index entry
says "write failed"), said once: "the recorder: 3 writes in a row failed; the recording is closed
until the next run". Either way nothing more is taken until the next `open()`. After each open:
closed recordings older than `RECORD_MAX_AGE_DAYS` (30, by their modified time), then the oldest
while there are more than `RECORD_KEEP` (200, the open one counted) or they hold more than
`RECORD_MAX_TOTAL` (512 MB), are removed: only names of the pattern that are plain files, never the
open one, never through a link (`os.remove` of the name). A file that cannot be removed (a reader
holds it) is left, the next oldest taken instead, and it is tried again at the next open. Then
`data/record/index.json` is written (`{"v": 1, "recordings": [{name, start, end, lines, bytes,
dropped, why, sessions}]}`, every recording on disk, through `atomic_write`, never through a link; a
junction there is said once and left), and again at each close. (The design's order was head, index,
rotation; the index after the rotation never names a removed file.)

**For R3 and R4** (rules of the design and of the reviews that the next stages must keep; R3 as
built keeps them, with one change: the reader's sink is the service's `_rec_sink`, which forwards
to `Recorder.emit` only while a recording is asked for, "The session recorder in the service"
below):

- R3: the rig reader's sink is `Recorder.emit` itself, and its `say=` the service's `log.warning`;
  `page` emits merge by top-level key, so send a whole projection each time, `None` for a value that
  is absent, and `{"clients": n}` alone when only that changed; `head_fields` takes the service kinds'
  rules (`{"rig": "on", "tel": "on"}` as words); `vtol` is in the stream snapshot's `withheld`, not its
  `readings`, so `Readouts.readings()` must put it in the dict it hands over; `status()["file"]` goes
  through `service.shown_path` before it reaches `status`; `atomic_write`'s temporary files in
  `data/record` are swept by the service's start-up sweep; `RECORD_TAIL_SECONDS` (330) is defined
  here for the close after the game is gone.
- With a stalled writer (review T232 note 11): a `close()` the full queue refuses leaves the
  recording open on disk until the next `open()` or the stop ends it, so an `end` line's `why` may
  come later than the service asked; a `drop` line's `n` may include emits refused after the next
  `open()` was queued; a writer fault leaves the file with no `end` line and its index entry with
  `end` null.
- R4: an axis span or a mute still open at a `lost` line, at the next `found` of the same device, or
  at the file's `end` (or its last line, for a cut file) is cut: no end position, no unmute count.

**Closed by T256 (2026-12-04):** an alert's kind goes through `PATH_RE` (`/Users/x:bad`,
`%USERPROFILE%:warn`, `~/x:ok` are refused; a bare `home` kind too, as a bare page text is: the bare
form of `PATH_RE`, which takes a bare `users` or `documents and settings` as well; `alerts.py`'s kinds
are fixed words, none of them one of these), and a `band` that is neither an object nor null is
refused. The fix round's rules that had no test (T254 finding 3; the rig part's are in "Closed by
T256" above) have one each in `test_recorder.py`: every `PATH_RE` form in a page text and in an
alert's kind (`~/` shows only there: `~` is outside `WORD_RE`), "documents and settings" in a word,
an emit of no known kind counted in `refused` and said once, an emit that cannot be judged (counted
in `errors` and `dropped`, said once), and a failed fsync and close at a recording's end (each an
error, said once; the test's fakes fail only on the open recording's own descriptor, because the
index's atomic write fsyncs too). Review T257 found two more rules without a test, now covered: the
bare form (`home` in `ThePrivacy.PAGE_PATHS`, as a page text and as an alert's kind) and an alert's
kind losing its bidi characters (`test_an_alert_kind_loses_its_bidi_characters`; that rule is older
than T256).

**Measured** [seen 2026-12-03, 1:13 to 1:31 PM, the game not running, on the code before the fix
round]: with `os.open` held on an event in the writer (`.claude/scbot/notes/T225/held_timing.py`):
1,002 calls (1,000 emits, an open, a close) from two threads, median 0.5 us, the 99th percentile 2
to 25 us, the longest 0.48 ms at the default switch interval and 0.14 ms at 0.1 ms; the first
`open()`, which starts the thread, 0.51 ms. `stop()` then `join(2.0)`: 2.013 s, the writer still
alive, the line logged once; it ended at once when the open was let go. T225's mutation run
(`.claude/scbot/notes/T225/mutate.py`, 2026-12-03 and again 2026-12-04, 10:25 to 10:32 AM): 30 of 30
caught by `test_recorder.py`. Review T254's run on the confirmed copy (R1 and R2 together): 83
mutations, 68 caught (one of them only on a rerun, its anchor first missed), T232's four real gaps
among them; of the 15 that live, 4 are harmless and 11 were rules with no test of their own (the two
"Closed by T256" paragraphs; T254's notes said 84, 16 and 12, a miscount of the one rerun). T256's
rerun of those 11 and of 2 that undo its fixes (2026-12-04): 13 of 13 caught. Review T257's rerun
of T254's whole run on T256's code: those 11 caught, the 4 harmless still live; of its own 11
mutations two lived (the bare form of `PATH_RE`, an alert's kind not cleaned), which now have tests,
and one changes nothing (dropping `encodable` on an alert, after `clean_text`). T260's rerun of
T256's 13 and T257's 11 on T256's code with the tests added after review T257 [seen 2026-12-04,
1:29 to 1:34 PM, game closed]:
13 of 13 and 10 of 11 caught, the one alive that `encodable`. `test_recorder.py`: 53 tests in 8.8 s
and `test_riginput_record.py`: 112 tests in 5.7 s [seen 2026-12-04, 1:28 PM, game closed, T256's
worktree].

## The session recorder in the service (stage R3, 2026-12-04)

Built by T227 from T220's design (§4.2, §4.5 to §4.8, §6), reviewed by T259, fixed by T268 (with
T262's ruling L1, the `tel` line's `vtol`), the fix round confirmed by T259 [built and tested
over the fakes; measured in-process
with the game stand-in, the played stream and a stand-in rig backend; not yet run with the game].
All of it is one block of `service.py` (`_setup_record` to `_rec_status`, `page_projection`,
`iso_ms`, the constants `REC_OFF_WORDS`, `REC_LOOK_SECONDS` 1.0, `REC_KEYS_SECONDS` 10.0,
`REC_EVENT_WORDS`) and one-line calls at the hooks.

- **The switch.** `record.enabled` as `config.record_setting` judged it at the start (a refused block:
  off, one WARNING "recorder: off (<words>)", the words in `status.record.why_off`), then read live in
  `_look_at_theme` (`_rec_take_switch`; a missing or damaged file changes nothing): off closes the open
  recording at once ("switched off"), on opens one at once when the game runs ("switched on"). `record`
  is left out of the restart notice (`_setting_digests`). A replay never records. **Off means nothing:**
  no `Recorder` made or called, the rig reader made without sink, `classify` or `say`, no file, no
  `data/record`.
- **The reader follows the switch.** The sink is fixed when a `RigReader` is made, so the service's
  own reader is made again whenever its sink differs from the switch (`_rec_follow_reader`, at the top
  of `_rig_turn` and at the switch): the old one stopped (it ends within a poll), the new one started
  in that turn while the game runs, with its own settle window and a `found` / `held` pair. A reader a
  test hands in is left as it is. With the sink: `sink=` the service's `_rec_sink` (forwards to
  `Recorder.emit` only while a recording is asked for), `classify=` `_rec_classify`, `say=` the
  service's `log.warning` (T239 item 4).
- **`classify(pid)`**: "none" (no foreground window), "dash" (the process of the window the service
  opened, read each turn from GameWindow's own record `_own` [verify: a browser that hands its window to
  another process shows as "other"]), "game" (the probe's `game_pids` as the last turn read them),
  "other", or "unknown" when the game's ids are not known. Two references read; no id leaves it.
- **Open and close.** A recording opens at `_game_appeared` ("game appeared"; one in its tail is
  closed first, "game appeared"), on the first turn of a service started with the game running
  ("service started": `start_reading` sets `game_running` without `_game_appeared`), and when switched on
  with the game running. It closes `RECORD_TAIL_SECONDS` (330) after `_game_gone` ("tail over"), when
  switched off, and at the stop ("service stopped"). While one is asked for, the loop turns at least
  every `REC_LOOK_SECONDS` (1 s), so the switch and the tail's end are taken within a second with no game
  running. The head line's `rig` is "on" when the service's own reader records into it, else "off";
  `tel` "on" with a stream reader; `tz` the PC's UTC offset.
- **The emits** (each an enqueue; `_rec_turn` runs before `_rig_turn` each turn, so a recording is
  asked for before the reader's thread starts and its `found` line is kept):
  - `tel` `{"r": readings, "o": other}` once per new snapshot, only while the game runs (the tail has
    life-cycle and page lines only); `o` is left out when the tree is empty or None (T539). The head
    carries `"keep": 2` (`recorder.KEEP`), so a reader can tell a recording made with T539's rules
    from one before (no `keep`). `Readouts.readings()` gives `(readings, vtol, other)` from one
    `latest()` (`(None, None, None)` when the gate is shut, there is no snapshot or the reader
    raises; `other` the snapshot's `other` dict, read only, or None): the
    snapshot's `readings` dict (a new snapshot is told by its identity) and its **withheld `vtol`**
    (T262's L1: the readings table files `vtol` under the snapshot's `withheld` part, which the page never
    shows). The line's `r` is a copy of the readings with `vtol` added when the snapshot has one (not
    None), the reader's dict never changed, so the VTOL rules and the no-VTOL item can read it.
  - `page`: DESIGN §4.6's projection (`page_projection`) at each publish whose message changed and at
    each open, the scan figures under `scan`, `band.power` a list of 1/0, `balance` a bool, alerts
    `kind:level`; `page` `{"clients": n}` when the page streams change. Since plan DX the line's
    `alerts` are the alerts that hold, dismissed on the page or not: the service writes the
    `kind:level` of the alerts it sent, then those of `alerts_dismissed` not in the list yet, so check
    C5 still sees a failed preflight the user dismissed.
    Since stage RC1 (ruling U126; parts P and R) the projection has twelve more keys,
    made by `service.contract_projection(model)` from the model that was sent, each null where its source
    is absent; 30 keys in all, the last `guild` (plan T1127): [step, first site's rating, clock running] or null (`recorder.PAGE_KEYS`):
    - `held`: the drawn contract block's `of`; on the tracker its `held` rows and `more_held` together.
    - `pinned`: that block's `pinned` (on the tracker, the leading row's).
    - `obj`: `[done, of]` from that block's `progress`: its `done`, and `done` + `open` + `failed` (the
      objectives that are not withdrawn, which is what `obj_of` counts). Not `obj_n`: that is the current
      objective's place, null with a single objective. The lead's reading of ruling U126 (Dec 10): the
      done count is what check K3 reads.
    - `ended`: on the tracker only, the newest ended row's word, one of `recorder.ENDED_WORDS`
      (Complete, Failed, Abandoned, Withdrawn: views.END_WORDS's words).
    - `tally`: Combat's `tally` as `[destroyed, crippled, lost]` (null on foot).
    - `brief`: whether the model's `brief` (Combat, Cargo) is drawn: true for an object, false for null,
      null on a view whose model has no `brief` key.
    - `site`: the on-foot site lines' words (`where`, `own`, `candidates`, as the page draws them):
      Combat's `brief.site`, else the drawn block's (on the tracker, the leading row's).
    - `manifest`: Cargo's `manifest` as `[contracts, stops, done, no_stops]`: the stop rows over its
      places and `more` together, the rows whose `state` is "done".
    - `trades`: Cargo's `trades`, its rows and `more` together.
    - `bought`: on Cargo, whether `trades.open` holds a buy (U108's open buy); false with no `trades`.
    - `cards`: on Crafting, its `cards` and `more` together (Crafting is sent since stage AC3 part V,
      when it is picked by hand).
    - `run` (part R, the lead's word of Dec 10): whether a plan run is current on the board (its
      `plan.run` not null; never the run's name); null on a board with no `plan`. Check K6 reads it.

    The writer judges each by its own rule (`recorder.PAGE_RULES`): `held`, `trades`, `cards` a
    whole number 0 to `PAGE_COUNT` (9999); `pinned`, `brief`, `bought`, `run` a bool; `obj`, `tally`,
    `manifest` lists of 2, 3 and 4 such numbers; `ended` one of `ENDED_WORDS`; `site` at most
    `PAGE_SITE` (8) texts, cleaned, cut to PAGE_TEXT and refused when one reads as a path; each also
    null. Any other value is a fault, counted in `status.record.refused`, and not written; the line's
    other keys are. `PAGE_FIELDS` (40) did not move: it bounds an object's keys (the band's 11), and the
    fullest line (29 keys, the band, 64 scan figures, 64 alerts) is written whole
    (`test_recorder.ProjectionGate`).
  - `svc` "pin set" and "pin cleared" (ruling U127, for check K7): the pin route writes the first when it
    stores a pin and the second when it clears one, with no field (never the mission id). Both are in
    `recordread.SVC_WORDS`.
  - `log` `{"what": "session", "first": <the session's first line time, UTC ms>, "change": <the
    build number when it is digits>}` at each new log session. After "game appeared" only a session
    the follower starts from then on (`follower.sessions` past `_rec_log_base`, taken in
    `_rec_game_appeared` before that turn's read, as `_ro_base` is for the stream): until the game
    empties `Game.log` the follower still holds the last run's session, and before T278 that session
    was each such recording's first `log` line [seen, the four recordings of 2026-12-04]. A service
    started with the game running (no appearance seen) takes the session it reads, as before.
  - `rule` `{seq, take: in|out, op: [before, after], master}` per press the rule took (the reader's
    `take(with_seq=True)` when it has the sink); `master` `{"master": SCM|NAV|null}` when the
    tracker's master switched; `reset` `{"why": seat|entry|game gone}` (game gone only when it
    changed the tracker); `svc` marks below.
  - `svc` "universe clock" (plan T1108 R12): `off_ms`, the game's universe clock less `rate` (6) times the real one, once a
    recording and when it moved by more than 60 s. Until T1119 it was less the real one itself, a figure that grew by 5 s a
    second, so the recordings of the morning of 2026-12-23 have the line every 1.4 s, with no `rate`: the reader prints one.
- **The `svc` words** (`recordread.SVC_WORDS`, stage R4): "game appeared", "game gone",
  "service started" (`fg`: the foreground word at that moment, from the rig backend's read-only look),
  "service stopped", "rig" and "stream" (`cond`: the condition word when it changes), "setting" (`key`,
  `value`, from the settings pop-up), "actions" (`took_ms`, once), "keys" (`n`, `non_ascii`, `astral`:
  terminal input counted in `_terminal_in`, one line per 10 s while there is typing, never the text),
  and through `on_event` (window.py, terminal.py): "window opened", "window close asked" (`why`:
  game|launcher, `windows`: how many top-level windows were asked), "window close held" (the terminal
  busy), "window closed" (`after_s`), "launcher gone" (L1), "launcher post" (LW's WM_CLOSE), "terminal
  on" / "terminal off" (a switch after `begin()`), "terminal started" (`resume`), "terminal ended"
  (`code`, `job_empty`: the job held no process once the run ended, null when the session cannot
  say), and T1243's five (`window.WATCH_MARKS`): "window minimized" (`by`: the program in front, null for
  none), "window covered" (`by`, `for_s`), "window shown" (`after_s`), "window brought back" (`ok`: Windows
  took the request) and "window left down" (`after_s`). `on_event` is guarded in each class (`_event`: a raise counted in `event_errors`, nothing else
  changes); the service's `_rec_event` keeps only null, bools, numbers and the texts of
  `REC_EVENT_WORDS` ("launcher", "game"), and in the `by` of T1243's marks a program's bare file name
  (`window.PROGRAM_RE`, or "another program"): any other text (a window title) is dropped and counted in
  `status.record.refused` (`_rec_refused`: a filter working, as the writer counts its own refusals);
  a mark that fails (an exception inside `_rec_event`) is counted in `errors`.
- **The stop.** After the last save, outside the lock: "service stopped", the close queued, the writer
  asked to end (`_rec_stop`, never blocks); after the rig's join, the writer joined for at most
  `RECORD_JOIN_SECONDS` (`_rec_join`; a writer stuck on a stalled disk is left, said once by the
  recorder).
- **The start-up sweep** covers `data/record` (only when it is a folder and not reached through a link).
- **`status.record`** ([`STATE.md`](STATE.md)): the switch in force and why it is off, the open
  recording's path through `shown_path`, its lines and bytes, the recorder's counts with the
  service's marks added; and `rig_input.record`, the reader's own counts, while it has the sink.
- **Known limit: a switch flip drops a press not yet taken** [seen, review T259]. The reader the
  service makes again at a flip (`_rec_follow_reader`) starts with no edges, and the old one's untaken
  presses go with it: a knob turn in that moment is lost and the MODE cell stays unknown until the next
  turn of the knob. It happens only when `record.enabled` is edited in `config.json` while a ship is
  flown; left as it is.
- **A switch-on in the middle of a run** starts the rig part of that recording only after the reader
  is made again (a settle window, well under a second), and the recording begins mid-run.
- **Tests:** `python -m unittest discover -s dashboard/tests -p test_recorder_service.py` (21 tests,
  about 18 s): a run's `log` line names its own session, never the last run's, also in a recording a
  switch-on opens later in that run (T299), and a service started mid-run logs the session it reads
  (T278); the switch (the code's default makes nothing, no sink, `classify` or `say`; a refused
  block; off and on in the live config); two runs with the tail patched short and every service kind,
  terminal keys through the `/terminal/keys` route, one game-gone reset, the band whole, nothing
  refused or dropped; a press with another window in front; the canaries and `refused` for a mark's
  text; `status.record`; a stalled writer; every mark through the code path that makes it (the
  window's owned launch, a close held, asked and seen done, the launcher watch's post, the terminal's
  switch, start and end through a made-up Session, and a press with the service's own window in front
  as "dash", keys counted at the close); an `on_event` that raises; the `tel` line's withheld `vtol`;
  a mark that fails counted as an error; the settings pop-up's mark, the actions mark once, a turn a
  second in the tail, a replay that never takes the switch, the start-up sweep of `data/record`.
  T268's mutation run on its final files (review T259's 29 mutations and five more, m30 to m34, by
  a script in T268's scratch folder): 34 of 34 caught [seen 2026-12-04, 2:38 PM, the game closed]. Stage RC1's: `ProjectionKeys` (each key
  from boards `board.build` made over courier.log and run_a.log; `site` and `cards` over hand-made models;
  RC1_KEYS and `run`), `PinMarkAndPrivacy` (the two marks with no field; a log holding a title, a mission
  id, an amount, a place, a handle and a player id leaves none of them in the recording), and in
  `test_recorder.py` `ProjectionGate` (each bad value a fault, the fullest line of 29 keys, `run`
  included, written whole).

### Measured (stage R3, 2026-12-04, 2:38 to 3:10 PM, the game closed) [seen]

`.claude/scbot/notes/T227/run_r3.py` and `measure_r3.py`, run by T268's batch driver: six batches of
300 s each (after 10 s of warm-up), one process at a time, off and on alternating. Each is a live
Service in-process with the game stand-in (a probe saying it runs, game ids given), the played stream
at 15 messages a second (`PlayedStream`, the speed changed every second: `telemetry` "streaming"), and
the service's own rig reader over `test_riginput`'s `Live` backend (the MTQ knob turned every 2 s, an
AB6 button flashed every 3 s; `Live` has no axes, so no axis spans were made). "Other python" is how
many other python processes ran on the PC as the batch started (other crews' work).

| Batch | Start | Recorder | Other python | CPU, % of one core | Private WS end, MB |
| --- | --- | --- | --- | --- | --- |
| 1 | 2:38 PM | off | 15 | 0.516 | 30.73 |
| 2 | 2:43 PM | on | 2 | 0.667 | 30.66 |
| 3 | 2:48 PM | off | 2 | 0.589 | 30.74 |
| 4 | 2:54 PM | on | 2 | 0.672 | 30.97 |
| 5 | 2:59 PM | off | 4 | 0.662 | 30.96 |
| 6 | 3:04 PM | on | 28 | 0.766 | 30.89 |

Medians: off 0.589 %, on 0.672 % of one core: the recorder's increment +0.083 points (target at
most 0.1); the median of the five differences between neighboring batches is also +0.083 (they range
from +0.010 to +0.151). The off batches alone spread over 0.15 points and rose through the half hour,
so the increment is near the target and inside the noise: the figures cannot tell 0.08 from 0.12.
The absolute ceiling of 0.5 % of one core is missed even with the recorder off (median off 0.589 %,
on 0.672 %; batches 0.52 to 0.77 %): it is this setup's cost (the stand-in game, the played stream,
the stand-in rig), not a recorder cost; the recorder's increment, +0.083 points, is within its 0.1
target and within the noise. Private working set at the end 30.66 to 30.97 MB in both modes (target at most 3 MB
more). Each recording: 1,280 to 1,291 lines, about 114 KB in 300 s, 0 dropped, 0 errors, 0 refused,
306 writer wake-ups (the 1 s beat); kinds head, page 158, svc 6, log, found 2, held 2, tel about
290, reset, btn 510, rule 255, rigstat 60, sync 5, end.

Where the increment goes [seen, T268's `bench.py` and a per-thread run]: the writer's own line-making
at the batches' rates comes to about 0.03 points (a `tel` emit 18 us, 15 a second: 0.027; a page
projection and its line 38 us, half a second: 0.002; JSON and the rest under 0.002), and the writer
thread's own CPU in a 120 s run was 0.031 s (0.026 points, at Windows' 15.6 ms accounting step). The
rest is the reader's recording (R2, its own thread) and the emits on the main loop, which the
per-thread figures are too coarse to split. The once-a-second turns while a recording is open cost
nothing here: with the game running the loop already turns once a second (`poll_seconds` 1.0; 305
to 312 publishes in 300 s in both modes). They add turns only in the tail, the 330 s after the game
exits (the loop would otherwise wait up to `process_check_seconds`, 10 s): not measured.

**The closing state on the page** (plan T539 §5.8, stage K2, Dec 9; DECISIONS TM-21: the user's choice of
the Designer's variant 2, a "Last known" block in the idle view, and the hand-over, the last balance in
the strip while the game starts). The service hands the board a small hint, `board_hints["last"]`,
`closing.glance`'s dict (`{"when", "cut_short", "balance", "ship", "fuel", "qt"}`, each part `{"v", "t"}`
or null; never the whole closing object, because `_board_inputs` serializes the hints every turn), and
`views.last_known` words it into the payload's top-level `last` and the idle model's `last_known`
([`STATE.md`](STATE.md), "`last`"). `glance` reads four names alone: `balance_auec` (a whole number from
0), `vehicle_class` (a class of `[A-Za-z0-9_]{1,64}`, only a key into the reference table: never shown),
and `fuel_hydrogen_frac` and `fuel_quantum_frac` only when they were last sent at or after the ship's
`s`, during its last stay. `Service._last_turn`, each turn before the board is judged (after the rig's
turn), keeps the rule:

- **Off** (`_rec_on` false: the switch off, a refused block, a replay): the hint is None and nothing is
  read.
- **At the start and after each switch-on:** `lastread.read_last` once, the hint its glance; a problem
  other than "missing" is said once a run in the log ("the closing state for the page: last.json cannot
  be read"), with no value.
- **While no game runs:** a `Recorder.closing()` object not taken yet (by identity) whose recording has a
  "game gone" mark or an end. One of a recording still open is never taken: it would read "cut short".
- **While the game runs:** the hint stays as it stood when the game appeared. After a build whose payload
  draws a live balance (`readouts.balance` not null under a rule other than `no_game` and `menu`;
  `Service._last_after_build`, called after the board's signature is taken, so the dropped hint builds
  the next board) it is None until the game is gone, whatever the stream does: an old figure never comes
  back in the middle of a session. With the stream off the live balance never comes, and the last one
  stays in the strip for the run under its own time.

No value of it is in `state.json`, `status`, `service.log` or the recording's `page` line (K2-R7).
Tests: `tests/test_closing.py` (`Since`, `Glance`), `tests/test_views_last.py` (14 tests, under 1 s:
the wording, each null case, "Ship" for an unknown class, a date on another day, the failed payload),
`tests/test_last_service.py` (9 tests, about 2 s, over `test_recorder_service.RecCase` with a log cut
in its middle so the view rule is "ship" while the game runs: the whole run, an open recording's object,
a cut-short file, the menu rule, the switch off and on, a replay, an unreadable and a missing file, and
no value outside the page).

## The session recorder's reader (stage R4, 2026-12-04)

Built by T228 from T220's design (§5, §7, §8), reviewed by T258, with T262's rulings (rounds 1 to
3) built by T261, T270 and T273, and review T272's findings fixed by T273 [built and tested on an
invented recording and a recording made by `recorder.Recorder`; not yet run on a recording of the
game]. The code is `scdash/recordread.py` (the reader and the text) and `scdash/recordcheck.py`
(the checks), with `cmd_record` in `scdash.py`.

`python dashboard/scdash.py record [RUN] [--list] [--json] [--all] [--checks] [--no-validator]
[--captures FOLDER] [--live LIVE] [--data DATA]` reads `<DATA>/record/` (default `dashboard/data`),
the matching log under the LIVE folder (found as `timeline` finds it, T222), and the Game Bar
captures folder (default the Videos known folder's `Captures`, through `SHGetKnownFolderPath`). Read
only; console only.

**T278 (2026-12-05): the first recordings' faults, fixed** (the four recordings of 2026-12-04 read
right since [seen, the game closed]):
- **The log** (`log_for`): a recording's `log` line counts only when its session's span (first line
  to last, `timeline.list_sessions`) overlaps the recording's, so a stale first line (the last run's
  session, which a recording opened at "game appeared" carried before T278) is passed over; by time,
  the session overlapping the recording most wins (one that ended within `LOG_SLACK_MS`, 60 s, before
  it still counts, its gap against it).
- **Open, not cut short:** a recording with no `end` line is `open` (`Recording.open`) when the index
  does not have it closed (no `end`, no `why`) and its last line is at most `OPEN_FRESH_S` (2.5 min)
  old: the writer writes a `sync` line every 60 s while a recording is open, through the service's
  tail too. The last line is the last in file order, so a clock set back during a recording does not
  make an open one read cut short, and a last line in the future (the clock set back since, no sync
  after it) reads cut short until a sync comes (T299). No `Problem` line then (a torn last line is the write in hand); the list's Ended column
  says "open", the header "open: its last line so far at ...", `--json`'s `recording.open` is true,
  and a window past its last line "is still open, not yet past it". Older and silent: cut short, as
  before.
- **Dates:** every date printed is the local date of the time beside it. Evidence lines open with the
  local date of the recording's start (the name's date is UTC), a moment on another local date
  carries its own (`Context.at`; a line that opens with one is not prefixed); the text's header gives
  the end's date when it differs, and the timeline a line with the new date at local midnight.
- Items 12, 26 and 27: their bullets below.

- **Time.** The reader orders lines and measures every duration (a hold, a check's window) by `m`,
  the recording's monotonic clock, never by `t`. Each line is shown at `m` plus the offset of the
  latest `sync` at or before it (what the writer stamps). A `sync` whose wall offset moved more than
  1 s (`STEP_MS`) is a step of the PC's clock: a `Problem` line and an SVC line, and the times after
  it are re-based. Log entries and captures (wall-clock times) are placed on the recording's clock
  through the segment whose wall range holds them. A step back makes a later segment's wall range
  overlap an earlier one's, so the segments are cut into epochs at each backward step: a log's
  entries, taken in their order, move to the next epoch when their own times jump back by more than
  1 s; a capture goes to the first epoch whose range holds it. A recording's length is on its own
  clock, and a capture is inside it when a segment's wall range holds it.
- **A file's faults:** a torn last line, unreadable lines and lines whose values are not of their
  kind's type (a list where a button number goes, an int beyond 2**53, a float that is not finite,
  nesting past four levels) are skipped and said, never fatal; no `end` line is said with the index's
  `why` when it has one, printed only when it is one of the writer's words ("write failed", "fault",
  a close word), else as "other"; a span or mute still open at a `lost`, at the next `found` or at
  the end is cut (no position, no unmute count); a press with no release says so; a release with no
  press says so unless its button was in the device's `held`.
- **The log** comes only as `LOG_FIELDS`: kind, time, and for a joystick its number and AB6, MTQ or
  "other device"; a profile as "MOZA" or "another"; a vehicle class only as `[A-Za-z0-9_]{1,64}`;
  the session start's build number. Never a handle, shard, address, session id, location code, id or
  text (the canary test plants a handle, a shard, an address and another player's name).
- **Captures:** `<title> M_D_YYYY H_MM_SS AM.png` (and `.jxr`, counted once), the form seen on this
  PC; local time turned to UTC with the PC's zone; a file time more than 120 s from the name's is
  said. The title is printed only when it is "Star Citizen" or "SC Dashboard", and the file name only
  then; any other is "another window". Folders as `%USERPROFILE%\...`.
- **The text:** a header (start, end and why, length, rig and telemetry, lines, how the log was
  matched, the captures folder, each problem), then one line per entry: `SRC  HH:MM:SS.mmm  text`.
  A press shows its hold (`AB6 4  held 142 ms  game`); TEL and PAGE show what changed (speed only
  moves of 5 m/s or more, or to or from 0, unless `--all`); a rule whose order differs from its
  presses' times beyond their error bounds is marked. An `svc` line of a word in `SVC_WORDS` is
  printed with all its fields; any other word alone, without its fields.
- **`--json`:** `{"recording", "entries", "captures", "checks", "bindings", "stats"}`; each capture
  inside the recording with the page and readings then, the presses of the 10 s before and the log
  entries within 30 s; `stats` per button (count, shortest, median, longest hold), per device
  (`rigstat` sums and maxima), knob skips and knob moves not judged, unexplained master flips and
  flips not judged, and `vtol`: per vehicle class the `vtol` words seen, its outgoing moves (the ship
  powered at both values), its moves to DEPLOYED without power (`to_deployed_unpowered`) and whether
  the page drew the VTOL row (what the first recordings holding `vtol` are read for, T262 M1 and M2).
- **The checks** (`--checks`, or in `--json`): DESIGN §8's 54 items with their buckets, and since stage RC1
  part R the seven K checks after M13 (61 items in all; "The checks K1 to K7" below); over several
  recordings an item's verdict is differed if any run differed, else agreed, consistent, noted, seen,
  not yet. `noted` (T262 R8): an observation item came up and its evidence line is the answer; items
  7 and U2 give it. Item 28 reads the validator's result (`--checks` runs it): `agreed` on exit 0
  with MISMATCH, INPUT-DIFF and LEFTOVER all 0; `differed` only when its counts line shows one of
  them above 0 and it printed no NOTE (`MOZA.xml` edited after the game last wrote its export);
  `seen`, with the reason, when it was not run, did not finish, printed no counts line or printed the
  NOTE. A multi-part item's headline is `differed` when any part differed, else its least settled
  part; item 20 (T262 round 3) has a part per control, decoy and noise, and is `not yet` while one of
  them has not come up; over several recordings each part is combined first (`ALL_PARTS`), so decoy
  in one run and noise in another can make it `agreed`. A capture item's ask falls away when a
  capture of the game's window ("Star Citizen") is named from the moment the ask names to 10 s after
  it (a capture named before the moment does not count: names are to the second); the evidence then
  names the capture.
  - Items 17 (Coupled), 19 and U3's stick part take the same preconditions as the rules, and rest on
    a reading not changing, so they are watched as a no-change verdict is (T262 R9): 17's Coupled
    part is `agreed` only with `coupled` steady and the page fresh and the recording unbroken to 8 s
    after the tap (a change inside the window is `differed`, a later one `seen`); U3's stick part
    needs the speed 0 to 5 s after the span and the page fresh to then; item 19 is never `differed`
    (no move of 1 m/s in 2 s is `seen`: a short push or the speed cap looks the same), and its
    `agreed` needs the speed steady (no change recorded) in the second before the press (T262 round
    3).
  - M1 and U3's MODE part read the page's word only when page lines exist and the page was fresh
    with the band drawn at the moment read (review T272); else `seen`. M1 reads at 2 s after the
    knob press, or just before the next press: SCN is `agreed`, any other word `seen` with the word
    in the evidence, never `differed` (the MODE rule shows "?" by design, and a seat may refuse Scan;
    a `differed` would need the operator rule's own word). U3's MODE part is the page's:
    `consistent` when it shows no MODE word, `differed` when it shows one.
  - U1 (a ship without VTOL, T262 R2) comes up for a stay begun inside the recording (a spell of
    `in_vehicle` in one class; one already running at the first reading does not count) with the
    pilot's seat, a recorded `vtol`, every value of it DEPLOYED, the engines on and off the ground at
    some moment, in a class never seen going out: `consistent` when the page drew no VTOL row,
    `differed` when it drew one, the class named (whether it has VTOL is the fleet table's fact); no
    `vtol` recorded is `not yet`, and a row drawn for a class never seen going out in a stay that does
    not qualify is `not yet` with that line. R3 records `vtol` in its `tel` lines (T262 L1, "The
    session recorder in the service" above); a recording without it reads U1 `not yet` and the VTOL
    rules `seen`.
  - Item 4 is `seen` for an Off whose end says `job_empty` null, or whose 30 s the recording did not
    see. Item 10's key part, like every toggle rule, is `agreed` only both ways; item 10's "SHD off in
    NAV" is `seen` on 4.10, where the master word comes from the rule that reads the shield flags
    itself (it is checked only with 5.0's `master_mode` reading); U13 (a contract) is `seen`
    (the log's own checks are read with `timeline`); M2 to M5 are the toggle from GUN or SCN (verify 2),
    from MSL (3), from MINE (4), from a MSL the knob set (5).
  - Item 12 (T278, T299): the page shows the master alone from a seat reset to the first knob press,
    the first master switch (`master_switch_after`, which gives its moment and new word: the `master`
    lines, the first word after a reset, in the reset's own turn too, no switch; a later reset starts
    the count again) or the recording's end, whichever comes first. A "/" word in that span is
    `differed`, except one naming the switch's new master at most `SWITCH_SLACK_MS` (1 s) before its
    `master` line, which is the switch's own (in the four recordings of Dec 4 every switch's page
    line came at its `master` line's own moment or 15 to 16 ms after it, never before [seen, T299]).
    The word after a switch follows the operator rule (TM-12: "NAV/?" when no press settled the
    operator) and is given in the evidence, not judged. A reset whose span is empty (the knob, a
    switch or the end inside the page's 2 s) is listed with what ended it and how long after the reset;
    with no reset judged the item is `seen`, else `consistent`.
  - Item 26 (T278; on readouts' jump rule since T317, 2026-12-05): a jump is a spell in which
    readouts' jump rule (`readouts._jump` over `readouts.JUMP_RULE`, the rule the page's speed dash
    follows: `jump_spells`), with the drive's mark at its start since T761 (`readouts.JumpMark`,
    walked over the readings at each change and a turn, `recordcheck.TURN_MS` 1 s, before it, the
    class as the vehicle's key: Arena Commander's NAV with ESP off all flight is no jump), reads true, with or without a quantum arrival in the log.
    Since stage B2 (DECISIONS TM-29) a recording that holds 5.0's `qt_state` takes that word instead
    (TRAVELING to its end), as the page does. FOLLOW_MS into
    the spell the page must show the speed dash and MODE NAV (`agreed`, else `differed`; its stale
    mark and QT given), the band drawn and the spell longer than FOLLOW_MS (else `seen`). A quantum
    arrival in the log of the ship the readings say the pilot is in, within `JUMP_NEAR_MS` (10 s) of
    a jump, is named in its line. In the recordings of 2026-12-04 and 05 the rule held through 13
    jumps and none of the other 23 spells of the old `speed_limiter` and `esp` pair (seated in a dark
    ship, powering up or down, landing in SCM with the gear down) [seen, T292]; 5 of the 13 logged an
    arrival, two were a route's first leg, one ended when the pilot left the seat in the middle of a
    jump that the next spell, from their return to the seat, saw arrive, and five were short hops to
    a marker, which log none (jumps by the frozen speed and the location streaming [inferred,
    T292]); over those recordings
    `scdash.py record --checks` judges the 13, each `agreed` [seen, T317]. What the reader cannot settle is `seen` and judges
    nothing, as item 12 does: a spell in which the rule reads null (not known: one of its readings
    not sent; listed with the readings' names), an arrival with no jump around it (one by a spell of
    null names what is not sent), naming no ship, or at a moment the readings give no ship (the
    stream off, T299); an arrival naming another ship than the readings' is not counted. The dash
    alone is no jump: it shows whenever the speed is not sent (a power-off, a seat change). An
    arrival is matched by class alone (the log's whitelist keeps no vehicle id), so another ship of
    the pilot's class arriving during a jump would be named; in all 32 logs with arrivals, every
    arriving vehicle had also selected a quantum target in that log [seen, review T289].
  - Item 27 (T452 PLAN §7, ruling 3; T278 before it) reads the marks as `window.py` writes them since
    T452: "launcher post" P (LW's WM_CLOSE), "launcher gone" G the launcher's end itself, with
    `waited` true when the wait on its process saw it and false when a look did (up to
    `LAUNCHER_LOOK_MS`, 5 s, after the end; held equal to `GameWindow.LAUNCHER_LOOK_SECONDS` by a
    test), and the launcher's "window close asked" A (`why` "launcher", or none), looked for from P.
    P, G or A missing: `seen`, naming which came. A G without the `waited` key is a recording from
    before T452, whose G was the exit taken 5 to 10 s after the launcher's end: the whole item `seen`
    ("recorded before T452"), so nothing rests on that old 5 s. Two parts. The launcher, g = G - P:
    `agreed` when g <= `LAUNCHER_MS` (3 s), whatever `waited` says; past that `seen`, never
    `differed` (the plan review's F5: how long the launcher takes to close is not the dashboard's
    doing, and nothing measured yet rules out 3.1 s for a healthy quit). The window, a = A - G:
    a < 0 `seen` (the marks out of order); a "window close held" mark from G to
    min(A, G + `QUIT_WINDOW_MS`) `differed` (a busy terminal held the launcher's close, U12's
    signature); a > `QUIT_WINDOW_MS` (1 s) `differed`; else `agreed` with `waited` true and `seen`
    with it false (the end seen by a look, up to 5 s late). A held mark later than 1 s after G is
    not that hold: the part is judged by a alone. `waited` is read by key and as a bool (`is True`).
    `QUIT_WINDOW_MS` is the plan's `WINDOW_MS`, renamed because `WINDOW_MS` is the presses' 3 s.
  - U12 ("Quit while the panel works", T452 PLAN §7, ruling 2): since TL-12 the window closes with
    the launcher whether the terminal is in use or not, and that is what it checks. The first that
    fits: a "window close held" mark 0 to `QUIT_WINDOW_MS` after a "launcher gone" mark with no
    launcher ask from G to just before it is `differed` (the launcher's close was held: how a
    recording from before T447 reads); else the first launcher ask with `in_use` true (read by key,
    `is True`) is `agreed` when a "window closed" mark follows it, `seen` when none does; else not
    yet. A hold later than that second (the launcher closed by hand in play, then the game's own
    close held by a busy terminal, which TL-9 keeps) is neither U12's nor item 27's (F5, C-R6).
  - M11 (T262 R7): a knob move is judged when it ends on a press and the recording watched the knob
    since the last position (no `lost` or `found` of the MTQ, no `drop` line, no mute of 17 to 21; a
    `held` position is compared from, never to); at least one judged move and no skip is `agreed`, no
    judged move `not yet` (the moves not judged listed), a skip `seen` while `KNOB_SKIP_CONFIRMED` is
    False (a fast turn may send no detent), `differed` once the lead sets it.
  - M12 (T262 R6): a flip is the master word going from SCM to NAV or back, a spell of no word under
    3 s between them part of it; it is judged only with the page fresh, the band drawn, the recording
    unbroken and the pilot seated from 8 s before it, and explained by a NAV key press from 3 s
    before it; every judged flip explained is `agreed` ("N master flips, each with its NAV key
    press"), one unexplained is `seen` with the ask "did you switch it from the keyboard?", never
    `differed`; no judged flip is `not yet` (flips not judged listed). M13 is `seen` with its ask
    marked "only if a capture or you report a wrong word".
- **The rules** (`BINDINGS`, DESIGN §7.2): every precondition as the design lists it, and the
  window observed whole (the recording does not end, stop or tear inside it, and no `drop` line falls
  from the press to 2 s after the window: `seen` naming why); no other control of the table pressed
  from 3 s before the press to the window's end (an earlier control's own window is still open); no
  change of the power plants and no master flip from 8 s before the press (`SLOW_MS`) to the window's
  end, and no press of power off, Flight Ready or the NAV key in those 8 s, unless that reading is the
  rule's own (power off and Flight Ready own the power plants, the NAV key the master word: T262 R10,
  round 3; how long a power-up keeps moving readings is [verify]: raise `SLOW_MS` if a recording shows
  longer). The recording's first value of the power plants counts as a change, so a press in the
  stream's first 8 s is `seen`; no mute of a listed control there; the `scm` precondition at the
  press and at the window's end.
  - The same control pressed again inside one window (T262 R5): a press whose previous one (within
    3 s) had not shown its change by 1 s before it is `seen`; a change recorded before the next press
    is the first press's own, one recorded at or after it `seen`; with a next press and no change, a
    set or count rule is `differed` and a toggle rule `seen`.
  - A verdict that rests on nothing changing (`differed`, `not taken`, `agreed` for the cleared gear
    toggle) also needs, to 8 s after the press (`WATCH_MS`: the window plus `telemetry.STALE_S` plus
    2 s), the reading unchanged, the page fresh and the recording unbroken, and the rule's
    `differed_ok` (False on boost: its no-change is unconfirmed). Boost is `agreed` only when the
    change is recorded while the button is down, and needs the engines powered. The evidence line
    gives the reading's change as "from X to Y". A toggle's binding verdict (`--json`'s `bindings`) is
    `agreed` only when presses from both of its states agreed; one way only is `seen`, with a `note`.
  - The VTOL rules (T262 R1) need the ship powered (both power flags true at the press and the
    window's end, neither changing from 1 s before); VTOL off counts only a DEPLOYED the recording saw
    being entered (from RETRACTED or RETRACTING, the pilot in one class with power since); VTOL on's
    `differed` alone needs the class to have gone out before (an outgoing move, RETRACTED or
    RETRACTING to DEPLOYING or DEPLOYED with both power flags true at both values, in an earlier
    recording or earlier in this one; the power-on move and an unpowered move to DEPLOYED do not
    count); "not in a quantum jump" is the page's `band.dash` not true.
  - Flight Ready (`js2_button24`) is `confirmed` False [verify]: every verdict `seen` once its
    preconditions hold (a failed precondition is the why), naming what it would give. **The lead
    clears the mark** (`confirmed=True` in `recordcheck.BINDINGS`) once a recording shows
    `power_engines` flip at a press. The speed limiter (`js2_button13`) and G-safe (`js2_button16`)
    are judged by the pilot's switches, `speed_limiter_available` and `g_safe_available` (the stream's
    `.enabled`), and confirmed since T1083 (Dec 19), with one precondition, the engines on: the switches do
    not move in a jump or a boost by themselves [seen, two recordings]. A recording from before that day has
    no such reading, so a press there would read `seen`.
- **The page's RC1 keys:** the reader's `SHAPES["page"]` knows the twelve keys of stage RC1 (a value of
  another type skips the line, said as the other shapes are); a recording from before RC1 has none of them
  and reads each as null.
- **The log's new kinds (stage RC1 part R).** `recordread.log_entries` reads the log with `_FactReader`, a
  `pipeline.LogReader` that wraps each new state's `apply` and keeps, per event, facts read from the state
  just before and just after it (the plain reader's state is the one after the whole log). It reads the
  log as `timeline.run` does (a `PSOCacheGen` log refused the same way). `LOG_FIELDS` gained, each a
  bool, a word of a fixed list or a small number, never an id, a title, a handle, an amount or a place:
  - `contract_accepted`: `new` (the number of active contracts rose by one; a re-accept raises nothing).
  - The end lines (`contract_complete`, `contract_failed`, `contract_withdrawn`, `mission_ended`,
    `mission_ended_push`, `mission_left`): `ends` (the active count fell by one on this line), `end` (the contract's end
    word after it, `END_WORD`, views.END_WORDS's, else "other"), and on the line that ended it `lines`
    (the families of end line that came for that contract in the whole log: "notice", "end_mission",
    "push", "left", grouped in memory by mission id, which is never written). The push also has `state`.
  - The objective notices: `cargo` (the contract's view is "cargo"); `objective_complete` also `up` (it
    completed an objective still open: a push may have done it first).
  - `objective_upserted`: `state` ("completed", "in progress", else "other"), `notice` ("open": a notice
    named that objective and it is still open, so the push completes it; "done": named, no longer open;
    "none": no notice named it), `cargo`.
  - `commodity_buy`, `commodity_sell`: no field.
  - `vehicle_destroyed`: `vehicle_class` as before, `by_user` (the line raised the tally's kill side:
    the state's own test, its destroyed or crippled count rose), `own` (the user's vehicle, the state's
    test read before the line), `level` (the level it went to, 0 to 9), `reason` (`REASONS`: Combat,
    Collision, SelfDestruct, GameRules, Ejection, else "other").

  These print in the timeline as other log fields do, except the `objective_upserted` lines, which the
  plain `record` printout leaves out (`recordread.PLAIN_HIDDEN`, the lead's ruling on review T591 G1:
  1,356 of them over the 48 recordings on this PC on Dec 10); they stay in `--json`'s entries and in
  the checks' log.
- **The checks K1 to K7 (stage RC1 part R).** `recordcheck.CHECKS` has seven rows after M13, bucket
  "Auto" (61 items in all; the pinned 54 are the rest). Each comes up at a log entry and reads the page's
  projection within `K_MS` (5,000 ms of the recording's clock) after its moment. Not judged (`not yet`):
  a recording whose page lines never held the key the check reads (one from before RC1; a key always null
  is not kept as a series either), a window the recording did not observe whole (`unseen`, asked first,
  as the older checks ask it: the recording ends inside the window, or lines were dropped there; review
  T591 F1), and a moment with no page line yet, no page open (`clients` not a positive whole number) or
  the readouts stale (`stale` true), at the moment or at any change through the window (`k_why`). Counts
  moved by entries less than 5 s apart are judged together (`_clusters`): the
  count after the last against the count before the first plus their moves. Evidence names times and
  counts only.
  - **K1** (`held`): an accept with `new` raises `held` by one; `noted` when `held` was null before; an
    accept and an end within 5 s are `noted`, not judged one by one.
  - **K2** (`held`, `ended`): the line with `ends` lowers `held` by one; on the tracker (view
    "contracts" in the window) the newest ended row's word is the line's `end`, judged on a change: a
    word that did not change and already read the end's (an earlier end's) is `noted`, not judged, since
    a page line repeating a value writes nothing (review T591 S4); always a `noted` line naming the end
    lines that came (`lines`).
  - **K3** (`obj`, first number): a completed push with `notice` open raises the done count (counted
    with an `objective_complete` that has `up`); judged only with `held` 1 through the window; a push
    with `notice` none or done is `noted`.
  - **K4** (`tally`): a `vehicle_destroyed` with `by_user` raises the destroyed count (level 2) or the
    crippled count (level 1, not judged with a destroying line within 5 s); a `noted` line with the
    reason word.
  - **K5** (`manifest`, third number): an `objective_complete` with `cargo` raises the done stops,
    counted with the cargo push that completed it first: a notice with `up` false logged within 5 s
    after a cargo push that completed an open objective joins that push's group, moving nothing itself
    (review T591 F2; the entries carry no id, so the time ties them); `noted` instead of `differed` when the stop
    count moved or exceeds 16 (`MANIFEST_ROWS`, views.MAX_MANIFEST_STOPS: rows can be cut); `noted`
    lines: whether a `reward` line followed within 60 s, and the stops before and after (S7, S8).
  - **K6** (`run`, `held`, `picked`, `view`, `rule`): a `commodity_buy` with `held` 0 or null and `run`
    false shows view "cargo" by rule "bought"; `not yet` with `run` true, a view picked by hand, or
    `held` above 0; `noted` when a rule above `bought` (`ABOVE_BOUGHT`, rules.RULES's order) held the
    view, or `run` null at the buy; only `else` there is `differed`.
  - **K7** (`pinned`, the `svc` marks): a "pin set" mark is followed by `pinned` true within 5 s, and
    `pinned` is not false at any later page line (with a page open) from the first true until a
    contract's end (`ends`), a "pin cleared" or another "pin set"; a null `pinned` throughout is `noted`.
    Only the pinned contract's own block counts (review T591 F3a, `_pin_read`): Now, Mission and the
    tracker draw the leading contract, the pinned one while its pin stands (`LEAD_VIEWS`); Mining,
    Salvage, Combat and Cargo (`OWN_VIEWS`) draw it only when it is of their kind (views.own_contract),
    so a false there is no answer either way unless `pinned` read true in that view during the watch or
    `held` reads 1. A false from 5 s (`K_MS`) before a contract's end on, that end being from 5 s before
    the pin set on, is the end's: `noted`, no verdict (F3b). The watch stops 2 s (`DROP_SLACK_MS`) before
    a `drop` line (F1).

  **What K6 can and cannot tell:** with `run` recorded it knows whether a plan run was current; it
  cannot see the rule's other inputs (the game state, `BOUGHT_HOLD_S`), so any rule above `bought` after
  the buy is `noted`, not `differed`. Recordings from part P alone (no `run`) are `not yet`.
- **Checks K8 to K15 (stage RC2, `c8685df`).** Five gather evidence and answer
  `noted` only, whatever they see (K8, K9, K13, K14, K15); three compare the page with the log (K10,
  K11, K12). Every one is `not yet` on a recording without RC1's `held` key (`_rc1`), and for any
  moment whose window `k_why` refuses (the recording did not observe it whole, no page open, the page
  stale).
  - Their facts are `recordread.K_FIELDS`, read from the state before and after each event like RC1's,
    but they go only into the checks' log (`log_read`'s third value, merged by `_context`):
    `log_entries`, `record --json` and the plain printout keep RC1's entries (the lead's ruling, option
    (b): [`DECISIONS.md`](DECISIONS.md) TM-23). One new log kind is printed: `channel_joined` with
    `own` (the state's `_mine` test; the ship's name and owner are never kept).
  - K8: an `<EndMission>` line whose Reason text is one of `recordread.TIMEOUT_REASONS` ("Delivery
    Window Expired", global.ini `haulcargo_fail_timeout`; "Time expired",
    `hexpenetrator_incursion_failure_outoftime` [game]): the event time since its accept beside the
    record's `deadline` (briefs.json by the contract's internal name, held in memory) read as minutes
    and as seconds. Another reason never comes up. The reason text is never kept, only "timeout" or
    "other".
  - K9: the mission ids active at the end of the session log before the recording's (`_log_before`,
    `held_at_end`, memory only), and when and how each was first named again in the recording's log
    (`again`: "accepted anew", "an objective notice", "an objective push", "an end line", "a marker
    line"). Never an id.
  - K10: a knob press to 4 or 5 in the pilot's seat of a ship whose refdata job is null (`_ship_info`
    on the stream's class): the page's view of the operator word by rule `operator` within 3 s; the
    MODE word (`op`) "?" is `seen`; a rule above `operator` holding the view is `noted`. No ship of the
    Dec 10 fleet qualifies (the Hyūn left on Dec 7).
  - K11: a law notice that raised an alert (`alert`, its `kind:level` word from
    `alerts.EVENT_ALERTS`: "Law:warn", "Attacked:bad"): that word once more in the page's `alerts`
    within 5 s; `noted` when the list was at `alerts.MAX_ALERTS`.
  - K12: rule `contracts`'s own condition (`recordread._tracker_now`, which calls `rules._tracker`
    and `rules._worked_since_accept` on the reader's state, with no pin) turning true, then the first
    objective event that works a contract while it holds (`worked`, the contract's view word). First
    half: `view` "contracts" within 5 s; second half: the worked contract's view by rule `contract`
    within 5 s of the event. Each half is judged on its own window and named. `not yet` with `pinned`
    true, a `pin set` mark in the span, `pinned` never false, or a hand-picked view.
  - K13: each accept that raised the count, the event time to its contract's first objective notice
    (`first_ms`) or that none followed; then the longest, beside `ACCEPT_BURST_S`.
  - K14: a vehicle destroyed by you while the leading contract (no pin) has an encounter with
    `classes` in briefs.json (read whole by `load_briefs`, since RefData's slim loader drops them,
    ruling U36): whether the class is in a group's list.
  - K15: an own ship's channel joined: the rig's presses and the stream's locomotion, crew_role and
    class in the 3 minutes after.
- **Which K checks have come up** [seen, the reader over the 48 recordings on this PC, Dec 10 and
  11]: only in the two recordings of Dec 10 that hold RC1's keys (5:18 PM and 6:08 PM): K3 agreed;
  K1, K2, K13 and K15 noted; K9 noted in the 6:08 PM one. The rest are `not yet`.
- **The names.** A K name in this file is a check: `recordcheck.CHECKS` ids "K1" to "K15", functions
  `k1` to `k15`, beside the ids "1" to "28", "U1" to "U13" and "M1" to "M13". Plan T539 named its two
  build stages K1 and K2 (the closing state; *The closing state's reader* below), and code comments
  still say "stage K2": in words, "check K5" is a check and "plan T539's stage K1" a stage (ruling
  U117).
- **`record --checks` prints at most `CHECK_LINES` (8) evidence lines** of an item and then "... N more
  lines (--json lists them)"; a multi-part item lists its firm part's lines first, and over several
  recordings a recording's firm verdict's lines come first (the parts are merged as before). Found on
  Dec 10: item 9 of the 3:21 PM recording read "page differed" with its page line thirteenth, unprinted.
- **What R3 emits for the reader:** the `svc` words of `SVC_WORDS` ("game appeared", "game gone",
  "service started" with `fg`, "service stopped", "rig" and "stream" with `cond`, "setting" with
  `key` and `value`, "actions" with `took_ms`, "keys", "window opened", "window close asked", "window
  close held", "window closed", "launcher gone", "launcher post", "terminal on", "terminal off",
  "terminal started", "terminal ended" with `code` and `job_empty`; T1243's "window minimized" and "window
  covered" with `by`, "window shown", "window brought back" with `ok`, "window left down"; R3 also gives "window close
  asked" `why` and `windows` (since T452 also `own`, the record was the window this run opened, and
  `in_use`, the terminal was in use, false for the game's close), "launcher gone" `waited` (T452: the
  look was the one the wait on the launcher's end asked for; items U12 and 27 read `in_use` and
  `waited`), "window closed" `after_s` and "terminal started" `resume`, which the
  text prints as fields of a known word); `master` lines as `{"master": word}`; `reset` with `why`
  ("seat", "entry", "game gone"). A word changed in R3 changes `SVC_WORDS` and the checks that read
  it (3, 4, 27, U11, U12).
- **Tests:** `python -m unittest discover -s dashboard/tests -p test_recordread.py` (126 tests, about
  2 s; the module map's `tests/` row lists what they cover; `FirstUseFaults` holds T278's, each failing
  on the code before it; `ReviewFixes` holds T299's, for review T289's findings, each failing on T278's
  code or under the review's mutation it names; `QuitAfterTL12` holds T452's, items U12 and 27 after
  TL-12, failing on the code before T452 but for three that pin what did not change: `test_u12_not_yet`,
  `test_27_the_sample_recording_as_it_is`, `test_the_54_stay_54`). T273's mutation run on its final files
  (review T272's run, adapted, and 17 new mutations): 75 of 77 caught; the two that live (K14, K50)
  no recording can tell apart from the code [seen 2026-12-04, T273, the game closed]. Stage RC1's:
  `RC1PageKeys` (series, old recordings, shapes) here, and `tests/test_recordcheck_k.py`: per check agrees,
  differs, never comes, page not open (and stale, and closed inside the window); K2 with the notice alone,
  the push alone, both, all three; K3 a push no notice named; K6 a hand-picked view and a plan run; the
  seven `not yet` on a recording without the keys and on the pre-RC1 sample; the log kinds over an
  invented log (and nothing private in the entries or their text); `run` in the projection and the
  writer; item 9's line order and cut. The pinned counts moved with it: `test_recorder` (29 keys,
  `fullest` has `run`), `test_recorder_service` (RC1_KEYS and `run`), `test_recordread` (54 + `K_CHECKS`).

## The closing state's reader (`scdash.py last`, plan T539 stage K1, 2026-12-09)

Built by K1A from plan T539 §5.4 and §5.6 (`.claude/scbot/notes/T539/PLAN.md`, git-ignored) [built
and tested on invented recordings, a recording made by `recorder.Recorder` and the sample of
`tests/samples/record/`; run once on this PC's recordings, the shape looked at]. The code is
`scdash/closing.py` (the fold, shared with the writer) and `scdash/lastread.py` (the reader and the
text), with `cmd_last` in `scdash.py`.

`python dashboard/scdash.py last [RUN] [--list] [--all] [--json] [--data DATA]` prints what is known
of the game's state now, each value with the time it was last known, for after the game. Read only;
console only.

- **No RUN:** `closing.merge` of `last.json`'s items and the newest recording's own fold (the lines
  `recordread.load` reads, a torn last line skipped); the recording named is the newest one. With
  RUN (a name or a piece of one, as `record` takes it): that recording's fold alone, no base, and
  `last.json` is not read.
- **The times** (`closing`, "Times"): an item current at the quit has the "game gone" mark's time;
  one that went earlier (hydrogen fuel with the engines off) the line that took it away; in a
  recording cut short, its last line's. Local, from the PC's zone; another day than today carries
  its date ("Dec 8, 8:03 PM"); an item older than the recording's start ends with "(an earlier
  recording)" (carried forward in `last.json`).
- **The groups:** You (balance, seat, the vitals), Ship (class, type, fuels, gear, VTOL, landed,
  lights, LAMP, the power flags, each `warn_*` that is not NOMINAL, decoys, noise), Flight (speed,
  altitudes, vertical speed, heading, g, boost), The page (`page.state` to `page.op`). The rest (the
  `o.` names, other readings) only with `--all`, under Other; without it, a line counts them. A
  fraction prints as a percent to 0.1, the balance with thousands separators. **VTOL** (T555): the
  Ship group draws it only when the recording read shows the VTOL word of the closing state's class
  changing within one stay (`lastread.vtol_moved`, the band's rule, DECISIONS TM-19); otherwise the
  reading, which the stream sends for a ship without VTOL too (the C8R Pisces read DEPLOYED all
  through Dec 9's 3:06 PM recording [seen]), is listed under Other as `vtol` with `--all`, and kept
  as it came in the recording, `last.json` and `--json`. Tests: `test_lastread.TheVtol` over
  `tests/samples/pisces_vtol.jsonl`, that recording cut to six readings.
- **The log's part:** from the session summary in `data/sessions/` whose `start` is within 60 s of
  one of the recording's `log` lines' `first` (the newest first), and whose `end` is not more than
  60 s before the recording's start (a recording opened at "game appeared" can carry the run before
  as its first `log` line, T278 fault A): how and when it ended, the last place, the ships, the
  contracts still open (count and titles, which the summary has scrubbed already), refinery orders,
  trade totals. None found: a line says so.
- **`Problem:` lines**, each once: `last.json` missing, unreadable, or reached through a link or a
  second name (`server._plain`, the folder too); the recording cut short (no `end` line and not
  open, as `recordread` judges it); and the self-check: when the newest recording has its `end` line
  and `last.json` names it, each item of the fold must be in `last.json` with the same value, type
  and time, else "last.json and the recording disagree on N items (a, b, c)" with at most three
  names. A `Problem:` line never holds a value, nor a path beyond a file's name.
- **`--json`:** `{"recording", "items", "summary", "problems"}`, the items with their raw times (UTC
  ms).
- **`--list`:** one line a recording, newest first: its start, its end (else its "game gone"), its
  `why`, and the balance at its close: from `closings.jsonl` when that file exists (the last line of
  a name wins; a recording not in it yet, the open one, is not listed), else by folding each
  recording on disk.
- **Exit code** 0; 1 with "no recording yet" when there is neither a recording nor a `last.json`.
- **`record`'s text** (plan T539 §5.6, last bullet): a TEL line shows only the names of
  `recordread.TEL_SHOWN` (the 44 the writer kept before this plan, fixed in the reader); every other
  name, the balance among them, only with `--all`. `--json` holds every name (its speed changes are
  filtered as before unless `--all`). So a timeline pasted as evidence holds no balance unless asked
  for.

Tests: `tests/test_closing.py` (32: each rule of `take`, the three cases of "Times", `base`,
`MAX_ITEMS`, `as_dict` and `load` round trip, `load` dropping each bad part alone, `merge`, hostile
input of every JSON kind at every key, ints as bools, a `t` of 2**70 and a float `t`, NaN, a
10,000-character text, 5,000 names, a dict that raises, the name pattern equal to `recorder`'s, the
module's two imports), `tests/test_lastread.py` (17: the text's groups and lines, the date on another
day, "(an earlier recording)", each `Problem:` line, the self-check naming no value, exit 1 with an
empty folder through the real command line, `--json`'s four keys, `--list` both ways, RUN, the
sample recording of `test_recordread.py` and a recording made by `recorder.Recorder` folding), and
`TelShownNames` in `tests/test_recordread.py` (3).

## The frame capture (T619 stage F3, 2026-12-11)

The design is the crew's (`.claude/scbot/notes/T619/briefs/FRAMES-DESIGN.md`, git-ignored); the plan it
serves is `../reference/PERFORMANCE.md`. Three modules: `scdash/frames.py` (stage F1) holds **every rule**
(the thresholds, the lock to the refresh grid, the `s` row, a place's figures, the gain rule) and the
reader of a run file and of `readings.jsonl`; `scdash/framecap.py` (stage F2) is the capture over
PresentMon's SDK, one thread a run; the service (stage F3) joins them behind one switch.

- **The switch** is `frames.enabled` (`config.frames_setting`, judged alone and failing closed exactly as
  `record_setting`), off in `DEFAULTS` and in `config.example.json`, on in the user's own `config.json`
  (DECISIONS ST-14). It is read live (`_fr_take_switch`, from the look; not in `_setting_digests`) and
  written by the pop-up's *Frame rate capture* row through `POST /api/settings`, `"on"` / `"off"` on the
  wire and true / false in the file, like `terminal.enabled` (`SWITCH_KEYS`); 409 in a replay.
- **Who captures:** only a live instance (`mode == "live"`) with the switch on, for the game process the
  probe found (the lowest of `ProcessProbe.game_pids`). A replay and `timeline` never make a capture; a test
  instance captures nothing with the code's default, its probe never sees the real game (the tests'
  fence), and with the switch on and no source given it gets `FencedFrameSource`, which refuses every run
  as unavailable, so no test reaches PresentMon. The tests give a fake source (`Service(frame_source=)`).
- **The worker** (`_fr_work`, thread `scdash-frames-jobs`, made at the first job, none while off) runs
  every disk step in the order asked: the reading of runs left unread (once, first), a start, a stop and
  its reading. The loop only queues (`_fr_ask_start` when the game appears, at the start with the game
  running, when switched on, or once a process id is known; `_fr_ask_stop` with "game gone", "switched
  off" or "service stop") and stamps the place (`_fr_turn`, no I/O; not while catching up on a large log).
  The stop waits for the worker at most `FRAMES_JOIN_SECONDS` (4 s).
- **The start** waits off the loop for `Game.log`'s `Change resolution:` line (a game just started has not
  written it, and without the refresh rate every frame neither GPU-bound nor waiting reads as unknown),
  polling every `FRAMES_HEAD_POLL_SECONDS` for at most `FRAMES_HEAD_WAIT_SECONDS` (180 s), never past a
  stop; then one `FrameCapture` for the run, its row maker `functools.partial(frames.second_row,
  refresh_ms=1000 / hz)` when the log gave a rate, else `frames.second_row`, its head
  `frames.graphics_settings(<the log's folder>)` with `rules` = `frames.RULES` (it reads `Game.log` and
  `attributes.xml` only through `winutil.open_shared` (the latter by `telemetry_auth.read_profile`), which shares delete, so a read of ours never stops
  the game renaming or replacing either: SV-6, review T625, T626). The picture (the display
  line, the renderer, the scale) is read only from the log the service has seen begin for this run (T624):
  the follower's session count is taken when the game process appears (`_fr_game_appeared`, before that
  turn's read, as `_ro_base` and `_rec_log_base` are), goes with the start job, and until a session starts
  past it the picture stays null, because the file still holds the last run's lines (the game empties it in
  place at its launch); a run that starts so after the wait has no refresh rate. A service started with the
  game running has no such count, and the log read from the top counts, as for the stream's gate
  (`_ro_announced`). When the last run is still being written as the start begins (its stop gave up after
  2 s, a write stuck on the disk), the start first waits for it to end, polling the same way and never past
  a stop, with the words "Starting: the last run is still being written"; then it reads that run and goes
  on as above (T626, review T625; before, the start returned and that run of the game was never captured).
- **No handle to the game** (DECISIONS SV-6, T624): `framecap.PmApiSource` gives PresentMon's own service
  the game's process id (`pmStartTrackingProcess`), and the service follows the process; no handle to it is
  opened in the dashboard's process, by our code or, at the proof's count, by the SDK. PresentMon's own
  service holds one `PROCESS_QUERY_LIMITED_INFORMATION` handle to each process it tracks, while it tracks
  it (review T625; any PresentMon capture does), which the user accepted on Dec 11 (DECISIONS SV-6). The source notices
  the exit itself from the system's process table (`framecap.ProcessWatch`: `winutil.process_table` once
  every `EXIT_CHECK_S`, 1 s, about 2.4 ms of CPU a look; the id gone, or held by a process created at
  another time), reads on for `EXIT_DRAIN_S` (1.5 s) and ends the run "game gone" about 1.6 to 3 s after
  the exit; the service's own probe stops the capture too (`_game_gone`). `test_framecap.TheExitWatch` and
  `test_service.NothingEndsAProcess` hold it.
- **The place** (`_fr_where`): `code` the state's location while not left (null in transit), `name` as
  `State.place_word` names it; `seat` true in a vehicle's seat and false on foot by the telemetry model's
  seat word, else false when the log recorded leaving the seat of the ship boarded, else null (the log
  never records sitting down, so being aboard is not taken as seated).
- **The reading at the end:** after the capture's stop (under 2 s), `frames.places(frames.read_run(path))`
  is appended to `data/frames/readings.jsonl` (`atomic_write` of the old bytes, a cut last line ended
  first, and the new lines), and the run's name to `data/frames/runs-read.txt`, the list of runs read, so a
  run with no reading line (no place reached 60 s of rows, or the source was unavailable) is not read
  again. A run that cannot be read is logged in one line and left as it is. At the service's start (switch
  on) every `run-*.jsonl` neither in the readings file's `run`s nor in the list is read (a run cut by a
  power loss, a stop before its reading); when either file cannot be read nothing is read, never twice.
- **The state words** (`_fr_state`, the message's `service.frames` and `status.frames`, [`STATE.md`](STATE.md)):
  `off`, `waiting` ("Waiting for the game"), `starting` (waiting for the display line, or for the last
  run still being written), `capturing`
  ("Capturing since 7:30 PM"), `unavailable` (the source's words: "PresentMon is not installed (its SDK
  was not found)", "PresentMon's service is not running (...)"; a run file with a head and an end is
  still written, and read: no reading line), `failed` ("Stopped: ..." for `source failed`, "Stopped by a
  fault in the capture: ..." for `capture failed`, the size limit and a failed write each in words; also a
  game whose process id is not known). An unavailable or failed state stays until the next run starts.
- **GPU memory** (T684, 2026-12-13: the user's yes that morning, to see whether the card's memory runs
  out in busy places): the live source, `framecap.PmApiSource`, starts a `framecap.MemorySampler` at the end
  of a good `open`. Its own thread ("scdash-frames-vram", never the capture's) reads the GPU memory used
  once each whole second through the stats panel's NVML reader (`sysstats._Nvml`, `nvml.dll` from System32
  by its full path, `nvmlDeviceGetMemoryInfo`: the card's memory in use by every program, not the game's
  share; 0.003 ms a call [seen, 2026-12-13, game closed]), and the capture writes one
  `vram` line a sample, `{"k":"vram","t","used","total"}` in MiB, in order with the rows like a place line.
  An NVML that is missing or fails gives no line, is made again a minute later, and costs one log line at
  the run's end ("no GPU memory was recorded (...)"), never a stop; `close` does not wait for the sampler.
  The tests' fakes and `FencedFrameSource` have no `memory_samples`, so their run files are unchanged. The
  reader (`frames.join_vram`, in `gather`) gives each row the highest sample of its own second and of the
  whole seconds its longest frame ran on into, and marks each run's worst 1 % of sampled seconds by longest
  frame; `frames compare` ends with a GPU memory table per settings state (per group, situation, ship and
  activity: seconds sampled, peak and median GB, seconds near full at 95 % of the card's total or more, and
  "W of N": of the N worst seconds in that row, W near full), and `frames read <run>` adds a line per place.
  Runs from before have none ("GPU memory: no samples in these runs").
- **Commands:** `python dashboard/scdash.py frames last` (the newest run's readings), `frames compare`
  (the grouped table, decision 6, with a row per activity and the jump-point transits a group of their own, then the GPU memory table), `frames compare places|<code>` (place by place), `frames read <run file or CSV>` (one run's figures per place), and
  `status`'s line `Frames    on: <words>` (with the run file and its rows while capturing), or
  `Frames    off (<why>)`.
- **Tests:** `python -m unittest discover -s dashboard/tests -p "test_frames_service.py"` (25 tests,
  about 40 s: a fake source on a clock 40 times faster than the wall), beside `test_frames.py` (F1),
  `test_framecap.py` (F2), and `status`'s Frames line in `test_cli.py` (`FramesLine`, one test a state
  word, and `FramesLineOfAnInstance`). The GPU memory: `test_framecap.GpuMemoryLines`, `Sampler`,
  `PmApiSourceMemory` and `GpuMemoryEndToEnd` (a 100 s synthetic run through the capture and the real row
  maker, read back by `frames compare` with its figures pinned, and gone when the `vram` lines are cut),
  and `test_frames.GpuMemory`.

## The stats panel (T658 stage S3, 2026-12-12)

The page's side of plan T658 (the service's side is `scdash/sysstats.py` in the module map, its data
`STATE.md`, "The stats event"). The design is the Designer's option B,
`data/design/stats/STATS.md` (git-ignored, with its mockup and captures), chosen by the user on Dec 12.

- **The row.** `index.html` wraps the feed in `.botrow` with `<section class="st" id="stats">`. While
  `service.stats.on` is not true, and always in a replay, `.botrow` is `display: contents` and the panel
  is hidden, so the feed is the grid's item exactly as before and the page is unchanged (R14). On,
  `renderStats` (in `render`, before the feed) sets `.app[data-stats="on"]`: the row takes the grid area
  `feed`, its rule and fill, in two equal halves (540 / 540 portrait, 570 / 570 landscape beside the
  terminal, 960 / 960 without).
- **Three forms, by the conditions that set the feed's lines** (style.css, "the bottom row and the stats
  panel"), never a size query of the panel's own: **row** by default (landscape, and a portrait frame
  1400 px tall or less): the frame rate and the three tiles, and only where the panel is 760 px or wider
  (landscape, terminal off, a frame 1520 px wide or more) the limit line and the table's values as items,
  cut by whole lines; **full** in a portrait frame over 1400 px: the row is 304 px, the feed shows 10
  lines (8 under the plan note), and the panel adds the graph, the table with its meters and the settings
  line, which drops whole parts from its end; **line** under the rig reference's one feed line: four
  items, those at a level first (bad, then warn), the ones that wrapped out of sight counted `+N`
  (`stLine`, measured only in that form and only after a change). The panel keeps its size containment
  in every form, so nothing it draws moves the row or the view above it.
- **The event** (`source.addEventListener("stats")` in `connect`): `onStats` parses it and `drawStats`
  writes the cells `buildStats` made once. Only changed texts, classes and `--v` values are written;
  the graph's one `path` only when the graph changed (a gap starts a new subpath, a point alone is a
  `h0` dot with round caps); a level is its color alone, the accent at ok, amber and red (no word and no
  mark since Dec 12, DECISIONS ST-17). A stats
  event touches nothing outside `#stats`: no view block, no fit, and it is not proof of life for the
  lost-connection rule (only `state` and `keepalive` are). Every number is the service's text; the page
  adds the labels and units. `–` for the frame rate while the game is off or the capture is off, `?` for
  any value that should be known and is not; neither takes a level. `statsTick`, on the one-second tick:
  no event for 3.5 s and every value is `?`, no level, the graph empty, until the next event (R19).
- **The pop-up's row** *System stats*, Off / On after *Frame rate capture*, is a radio group like the
  frame capture's (`SET_GROUPS.stats`, `settingsOf().stats` from `service.stats.on`; disabled in a
  replay and with a message that has no `service.stats`).
- **The pop-up's *Stats colors*** (stage S6, T674; DECISIONS ST-16; plan section 9, R29 and R30): after
  *System stats*, `#set-lim` holds one row per entry of `service.stats.limits`, built by `limBuild` in the
  message's order (built again only when its keys or their order change) and filled by `limFill` (called by
  `fillSettings`): the label, a line of the unit and its direction ("fps, below", with " · recommended W / B"
  while the pair in force is not the recommended one), the amber and the red field (the unit's first word
  inside), a field that is not its recommended number marked `data-changed` (the `--c-accent-dim` border),
  and the row's own `.set__msg` line. `limitsOf` reads the block (the page holds no table of labels, units or
  ranges). A field takes digits only, four at most, typed or pasted (`limInput`); `limTry` sends a row on
  Enter or when the focus leaves the row (`focusout` on `#set-lim`; not when the window loses the focus) when
  both fields hold digits and the pair is not the one in force: `sendLimits` posts `{"key": "stats.limits",
  "value": {"<key>": {"warn", "bad"}}}` through the pop-up's one-change-at-a-time `busy` (another change on
  its way: the row's line says "Not sent", `heldBack`). Until a message carries the pair (`limCarried`;
  `SET_HOLD_MS` at most, `limRelease`) the row keeps what was typed, read-only and `aria-busy`; a row typed
  in and not sent keeps its text through messages (`typed`). A refusal: `settingRefusal`'s words on the row's
  line, the changed fields `aria-invalid`, the row back to the numbers in force; closed meanwhile, the toast.
  *Reset to recommended* (`#set-lim-reset`, `limReset`) sends "recommended", disabled while `custom` is false.
  In a replay the fields and the reset are disabled and the help line says "No system stats in a replay. Its
  colors cannot be changed here."
- **The pop-up drawn smaller to fit** (T674; DECISIONS ST-16, PG-2's exception, ST-14 amended): `fitSettings`
  (after each fill, at a resize, when a line is shown or hidden, at the opening) keeps the pop-up at full size
  while `.set__box` holds everything, else sets `data-step` on the dialog to the first of `SET_STEPS`
  ("17 16 15 14 13 12") that fits; each `.set[data-step="N"]` rule sets `--t-cap` and `--t-s` to N px and
  `--t-m`, `--t-l`, `--set-row` (the fields' and cells' height, 48 px at full size) and `--s-1` to `--s-5` to
  N / 18 of theirs, rounded half up; at 12 it scrolls. It measures once and changes nothing when the step,
  the box's size and its content's height are as at the last fit. Measured [seen, T674, Dec 12, headless]:
  1080 x 1920 fits at step 16 (smallest text 16 px), 1920 x 1080 and 1280 x 720 scroll at step 12 (content
  1,174 px). The static tests are `test_page_static.SetSteps` (the steps and rules agree, the proportions,
  `--set-row`), and `SMALL_TYPE` (test_page_browser) holds text inside `.set[data-step]` to its step.
- **The game's server numbers** (plan T1009 stage B6b, its key K7; design T1012 D4, option A, the user's
  choice of Dec 18): with the event's `server` (the SDK path with the game's Debug Info option on) the panel
  gains one line, `.st__srv`, "SERVER  FPS 28 | PING 64 ms | LOSS 0.4 %", each item in its level's class, no
  word (ST-17). `buildStats` makes its cells once (`x.srv`); `stServer`, called by `drawStats`, puts the line
  first into `.st__p2w` with the first event that has the key and takes it out with the first that has not,
  so without the key the panel is the one above, to the byte. Full form: it takes the settings line's row
  and `.st__set` gives way (`.st__p2w:has(> .st__srv) ~ .st__set`). Row form: at 960 px it leads the
  wrapping items, so the last of them drop out of sight one line sooner; at 570 px and in a short portrait
  frame it is left out with the table. Line form: SRV and PING join the items after FPS, the worst first,
  the rest counted `+N` (`stLine` puts the two boxes in). The service words `?` (not sent, stale) and `–`
  (no server joined) itself: `stWrite` reads either as no value, so it has no unit and no level. With no
  event for 3.5 s the three read `?` like every other number. The pop-up needed no change for the three
  server limits: the rows come from the message (nine on the SDK path). Measured [seen, T1037, Dec 18,
  headless]: with nine rows and without force feedback's part the pop-up fits at step 15 in portrait (16 with six; with the
  part at step 14, DECISIONS ST-23) and scrolls inside itself at
  step 12 in landscape, as with six (229 px past its box; 107 with six).
- **Tests of B6b:** `tests/test_page_stats_server.py` (30 tests, about 90 s): today's panel and pop-up pinned
  by SHA-256 from the page before the stage (the markup, and each drawn node's place, size and color in the
  four frames; taken on this PC's fonts), each state, what gives way, the line form, the nine limits, and the
  four frames; `B6B_CAPTURES` and `B6B_MEASURED` write the captures and the figures.
- **Tests of S6:** `tests/test_page_stats_limits.py` (13 tests, about 45 s): as text (the section's place, no
  table in the page, digits only, text as text) and in headless Edge on a real instance whose `config.json`
  the pop-up writes, with a hook that records each POST (`window.__posts`) and can rewrite each state message
  (`window.__limOver`): the rows from the message, a send on Enter and on leaving the row, none with an empty
  field or the pair in force, a refusal, a message while typing, a replay, digits only, the fit just small
  enough, and a pair in the file and in force within 2 s with the reset taking it out. The panel's level is
  not read there: a test instance's sampler reads no source (every cell "?"), and the service side of R27 is
  `tests/test_stats_limits.py`'s.
- **Tests:** `tests/test_page_stats.py`: as text (R14, R17, R18, R19, R20, R21, R22) and in headless
  Edge with a hook that sets `service.stats.on` in each state message and hands the page's own listener
  known events (the halves and the row's height in the four frames, the forms, the 18 px floor, levels,
  `–` / `?` and the stale rule, that an event mutates nothing outside the panel and nothing at all when
  it repeats, the graph's gaps and dot, markup as text, and the pop-up's row writing `config.json`
  through the real service).
- **Measured (R8, 2026-12-12, game closed) [seen]:** one event a second for 120 s, portrait Idle with
  the terminal's band, the browser's own counters: the panel on costs 1.15 ms a second more main-thread
  time than off (`TaskDuration`; layout 0.35, style 0.16, script 0.16), under the plan's 2 ms. The script
  is `.claude/scbot/notes/T671/r8_cost.py` (git-ignored).

## Force feedback (plan T693 stages B3b-1 and B3b-2, 2026-12-13)

The dashboard's side of the force feedback service (`ffb/`, a process of its own; the plan is
`.claude/scbot/notes/T693/PLAN.md`, git-ignored). Stage B3b-1 is the service's half: the message's
`service.ffb` block, `status.ffb` and `POST /api/ffb`; stage B3b-2 is the page ("The page", at this section's end).
Shapes and answers: `STATE.md`, "Force feedback". Module: `scdash/ffb.py`.

- **Read, never written.** The dashboard reads `ffb/data/status.json` and `ffb/data/settings.json`, stats
  `ffb/data/lock` (installed = it exists) and opens nothing else there. Both files are opened with
  `winutil.open_shared`, so a read never makes the service's replace fail.
- **One writer.** A change from the page runs the service's own `python ffb/scffb.py set` (`ffb.Writer`):
  the rules on disk write the file, so an effect added to `ffb/` after the dashboard started is never
  dropped from it. Do not import `scffb` into `scdash/`: only `tests/test_ffb.py` imports
  `scffb.settings`, to hold `read_settings` to `load`.
- **No list of effects.** The rows are whatever names the status lists (33 since Dec 13: the 21 of plan T693 §13 and the 13 of §13.16, the ping
  counted once; the block holds up to `MAX_EFFECTS`, 64);
  `ffb.EFFECT_WORDS` only gives words for seven of them, and a status entry may carry its own `label`
  and `text`.
- **The fence.** No test instance reads or writes the real `ffb/data/`: under `SCDASH_TEST_NO_GAME` a
  live instance has no folder unless `SCDASH_TEST_FFB` names one (`service.log` then says
  "...the force feedback service's files are never read (the tests' fence)"); the tests give
  `Service(ffb=(folder, script))` with a temporary folder. A replay has none.
- **The pace.** Every 2 s while installed, the loop woken for it; one stat every `process_check_seconds`
  while not. Measured (2026-12-13, about 6:47 PM, the game not running) [seen]: one look with both files
  present and a 14-effect status, 0.297 ms of CPU (2,000 looks, `time.thread_time`), so about 0.15 ms of
  CPU a second.
- **Exit 1** of `set` means "the settings file is not valid", but an uncaught exception in `scffb` (an
  import error while `ffb/` is being edited) exits 1 too: the handler reads the file again, and only a
  file that reads invalid answers 409; else 503.
- Tests: `python -m unittest test_ffb test_ffb_service` from `dashboard/tests` (45 tests, about 7 s; the
  writer's tests run the real `ffb/scffb.py set` on temporary folders, so they need `ffb/scffb/` to
  import).

### The page (stage B3b-2, 2026-12-13)

The design the user picked on Dec 13, about 6:19 PM (DECISIONS TM-27 and ST-18; the Designer's mockups are in the
git-ignored `data/design/ffb/`, T717): built in T737 and finished in T739. Everything comes from `service.ffb`,
checked again by the page (`ffbOf`: the kinds, the name rule, an array of rows) and written with `textContent`;
`null` or absent draws nothing and leaves the page as it was. The code is the block "force feedback" in
`web/app.js`, right before `wireSettings()`; the style is `.ffb` and its kinds, `.rd--lamp.rd--two`, `.rd .ffb`
and `.ffbset__*` in `web/style.css`, copied from the Designer's `ffb.css` (tokens only, no forms B and C).

- **The band:** LAMP's cell takes a second row, `FFB` and the block's `word` (`makeBand`, `drawBand`), and the
  class `rd--two` only while the row is there; the row's word and kind are in the band's redraw key. `live`: the
  filled accent square (the word's `::before`), the word in `--c-text`; `rest`: the empty square, `--c-text-2`;
  `dry`: the empty square, `--c-text`, never the filled one; `fault`: no square, `#i-stop` and `--c-bad`;
  `unknown`: "?" in `--c-text-3`. The word never wraps (`white-space: nowrap`). The band's stale look leaves the
  row alone (`.band.is-stale > .rd--two > :not(.rd--ffbrow)`): it is not a reading of the stream.
- **The settings pop-up's first part**, "Force feedback" (`#set-ffb`, hidden while there is no block): the pop-up's
  Off / On (radios `ffb`) from `enabled`, unchecked while the file is invalid (the block's `enabled` is then null);
  the state line (the word in its look, then `text`); the amber line for an invalid file; a refusal line; the
  button "Strength and effects"; the help line ("Overall strength 80 %, 5 of 7 effects on.", or with no rows
  "... The effects are listed while the force feedback service runs.").
- **The window** is a second `<dialog class="set" id="ffbw">`, after the settings dialog, opened by the button
  with `showModal()` over the pop-up, which stays open; X, Done, Escape and a press and release on the dimmed page
  close the window only, and the focus goes back to the button (`ffbClosed`). The settings pop-up's Tab trap
  stands aside while it is open. In it: the same switch (radios `ffbw`) and state line, the help, the amber line,
  the grid (Overall, `data-key="master"`, then one `.lim__r` per entry of `effects`, in its order, built again only
  when the names or their order change: `ffbBuild`), the line for no rows, and the cap line from `cap` (a whole
  number as it is, else one decimal; null: "?"), no figure for it in the code.
- **A change** is `POST /api/ffb` through `request` (`sendFfb`), one at a time with every other setting (`busy`,
  `setWait`, `limWait`, `ffbWait`); the control is busy (`aria-busy`) from the click until a message carries the
  value (`ffbCarried`), `SET_HOLD_MS` at most; a refusal puts the service's words on the control's line and the
  control goes back to the value in force. A strength field takes digits only, three at most; Enter or leaving
  the row sends it when it is 0 to 100 and not the value in force; over 100 it is marked (`aria-invalid`) and not
  sent; Arrow Up and Down move it by 5. A field typed in and not sent keeps what was typed when a message comes.
- **Fitting:** both dialogs are drawn smaller to fit by one rule, `fitDialog` (`SET_STEPS`, ST-16), each with its
  own key (`fitSettings`, `ffbFit`).
- **Not drawn:** no word for a rig mute (no knob anywhere), no `.rd--ffb` or `.si--ffb` (forms B and C), no
  `.ffbset__none`.

**Measured** (T739, 2026-12-13, 8:18 PM, the game not running, headless Edge, the terminal on, the scene of
`test_page_ffb`) [seen]: the band at 1080 x 1920 keeps its two lines and the view its 1,006 px in every state; LAMP's cell is 146 px wide
without the row and with "?", 170 with "Live", 207 with "Dry run", 254 with "Not in front" and 257 with "Base
faults" (the mockup measured 146, 170 and 254). At 1920 x 1080 the band keeps one line at everyday values (LAMP's
cell 138 to 249 px). The settings pop-up at 1080 x 1920 was drawn at step 16 without the part, 15 with it (the
mockup measured 15) and 14 with the invalid file's amber line (since Dec 19, with nine limit rows, at 14 with it: DECISIONS ST-23); at 1920 x 1080 it is at step 12 and scrolls inside
itself, as it did before the part (content 1,175 px without it, 1,307 with it, 1,345 with the amber line, in a
1,046 px box). The window with seven effects has no step: 985 px high in portrait and 925 in landscape (1,070 and
1,006 with the amber line). With the 33 effects the service lists on `main`: step 13 and no scroll in portrait
(1,822 px), step 12 and a scroll inside itself in landscape (1,600 px in 1,046).

**Tests:** `python -m unittest test_page_ffb` from `dashboard/tests` (20: six as text, V13, V14, V15, V17, the part
first and the window after the settings dialog, only the rules the build uses; fourteen in headless Edge, V1 to
V16, about 50 s). Pinned lists the build extended: `test_page_static.py` (the heads, `fitDialog`, the band's
calls, two `set` dialogs), `test_page_controls.py` (`POPUP_BOX` counts only the parts not hidden) and
`test_page_terminal.py` (`StaticRules`: `showModal` on `sp.dlg` and `fw.dlg` only). The six breaks of the brief,
each made in a scratch export and restored, and the tests that caught them: the filled square for `dry` (V2); `white-space: nowrap` off the
word (V3: in the band `.rd` keeps it on one line anyway, so V3 also holds the two state lines, where the word's own
rule is all there is, beside the status's longest sentence, both ways up); the rows from a fixed list (V14 as text
and in Edge, with V7, V9 and V10); `innerHTML` for a label (V15 as text, and V14/V15 in Edge); the busy mark
dropped (V8); the invalid state's controls enabled (V11). The captures found one more: the cap line's "?" took the
page's boxed quality badge (`.q`, a border and padding); it is `.ffbset__q` since, and V12 holds it plain.

**Captures** of every state, portrait and landscape, are in the git-ignored `data/design/ffb/built/`
(`<part>-<state>_<P|L>.png`, `measured.json`), made by `.claude/scbot/notes/T739/cap.py`. 34, taken at 8:18 PM: the band in each kind and not installed, Settings normal, invalid, not known and not
installed, the window normal, invalid, not known and with 33 effects (also scrolled to its end), and the band and
the window in the light look. Beside the Designer's (`data/design/ffb/captures/`): the band is the mockup's form A
(LAMP's cell as wide, the view as tall); Settings has the part first, where the mockup had it after Rig controls
(ST-18); the window has no knob line, its cap line words the status's `cap`, and its foot names
`ffb/data/settings.json` (the brief's changes).

## The trade desk (plan T943)

Stage TD2, the service's half (the plan is `.claude/scbot/notes/T943/PLAN.md`, git-ignored; shapes and answers:
`STATE.md`, "The trade desk"). Module: `scdash/tradedesk.py`; wiring in `service.py` (`_setup_trade`, `_td_*`,
`_api_trade_ask`, `_api_trade_pin`, `_api_trade_gone`). It follows "Force feedback"'s pattern: the other tool runs as a child and
its rules stay in it.

- **The dashboard's process connects nowhere.** `tradedesk.py` imports no network module and nothing of
  `tools/sctrade/`; the reader, a child (`sys.executable -B <repo>/tools/trade.py ...`, no shell, stdin closed,
  no window, below normal priority), goes online under its own allowlist and cache rules. Only on a press:
  nothing runs at the start, on a schedule or when a view comes up (the plan's D2).
- **One function builds every argument list**, `tradedesk.commands`; a test holds it so. Nothing a request carries
  is on it: an ask's body is exactly `{}`, a pin's key is only compared with the keys the service made. The ship
  and the place come from the log's state and pass only by `safe_name` (1 to 60 printable characters, no
  leading `-` or space, no quote or backslash). `Service._td_ship` gives the ship a press sends and where it came
  from (four steps since T964, below); `hints["trade"]` carries both (`ship`,
  `ship_how`), so the model's `for.ship` and `can_ask` match a press (review T951 F-e). The budget is the newest balance a fresh reading of the game's
  stream gave this run (`_td_balance`, set in `_td_turn`), a whole number above 0 or nothing: the user's answer
  to the plan's Q3 (Dec 17) made the balance the route budget. **It stays on this PC** (plan T1000 stage T1,
  `.claude/scbot/notes/T1000/PLAN.md` section 6 change 1; the user's yes of Dec 18 to its Q4; CIG's Star Citizen
  Developer Terms and Licence, section 5: "Keep telemetry on the player's device and connected local peripherals
  unless the documentation expressly permits a specific transfer and the player enables it"): `tradedesk.commands`
  passes it to the reader as `routes --local-budget N`, never `--budget`, and the reader asks SC CargoDeck's route
  finder with no cap (`cargodeck.NO_BUDGET`, the body the same as with no balance) and cuts CargoDeck's rows to the
  balance itself (`cargodeck.apply_budget`: `floor(balance / buy price)` SCU, a row it cannot buy one SCU of left out
  and counted, a cut row's net and aUEC/h worked out again from CargoDeck's figures, the rows ranked again; the
  reader's own loads are capped as before). The figure is in no request body and no cache file; it is in
  `desk.json`'s `for.budget` (the budget the run used, with `for.budget_read`) and nowhere else (`service.trade`
  and `status.trade` never carry it; the trimmed answer keeps `cargodeck.local_budget`'s two counts only). So
  CargoDeck's order is its order for any budget, and the desk shows the reader's: a cut row carries `cd_rank`
  (CargoDeck's place) and `capped` (CargoDeck's own figures), its `net_how` reads "worked out here for what the
  balance buys" (`views.DESK_CD_NET_HERE`, also on a pinned run copied from such a row: the pin's `here`), and the
  source line reads "CargoDeck's routes, checked, ranked here for the balance" when a row was cut, with "N not
  affordable with the balance" on its sub-line when rows were left out. Log-derived facts (ship, place, the hold)
  may still go (the user's answer to plan T998 Q3); only stream-derived data stays here. Tests:
  `test_tradedesk.BalanceHereT1000` and `Commands.test_t1000_*`, `test_views_desk.BalanceHereTest`,
  `test_tradedesk_service.test_t1000_*`, and in `tools/test_trade_cd.py` `ApplyBudget` and `LocalBudget`.
- **The run is on a thread of its own** (`Desk._run`), never under the main loop's lock; the handler answers at
  once and the thread wakes the loop at its end. One at a time (409), none within 30 s of the last one's end
  (`"started": false`), each child ended at its limit (180 s routes, 60 s sell, 30 s market). The service ends no other
  process. A run under way at a restart finishes by itself (it only writes the reader's own cache).
- **The trim keeps keys by name** (`tradedesk`'s specs, the reader's own names); a key it does not know is
  dropped, a string scrubbed and cut to 60, a non-finite number or a bool where a number goes is null. A failed
  run never replaces a good `desk.json`; it shows as `failed`; an exit 2's reason is the reader's own first line
  (`reader_reason`, cut to 120), `UNKNOWN_SHIP` only when it printed none. The reader prints its one-leg rows before its
  circuits, so the trim keeps the 10 own rows of both kinds with the highest `profit_per_hour` (ruling G9: a
  stable sort, a row with no finite figure after every row with one); CargoDeck's and the market's rows keep
  their source's order.
- **The pin's steps come from the log** (`tradedesk.mark_done`, pure, run in `_td_turn` and saved when it
  moved): a counted `commodity_buy` of the leg's commodity after the pin's time, then a counted
  `commodity_sell` after that buy; names compared without case, spaces or punctuation. A trade row whose
  resource id the reference table does not name (`commodity` null) marks nothing.
- **The board's signature** carries `_td_version` (moved when `hints["trade"]` changes), not the hint's JSON:
  the answer is about 10 KB and the signature is taken every turn.
- **The fence.** Under `SCDASH_TEST_NO_GAME` a live instance has no desk unless `SCDASH_TEST_TRADE` names a
  stand-in script (`service.log` says so); tests give `Service(trade=(script, folder))`. A replay has none, and `POST /api/settings`
  answers 409 for `trade.enabled` there.
  `tests/tradedesk_standin.py` does what a control file (`SCDASH_TRADE_STANDIN`) says: print a fixture of
  `tests/tradedesk_fixture/` (invented figures), junk or N bytes, sleep, exit with a code, count request lines, or write one stderr line (`err`).
- **"Sell what you carry"** (plan T964 stage SW3, `.claude/scbot/notes/T964/PLAN.md` 5.5 and 5.6, git-ignored):
  - **The hold** each turn (`_td_hold_turn`, inside `_td_turn`, under a guard of its own: a fault makes
    `hints["trade"]["hold"]` null for the turn and nothing else): `hold.build` over the state's trade rows,
    kiosk lists, lost ships and vehicles, the ledger hint's carried `lots` and the user block's `trade_gone`.
  - **The ship a press sends** (H-V9, `_td_ship`, the first that gives a name): aboard; the ship selected on a
    commodity kiosk within 15 minutes ("on the kiosk": at a terminal, the ship the cargo goes into); this
    session's last ship ("last aboard"); the closing state's ("last flown"). Mid-session `_last_after_build`
    clears `board_hints["last"]` for the page once a build draws a live balance, until the game is gone; the
    desk keeps the glance it cleared (`Service._td_last`, T997: until Dec 18 a press on foot before boarding
    found no ship and Ask was disabled), so step 4 still answers then. With the recorder's switch off there is
    no closing state and no step 4.
  - **The third child** (H-V2, H-V3): `hold_groups` groups the open lots with a named commodity by resource, the
    largest paid first; `commands(..., holds)` asks about the first 3 by `asked_holds` (a name by `safe_name`
    and no "=", an amount only as `scu_arg`'s text) and builds `sell` for each start `routes` may end up with,
    so the sell sends the same `--ship` and start (after a `routes` that ended on exit 2, the ship-less sell
    instead: plan T998 M-V9, below). It runs after `routes` and before `market`, 60 s limit a try, and
    never fails the run (`Desk._sell_end`: the answer, or `sell` with a reason). With no ship and a group the
    run is `sell` (no `--ship`; `--from` the log's place, else `--no-start`; since M-V9 the one, then the other
    on exit 2) and `market`; that run fails when
    `sell` gives nothing, since it has nothing else to show (a choice: it keeps a good `desk.json`). No ship
    and no group: 409, until plan T998 stage MG2 (below), which removed it.
  - **`desk.json` schema 2** (`for.holds`, `for.ship_how`, `sell`; `routes` null with no ship), a schema 1
    file still read (`clean_answer`); `trim_sell` keeps the sell answer by name (H-V4; `stock` by `stock`,
    null from a reader older than stage SW1b; the best confirmed and best single rows kept past 6).
  - **The log line and `service.trade`'s `last`** (H-V7) add how the ship was known, the groups asked, the
    children that ran and the sell exit; never a commodity's name, an amount or a price.
- **"The best margins", the service's half** (plan T998 stage MG2, Dec 18; `.claude/scbot/notes/T998/PLAN.md`,
  git-ignored; M-V1 to M-V8, M-N1, M-N2). Nothing new is drawn by it (MG3 is the model, MG4 the page).
  - **A run needs no ship** (M-V2). Its children by what the press knows: a ship: `routes`, `sell` with a hold
    group, `margins`, `market`; no ship and a group: `sell`, `margins`, `market`; neither: `margins`,
    `market`. The 409 "no ship known yet" is gone (`tradedesk.NO_SHIP_ERROR` with it); an ask is refused only
    with the switch off or no desk (503), while a run is under way (409) and in the 30 s burst (200,
    `started` false). `tradedesk.commands` never returns None now.
  - **The margins child** (M-V1, M-V3): `trade.py margins [--system <S>] --sort scu --auto-load
    --stations-only --top 3 [--no-cd] --json`, built by `commands` alone from `MARGIN_SORT` ("scu"),
    `MARGIN_TOP` (3) and `MARGIN_CD` (True), the user's answers of Dec 18; 90 s limit. `<S>` is
    `Service._td_system()`: the system the location table gives `State.location["code"]`, the place left or
    not, only through `safe_name`, else none (the reader's anywhere mode); the service keeps no list of
    systems. On the reader's exit 2 the child runs once more without `--system`. `hints["trade"]["system"]`
    is what a press now would send. Never the balance (CIG's licence section 5, plan T1000).
  - **When a run fails (M-V4).** Each of `routes`, `sell` and `margins` ends as an answer (exit 0 or 4 with an
    object its trim reads) or as `{"exit", "reason"}` (`sell` keeps its `{"exit", "obj": null, "reason"}`).
    The run fails, and leaves the answer in hand and `desk.json` alone, only when none of the three answered;
    its reason is the first failed child's, in that order; `market` runs only in a run that is kept. Until MG2 a
    failed `routes` failed the run. The table, with `test_tradedesk.MarginRun.test_p9_the_mv4_table` over
    every row:

    | routes | sell | margins | the run | desk.json after |
    | --- | --- | --- | --- | --- |
    | answered | any | any | kept | the new answer, a failed child with its reason |
    | failed | answered | any | kept | new; `routes` `{"exit", "reason"}` |
    | failed | failed or not run | answered | kept | new; `routes` `{"exit", "reason"}` |
    | failed | failed or not run | failed | failed, `routes`' reason | unchanged |
    | not run (no ship) | answered | any | kept | new; `routes` null |
    | not run | not run (no group) | answered | kept | new; `routes` and `sell` null |
    | not run | failed | answered | kept | new |
    | not run | failed | failed | failed, `sell`'s reason | unchanged |
    | not run | not run | failed | failed, `margins`' reason | unchanged |
    | failed by exit 2, the ship refused (M-V9) | the ship-less `sell` answered | any | kept | new; `routes` `{"exit": 2, "reason"}`, `for.ship` the ship |
    | failed by exit 2, the ship refused (M-V9) | the ship-less `sell` failed | failed | failed, `routes`' reason | unchanged |
    | a fault in the run | | | failed ("exit ?") | unchanged |

  - **The `sell` child never fails for the ship or the start alone** (M-V9, ruling 5 of plan T998, Dec 18).
    `commands` also returns `sell_no_ship`: `[(start_how, argv), ...]` in the order tried, `"log"` (`--from`
    the log's place, when it passes `safe_name`) then `None` (`--no-start`), `[]` with no group, never
    `--ship`, a budget or `--system`; `sell` keeps its shape (with no ship its one list is
    `sell_no_ship[0][1]`). `Desk._run` sends `sell_no_ship` with no ship, and after a `routes` whose last try
    (`--no-start`, where only the ship can fail) ended on exit 2; in every other case with a ship (`routes`
    answered, timed out, did not start, exit 3 or another code, an unreadable answer) the one `sell` with
    `--ship` and the start `routes` ended on, as before. The walk moves to the next start only after an exit 2
    with no timeout and no start error (60 s a try); each try's exit is in the log line's `exits` and its
    request lines counted, `sell` is named once in `children`, and `_sell_end` words the last try.
    `for.ship` and `for.ship_how` stay what the desk knew at the press; `for.start_how` and `for.place` (and the
    log line's `start`) are the last sell try's start. That the reader answers `sell --from <a place it does
    not know>` with exit 2 was read in `tools/trade.py` (`ds.resolve_place` raises `names.Unresolved`, which
    `main` turns into 2) and seen on Dec 18 with `--offline` on the reader's fixture ('no place matches ...');
    an unknown ship given to `sell` exits 2 the same way ('no ship matches ...'). Tests:
    `test_tradedesk.SellCommands.test_mv9_the_ship_less_sell_lists`, the class `SellWalkMV9`, two rows of
    `MarginRun.test_p9_the_mv4_table`, and `test_views_hold.RefusedShipMV9Test` (the model draws "To sell"
    from such an answer, the desk's note `routes`' reason, tone "warn"). The stand-in answers a `sell` with
    `--from` from `sell:log` and one with `--no-start` from `sell:none`, each falling back to `sell`.

  - **`desk.json` schema 3** (M-V6): `for.system` (the `--system` of the margins child that ran last, null
    after the retry or with none) and `margins`; `routes` may be a failed child's `{"exit", "reason"}`;
    `clean_answer` reads schema 1, 2 and 3 (`margins` and `for.system` null in 1 and 2; schema 1 and 2 keep
    their own rules for what makes an answer). `trim_margins` keeps the reader's answer by name (M-V5:
    exactly two divisions, `within` then `out`, else "unreadable"; 3 rows a division, 4 asks, 3 `above` with
    `above_more` counting the cut; `STATE.md`, "The trade desk", has every key).
  - **A margin row's key and pin** (M-N1, M-N2): `margin_key` (kind "margin", the commodity, the two ends'
    `terminal`, which in the reader's `margins --json` is the terminal's name, not a key, with its system: Pyro
    and Nyx each have a Stanton Gateway); `pin_record` falls to `margin_pin` for one: `source` "margins", one leg with `load` null,
    `net`, `minutes`, `per_hour`, `cost` null, `per_scu` the margin; `clean_pin` takes `source` "margins" and
    `per_scu`; `mark_done` unchanged.
  - **The log line and `last`** (M-V7) add ", margins exit <code>, system <S>" (a retry "2>0", "Pyro>-") and
    `last.margins_exit`, `last.system`; never a commodity, an amount or a price.
  - **The tests' fence** (M-V8): the stand-in answers `margins` from `tests/tradedesk_fixture/margins.json`, a copy
    of MG1's `tools/trade_fixture/expected/margins.json` (since T1019; `FenceMV8` checks the copy, line endings aside),
    by the keys `margins:system`, `margins:any`, else `margins`; the tests take their expected figures from the file.
    Tests: `test_tradedesk.py` (`FenceMV8`, `MarginCommands`, `MarginTrim`, `MarginPin`, `MarginRun`) and
    `test_tradedesk_service.py` (`MarginsService`, and `Ask.test_mv2_no_ship_and_no_hold_starts_margins_and_market`).
  - **`POST /api/trade/gone`** (H-V6, `CHANGE`, exactly `{"lot", "gone"}`): "Not carrying" on one lot takes
    off the whole group of its resource (ids into `trade_gone`, at most 30), and `false` puts it back; 409 for
    an id not on the desk, 409 in a replay, 503 off. Kept across a restart in `state.json`.
  - **A sell row's pin** (H-N1, H-N2): `sell_key` (kind "sell", commodity, terminal); `pin_record(...,
    groups)` falls to `sell_pin` for such a key: source "sell", `done.buy` already set to the group's newest
    lot's buy time, so `mark_done` (unchanged) marks the sell step at the next counted sale. Every "paid" and
    net is the log's price, before the kiosk's loading fees.
- Tests: `python -m unittest test_tradedesk test_tradedesk_service` from `dashboard/tests` (79 tests, about
  21 s); none starts the real reader (the stand-in answers `sell` from `tradedesk_fixture/sell.json`).

**The page (stage TD4, design A "stacked" by T948, the plan's section 5).** `app.js`'s block "the trade desk and
the pinned run" (`tdBlocks` and its `td*` helpers, before `vCargo`) draws Cargo's `run` (block key "run", `.td-run`)
and `desk` (key "desk", `.td`), in that order: with no haul after the head, the lead or hero and the keys line,
before the goods cards, buy-here, the trade pane, the trades and the controls; under a haul (`contract` or
`manifest`, as `vCargo` has it: ruling G8) after the contract row (`main`), before the trade blocks. Cargo's empty
block is left out while either is drawn (G5). The desk: the head (coin, "Trade desk", `asked` with "old answer"
exactly when `asked.stale`, or `busy.text` "since" `busy.when`; the button, `data-td="ask"`, `ask_word` or
"Asking", disabled exactly when `can_ask` is false or `busy` is set), the `for` line (`for.budget` and
`for.budget_read` in brackets: G1), the source line, `mismatch` and the note (amber with the warning icon exactly
when `note_tone` is "warn", the find icon for `note_kind` "never", else the dot: G2; no sentence is read), then
"Best route" (or "Best by the reader" with `source.kind` "own"; `best_note` a warning line; the net the largest
figure, "Pin this run"), "More routes" with the rank (CargoDeck's order), "Market" (null: "?"; no row:
`market.empty`) and the reader's own (null: nothing; no row: `own.empty`). With `state` other than "ok" only the
head is drawn (R-G6). A row is in the warning look exactly when `check.tone` is "warn"; "here" and "over balance"
exactly where `here` and `over_balance` are true; a circuit draws each leg with its two ends; a route's ends stand
one per line in a list under 1,300 px wide (`@container tdl`, G6; `test_page_static` knows the name). The run: its
head ("Pinned run", `pinned` · `source`, "Finished" exactly when `finished`, Unpin `data-td="unpin"`), the title,
`changed` (a warning line), the steps by their `state` word ("now" the largest), the sum line. Every text is a
key's value set as a text node of its own (`tdQ`: "?" for an unknown); a null end draws "?" for its place, price, age and source, the captions of R-G4 aside. Presses go
through `change()` once each: the button `POST /api/trade/ask` with `{}` (an answer with `started` false toasts
`TD_STARTED`), a pin (`data-td="pin"`) `POST /api/trade/pin` with `{"key": <the row's key>}`, a pinned row's pin
and Unpin `{"key": null}`. What gives way is `TD_LV` (R-G7: no haul / under a haul: own rows past the 2nd 7.9, the
own section 7.8, market rows past the 4th 7.6, more-route rows past the 3rd 7.4, market rows 3 and 4 5.3 / 4.85,
more-route rows 2 and 3 5.25 / 4.75, the market 5.2 / 4.8, the best never or 3.4 with a pin / 4.3, the whole desk
never / 4.25, the run's done steps 3.9 / 4.2, its title never / 2.6, its sum 2.2 / 2.55, its open steps 1.8 / 2.45;
the source's sub-line 2.8, the best's `net_how` 2.75, the `for` line 2.7 in both); since T958's drop order (the user's, Dec 17): with no haul the first more-route row 2.5 (`rows1`) and the "More routes" list whole 2.45 (`more`); under a haul the run's when · source with its Unpin 2.42 (`runWhen`) and its head line 2.41 (`runHead`); and in `cgTrades`, with no haul and the desk or a run drawn, the trades' rows 1 to 3 and the open-buys line 2.6, the block 2.4 (otherwise unchanged), each dropped row counted on its
list's "+N more" with the model's `more`; never the desk's head with no haul, the best while nothing is pinned, the
run's now step or `changed`. Travel draws `run_there.text` last in "Your stops there", the pin icon before it. The
settings pop-up's "Trade desk" part (`set-td-h`, radios `tradedesk`, `trade.enabled`), after "System stats", is
drawn only while the message carries `service.trade` and disabled in a replay; its help is `SET_TD_HELP`, the
sentence the user kept with the commodities' names added (plan T964 H-G7, DECISIONS ST-20). The rules are `style.css`'s block "the trade desk", the mockup's `desk.css` without
arrangement B, built tokens only. Tests: `test_page_desk.py` (stage TD4's part B).

**The hold, "To sell" (plan T964 stage SW5, the design T969 the user chose "as drawn" on Dec 17; DECISIONS VW-59,
VW-60).** With `desk.hold` (H-M1; null or absent: the desk exactly as before, H-M6), `tdBlocks` draws `tdHold` inside
the desk after `tdHead` and before "Best route" (H-G3): the caption "To sell" (box icon) with "by the log" and
`hold.sub` (an ellipsis, whole in its title); `gone.text` with "Undo" (`data-td="undo"`); the groups (`.thl`, one a
commodity group, H-M2): the lot line (`commodity`, `amount`, `of`, the boxed caption "earlier session" exactly when
`earlier`, "Not carrying" `data-td="gone"`, disabled exactly when `can_dismiss` is not true), the bought line
(`bought`, `sold`, "paid before fees" `paid`, `per_scu` "a SCU", the ship), `ship_note` (always the warning look),
`check` (the check icon; the warning look exactly with `tone` "warn"), `note` (the find icon with `state` "ask", else
the dot; warning exactly with `note_tone` "warn"), and with `state` "ok" the sell part (`.thsell`): its caption line
"Sell at", `source.text` (never shrinks), `source.sub` (gives way first, an ellipsis), then one unit `.thsell__end`
holding "old answer" (exactly when `asked.stale`) and the best's check tag ("no check" with no `check`), which wraps
whole to a second line where the three do not fit on one; the best sell row (`.thb`, H-M3: the place the largest
text, two lines at most, "#" `rank`, `system`, "here" exactly when `here`, the trip and "jump", the check's notes;
`price` "a SCU" with `age` (amber exactly with `age_tone` "warn") and `src`; at the right "about" and `fetch`, the
block's largest figure (H-G9), `takes`, `gain` with "over what you paid", or the warning icon and "under what you
paid" exactly with `gain_tone` "warn", and "Pin this sale"; `best_note` a warning line, `yours` with the coin); the
other rows (`.ths`, in the source's order with their ranks, the check tag and a small "Pin", a meta line) and "+N
more"; then the hold's `notes` (warning exactly with `tone` "warn") and the groups' "+N more". A sell row has the
amber bar and boxed tag exactly when `check.tone` is "warn" (H-G4: looks by key only; a one-source row's tag reads
"OK UEX alone" from `check.detail`). Presses through `change()` once each (H-G2): "Not carrying" `POST
/api/trade/gone` `{"lot": <group id>, "gone": true}`, Undo the same with `false` and `gone.id`, a pin
`POST /api/trade/pin` `{"key": <row key>}` (a pinned row's `{"key": null}`; no key: disabled). While `hold.lots` has
an entry the best route's caption line carries "for an empty hold" (`tdBest`'s `held`) and the best route with
"More routes" is one unit (`.tdroute`). What gives way is `TD_HOLD_LV` (H-G8, VW-60; no haul / under a haul): the
4th to 6th loads' lines 7.3 / 7.3, the first more-route row 5.18 / 4.345, "More routes" 5.15 / 4.34, the route unit
5.1 / 4.335, the 2nd and 3rd loads' other rows 5.0 / 4.33, the 1st load's rows past its first 4.95 / 4.325 and that
first 4.9 / 4.32, the 2nd and 3rd loads' bought line and check 4.8 / 4.31 and their sell part 2.95 / 4.315, the sell
caption's `source.sub` 2.8 / 4.3, `hold.sub` 2.78 / 4.3, the 1st load's bought line 2.65 / 4.29 and plain check
2.62 / 4.29, "Not carrying" 2.35 / 4.27, the plain notes 2.33 / 4.28, `yours` 2.32 / 4.28, "Pin this sale" 2.3 /
4.27; with a pinned run the hold whole 3.35 / 4.26, never its caption alone. Never: the 1st load's lot line and best
row, `best_note`, `ship_note`, a warning check or note, `gone` with Undo. While a group stands, nothing is pinned
and there is no haul the desk is not cut whole; under a haul with nothing pinned the contract wins and the desk
leaves whole at 4.25 (R-G7). The rules are `style.css`'s block "the hold" (built tokens only; the classes
`.thold`, `.thl`, `.thsell`, `.thb`, `.ths`, `.th__*`, `.tdroute`, `.tdb__empty`). Tests: `test_page_hold.py`.

**The view Trade (plan T998 stage MG4 part P; placement A of the design T1001, the user's pick of Dec 18; DECISIONS
VW-61 to VW-64).** `app.js`'s block before `tdBlocks`: `vTrade` (the view's head, then one desk frame `.td.mgv`:
`mgHead`, tdHead's first line and the one Ask without the `for` line; `desk.fail` as one warning line, M-G10; then
`mgBlock`), `mgDiv`, `mgRow`, `mgEnd` and `mgCheck` (the model's `word` and `detail` as given, amber with the warning
icon exactly when `tone` is "warn"). The model is `views.trade_view`'s (part R; the contract is the MG4 brief's):
`desk` (six keys: `_desk`'s `state`, `can_ask`, `ask_word`, `asked`, `busy`, and `fail`), `margins` (`margins_block`'s
own return) and `off` (a string: the view's empty block "No trade desk" with it, alone; `off` and `desk` null: the same
block with "?"; `margins` null: the head alone). `VIEW_LIST` lists Trade after Crafting with the coin; `SHORT_FEED` and
`HANDS_FOOT_VIEWS` hold it, so the on-foot hands block goes before anything of the view's (KY-V20). What gives way is
`MG_LV`, one flat table (M-G6, M-G7): 3.9 / 3.85 the third rows (out, within), 3.7 the sub-lines of rows 2 and 3, 3.5 /
3.45 the second rows, 3.35 a note with no tone (state "ok"), 3.3 `left`, 3.2 `above`, 3.1 the fee line, 2.9 `age_note`,
2.8 row 1's sub-lines, 2.6 the source line's sub, 2.4 the source line, 2.2 the caption line (state "ok"); a sub-line with
a "warn" stock never. The rules are `style.css`'s block "the view Trade" (`.mg*`, tokens only; the two divisions side by
side at `@container view (width >= 1500px)`). The rule `kiosk` (part R, `rules.py`) brings the view up by itself on foot
within 15 minutes of a commodity kiosk's line. Tests: `test_page_trade.py` (with `TRADE_CAPTURES` the frames' captures,
with `TRADE_MEASURED` one JSON line a frame in the design's probe's shape).

## The base color (2026-11-28)

Built in stage A (its stage B, the setting on
the desk panel, is overtaken by the settings pop-up). One setting,
`theme.base` in `data/config.json` (an RGB triple as MOZA Cockpit writes an LED color, default
`0,0,255`), from which the page takes every color but the fixed ones.

- **`scdash/theme.py`** is the reference module (the vectors under it are exact, so do not
  "tidy" it): `parse_base`, `derive(base, look=DARK)`. The light look added a second `Look`
  record and rewrote `sheet()` ("The light look" below).
- **One reader of `config.json`**, `config.read_config`: at most 1 MB and one byte, read binary,
  decoded as `utf-8-sig`, `ValueError` and `RecursionError` caught, only an object taken. Used by
  `load_settings` at the start and by the live look, so one file never means two things. Since it,
  a file with a byte-order mark is read (it gave every setting its default before), and one nested
  100,000 deep gives the defaults with a note instead of raising out of `load_settings`.
- **The live look** (`Service._refresh_theme`, beside `_refresh_plan` in `_after_read`, and once
  in `_run` before the server starts, so `/theme.css` and `status` are right from the first
  request): at most every `PLAN_CHECK_SECONDS`, on a turn that runs anyway (no wake-up of its
  own: about 10 s with no game process is the design); one `os.stat`; a read only when the
  signature (size, `st_mtime_ns`) differs from the one recorded. **The signature is recorded only
  once the content was judged, the one taken before the read** (PlanStore's rule): a file held for
  a moment is read when the hold ends, untouched (`ThemeHeld`). The new `Theme` is made before
  anything is recorded, so a failing derivation loses nothing. Only `theme` (its base and its
  appearance) is taken live; a changed other known setting is logged as needing a restart
  (unknown keys are not mentioned:
  a restart does nothing for them either). The first look stands for the start's read and notes
  nothing; but when it cannot use the file (held, a folder in its place, damaged), the start most
  likely could not either and ran on the defaults, so the first look that can read the file
  names every known setting it holds as needing a restart (`_started_on_defaults`; the theme
  review's P2). The start's own read is not known to the service: one that worked, followed
  within that moment by a look that did not, would get the line too. A damaged file keeps the
  current base and its `from`. With `--base` the file's `theme.base` is not read (its
  `theme.appearance` still is, at the start and live); `start --base` when an instance already
  answers starts nothing and says the flag was not applied.
- **The signature can miss a write** [seen 2026-11-28, the review T034]: two writes of the same
  size less than about 1 ms apart can share (size, `st_mtime_ns`) on this PC (242 of 300
  back-to-back rewrites did; none of 100 with 1 ms or more between them), so a change written
  that soon after a look's read is not seen until the file changes again. By hand that cannot
  happen. The settings pop-up's own write of `config.json` must therefore not
  rely on the look to see it; how it does without is the settings pop-up's to settle.
- **`Theme`** (in `service.py`) holds one base's tokens in both looks, the appearance, the sheet's
  bytes and its revision; it is replaced whole, never changed in place, because a worker thread
  serves `/theme.css` from it.
  The theme is not a board input: a change sets `_dirty`, which makes that turn publish.
- **The page**: `app.js`'s `applyTheme` compares `service.theme.rev` (used only when it matches
  `^r[0-9a-f]{12}$`) with the `--theme-rev` its applied sheet sets, and swaps the link: the new one
  in after the current one, the old one out on `load`; on `error` the new one out and one retry
  5 s later. Each message may ask once, so a base changed twice within one merge of messages is
  not missed. The page holds no token name and derives nothing. `style.css`'s `:root` colors are
  `derive((0, 0, 255))` in the dark look, with `color-scheme: dark`, plus the fixed tokens (status
  colors, their fills, the failed-preflight screen's five, `--c-claude`, `--c-shadow`,
  `--c-scrim`): what the page shows when `/theme.css` did not load. Change them by running the
  module (a test compares them), never by hand.
- **The diagrams** are masked boxes: `.dg__img` is a `<div role="img">` whose `--art` is set from
  script to `url("/rig/<image>")`, drawn in `--c-text` through that mask. Without `--art` the
  mask falls back to a transparent image: a masked box with no mask is a solid rectangle. The
  image is fetched when the box is drawn, as the `<img>` was.

**Measured and seen** (2026-11-28, the game running on the PC) [seen]: a look that finds the
file unchanged costs about 8.5 µs (one `stat`), one with a new base about 1 ms (read and
derive; a single cold derivation up to 30 ms, `255,128,0` the dearest). In headless Edge against
a real instance, a change of `config.json` recolored the open page in 0.5 to 1.0 s with a
stand-in game process and in 8.4 to 9.0 s without one (one loop turn), each time with no reload,
one theme link left and the accent equal to the module's. The real page was captured at four
bases (Mining, Now, the rig reference under Salvage and the failed preflight, both ways up, and
Mining with the terminal region on), and the captures were judged for color against the
mockup's. Not seen: the side monitor beside the lit rig, which only the user can judge.

## The actions list's start-up step (2026-11-28)

Stage B of the actions view: the list of every action of the game, bound or not, that the rig reference's Find page
shows (stage C1, the lists, is built: "The rig reference" under "The page (stage 3)" above;
stage C2, the list's states, is built too, since 2026-12-01). The list is `data/rig/actions.json`
(git-ignored, about 165 KB), written by `python tools/gamedata.py actions` (its schema in
[`RIG.md`](RIG.md), "actions.json"); what the page gets is in [`STATE.md`](STATE.md),
`service.actions` and `GET /rig/actions.json`.

**Once, at the start** (`scdash/actions.py`, the user's choice: "it only needs to refresh itself
when it first starts up"). Nothing watches the list while the service runs.

- Right after the server listens, `Service._start_actions()` sweeps the temporary files a stopped
  instance left in `data/rig/`, sets the block to `checking` (with `has_list` from one lstat of
  the folder and one of the file) and starts the `scdash-actions` thread. The thread waits for the
  log's first read (`_first_read_done`), at most `FIRST_READ_WAIT_SECONDS` (30 s), and never holds
  the service's lock while it waits.
- **The record** beside the list, `data/rig/actions.state.json`: the last check's `result`
  (`built`, `kept-game`, `failed`), the builder's exit `code`, `took_ms`, the list as it then was
  (size, time, build, day, `game_read`), and after a `built` the size and time of the five inputs:
  the game's `build_manifest.id` and `Data.p4k`, `MOZA.xml`, `web/rig/rig.json`, `tools/gamedata.py`.
  No path is stored. A record of another shape is damaged and counts as none (one build), and so
  is one whose build or day holds anything `clean_text` would take out, or a lone surrogate: the
  keep path sends those two texts to the page and the log as they are (the review T047 forged a
  log line through a hand-edited record).
- **Kept** (no child) when the record says `built`, the list's game part was read, the list is
  there with the recorded size and time, and each input has its recorded size and time: a link
  check of the two names, six stats and one read of the record (under 1 KB).
- **Built** otherwise: the builder as a child (below). After a `built` the inputs are recorded as
  they were **before** the child started, so a file changed during the build makes the next start
  build again. After `kept-game` (the archive missing, the old list's game part kept) or `failed`,
  the record keeps the inputs of the last `built`, so the next start builds again: a list whose
  game part was not read is never current.
- **The child:** `[sys.executable, tools/gamedata.py, "actions", "--p4k", <LIVE>/Data.p4k,
  "--mapping", MOZA.xml, "--rig", web/rig/rig.json, "--out", data/rig/actions.json, "--time-limit",
  "30"]`, no shell, stdin closed, stdout and stderr to pipes whose last 2 KB go to the service's
  log, `CREATE_NO_WINDOW` and below-normal priority, the repo root as its folder. Not `python -I`
  (the zstd package may be in the user's site folder). LIVE is `config.live_folder(settings)`
  (`settings["live"]`, else `SCDASH_LIVE`, else the repo's place); with none, `failed` /
  `no-game` and no child. No `tools/gamedata.py`: `no-builder`, no child.
- **Its exit code is all that decides** (no text of it is parsed): 0 with a readable list is
  `ready` (`built` when the list's `_meta.game_read` is true, else `kept-game`); 11 to 17 are
  `no-game`, `no-zstd`, `no-rig`, `no-profile`, `busy`, `error`, `timeout`; anything else (1 and 2
  are Python's own, a crash), and an exit 0 that leaves no list the service can read, is `error`.
  An exit 0 that left the old list alone (the builder found nothing to change) is `ready`.
- **The service ends no process** (`NothingEndsAProcess`): the child ends itself at
  `--time-limit` (`config.ACTIONS_BUILD_SECONDS`, 30 s; exit 17). The step waits for it that long
  plus `config.ACTIONS_WAIT_GRACE_SECONDS` (5 s), then stops waiting, logs the child's pid and
  reports `timeout`. One build per start, never a retry. A stop of the service neither waits for
  a running child nor touches it, and nothing is recorded then, so the next start builds again.
- **The pipes** are read and closed by two reader threads of their own: on Windows a close from
  another thread waits for the pending read [seen 2026-11-28, a scratch test: the close took
  5.06 s, until the child wrote again]. A child that has exited closes its ends, so the readers
  end at once; a child that ignores its time limit keeps its two daemon readers until it is ended
  by hand, and if such a child writes the list late, the block says `failed` until the next start
  (accepted: the real builder ends itself).
- **The result reaches the page by itself:** each change of the block (`checking`, `building`,
  then `ready` or `failed`) is stored and published under the lock from the step's thread
  (`Service._actions_changed` calls `_after_change`), except before the first read and while the
  reader catches up, when only `_dirty` is set and the loop's next message carries it.
- **Before the child**, the list's and the record's paths are looked at with `link_on_the_way()`
  (they come first, before the record is read): a junction or a link is `failed` / `error`, logged
  once, no child.
- **What the service reads from a list** (`list_facts`): the file by the route's rule (at most
  1 MiB), `json.loads`, then `_meta.build.version`, `_meta.generated` (texts, control and bidi
  characters out, cut to 40) and `_meta.game_read` (a bool). Anything else is `error`. Nothing
  else of the file stays in memory. A kept list's three facts come from the record.

**The switch** `SCDASH_ACTIONS`, read once when the `Service` is made: unset or empty runs
`tools/gamedata.py`; `off` runs no step (no stat, no child, no `service.actions` block; the route
still serves a list in the instance's own data folder); a path runs that script instead, with the
same arguments. `tests/test_service_helpers.py` sets `off` for the test run on import, and `cli()`
and `Instance.spawn()` pass `actions="off"` (or a stand-in's path) to the process they start, so
**no test runs the real builder through the service**. A replay runs no step: with the variable
unset it serves `config.DATA_DIR`'s list read-only and sends a `ready` block read from it at its
start; with `off` or a path, nothing (no block, a 404). It is not a `config.json` key on purpose
(the data folder is writable by every account, and the key would name a program).

**To rerun it** (the list after a binding change while the service runs, or a fresh measurement):
`python dashboard/scdash.py stop`, delete `dashboard/data/rig/actions.state.json` only to force a
build when nothing changed, `python dashboard/scdash.py start`; `status --json` then shows
`actions` (`state`, `result`, `code`, `took_ms`), and `data/service.log` the step's lines
(`actions list: building (MOZA.xml changed)`, then `actions list: built (exit 0, 0.45 s); the
builder said: Wrote ... | done in 0.37 s, peak 82 MB / -`). `python tools/gamedata.py actions` by hand
writes the same file; the page shows it after its next reload. If that run replaced the file, the
next start builds once (the list's time no longer matches the record), and the builder leaves the
file alone when nothing changed.

### Measured (the actions step, 2026-11-28, about 4:50 PM, the game not running, a warm cache) [seen]

On test instances started with `start` from a worktree (a temporary data folder, a free port, the
sample log `run_a.log`, `SCDASH_ACTIONS` unset), the real builder and the real `Data.p4k`. The
scripts are scratch files of that session.

| What | Measured | Target |
| --- | --- | --- |
| A first start, no list: the step (decision, child, reading the list, the record) | 0.45 s (`took_ms` 453); the builder's own line: "done in 0.37 s, peak 82 MB"; 769 listed, 0 problems | under 3 s, under 100 MB |
| The builder's command as the step runs it, from the parent's side (three runs: wall time from `Popen` to its exit, peak working set read on the child's handle after it) | 0.44 to 0.50 s; 82.5 to 83.5 MB | the same |
| A second start, the record matching | no child; the log's "actions list: current (...): no build" | - |
| A start after the record's `MOZA.xml` entry was edited (the file itself untouched) | one child, 0.45 s; the builder said the list "is current" and left it alone: the same time and bytes, `rev` 0 | - |
| `--live` an empty folder, a list on disk | `ready`, the list's `game_read` false, the record `kept-game` with no inputs; the next start built again ("the last check's result was kept-game"), 0.11 s each | - |
| `--live` an empty folder, no list | `failed` / `no-game` (exit 11), 0.08 s | - |
| The service's private working set | 25.2 MB at its first answer, 26.0 MB three seconds after a build; 25.2 MB with the step `off` | 30 MB |

Python 3.12.10 and its `pythonw` (what `start` runs) both import `zstandard` 0.25.0. Not measured
here, and the user's to arrange (stage B): a cold cache (the first
start after Windows restarts), the game loading, the game in the PU. A second start in any data
folder showed a peak working set near 70 MB (the private working set stayed at 25 MB) with the
step `off` too, so that peak is not the step's [seen; its cause not looked into].

## The keys and the hands block (stage K4 of plan T781, 2026-12-14)

`scdash/keys.py` adds the keys beside each strip row, the keyboard-only list under it and the
message's top-level `hands` (shapes and invented examples: [`STATE.md`](STATE.md), Controls under
"Blocks the views share", and `hands` under "The message"). Built by Worker T809; not yet reviewed,
not yet seen on the side monitor.

- **One source:** `data/rig/actions.json` (its `inputs` and `lists`, stages K1a and K1b), read by
  `keys.Loader` once per change of its size and time, and only when `Service._keys_due` is set: at the
  start, when the start-up step publishes, when a game run ends. Never at each payload, and no game
  file. `board.build(..., keys=)` gets `{"snap", "word"}`; `_keys_version` is in the board's inputs.
- **The context** (`keys.context`, plan §4.6's table) is worked out in `views.hands` at each build,
  before the model, in a guard of its own: `ground`, `tool` (the state's `held` by its EXACT class in the
  list's `tools`, review T795; only while the game runs; 1,800 s), `foot`, `rig`, `none`. Off the rig a
  view's `controls` is null (KY-M3). The service lifts `hands` out of `board` into the message
  (`_lift_hands`) and writes a `ctx` line to the recording at each change (`_rec_ctx`).
- **The step's inputs** are seven since K4: the game's saved profile (`actions.saved_path`, may be
  missing: recorded as null) and `reference/keys.hand.json` join the five; a record written before
  K4 means build. When a game run ends with the saved profile changed, `Step.rerun()` runs the check
  once more on its own thread (KY-F2); it starts no child while the game's process is alive (KY-F3).
- **`keys` "old"** (KY-M6): another build than the log's `FileVersion`, a list whose game part was not
  read, or the saved profile's stat unlike the record's.
- **Tests:** `tests/test_keys.py` (every row of §4.6's table, the strip's and the hands block's
  shapes, `shared`, `changed`, `cleared`, the cut at 16, a dead map, the three `keys` words, KY-M8's
  strings, the `ctx` lines, KY-F1 to KY-F3 on the step's stand-in); `views_baseline.py` takes K4's three
  added paths out of the five activity views' digests (`K4_CONTROLS_PATHS`), so the digests did not move
  (KY-M10).

## The light look (2026-11-28, settings stage S1)

Built in stage S1, with the user's
answers of about 2:15 PM: the small status marks on the light ground are the 4.6:1
shades, the alerts keep their own colors on their dark fills, and the diagram's changed numbers
get a ring in both looks. One more key, `theme.appearance` in `data/config.json`: `"dark"` (the
default), `"light"` or `"system"`. The pop-up that will set it is stage S3; today it is set in the
file.

- **`theme.LIGHT`** is the dark record mirrored in contrast around the ground,
  `(Y' + 0.05) * (Y + 0.05) = MIRROR_K`, so every pair of tokens has the same contrast ratio in
  both looks. Chosen, not mirrored: the ground (0.90), the accent's chroma (0.25), one accent
  luminance for every hue (0.0617), the look's own ink blue for a base with no color, and the
  status inks `#007845`, `#905E00`, `#D30013` (`fit(INK_Y, INK_C, hue)`, 4.6:1 on the darkest
  light ground). The quiet rule runs against the inks: the light accent goes quiet only on red and
  orange rigs, and by 0.219 at most.
- **One mechanism, the stylesheet.** `theme.sheet(dark, light, appearance)` writes every derived
  token as `light-dark(<light>,<dark>)` and `color-scheme` from the appearance (`light dark` for
  `"system"`); the revision covers both, so a change of either reaches the page as a base change
  does (the link swap). The page needed no script and no attribute: `app.js` and `index.html` are
  unchanged. `style.css` holds the status colors, `--c-shadow` and `--c-scrim` as pairs (the dark
  halves are the old values; tests pin both halves), and `color-scheme: dark` on `:root` as the
  fallback when `/theme.css` did not load.
- **Signal surfaces keep the dark look.** One rule gives `.alert`, `.toast`, `.si--bad`,
  `.app.is-fail .view` and `.app.is-fail .feed` `color-scheme: dark`; a second says the text color
  again for those that set none of their own, because `color` is inherited already resolved [seen:
  without it an alert's title took the light look's ink, rgb(18, 21, 26)]. A fixed fill
  (`--c-warn-tint`, `--c-bad-tint`, the hatching, the failed-preflight colors, `--c-on-bad`) is
  used only inside a surface: the failed preflight's own fills are written under
  `:where(.app.is-fail .view)` and the red alert's under `:where(.alert)`, which add no
  specificity (`.alert.alert--bad` would have beaten `.offline`'s padding), so the static test can
  prove the containment from the source.
- **The toast's shadow is the page's** (the user's answer of 2026-12-02, [`DECISIONS.md`](DECISIONS.md)
  ST-9; T180). The toast stays a signal surface, but its shadow falls on the page, so it follows the
  look as the desk panel's does: `rgba(24, 32, 48, .22)` in the light look, black at 55 % in the dark
  one as before. `var(--c-shadow)` on the toast would resolve under its own `color-scheme: dark`, so
  it takes `--c-shadow-page`, registered with `@property` as an inherited `<color>` and set on `:root`
  from `--c-shadow`: a registered color holds the color `light-dark()` chose on `:root`, and the toast
  inherits that color. Unregistered, the property would carry the pair to the toast and resolve it
  dark there [seen 2026-12-02 in headless Edge: T180's prototype, and its mutation that took the
  `@property` out, which both tests below catch]. So the toast's shadow is the one color of a signal
  surface that is not the dark look's; the walk of every drawn element stages no toast. Held by
  `test_page_static.BaseColor.test_the_toast_s_shadow_is_the_page_s` (the rule as text) and
  `test_page_browser.LightLookInTheBrowser.test_the_toast_s_shadow_follows_the_look` (the computed
  shadow against the desk panel's under "light", "dark" and "system" with either scheme, the toast's
  own colors unchanged).
- **Each key of a settings group is judged alone** (`config._check` with its notes): a refused
  `theme.appearance` takes `"dark"` and leaves `theme.base`, and the other way round; this holds
  for `window` and `terminal` too, and a key a group does not have is noted (stage 4's `_check`,
  kept in the merge onto `main`; `WHOLE_BLOCK`, which refused the theme whole, went). A group that
  is not an object is refused whole, as before. `config.theme_setting(obj, flag_base=None)`
  returns `({"base", "appearance"}, given, notes)`.
- **The live look** takes the appearance beside the base and logs `theme appearance light (was
  dark)`. `--base` now fixes only the base: the look runs with the flag too and takes the file's
  appearance (`theme_setting(obj, flag_base)` drops the file's `theme.base` before it is judged,
  so it is not noted either). Its two lines about the file are worded for the base in use: a
  refused `theme` says `using {'base': '<the flag's base>', 'appearance': 'dark'}`, and the file
  gone says `the theme takes the default look, dark; the base stays <the flag's base> (--base)`,
  or without the flag `the theme takes its defaults, base 0,0,255 and the dark look` (the review
  T049's F7: they named 0,0,255 and the default base under the flag). The start's own notes
  (`load_settings`, in `scdash.py`) still judge the file's `theme.base` under the flag, as in stage
  A: a refused one there is noted with `using '0,0,255'`.
- **The ring** (`.dn--em:not(.dn--axis)`): 2 px of the accent 2 px off the disc, 4 px pointed at
  or opened, where a plain number's is 3 px as before; an axis word keeps its box.
- `service.theme` and `status.theme` gained `appearance` and `pale_light`; the `Theme` line of
  `status` reads `Theme     0,0,255 (config.json), dark`. `fixed` is stage S3's.

**Tests** (each shown to fail without what it checks: 23 mutations, all caught, the run's list in
the git-ignored `.claude/scbot/notes/T006/`): `LightRecord`, `DeriveLight`, `LightSweep` and `Sheet`
in `test_theme.py` (the mirror, the inks, the light vectors, the sweep under `LIGHT` with the inks
at 4.5:1 and the accent 0.200 or more from the text, the two-look sheet byte for byte);
the appearance cases among the `Theme*` classes of `test_wiring.py` (each key alone,
the start's appearance, the appearance live in process and over HTTP, `--base` with the file's
appearance, the `Theme` line); five rules in `BaseColor` of `test_page_static.py` (the pairs, the
dark fallback, the two surface rules, every fixed fill inside a surface, the ring; each checker
first run on made-up rules that break it); and `LightLookInTheBrowser` in `test_page_browser.py`
(each appearance under each emulated scheme; the failed preflight's view and feed, a red, an amber
and a green alert, the strip's red cell and the toast captured in both looks one pixel inside
their boxes and compared to the pixel; the ink on the ground and the fixed color inside an alert;
"system" following the scheme with no message; the 18 px floor in every view in the light look;
the ring in both looks). `EDIT` there rewrites each message, for the alerts and marks a log does
not have. A capture waits until no animation runs: the failed preflight's head fades in when it is
drawn again, and `--force-prefers-reduced-motion` does not stop it (its `arrive` animation is not
in the reduced-motion rule; not changed here).

**The review's fixes** (T049's findings F1 to F5 and F7, made by T050 on the merge onto `main`,
each with a test that fails without it; the mutation run is in the git-ignored
`.claude/scbot/notes/T050/`):

- The rule that sets `color-scheme: dark` names exactly the five surfaces, in order
  (`test_page_static.SURFACES`): a page part added to it used to pass. Stage S3 extends the list on
  purpose, in the stylesheet and in `SURFACES` together.
- `test_every_drawn_element_in_the_light_look` (`LightLookInTheBrowser`) walks every drawn element
  of every view, both ways up, with three alerts and a red feed line, the desk panel, the "no
  connection" banner and the rig reference under Salvage, in both looks, on the class's scene and
  on a second one with data (the whole of `run_a.log` with its plan, in a second tab: the class's
  scene draws most views as an empty frame, and no figure with a unit, so `.fig__unit` added to the
  dark rule passed the walk there); about 70 s. Outside the five surfaces (the design's list, not
  the stylesheet's, so a part wrongly put in the dark rule is caught) the scheme is light, no color
  is one only the dark look has, and text of its own is 4.5:1 or better on the first ground under
  it; inside them every color equals the dark look's. It is the review's probe `p_page.py`, made a
  test.
- The fixed-fill check counts only the element and its ancestors (`ancestry()`): a part followed
  by `+` or `~` is a sibling (`.alert + .pickbar` is outside the alert; `.alert .x + .y` is inside
  it, since siblings share a parent).
- `color: inherit`, `unset`, `initial`, `revert`, `revert-layer` and `currentColor` are no color of
  a surface's own (`NOT_OWN_COLOR`): such a surface belongs in the second rule, and a rule that
  gives a surface one of them is reported even when the surface is in the second rule (placed
  after it, it undoes it: the review's own mutation, which the fix it proposed would not have
  caught).
- The file gone and a damaged file are tested from the light look too (`gone_from`,
  `damaged_from`): gone gives the default appearance, damaged keeps the current one; both check
  the theme the service holds and the sheet it serves, not only the last message (a change made
  without a publish passed).
- An axis word's box is checked on the levers page under Salvage, where "Dial" changes job (on the
  grip's front page the list was empty, and `all()` passed on nothing).
- The `--base` lines above, and README's "a refused word ... the page takes the dark look" (it said
  "stays dark": a light page turns dark).
- The pixel test of the signal surfaces counts a pixel as differing only when a channel moves by
  more than 1 of 255 (`PIXEL_NOISE`). The red hatching's repeating gradient is painted 1 of 255
  apart from one paint to the next, on a lattice along its stripes [seen 2026-11-28: T049 once on
  the failed preflight's view; the lead's whole suite twice on main, 12,784 pixels of the red
  alert, every one off by exactly 1 on the two hatching colors, the text, icon and border equal];
  a look difference is tens of units.
- The test's own alerts carry one fixed time in both looks (`ALERT_T_MS`, in `show_alert` and in
  `stage()`'s alerts). The page writes an alert's `t_ms` beside its kind as a clock time, and the
  time was read from the clock for each look, so a minute that ended between the dark and the
  light shot changed that line [seen 2026-11-28, T050: the amber alert, 69 pixels, all in its kind
  and time line].
- A pair of shots is compared only when both were taken under the same strip text, read just
  before and just after each shot (`capture`, `STRIP_TEXT`); otherwise the pair is taken again,
  back to back, at most `RETAKES` (3) times. The strip's clock has proportional digits (its
  `font` shorthand resets `.num`'s `tabular-nums`; the rule dates from stage 2), so its block
  changes width each minute and moves the blocks after it by a fraction of a pixel [seen
  2026-11-29, T050: 277.22, 277.53, 277.72 and 275.61 px at 5:23 to 5:26 AM; the joystick cell
  146 then 147 px wide after `INNER_BOX`'s rounding, which failed one class run in five]. A
  difference under one strip text still fails.
- A surface that differs gets up to `DIFF_PAIRS` (3) more pairs, each back to back, and passes
  when any dark shot of it matches any light shot to `PIXEL_NOISE` (the lead's choice,
  2026-11-29). The renderer paints a small icon's edge in one of two states from one paint to the
  next, either look in either [seen 2026-11-29, T050: the four corner pixels of the failed
  preflight feed's first 18 px icon, (125,131,147) or (115,120,134); a first pair differed in
  about 6 runs of 17, and once a retake differed too with the states swapped; waiting up to 1 s
  after the animations did not change it], while a look difference is the same at every paint
  and never matches. Every differing pair goes to stderr ("... differed on N pixels between the
  looks in pair K ...") with its shots kept in a `scdash-shots-first-` folder. Shown not to let a
  look difference through: each CSS mutation that changes a captured surface's paint fails after
  every pair (T050's `mutate_paint.py`, in the git-ignored `.claude/scbot/notes/T050/`).
- `LightLookHarness` checks all of it with no browser: `differing` at `PIXEL_NOISE` (1 of 255 the
  same, 2 counts); `show_alert` and `stage()` run on a page that records their scripts, just
  before and just after a minute ends; and the pixel test itself with `capture` scripted (a pair
  the strip moved between is taken again; a difference once passes on the next pair, one for two
  pairs on the third; the two states swapped pass by a cross-match; a difference that stays
  fails after every pair; a strip that never holds fails), and `capture` on a page whose strip
  changes during the shot.

F6 (the toast's dark shadow on the light page) was left for the user's call, and settled on
2026-12-02: the shadow follows the look ("The toast's shadow is the page's" above).

**Measured and seen** [seen 2026-11-28, the game running]: `derive(base, LIGHT)` takes 0.6 to
1.9 ms (the dark one 0.6 to 21 ms, red and orange the dearest), so a `Theme` costs up to about
23 ms, at the start and on a change only.

**Captured** [seen 2026-11-28, headless Edge 158, the game running; the git-ignored
`.claude/scbot/notes/T006/captures/`]: the real page under `"light"` at bases `0,0,255`,
`0,255,0`, `255,0,0` and `255,255,255` (Mining, Now, three alerts, the rig reference under
Salvage, the failed preflight, both ways up with the terminal off, and Mining with it on), looked
at beside the mockup's `look_*` and `inks_bases` sheets: the same look, with the 4.6:1 inks. In
the dark look, the same screens and the desk panel at the four bases, from this build and from
`30c841c` side by side with the page's clock frozen in both: 38 of 57 identical; the rig
reference differs only where the ring is drawn (about 5,000 pixels); Mining and Now in portrait
on 11 to 43 pixels by at most 2 of 255 (the renderer's own noise); and the desk panel, with a
timer list long enough to scroll, only in its two native scroll bars, which are now dark. Under
`"system"` a headless page with no emulated scheme showed the dark look on this PC
(`prefers-color-scheme: dark`; Windows' app mode is dark): headless Edge follows the system
setting, not the light look the settings design expected. Not seen: the real app window (not opened
while the game ran), the side monitor, a change of Windows' app mode.

## The frame (2026-11-29, settings stage S2)

Built in stage S2, to
the user's answers of 2026-11-29: a layout forced on a window of the other shape is
drawn smaller and whole, with a note giving the percentage (question 2), and "Portrait" never turns
the picture (question 3). One more key, `page.orientation` in `data/config.json`: `"auto"` (the
default), `"landscape"` or `"portrait"`. The pop-up that will set it is stage S3; today it is set
in the file. [`STATE.md`](STATE.md), `service.page`, has what the page gets.

- **The frame.** `index.html` wraps `.app` in `<div class="stage" id="stage">`, the query
  container `page` (`container: page / size`), and carries `data-orient="__SCDASH_ORIENT__"` on
  `<html>`. Every page-level query of `style.css` became a container query on `page`, by rule
  (the notes' `rewrite_css.py`): on `2109eb8` they were 17, not the 13 of the settings design's table (12
  `orientation` queries, one of them the portrait `--pad` and `--t-hero`, which moved from `:root`
  to `.app` because a container query cannot style its container or anything above it; two
  `portrait, max-width`; one `portrait and max-height`; two `max-width`). The window's lengths
  became the frame's (`41cqw`, `37.5cqh`, `100cqw`, `100cqh`); `.app` is `100%` of the frame, and
  the frame `var(--win-w)` by `var(--win-h)`, which are `100vw` and `100vh`, divided by 1.5 in the
  very large window's block, whose `zoom: 1.5` stays on `:root`. Only `prefers-reduced-motion`,
  the very large window's query and the fit's two blocks still ask the window.
- **The fit is the stylesheet's**, as the design's review chose: in a landscape window under
  `portrait` (and the other way round) the frame is exactly 1080 x 1920 (1920 x 1080), scaled by
  `--fs: min(tan(atan2(var(--win-w), var(--fw))), tan(atan2(var(--win-h), var(--fh))))` and
  centered; `.fitnote`, outside the frame, shows the layout's name and the percentage. The script's
  fallback (`layoutFrame()`) was not needed and is not built. **The frame's transform** makes it
  the containing block of the desk panel and the toast (`position: fixed`), so they stay inside a
  frame drawn smaller; a forced frame always has one, even at scale 1. `container-type: size` does
  not (Edge 158: computed `contain: none`; a fixed child ignores a moved frame under "auto": the
  review T076's F5; this line said it did).
- **The frame's edge** is the design's 1-pixel `--c-line-2` line at any scale: `body::before` in
  each fit block, `position: fixed`, a 1 px border just around the frame's drawn box, outside the
  transform, so the engine puts it on whole pixels (review T076, F4), and `z-index: 1`, above the
  frame. Without the `z-index` the frame's panes are painted over the line wherever its pixel is
  also the frame's last one (at some drawn sizes, the right edge at 1053.125 px at 1600 x 900, and
  in the very large window's zoom, where the 1 px offset is 1.5 device pixels). Found by the
  review's round 2; without it there was no full line pixel on 1099 of the 1999 rows of the right
  edge at 3840 x 2000, on 496 of 900 at 1600 x 900 with the terminal on and on 158 of 900 with it
  off. The first fix round's reading, "one full pixel each side" at 37.5 % to 68 %, was taken on
  one row in the view, where the frame was clear, and held only there. [seen 2026-11-29, headless
  Edge 158: on every row (column) of both edges inside the window, a full (42,51,69) pixel just
  outside the frame and the ground beyond it, at 37.5 %, 47 %, 56 %, 68 % and drawn larger (104 %
  in the zoomed 3840 x 2000, 112.5 %), the terminal off and on;
  `FrameInTheBrowser.test_the_frame_s_edge_is_one_full_pixel_at_any_scale`, which fails without
  the `z-index`.] Where a pane's line-colored border or head meets the edge, the frame's own last
  pixel is that color too (with the terminal on, 16 rows of the left edge at 1920 x 1080), so the
  line reads a pixel thicker there. Tried first: the frame's own `outline`, scaled with it (two
  faint pixels each side, (15,20,27) and (11,15,21) on a ground of (7,10,15) at 56 %, next to
  invisible at 37 %; `outline-width: calc(1px / var(--fs))` is snapped down to 1 px by the engine);
  `box-shadow: 0 0 0 calc(1px / var(--fs))` with `--fx` rounded (the left a full pixel, the right
  split wherever the drawn width is not whole: one (22,28,38) pixel at 56 %). A pseudo-element is not
  matched by `*`, so its box is content-box: its width is the drawn width, not 2 px more. Fixed, so
  a line outside the window (a frame touching both sides) never gives the page something to scroll.
- **A window too small for the note** (400 x 300, 300 x 400): it wraps (`overflow-wrap: anywhere`),
  then is cut (`max-width`, `max-height`, `overflow: hidden`) inside the window, so a focus can no
  longer move the page by its overflow (it went 8 px past at 400 x 300). Under "auto" such a window
  still overflows as on `2109eb8` (at 400 x 300 the strip alone is 356 px tall): that is "Follow the
  window" itself, which S2 leaves as it was.
- **`app.js`** sets `data-orient` from `service.page.orientation` (one of the three words, else
  nothing), writes the note's words when it starts, on `resize` and when the setting changes
  (`writeFitNote`, never on the tick); on a change it also puts an open desk panel under its button
  again and hides the toast, both placed in the old layout (review T076, F3: the panel stayed 4 px
  off at the side monitor's sizes, 36 px at 700 x 900); and it divides every box it measures on the screen by
  `drawnScale()`: the root's zoom times the frame's scale, exactly `zoom()` while the frame has no
  transform. Five places measure today (the desk panel and the toast, now from the frame's own box;
  the rig reference's two scrolls into sight; the actions rail, stage C1's, which the settings design did
  not know of). `zoom()` is read only by `drawnScale()` and the note.
- **The service** holds `page_orientation`, judged by `config.page_setting()` in the same live look
  as the theme (`_look_at_theme`, then `_take_page`; not renamed `_refresh_settings`, to keep the
  merge with the telemetry stage small): sent as `service.page`, served as `orient` in
  `_page_vars()` (the server's `page_vars` replaced whole on a change), in `status` as `page`
  `{orientation, from}`, and on the text's `Layout` line (`follow the window (default)`). The
  "restart needed" line leaves `page` out.

**The proof that "Follow the window" did not change** (S2's first "done when", taken before the
setting was read; the notes' `proof.py`, results in the git-ignored `.claude/scbot/notes/T042/proof/`)
[seen 2026-11-29, about 11:50 AM to 12:05 PM, headless Edge 158, the game running]: one instance of `2109eb8`'s page, and for
each screen two shots in the same second with the page's `Date.now` frozen: the old stylesheet, and
the new one (served through the DevTools Fetch domain) with `.app` wrapped in the frame and
`data-orient="auto"`. Every view the service can send, the desk panel open, the alerts and the failed
preflight, at 1920 x 1080, 1080 x 1920, 2560 x 1300, 1280 x 720, 820 x 1000 and 3840 x 2000 (zoomed),
terminal on and off: 180 pairs, no element's box moved (every element of `.app`, to 0.01 px), and at
most 4 pixels of a screen differed by more than 1 of 255 (worst 8 of 255, all at 3840 x 2000; up to
181 pixels by exactly 1).

**Tests** (each shown to fail without what it checks: 22 mutations, 15 read as text and 7 in the browser, all caught; the notes' `mutate.py`; the review T076's fix round, 30 more, each against the test made for it, 29 caught: the one missed, the portrait note's `max-width` floor of 200 px put back, is equivalent at the sizes tested, since the wrap alone keeps the note inside the window; the notes' `fix1/tools/mut.py`):
`test_page_static.TheFrame` (no `@media` but the window's own and the fit's two, in which every rule
begins `:root[data-orient=` the other shape; `vw` and `vh` only in `--win-w` and `--win-h`; no
container query without a known name; no `page` query that styles the frame or what is above it;
the fit's rules as designed; each box measured on the screen (`getBoundingClientRect(`,
`getClientRects(`) reaching a division by a name given `drawnScale()` in its function, measure by
measure (`unscaled_measures()`, with `function_at()` and `_bound_name()`: the review T076's F6, the
check was per function); no window size asked anywhere (`innerWidth`, `outerHeight`,
`visualViewport`, `screen.*`, `documentElement.clientWidth`) and no layout length (`offset*`) read
beside a screen box outside `drawnScale()`; no `cqw` or `cqh` inside the view region, written or
through a token (`frame_lengths()`, `view_frame_lengths()`), and the seven declarations that take
the frame's lengths pinned; `writeFitNote()` only at the start, on `resize` and in `applyPage()`,
which only `render()` calls, never the tick; `zoom()` only in `drawnScale()` and the
note; `.stage` the only parent of `.app`, the note outside it, `data-orient` on `<html>`; each check
first run on made-up text); in `BaseColor`, S1's three low points from T050's confirming run: a class
inside `:has()` is not the element's own (`ancestry()`), every `var()` names a token something sets
(`unset_tokens`), and F5 shown on the page's own stylesheet with the second rule's selectors as they
are; `PageLayoutSettings` and `PageLayoutLive` in `test_wiring.py`; the placeholder in
`test_server.FilesAndToken`; `test_cli.StatusLayout`; `FrameInTheBrowser` in `test_page_browser.py`
(a forced layout that fits is the window; one that does not is the side monitor's page drawn smaller,
centered, touching two opposite edges, with the note; the same page smaller box for box, Mining both
ways, terminal on and off; the desk panel under its button and inside the frame in seven shapes; the
refused change's toast inside the frame; the floor in the layout's own sizes, every view
(`SMALL_LAYOUT`); the very large window; no first frame at full size over ten loads; a change of
`config.json` re-fits the open page with no reload and is served to the next; and, from the review
T076's fix round: a page opened in a forced layout gives the layout's name and percentage with no
resize in it (F1); a change with the panel open puts it under its button again and takes the toast
(F3); one full pixel of the edge each side at six scales (F4); a word the page does not know, put in
a message through `EDIT`, changes nothing; the toast's right edge is the menu button's; the page's
own breakpoints and lengths pinned at seven window sizes and layouts (the terminal's column 780 at
1920 x 1080, 525 at 1280 x 720, 369 at 900 x 700, its band 720 and 488, the portrait padding 36,
the strip's rows, the feed's lines, the terminal's border side, the desk panel's room the frame's
height: F7, which the six changes made together passed before); the note inside the window and
nothing to scroll at 400 x 300 and 300 x 400); `RigInAFrame` in `test_page_rig.py` (the same page
smaller for grip front and Find; a row and its number lighting each other at the drawn places; a row
opened from Find in sight in its list, drawn smaller and larger); and `ActionsInAFrame` there (F2:
a rail of 97 groups and a ship group of 67 actions; the fold line, an entry half out of sight and a
row half out of sight brought into sight with their foot exactly on the list's, at 56 %, 112.5 %
and the very large window's 104 %). In `test_wiring.py`, `from` is `config.json` when the file says
"auto" at the start, and both held-file warnings name the layout too. `COLOR_LITERAL` no longer
takes `tan(` for the color tan.

## The settings pop-up (2026-11-29, settings stage S3)

Built in stage S3: a gear at the end of the status strip opens a modal pop-up with the
three settings of `config.json` (`theme.base`, `theme.appearance`, `page.orientation`; a fourth,
`terminal.enabled`, since stage S4-B: "Stage S4-B" at the end of this section; and a fifth,
`page.controls` (plan DX, stage DX-P1)), and the
service writes each through one `CHANGE` route, `POST /api/settings` ([`STATE.md`](STATE.md), "The
settings write", has its answers). The user has used it since: the terminal's switch, on and off
(DECISIONS TL-10).
A fifth key, `page.controls` ("hide", the default since 2026-12-12, or "show": the controls block on each activity
view; DECISIONS ST-11), is taken by `POST /api/settings` since plan DX's stage DX-S (Dec 9), read
live as `page.orientation` is and sent as `service.page.controls`; its part in the pop-up and the
views without the block are stage DX-P1's (the fifth part, below, and "Rig controls" in "The page"). Tests: `tests/test_controls_setting.py`
(DX-R20 to R23).
Since plan T693 stage B3b-2 the pop-up's first part is Force feedback, shown only while the force feedback service
is installed, with a window of its own opened over the pop-up ("Force feedback", "The page"; DECISIONS ST-18).

- **The gear** is the strip's last thing, 10 px after the switcher: the cell stays `.sw` (a `<div>`
  now) holding the `<nav class="sw__nav">` of views (`display: contents`, so every rule for `.sw`
  holds) and then `#sw-gear`, which never shrinks (`flex: none`: it was squeezed to 24 px by a long
  place and ship, review T081 F2). Its 54 px (44 and the 10 apart) cut the place and the ship from
  1500 to 1553 px that fit without it, so the strip's two-row line moved from 1500 to 1554 px. The
  note beside a forced layout has a Settings button too; its focus ring is drawn inside it (the
  note is `overflow: hidden`, S2's review point 1).
- **The pop-up** is a `<dialog id="settings">`, a child of `<body>` outside the frame, opened with
  `showModal()`: always at full size, 680 px wide (less below 712), sized by `--win-w` and
  `--win-h` (the window over the very large window's zoom; no `vw` or `vh`, so S2's rule needs no
  exception), its one `@media (max-height: 1200px)` block (800 px until stage S4-B) holding only `.set` rules (S2's static
  test takes such a block and nothing else). Its content is one box, `.set__box`, which scrolls in
  a short window, so a press and a release that both land on the `<dialog>` itself are on the
  dimmed page and close it; a press in the color field let go out there is a selection and does
  not. **Chromium's modal does not keep Tab inside** [seen 2026-11-29, headless Edge 158: Tab past
  Done went to the document]: Tab on Done goes to Close, and Shift+Tab on Close, on the heading, on
  the `<dialog>` itself (where a click on its text puts the focus) or on `<body>` to Done. The
  listener is on the document: a key pressed with the focus on `<body>` never reaches the dialog
  (review T081 F4). The focus starts on the heading and goes back to the opener on close (the
  `close` event is a task: `aria-expanded` turns false a moment after `close()`).
- **A choice** goes out with `request()` under the desk panel's `busy`: the clicked control is busy
  and a radio group disabled until a message carries the answer's `value` (`SET_HOLD_MS`, 15 s, at
  most); `"applied": false` adds "Saved. The service has not picked it up yet." in the amber line's
  style, which goes with that message or the 15 s. A refusal goes back to what the service runs with
  and is worded under its control ("Not taken: " for a 400, "Not saved: " otherwise, a 403 as "This
  page is out of date. Reload it.", no answer as "The dashboard service did not answer. Nothing was
  changed.", and no answer within `REQUEST_SECONDS`, when the write may have been made, as "... did
  not answer within 8 s, so whether it was saved is not known. ..."); one that arrives after the
  pop-up was closed is also said in the toast, "Settings, <setting>: <the line>" (review T081 F3).
  Once a group's radios are enabled again, the focus goes back to its checked one when it had
  dropped to `<body>` (disabling them drops it), so the arrow keys keep working (`refocusGroup`,
  F4). While a change is on its way (and up to `SET_HOLD_MS` after "Saved. The service has not
  picked it up yet."), a choice in another group, or Apply, is not sent, and its line says "Not
  sent: another setting is still on its way. Try again in a moment." until the controls are free.
  The page's own changes (the switcher, the desk panel) share `busy`, so a click on them in that
  time is dropped as before, without a word. With no connection, or no message yet, a red notice
  (`.set__gone`, a sixth signal surface in the stylesheet and in `test_page_static.SURFACES`) and
  every setting's control disabled; `fixed` (`--base`) disables the color field and Apply and says
  so.
- **Its help lines** are written when it opens, with each message, when the browser's scheme changes,
  and from `writeFitNote` (start, resize, a layout change), which hands on the frame's percentage, so
  the pins on `zoom()`'s users and on `writeFitNote`'s callers did not move. The layout line names the
  window's size: `windowWords()` is the one place the page reads `innerWidth` and `innerHeight` (words
  only, no measure; pinned in `TheFrame`). Nothing of it runs on the tick; `showOffline` (called each
  second while the stream is lost) fills the pop-up only when the banner changes.
- **The write** (`service.py`): refuse, never repair, one key, the rest of the file byte for byte as
  `json.dumps(indent=2)` writes it (so `config.example.json` lost its blank lines and comes back byte
  for byte but for the key's line); the signature looked at before each try of the rename; then the
  live look on the file just written, its recorded signature dropped first. A key written twice
  anywhere is refused, not only at the top or in the key's group as the settings design has it: the whole
  file is written again, so json's choice of the last would drop the first. A text to be written
  over `config.MAX_CONFIG_BYTES` is refused too (409), for the value already held as well: the
  indent made a one-line file of 400 KB 2.6 MB, which `read_config` then refused, so every setting
  took its default at the next start (review T081 F1). An empty file is worded "it is empty".
  **Accepted limit** (the user, 2026-11-29, F5): an editor's save landing between the last look
  and the end of the rename, the rename included, is replaced, with no error for the editor
  (review T081: 38 of 600 saves 0 to 3 ms after a request); `replace_if_unchanged`'s docstring
  has the measurement, and why holding the old file open is no cure.

**Tests:** `SettingsReader`, `SettingsEndpoint`, `SettingsOverHTTP` and the settings route in
`Endpoints` (`test_wiring.py`); in `test_page_static.py` the `.set` media block, `windowWords`, the
tick and `showOffline` pins, the dialog outside the frame and the gear after the `<nav>`, and
`.set__gone` in `SURFACES`; `SettingsInTheBrowser` and `SettingsWithoutTheService`
(`test_page_browser.py`, real pointer and key events: the modal, Escape, the dimmed page, a base
typed and Enter, `0,300,0`, Light and Portrait from the pop-up, the note's button, a press let go
outside, a change held with the Fetch domain and an answer with `"applied": false`, markup in a
reason, a second page, the floor at 1920 x 1080, 1080 x 1920 and 1280 x 720, the service stopped,
`--base`; since the fix round of review T081: the gear's size and gap and the strip's names from
1500 to 1920 px, Shift+Tab from each starting place, the focus back after a choice, a refusal after
the close in the toast, a 403, no answer and a timeout worded, a second change held, a forced
layout that matches the window, a short and a narrow window and the dimmed page). The captures
(29, with contact sheets) are in the git-ignored `.claude/scbot/notes/T043/captures/`.

### Stage S4-B: the Claude terminal's switch in the pop-up (2026-11-30)

Built in a worktree (T107) from `main` at `fcc5d2a`; the service's half is
"Stage S4-A" above. The user used the switch on and off in the real window on 2026-12-01 (their
report of 2026-12-02, *Only the user can check*).

- **The fourth part**, "Claude terminal", after Layout: two joined cells, Off then On (`.seg`, the
  radio name `terminal`, the key `terminal.enabled`), one line for what comes back (`#set-term-err`,
  restyled amber by `say()` for "Saved. The service has not picked it up yet." and "Not sent: ...",
  as the layout's `#set-lay-err` is; the design's second line, `set-term-msg`, would never be used and
  is left out), and the help line. A choice goes out on the click or the arrow key, with no
  confirmation (the user's answer), through `sendSetting` like the other groups: the group disabled
  and the cell busy until a message carries it. In a replay both cells are disabled.
- **The fifth part**, "Rig controls" (plan DX, stage DX-P1), between Layout and Claude terminal:
  two joined cells, Hide then Show (radios named `controls`), a refusal line `#set-ctl-err` and a
  help line `#set-ctl-help`, built as the Claude terminal's part. `SET_GROUPS` has
  `controls: "page.controls"`, `SET_NAMES` "Rig controls"; `settingsOf` reads `svc.page.controls`
  (anything but `"show"`, no key included, reads as Hide, since Dec 12); a click goes through `sendSetting` like
  the other groups, so the clicked cell is busy while the choice is on its way and the cells show
  what a message carries. Help with Show in force: "The stick and throttle controls for the mode
  are listed on Travel, Mining, Salvage, Combat and Cargo."; with Hide: "Not listed on the views;
  their other blocks get the room. The rig reference still has every control."
- **At 1920 x 1080 the pop-up now scrolls inside itself** by 22 px (content 1,068 px in a 1,046 px
  box, the terminal's longest help line shown), with the connection and with the "No connection"
  notice; at 1080 x 1920 everything is in sight (1,226 px). The spacing was left as it was (a new
  spacing is a Designer's).
- **`settingsOf`** needs `service.terminal` as a boolean (else the message is not used, as for a bad
  theme) and reads `service.mode`; `setGoing` holds the choice on its way, from the click until its
  control is free, for the help line and for `fillSettings`, which counts a group as on its way from
  the click (before, only from the answer: a message in between enabled its cells, checked the old
  value and put the focus on it; review T125 F1).
- **The help line** (`writeSetTerm`, from `writeSetHelp`, from `sendSetting` and from `termPhase`
  while the pop-up is open): "No terminal in a replay."; while a change is on its way, and while the
  page waits to reload for one, "Turning the terminal on." (the mockup's busy line) or "... off." (the
  same line mirrored: the design gives no wording for it), each followed by "Every open dashboard
  page reloads when the service has it."; off: the off wording; on: the window's wording when the page
  was served on and its stream let its panel in (`status` or `taken`), else the tab's: while loading,
  broken or locked out (review T125 F2; a tab whose files failed kept the window's words for good).
- **The reload rule** (`termReload`, from `render()` right after the service's id): in live mode, a
  message whose `service.terminal` is a boolean other than the served one (`TERM_ON`, read once at the
  load, never `dataset.terminal` again: tests set that by script for layout) closes both streams and
  reloads; a page younger than `TERM_RELOAD_MS` (3 s, `performance.now()`, from the navigation's start)
  waits until it is that old and looks at the newest message. No storage.
- **The ticket** is posted to `enter` in live mode whenever one was taken, the terminal on or off,
  before `connect()`; the rest of 4b-D's start stays under `TERM_ON`.
- **Room:** the short window's block moved from 800 to 1200 px high, so at 1920 x 1080 the parts sit
  closer (16 px, was 24) and the pop-up with the "No connection" notice is in sight without a scroll.

**Tests:** `test_page_static.TerminalSwitch` (7: the markup, the 1200 px block and no other new rule,
no color or token name in the new code and text set as text, both "on" wordings warn and name
`/resume`, the group, the ticket's order, the reload rule's place and its age rule) and `TheFrame`'s
800 changed to 1200 on purpose; in `test_page_terminal.py`, `TerminalOff.test_1` changed on purpose
(the design's test 16: one request under `/api/terminal/`, `enter`, 200, the address without its
fragment before it) and `SwitchReload` (15, three tests: a page served off told on reloads once; a
page told its served value for 10 s never reloads; a page served stale at every load, its document
rewritten with the Fetch domain, reloads every 3 s or more), `SwitchInThePopUp` (17 to 20: On then
Off with real pointer events in the window, the stand-in up, then gone within 6 s; an arrow key held
with the Fetch domain is one post and a second key sends nothing; the four help lines; fourteen Tabs
(the Rig controls group one more stop) and one stop each way) and `SwitchRoom` (21: the floor at three
sizes with and without the notice, 16 px parts at 1080 and 24 px above 1200, the box inside the window
at 1920 x 1080 with the notice (it scrolls by 22 px since stage DX-P1)). In
`test_terminal_switch.py`, S4-A's review leftover: off clears the kept output (mutant X3).

**Captures** (54: off, on, tab, busy, busy off, refused, saved, replay, no connection; both looks;
1920 x 1080, 1080 x 1920, 1920 x 950; with sheets beside the mockup's) are in the git-ignored
`dashboard/data/design/settings/s4/real/` (`index.html`), made by `.claude/scbot/notes/T107/capture.py`.
At 1920 x 950 with the notice the pop-up scrolls by a few pixels, as the design measured; a replay
shows On checked (its `--terminal`), where the mockup showed Off.

**`test_page_terminal`'s `wait_screen` and `screen()` read `LINES`** since S4-B (T114's finding): the
screen's rows, a row xterm.js marks `isWrapped` (the page's `window.scdash.term().wraps`, one boolean
per row on the screen) running on from the row above, so a word the soft wrap split is found whole and
a line that ends at the last column stays its own (review T125 F4; a first version joined every full
row). `TerminalOn.test_2` depends on the flags: a first scene measures the columns both ways
up and where `"mode": "raw"` falls in the stand-in's first line, and the scene checked gets one more
environment variable whose name (`wrap_pad`) makes the wrap split that text both ways up; with the
flags always false the test fails every time. The stand-in's first line names every environment variable, so a name the service adds
(T110's two) or the test run carries moved the wrap through `"mode": "raw"`; with one more name of 72
or of 106 characters the old wait failed at 1920 x 1080 or at 1080 x 1920, and `LINES` passes both.

**Review T125's fix round** added, each seen to fail with its fix taken out: a message during test 18's
hold (F1); a tab whose terminal files fail (F2); the held reload deciding by the newest message, On
then Off inside 3 s loading one document (A2, with `EDIT`); the help line after a refusal (A4) and
with the stream held, then let in, the pop-up open (A10); and in `test_terminal_service` test 14,
T110's two names reaching the program (F5).

**A plain tab in the same browser holds the window's key** once the window has taken it (the key is
a cookie of the origin, test_11): a test that needs a locked-out tab opens it before the window, or
on another instance.

## Measured (stage 1, game not running, 2026-11-27)

- All 409 files in `logbackups` plus `Game.log` parsed with no exception; the 404 files under
  10 MB (669 MB) took 3.4 s together.
- The largest log (377 MB, an error flood from March 2026): 1.04 s (about 360 MB/s), peak private
  memory 21.5 MB against 16.5 MB before reading. The same peak for every large file from 10 MB to
  377 MB: memory does not grow with the log.
- Importing the package costs about 4.8 MB; loading `locations.json` (3,415 codes then) about
  2.4 MB more. Bare Python was 8.6 MB.
- Random-piece reading equals one pass on all 69 logs of 2026-11 (pieces from 1 to 200,000
  bytes).
- The name scrubber, by the stage 3 fix rounds' builders (2026-11-28, game running, PC loaded by
  other agents): after a forgetting pass, scrubbing a 2,048-character text of hyphen parts costs
  at most about 4 ms with crafted names of 49 part counts, and 0.12 s at 65,536 characters
  (1.6 s for 2,000 characters before the fixes); `timeline` of a log of 20,000 names takes as
  long as the service's read of it (about 1.2 s, 3.8 s before in the same conditions).

## What the logs showed that the plan did not say

Counts are from the 69 logs of 2026-11 (2026-11-05 to Game.log of 2026-11-27), marked [seen];
my own readings are marked as such. Those logs, and every log from before the evening of 2026-11-27,
were lost with the Windows reinstall of that day [seen]: the counts drawn from them stand as a record
and cannot be checked again, and a new line shape can only be learned from a session played since,
from the game's own files, or second-hand from other tools' parsers.

- **Notice counts read off the log are physical lines.** Each notice is logged up to three times, so
  "272 Contract Accepted" is 39 notices; Contract Complete 13, New Objective 85, Objective Complete
  33, refinery notices 8 single and 1 plural.
- **`Spawned!` also marks the main menu**, at every launch and after every return to the menu. The
  game world is the `Spawned!` after `<Join PU>` (or `ConnectCmd`, for Arena Commander); one while
  already in the world is a respawn, and all 44 of those followed a downing or a death.
- **`SetVehicleSpawningInformations` is split over two lines** too (78 of 80): the second line
  is the hangar size, the first ends with the owner's handle. The continuation rule covers it.
- **A continuation piece is not always the very next line:** once in 2,086 notices a
  `<Vehicle Destroyed>` line sat between the two pieces, and 12 of 191 pieces are 1 ms later.
- **Plotting a route logs route lines too.** "Player Requested Fuel to Quantum Target" (plotting
  only) is followed by `<Calculate Route>` lines, so a route line is never a jump: only "Player
  Selected Quantum Target" is, and route lines fill in the jump they name.
- **A carrier logs its passenger ship's selection.** At 8:11:25 PM on 2026-11-20 the M80 and
  the Liberator carrying it logged the same target in the same millisecond, with route lines for
  both. The state folds them into one jump that belongs to the ship whose channel the user
  joined: the class that fits its name best (`RefData.ship_fit`, the class's own name in
  `ships.json` first, the words after it).
- **The ship boarded after a retrieval is not always the one retrieved** (T145, 2026-12-01). A
  retrieval line has the vehicle's id and no class, and a ship channel notice has the name and no
  id, so `State._on_channel_joined` gave the channel's name to the last retrieval. In 4 logs of
  2026-11-29 to 12-01 [seen] the user retrieved the Liberator, then boarded the Pisces (already out
  and known by its id) to fly it in: the Liberator took the Pisces's name, so its seat exits, its
  self-destruct ("Your Anvil C8R Pisces Rescue was self-destructed", 2026-11-29 6:46 AM), the
  summary's ships and `ship_left` named the Pisces. Now a ship already known by the channel's name
  (not stowed or destroyed; the newest of them) is the one boarded; one whose class no line has
  given yet counts only within 10 minutes of its retrieval, as long as the retrieval guess holds
  (its name may be that guess: review T159, N1). A name a later line's class
  shows to be another ship's is dropped from the vehicle (`_vehicle`, `_ship_word`) and from the
  ship record tied to it (`_ship_seen`), by `_other_ships_name`: only on evidence, because
  `words.fit` rejects the right names of many player ships (review T155: about 80 of about 240 in
  `ships.json`, the Super Hornet Mk II, 890 Jump, Nomad, Constellation Mk IV...; T442: the game's
  own name of 920 of 1,099 classes, the Drake Golem Teach's Special among them). A name fits its
  class as the class's own name in `ships.json`, else by its words: one rule,
  `RefData.ship_fit`, which every place the state asks goes through (`_name_fits`, `_fit`), as do
  `rules.same_ship` and `views._seat_ship_name` (plan T442, `DECISIONS.md` VW-32); it is another
  ship's when it fits the class of another vehicle seen in the session or is a fleet ship's name of
  another class. A ship record no channel named is named by the reference's name for its class
  (`State._class_word`: the fleet's, else the game table's, else the class's words), and so are
  the feed's lines and `ship_left.name` for it ("Anvil C8R Pisces Rescue", once "Anvil C8R
  Pisces"; VW-34); a vehicle never carries such a name. The channel-left notice is the record's
  when the names are equal or the same by `names.norm` and not empty (VW-35), so a record named
  from the table ("RSI Aurora Mk I  LX", two spaces) still matches the channel's spelling. Over the 34 logs on this PC (2026-11-27 to 12-01) the id given at a join now
  matches the next seat exit whose class fits it 40 times of 40 (before: 21 right, 4 wrong, 23 with
  no id; 8 now), by review T155's rule. Not seen: a ship lost with no line in the log and claimed
  under a new id; it is boarded by its old id until a line with its class comes from the new one,
  a ship the user retrieved, and the record and its name then move to it. Not handled (review
  T159, N2): a second ship of one model, not retrieved this session and boarded more than 10
  minutes after the first, is tied to the first, so its lines read by its class's name and its
  "Left the ..." line is lost (`main` named it). Tests:
  `test_state.CarriedShipTest` (`samples/carried_ship.log`), `test_state_rules.ShipTest`,
  `test_timeline.CarriedShipTimelineTest`, and for the one name rule `test_fleet.VariantTest` and
  `test_fleet.ShipFitTest`.
- **Downed is not dead.** Of 36 "Incapacitated" notices, 26 were followed by a respawn, 8 by
  normal activity with no respawn, 1 by a quit and 1 by a disconnect. The emergency-services
  notice preceded a respawn 23 times of 23. One item-recovery burst was not the user's (no
  respawn, a jump 2 minutes later). The state closes an incident as a death on respawn, as a
  recovery on activity.
- **"Medical Bed: ... restored" repeats every 120 s** once a bed has been used (34 gaps). After
  a downing it came 7 times; 6 of those had no respawn after it, and once a respawn came 9 s
  later anyway. My reading: the bed ends the downing, but the incident stays open, so a respawn
  soon after is still a death.
- **The place is the landing id.** `Update Inventory Location ... Landing [a] -> [b]`: `b` is the
  place the user is landed at, 0 in flight; walking between New Babbage's city and a
  sub-location changes only the `Location` part. `RequestLocationInventory` names the place and
  also fires when the storage screen opens. Before a respawn, the respawn place is logged a few
  ms before `Spawned!`. Of 44 respawns, 4 logged no place within a minute (my guess: a respawn in
  a ship's medical bed in space) and 2 came less than a minute before the log ended.
- **The storage "Item Count" follows the screen's filter**: 156, 34, 42, 156 within 70 s with
  nothing moved. It is not the stock.
- **`<SystemQuit>` reasons:** "Quit via console command" and "User closed the application" (12
  logs). 68 of 69 logs have one; the other is a 243-line launch that died at once.
- **A disconnect cause seen once:** 41058 "Player Query failed".
- **Quantum codes** come in more families than two: `NewBabbage_LOC`, `NavPoint_Dynamic_<n>`
  and `MISSION_QT_Quantum_Beacon_LongRange_<n>` (made per mission, never "unmapped"),
  `ObjectContainer_RestStop`, and `rs_ext_...` (gateways and stations). 4 of 83 arrival lines
  named a ship other than the one that chose the target.
- **`UnattendedVehicleMarker_<id>` is a parked ship's marker** (T215): the game offers it as a
  quantum target for a ship left parked. Of the 41 logs on this PC on 2026-12-03, 25 hold a marker
  (23 markers): as a quantum target in 5 of them (3 markers), and in the other 20 only in
  `CEntity::OnOwnerRemoved` lines, which scdash does not read (review T224). Its id is one above the
  ship's entity id: of 38 log-and-marker pairs, 37 name a ship of the user's fleet at exactly that
  id in the same log, one names no vehicle there, and none names one at another id within three
  **[seen]**. Shown as "your parked <ship>" or "your parked ship", with a capital where it stands
  alone (`views.alone`), never the id (`names.marker_vehicle`, `State.place_word`).
- **Since 5.0 a destination can be a bare entity id** (`route to destination 990520733884`, Dec 18 **[seen]**), in
  Stanton, Pyro and Nyx: 84 selections of 64 numbers from Dec 18 to 23 **[seen]**. Shown by the name learned for the number (T1109,
  below), else as "an unnamed place" (`names.UNNAMED`), never the number.
- **A refinery kiosk's refusal is logged; its acceptance is not** (T215, 2026-12-03 at MIC-L1):
  `[Error] <CEntityComponentMiningShopUIProvider::RmToken_RefineryTransactionResponse> Commodity
  Refinery Response Error - playerId[..] result[InvalidQuantityError] type[Selling]`, 0.46 s after
  the second of two `OnRefineryRequest` lines; the first request went through and logged no answer
  **[seen]**. It names no shop, so it is tied to the newest request, and only while that has no
  answer yet.
- **`PlayerPilot: 1` on a `<FatalCollision>` line** makes it the user's crash: all 4 of 2026-11
  were the user's own ship. Whether the game ever logs it for someone else's ship with a player
  at the controls is unverified.
- **The game writes U+FFFD itself** in some text ("Jurisdiction:�Hurston Dynamics"); strict
  decoding never failed.
- **A self-destruct's "killer" can be another player's name** (the user's own Pisces, 2026-11-23).
- **Player names appear in at least 28 contexts** (`tests/sanitize.py` `NAME_CONTEXTS`), for
  example `<Actor Position Divergence> [<name>]` and `User: <name>, Client: <name>`.
- **The preflight check fails on 12 logs in `logbackups`**, each with the AB6 missing from the list:
  2026-02-02, 02-04, 03-08, 03-15 (twice), 04-03, 06-24, 06-25 (twice), 08-22, 08-23, 11-24. In
  February to April the keyboard did not enumerate at all, so the MTQ became joystick 1.
- **`LOC_RR_*` quantum codes are the station's marker.** A mining run to "ARC-L4" arrives at the
  marker named for the station; the field is thousands of km further.

**Each number is a place of the star map (T1080).** Both numbers of `Update Inventory Location` are the CRC-32C of the place's star-map record id [seen: every number of 121 logs but Nyx I's ground; 2,134 records, no two on one number]. The generator puts it in `locations.json` as `log_id` (`log_numbers`, `put_log_numbers`: 1,522 places), on the star map's own code and its lower-case twin, never on a `LOC_` entity name. `names.place_at(number)` names the kinds a user is AT (`AT_KINDS`), never a planet, a field or a system. So the state names a place by that line alone: at sign-in up to 30 s before `RequestLocationInventory`, and where that line came minutes later or never (Levski, Dec 19: 6 min 26 s). A code the log itself gave for the id stands before the table's; a number the table does not know names nothing.
The landing id comes on ENTERING the place's zone, in flight, 1 to 4 min before the seat is left [seen]: `docked` means "in its landing zone". A rule that needs the user on the ground asks for a seat left since (`ship_left`), as Refinery does.
`Landing [0]` with such a place as the Location (`_inside_changed`): an asteroid base, Security Post Kareah, an outpost with no landing: at it, not docked. Its zone is small: leaving it brings back the quantum arrival beside it (`location["by"]`), and a place the quantum drive ended at does not end with its zone.
A "Quantum Drive Arrived" line can be false (Dec 19, 6:16:25 AM: after 1 s of travel, by the recording); the number line after it stands.
**A quantum target given as a number (5.0).** `state.entities` learns number -> name for this session from the three line forms that print both: `Planet '<name>' (entity N)`, `Harvestable Slot Host [<name>][N]`, `zone host id = N name = <name>` (events `planet_seen`, `site_loaded`, `town_zone`, `entity_named`); only names in the table, and a number with two names names neither. Every numeric target of 5.0's logs was named by one of them [seen]. The name may come after the target or the arrival: both, the place and their feed lines then change (`_named_late`). `destination (Levski)[N]` is a lift's stop: never learned.
**What a number's place is, and that it is kept (T1109).** Those pairs name planets and the sites of a planet's ground, not a station, a gateway or an outpost (they name 22 of the 64 numbers of Dec 18 to 23) [seen]. Each shard has its own number for a place, the same one again days later (W9IG05 on `_060` on Dec 22 and 23, another on `_190`) [seen]. So `names.KeptPlaces` (number -> the table's code, the stream's name, when) holds what was told, and `data/places.json` keeps it from session to session: at most 4,000 numbers, the newest, written by `service._save_places` at most every 30 s (what the file holds is taken in first; never over an unread file). The newer word wins, by the time it was told. `State._numbered` has the order: the log's own pair of this session, what was told in it, what earlier sessions kept. Who tells:
- *The log's pairs* (`_learn_entity`).
- *A sure arrival* (`_place_told`): the first place entered within 60 s of the arrival line, or the one the user stands in at it, never the place the route started from, nor one after a downing. A jump to a gateway mostly logs no arrival line [seen, 9 of 11]: then the first place entered since the target was set counts when it is a gateway and the route started at a known place that is none.
- *The stream* (`stream_destination`, from `service._places_turn` once a turn, never while the log is being caught up): `texts.destination` while the drive aligns or travels, for the jump open in the log. A name that stood already when the target was set is the last target's and waits until it goes or changes. The "To ..." line and Travel's heading show it at once (`jump_word`); it is the number's, in the feed and the file, after 2 s.
- *A route with a stop first* (`<Calculate Route!> ... New final index 1`, or `<Found Obstruction while Routing - Routing Around>`: event `route_stops`): every jump to a site on Nyx I goes to the planet first, in two spells of TRAVELING [seen, the recordings]. The name on the way may be the stop's, so it is only shown there; the number takes the name that stood in the last 10 s before the arrival line with 5 s or less left.
`python dashboard/scdash.py places` reads every session log once and writes the same file (it may run beside the service): 153 logs on Dec 23, 6 s, 51 of the 64 numbers named, 1,351 numbers in all [seen]. `replay` takes a copy of the file. Tests: `test_known_places.py`.

### Line shapes not yet seen in the user's logs

`scdash/events.py` reads these, but each rests on the game's text or another tool's parser, not on a
log of the user's (as of 2026-11-27; a later session may have shown one: check `NOTICE_KINDS` and
the samples before relying on it).

- **Contracts:** `Contract Failed:`, `Contract Withdrawn:` (two spaces after the colon),
  `Objective Failed:` and `Objective Withdrawn:` are the game's own notice texts [game]; other tools
  parse them [ref: CSR, QuantumWake, sc-log-tracker]. `<EndMission>` with `CompletionType[Fail]` or
  `[Deactivate]` [ref: QuantumWake, star-citizen-live]; the second end signal `<MissionEnded> ...
  mission_state MISSION_STATE_...` and `<ObjectiveUpserted>` [ref: QuantumWake]. Each new notice
  kind must be an entry of `NOTICE_KINDS`: the catch-all would take a long one for a tutorial tip.
- **The marker's names:** `generator name [X]` is a `ContractGenerator` record's short name [game];
  twelve are a giver's catch-all with mixed kinds, so the kind comes from the `contract [...]` name,
  whose trailing `_<digits>` is a sub-contract index [seen once; game].
- **Hauling:** a drop-off reads `New Objective: Deliver 0/<N> SCU of <commodity> to <place>:`
  [game], logged on only about half the hauls, and a haul's pickup has no notice at all [ref:
  QuantumWake]; a courier's pickup and drop-off both have one [seen]. `"Awarded <n> aUEC: "` is
  logged for legacy contracts only [game; ref: QuantumWake].
- **Law:** `CrimeStat Rating Increased:`, `Crime Committed:` (the victim on a second line),
  `<name> committed <crime> against you:`, `Fined <n> UEC:`, `Vehicle Impounded:`, `Monitored Space
  Down:` / `Restored:` [game; ref: sc-log-tracker, CSR].
- **Ship combat:** a kill is a `<Vehicle Destroyed>` line whose killer id is the user's player id
  and whose owner is not [seen in samples; ref]; level 1 is crippled, 2 destroyed [seen].
- **On foot:** a death's item burst starts with the body (`body_01_noMagicPocket_<id>`), and whose
  body is read from the id the user's last `<AttachmentReceived> ... Port[Body_ItemPort]` gave
  [seen 2026-12-02]; a burst for another character can also start with a body [seen 2026-12-02].
- **Not in the log at all** [ref: QuantumWake, CSR, sc-log-tracker]: salvage amounts, cargo aboard,
  damage, missile warnings and nearby hostiles, kills on foot since 4.3, kill counts inside a
  contract, the pay of a generator contract, reputation, and which contract is tracked. The
  dashboard shows a gap for each (DECISIONS VW-5).

## Making test samples

Samples are real lines with every personal value and every id replaced. Use
`tests/sanitize.py` (learns names from every context in `NAME_CONTEXTS` and ids from the whole
log, replaces them consistently, refuses to print if a learned value is left), then **read every
line yourself** before committing: a new kind of line can carry a new kind of value, and a new
context goes into `NAME_CONTEXTS`, which the privacy test uses too. Keep samples small. After a
game patch, regenerate the samples from fresh logs and run the suite: markers do vanish or change
between patches.
