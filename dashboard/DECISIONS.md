# Dashboard decisions

What was decided while the side-screen dashboard was planned and built, why, when and by whom: one
entry per decision, grouped by area, each ending with where the rest is (its `*Source:*`). How the
code works today is in [`AGENTS.md`][claude], what the page is sent in [`STATE.md`][state], and the
human-facing page is [`README.md`][readme].

The plans the dashboard was built from (`BUILD-HISTORY.md`, `UPDATES.md`, `SURVEY.md`) and the
designs and captures of its features (`design/`) left the tree on 2026-12-11. They are in the
repo's history at the tag `dashboard-build-plans`: `git show
dashboard-build-plans:dashboard/UPDATES.md` prints one.

A `*Source:*` that names `BUILD-HISTORY §n`, `UPDATES §n`, `SURVEY` or a file under `design/` names
a place in those removed files, readable at that tag: BUILD-HISTORY is the first build's plan and
running record of its sessions from Nov 26, 2026 (`PLAN.md` until Dec 2), UPDATES the plan for the
dashboard in every activity, SURVEY what each activity leaves in the log, and each file under
`design/` (a path relative to `dashboard/`) a feature's design. This file and its entries are kept
current; those files are not (BP-15).

A Claude doc (it links to `AGENTS.md`): a `README.md` may name it but not link to it (the root
`AGENTS.md`, "Docs convention").

**Who decided**, in each entry:

- **The user**: their decision. Unless the entry says otherwise, Claude asked them with a
  recommendation first, and the entry says whether they took it.
- **Claude's design**: made by the lead session or a crew member (an Architect's design, a
  builder's choice). **Claude's default**: one of BUILD-HISTORY §15's first table, used unless the user
  said otherwise. "It stood" means it was never put to the user as a question.
- **A review**: a reviewer's finding changed the design (`T0nn` names the review in the crew's
  queue).
- **Unclear**: the sources do not settle who decided; the entry says so.

**Replaced** marks a reversal: what was chosen first, and what took its place. **Turned down**:
considered and not chosen (Claude's recommendation included); it was put to the user when the
entry's Who is the user. Times are local, dates
month first. "Q1" or "F5" is a question or finding number of the design or review named beside it.

## Contents

1. [Scope and platform](#1-scope-and-platform): SP-1 to SP-6
2. [The service and its safety](#2-the-service-and-its-safety): SV-1 to SV-13
3. [Data and privacy](#3-data-and-privacy): DP-1 to DP-13
4. [Views and what they show](#4-views-and-what-they-show): VW-1 to VW-68
5. [The page and its look](#5-the-page-and-its-look): PG-1 to PG-44
6. [Settings: color, light look, layout](#6-settings-color-light-look-layout): ST-1 to ST-13 (ST-14 to ST-23 open §7)
7. [The window, the side monitor and autostart](#7-the-window-the-side-monitor-and-autostart): WN-1 to WN-11
8. [The rig reference](#8-the-rig-reference): RG-1 to RG-9
9. [The game's actions list](#9-the-games-actions-list): AC-1 to AC-7
10. [Telemetry](#10-telemetry): TM-1 to TM-30
11. [The Claude terminal](#11-the-claude-terminal): TL-1 to TL-14
12. [Tests and the build process](#12-tests-and-the-build-process): BP-1 to BP-16
13. [Standing by default, not yet put to the user](#13-standing-by-default-not-yet-put-to-the-user): none open since Dec 2 (OP-1 to OP-5 answered, each in its group)
14. [Link targets](#link-targets)

## 1. Scope and platform

**SP-1. Build our own, reusing CSR's code.** Code is copied from one project only, CSR (MIT): its
log state, the joining of a notice's lines, several line patterns, and the first 450 lines of its
telemetry reader, credited in `THIRD_PARTY_NOTICES`. Other tools give ideas only; nothing is copied
from a project without a license. *Why:* of about 90 projects surveyed and nine read at source, none
shows the user's own plan, runs timers, checks this rig's joysticks, switches views by itself and
stays light. The survey, with an adversarial review of the plan, was the user's ask before building,
so as not to reinvent the wheel; they put CommandGlass last. *Who:* the user, Nov 27, on Claude's
recommendation. *Turned down:* QuantumWake, the nearest (.NET 10, a pushed plan needs a reload, 150
to 350 MB). *Source:* BUILD-HISTORY §15, §3, §5; memory `sc-dashboard-project`.

**SP-2. A web page in Edge's app window.** *Why:* the user first asked for "an html thing in a
browser"; measured, about 108 MB in 11 processes, against 12 MB for the same content in a Python
`tkinter` window. *Who:* the user, Nov 27. *Turned down:* the `tkinter` window. *Source:* BUILD-HISTORY
§15, §9.

**SP-3. No precompiled community binaries.** A community tool must be open source and built or run
from source here, or we build our own; now a standing rule of the project (`SCBOT.md`). *Who:* the
user, Nov 27. The one case decided under it is xterm.js (TL-3). *Source:* BUILD-HISTORY §15; memory
`build-from-source-no-binaries`.

**SP-4. Python's standard library only, Windows calls in one module.** Nothing to install, nothing
extra in memory; every Windows-only call sits in `winutil.py` with a fallback, so the parser,
`timeline` and the tests run on a Mac too. Exceptions, each decided on its own: xterm.js in the page
(TL-3) and the zstd decoder of the actions builder's child process (AC-2). *Who:* Claude's design;
it stood. *Source:* BUILD-HISTORY §5.

**SP-5. A per-user background process, not a Windows service.** `pythonw` under the user's account,
started at sign-in by a scheduled task (SV-2). *Why:* a Windows service needs administrator rights
and runs where it cannot show a window or see the user's settings. *Who:* Claude's design, from the
user's "make sure its a service"; it stood. *Source:* BUILD-HISTORY §6, §14 item 1.

**SP-6. What it never does, and what waits to be asked for.** Never: touch the game's memory, draw
over it, send it input, read the screen, serve beyond this PC, report usage, or offer a general
shell. Only if asked: view hotkeys (not in the first version: Claude's default; it stood), switching
views from the stick base's two unbound levers, a USB drop watch, contract history (asked for on
Dec 5: the Contracts screen's last-7-days line, VW-16). *Who:* Claude's
design, from the user's "safe to run". *Source:* BUILD-HISTORY §17, §4, §15.

## 2. The service and its safety

**SV-1. One instance.** A named mutex is the lock, the socket refuses address reuse, `run` first
checks whether anything answers on the port, and nothing on the port counts as the service unless
the mutex is held. *Why:* on Windows a second process can bind the same port, and a copy of the
health answer was once sent the token (seen in review, Nov 27). *Who:* Claude's design, hardened by
the reviews of Nov 27. *Source:* BUILD-HISTORY §6.

**SV-2. Started at sign-in by a logon task.** Named for the user's own account (the only form a
non-admin may register), in the desktop session, no time limit, no battery rules, a second copy
ignored, repeated every five minutes as a backstop; a Startup shortcut if the scheduler refuses,
never elevation. No `Priority` in its definition (the scheduler's default): a builder's choice, kept by
the user, Dec 2 (OP-4); a `<Priority>6</Priority>` is the change to try if the window is seen to
redraw slowly after the game, and it is the user's decision. *Who:* "start at logon" was Claude's
default and stood (the user turned down "no autostart" in WN-7); the task's form is Claude's design
from Microsoft's documentation; who registers it was the user's call (WN-7); no priority, kept by the
user, Dec 2, about 4:32 PM (the recommendation). *Source:* BUILD-HISTORY §6, §15,
"Questions waiting"; [`AGENTS.md`][claude], "Stage 4: the logon task".

**SV-3. `start` goes through the task, and a `stop` stays stopped.** `stop` leaves a marker that a
background start obeys; `start` removes it. *Why:* the repetition would undo a `stop`, and a copy the
scheduler did not start would make it launch one every five minutes. *Who:* a review of the plan, Nov
27. *Source:* BUILD-HISTORY §6.

**SV-4. Port 47826.** Free and outside reserved ranges when checked on Nov 27. *Who:* Claude's
default; it stood. *Source:* BUILD-HISTORY §15.

**SV-5. It idles cheaply and yields to the game.** With no game it looks for the game every 10 s
through one process-table call that opens no process, never `tasklist`, PowerShell or WMI; below
normal priority; only new bytes read, in pieces of at most 1 MB. *Why:* the user's "performant as
much as possible". *Who:* Claude's design. *Source:* BUILD-HISTORY §6, §9.

**SV-6. Read-only toward the game.** No game file is written, moved or locked; no handle is opened to
the game's process (the one handle the service opens to another program is a wait on the RSI
Launcher's processes, TL-13: `SYNCHRONIZE` and nothing else, so it reads and changes nothing; it is
never kept to the game's process, and can be opened to it only when a launcher process's id goes to
the game in the few milliseconds between a look and the open, that handle then closed after the one
snapshot that follows); `Game.log` is opened with full sharing and closed on every poll, and its first
line is compared each time. The frame capture tracks the game through PresentMon's service and opens
no handle of its own (T624: the game's exit is read from the process table, `framecap.ProcessWatch`,
and the refresh rate only from the log the service has seen begin for this run; `Game.log` and
`attributes.xml` read through `winutil.open_shared`, T626). PresentMon's own service, which runs as
the system, holds one `PROCESS_QUERY_LIMITED_INFORMATION` handle to each process it tracks while it
tracks it, and none after: seen by review T625 (the count rose by one per tracked process and fell to 0
at the close), that it points at the tracked process inferred. Every PresentMon capture works so, the
capture app and the console too. *Who:* the user, Dec 11, about 1:50 PM: "Accept it" (the
recommendation). *Why:* the game
empties the log in place at each launch, and the
publisher's anti-cheat notices are aimed at programs that change game files. Proved across real
launches on Nov 27. *Who:* Claude's design. *Source:* BUILD-HISTORY §8.

**SV-7. Local only, every request checked.** It binds 127.0.0.1, connects nowhere and serves a fixed
list of files; every request, reads included, needs this server's `Host`; changing ones also need the
token in a header, which only the served HTML holds. *Why:* without the check on reads, a web page
pointing its own name at 127.0.0.1 could read the user's handle and place. *Who:* Claude's design,
widened by the review of Nov 27. *Source:* BUILD-HISTORY §8.

**SV-8. A connection takes a worker only with a complete head.** One thread reads every new
connection's head within fixed limits before it gets one of 16 workers. *Why:* a foreign page's
preconnect hints held all 16. *Who:* the review of Nov 27. *Source:* BUILD-HISTORY §8.

**SV-9. Its own files: small, atomic, never through a link.** Only `data/` is written, each file
through a temporary file and a rename, never through a junction or link. An instance nothing can
talk to exits (no `run.json` after 20 s, or its server thread gone), so the next start brings one
that works. *Why:* a planted junction made the service write outside its folder. *Who:* Claude's
design, with the link rule and the two exits from the reviews of Nov 27. *Source:* BUILD-HISTORY §7,
§8.

**SV-10. The same inputs give the same state.** The state is a pure function of the log so far, the
plan, what the user set on the page and the clock; events are identified by session and byte offset;
alerts expire and timers clear by the event's own time. *Why:* a restart reads the log again and must
not raise old alerts or let an old notice clear a newer timer. *Who:* Claude's design for the user's
"idempotent"; the event-time rules from the review of Nov 27. *Source:* BUILD-HISTORY §7.

**SV-11. It ends no process it did not start.** It never signals or ends another program, and closes
only a window it opened itself, or, at the RSI Launcher's exit, the dashboard's own window found by its
profile folder, whoever opened it (TL-13; a close is the `WM_CLOSE` request Alt+F4 makes, never an
end). One exception, stage LW's: after a quit from the game's menu it also asks the RSI Launcher's
main window to close, the same way, once per quit, with `window.close_launcher_after_quit` (TM-24). A third message closes nothing: it shows the dashboard's
own window again when it was minimized during the game (WN-11). The actions list's child ends itself at its own time limit. *Why:* a
test can then check the rule bluntly. *Who:* Claude's design; the child's own limit is review T018's
decision, which the actions list's design recorded as not yet seen by the lead. *Source:* BUILD-HISTORY §8;
`design/actions/ACTIONS.md` §13.

**SV-12. A stuck main loop shows as no connection.** After about 30 s without a turn of the main
loop, the page's streams end and its banner goes up. On its side the page counts the service as gone
when its stream carries neither a state nor a keepalive for two keepalive intervals and 3 s (33 s at
the default, `QUIET_INTERVALS` and `QUIET_EXTRA_MS` in `web/app.js`): a builder's choice, kept by the
user, Dec 2 (OP-4). *Why:* keepalives from each page's own thread made a hung loop look alive. *Who:*
a follow-up of the page review (Nov 28), built by T141 (Dec 1); its cost, 0.16 % of a core at idle
against 0.08 %, accepted; the page's 33 s, a builder's choice kept by the user, Dec 2, about 4:32 PM
(the recommendation). *Source:* BUILD-HISTORY "Left open", "Questions waiting".

**SV-13. The service's memory line is 45 MB (Dec 6).** Of private working set, as `/api/status`
reports it 10 s after a start, in place of the first build's 30 MB, which the service had passed
before the brief table (32.3 MB). The brief table is read at the start, for the contract catalog,
and kept; a service change that reads a new table or builds a catalog measures before and after.
*Who:* Claude's design (ruling U40); the user set no figure, only "performant as much as possible".
*Turned down:* reading the brief table at the first lookup (the catalog needs it at the start).
*Source:* UPDATES §11 M19, §5.3.10; STATE.md, "The brief table's lookups".

## 3. Data and privacy

**DP-1. In the repo, play data out of git.** Code, docs and generic game data in `dashboard/`; the
user's play data in the git-ignored `dashboard/data/`, because the repo is public. *Who:* the user
asked for a subfolder "that way we keep everything in git"; keeping play data out was agreed with
them. *Source:* BUILD-HISTORY §2, §8.

**DP-2. Nothing personal in a tracked file.** No handle, Windows user name, PC name, account or
player id, session id or server address; test samples carry invented values. A privacy test scans
`dashboard/`, and a local scan before each push stops on any hit. *Who:* the rule, the user's
standing one (`SCBOT.md`, How I work); the test and the pre-push scan, Claude's design. *Source:*
BUILD-HISTORY §8, "How the build is run".

**DP-3. Other players' names stay in the live log.** Everywhere else another player reads "another
player" and the user's handle "you"; a notice that can name a player and has an unknown shape is
withheld. `timeline` still prints shard names: a builder's choice in the stage 3 fix round, kept by
the user, Dec 2 (one of OP-4's builders' choices). *Who:* Claude's design, tightened over five review
rounds; the shard names, kept by the user, Dec 2, about 4:32 PM (the recommendation). *Source:*
BUILD-HISTORY "What exists", "Left open".

**DP-4. Generic game data is committed and read from the game.** `reference/` is generated from the
installed game's files by `build_reference.py`; typed data goes only in a `.hand.json`, and the
generator refuses to overwrite an output edited by hand. *Who:* committing it, Claude's default (it
stood); the split, Claude's design. *Source:* BUILD-HISTORY §10, §15.

**DP-5. UEX's refinery yields stay in git**, each row with its date and source. *Who:* the user, Nov
27 ("leave the uex data in git its fine"). *Turned down:* moving them out, Claude's lean, because
UEX's terms do not say its data may be republished. *Source:* BUILD-HISTORY §15.

**DP-6. Prices stay local; nothing from SCMDB in git.** Prices are built into the git-ignored
`data/reference/`, since they age by the day; SCMDB's rows are not committed, its license text being
contradictory, so contract kinds come from the game's files. *Who:* Claude's decisions, Nov 27; they
stood. **Widened** (Dec 5, the user) for one use: SCMDB's pay estimate, fetched to the PC, kept out
of git and shown worded "est." (DP-11). *Source:* BUILD-HISTORY "Reference data"; memory
`sc-dashboard-project`.

**DP-7. The plan file is written whole, and never by the dashboard.** The dashboard only reads
`data/plan.json`, keeping the last good copy. First Claude wrote it in the routine that updates the
game plan page (Claude's design, Nov 27). **Replaced** (Nov 29): `tools/gameplan.py` writes it from
`gameplan/data/state.json`, never by hand. *Who:* the change came with the game plan knowledge base's
design; whether the user decided that part, the sources do not say. **Replaced again** (Dec 15,
2026): `tools/guide.py build` writes it from SC Guide's store (`guide/data/user/state.json`) through
`scguide/dashplan.py`, a port of the same writer proven equal value for value first (plan T854,
R-D1); the Game Plan page and `tools/gameplan.py` were retired that day. *Who:* the user's go for
the cutover, Dec 15. *Source:* BUILD-HISTORY §10, "Where the build stands".

**DP-8. Times carry their offset; no `zoneinfo`.** *Why:* it has no time-zone data on Windows
without an extra package. *Who:* Claude's design, from the review of Nov 27. *Source:* BUILD-HISTORY
§10.

**DP-9. Browser profile and private files outside the repo**, under `%LOCALAPPDATA%\scdash\`. *Why:*
one 35 s run left 284 files and 18 MB in the profile, which would sit in the game folder; the
terminal's brief and key need a folder only the user can write, which `data/` is not. *Who:* the
profile's place, Claude's default (it stood); the private folder, Claude's design. *Source:* BUILD-HISTORY
§10, §15, §12 stage 4b.

**DP-10. What a session recording may hold, and what may leave it (Dec 3).** A recording, under
`data/record/` only (TM-15), may hold button numbers and device words, times, the foreground as a
word (game, dash, other, none, unknown), axis names and end positions, the readings in their kept
shapes (enum words, bools, rounded numbers, the ship's class name, the weapon preset as a hash
salted per recording), the page projection (the board's own words: place names, the ship's display
name, the MODE word), alert kinds and levels, setting keys and values, counts. Never: the handle,
account or player id, `Game.log` session ids, shard names, server addresses, process ids, window
titles, HID interface paths, alert ids, the stream's text fields (the texts of its `other` tree
too, an enum's word among them), raw log lines, the terminal's text or keystroke timing (counts only), capture contents; the
file name holds only a UTC time. The writer judges every line, whatever its emitter sent, by shape,
names and path-likeness; it cannot tell a place name from a handle written in the same shape, so for
the page's texts and the service's kinds keeping such text out is the emitter's part (stage R3: the
board's scrubbed words, fixed words in `svc`, and the window's and terminal's marks kept only as
null, bools, numbers and two fixed words).
From a recording into a tracked file (`reference/ISSUES.md`, `dashboard/AGENTS.md`) may go the date
and local time, the control (button number and name), the reading's words, the verdict and the
recording's file name; never a path, a window title, a process id or a balance. **Amended Dec 9
(T539):** a recording may also hold the wallet balance as a whole number and every other number and
flag of the stream (the readings of the table as values, the `other` tree's numbers and flags under
`o.` names), and `data/record/last.json` and `closings.jsonl` may hold the closing state made from
it. The user's request, Dec 9, about 2:12 PM: "Can we update the recorder so it captures as much
detail and info as possible while the game is running? ... For example, I can ask you what my
balance is, and you should be able to see the last recorder entry for the last session: what the
closing balance was when I quit the game." The balance had been left out by review T223's finding
5(b) ("no check reads it"), not by the user. Still never in a recording: the stream's texts (the
entity, the seat, the weapons' names, every string of `other`), and the rest of the list above.
What may leave a recording is unchanged, and widened: no value of the closing state (the balance
among them) goes into a tracked file, `status`, `service.log` or a message; only that an item was or
was not seen. Recordings go after
30 days: settled evidence is copied first. The reader (`scdash.py record`, stage R4) prints a log
entry's kind and time and a few fixed fields only, never its text (DESIGN §5); a capture's title
only when it is the game's or the dashboard's. *Who:* T220's design, reviewed by T223 (finding 5).
*Source:* T220's design §5, §7.4 (git-ignored notes); [`AGENTS.md`][claude], "The session recorder"
and "The session recorder's reader".

**DP-11. A contract's pay may show SCMDB's estimate, local and worded "est." (Dec 5).** The server
computes most contracts' pay and no game file holds it, so the plan shows, in order, the log's own
award line, the record's fixed figure, then SCMDB's estimate, then "?". The estimate is fetched to
the PC by its own step of the reference builder (`--fetch-pay`), only for the installed build's
dataset, kept in the git-ignored `data/reference/pay.json` and never in a tracked file, and shown
as "est." with its source and date. The per-ship trade figure on Cargo, arithmetic on dated crowd
prices, is worded "est." the same way. Nothing else of SCMDB's is used, and VW-5's rule stands
everywhere else. Built Dec 6 (stage FW2e: `build_reference.py --fetch-pay`, joined by internal name, 1,759 of 1,763 calculated contracts on build 13220821). *Who:* the user, Dec 5, between about 6:00 and
6:45 AM, against the review's and the lead's recommendation; they were told that SCMDB's license
text is contradictory (DP-6's reason) and that no stage built the fetch yet. *Turned down:* "?"
until the log prints the pay (review T301's and the lead's recommendation). *Source:*
UPDATES §11 Q6, §5.3.9.

**DP-12. The catalog and the views read one index of the ore table (Dec 5).** `RefData` keeps one
index of the slim ore table; the catalog, the pick checks and the Mining cards all read it, and the
catalog opens no file, so the ore table and the cards cannot show two figures for one thing. An ore
listed twice at one spot counts with the larger share. The catalog is built once per service run, as
the tables are read. *Who:* Claude's design (plan T277 round 5b, from what stage P2's build found), open to
change. *Turned down:* the catalog reading `ores.json` itself (P2 as first built); a catalog rebuilt
when a file changes under a running service (the table and the cards could then disagree). *Source:*
[`AGENTS.md`][claude], "The dashboard without a game plan".

**DP-13. Prices only through `RefData`'s lookups, each dated by its own row (Dec 5).** No view reads
the price table any other way, and every price shown carries the date of the row it came from.
*Who:* Claude's design (plan T277 round 5c, from what stage P3's build found), open to change.

## 4. Views and what they show

**VW-1. Views switch by themselves.** A table of rules picks the view, the first that fits winning:
Idle, Preflight, Combat or Now when downed, Travel, the leg's view, Selling, the contract's kind, the
ship's one job, Now. A view picked by hand stays until the context changes. *Why:* the screen has no
touch and the user's hands are on the stick. *Who:* Claude's design; it stood. *Source:* BUILD-HISTORY
§11, §1.

**VW-2. Contracts from the first version, kinds as data.** The active contract and its current
objective are shown from the first version; any other contract gets the Mission view (the user's
"FPS", "basically missions"). Kinds are a table in `reference/`, so 5.0's new contracts, which the
user asked to have covered, need rows and not code; an unknown kind lands in `data/unmapped.json`.
*Who:* the user, Nov 27, for tracking in the first version and Mission; the table is Claude's design.
*Turned down:* leaving contracts for later. *Source:* BUILD-HISTORY §15, §4.

**VW-3. Four activity views: Mining, Salvage, Combat, Cargo.** One skeleton for all four; Combat
covers space combat as well as on-foot missions (the user's words). Medical runs and crafting stay on
Now until asked for: Claude's reading of the user's "etc", not confirmed (crafting was asked for on
Dec 5: a screen of its own, VW-15). Each view's strip of
controls for its operator mode is Claude's addition. *Who:* the user, Nov 27. **Replaced:** Mining
only. *Source:* BUILD-HISTORY §15, §4.

**VW-4. Preflight fails only on a missing device.** Both the AB6 and the MTQ listed is a pass in any
order, with a quiet note when the order is not the usual one. **Replaced:** the first build required
the AB6 first; on Nov 27 it went red while the user, in a ship, reported both working. The reason was
seen on Nov 28 (the saved profile ties each instance to its device). *Who:* Claude corrected it the
same hour, from the user's report. *Source:* BUILD-HISTORY §4 item 2, "How the build is run".

**VW-5. A gap rather than a guess.** The log has no speed, fuel, shields, cargo, mined ore or
quality, so no gauge shows them (telemetry later adds speed and fuel); held amounts from the plan
carry their `updated` time. One exception, the user's (Dec 5): SCMDB's pay estimate and the
per-ship trade figure, shown worded "est." (DP-11); everywhere else the rule stands. *Who:* Claude's
design; it stood. *Source:* BUILD-HISTORY §3, §10.

**VW-6. Alerts across the top, timers inside the views.** At most three are drawn, the most severe
first: the first in full, the next as one line each, the rest as one "+N more" line (`ALERTS_SHOWN`,
`FULL_ALERTS` in `web/app.js`): a builder's choice, kept by the user, Dec 2 (OP-4). *Why:* in
landscape the side is the terminal's, and the mockups showed a full-width alert reads better.
**Replaced:** a side rail. *Who:* Claude's design; the three alerts, a builder's choice kept by the
user, Dec 2, about 4:32 PM (the recommendation). *Source:* BUILD-HISTORY §11, "Questions
waiting"; [`AGENTS.md`][claude], "The alerts". A drawn alert can be dismissed (PG-20; the
page's x, stage DX-P2, `84b3dea`); the next one then takes its place.

**VW-7. Scan readings on Mining and Salvage, from the game's data.** Every reading the current spot
can give, sorted. The idea came from a community app the user found (sc-signature, audited by T060):
ideas only, nothing borrowed or run (the user, Nov 29, about 5:53 AM; turned down: running the app).
With two target ores the list stays and the Goal and Refine pair drops (the user, about 6:38 AM, the
recommendation). Lone rocks and hull pieces are listed now, from the game's records (the user, about
12:28 PM, after review T067; turned down: waiting for a sighting). Two targets that read alike are
named in the key (the user, Dec 1). *Who:* the user, each step as marked; designed by T062, built by
T063. *Source:* BUILD-HISTORY §15; `design/scan/SCAN.md`.

**VW-8. Combat's figures.** Decoys and noise are not large figures on Combat; the ship band shows
them everywhere. With a contract, Combat puts the contract above the tally, its objective the
largest type on the view: a builder's choice, kept by the user, Dec 2 (OP-4). In portrait with the
terminal and a contract, the band takes the tally's room and Combat drops the tally: accepted for
now. *Who:* the user: the figures on Nov 28, about 7:50 PM (the recommendation); the tally on Nov 30;
the contract above the tally, a builder's choice kept by the user, Dec 2, about 4:32 PM (the
recommendation). *Turned down:* large figures where the hero is 1,200 px wide; dropping the controls
first; a thinner band on Combat. *Source:* BUILD-HISTORY §15, "Questions waiting".

**VW-9. The expected joysticks are a setting.** `joysticks.expected` in `config.json`: a list of at
most 8 devices, each a label, a name and a GUID prefix (8 hex digits, or null for the name alone),
matched as before (the name whatever its case, or the GUID's start), each listed joystick standing
for one entry at most so that two identical sticks can be listed. The default is the MOZA pair, so
the user's Preflight view, strip and alerts are unchanged, word for word (a test pins them). Any
other list names one missing device by its label and counts two or more ("2 devices not
detected"; the rows name each one), and its different-order note makes no claim ("this has worked"
was seen on the user's rig only). An empty list turns the
check off: no failure, no alert, the Preflight view says "Joystick check off", and the strip's
Joysticks cell says a quiet **Off** in the gray of its dash (three letters, narrower than "Pass"
with its check mark, at 1080 and 1920 alike). A list that cannot be used is refused whole: the
default stands, with one note in the service's log and one quiet line on the Preflight view saying
the list was refused (not an alert). Read when the service starts. *Why:* the guide
is being written for any player (T204's design, Q1), and with the constant every other player met a
red Preflight and a red alert at every launch. *Who:* the user chose the setting, Dec 3, about 7:33
AM (T204's recommendation (a)); its name, shape, bounds and the word Off are T207's choices; the
count, the neutral note and the refused line are review T210's findings S1, S2 and N1, the last the
lead's decision (the user's screen is unaffected). *Replaced:* the first build listed every label in
the title, the why and the do, and three 24-character labels lost "not detected" to the clamps
(T210). *Turned down:* the guide only saying the check is made for the author's rig (Q1 (b)); the word
"Not checked" (longer, and the cell's label already says what is off). *Source:* [`STATE.md`][state],
"`preflight`".

**VW-10. The page shows what things do, never whether they were checked in a ship (Dec 3).** The
user, about 11:58 AM: "can we also remove that stupid 'NOT YET TESTED IN GAME' label thats on SC
Dashboard"; asked which, they chose both, labels and rings: the ship band's key "Not yet checked in
a ship" with its ring, and the controls lists' key "not yet confirmed in a ship" with the ring on
each row it named (the row's dimmer words went with it). The other marks of the same kind went too:
the ring on Cargo's drop-offs and on its "This stop" caption, Cargo's foot note that hauling had not
been checked against a real haul, and the ring after Combat's "Destroyed". In the rig reference the
Flown and Unverified marks went, with their dates and their two entries in its key, and Trial stays,
a fact about the profile. The card wording of the Golem OX's trial tractor binding lost its
"(trial)", on the printed cards too (the cards' rule: no status word in the wording; the generator
and `test_rig.py` now refuse the words trial, unverified and flown in every wording of a card row,
the card's `Primary`, `Hint` and variant texts as well as the screen's, and in the cards' column
headers; `Hint` and headers since the review T231; other phrasing is not caught). The band's key now shows
only "No new readings" with the triangle, when the stream has gone quiet; otherwise the band ends
at its last cell, as it did when every reading was checked, and its line counts are unchanged (1 at
1920 px, 2 at 1080). The statuses stay in the data and the docs (`telemetry_readings.VERIFIED`,
`operatormode.CHECKED` and `TOGGLE_REPORTED`, `readouts.MASTER_RULE_CHECKED`, `STATUS` in
`tools/regen_cards.py`, `controls.hand.json`, and the payload's `verified`, `status`,
`kills_verified`, `unverified` and `stops[].verified`), for the docs, the tests and the session
recorder being designed (T220). Selling's note that a sale's quantity is given as logged stays: it
says how to read a figure. In the same build (T221) three faults the README review T219 saw in the
published images were fixed: a control's name and job were cut short in portrait (Combat's "Left
wing 1 / 2 / 3" lost its third job, and three of Cargo's rows were cut), and Idle's "aUEC from
sales" too (now they wrap); and Cargo listed the AP key twice with the same words, because the hand
file lists a key once per press only to give each job its own status (each row now says its own
job, from the card's `Jobs`). Cargo's note was reworded for any player as well, in the payload ("the
project's record of the user's logs"). *Who:* the user: the band's and the controls' labels and
rings (about 11:58 AM), and the rig reference's marks (about 12:20 PM); the lead: Cargo's and
Combat's marks, the "(trial)" wording and the three fixes, each the builder's recommendation.
*Turned down:* keeping Cargo's note, reworded; merging the AP key's two rows into one (it would lose
a status of the data); letting the band's cells take the key's room (it would change every cell's
look). *Source:* `.claude/scbot/queue/T221.brief.md` (git-ignored); [`AGENTS.md`][claude], "The
ship band and the balance" and "The page (stage 3)".

The seven entries below (VW-11 to VW-17) are answers to the plan for every activity, put to
the user by the lead through AskUserQuestion on Dec 5, between about 6:00 and 6:45 AM, each with its
recommendation. None was built when they were answered; VW-13's `bought` rule has been built since
(stage FW6).

**VW-11. The Contracts screen comes up by itself while the log has not shown which contract is
worked (Dec 5).** With contracts of different kinds held and none pinned, the planned contract
tracker comes up by itself, and steps aside by itself once the log shows one of them being worked:
an objective notice, or an objective push whose state is completed, after the newest accept (not
within 60 s of that contract's own accept, a figure still to check). Pinning a contract stays
optional and does the same at once. *Who:* the user, Dec 5. They first chose the plan's
recommendation; asked again with review T301's cost, that the screen would stay up instead of
Combat or Cargo until a click in flight, they chose the review's version. *Turned down:* the plan's
version, the screen up until a pin. *Source:* UPDATES §11 Q1, §5.7, §6.7.

**VW-12. In a ship with no single job, the view follows the mode knob (Dec 5).** In the Hyūn, which
mines and salvages, Mining or Salvage comes up by the band's MODE word, and only when that word is
known: never on "?", a stale reading or none. A ship with a job keeps its job's view. *Who:* the
user, Dec 5 (the recommendation). *Source:* UPDATES §11 Q2, §5.7 (rule `operator`).

**VW-13. Cargo after a commodity buy with no contract (Dec 5).** After a successful commodity buy
with no contract held, Cargo shows where Now would, until the same commodity is sold, the session
ends or two hours of event time pass; never while a plan run is current. *Who:* the user, Dec 5 (the
recommendation). *Source:* UPDATES §11 Q3, §5.7 (rule `bought`), §7.5.

**VW-14. The user's rank with a giver stays out of the dashboard (Dec 5).** It is not set by hand
and nothing is compared with it: the contract table shows each contract's rank requirement without
saying whether the user meets it. The plan's first version had a rank set by hand per giver, its
payload, a "yours:" comparison and a count since the rank was set; all are withdrawn. *Who:* the
user, Dec 5, against the plan's recommendation. *Turned down:* the rank set by hand, so that the
table could say what is open to the user (the plan's recommendation). *Source:*
UPDATES §11 Q4.

**VW-15. Crafting is a screen of its own, reached by hand (Dec 5).** Up to four picked blueprints as
cards, each with what it needs and the contract families that award it, and two buttons, "Pick its
ores" and "Start a timer". Reached by hand only: the log is silent on crafting, so no rule has
evidence to bring it up. *Who:* the user, Dec 5 (the recommendation). *Source:*
UPDATES §11 Q5, §7.9.

**VW-16. The Contracts screen carries a last-7-days line (Dec 5).** Contracts completed, failed and
abandoned in the last 7 days, the four givers with the most completed, and the pay the log printed,
counted over the earlier sessions' summaries and the current session; "at least" when the files
read do not reach back 7 days. SP-6 listed contract history as "only if asked": it is now asked.
*Who:* the user, Dec 5 (the recommendation). *Source:* UPDATES §11 Q7, §6.5.

**VW-17. The fleet block shows on Idle only (Dec 5).** The user's own ships as the log last saw them
(seen, retrieved or destroyed; at most six) show on Idle and never during play, so the block cannot
read as a reminder to claim or fetch a ship. It never says that a ship is aboard the carrier: the
log does not record parking one inside another. *Who:* the user, Dec 5 (the recommendation), a
question review T301 raised. *Turned down:* the block on Now as well as on Idle. *Source:*
UPDATES §11 (a), §7.12.

**VW-18. A ship whose guns are all in turrets reads "turrets only" (Dec 6).** On Combat's ship
block, the stock fit line's guns read "turrets only", with no figures, on a ship whose guns sit only
in turrets (the Liberator; the Perseus and Ironclad Assault too); the line keeps three items (guns,
missiles, shields). *Who:* the user, Dec 6, about 3:42 PM, as recommended (asked from ruling U56,
`fit.turrets`). *Turned down:* the turrets' figures as a fourth item (e.g. "Turrets 4x S8, 8x S3").
*Source:* UPDATES §7.1 and §11 Q8.

**VW-19. The contract tracker leads with one full card (Dec 6).** The leading contract is a full card
whose next objective is the largest text on screen; the other held contracts are compact rows in one
pane. Where a region cannot hold every held row, the rest are counted in "+N more held", from the end,
never the leading one (ruling U73). *Who:* the user, Dec 6, about 5:23 PM, as recommended, from the
Designer's captures of stage TR-D (both options drawn at their best after review T413). *Turned down:*
every contract as a card of the same size with the leading one only marked (it fits 8 in more regions,
but its leading objective is row-sized). *Source:* UPDATES §6; the mockup in the lead's
git-ignored drafts, `data/design/updates/tracker/`.

**VW-20. A tracker row that does not lead shows a short brief (Dec 6).** One line: the law, the shape,
and how hard it is alone, or "Not soloable" in its place; always whole, and the first line to go when
room is short. *Who:* the user, Dec 6, about 5:23 PM, as recommended. *Turned down:* the whole brief cut
to one line (often cut mid-phrase at about 1,000 px). *Source:* UPDATES §6.

The eleven entries below (VW-21 to VW-31) are the dashboard without a game plan (plan T277, in
git-ignored notes), built in its stages P1 to P5 from Dec 5 to Dec 7 ([`AGENTS.md`][claude], "The
dashboard without a game plan"). VW-21 to VW-25 are the user's answers to the plan's questions, put
by the lead through AskUserQuestion on Dec 4: Q1 to Q5 at about 6:20 PM, Q6 and Q7 (from the plan's
review T280) at about 7:40 PM. VW-26 to VW-31, with DP-12, DP-13 and PG-16 to PG-18, are the plan's
own choices that shape what the user sees: the Architect's, never put to the user, open to change,
except VW-30's words "No sell list here", which are the user's.

**VW-21. With a plan run current, picked ores sit behind a switch (Dec 4).** When the plan's current
run (or its current objective) gives targets and ores are also picked, Mining shows the plan's
targets, and a switch over the cards shows the picks instead. The choice is kept with the plan's key,
so a new run starts on the plan again. *Who:* the user, Dec 4 (Q1, the recommendation). *Turned
down:* the plan first with the picks added; the picks always winning. *Source:* [`AGENTS.md`][claude],
"The dashboard without a game plan".

**VW-22. A picked ore may carry a lowest quality (Dec 4).** Optional, per ore: Any, 600, 700, 800,
900 or 950. *Who:* the user, Dec 4: a lowest quality (Q2, the recommendation), and 950 among the
choices (Q6, from review T280, the recommendation). *Turned down:* no lowest quality; 400 as a choice
(a floor nobody keeps).

**VW-23. With a place known and nothing picked, its rarest ores come first (Dec 4).** Mining's large
cards go to the place's ores by tier, the rarest first, and by name within a tier. *Who:* the user, Dec
4 (Q3, the recommendation); the order within a tier is the plan's (round 4). *Turned down:* the most
common first (the order before); no cards until something is picked.

**VW-24. Four options beyond the request (Dec 4).** O1, a place suggested from the last session
("Last seen", one click, never assumed); O2, the best price and the best refinery in the system on
Mining's cards; O3, rules that bring up Refinery and Selling with no plan (VW-25, VW-28); O4, what an
ore crafts, from the game's blueprint records (`reference/crafting.json`). *Who:* the user, Dec 4 (Q5):
O1 and O2 as recommended, O3 and O4 against the recommendation, which was "not now". *Turned down:*
O5, a reading typed in with the ore named (the readings list answers it by eye, and typing needs the
keyboard and the dashboard's window in front of the game). "The ore of the last scan" could not be
offered: the log carries no scan result and the telemetry stream no scanner reading.

**VW-25. Selling and Refinery come up by themselves only with no plan run current (Dec 4).** *Who:*
the user, Dec 4 (Q7, from review T280, the recommendation). *Turned down:* the two rules while a run
is current too.

**VW-26. At most six picked ores (Dec 4).** One list for every view, not one per view. *Who:* Claude's
design (the plan's Architect; Q4 was not asked); the design then fitted six as half cards (PG-10).
*Turned down:* picks per view (three lists to keep in step by hand for one intent).

**VW-27. An arrival is a landing made in play (Dec 5).** A docked location is the stay's arrival only
when a landing in play reached it. A log-in at a station, a return from the menu and a respawn are
none, and since Dec 6 neither is a landing a respawn came after, nor one reached by an id changed straight
from a landing that was not made in play (rounds 5d and 5e; a straight change from one made in
play keeps that landing's standing). The place picked by hand goes at an arrival elsewhere, and
Refinery comes up by itself only after one, so neither moves at a log-in. *Who:* Claude's design (plan
round 4, from review T293 of stage P1), open to change. *Turned down:* the first docked location of a
stay (the game writes one at every log-in and re-join); telling a log-in from a landing by when the
place is named (the naming line can come a minute into play).

**VW-28. The two rules' limits: 15 minutes after a sale, 20 after an arrival (Dec 4 to 6).** Selling
stays up for 15 minutes after a sale logged at the place, and only in the stay the sale was made in,
so not after a jump and back, the menu or a respawn. Refinery stays up for 20 minutes after the stay's
arrival at a station with a refinery, with mining earlier in the session or an order the log saw
complete there at any time in the session, and since Dec 6 only once a pilot seat was left after the
arrival: a flight through a gateway never brings it up, and at a real stop it comes up as the seat is
left (in the logs this moved 2 of 19 showings, by 127 s and 227 s, both while still flying in). Both
count in the log's event time, so a replay chooses the same views, and their `why` times are in the
build's zone. *Who:* Claude's design (the plan's rounds 2, 5a and 5f), open to change; the plan records
that the user is to be told of round 5f as information, and no record shows it was. *Turned down:* context keys of their own for the two rules (a hand
pick would be dropped at a sale and again when the time ran out); Selling because a terminal here buys
a picked ore (picks last for days, so it would fire at every such station).

**VW-29. One rule names a view's spot (Dec 5).** Mining and Salvage look things up by the effective
place (the plan leg's spot, the place picked by hand, the log's place, a spot that lists it, its
body) and name it by one rule: a pick is always named, a body only when it changes what the view
shows. A last place that gives no spot gives no suggestion, never an earlier spot. *Who:* Claude's
design (rounds 5a and 5c), open to change.

**VW-30. Selling with picks and no plan (Dec 5 and Dec 7).** Its rows come from the picks or the
place, each with this place's price and the best price elsewhere (with no place known, the best price
alone), and one line, `prices_note`, says when there is no price table. With nothing to list and no plan loaded it reads
"No sell list here", with only that note under it. *Who:* Claude's design (round 5c), open to change;
the words "No sell list here", the user, Dec 7, asked from the review of stage P5.

**VW-31. Mining's "Rocks here" and "Refinery best" (Dec 5).** "Rocks here" names the place's rocks in
Mining's order (VW-23), six names and a count of the rest; "Refinery best: " leads the three best
bonuses. *Who:* Claude's design (round 5c), open to change.

VW-32 to VW-35, with BP-14, are plan T442 (Dec 7): the fleet's variant ships, such as the Drake Golem
Teach's Special the user bought that day, and tests that do not hang on the real fleet.

**VW-32. One name rule for ships: the game's table before the words (Dec 7).** Whether a ship
channel's name ("Drake Golem Teach's Special") can be a vehicle class (`DRAK_Golem_Teach`) is asked in
one place, `RefData.ship_fit`: the class's own name in `reference/ships.json` (compared by
`names.norm`, any letter case of the class) is an exact fit, and only otherwise the words rule
(`words.fit`) guesses. The state, the view rules (`rules.same_ship`) and the ship cell
(`views._seat_ship_name`) all ask through it. *Why:* the words alone rejected the game's own name of
920 of 1,099 classes, the Teach's Special among them, so its vehicle lines never tied to the boarded
ship and its record was replaced by one with another name. *Who:* Claude's design (the Architect of
T442), open to change. *Turned down:* teaching the words rule possessives (it would still miss most
names); a job by class-name prefix (`DRAK_Golem_OX` starts with `DRAK_Golem`).

**VW-33. Only the fleet's own class is that ship (Dec 7).** A ship's job (mining, salvage, cargo,
combat) comes from its own class's entry in the fleet (`ships.hand.json`) and from nothing else: the
Drake Golem Teach's Special is the mining ship, a plain Drake Golem or another edition of it is not.
A ship the fleet does not list has no job; the mode knob can still bring Mining or Salvage up in it
(rule `operator`). *Who:* the user, Dec 7, through the lead: "Only the Teach's Special
(Recommended)", taking the recommendation. *Turned down:* any edition of a listed ship counting as
it, by a "same hull" relation read from the game's records.

**VW-34. A ship known only from its lines is named by the game's name of its class (Dec 7).** When
no channel notice named the ship (it is often missing), the ship record, the feed's lines and the
"left at" name (`ship_left.name`) use the reference's name for the class (the fleet's, else the game
table's), and the class's words only for a class the table lacks: "Left the pilot seat of the Anvil
C8R Pisces" now reads "...Anvil C8R Pisces Rescue", "Origin m80" reads "Origin M80". A vehicle is
still never given such a name. *Why:* the channel-left notice carries the game's name, so a record
named by the class's words ("Drake Golem Teach") never matched it and stayed aboard. *Who:* Claude's
design (the Architect of T442), open to change; it changes words the user reads.

**VW-35. The channel-left notice is matched by `names.norm` (Dec 7).** The notice belongs to the ship
record when the two names are equal, or the same by `names.norm` and not empty. *Why:* with VW-34 a
record may be named from the table, whose spelling is not always the channel's (three table names
hold two spaces, 22 a straight apostrophe the game may print as a curly one). A notice for another
ship ("Drake Golem" for a "Drake Golem OX" record) still changes nothing. *Who:* Claude's design (the
Architect of T442, after its review), open to change.

**VW-36. Combat's look: the cautions in one band on foot, what the contract brings beside the objective
in a ship (Dec 8).** The user chose from the CB-D captures: on an on-foot contract the cautions sit in one band directly under
the contract card (option A); in a ship, the contract's records (what it brings) stand beside the
objective and the tally comes after (option A). They also changed the lead's three calls: "Not
soloable" is a caution on foot only, a plain line in a ship; "Partly indoors" is never toned; an
on-foot contract's site line reading "?" is toned as a caution (their "make it louder"; the lead's
reading: that line only, "Site's people ?" and a family card's "Site: ?" stay plain). Faction names are
the game's own where its text has one (XenoThreat, Headhunters, Nine Tails, ASD, People's Alliance),
the tag's words only where it has none. The lead's ruling the same afternoon: on an on-foot contract
the site line never gives way. The lead's readings, open to change: a ship row's group mark in the
contract table is plain, and so is a ship family's card group line. *Who:* the user, Dec 8, about 4:22
PM, through AskUserQuestion (the two layouts and the names as recommended; the three calls against the
lead's drawing). *Turned down:* option B on foot (the cautions first inside the records pane: the view
ran over in two landscape frames) and in a ship (the tally first: none of the contract's 12 record
lines kept); the three calls as first drawn. *Source:* `design/updates/combat/COMBAT.md`; the design's review and confirming review, task
T470, and the rulings U82 to U96 (`.claude/scbot/notes/UPD3/`, git-ignored).

**VW-37. Combat's cautions on an on-foot contract: the four facts the user named (Dec 8).** On an
on-foot contract Combat tones four facts from the game's records, and never drops them when room is
short: "Indoors"; "The site's own people are not hostile by default"; "Allies / Civilians at the
site: do not harm"; enemies not marked from the start. In a ship nothing new is toned. "An on-foot
contract" is a fact, not a word: the contract's `setting` is "foot"; a contract of any other setting
sends the same lines plain (a ship contract's "Targets are not marked from the start" among them). A
family's card carries the same facts as its family has them, toned on an on-foot family only, and a
family indoors at some but not all of its sites is toned too; a card's `marks` line is never toned.
The model sets each tone from the fact through `views.COMBAT_WARN` and the flag constants beside it (`WHERE_WARN`,
`CARD_INDOORS_WARN`, `CARD_PARTLY_WARN`), and the page makes no
class from a word; an `expect` line is never toned. VW-36 then changed three points: "Not soloable"
is toned on foot only (the lead had ruled it toned on every setting), "Partly indoors" is never
toned, and the on-foot site line's "?" is toned. *Why:* the user avoids indoor runs and sites where
friend or foe is not clear at range, and plays alone. *Who:* the four facts and nothing new in a
ship, the user, Dec 8, by 12:17 PM, through the lead ("Those four", the recommended set); "on foot"
read as the contract's setting, the lead, Dec 8, 12:22 PM ("the user's answer to the letter"); a
family indoors at some of its sites toned, the lead, Dec 8, from the user's standing preference for
the outdoors (not their words); a card's `marks` plain, the lead, Dec 8, 12:40 PM. *Turned down:*
toning a card's `marks` (on foot every record of this build that marks gives a percent only, so
every on-foot card would be toned). *Source:* UPDATES §7.1, §7.2; the rulings U87
and U88 (`.claude/scbot/notes/UPD3/`, git-ignored).

**VW-38. Cargo's one caution: more still to deliver than the ship's grid (Dec 9).** Cargo tones one
fact: the cargo the held hauls still have to deliver is more than the seated ship's grid. The
manifest's grid compares the grid with what is still to deliver (`left`: the open drop-offs not yet
delivered), not with the hauls' whole size (`total`, which stays a fact about the hauls), so the
caution goes once the load it warns about is delivered. "?" is never toned; an unlawful haul is
marked by the block's own `brief.unlawful`, as on every view. It is one table,
`views.CARGO_WARN` (stage CG1a), shaped as `COMBAT_WARN`. *Why:* three hauls of 72 SCU in a 64 SCU
grid are flown in two trips; against the whole size the caution would stay on after the first trip's
drops until a contract ended. *Who:* over the grid only, the user, Dec 9, about 6:15 AM, through the
lead (the recommended option); the grid against what is still to deliver, the lead's ruling the
same morning, on the plan review's finding 5. *Turned down:* the grid against the hauls' whole size
(the first ruling). *Source:* UPDATES §7.3, UP-R37; the rulings U103 and U115
(`.claude/scbot/notes/UPD4/`, git-ignored).

**VW-39. A site that is both open ground and an enclosed part reads "Partly indoors", and is not
toned (Dec 8).** An on-foot contract's site used to read "Indoors", "In the open" or "?". Asked what a
place should read that has open ground and an enclosed part of its own (a cellar under an outpost's
building, a cave inside a ruin, a data center's lab building), the user chose a third reading,
**"Partly indoors"**. In the data it is the word `"mixed"`: the reference table's site entries
may say it (the hand file's `where`), `RefData.site_facts` passes it beside "indoors" and "open"
(`refdata.SITE_WORDS`) and answers None for any other word, so a table from a later build reads "?"
in an older service, never an error; `views.SITE_WHERE` words it "Partly indoors" on the tracker's
and Combat's held contract; and the contract catalog's site cell counts it (`mixed`, worded all,
some, none or "?" as `indoors` is) and names it in its `text` ("Indoors at 5, partly at 3 of 37
sites"; "Partly indoors at 3, open at 12 of 37 sites"). A held contract whose candidate sites read
"open" and "mixed" still reads "?": `site_for`'s rule, one word only when every candidate agrees, is
unchanged, and no rule merges two words. The lead first ruled it a caution toned like "Indoors" on
foot; the user's choice of CB-D's design (VW-36) overruled that: "Partly indoors" is **never toned**,
on a held contract, a family card or the contract table. Which words and flags tone are two
constants beside `CARD_INDOORS_WARN` in `scdash/views.py`: `WHERE_WARN = ("indoors",)` (a held
contract's lookup words that `site.where` tones) and `CARD_PARTLY_WARN = ()` (a card's `site.mixed`
flags that tone `card.site`), so another ruling is one line and one test. No site reads "mixed" until
stage BUILD writes the entries. *Who:* the user, Dec 8: the word about 2:10 PM, through the lead's
question (the recommended option, "Partly indoors"); no tone about 4:23 PM, through AskUserQuestion
on the Combat design. *Turned down:* "Indoors" and "?" for such a site (Q1's other options); toning
it on foot (the lead's ruling, overruled). *Source:* T468's plan, sections 3, 4 and 8 ("The code stage
MIX"), and UPD3's rulings, "The user's choice of CB-D's design" (`.claude/scbot/notes/`, git-ignored);
stage MIX, task T484 (on `main` Dec 9, `2dff1ad`; stage BUILD, the
entries themselves, is still to come).

**VW-40. Combat's blocks as built: the counted objective lines give way, a crime alone is drawn, the
tally gives way for the records (Dec 8 and 9).** Stage CB2 part A draws Combat's
records, cautions and picked families as VW-36 chose them; three rulings of the lead's settled the
points its build and its review raised. **The counted objective lines:** in Combat only, the contract
card's lines that count the objective rows the fit cut ("2 more above", "+ 1 more") give way at level
1.9, one level after the rows they count (`cbCounted()` in `web/app.js`); every other view's card keeps
them, and portrait is not affected. The mockup never drew them, and with them an on-foot contract in
landscape with the terminal's band and the hand-pick bar (a region of 1140 x 752) ran over by 5 to 51
px; with them gone it fits with 12 to 28 px to spare [seen, Dec 8]. **A crime alone is drawn:** a crime
of the user's with no jurisdiction and no marks drew nothing, since the law pane was not built and its
crime line went with it (review T489's finding 1, seen in a ship and on foot); the law pane now holds
the crime line alone (`lawShown()`). **The 300-character objective stays cut** where PG-15 and the
design's s2 capture cut it (it is whole only in landscape with the terminal off); the review brief's
"whole at 300 characters" contradicted both and `main`, and is void. One consequence the lead told the
user: with a contract at 1920 x 1080, the terminal and the readings band on, the tally now gives way
(at 4) so the records pane (2.7) stays, as the chosen design's order of giving way says;
T108's promise that the tally is kept there no longer holds in
that one shape (`test_page_browser.ReadoutsOnCombat` accepts the tally cut only with the records pane
drawn and the view fitting). *Why:* "Objective N of M" already says where the player stands, so the
counted lines add nothing the card lacks; a crime is a fact the user needs; the cut is what PG-15, the
design's s2 capture and `main` already had. *Who:* the lead: the counted lines Dec 8, 6:42 PM, open to
the user's overrule; the crime and the objective Dec 9, about 7:00 AM, on review T489, built in fix
round T499; the tally's change told to the user by the lead, Dec 9, about 7:05 AM, no objection
received. *Turned down:* the counted lines drawn in Combat as on the other views (the view ran over);
the review brief's whole 300-character objective; the tally kept ahead of the records pane at 1920 x
1080 (T108's promise). *Source:* task T485 and its review T489; the rulings "CB2 part A: the objective
card's counted lines in Combat" and "CB2 part A, review T489" (`.claude/scbot/notes/UPD3/RULINGS.md`,
git-ignored); [`AGENTS.md`][claude], "The page", "Combat's records".

VW-38 and VW-41, with PG-19 and PG-17's widening, are Cargo's one caution and Cargo's look
(Dec 9).

**VW-41. Cargo's look: the stops by place, the picked goods as cards (Dec 9).** The user chose from
the CG-D captures. With cargo
contracts held, every stop of every held haul stands in one list **by place**: a heading for each
place, and each row tagged with its contract (option A). The picked goods stand as **cards**, half
cards from four goods on (option A; PG-17, widened for it). The view's three large figures are the
stop under way, what is still to deliver, with the hauls' whole size under it ("in all"), and the
grid's answer, the one line Cargo tones (VW-38). The user was told that on Cargo the contract card's
title is the last thing to give way (PG-19), and did not object. Their answer the same morning:
Cargo's empty line no longer says "aboard". It reads "Stops come from contracts and trades from the
log; the log cannot see the cargo grid." The Designer's choices, open to change: the list takes the
place of the card's own stop list from one contract on; it stands beside the card, where Combat's
records stand; a note that says why a figure reads "at least" or "?" outlasts a stop already done;
while a haul is held, the goods cards and the trades stand under it and give way before the
controls; a place the log does not name reads "?"; the note "no pickup in the log" is left out where
"Pickup: ?" already says it. *Who:* the user, Dec 9, through AskUserQuestion: the two layouts at
about 7:53 AM and the empty line at about 8:05 AM, each as recommended. *Turned down:* the same
stops by contract (option B: the place on every row in the small type, clamped first, and the stops
at the place the user is at split between groups); the six goods as rows of a small table (option B:
a new kind of block on Cargo, with the places clamped harder); the empty line keeping "aboard" with
its second half corrected. *Built:* stage CG2 (parts A1, A2, B1 and B2, on `main` Dec 9
and 10), from the models of stages CG1a (`512361f`) and CG1b. *Source:* `design/updates/cargo/CARGO.md`;
the design's review and confirming
review, task T500; the rulings U97 to U116 and "THE DESIGN filled (T513)"
(`.claude/scbot/notes/UPD4/`, git-ignored).

**VW-42. How the best spots are chosen (the user, Dec 9, about 11:32 AM).**
- **Rule A:** a spot's weight is its share of the rocks times the chance a lot there reaches the pick's
  lowest quality (800 when the pick is left on Any; in the ore table, 800 for an ore not picked); the higher
  first. Ties go to the spot nearest a refinery, then to the name. Rule B (share first, then the spread) was
  offered and not chosen: it hides Bexalite's four times better 800+ odds in Pyro whenever a Stanton share is
  higher.
- **The current system first** when a place is known; with no known place, spots from anywhere. (Ranked
  anywhere, Pyro takes the first place for 24 of 33 ores, T525.)
- **The nine Pyro PYAM-FARSTAT stations are not refineries** until the user has seen a refinery terminal at
  one. The game's files agree: no object container places any of them in the world (T532), and they have
  no position.

*Built:* the model, T534 (on `main` Dec 9, `f605685`, `scdash/bestspots.py`). *Source:* task T525's notes
(`.claude/scbot/notes/T525/`, git-ignored); [`STATE.md`][state], "Best spots".

**VW-43. The model's own choices behind VW-42 (T534, Dec 9; open to change).**
- Two readings of the quality model are kept (a draw under the record's `min` clamped to it, or drawn
  again; T525 §3 could not tell which the game does), so the odds are shown as a range ("3-6%"), and rule A
  weighs the **low end** (the clamp reading, the one T525's ranking used).
- A lot reaches the floor when its **snapped** value does (`quality.bands`): the odds are counted from the
  lowest band whose snap value is at least the floor. In 4.10.3 every snap value sits inside its band, so
  this equals the plain draw against the floor.
- GRADE is the range of snap values a lot can read ("553-1000"), per system; a spot under a location
  override has its own (QV Breaker: Torite "661-1000").
- "Nearest" is the straight-line distance between `locations.json` positions, within the spot's system
  (travel time is not known; quantum routes bend). A spot with no position (a group of asteroid bases, a
  belt, a cluster: 8 of 79) has no nearest refinery: shown as unknown, never the system's best bonus in its
  place. A bonus is the nearest refinery's newest report for the ore (UEX or a terminal screenshot), with
  its date and source, or none.
- The catalog stays built once per run: each row carries the lists at 800 with no place and with each
  system first (four lists); a picked ore's list at its own floor rides in the picks block. The catalog grew
  from 45 KB to 164 KB.

*Built:* T534 (on `main` Dec 9, `f605685`). *Source:* T534's notes (`.claude/scbot/notes/T534/`,
git-ignored); [`STATE.md`][state], "Best spots".

**VW-44. Crafting's look: the materials first, cards for the picked blueprints (Dec 10).** The user
chose from the AC-D captures. Crafting shows each picked blueprint, up to four, as a
card that **leads with its materials** (option A): the name, its kind and its craft time, then
every need with its amount and lowest quality, then what the quality moves, then the contract
families that hand the blueprint out, then two actions, "Pick its ores" and "Start a timer". Under
each ore need stand where the ore is found and where it refines best. A need the recipe lets the
crafter choose is marked as a choice (a ring, the tag "A choice", a quieter color), never drawn as
needed whole. The families stand three ways: rows, each a way into the contract table with that
family first; "No contract family hands it out" where the tables were read and none does; and
nothing at all where the contract table is missing. "Pick its ores" adds the card's ores to the
picked ores, and where the two together would pass six it reads "Pick its ores in place of yours"
and replaces them, never dropping a picked ore unseen. When the view runs short, a
kind of line leaves every card at once (PG-16): the refinery lines first, then the found lines,
what the quality moves, the families past the first, the families, and last the cards after the
first; the first card's needs and actions never go. Blueprints are picked in a fourth table beside
the ore, contract and goods tables: filtered by kind, by name and by "Has a contract family",
sorted by name, time or the count of families; at most four are picked. A craft time from an hour
reads "2 h 05 min", as in the captures the user chose (`catalogs.time_text`; "2:05" beside a clock
icon read as a time of day). *Who:* the user, Dec 10, about 3:10 PM, through AskUserQuestion, as
recommended (what a card leads with). The Designer's choices, open to change: the table's rows do
not open (the card shows a blueprint's needs and families whole); the look of a choice; the three
looks of the families. An Architect's rulings while briefing the build (task T580), open to change:
a pick the table no longer has is said as "Not in the blueprint table" with its count, as the
contract and goods groups say theirs; "Pick its ores" is shown disabled when every ore of the card
is already picked; the timer's button names the craft time, which is rounded down, and the timer
runs the time rounded up, so the two can differ by a minute. *Turned down:* a card that leads with
where the blueprint comes from (option B: it pushes the needs down by one to three rows, and in
portrait with four cards the families give way anyway); rows of the table that open (two more keys
in the catalog for what the card already shows). *Built:* Dec 10, from the models of stages AC1
(`57285f3`) and AC2a (`09a599d`): the blueprint table and "Picked"'s BLUEPRINTS group in AC3 part T
(`0d9efc7`), the view in part V (`23254b0`), which put `crafting` in `plan.VIEWS`. Tested in a
browser; not yet seen in a session. *Source:* `design/updates/crafting/CRAFTING.md`; the rulings
U117 to U129 and `briefs/AC3.brief.md`, "THE DESIGN" (`.claude/scbot/notes/UPD5/`, git-ignored);
[`AGENTS.md`][claude], "The page (stage 3)".

**VW-45. Now's two new lines and Idle's fleet block (Dec 10).** Now gains the picked blueprints
and an injury that stands. Each picked blueprint is one line of Now's "Picked" block, at most two
and then "+N more"; they are the first thing Now drops when it runs short, and with no ore or
place picked the block holds them alone. Idle's "Picked" entry names the picked blueprints after
the ores and the place (ruling U125). An injury is one line under Now's top row, in
the look Combat gives the same line (the caption "Health", the warning mark), and it outlasts the
notes and the other timers; neither line moves the place, the next step or the timer. Idle gains
the **fleet block**: for each ship of the fleet table, the last the log saw of it (the event, the
place, the time), newest first, at most six and then "+N more", between "Last known" and the plan's
next step (its rows: VW-47). No row is toned and no word asks for anything: a destroyed ship is a
fact in the same quiet color as a ship that was seen. **With the fleet block drawn, Idle no longer
draws the "Ships" entry of "Last session"** (option A): the block names the same ships with more.
With no fleet row the entry is drawn as before. *Who:* the user, Dec 10, about 3:10 PM, through
AskUserQuestion, as recommended (the "Ships" entry); Idle only, never a reminder to claim a ship, is
their earlier answer (VW-17). The Designer's choices, open to change: the injury
line in Combat's warn look, where the brief said "quiet" (one look for one fact on both views); the
craft lines inside "Picked", dropped first, instead of a block of their own (a pane's padding
saved); the marks (a ship, a check, an x), all in one color; the fleet's rows past the third give
way before "Last session". An Architect's ruling (task T580), open to change: a fleet row's text
wraps onto a second line instead of being cut, because on one line a portrait row cut the time off a
long place (the design's own capture of its fullest Idle). *Turned down:* keeping the "Ships" entry
beside the block (option B: it names the fleet's ships twice and costs one or two lines; what option
A loses is a ship of the last session that is not in the fleet table). *Built:* Dec 10, the models in
AC2b (`f720a92`: Idle's `fleet`, Now's `health`) and AC2a (`09a599d`: Now's `crafts`, Idle's
"Picked" line), the page in AC3 part L (`30147ed`). Tested in a browser; not yet seen in a session.
*Source:* as VW-44; rulings U124 and U125; [`STATE.md`][state].

**VW-46. Idle's fleet rows 2 and 3 fold in a tight frame (Dec 10).** In a frame too short for Idle
whole, the fleet block's rows 2 and 3 give way at level 2.5, under "Last session" (3), the last
first, counted on the block's "+N more"; rows past the third keep 3.5 (VW-45); the block's head and
its first row never give way. Why: Idle at L-on (1140x891) with the longest "Last known" (one
column), the service's fleet rows and the plan's next step scrolled 15 px with rows 2 and 3 held
(`test_page_last`'s frames test, task T594). It does not close every frame by itself: with the
longest values in landscape (L-on and L-off), Idle still scrolls 11 px: the service sends two fleet
rows there, and folding row 2 frees 35.3 px while its "+1 more" line takes 31.4 px back (task T595,
`test_page_last`'s test 11). That frame needs a balance of 1,000,000,000 aUEC or more. **Accepted
by the user on Dec 11, about 6:05 AM** ("Accept it (Recommended)", through the lead's question,
over moving "+N more" onto the head's line or giving the whole block way): nothing on the page
changes, and test 11 allows that frame at most 12 px. *Who:* the user, Dec 10, about
7:36 PM, through the lead's question, as recommended ("Fleet rows 2-3 fold", option a). *Built:* AC3
part L (`30147ed`): `FLEET_KEEP` 1 and `FLEET_FOLD` 3 in `web/app.js`. *Source:* T594's notes
(`.claude/scbot/notes/T594/`, git-ignored); [`AGENTS.md`][claude], "The page (stage 3)".

**VW-47. The fleet block's rows: one a class, only the fleet's classes (Dec 10).** The block keeps
**one row for each class**, by the newest thing seen of any ship of that class in the state or the
ledger, the state's on a tie: the ledger keys by vehicle id, whether an id outlives a launch or a
claim is not known, and two rows for one ship would read as two ships (the fleet has one ship of a
class). It shows **only a class the fleet table marks `fleet`** (`RefData.ship(cls)["fleet"]`,
`ships.json`'s `fleet` block, made from `ships.hand.json`): the log's "own" also holds for a ship
melted last week, and such a row would stay for seven days. A fleet change is one edit of the hand
file, as for the rest of the dashboard. A row leaves out a place that names the user's own parked
ship ("Seat left at your parked ...": `views.PARKED_WORDS`), which says nothing a place should.
*Who:* Claude's design, open to change: the one row and the fleet's classes are the Architect's
ruling U124 (task T576, Dec 10, about 2:10 PM); the parked place is the lead's ruling for stage AC2a,
on AC2b's Worker's recommendation (T578). VW-17 stands as it is: Idle only, never a word that a
ship is aboard another, no word that asks for a claim. *Built:* AC2b (`f720a92`: `fleet_block`,
`MAX_FLEET` 6, `FLEET_WORDS`) and AC2a (`09a599d`: `_fleet_candidates`). *Source:* the rulings
(`.claude/scbot/notes/UPD5/RULINGS.md`, git-ignored); [`STATE.md`][state].

**VW-48. What the activities build left out, and what it turned down (Dec 5 to 9).** The plan
for every activity served combat first, then cargo and trade, then the rest by how likely a solo
player with this fleet is to play them. Content that needs a group is marked in the contract table
and gets no work of its own: the user plays alone. *Not planned:* offers on the contract board (the
log's notices name no contract); the user's rank (VW-14) and reputation as a figure (never logged);
hull and shields (no reading on 4.10); what is aboard (no source, VW-5); a route planner (the game
plan's work); a map or positions (no position on the stream); the freight elevator (its line holds
only a count); the members of a shared contract; a view of its own for medical, exploration,
refueling or racing (their lines go where the user already looks). *Not served:* Arena Commander
and Star Marine, engineering and damage control, insurance claims (kept off the page so nothing
reads as a reminder to claim), shops and outfitting, looting, contested zones, smuggling and
stealth: none leaves in the log or the stream what a view could stand on, or it is the game plan's.
*Turned down:* a second object beside `picks`; one route per pick group; picking single contracts;
a rank set by hand (VW-14); pay as "?" until the log prints it (DP-11); SCMDB's estimates as a
tracked table (DP-6); the tracker up until a pin (VW-11); the tracker as a layer, not a view;
contracts carried across launches as if held (not seen in a log); in the open or indoors per family
by hand, and "surface" read as "in the open" (bunkers are surface sites); naming target ships from
the spawn tags; a deadline from the record at once marked "est.", and `timeToComplete` as the time
allowed (it is the pay calculation's expected duration); a rank estimated from reputation; a rule
bringing Combat up from the stream's hit or missile light (the views would flap); a
low-countermeasures alert (the band shows both counts); the operator rule for a ship with a job;
trading runs as a view of their own; a Crafting rule by place; a quick timer on Refinery cleared by
the "work order completed" notice (a timer already ends at its time, and the route takes exactly two
fields); a "treated" mark from a med bed's surgery line (in none of the user's logs); the salvage line
`SetSalvageRepairAmmoCount_NoTarget` as evidence of scraping (each of its 671 lines in the logs names
another player's salvage head) [seen, Dec 5]; a "Solo" filter on a family's worst mental-load step,
and group content from the mental scale alone (VW-50); the site cell's unlisted
contracts counted from the rows; "est." only where an end of a pay span is an estimate. *Who:* the
user for the order and the solo rule (Dec 5: "combat which i have not done yet", "including cargo
delivery runs"), and for the rank, the pay and the stream's lights (VW-14, DP-11, TM-18); the rest
Claude's design (plan T295, revised T304 after review T301), open to change. *Source:* UPDATES §1,
§4, §13, §11 M8, M18.

**VW-49. Contracts are picked by family, inside P1's `picks` (Dec 5).** The new pick groups
(contract families, goods, blueprints, the pin) live inside the `picks` object stage P1 built, each a
list set whole by one generic route. A contract pick is a family (one giver, one shape, one setting,
one side of the law), not a single contract: 2,343 rows cannot be picked from, and the game offers a
family's contracts by place and rank. A family's key holds a shape id that never changes; a pick may
carry a hardest tier (`up_to`) from the tier words in the contracts' names, which says what the user
is after, not what rank they hold (VW-14 stands). *Who:* Claude's design (plan T295), open to change.
*Turned down:* a second object beside `picks`; one route per group. *Source:* UPDATES §11 M1, M2,
M11; STATE.md, "`picks`".

**VW-50. The contract table opens with "Solo" on, and group content is step 7 of three scales
(Dec 6).** A contract is not soloable when its record puts its mental load, its risk or its skill at
step 7, the step each scale words as needing help or a group; the knowledge scale's step 7 names
neither and is not read. The "Solo" filter, on when the table opens, hides only a family all of
whose contracts are so rated (2 of 170 on build 4.10.201.48085, each of one contract [game]); a
family that holds such contracts beside others stays, marked with the share on its row and on the
tier it sits in. *Why:* the user plays alone and wants anything that says it needs help marked.
*Who:* the lead's ruling of Dec 6 on the three scales; the filter Claude's design, open to change.
*Turned down:* the filter on a family's worst mental-load step (it would hide 20 families in which
437 of 553 contracts are not so rated); the mental scale alone (17 rows reach step 7 only on risk or
skill). *Source:* UPDATES §11 M4, §5.4.

**VW-51. No time figure while its unit is unknown (Dec 5).** The records' `expected` and
`deadline` figures and a crime's `lifetime` name no unit [game], so none is worded: a contract with a
delivery window reads "Delivery window: ?", nothing counts down, and the crime line is the felony
word alone. The unit is set only after two timed-out contracts in recordings agree on it (check K8);
then `views.DEADLINE_CHECKED` turns true with it. *Who:* Claude's design (plan T295; the crime's
lifetime ruling U58), open to change. *Turned down:* a deadline from the record at once, marked
"est." (two unknowns stacked); `timeToComplete` as the time allowed. *Source:* UPDATES §11 M5, M21,
§5.6.

**VW-52. Which contract leads, and the pin across a launch (Dec 5).** The log does not say which
contract the user is working, so a pinned contract leads while its pin stands; without one, the
contract worked last since the newest accept leads (an objective notice, or a push that completes
an objective: the push's ids are the notices' ids [seen]); else the most recently touched. A pin
waits across a launch while its contract is a carried row, and is dropped when its contract ends or
is neither held nor carried. *Who:* Claude's design (ruling U18), open to change. *Source:* UPDATES
§11 M3, M13, §6.4.

**VW-53. Carried contracts, and the activities' limits (Dec 5).** Contracts still active at the
end of the last session in the game world, within 72 hours, show in a group of their own on the
tracker and drive no rule: whether the game keeps them across a launch is not seen. The limits: 6
contract families, 6 goods, 4 blueprints; `bought` holds two hours; 8 held rows; the history's 7
days over at most 200 summaries. For the tracker's rows a count is the most a frame draws, and the
page's fit counts the rest. *Who:* Claude's design, open to change. *Turned down:* carrying held
contracts across launches as if held (a row saying "held" for a contract the game dropped would be
confidently wrong). *Source:* UPDATES §11 M6, M7, §6.5.

**VW-54. Pay: the log, then the record, then the estimate (Dec 5).** A contract's pay is the
log's own "Awarded" figure, else the record's fixed figure, else SCMDB's estimate (DP-11), else "?".
An estimate fetched for another build is never used. A family's pay span is worded "est." when any
figure in it is an estimate, and only then. *Who:* Claude's design, open to change. *Turned down:*
"est." only where an end of the span is an estimate, or before each end by its own source. *Source:*
UPDATES §11 M14, §5.3.9.

**VW-55. What the records may and may not be made to say (Dec 5 to 6).** Target ships are
described by the records' tags (faction, combat class, pilot skill); no ship class is named until
check K14's notes have been read, since the rule that turns tags into classes is assumed. Site facts
are keyed by site; a family says all, some or none of its sites, and a held contract shows a fact
only when every site it can be at agrees. A ship's stock `fit` says where its weapons sit and never
who fires them, a turret's guns and racks apart; an empty missiles list reads "turrets only" where
the turrets hold racks, VW-18's answer about guns carried over to missiles (the user was asked about
guns only). *Who:* Claude's design (rulings U56, U57, U60 on the fit), open to change. *Source:*
UPDATES §11 M10, M15, M20, M22.

**VW-56. How the scan list is drawn, and what it leaves out.** Derelicts are named as the game
names them, not "small / medium / large"; a reading that a pile of other things could equal is not
marked (1,700 x 4 = 6,800 = Lindinium x2, computed: derelicts come one at a time by the records, so
only cargo containers could add up, and that is unverified); a lone row has no mark of its own and no
chance beside it. Left out: a row's chance and the ore's share (they would double the width of every
row); the list inside the right-hand pane in place of the look-alike sentence (two columns there make
it 100 px taller, and the fit drops that pane first); salvage rows in `ores.json`'s spots (salvage
has its own table, `salvage.json`); a list for hand and ROC rocks (their clusters are 10 to 25 rocks
and the sum rule is not known to hold for them: the foot gives the per-rock values); a chance beside
a lone row (the scale of the game's value is not known for hull pieces); a "not yet seen in a ship"
mark on the lone rows (every row rests on the sum rule, which is not seen either); a lone entry in a
rock's `sizes[]` (it would reach the hero). *Who:* the scan design (T062) and its review T067, Nov
29: Claude's, open to change. *Source:* `design/scan/SCAN.md`, "The user's decision", "Considered and
left out".

**VW-57. The Xbox controller on Preflight is a notice, never a failure (Dec 11).** The Preflight
view has a row for the Xbox controller: connected by USB cable, over Bluetooth, a gamepad with the
link not known, or not found. Not found is a quiet row with a dashed gray "Not found", no alert, no
red, and the verdict, head, joystick rows and strip are the same whatever the row says: the
preflight fails only on a missing joystick of the list (VW-4), and the pad is only needed off the
ship (root AGENTS.md §1). Read live from Windows every `process_check_seconds`, not from `Game.log`,
which logs a gamepad's connect but never its link or its going. No battery figure: XInput reports
none on either link, and Windows' figure stays at 79 % on the pad's regulated lithium cells (VW-5).
*Who:* the user asked for the row, Dec 11, about 2:08 PM; the notice rule is the brief's (the lead),
following VW-4; leaving the battery out is the user's word relayed by the lead (about 2:30 PM),
chosen over showing it as the controller's own estimate. *Source:* [`STATE.md`][state],
"`preflight`"; `scdash/gamepad.py`.

**VW-58. Off the rig, the view that is up shows the controls in hand, and that block gives way
first (Dec 14).** With "Rig controls" on, while the user walks, holds a tool or drives a ground
vehicle, one block shows the Xbox controller's and the keyboard's controls for it: on Travel,
Mining, Salvage, Combat and Cargo in the rig strip's place (the service sends no strip then), on
Now, Mission, Contracts, Refinery, Crafting and Selling as a new block at the view's foot; never
on Preflight, Idle or the rig reference. On those six views it gives way before everything of the
view's own except a timer chip in the head: its text steps down, its keyboard rows go, its
controller rows past the sixth go, then the chip, then the block whole, and the view is laid out
as if the block were not there. *Who:* the user, Dec 14: on whatever view is up (about 10:13 AM,
plan T781 Q1), on foot shown by itself (Q4, against the recommendation), and at 10:40 AM the
Designer's recommendation for what gives way. *Its cost, accepted:* Now in landscape shows no
block. As built (test_page_hands.py, Dec 14 [seen, headless]): with the band scene's own models the sixteen on-foot rows stand whole at 18 px on Mission, Contracts, Refinery, Crafting and Selling in portrait (Selling at 16 px with the terminal on); Now keeps them at 12 px in portrait with the terminal on and gives the block up in the other three shapes (with the terminal off its countdown stands as the hero and leaves 136 px, under the 153 px the block's smallest form takes with its gap). Crowded with their own content, Contracts (the fullest tracker and an Ended list) and Now (notes, other timers) show no block in any shape, Refinery (five rows to refine) 16 rows at 12 px in portrait with the terminal on and 9 in landscape with it off, none in the other two; Mission and Crafting keep 16 rows at 18 px in every shape. *The
levels* are the Architect's (T791): a band above every level a view has (9.8, 9.5, 9.3, the chip
at 9.2 while the block is there, the block 9.1), because the Designer's 5.5 sat under the
Contracts tracker's rows and Refinery's. *The held height:* drawing and stowing a tool moves
nothing: the block keeps its height as a `min-height` while the view, its shape and its other
blocks' data are the same, and the next change of any of them fits the view afresh. As built, the held height is put back on the layout's 1/64 px grid (the computed style's three decimals laid the block out 1/64 px short, T807), and a list taller than the held height makes the block taller, as the plan says: on Cargo in portrait the MaxLift's five rows need 2.2 px more than the twelve on-foot rows the fit kept, and Cargo's main block, which stretches into the view's spare room, gives them; nothing of the view's own is cut or stepped. *As built:* a view's own unit that stands at or above the band (Selling's sell rows are levelled 3 + i, the eighth at 10) lifts the whole band, the chip included, to the next tenth above it at that fit (`handsBeforeFit`), so the view still never pays. *Turned
down:* a block that takes room from a view; a block only on the five activity views. Plan T781
§4.6, §4.7, §4.11, KY-V16 to KY-V22.

**VW-59. The trade desk's "To sell" block: what the log says is still carried, and where it sells (Dec 17, about
7:21 PM; plan T964).** With the desk on, Cargo's desk draws, after its head and before "Best route", the block
"To sell": each load the log says was bought at a kiosk and not sold (never "aboard" or "in the hold": the log
cannot see the cargo grid, VW-5 stands; "by the log" beside the caption says where it comes from), with its amount,
what was paid, the ship, the kiosk's own list as a check, and, after a press of the desk's one button (the same
press that asks for routes), where it sells best: the place, its price a SCU with its age and source, the total,
the gain over what was paid, and the other places under it. A load the log cannot follow is taken off with "Not
carrying" (with an Undo), and a sell row can be pinned as the pinned run. While a load is listed the best route's
caption line says "for an empty hold". *Who:* the user, Dec 17: the same button, ranked by what the load fetches,
"Not carrying" with undo, earlier sessions' loads for 7 days (about 6:41 PM); the Designer's block (T969) "as
drawn", with **the total as the biggest figure of a sell row and the gain under it**, from its captures (about
7:21 PM). Their condition on the ranking: a price one source vouches for never leads over a confirmed one without a
warning, in the warning look, with its age (plan T964 D10, H-M7). After their words of that evening on the
kiosk's loading and unloading fees, every money figure of the block is before the kiosk's fees, and it says so
where the total and the gain stand: on the sell part's caption line (the source's text ends "before fees") and on
the bought line ("paid before fees"); no fee is worked out, since no rate is known (D17). An old price read at an empty terminal says so on its row and, when
it leads, in a sentence under it (D18). The wording rules are the plan's (H-G1: the page's only captions; every
other text is a key's value, "?" when unknown; looks by key only, H-G4). *Source:* `STATE.md`'s `cargo` `desk` row
(`desk.hold`); plan T964 §5.7 and §6.1 (`.claude/scbot/notes/T964/PLAN.md`, git-ignored); the design
`design/trade-hold/DESIGN.md`.

**VW-60. What gives way on the desk with a load listed, and under a contract (Dec 17, about 7:21 PM; plan T964
H-G8).** With a load in "To sell" and the screen out of room: **routes first** (the best route and "More routes" are
one unit, "for an empty hold", and leave before any of the first load), then the other loads' rows, then the first
load's other places; the first load's lot line and its best sell row (place, price, age, source, total, gain, tag)
never, nor a warning line; Cargo's controls block and trades list give way before the 2nd and 3rd loads' best rows;
the 4th to 6th loads' lines first of all. While a load is listed, nothing is pinned and there is no haul, the desk
is never cut whole. With a pinned run the block leaves whole at 3.35, never its caption alone. **Under a contract
with nothing pinned the contract wins:** the contract's blocks keep their place and the desk, the block and all,
leaves whole at 4.25 where it does not fit (R-G7's rule), the one case in which a listed load may be out of sight; it
comes back when the room does. *Who:* the user's two answers of Dec 17, about 7:21 PM: "Routes first" (as drawn,
over keeping the routes longer at the loads' rows' cost) and "The contract" (over the load staying and the
contract's stops, objectives and title giving way in landscape, up to 257 px over before). The levels are the
design's `TD_HOLD_LV`, value for value (plan T964 H-G8: no haul 7.3, 5.18, 5.15, 5.1, 5.0, 4.95, 4.9, 4.8, 2.95,
2.8, 2.78, 2.65, 2.62, 2.35, 2.33, 2.32, 2.3, with a pin 3.35; under a haul 7.3, then 4.345 down to 4.26 inside the
desk's 4.25). *Source:* plan T964 §6.1 H-G8 and §8 Q-H1, Q-H2; `design/trade-hold/DESIGN.md`, "What gives way".

**VW-61. The best margins live in a view of their own, Trade (Dec 18, about 10:41 AM; plan T998 Q1, stage MG4).**
The margins block (`views.margins_block`) is drawn on a view of its own, Trade (the coin, after Crafting in the views
menu): the desk's head line (the coin, "Trade desk", when it was asked, the one Ask button), a failed run's line, then
the block. Cargo's desk is unchanged: one Ask and one answer serve both views. *Why:* in the Designer's measures (T1001,
240 frames of 15 states) Trade kept both lists' first rows whole, at the larger size, in every frame but two; in Cargo's
desk (placement B) the margins' first rows gave way exactly when the user is seated or in landscape, the margins left
whole while a load was held or a run pinned, and the best route's net out-shouted every margin (plan 6.1; placement C
was not drawn). Three of the Designer's choices stand: the out list gives way before the within list at each rank (the
in-system trade is the one the user can act on from where they stand), the system is drawn on every end, and a pinned
row has an accent bar. What gives way (`MG_LV`, highest first): the third rows 3.9 / 3.85 (out, within), the sub-lines of
rows 2 and 3 3.7, the second rows 3.5 / 3.45, a note with no tone 3.35, `left` 3.3, `above` 3.2, the fee line 3.1,
`age_note` 2.9, row 1's sub-lines 2.8, the source line's sub 2.6, and two levels the Architect added (ruling e of the
stage's brief) for the two frames the design found 35 px over (`moved` and `nocd`, seated, landscape with the band on
and the hand-pick bar): the source line whole 2.4 and the block's caption line 2.2 (state "ok" only). Never: the view's
head, the desk's head line and its button, the failed run's line, `moved`, a warning note, the "never" note, a
division's head, its empty line and its first row, and in a row the commodity, the margin, the percent, the check tag,
the Pin and each end's word, place, system, price, age and source, and a warning stock. *Who:* the user's pick of
placement A from T1001's captures (Dec 18, about 10:41 AM) [told]; the levels are the design's and the Architect's
(T1005). *Source:* plan T998 §6.1, §6.4 (M-G1 to M-G7) and §14 Q1; `data/design/trade-margins/DESIGN.md`
(git-ignored); `tests/test_page_trade.py`.

**VW-62. What the margins are (Dec 18, about 10:17 AM; plan T998 Q2, Q5, D3, D4, D9).** A margin is the sell price less
the buy price of one SCU, before fees, and the rows are ranked by it in aUEC a SCU, the percent beside it. The trade
reader ranks; SC CargoDeck cross-checks each row (the check tag: "OK" with its detail, or "DIFFERS from CargoDeck" where
CargoDeck lists the same leg at another price), for this list only: Cargo's routes keep CargoDeck's ranking. The fees are
named in one line and never taken off. One row is one trade (a commodity, where to buy it, where to sell it); a division
has at most three rows, one division inside the current system and one from it to another. *Who:* the user's answers
of Dec 18, about 10:17 AM [told]. *Source:* plan T998 §5.4 (M-M1, M-M2) and §14 (Q2, Q5); `STATE.md`, `margins`.

**VW-63. Trade comes up by itself at a commodity kiosk on foot (Dec 18; plan T998 Q4).** The view rule `kiosk`
(`rules.py`, below every other rule but `else`) chooses Trade while the user is in the game and on foot, the desk is on,
no plan run is current and no contract active, and the newest commodity-kiosk line of the log (a ship chosen, an item, a
location, or the kiosk's offer list loaded: `State.kiosk_t`) is at most 15 minutes old by the log's own time
(`KIOSK_VIEW_S`, 900 s). Its context is Now's, so a view picked by hand outlives it. *Why:* of 15 times a kiosk's offer
list loaded in the 116 kept logs, 12 had a ship line within 10 s and 3 had none (Nov 29, Dec 7, Dec 14) [seen, T1005,
counts only], so the rule reads all four kinds of line, not the ship line alone; a kiosk opened by a character with no
ship anywhere is in no log [verify]. A replay has no trade hint, so no replay chooses Trade. *Who:* the user's yes to
plan Q4, with 15 minutes [told]. *Source:* plan T998 §6.3 (M-R2, M-R3) and §14 Q4; the MG4 brief's ruling d.

**VW-64. Ask needs no ship (Dec 18, 9:52 AM; plan T998 M-V2, M-M6).** The desk's Ask can be pressed with no ship
known: routes for a ship are then not asked, and the margins and the market are (the desk's note "No ship known yet:
routes for a ship are not asked. Margins and the market are."); `can_ask` is false only while a run is under way.
*Who:* the user's words of Dec 18, 9:52 AM (the plan's section 1) [told]. *Source:* plan T998 M-V2 and M-M6;
`STATE.md`, `desk`.

**VW-65. Travel's quantum part (Dec 18; design T1012 D1, plan T1009 stage B3).** It goes into the frame Travel has, not a block of its own; no drive state is toned, as none
is a fault. A target with neither a time nor a distance keeps the clock, and the line says so. Built choices: a distance with no time shows "?" for the time
over the distance; a time with no distance shows no distance line; a figure that is "?" is dimmed (`--c-text-3`). The log's whole name stays on the line
under the stream's name unless the two are the same text. While stale the whole frame is dimmed, the log's clock with it, though that clock goes on counting. *Who:* the Designer (T1012), the built choices T1033's; open to change.

**VW-66. The contract the game tracks is a card of its own on Combat and Cargo (Dec 18; design T1012 D3, plan T1009 stage B5).** On Combat and Cargo it gives way last
(1.8), because the view's other blocks repeat what the log or the game's tables say and this one is the game's own
word on the next step. With the log's own contract on the view too, landscape has no room for both and this one is
mostly not drawn (Cargo always, Combat sometimes; review T1042); in portrait, the user's layout, it is, but for Cargo with the terminal on (dropped in 4 of 12 crowded scenes). On Now, while it stands, the log card's kind, "Contract 1 of N" button, brief line and estimate
source are not drawn (the design draws none of them); the tracker's view has them. Cargo's "No haul or trade under way" stays under it when the log holds no haul. An objective whose text counts boxes may light "New" at every box **[verify: B0]**. *Who:* the Architect's plan (P.8) and T1035; open to change.

**VW-67. The band's shields, hull and law marks: option A (Dec 18, the user's pick; design T1012 D2, plan T1009 stage B4).** Decoy and
Noise share one cell and the law marks are a row under Speed, so the band keeps its lines. The faces' mark has no tooltip: the
payload carries no text per face and the page formats none. With every face equal no weakest face is named (the lead, Dec 18).

**VW-68. 5.0's parts, set right by the first real recording (Dec 19, T1048).** (1) The system is named once: the game's own name is "Nyx System", so
" system" is added only to a name without the word. (2) The shields' 0 % is red only with their power on and outside NAV: the game takes them to 0 itself in
NAV (3 to 6 s) and with their power off, so red stood on 12,179 of the capture's 30,190 seated frames and now on 129. (3) Travel's two bars show while the
drive spools or calibrates, in NAV, idle or cooling down (1,580 frames, where 51 had them), not in ALIGNING, which is the 0 to 1.6 s before the jump ("Jump starting", with
the clock). "Ready" only with both at 100 %; the words between are "Idle", "Spooling", "Spooled" (spooled, nothing calibrating) and "Calibrating". (4) The server's frame rate turns amber under
10 and red under 5, not 20 and 10: the servers ran at a median of about 13, so 91 % of the frames were marked and now 10 %. A pair the user set stays. [seen: the
capture of Dec 19, 5:37 to 6:26 AM, replayed through the view code before and after.] *Who:* the lead's ruling on T1044's report; the words T1048's, open to change. *Source:*
the brief of T1048; plan T1009 P.7, items 2, 5, 6 and 10.

**VW-69. The band's two rows for 5.0: DOORS under Lights, G-SAFE under Pwr (Dec 19; plan T1049 5.3, stage EP2).** Both are states the rig has no
light for. DOORS is one word, `OPEN` or `UNLOCKED`, amber while the ship is not landed, and no row while the doors are closed and locked: both words together
cost a third line in portrait. G-SAFE lit means in effect now, so it goes dark in a boost, in a quantum jump and with the engines off. **LIMIT, the speed limiter's lamp, is
built and held back** (`views.IFCS_BAND`) until a press of js2 13 in a recording shows the game's reading follow it both ways: no recording holds such a press, and the
reading has changed twice with none [seen]. **A plain `UNLOCKED` on a four-face ship may take a second line in landscape** (the lead, Dec 19): the design had measured the
plain word as `OPEN` only. Portrait keeps its lines in every state [measured on the built page]. *Who:* the user, Dec 19, about 7:45 AM (picture `q3-band-rows.png`,
"Add both (Recommended)") [told]; LIMIT's hold the plan's, kept by the lead. *Turned down:* the two assists as a third row of MODE's cell (the band taller in
every state). *Since T1083 (Dec 19):* both lamps show the pilot's switch, not whether the assist acts now, and LIMIT is drawn: the presses of js2 13 and
js2 16 at 2:14 PM that day showed the stream's `.enabled` follow both ways [seen, the recording]. *Source:* `AGENTS.md`, "The band's DOORS and IFCS rows".

**VW-70. Everything 5.0's telemetry offers, on three pages and in the free lower part of the views (Dec 19; plan T1049).** The user: "i want you to add everything the 5.0
telemetry now offers" [told]. A page each for the ship, for the user's own body and surroundings, and for the game and its server (Ship, Me, Game), drawn in one grammar and picked by
hand, never by themselves; and, because a page needs the mouse, the readings that fit the moment also by themselves in the empty lower part of seven views (Now, Travel, Combat,
Mining, Salvage, Cargo, Mission), where they give way first. The Ship page is one page, not a page for the ship and one for its weapons. Nothing of a view that exists moves or shrinks for
them. A warning lamp is shown as a state, not judged: several light in routine flight [seen, the capture of Dec 19]. *Who:* the user, Dec 19, about 7:45 AM
(`q1-free-space.png`, "Both (Recommended)"; `q2-ship-one-or-two.png`, "One page (Recommended)") [told]. *Turned down:* pages alone; two Ship pages; a raw list of every field in the rig
reference. *Built so far:* the models (stages EM and EV), not the drawing. *Source:* plan T1049 sections 5, 7, 11 and 12 (git-ignored).

**VW-71. A quantum target the log gives as a number is named, and the name is kept (Dec 23; T1109).** The user: "im noticing alot of
times SC Dashboard is showing "An Unamed place" when im heading somewhere in QT or whatever" [told]. The name comes from the log's own
pairs, a sure arrival, or the game's stream, the newest word winning, and stays in `data/places.json` for the sessions after it. On the
first leg of a route with a stop the "To ..." line shows whatever the stream names, which may be the stop, as Travel already did; the feed
and the file wait for the arrival (the Worker's choices, open to change). A place not met on this server yet, set from Nyx and
on the ground by the log's route, reads "a site on Nyx I" (3 of 7 targets of that morning had no name until seconds before the arrival).
*Turned down:* the number on the page; a name from a landing long after the arrival; a name by a number's place in the order of another
server's numbers (the order is nearly the same, the distances are not). *Source:* `AGENTS.md`, "A quantum target given as a number (5.0)".

## 5. The page and its look

**PG-1. "Good and modern": direction B, "Avionics".** Three directions were mocked up as real HTML
in every screen and both orientations. B: Bahnschrift, 1-pixel lines, bracketed panes, segmented
meters, a dark ground, one accent, and status colors always with a shape and a word; the look as built is the page's own stylesheet,
`web/style.css` (BP-16). *Who:* the user, Nov 27 (Claude had recommended B). *Turned down:* A, "Cluster",
and C, "Signal". *Source:* BUILD-HISTORY §15, §11; the mockup, `design/avionics/`.

**PG-2. Nothing under 18 px.** The mockup's labels were 14 px. Tests check the tokens and every
computed size. One exception came later: a forced layout drawn smaller (ST-8). *Who:* Claude's change
to the chosen look; it stood. *Source:* BUILD-HISTORY §11. **A third exception (Dec 12): the settings pop-up**
is drawn smaller, just enough to hold everything without scrolling, never under 12 px (ST-16).

**PG-3. One design system, and a page that does almost nothing.** Colors, type and spacing are
named once, and no view names a color of its own; system fonts, inline icons, no outside resources,
nothing moving at idle, the state pushed over one event stream. *Who:* Claude's design. *Source:*
BUILD-HISTORY §9, §11.

**PG-4. Two layouts, picked by the window's shape.** Landscape (1920x1080) and portrait (1080x1920),
each designed and checked for itself; turning the display in Windows is all the user does. *Who:* the
user, Nov 27 ("depending on my mood"); choosing by the window's shape is Claude's design. **Replaced:**
a landscape-only plan. A setting to force one came later (ST-7). *Source:* BUILD-HISTORY §2, §11,
§15.

**PG-5. Room for what is acted on, not a scale.** Type sizes are set per layout, never by the
window's width, and the numbers acted on are the largest; a view drops its least important blocks to
fit and says how many rows it cut ("+N more", T142, Dec 1). On Now a running countdown more than 3
hours away steps back and the next step leads (`FAR_TIMER_HOURS` in `web/app.js`): a builder's choice,
kept by the user, Dec 2 (OP-4). *Who:* Claude's design; the 3 hours, a builder's, kept by the user,
Dec 2, about 4:32 PM (the recommendation). *Source:* BUILD-HISTORY §11, "Questions
waiting"; [`AGENTS.md`][claude], "The page (stage 3)".

**PG-6. The status strip keeps its names whole.** Two rows below 1554 px (the gear took 54 px of the
old 1500 px edge): from 1500 to 1553 px two rows, nothing cut; with the balance shown, two rows
below 1800 px. No strip text paints past its box (T142). The mockup's icons in the place and ship
cells are not drawn (T142's choice, [`STATE.md`][state], "`strip`"), kept by the user, Dec 2 (OP-4).
*Who:* the user, the two-row rules (Nov 29; Nov 30); the boxes rule, Claude's design; the icons left
out, a builder's choice kept by the user, Dec 2, about 4:32 PM (the recommendation). *Turned down:*
one row, long names cut; one row from 1554 px, the place cut. *Source:* BUILD-HISTORY §15;
[`AGENTS.md`][claude], "The arrangements" and "Known limits and open points".

**PG-7. The side monitor at 100 % scale.** The layouts were designed for 1920x1080; at 125 % the
window is 1536x864. *Who:* the user's plan (Nov 29), carried out on Nov 30, when Windows had put it at
150 %. *Source:* BUILD-HISTORY §15.

**PG-8. No sound.** Browsers block it until someone clicks the page. *Who:* Claude's design.
*Source:* BUILD-HISTORY §11.

**PG-9. Portrait on the side monitor is the layout that must be perfect.** The user runs the
dashboard in portrait on the 15.6" side monitor (1080x1920 at 100 %, the window full screen there),
so every design is made, measured and captured for that page first, with the terminal's band on and
off; landscape (PG-4) is still kept working and checked. A change that looks right only in landscape
is not done. *Who:* the user, Dec 2 (about 4:27 PM): "i use SC Dashboard in portrait mode on the
15.6" side monitor so we need to always make sure our design is perfect for that orientation".
*Source:* this entry; memory `dashboard-preferences`.

The three entries below (PG-10 to PG-12) are the user's choices of the Designer's design for the
dashboard without a game plan (plan T277: up to six picked ores, each with a lowest quality, and a
picked place), made from the design's sheets (portrait 1080x1920 with the terminal's band on, in a
seat) after its confirming review T305, and answered through AskUserQuestion by about 7:24 AM on
Dec 5. Each was the Designer's recommendation. All three are built (T277's stages P4a and P4b, Dec 6). *Source:*
for all three, the filed design, `design/picks/PICKS.md`, with its captures in
`design/picks/captures/`.

**PG-10. Six picked ores as six half cards (Dec 5).** Mining shows every picked ore, up to six, and
keeps its readings list in the user's frame (portrait, the terminal's band on, in a seat): past three
picks the large cards give way to half cards. In landscape with the terminal on, five or six picks still cut
the list, and the tightest region keeps four cards and names the rest on an "Also:" line.
*Why:* measured on the mockups, three large cards and three dense ones cut the
readings list in portrait with the terminal's band on, and in landscape with it on showed three
cards and an "Also:" line. *Who:* the user, Dec 5 (the recommendation). *Turned down:* three large
cards and three dense ones.

**PG-11. The ore picker is a table (Dec 5).** Picking ores is done in a table, sorted by a click on
a column head. *Who:* the user, Dec 5 (the recommendation). *Turned down:* a grid of the ores.

**PG-12. Cards two to a row in a wide region (Dec 5).** Where the view region is wide enough, as in
landscape with the terminal off, the cards stand two to a row, in picked order left to right and
then down, decided by the region's width and never the window's; in portrait a full card is always
one to a row. *Who:* the user, Dec 5 (the recommendation). *Turned down:* one card to a row
everywhere. *Source:* also T277's plan §4.6, "Cards side by side" (git-ignored notes).
**PG-13. Mining's controls outlast the cards' extra lines (Dec 6).** When the Mining view runs out of
room, the picked-ore cards' extra lines (crafts, quality, most-used) give way before the view's controls
block (which rig buttons do what in Mining mode), and the line over the cards is shortened when it holds
no switch. Found by stage P4a's review: in a seat with one target the built cards pushed the controls off
the screen in all four frames, where the page before kept them in portrait (the picks design's S1
ranked the controls to give way first). *Who:* the user, Dec 6, about 7:25 AM (the recommendation). *Turned down:*
the controls giving way first, as that design had it; captures before choosing. *Source:* review
T343 of P4a (`.claude/scbot/notes/P4a-review/`, git-ignored); the picks design, `design/picks/PICKS.md`,
at the tag `dashboard-build-plans`, whose S1 level order changes with it.
*Widened the same day:* the compact contract, the goal pane and the row that holds them give way
before the controls too, which give way at 2.15, just before the readings list. In a seat with one
plan target only that order keeps the controls in all four frames, band on and off. *Who:* the user,
Dec 6, about 8:05 AM (the recommendation, from the Designer's measurements, task T382). *Turned down:*
the controls at 2.45, just after the cards' lines, which keeps them in portrait with the terminal on
only.

*Widened again on Dec 8:* in Mining a control past the sixth gives way at 2.45, after every card line
and before the compact contract, so all eight controls outlast the cards' extra lines (before, 7: right
after the type steps, as in the other views). Found by T368's Worker and measured by task T466: with
one picked ore priced and one not, the tall shape with the terminal off kept six of eight controls at
14 px and both cards' QUALITY lines; now eight at 18 px, the cards giving QUALITY and MOST way.
Landscape changes in one case measured: at Terminus with two priced ores, 1920x1080 with the terminal
off, eight of eight controls at 16 px with MOST dropped, where it was six of eight at 14 px (review
T466, finding F1); the user accepted it (Dec 8, about 4:21 PM: "Accept it"). The other landscape frames
measured keep six at 12 px with every card line gone. *Who:* the user, Dec 8, about 2:47 PM (the
recommendation, through AskUserQuestion: "Yes, all 8 stay"). *Turned down:* 7 as before; 2.16 (just
before the block), which in landscape with the terminal off kept all eight controls and every card line
by dropping the goal and refine panes.

**PG-14. Mining's controls shrink before anything gives way (Dec 6).** When the Mining view runs short
of room, the controls block's text steps down from 18 px toward 12 px before any other line gives
way; the block gives way (PG-13) only if it still does not fit at 12 px. The controls are a
reference the user glances at, not the view's main information, so they are the part drawn smaller.
An exception to PG-2 for this block alone. *Who:* the user, Dec 6, about 8:10 AM: "i like having
controls reference on the panel but if it cant be its normal font size lets just make that part
smaller"; the 12 px floor is theirs. *Turned down:* a 14 px floor (the recommendation) and a 16 px
one. *Widened the same day to every view with a controls block* (the five views that call the one
controls block: the steps come first in each, and the block still gives way at its own level, Travel 5,
Mining 2.15, the others 3): the user spoke of "the controls section" in general; Claude's reading, on
the Designer's and the design review's recommendation (tasks T384, T385), open to the user's change.
*Confirmed by the user* (Dec 6, about 10 AM), told the feed lines are
18 px and asked whether that should be the floor everywhere: keep 12 px, the controls block only. With
`page.controls` on "hide" (ST-11; the page's side, stage DX-P1, `511969a`) the block is not
drawn at all. *Source:* `design/picks/PICKS.md` S1; tasks T384, T385.
*Added Dec 24 (T1139):* **Mining's ground strip on Nyx I costs no block and no line; only the controls' text shrinks for it.** At its old level (4.5) it stood in the place of the readings list's foot, or of the cards' SELL line. *Who:* the lead's brief; the shrinking is this entry's rule.

**PG-15. A view's main words are never cut (Dec 6).** When a view's main words (Travel's destination,
the refinery's station, Now's place, the next step, the current objective) do not fit their line, they
are drawn smaller in the type scale's own steps until whole, then take a second line, and are cut only
past that; short names keep their large size. The rule the user set for the controls block (PG-14)
applied to headings. Found by the user ("it just says Mission ... because the letters are huge": the
Travel destination at 168 px in portrait with the terminal off, with about 460 px empty below it),
then measured by survey T389 and reviewed by an Architect, task T390. *Who:* the user, Dec 6, about
11:05 AM (the recommendation). *Turned down:* one smaller fixed size on up to two lines; the large size
wrapping onto more lines. *Chosen from the Designer's captures* (task T396, reviewed; the user, Dec 6,
about 12:15 PM, both the recommendations): in portrait, Travel's clock sits under the destination, so
the name has the pane's full width (landscape keeps it beside the name); and a name starts no larger
than the 4xl step (112 px in portrait with the terminal off, 92 px elsewhere). *Turned down:* the clock
beside the name in portrait; names starting at 5xl (168 / 136 px). *Source:* `.claude/scbot/notes/T390/` (git-ignored).
Combat's ship name follows the same rule in smaller steps, down to 21 px (24 in portrait with the
terminal off), then a third line, so the game's longest ship name is drawn whole (font plan ruling after
stage W2, TY-R15; Claude's design, open to the user's change).

**PG-16. A kind of card line leaves every card at once (Dec 5).** A picked-ore card's extra lines
are kinds, SELL, FOUND, CRAFTS, QUALITY and MOST: when room runs short a kind is dropped from every
card at once, MOST first and SELL last, and put back as one run, so all the cards show the same lines.
*Who:* Claude's design (plan T277 round 5), open to change. *Source:* [`AGENTS.md`][claude], "The page",
its part on the dashboard without a game plan.

**PG-17. Half cards are for picks only: picked ores, picked goods and picked blueprints (Dec 5; widened Dec 9 and Dec 10).** Only
picked ores, four to six of them, are drawn as half cards, and a half card carries SELL, FOUND and
CRAFTS; a plan's targets and a place's ores keep full cards. *Who:* Claude's design (plan T277 round
5), open to change. *Widened on Dec 9, by the user (VW-41):* picked goods on Cargo too. One to three
picked goods are full cards; four to six are half cards, two to a row, and three to a row where the
view is 1500 px wide or more. A goods card's lines are kinds, as PG-16 has them for ores: when room
runs short BUY HERE and SELL HERE leave every card first, then the estimate for a full grid, then
BUY AT, then SELL AT; the first card's name and margin stay. *Widened on Dec 10:* picked
blueprints are the third kind. Crafting draws one or two picked blueprints as full cards and **three
or four as half cards**, two to a row and, in a region of 1,500 px or more, four in a row. Four full
cards fit no portrait region. On a half card the found and refinery lines stand under their need
instead of beside it, and the needs' column heads are left out. *Who (Dec 10):* the Designer's
choice (D1 of the Crafting design), adopted when the build was briefed (task T580); open to change.
Built in AC3 part V (`23254b0`). *Turned down:* the goods as rows of a small table.

**PG-18. The place chooser groups by planet (Dec 5).** Per system, a planet with its moons in orbit
order, then "Belts and bases" last, as the chosen capture draws it. It cost a stage, PG: each spot's
planet and each system's planets and moons are written into `ores.json` from the game's star map.
*Who:* Claude's design (plan T277 round 5b), open to change; the plan records it as a notice for
the user, with the other option; no record shows it was given or answered. *Turned down:* a head for every moon, as the plan's older
example had it.

**PG-19. On Cargo the contract card's title is the last thing to give way (Dec 9).** Until now the
contract card's title never gave way on any view. On Cargo it is a unit of the fit with the lowest
level of the view (1.9): it goes after the card's other objectives, and only where nothing else is
left. In the design's 432 measured frames that is one frame: the fullest haul (16 stops, an
objective of 300 characters) in landscape with the terminal's band and the hand-pick bar. The
current objective, the stop under way and the grid's answer stay, and so does the card's contract
line, whose number the stop list's tags refer to. On every other view the card is unchanged. *Why:*
at its fullest the built card was 38 px taller than that region, and the view scrolled. *Who:* the
Designer's choice (D8 of the Cargo design, its fix round 1), told to the user with the design's two
questions on Dec 9; no objection. *Turned down:* a view that scrolls (the first draft); taking the
card's count line instead (the pay estimate's source would go with it). *Built:* stage CG2.
*Source:* `design/updates/cargo/CARGO.md`, "The order of giving way"; review T500.

**PG-20. A box can be dismissed with an x, and stays hidden until it changes (Dec 9).** Alerts and
warnings, the pop-up message (the toast) and the plan note each carry a small x. A dismissed box is
hidden while the same thing still holds and shows again when it changes or comes back later; nothing
new is ever hidden. "The same thing" is worked out by the service: for an alert its occurrence and
what its one-line form shows (level, kind, title; for a missing device also which devices), for the
plan note its text, unbroken. The dismissed boxes are kept by the service in `data/state.json`, so a
reload, a restart and a second window all agree. The band's "+N more" line, the "No connection"
banner and notes that belong to one screen have no x. At rest the x is a plain gray glyph, its cell
drawn only under the mouse. *Why:* the user's request: "a small x or something in the upper right
hand corner" of the boxes that appear on the page. *Who:* the user, Dec 9: about 7:18 AM, which
boxes (all three kinds offered) and how long (until it changes, the recommendation); about 7:42 AM,
no x on notes that belong to one screen, such as the Contracts screen's "The contract table is
missing" and the rig reference's notices about its list (the recommendation); about 8:36 AM, the
plain gray x at rest (option A of the design, stage DX-D, the Designer's pick). *Claude's design,
open to the user's change:* no x on the "No connection" banner (it stands where stale figures would
show), on "+N more" (it stands for alerts not read yet) or on the fit note; no undo. *Turned down:*
the x in a 1 px frame at rest (the design's option B); the other answers the lead offered for how
long (the plan's notes do not record them); by the design, the state kept in the page. *Built:*
the service's side, stage DX-S (on `main` Dec 9, `8403657`: every alert's key, the plan
note's key, `POST /api/dismiss`, the user block's `dismissed`), and the page's x, stage DX-P2
(`84b3dea`). *The Designer's choices, open to change:* the x in the box's top-right corner, above a
full alert's title; the toast 20 px wider with its x, so its words keep their lines; a line alert's
title ending 20 px sooner for the x's room. *Source:* plan DX (`.claude/scbot/notes/DX/PLAN.md` §4 and §5, and its `RULINGS.md`,
git-ignored); the design, `data/design/dx/DISMISS.md` (git-ignored); VW-6 (the alert band);
[`STATE.md`][state], `POST /api/dismiss`.

**PG-21. Best spots per ore: the spot list (design option B), and the word GRADE (Dec 9).** The user asked
(about 10:46 AM) for each ore's top three spots in the ore table and on Mining's picked-ore cards, each spot
with its share, its quality odds, the nearest refinery with its bonus, and where the ore sells best; at about
1:10 PM they chose option B of the design: one new element, a three-row list
(spot, system, share, odds, nearest refinery, distance, bonus) under a head "BEST SPOTS · 3 of 12 · GRADE
553-1000"; on a card it stands under the facts in FOUND's place and gives way at FOUND's level (2.7); in the
table it opens under one row at a time, by a click on the ore's name. Option A (three lines on every card and
table row) was not chosen: only B gives each spot its own refinery and odds, and the table keeps two more rows
in sight. The quality line is called **GRADE**: QUALITY is taken by the crafting line ("moves Integrity,
Cooling"). "Sells best" is the SELL line and the table's Best price as built; no second one. A half card (four
to six picks) has the design's compact BEST line in FOUND's place instead of the list. *As built (T536):* the
list is drawn whether or not the ore is in the place's mix (the design's recommendation); with no list to draw
(a null block, no spot, or a payload from before T534) a card keeps FOUND as before, and a table row has no
chevron. In the table the list stands under the row's second line and above LOWEST, as the design draws it (a
hook of its own, `under`; the contract table's `lines` stand before the second line). *Built:* the model by
T534 (`scdash/bestspots.py`, VW-42, VW-43), the page by T536 (`web/app.js`, `web/style.css`, tests
`tests/test_page_bestspots.py`). Not yet seen on the side monitor. *Turned down:* the spot list
outlasting CRAFTS (level 2.55): it kept the list in no new frame of the user's own, and cost CRAFTS
too, because the list is four lines high and the kinds are one run. *Source:* the design and its captures,
`design/bestspots/`; [`STATE.md`][state], "Best spots".

**PG-22. Each ore's mining modules: the MODULES ladder under SELL (design option B), at 2.75 (Dec 9).**
The user asked (through T544) for "a small 'recommended modules' area" beside an ore's best spots: which two
modules to fit to the Golem's Pitman laser, and what to change to when a rock reads impossible. The model
(T544 stage M, `ac73f69`) sends the block with no words; the Designer (T549) drew two options on the built
page, and at about 3:35 PM the user chose **A, "across"**: one line across a full Mining card, under the two
columns and above the spot list, `MODULES Rieger-C3 + Rieger-C3 · if impossible: Overrun + Overrun ×1.4 ·
Surge + Surge [FIRED] ×2.5`. With it, as the design recommended: the level **2.65** (the line gives way just
after the spot list and before CRAFTS); whole rungs leave when the width runs out, the last first, and the
default pair is never cut; the label MODULES; a boxed FIRED tag after a fired module, none for an always-on
one; the ratio as "×1.4" with its meaning in the title; twin pairs written out; half cards with the default
pair alone (the rungs in the title); the gadget (the Sabir) in the title only; in the ore table the line under
an open row's spot list; a hand or ROC ore "None mined by hand" or "None mined with a ROC", an unknown block
"?". Not chosen: **B, "ladder"** (in the first column under SELL, a line per rung, at 2.75: free beside a full
second column, but three lines, and wrapped in a two-card row). Built by T552 (`app.js`, `style.css`,
`tests/test_page_modules.py`). Measured with the model's first ore picked alone, the line costs the controls'
type in the two frames with the terminal on (18 to 12 px in portrait, 16 to 12 in landscape, every card line
kept); the design's own table, on invented picks, had it costing nothing in portrait with the terminal.
**Amended at about 6:15 PM: the user switched to B, "ladder"**, because of that measured cost in their own frame
(portrait with the terminal on, one ore picked: the controls' type 18 to 12 px; landscape with the terminal
on: 16 to 12), and B was offered as costing nothing in any frame. Built by T559: on a full card the first
column's last line, under SELL, the set on its line and each rung on a line of its own ("if impossible", then
"then"), at **2.75** (after QUALITY, before the spot list); a rung too long for the column wraps between words,
never inside a name, tag or figure. Half cards (the set alone), the open row (the line form), the words, the
FIRED tag, the title and the hand, ROC, unknown and older-payload cases stay as A built them. Measured by the
build's test (`test_11`, the model's blocks and the design's two-rung ones): in the four frames with one pick
and with two, the controls' type and every other card line are the same with the key as without it. The
price: the ladder shows in fewer frames than A's line did (with one pick in portrait with the terminal on, and
the set on half cards with four picks in portrait with the terminal off; with two picks in portrait with the
terminal off the spot list stays while the ladder gives way). Not yet seen on the side monitor.
*Turned down:* the label FIT (it lines up with SELL but says less; MODULES starts 6 to 7 px further
right); "1.4× mass" on the line (five more characters a rung); "2× Rieger-C3" for a twin pair (a
second "×" beside the ratio); FIRED as a plain capital word (it reads as a label) or in brackets.
*Source:* the design and its captures, `design/modules/`; [`STATE.md`][state], "Mining modules".

**PG-23. The MODULES rule follows the user's mining ship: the MOLE's turret 1, Rieger-C3 + Focus III (Dec 9).**
At about 7:10 PM the user, who had made an Argo MOLE their mining ship (flown alone from the pilot seat with one
laser; the Golem Teach's Special stays in the fleet), asked to rebuild the MODULES line for it: its head, their
new default pair, Rieger-C3 + Focus III, and what to change to when a rock reads impossible, two Rieger-C3 first
because they carry the spare. So `reference/mining.hand.json` names the laser on the MOLE's turret 1, the
Hofstede-S2 (`Mining_Laser_SHIN_Hofstede_S2`: fracture 4,060, resistance -30 %, window +60 %, optimal rate
+20 %, two module slots [game]), the default Rieger-C3 + Focus III, and two rungs (T564): two Rieger-C3, which
break a rock 1.32 times as heavy on every ore (power 1.25 against 0.95; neither module moves the resistance),
then two Surge, fired, 1.89 to 2.52 times. The second rung is the figures' choice among the three pairs the
old rule had: on this laser two Overrun never break a heavier rock than two Rieger-C3 (0.88 to 1.32 times the
default: the laser's own -30 % leaves them little resistance to take), and Rieger-C3 + Surge (1.58 to 1.86
times) is passed by two Surge on every ore; the user carries four Surge. The Sabir note's rule is unchanged
(named where the laser keeps under a quarter of its power), and it shows on no ore with the Hofstede-S2, since
its -30 % resistance keeps 46 % or more of the power on every ore (the lead's call). The page is unchanged: the
model sends the same block with other pairs. Which turret's laser the pilot seat fires is not in the records
[verify]; the line is for the laser the user mines with, turret 1's. *Source:* `reference/mining.hand.json`;
the root `AGENTS.md`, section 11; [`STATE.md`][state], "Mining modules".

**PG-24. The MODULES rule follows the Prospector: the Hofstede-S1, one Rieger-C3, then a Surge, fired (Dec 10).**
On Dec 10 the user pledged a MISC Prospector to replace the MOLE, whose pilot could fire none of its three
lasers (the user mines only from the pilot seat; root `AGENTS.md` §11). The Prospector's mining mount takes a
size-1 head only [game], and every such head but the Helix I and the Impact I has one module slot or none, so
the pair of PG-23 no longer fits. At about 9:45 AM the user chose the **Hofstede-S1 with one Rieger-C3**
(T570's recommendation). They then asked about the Helix I, which keeps two slots and has the most power, and
turned it down for its range: its full power reaches only 15 m (its range ends at 45 m), where the
Hofstede-S1's reaches 45 m (its range ends at 135 m) [game: the heads' records]. So `reference/mining.hand.json`
names `Mining_Laser_SHIN_Hofstede_S1` (fracture 2,600, resistance -30 %, window +60 %, optimal rate +20 %,
one module slot [game]), the default one Rieger-C3, and one rung (T571): a Surge, fired, in the Rieger-C3's
place, which breaks a rock 1.20 to 1.41 times as heavy. The rung is the user's (they carry Surges and Sabirs
aboard, the Rieger-C3 waiting in storage for a heavy rock) and the figures': on this laser a fired Surge
reaches further than any other of the 29 modules in the one slot, on every ore; an always-on Overrun or
Deluge reaches a little further than the Rieger-C3 on a few ores (up to 1.05 and 1.08 times), never as far as
the Surge. Whether a module can be changed in the field has not been checked, in the records or in play
[verify]. A set in the hand file now names one module for each of the laser's slots (the build already
checked that), and the model (`scdash/modules.py`) reads one or two names, every rung the size of the
default. The page is unchanged: it draws a set of one name as it draws a pair ("Rieger-C3"; "Surge" with its
FIRED tag). The Sabir rule is unchanged and names no ore: the S1's -30 % resistance is the S2's. The
Prospector is pledged and not yet claimed in game, and the head is chosen and not yet bought (both Dec 10).
Later that day the user bought both heads and fits the Helix I first (PG-25); this rule was the one the hand
file kept for a switch back to the Hofstede-S1.
*Source:* `reference/mining.hand.json`; the root `AGENTS.md`, section 11; [`STATE.md`][state], "Mining
modules"; T570's research (`.claude/scbot/notes/T570/NOTES.md`, git-ignored). **Superseded Dec 10 by PG-26.**

**PG-25. The MODULES rule follows the head fitted now: the Helix I first, Rieger-C3 + Focus III, the Hofstede-S1's
rule kept for a switch back (Dec 10).** At 11:24 AM on Dec 10 the user bought both size-1 heads at Shubin
Interstellar in New Babbage, the Helix I for 58,000 and the Hofstede-S1 for 12,750 [seen: `Game.log`, both
purchases answered "Success"], to try both, and asked to start with the Helix I fitted with a Rieger-C3 and a
Focus III, a spare Rieger-C3 aboard [told, about 11:30 AM]. The fitting is their plan: neither it nor the
Prospector's claim is in the log yet. So `reference/mining.hand.json` keeps a rule for each head they own, under
`rules`, and `laser` picks the fitted one (T572): a switch between the two heads changes that one field, and
each build checks the rule of the head not fitted against that head's own record (its slots), so a switch is
always to a rule a build has taken. The Helix I (`Mining_Laser_THCN_Helix_S1`: fracture 3,900, resistance
-30 %, window -40 %, two module slots [game]) takes the user's ladder, the shape of PG-23: Rieger-C3 + Focus III
by default; two Rieger-C3 when a rock reads impossible (the spare in the Focus III's place), which break a rock
1.32 times as heavy on every ore; then two Surge, fired, 1.89 to 2.52 times. On the figures two Surge also reach
further than the other pairs of the old rule (Rieger-C3 + Surge, two Overrun, two Rieger-C3) on every ore. With
the default the Helix I reaches the target mass, 12,000, on 23 of the 26 ship ores, against 13 for the
Hofstede-S1's Rieger-C3 (computed, unproven in play: PLAN 4.1). The catch is the one PG-24 turned it down for:
that power holds only within 15 m of the rock (its range ends at 45 m) [game], and the user is wary of that
distance; the table assumes full power. PG-24's rule for the Hofstede-S1 (one Rieger-C3, then a Surge, fired)
was the one `rules` kept for a switch back. The Sabir rule is unchanged and names no ore: both heads have the
S2's -30 % resistance. The model and the page are unchanged: they read and draw a set of two names as before
PG-24. *Source:* `reference/mining.hand.json`; the root `AGENTS.md`, section 11; [`STATE.md`][state], "Mining
modules"; T570's research (`.claude/scbot/notes/T570/NOTES.md`, git-ignored). **Superseded Dec 10 by PG-26**:
the `laser` + `rules` shape of the hand file stays.

**PG-26. The MODULES rule follows the Golem Teach's Special again: the Pitman, Rieger-C3 + Focus III (Dec 10).**
At about 12:45 PM on Dec 10 the user, who had taken the Prospector to Wala and tried to mine a little, turned it
down ("its not for me either") and went back to the Golem Teach's Special, to get better with it; they will melt
the MOLE and the Prospector on Dec 11, and kept every part they bought [told]. So `reference/mining.hand.json`
names the Golem's Pitman (`Mining_Laser_DRAK_Golem_S1`: fracture 3,900, resistance +25 %, window +40 %, optimal
rate -40 %, two module slots [game]) and keeps its rule alone (T573): no ship the user keeps can fit the Helix I
or the Hofstede-S1, and the Pitman cannot be swapped (the user, Nov 22). The rule is the user's ladder of PG-23
and PG-25: Rieger-C3 + Focus III by default, the pair on the Golem since about 7:10 PM on Dec 9 [told, and seen
in a capture]; two Rieger-C3 when a rock reads impossible, 1.32 times as heavy on every ore; then two Surge,
fired, 1.89 to 13.95 times. With the default the Pitman reaches the target mass, 12,000, on 14 of the 26 ship
ores (computed, unproven in play: PLAN 4.1). Its +25 % resistance makes the Sabir note show again, on the four
ores where the laser keeps under a quarter of its power: Lindinium, Quantainium, Riccite and Savrilium (3.45 to
12.12 times). The hand file keeps PG-25's shape, `laser` and `rules`, so a later head is one rule and one field.
The model and the page are unchanged. *Source:* `reference/mining.hand.json`; the root `AGENTS.md`, section 11;
[`STATE.md`][state], "Mining modules". **Its default and rungs superseded Dec 12 by PG-28** (two Rieger-C3).

**PG-27. The Designers' smaller choices behind the built views (Dec 5 to Dec 10; open to change).**
Choices the feature designs made that the user was not asked about, built as drawn. On Mining's
picked-ore cards: a crowd figure's date stands right after the figure and the place after it is what a
clamp cuts, so a cut never takes a date; the cards of one row line up (a subgrid of three rows per card);
four to six half cards stand three to a row where the view region is 1,500 px or wider; a card's label
column is a floor of four and a half label sizes that grows with a longer label (a fixed 76 px let
QUALITY paint past its box, review T343's finding F-dt). On Now, a line with several dated figures dates
each one when their dates differ, and puts one date at the end only when all share it. On Idle's "Last
known" block: "Cut short <time>" in amber with the warning mark; the head's time only when the session
was cut short (a clean quit's time is in the hello line); no other mark for a value from another day
(the date is the mark). On the Contracts view: the title is never a lead (clamped to two lines on the
card); reputation, blueprints and partial pay stand on the tracker only (the block on other views would
grow by two lines); ended rows are counted one by one at 8.5 before their group goes at 8. On Combat:
with no contract, the picked families' cards stand above the tally, as a contract does; the caution band
flows in landscape, short lines sharing a row (two to a row there ran over in two frames); the contract
table's bar takes two rows, Back ending the first (last in the bar it wrapped to a third row in
portrait, about 52 px of table rows). *Why:* each is the reason given beside it. *Who:* the Designers of
the picks (T296, T306, T382, T384), idle (T543), tracker (T410, T421) and combat (T470, T479) designs;
Claude's design, open to the user's change. *Turned down:* on the tracker, a model limit of seven held
rows (ruling U73 keeps 8 and the page counts what does not fit), and the leading title as a lead (it took
three lines and a held row in portrait with the terminal). *Source:* the feature designs, now in the
repo's history at the tag `dashboard-build-plans` (`design/picks/`, `design/idle/`,
`design/updates/tracker/`, `design/updates/combat/`); [`AGENTS.md`][claude], "The page".

**PG-28. Two Rieger-C3 again, the user's ladder for every ore, and a tool for every rock class (Dec 12).**
On Dec 12 the user wrote: "my default loadout on golem is 2 x rieger-3's and that worked really really well for
iron ... i had zero damage on the golem throughout the entire mining for iron", and asked for a recommended loadout
under every ore, on the game plan page and in the dashboard's data (plan T657). Their answers to the plan's four
questions (about 11:30 AM) [told] set the rest. So `reference/mining.hand.json` (built by T660):
- **The default is two Rieger-C3** on every ship ore of the Golem Teach's Special's Pitman; PG-26's Rieger-C3 +
  Focus III is superseded.
- **The rungs, when a rock reads impossible:** two Overrun (crafted, always on; the user holds the blueprint),
  listed only where they reach further than the fitted pair (8 ores, 1.04 to 1.38 times); then two Surge, fired, on
  all 26 (1.44 to 2.46 times on the 22 others). "Times" is how much heavier a rock a set breaks than the fitted
  pair, as before.
- **The four hardest ores** (Lindinium, Quantainium, Riccite and Savrilium, where the laser alone keeps under a
  quarter of its power): the user fits two Overrun "just for those 4 rocks on that specific trip out", so the rule
  has an optional `trip` (`{"modules", "under"}`), and on those ores `setup` is that pair and the entry's `trip` is
  true; the Surge rung is measured against it (1.49 to 1.66 times).
- **The Sabir is the last resort, never first:** "i really hate having to get out and put a sabir on a rock". It
  stays named on the four hardest ores, and its ratio is now the last rung (two Surge, fired) with the Sabir on the
  rock, over the fitted pair (2.87 to 3.10 times; the gadget's `with` names the rung). Claude's choice of measure:
  the Sabir over the fitted Overruns alone is under the Surge rung on Lindinium (1.44 against 1.66), which would
  make a last resort weaker than the rung before it.
- **`tools`**, one per rock class [game, read by T660]: the ship's Pitman; for ground-vehicle rocks the ATLS GEO,
  whose Lawson Mining Laser (fracture 0.8, resistance -40 %, instability +30 %, window +40 %) has no module port a
  player can use, with the "ATLS GEO Module" cutting its fracture beam to 15 % for small rocks; for hand rocks the
  Pyro RYT Multi-Tool with the OreBit Mining Attachment (mining beam 0.1; the OreBit fits its `module_attach` port).
  `hand_first` is "hand": the user always carries the multi-tool, and the suit must be carried in a ship ("if
  something can be mined with the orebit i would prefer that"); the ATLS GEO at low power is listed beside it. No
  record says which tool breaks which small rock: no small rock has a mass.
- **`flown`**: the user's own reports per ship ore, Iron's first ("Mined at Adir with two Rieger-C3: no damage to
  the Golem."), a report and never a proof of the reach scale (`mass_proven` stays false).
- Every hand or vehicle ore's entry gains `modes` (Carinite both).

The dashboard's MODULES line shows the new pairs with no change to its code (its rung titles read "against two
Overrun" on the four hardest); its words for a vehicle ore are stage W's (plan T657 5.5). Stage W (T668, the user's
yes to Q3 about 11:30 AM): a vehicle ore's line reads "None mined with the ATLS GEO", and a hand ore's title "Mined
by hand (the Multi-Tool with the OreBit), or with the ATLS GEO at reduced power: no module applies", the name from
the block's `tool` (the table's `tools.vehicle.name`; for a hand ore whenever `tools.vehicle` has a `low_power`,
whatever `hand_first` says, the user's words "list both and indicate the atls geo at low power can do it along with
the orebit hand thing", where plan 5.5 gave it only with `hand_first` "vehicle"), and the Sabir's title names it the
last resort with the set its `with` names ("Last resort: a Sabir on the rock, with Surge + Surge fired, breaks a rock
2.9 times as heavy."). *Source:*
`reference/mining.hand.json`; plan T657 (`.claude/scbot/notes/T657/PLAN.md`, git-ignored); [`STATE.md`][state],
"Mining modules". **Its default superseded Dec 19 by PG-36** (Rieger-C3 + Focus III; the two Rieger-C3 are its
first rung); the trip pair, the Sabir, the tools and `flown` stand.

**PG-28, amended Dec 13: Overrun + Deluge, the pair the user crafts, and no rung under 1.05.** On Dec 13, at
about 9:45 AM, on T686's finding that two Deluge reach further than two Overrun on the eight rung ores, the user
chose the module pair to craft for the Golem Teach's Special's crafted Pitman: one Overrun and one Deluge, not two
Overrun and not two Deluge [told]. At about 9:54 AM they answered that the trip set follows the modules crafted:
"Yes, Overrun + Deluge" [told]. So the Pitman's rule in `reference/mining.hand.json` has `harder` [Overrun +
Deluge, two Surge] and `trip` Overrun + Deluge (T689). The mixed pair's reach [worked out, the model not proven in
play] lies between two Overrun's and two Deluge's on every ship ore but Lindinium, where it is the furthest of the
three (2.09 times two Rieger-C3's, against 2.08 and 2.03); on the eight rung ores it breaks a rock 1.11 to 1.43
times as heavy as two Rieger-C3 (two Overrun: 1.04 to 1.38); on Quantainium, Riccite and Savrilium it reaches 0.96
to 0.97 times what two Overrun did, the decision's cost on the trip. Over the trip pair, two Surge, fired, now
break 1.55 to 1.65 times as heavy, and the Sabir on top 2.86 to 3.22. In the same change, Claude's choice (T689's
lead): `build_reference.py` lists a rung only when its ratio over the fitted set, as the table rounds it, is 1.05
or more (`MINING_RUNG_MIN`). Without it Laranite would list Overrun + Deluge at x1.0025, which the page, printing
the ratio to one decimal, words "1.0 times as heavy": a gain under 5 % is noise in a reach not proven in play. It
leaves out that rung alone; under the old rule it would have left out Taranite's two Overrun (1.04). *Source:*
`.claude/scbot/notes/T689/` (git-ignored: the figures, and the same formulas coded apart, `indep.py`).


**PG-29. A key press is keycaps with the device's icon, on a line under the job (Dec 14).** Beside
a rig control's job the page shows every other input the game holds for that action: one cap per
key, a "+" between a modifier and its key, the device's icon before them (controller, keyboard,
mouse), and the press's own word after them when it has one (tap, hold, hold 0.5 s). The line
sits under the job, right-aligned, at the controls block's own type size, so it steps down with
the block to the 12 px floor (PG-14). A key the user changed has filled caps, then "was" and the
game's key in dashed caps; a key the user removed is the dashed caps and "removed"; a key two
rows share has its word boxed and in capitals, since the word is what tells them apart. No color
carries any of it. A row with no other input is the row as it was. *Who:* the user, Dec 14,
10:40 AM, from the Designer's captures (T788, `dashboard/data/design/keys/`): design A of three.
*Turned down:* B, the same line in words with the device as a capital word (at 12 px the keys
melt into the names); C, the caps on the job's own line (least room, but the jobs no longer line
up); a struck-through old key (a struck "C" read as a currency sign). *Built* in stage P1 (plan
T781 §4.11, KY-V1 to KY-V8).

**PG-30. On a crowded view the keys and the keyboard-only list give way first (Dec 14).** The keys
are a reference the user looks up, so they never cost a view anything of its own. In the controls
block the order is: the keyboard-only list's rows, last first (they go before the block's text
steps down: the rig reference holds the list); the type steps, 18 to 12 px (PG-14); the rows past
the sixth (on Mining they keep PG-13's place); then every key line at once, and the head says
"keys in the rig reference". Only then does anything of the view's own give way. Never one row's
key alone: a row without its key would read as a row that has none. The list is not drawn while
the keys are dropped, and its heading never stands over no row. *Who:* the user, Dec 14, 10:40 AM,
the Designer's recommendation on both points. *Its cost, as built:* on the built page, in the crowded scenes of `tests/test_page_keys.py` at the design's regions (Dec 14,
headless), the keys are dropped on Mining in all four shapes, on Cargo in portrait and in landscape with
the terminal on, and on Combat in landscape with the terminal on; they stay on Travel and Salvage in
every shape, on Combat in portrait (at 12 px with the terminal on) and in landscape with the terminal
off, and on Cargo in landscape with the terminal off. The keyboard-only list showed only on Salvage. *The levels* are the Architect's (T791), because the Designer's one number for the
keys (6.9) sat under blocks Travel and Salvage already had above it: the list's rows 8.5, the type
steps 8 as before, a keyed block's rows past the sixth 7.95, the keys 7.9; a block that draws no
key keeps its rows at 7. So on Travel and Salvage a keyed block's rows past the sixth go before
"Your stops there", "On arrival" and "Sell", where an unkeyed block's go after them. *Turned down:*
the keys first of all (today's view exactly, keys only in spare room: Travel and Combat in
portrait would show none); keys kept at the cost of a view's own lines. Plan T781 §4.11, KY-V9 to
KY-V15.

**PG-31. One order of the devices everywhere: controller, keyboard, mouse (Dec 14).** In a strip
row, in the keyboard-only list, in the hands block, on the rig reference's pages and in Find, the
inputs of one action are drawn in that order. One order the eye learns; the hands block is the
surface seen most and leads with the controller. *Who:* the user, Dec 14, 10:40 AM, the
Designer's recommendation. *Its cost:* a strip row reads the controller's button before the
keyboard's key. The words for the controller are the Xbox controller's (LB, RB, LT, RT, View,
Menu), made by the list's builder, not by the page. Plan T781 §4.3, KY-V2.

**PG-32. Now shows the game's own place while the stream is fresh, and whose law applies there** (Dec 18, plan T1009 stage B7,
design T1012 D5). The stream's place wins over the log's when they differ (the log's is not drawn). A place picked by
hand keeps its block, with no law line (the brief). With no place from the log and none picked, the stream's place is drawn
instead of "Place not known" (the lead, Dec 18, on T1036's question). The name keeps the lead's two lines, so a 48-character name
takes the next smaller size on two lines; the design's drawing, made with no fit, had it at the largest size on
three. Built and tested headless; not seen on the side monitor, nor with a real 5.0 stream.

**PG-33. The game's stream raises alerts, in the boxes the page has (Dec 19; plan T1049 5.4, stage EA).** Ten readings light one: blood oxygen, health, body temperature,
hunger, thirst, radiation, intoxication, hydrogen, quantum fuel and an incoming missile. The limits are one table, `readouts.LIMITS`: CIG's catalog's where it has them;
hunger's and thirst's (25 and 10 percent) and hydrogen's red (10 percent) are ours. Each waits three seconds, the missile none. **The missile is first among the
stream's** (the lead, Dec 19): the page draws three alerts. **A dismissed warning is forgotten once its reading is good again** (the lead, Dec 19, an amendment to the plan): its key
names no occurrence, so one click on the x would otherwise have hidden that warning for good, restarts included. It keeps PG-20: the box shows again when it comes back, and at red when it was
dismissed at amber; a stale or missing reading forgets nothing. On by default; `alerts.stream` false takes them out, and a value that cannot be used means off. No alert from
any other warning lamp, from an open door or from G-safe. Thirst is the first seen lit: 11:12 AM on Dec 19, amber, at 24.7 of 100, gone when the user drank [seen]. *Who:* the missile's, the user, Dec 19, about 9:30 AM ("Keep it"; TM-18
has the trail); the rest the plan's (Architect, T1049) under the user's "everything", open to change. *Source:* `STATE.md`, "Alert".

**PG-34. Three status pages, picked by hand: Ship, Me, Game (Dec 19; plan T1049, stage EP1; the look T1050).** Ship is one page
(flight, doors, power, warning lamps, assists, weapons, settings), Me has the vitals, the surroundings and the seat, Game the frame
times, the network and the server. In the user's frame (portrait, the terminal off) Ship shows all its 62 to 69 cells; smaller
frames drop Settings, then Weapons, Assists, Warning lamps and Power, and say so. A weapon has the game's own name; one too
long for its column ends in an ellipsis, whole in the tooltip. *Who:* one Ship page and the readings both on pages and in
the views' free space, the user, Dec 19, about 7:45 AM (the dialog); the rest the plan's and the design's (T1049, T1050), open to
change. *Source:* `AGENTS.md`, "The status pages".

**PG-35. The game's readings in the free lower part of seven live views (Dec 19; plan T1049 stage EP3).** In a seat Flight and Doors
(Combat: Weapons, Warning lamps, Flight, Doors), on foot Vitals and Surroundings. They are the first thing the fit gives up and cost the
view nothing, with one exception: an empty view's words give up their stretch, since the picture the user chose shows the blocks between
jobs. Now's notes and other timers keep the foot, the readings above them. A block that went comes back only with 48 px to spare. *Who:* both
places, pages and free space, the user, Dec 19, about 7:45 AM; the rules the plan's (T1049 5.5) and the lead's, open to change. *Source:*
`AGENTS.md`, "The free space of the live views".

**PG-36. Rieger-C3 + Focus III again, the second Rieger-C3 aboard for heavy rocks (Dec 19).** On Dec 19, at about 12:35 PM, after a
morning of test rocks on Nyx I, the user chose Rieger-C3 + Focus III as the default on the Golem Teach's Special's Pitman in place
of PG-28's two Rieger-C3: "with the mining tests ive done, the 2 x reiger-c3s might be too powerful" [told, the dialog]. They had
fired with the power lever at rest, the laser's 20 % floor [told; seen in the force feedback service's traces: 31 firings, the
median 2.4 s], so it was the lowest power that was too much for a small rock. The new pair has 0.76 of the power at every lever
position and a green window 1.41 times as wide [worked out from the records]. So the Pitman's rule in
`reference/mining.hand.json` (T1073) has `default` Rieger-C3 + Focus III and `harder` [two Rieger-C3, the spare in the Focus III's
place; Overrun + Deluge; two Surge, fired]; `trip` and the gadget are PG-28's, and the four hardest ores read as before. On the 22
others two Rieger-C3 break a rock 1.32 times as heavy as the default, two Surge 1.89 to 3.24 times, and on eight of them Overrun +
Deluge 1.45 to 1.88 times; with the default the Pitman reaches the target mass, 12,000, on 14 of the 26 ship ores [worked out, the
reach not proven in play: PLAN T544 4.1]. **Taranite and Hephaestanite have sets of their own since Dec 21 (PG-38).**
- **PG-28's floor on a rung, amended (the lead's yes, Dec 19):** a rung must reach `MINING_RUNG_MIN` (1.05) times as far as the set
  before it on the ladder, the rung listed before it as well as the fitted set. With two Rieger-C3 the first rung, Laranite's
  Overrun + Deluge would stand after them at the same x1.32 (0.25 % further): the noise the floor was made to leave out. It
  leaves out that rung alone.
- **What the page shows:** the MODULES line keeps two rungs, the first always-on one and the last (`scdash/modules.py`,
  `cut_harder`), so it now names the two Rieger-C3 and the two Surge; on those eight ores the Overrun + Deluge between them is in
  the table and not on the line. The pair is not crafted yet. Open to change once it is.
- **The crafted Pitman** (about 9.5 % more power than the record's 3,900) is not in the table. It would move none of the line: one
  factor on the laser leaves every ratio, rung and window as it is, and moves only the masses, which no page shows while
  `mass_proven` is false.

*Who:* the default and the spare aboard, the user; the rest Claude's. *Source:* `reference/mining.hand.json`;
[`STATE.md`][state], "Mining modules"; `.claude/scbot/notes/T1073/` (git-ignored: the same formulas coded apart, `indep.py`).

**PG-37. The page says where a contract is taken (Dec 19; T1071, T1076).** 5.0 hands out 282 contracts at the boards of Nyx I's 25 guild halls, most
of them not in the mobiGlas. A family's row, a picked family's card and a held contract say the hall's board and how far the job lies; the
guild's rank stands beside the company's, its standing beside the job's; a filter "Taken at" (mobiGlas, guild board, notice board). A contract only in the
mobiGlas says nothing. *Who:* the user, Dec 19, about 12:41 PM (contracts and guild missions, on the dashboard before SC Guide); the wording and
the places Claude's, open to change. *Source:* `AGENTS.md`, "Where a contract is taken".

**PG-38. Two Rieger-C3 on Taranite, two Focus III on Hephaestanite (Dec 21).** On Dec 21, at about 8:05 AM, after mining both in
the Golem Teach's Special with PG-36's Rieger-C3 + Focus III, the user: "the golem with reiger+focus is useless for both
hephastinaite (overpowered) and for taranite (underpowered) - note that taranite needs 2 x reiger-3's and hephastinite needs 2 x
focus 3s" [told]. So the Pitman's rule in `reference/mining.hand.json` (T1089) names a set of its own for those two ores,
`by_ore`, and every other ship ore keeps PG-36's default and PG-28's trip set. On an ore it names, the set takes the default's
place and the rungs are measured against it by PG-28's rule (a rung only where it reaches 1.05 times as far as the set before it).
[Worked out from the records, the reach not proven in play: PLAN T544 4.1; the same figures from T1073's second calculation with
`by_ore` added, `.claude/scbot/notes/T1089/indep.py`.]
- **Taranite:** two Rieger-C3 have 1.32 times the power of the default at every lever position, a reach of 13,267 against 10,083
  (now over the target mass, 12,000) and a window of 8.1 % against 11.5 %. If a rock reads impossible: Overrun + Deluge, always on,
  1.11 times as heavy; two Surge, fired, 1.97 times. The two Rieger-C3 rung of PG-36 is the fitted set, so it is gone.
- **Hephaestanite:** two Focus III have 0.76 of the default's power (17,599 against 23,156; Hephaestanite has no resistance, so
  the laser alone reaches 19,500) and a window of 16.9 % against 12.0 %. If a rock reads impossible: two Rieger-C3, 1.73 times
  as heavy; two Surge, fired, 2.49 times.
- **An ore's own set wins over the trip rule:** the user's word for one ore is the most particular rule, so on an ore `by_ore`
  names the trip set is never fitted and `trip` is false (neither ore is one of the four hardest today). The build refuses a
  `by_ore` ore that ores.json does not have or that no ship mines, and a set that is not one module for each of the laser's slots
  or names no module.
- **What the page shows:** the MODULES line and the open row print each ore's `setup` as before; nothing on the page changed.
  Taranite's line names the Overrun + Deluge and the two Surge; Hephaestanite's the two Rieger-C3 and the two Surge.

*Who:* the two sets, the user; the key, its rule against the trip set and the wording, Claude's. *Source:*
`reference/mining.hand.json`; [`STATE.md`][state], "Mining modules"; `.claude/scbot/notes/T1089/` (git-ignored).
*Added Dec 24:* **Copper and Corundum get two Focus III too.** *Who:* the user asked for the correct loadout for the two; this is the lead's recommendation **[inferred: the laser model, not yet tried on either]**. Copper's reach with Rieger-C3 + Focus III is the 23,156 that was too strong on Hephaestanite; with two Focus III it is 17,599 and Corundum's 15,785, both past the 13,267 that breaks Taranite, with the widest window. The first flight with them decides.

**PG-39. Is it light on Nyx I: a word in the strip, a panel with a time line, all the halls (Dec 23; plan T1108).** Nyx I turns once in
148.8 minutes, and the user's jobs there are on foot. *The user's picks, from pictures, Dec 23, 8:43 AM [told]:* the time line (a
bar of one turn from now under each place's words); in a job's view no guild halls, so that Vitals stays; and the button "All
halls", which lists all 25 over the view. *Before that, the same morning [told]:* the word in the strip on every view, with the
panel in Travel, Now and the job's view; and the two buttons that tell the clock what the user sees ("Sun is down", "It is dark").
*Turned down:* the panel as a list of words alone; the strip's word beside the place's name (it cut long names); the three best
halls in a job's view (neither Vitals nor Surroundings had room). *Ours, open to change:*
- in a job's view the large row is that job's site, and the place the user stands at is not said again (the strip has it);
- a job's view with no contract has the three halls, as Travel has: Combat came up by itself on arrival and the halls were gone (the user, Dec 23, about 3:01 PM: "i liked it
  showing the daylight times in all the other places too and then it just compressed" **[told]**). "No halls" is for a job; Vitals still goes first;
- the ground stands beside the town ("Liar's Ford · Desert"), in the panel, All halls (since PG-44 the Daylight section) and the job site's panel, by the game's word for each place, one word for all of a region:
  the user lost the M80 at Stomper's Mine, a forest site ("the turrets can shoot me throiugh trees but i cant shoot them through trees", Dec 23, 4:14 PM **[told]**);
- a hall counts as "in light" in dusk and dawn too, until it is dark;
- a checked clock says "Checked, right to about 3 min"; the service's whole sentence is the text's title (it is too long beside
  the two buttons);
- under a minute an unsure clock says "under 1 min" too, not "about under 1 min".

Where the panel stands, and what gives way for what: `AGENTS.md`, "The daylight clock on the page".

**PG-40. The guild jobs: one panel "Job site", the board's list, one screen of highlights (Dec 23; plan T1127).** The user wants the
strategy of the Mercenary Guild's jobs on the dashboard, and "the dashboard can just have summary or highlights of the strategy" (12:58 PM)
**[told]**: the whole guide is SC Guide's. **Way B, the user's pick** (Dec 23, about 2:41 PM: "layout b is fine") **[told]**, as the
Designer, the Architect and the lead had recommended, and built before it. B: the site's name once, its verdict and turrets beside its light, the clock and the plan under them, in
the daylight panel's place. A: a panel of its own over the daylight one, about 60 px more. The verdict is one grammar everywhere: Go
(circle with a check), Harder (triangle), Leave (octagon), "?", always a shape and a word (PG-1). No alert box: the clock's place is held
from the start, so nothing moves when it runs. Ours, open to change: on foot the contract card's record line goes for Vitals before the
plan's lines, for the real words are longer than the drawing's; under a job's panel the board's names stand as one text; in Now
at a hall the place's record and the daylight panel go before a job of the list. **Where to fly to stands
first** (the user, Dec 23, 4:22 and 4:25 PM **[told]**: guides "not focused on forest type areas", and "go here to this covalex to get jmissions and it needs to say one of
these 5 places"): two halls over open ground, the names to take at each, the few to drop; a regional job at any other hall says where to take it. **The highlights in Contracts, the lead's ruling after
the whole suite (Dec 23, T1135):** in play the tracker's own rows come first, as many as before, and the highlights stand in the open only
where they fit whole beside them; with no game running, or no row in the tracker, they come first, for that is when they are read.
Everywhere else they are behind the head's "Guild jobs" button, which takes no height: for it the kinds of the held contracts go on two
small lines in a narrow region. A site rated red says how to drop the job and nothing on how to work another site; the panel begins with
the site the view's large line names.

**PG-41. A kill target the server never made is said in "Job site", in two strengths (Dec 24; T1138).** On Dec 23 the last target of a
Clear the Board was never made; the user flew there twice, lost 35 minutes and an M80 **[told]**, and the log had shown it. *Who:* the user, Dec 24, to
the question whether the dashboard should warn of it: "Yes, build it". The panel's first line, never a box, a sound or another panel (PG-40): **soft**,
amber with a triangle, "No sign of <name> yet: wait before you fly", 15 s after a computer named a target whose kill step was not made; **firm**, red with an octagon, "<name>
never spawned. Drop this job.", with the table's word on dropping, 10 s after its site was reached with no step. The job's verdict is then
"Leave this job" and its plan goes, as at a site rated red. While it is soft the verdict reads "Wait", and the plan and the turrets' line (till they can shoot) step aside, so that Vitals keeps its place on foot. Each goes the moment the step comes. *Why these times:* of 18 targets of Dec 22 and 23
the steps came 0.6 to 1.5 s after a computer's word (5 of 5) and 0 to 0.7 s after the arrival (13 of 13) **[seen]**. *Dec 24, the first evening with it:* the second target of a Crash the Party, at a campsite, was never made either, and the page said so 10 s after the arrival; a Chase Down's step came 34 s after the computer (a target in a ship), so "wait" stood for 19 s and went **[seen, the log replayed]**. Both targets never made were the second of a job with two; of three such one was made, of first or only ones 14 of 14. *Dec 26, firm before the flight:* on the evening of Dec 25 a Chase Down's target (Razor's Edge Habs) was not made; the soft word stood from 15 s after the
computer, the firm one came only on arrival, and the user flew there twice and looked for 20 minutes **[seen, the log replayed]**. So a computer's word with no step in 60 s is firm too: of nine
such targets seven were made, at the latest after 34 s, and two never, in 35 and 41 minutes **[seen, Dec 22 to 25]**. *Dec 26, evening, in a ship or on foot:* a Chase Down's target at Liberated Stronghold Oscar was in a ship, its step came 55 s after the computer,
and the user killed it in the air; the next one, at Liberated Stronghold Malachi, was on foot and never made, and the user flew there in the hope of a ship above the site and lost an M80 to its turrets in two
seconds **[told; seen, the log and the recording]**. The log says which kind it is at the computer: the job goes into one of two phases, and the record names them, nine in ten on foot, one in ten in a ship **[game]**. So the panel's rule
says it from that moment ("The target is in a ship: fight it in the air, away from the site's turrets.", "The target is on foot, not in a ship."), a target in a ship is "By air, harder" whatever the site's own rating, and it gets
three minutes before "never spawned": they came after 34 and 55 s, while on foot 6 of 9 came within 1.5 s and 3 never **[seen, Dec 22 to 26]**. *The same night, in the largest words:* the next Chase Down's target was on foot at Stronghold Oscar, under three
FOS-M8; the panel said so in its rule's line, and the user saw neither that line nor the red "On the ground" **[told]**, flew in and lost a second M80 **[seen]**, while the page's largest words said "Go to Liberated Stronghold Oscar". So the job's card itself says
it now (a job's `lead`): a red "Drop this job" in place of the objective, the reason under it and the objective small below, for a target that was never made and for one on foot under an FOS-M8, whose verdict is "Leave"; for a target in a ship the objective stays, with
"The target is in a ship" under it. *Who:* the user, Dec 26: "can i get that info also in the live view that is the main one?" It is the view Live shows by itself, and no box, sound or panel was added (PG-40). *Dec 26, the generators too (T1186):* that
morning the one generator of a Generator Strike was never made; the user lost a shield to the turrets, looked for it on foot for ten minutes and died **[seen, the log and the recording]**. So the firm
word, "The generator never spawned" ("The generators ..." where the site has more), comes 10 s after the arrival with no generator's own step in the log; no soft one, for before the
arrival their absence says nothing. The other seven such jobs since Dec 22 had the steps at most 0.7 s after the job's own ones, the four that were flown to at least 44 s before the arrival, and get no
word **[seen, the logs replayed]**; nor does a generator that is a wreck on arrival, which was made. *Ours, open to change:* the words;
"spawned", the user's own word for it. *Kept silent on purpose:* what the log cannot settle (`scdash/killtargets.py`), among it a step that was made and
is not shown on arrival, which was never seen. *Other givers* are left out: of their jobs to kill, board or destroy in 157 logs only CFP's KillShip jobs
push such a hidden step, under other words ("Eliminate Target") **[seen]**; how those go was not looked into.

**PG-42. A guild job goes in by air or on the ground, and its sites are rated by that (Dec 24; T1140, T1141). Replaced the same evening by PG-43.** *Why:* "the turrets dont
shoot when you approach from the ground unless you start shooting from the ground vehicle" (the user, Dec 24) **[told]**; that a man on foot is not on a turret's
radar is **[game]**; for a vehicle their word stands alone, and nothing of the way is flown yet. *What:* Chase Down and Generator Strike go on the ground in an Ursa
Medivac out of the Liberator, the others stay with the M80, by the short guide (SC Guide, "Mercenary Guild strategy", which the lead had reworked that day). A job
has a `way`; "Ursa" or "M80" stands small beside its name. On the ground no turret counts, not an M8: more than 10 guard spots outdoors or 4 indoors is "Leave", which keeps the twelve forts
and the two depots out; a first site is "Go" with at most 3 outdoors, or on open land (desert, grass, mountains), else "Leave" (15 of 24 good); the target's site
is "Go" on open land and "Harder" elsewhere (two and three); Generator Strike is "Go" at the same five, for one clear line of 150 m is enough there. By air nothing
changed but the words at an M6: the ground way, or drop. The turrets' clock runs at a ground job only while the user is in a ship (`flying`; the lead, for turrets fire at one there as anywhere; a gravlev bike counts as a ship until it is seen to be spared); on foot and in a ground vehicle in its place stands "On the ground turrets hold fire: never
shoot from the vehicle". PG-41 is the same at both ways. "Not flown yet" is said once, over the ground way in the highlights. *Ours, open to change:* the words;
Chase Down's board names the nine sites to leave and not the fifteen to take, as the guide does, for fifteen long names in two columns are taller than the rest of the list's jobs; a red site's own reason (`red`). *Replaced:* PG-40's words for
those two jobs (three sites from the air, a 3 km hover off the M6). *Dec 24, evening:* a Generator Strike was done at Diablo's Quarters **[seen]**: a rifle breaks the machine **[told]**, so "not tried yet" is gone there; the prizes are said as sets, for both are wanted whole **[told]**. The turrets were beaten from the ship, over open ground; no vehicle has gone in yet. 
**PG-43. Every guild job goes by air, and a site says how to go in: "By air" or "On the ground" (Dec 24, evening; T1142).** *Why:* "my preference is to not have to land and go in via bike or foot";
"i would ratgher focus on taking out m1 and m3 turrets and landing quickly and killing the rest of enemies on ground its been working out ok"; and of the names on offer, "we dont need
to label stuff as drop it ... catagorize the location options given as can be done via air (m80) because its m1/m3 or advised to do via ground because it has lots of turrets" (the user, Dec 24) **[told]**.
*What:* the ratings and their colors stay, their words are "By air", "By air, harder" and "On the ground" in place of "Go", "Harder" and "Leave"; "Leave" is only a job's now (the four not worth it, a target never made).
Each group of a board gives its reason ("M1 + M3", "M6, trees"), after its names. A size 6 is by air only over desert or grass with at most 10 guard spots outdoors: Diablo's Quarters, done that way that day **[seen]**, and Razor's Edge Habs,
not flown yet; the two depots (an M1 and an M3, forest, 30 spots) are "By air, harder" too. At a first site the men count, for the user lands: "By air" with no turret, or one M1, at most 3 spots and no
forest, else harder. The names are the short guide's (SC Guide, "Mercenary Guild strategy"), name for name, but for Clear the Board's four sites with one M1, which its reason covers ("one M1 is fine too"). The opening's lines are what was flown at Padre's Storage, Highball's Stash and Diablo's **[seen]**; where to land
stands in a site's note where it had room, worked out from walls and houses, not from hills and trees. *Gone:* PG-42's ground rating, its card, "Ursa" and "M80" beside a job's name, the fixed line in the clock's place and
`flying`: the turrets' clock runs as before T1141. The way on the ground is in SC Guide alone. *The page:* the names stand as one text in the size of the highlights, not in two columns, so that the four jobs of the best hall show whole in portrait; the
large "On the ground" stands on two lines, as tall as the one word; in the highlights the jobs to leave, then the turrets' cards give way in a small frame (the terminal open). *Ours, open to change:* the words and the reasons.
*Jan 1, 2027 (T1255, T1256): the page says the way with the Clipper and the Pulse.* *Why:* since that day the user flies these jobs in the Drake Clipper with the Mirai Pulse in its hold, and asked for
the guide to be reworked **[told]**; the page's words are cut from that guide. Nothing of the way is flown yet. *What:* "Clipper and Pulse: the way in" stands over the opening by air, which is now titled as the M80's.
Generator Strike stands first, is gone in for on foot with one rifle shot from outside, and has words of its own: "Take it" (Diablo's Quarters, Razor's Edge Habs), "Take it, trees" (Slinger's Quarters, Killjoy Habs, Liberated Habs
Leonard) and "Give back" (Bloodthirst Storage, the twelve Forts and Strongholds). So generators are rated by a rule of their own: one machine and no size 8, green over desert or grass, yellow elsewhere, red all the rest; the notes
of the five say where to stand, not where to land. Clear the Board says what the M80 does and what the Clipper does, its groups as they were. *Done, so "Leave" with the day the prize was owned:* Chase Down (Dec 31), Crash the Party (Dec 24),
Generator Demolition Contract (Dec 26). *The lead's rulings:* a Generator Strike's panel has no clock of the turrets, for they do not see a man on foot **[game]**, and whether they fire at the bike is not known, so no text on the page says either;
and Generator Demolition Contract is out of the line "For standing", for the user's standing is past every gate it could open. *With it the file's old rule goes* that `guild_jobs.hand.json` says nothing of the player: it names the two ships, the bike and the
rifle, and what is owned at a job to leave; no scope and no suppressor, which change too often. *Ours, open to change:* the three words, "one a run" at Clear the Board, and the longer bound of a step's rule (92 characters: one line or two in portrait).

**PG-44. A Daylight section: pick a planet or a moon, see where it is light (Dec 24 and 25; plan T1144).** *Why:* "add a daylight or time zone page/section liek we have for everything else in SC
DASHBOARD and so i can select a planet and see what places to go to and what current time/daylgiht/dark it is there" (the user, Dec 24) **[told]**, and the ground of each place with it, for turrets shoot through trees (PG-39).
*The user's pick, from pictures, Dec 24:* **layout A, one list**: the bodies on top, the user's own places, then the places in light and the dark ones, every minute and time in a column. It costs the smallest
figures of the three. *Turned down:* B, light and dark side by side (the most places at once; no hours over the bars, and an opened region does not open in its place), and C, the day board, whose bar is
the line (larger minutes, and the shape says it first; the times stand in no column). *Different from the picture, after a look at all 43 of A's:*
- one right column of a fixed width for every line, so that no minute is cut ("light in about 21 ..." in the picture); only the figure is large, "Dark, light in" and "about" are small;
- the figure is a step larger on places too, as large as on regions;
- 30 lines a group and "Show 30 more" (60 in all in the picture, which hid the dark places behind the light ones), and the counts are of all, not of the drawn;
- in landscape the left column is 880 px and the search field 330, so that Stanton takes two lines and the note about Levski stands beside Nyx I.

*"All halls" opens the section* on Nyx I with the guild halls chosen; the layer of its own is gone. *The ground's words* are the game's, one word a place; trees are drawn filled, open ground in lines, and **"No trees"** is one chip, because trees are what
the user picks by. "Scattered trees" (models that stand there) and "trees can grow" (a climate where trees live) are two claims, never one for the other. *Mended on Dec 25, from the first pictures with the real places:*
- a place that never gets fully dark said "Getting dark, about 24 min" beside its sunrise. It says "Twilight, about 24 min", before and after the middle of the night, with a half sun without an arrow and a flat band in the bar; the panel, the strip and "Job site" too;
- the places that are always light come first, then the ones that never get fully dark, then by the light left; the two were mixed by name. Always twilight (three places) closes the group;
- the search field says "A place or town, anywhere", for "any body" reads as anybody.

*Ours, open to change:* these words; "Local time goes by its sun, highest at noon."; "its place is not known" for a camp with no place; the order that waits while the pointer is in the list, and not for the focus a click left; a press inside the list that
opens in the order it stands in. The frame keeps its height while the places are read or could not be. *Cut:* only the town, a long job's title and one very long name, whole in their titles. *Gone with this plan:* a press of LAMP no longer counts as "it is dark" ("me pressing lamp was just messing around", the user, Dec 24
**[told]**), and with it the clock's state "doubtful". How it is built: `AGENTS.md`, "The Daylight section".

*A local time to look for (Dec 25; T1179's design, T1180):* somebody asked on issue #2 for "another parameter to target a desired local time", and the user said yes to it **[told]**. "Local time" opens all 24
hours of a day, with midnight, dawn, noon and dusk named; with one picked a line's large figure is how long until it is that hour there, the soonest first, and the hour is framed on its bar. "About now" is as wide as the
clock may be off, and says that width in clock times. *Turned down:* eight steps of three hours (larger to touch, and none of them is 22:00). *Ours, open to change:* another body keeps the hour, for it is a wish of the
person's and not of the planet's, and a new opening of the section starts without one; a place about now on a planet not checked says its count too ("22:00 in about 24 min"), for a bare "about now" would stand beside "local 18:00".

**PG-45. Single sections as pages that stand alone (Dec 25; plans T1160, T1165).** *Why:* somebody asked for the daylight section by itself, in a
browser, on issue #2 of the repo, and the user: "ok go ahead with all four pages" **[told]**: Daylight, Ores, Blueprints, Contracts. One HTML file a page, made by
`tools/pages.py` out of this page's own code, so the two cannot drift apart. *The user's:* the four, that all four are done before the web address is given out, and each page's look, from pictures.
*Decided with the plan:*
- **one file with everything in it.** It opens from disk, it can be sent, and its policy can forbid every request: nothing is asked, sent or counted;
- **the same bytes everywhere:** a double click, a web host, the service's `/daylight`;
- **`docs/` is tracked,** as the reference cards are: a download works without Python, and what is published is what was committed and seen;
- **no price and no pay on a page,** nothing of `data/`: tracked tables alone. The clock of the user's own sightings moves this page's and not that one's;
- **the window decides the layout,** phone, portrait or landscape: no switch, nothing to set;
- **on the web alone** a page can go on a home screen and opens without a network. It asks the network first, always, so nobody stays on an old page; an open tab takes a new version
  by itself, once nobody has touched it for a minute.

*Turned down:* the whole page in a "daylight only" mode (it cannot leave the PC, and takes six times the memory), `app.js` whole with a feigned service behind it, a second page written by hand,
and an Android app (the installed page is one, to its visitor). How it is built: `../docs/AGENTS.md`, and "The pages that stand alone" in `AGENTS.md`.

## 6. Settings: color, light look, layout

**ST-1. One base color, as MOZA Cockpit sets an LED.** `theme.base`, default `0,0,255`, so the screen
matches the rig's lights. **Replaced:** the fixed colors of the look as chosen on Nov 27; the ink-blue
ground stays and the cyan accent gives way to the rig's blue (the theme designer's default, which the
user confirmed on Dec 2: "yea i want the default color to be the rigs blue i have in moza"; it was
OP-1). *Who:* the user asked for it, Nov 28, about 10:25 AM; the blue default, the user, Dec 2, about
4:30 PM, in a message (the recommendation). *Turned down:* cyan by default, the page not matching the
rig's lights until a base is set. *Source:* BUILD-HISTORY §15, §4 item 19, "Questions
waiting" row 5; `design/theme/THEME.md`, "Decided by the design session and the review".

**ST-2. How the base color works.** It gives a hue and a saturation; every token keeps its own
luminance, so contrast is the same under every base; red, amber and green are fixed; `/theme.css` is
the only carrier. **Replaced:** tokens sent in each message and set from script (review T017, Nov
28). *Who:* the theme's design and review. *Turned down:* the LED's own color as the accent (2.3:1).
*Source:* `design/theme/THEME.md`, "The user's decisions"; BUILD-HISTORY §11.

**ST-3. Near a status color the accent turns pale; changed numbers get a ring.** On a green, red,
orange or yellow rig the accent keeps the rig's hue but loses strength so it cannot read as a
status. The rig diagram's numbers that change in the mode carry a ring in both looks. *Who:* the
user, Nov 28, about 2:15 PM, taking the settings design's recommendation on its question 5
(the accent's rule unchanged, and the ring); the pale rule was the theme designer's. *Turned down:*
no ring; a cyan accent on those rigs. *Source:* BUILD-HISTORY §15;
`design/theme/THEME.md`; `design/settings/SETTINGS.md`, "Questions".

**ST-4. On a red, orange or pink rig, an alarm is told by border, mark and hatching**, its fill being
close to the page's grounds there. *Who:* the user accepted it, Nov 28, about 7:50 PM (the
recommendation). *Turned down:* grayer grounds on those rigs. *Source:* BUILD-HISTORY §15;
`design/theme/THEME.md`.

**ST-5. Settings in a pop-up behind a gear.** Base color, appearance and layout, set from the page,
with the alert colors the same in every theme. **Replaced:** the theme design's stage B, a field on the desk
panel (Claude's recommendation; never built). *Who:* the user asked for it, Nov 28, about 11:03 AM.
*Source:* BUILD-HISTORY §15; `design/theme/THEME.md`, "Stage B".

**ST-6. How settings are kept.** All in `config.json`, never in the browser; one route, one key a
request; the service refuses a file it would have to repair rather than repair it (review T025
replaced the first design's repairs); not written means not applied. An editor's save landing within
milliseconds of a click can be overwritten: accepted and documented (the user, Nov 29, asked shortly
before 6:42 PM, from review T081's F5; turned down: a Windows-only locked rename). *Who:* the settings design (T005)
and its review. *Source:* `design/settings/SETTINGS.md`, "Decided by the design"; BUILD-HISTORY §15.
The dismissed boxes of PG-20 are not settings: they are in the user block of `data/state.json`, with
the quick timers and the picks.

**ST-7. A Layout setting: Follow the window, Landscape, Portrait.** Following the window stays the
default (PG-4). *Who:* the user, Nov 28, about 12:05 PM (the recommendation). *Turned down:* the two
fixed choices only; no setting. *Source:* BUILD-HISTORY §15.

**ST-8. A forced layout in a window of the other shape** is drawn smaller and whole, under 18 px
only while forced, with the percentage said; Portrait never turns the picture (Windows turns the
display); `open` and the shortcut make the window the forced shape (built as T059). *Who:* the user,
Nov 29, about 5:07 AM, each as recommended. *Turned down:* full size and scrolled; a turned page.
*Source:* BUILD-HISTORY §15; `design/settings/SETTINGS.md`, "Questions".

**ST-9. A light look in the first version.** Dark stays the default (so the page does not change on
a PC in light mode until the user chooses: the design's); the light look mirrors each color's
contrast around a ground at luminance 0.90. The refused-change toast keeps its dark fill in both
looks (a signal surface, ST-10), but its shadow, which falls on the page, follows the look as the
desk panel's does (`--c-shadow-page` in `web/style.css`, built by T180 on Dec 2). **Replaced:** the
toast's shadow black at 55 % on the light page too, as S1 built it (review T049's F6, left for the
design owner; it was OP-2, the history's question 12). *Who:* the user, Nov 28, about 12:05 PM; the
toast's shadow, the user, Dec 2, about 4:32 PM (the recommendation). *Turned down:* Claude's
recommendation of dark only, a light look later; the toast's shadow black in both looks. *Source:*
BUILD-HISTORY §15, "Questions waiting" row 12; `design/settings/SETTINGS.md`; the capture of F6,
`.claude/scbot/notes/T049/captures/toast_light_0-255-0.png`, and T180's before and after,
`.claude/scbot/notes/T180/captures/index.html` (both git-ignored).

**ST-10. Status marks on the light ground at 4.6:1** (`#007845`, `#905E00`, `#D30013`); alerts, the
failed preflight and the "no connection" banner keep their exact colors on their own dark fills.
*Who:* the user, Nov 28, about 2:15 PM. **Replaced:** the first design's 7.6:1 shades, changed by
review T025. *Turned down:* 7.6:1; every mark on a dark chip. *Source:* BUILD-HISTORY §15;
`design/settings/SETTINGS.md`, "Questions".

**ST-11. A setting hides the controls block on the activity views (Dec 9).** **Hidden by default since Dec 12** (the user, about 12:30 PM: "i think the default setting should be to not show the rig controls and i can enable it if i want"): `DEFAULTS["page"]["controls"]` is "hide", and a missing key now hides the block. `page.controls` in
`config.json`, "show" or "hide" (the default since Dec 12; "show" before), set from the settings pop-up by a two-cell part built
as the Claude terminal's (TL-10). Hidden, the block of stick and throttle controls is not drawn on
Travel, Mining, Salvage, Combat and Cargo, and each view's other blocks get its room; the rig
reference section keeps every control. It acts at once on every open window, with no reload; a missing file or key and a wrong word take the default (the controls hidden since Dec 12), and a file that cannot be read for a moment
changes nothing, as for the layout. *Why:* the user's request: a show/hide toggle for the rig
controls, "similar to how we have the toggle for the claude terminal". *Who:* the user, Dec 9, about
7:18 AM: the controls block on each activity view, not the rig reference. *Claude's design, open to
the user's change:* Travel's block is hidden with the other four; Cargo's "At a stop" line stays;
the part's words ("Rig controls", "Hide", "Show"). **Since Dec 25** (the user's yes, about 9:03 AM) "Hide" also takes away
the two single lines about the rig: Cargo's "At a stop" line and Travel's step "Turn the mode knob to ...";
a step the plan itself wrote stays. *Turned down:* hiding the rig reference section
(the user's answer); by the design, a setting for each view, and hiding the block in the service's
models. *Built:* the setting in the service, stage DX-S (on `main` Dec 9, `8403657`: read
live, written by `POST /api/settings`, sent as `service.page.controls`); the pop-up's part and the
views without the block, stage DX-P1 (`511969a`). *Source:* plan DX
(`.claude/scbot/notes/DX/PLAN.md` §5.7 and §5.8, git-ignored); ST-6 (how settings are kept); PG-13
and PG-14 (how the block gives way when shown).

**ST-12. What the base color's design turned down.** Fixed lightness in HSL or OKLCH for every
hue (equal lightness is not equal luminance, and the contrast rule is written in luminance);
turning the accent's hue away from a status color, magenta on a red rig and cyan on a green one
(the page would no longer show the rig's color where it shows most); a neutral white accent near a
status color (only brightness would then tell an accented number from a plain one); moving the
status colors away from the base instead (they are the look's fixed points); a second, deeper
"lamp" tone for bars and lit meter cells (a new token and a dozen selectors, for a gain the blue
captures did not show); deriving the colors in CSS with `oklch()` and relative colors (no test can
sweep it without a browser, and a browser clips an out-of-range color instead of fitting it);
reloading the page on a change (it would drop the open desk panel and the rig reference's place).
*Who:* the theme's design and its review T017, Nov 28. *Source:* `design/theme/THEME.md`,
"Considered and turned down".

**ST-13. What the settings design turned down.** A forced layout at full size in a frame that
follows the window (607 x 1080 for a portrait frame in a landscape window: the floor holds, but it is
a layout nobody designed or tested); `zoom` in place of the transform (a zoom lays the page out again,
so text wraps differently and "the same page, smaller" cannot hold); the appearance as an attribute
on `<html>` with rules in `style.css` (a second carrier beside the stylesheet, and "System" would need
its rules twice); the light tokens under a second set of names mapped by selector (twice the names,
and every signal surface would map them all back); a preview from the service before Apply (a second
route, for a change that takes a moment and is as easy to undo); a reset button and presets (not
asked for); changing only the key's own characters in `config.json` to keep its layout (no safe way
to find them in every file a person can write, and a miss would damage the file: the layout is
rewritten instead). *Who:* the settings design (T005) and its review T025, Nov 28. *Source:*
`design/settings/SETTINGS.md`, "Considered and turned down".

## 7. The window, the side monitor and autostart

**ST-14. One switch for the whole frame capture, off in the code and on in the user's file (Dec 11).**
The user's words of 2026-12-11: "can we automate this as much as possible so i press or have to know
about as little as possible and its handled by SC dashboard and/or you", "like these can even be toggles
that are by default on in SC dashboard right?" and "yea put the entire recorder/capture/everything shit
in that toggle". So `frames.enabled` covers the capture while the game runs, the rows and the reading
per place at the quit; the pop-up's *Frame rate capture* row sets it, after the *Claude terminal* row.
Off in the code's `DEFAULTS` and in `config.example.json`, so a clone of the public repo, a replay and
every test instance capture nothing; on in the user's own `data/config.json`, which the lead writes when
stage F3 lands: the recorder's arrangement (Dec 3), and the user does not have to touch it. The session
recorder (`record.enabled`, the binding evidence) keeps its own switch and is not in the pop-up. The
Architect's decision (T619), open to change. Stage F3 added, as the Worker's choices: the wait for
Game.log's display line before a run starts, the list of runs read (`runs-read.txt`), and the seat read
as null where neither the stream nor the log says it (dashboard/AGENTS.md, "The frame capture").
In landscape (1920 x 1080) the pop-up, which already scrolled, now holds the new row and its Done button
below the fold; portrait shows everything. *Who:* the user, Dec 11, about 1:05 PM: "Leave it" (the
recommendation), over a tighter landscape pop-up drawn by a Designer. **In portrait too (Dec 12):** the stats
panel's rows (plan T658, *System stats* and *Stats colors*) make the pop-up scroll in the portrait page as
well, Done below the fold; the user, Dec 12, about 12:09 PM: "oh thats fine the pop up settings box can scroll".
**Amended Dec 12 (ST-16):** the whole pop-up is now drawn smaller to fit, and the scroll is the fallback when even
12 px does not fit: in the 1080 x 1920 portrait page it fits at 16 px with nothing scrolled; in a 1920 x 1080 window
it still scrolls by about 130 px at 12 px [seen, T674, Dec 12].

**ST-15. The stats panel beside the Events feed: the split row, design B, levels in the status colors, off in the
code (Dec 12; plan T658, stage S3).** The bottom row holds the Events feed and the panel (`#stats`), hidden while
the switch is off, so the page is as before (R14). In portrait the full form, design **B** of the Designer's two
(the taller row: 304 px, the feed 10 lines), chosen by the user on Dec 12 over A (the feed's height kept, which
dropped GPU power, GPU memory, memory, CPU power and the settings line in portrait); B takes 120 px from every
portrait view, and in a seat in portrait the view region goes from 920 to 800 px (Travel's "On arrival" and
Mining's "Best spots" drop a block: `.claude/scbot/notes/T671/R31.md`). In landscape the row form, priority 2 only
from a 760 px panel (under it, with the terminal's column, priority 1 alone, which the user accepted); under the
rig reference the line form, ordered by level with a measured `+N`. A level was drawn in the dashboard's own status
tokens, numeral, meter fill and word: green (`--c-ok`, no mark), amber (`--c-warn`, the triangle) and red (`--c-bad`,
the octagon); since ST-17 it is drawn in color alone, the accent at ok; `?` and `–` in `--c-text-3` with an empty meter. The switch `stats.enabled` (the pop-up's *System
stats* Off / On) is off in the code's `DEFAULTS` and in `config.example.json`, as the frame capture's (ST-14); the
lead turns it on in the user's own file once stage S6 is on `main`. The panel's cost, measured: +1.15 ms/s of page
work with it on (the limit was 2; R8). *Who:* the user's choices of Dec 12 (B, the row form as drawn, the 760 px
rule); the rest the plan's (T658) and the Designer's (T663, `data/design/stats/STATS.md`), open to change.

**ST-16. The stats colors in the pop-up, and the whole pop-up drawn smaller to fit (Dec 12; plan T658, stage S6;
task T674).** *Stats colors*, after *System stats*: one row per entry of the message's `service.stats.limits`, in
its order, with the amber and the red number in force; the page holds no table of labels, units or ranges. A row
is sent on Enter or when the focus leaves the row (not when the window loses it), with both fields whole and the
pair changed; nothing changes on the page until a message carries it; a refusal shows the service's words on the
row and the row goes back to the numbers in force; *Reset to recommended* sends "recommended" and is disabled while
nothing differs. The user, Dec 12, about 11:35 AM, asked for the numbers editable "with a reset to default or
recommendationss button"; then, after accepting the scroll (ST-14), "ideally it should probably be a smaller font?".
So the **whole pop-up is drawn smaller, just enough to fit without scrolling, never under 12 px**: `fitSettings`
tries full size, then the steps of `SET_STEPS` (17 to 12 px for the small text; the rest of the type, the fields'
and cells' height `--set-row` and the spacing in proportion, the `.set[data-step]` rules), and keeps the first that
fits; at 12 px it scrolls (ST-14's fallback). An exception to PG-2, as the controls block's 12 px floor (PG-14), which
the user confirmed on Dec 6: the pop-up is read at the desk, not in flight. *Who:* the user's words above, worded by
the lead (the addendum to stage S6's brief); built by T674. Left to the user: in a 1920 x 1080 window the pop-up
still scrolls at 12 px; a wider or two-column pop-up there would be a Designer's change.

**ST-17. A stats level is its color alone, the accent at ok (Dec 12, about 4:41 PM).** The user, of the panel: the
words beside the meters are not needed ("just changing color is fine we dont need to add NEAR LIMIT with an icon or
anyhthing"), and in place of green "the default base color of the theme that is set", then amber or red at the
warning and danger levels. So the page draws no level word and no mark (the triangle, the octagon) in any form;
the numeral and its meter take `--c-accent` (the accent taken from the base color) at ok, `--c-warn` at warn and
`--c-bad` at bad. The service still sends each level's `word` (STATE.md, "The stats event"); the page leaves it
out. The empty word slot (`.st__w`) is kept so the top cells keep their height: the panel's layout is as it was
with every value at ok. An exception, at the user's word, to ST-15's mark and word for a status: the panel is a
glance for the user, who reads it by color. *Who:* the user; made by the lead, the browser suite skipped at the
user's word ("we can skiop the long exhaustive test cycle for this change").

**ST-18. Force feedback in Settings, and a window of its own for the strengths (Dec 13, the user's pick of about
6:19 PM; plan T693, stage B3b-2).** The settings pop-up has a part "Force feedback": the pop-up's own Off / On
from the settings file's `enabled`, the state line (the band's word in its look, then the status's sentence), a
line for a refusal, the button "Strength and effects" and a help line ("Overall strength 80 %, 5 of 7 effects
on."). The button opens a second `<dialog class="set">` with `showModal()` over the pop-up, which stays open
under it; Escape and Done close the window only, and the focus goes back to the button. The window repeats the
switch and the state line (one setting, two places, both drawn from the message), then Overall and one row per
effect, each with Off / On and a strength in percent, and a read-only cap line. The rows and the cap come from
the service's status alone: the page holds no effect name and no cap figure (the cap moved four times on Dec 13),
and the cap line words the status's `cap` ("?" when it is not known). One writer: a change goes out as
`POST /api/ffb`, which runs the service's own `python ffb/scffb.py set` (stage B3b-1); one change at a time with
every other setting, the control busy until a message carries it, a refusal's words on the control's line. A
settings file the service could not read disables every control in both places under the amber line. Not
installed, or a replay: no part, and the window cannot open. Both dialogs are drawn smaller to fit by one rule
(ST-16's steps, each dialog with its own key). *Who:* the user (part 2 of the Designer's T717 design: the switch
and the state line in Settings, the strengths, the effects and the cap in a pop-up of its own; nothing when not
installed; Dec 13, about 6:19 PM). The lead's (written into the brief by the T720 Architect, from the lead's
"make the switch easy to reach"), open to the user's: the part is the **first** of the pop-up (the mockup had it
after Rig controls), because the dashboard's switch is the one on and off for force feedback; and the window
opens **over** Settings, not in its place, so Escape returns to Settings. Built in T737 and T739. *Source:*
`design/ffb/DESIGN.md`, Part 2; the plan's §7.

**ST-19. A part's name beside its switch, in every switch part of Settings (Dec 17, about 11:20 AM; plan T943,
stage TD4).** The trade desk's part ("Trade desk", the `trade.enabled` switch and its help sentence) made the
pop-up step its type down to 14 px in portrait (1080x1920, the terminal band on and off), under the 15 px floor
`test_page_ffb` test_v5 held (12 px since ST-23): at step 15 the box was 134 px over, and the part alone was 161.5 px, so no
tightening of it could fit. Now every part of the settings pop-up that has a switch (`.seg`: Force feedback,
Appearance, Layout, Rig controls, Claude terminal, Frame rate capture, System stats, Trade desk) puts its name and
a narrower switch on one row, everything else of the part under them at full width (two rules on `#settings
.set__part:has(> .seg)`, outside the pinned `@media (max-height: 1200px)` block; the force feedback window keeps
its stacked part). Portrait fits at step 15 with about 90 px spare; landscape stays at step 12 and scrolls, as
before. *Who:* the user (AskUserQuestion, the recommendation), over the same row in the five two-button parts only
(6 px spare) and over keeping the stacked parts at 14 px. The help sentence's words unchanged (the user kept them
on Dec 17, about 8:36 AM). Measured and built in T957. *Source:* `.claude/scbot/notes/T957/HANDOFF.md`
(git-ignored).

**ST-20. The trade desk's help sentence names the commodities a press sends (Dec 17, about 6:41 PM; plan T964
H-G7).** The "Trade desk" part's sentence (ST-19, plan T943 R-G9) now reads: "On: Cargo has a trade desk. Only a
press of its button goes online, to UEX, sc-trade.tools and SC CargoDeck; it sends your ship, its hold, your balance
as the budget and the names of the commodities you carry, nothing else about you." A press now also asks SC
CargoDeck where each carried commodity sells, by its name alone: not the amount, not what was paid. *Who:* the
user's yes to sending CargoDeck a commodity's name (Dec 17, about 6:41 PM, plan T964 Q3, the recommendation); the
words are the plan's. *Source:* plan T964 §6.1 H-G7 and §8 Q3; `test_page_desk.py`'s `HELP`.
**Changed Dec 18 (about 10:42 AM; plan T1000 stage T1, built as T1004):** the balance stays on the PC, so the sentence
now reads: "On: Cargo has a trade desk. Only a press of its button goes online, to UEX, sc-trade.tools and SC
CargoDeck; it sends your ship, its hold and the names of the commodities you carry, nothing else about you; your
balance stays on this PC." The reader asks SC CargoDeck with no budget and applies the balance to its rows here.
*Why:* CIG's Star Citizen Developer Terms and Licence, section 5: telemetry (the balance is read from the game's
stream) stays on the player's device. *Who:* the user's yes to plan T1000 Q4 (Dec 18, about 10:25 AM, the
recommendation); the words are the builder's, approved by the lead. *Source:* plan T1000 §6 change 1 and §12 Q4.

**ST-21. The help sentence names Trade and the star system (Dec 18; plan T998 Q3, M-G5).** The "Trade desk" part's
sentence now reads: "On: Cargo and Trade have a trade desk. Only a press of its button goes online, to UEX,
sc-trade.tools and SC CargoDeck; it sends your ship, its hold, the names of the commodities you carry and the star
system you are in, nothing else about you; your balance stays on this PC." A press sends the star system the margins
are asked from. *Who:* the user: "you are free to send it whatever in game info you want including the system etc"
[told]; the limit is the lead's: what is read from the game's telemetry stream stays on the PC (CIG's Developer Terms,
section 5; plan T1000 Q4), and the star system is read from the log's place. *Source:* plan T998 §6.4 M-G5 and §14 Q3;
`HELP` in `test_page_trade.py`, `test_page_desk.py` and `test_page_hold.py`.

**ST-22. The game's server numbers are one line in the settings line's row (Dec 18; plan T1009 stage B6b, design
T1012 D4).** Server frame rate, ping and packet loss stand beside the PC's numbers so that a slow server is told
apart from a slow PC; the graphics settings line gives way while they come, and is back when they stop. At 570 px
(landscape beside the terminal) the line is left out with the table, as the table is. The panel keeps its own
frame rate; the game's frame rate and frame times stay out. *Who:* the user, option A, Dec 18 (T1012's pick);
the rest the Designer's (T1012). *Turned down:* option B, a second row of three tiles, which would have dropped
the GPU power, memory and CPU power rows from the full form.

**ST-23. The settings pop-up's text may go down to 12 px in portrait: 15 px is no longer its floor (Dec 19, about
7:55 AM; plan T1009 stage S7).** The game's three server limits are always among the stats colors' rows now (nine,
since CIG's SDK is the one source). With force feedback's part shown the pop-up is then 87 px too tall at step 15
at 1080x1920 (the terminal band on and off) and is drawn at step 14, whole and with no scroll; ST-19 had held it at
15. The floor is now the steps' own, 12 px (ST-16), in this window only: the page keeps PG-2's 18 px. The steps are
as they were, the largest that fits, so a further part takes the pop-up to 13 or 12 before it scrolls.
`test_page_ffb` V5 pins the floor and today's step. *Who:* the user, asked whether 14 px is all right there: "i am
actually fine making it even 12 px if needed so we have more space, i can see it fine." *Turned down with that
answer:* winning 15 px back by a change of look (a row's name and unit on one line saves 44 px, a pop-up 820 px
wide 21 px: neither is enough alone). Measured in T1043 [seen, Dec 19, headless Edge].

**WN-1. Edge's app mode with a profile of its own**, with placement switches, full screen and the
switches that keep a new profile offline; never `--kiosk`. A browser tab does not count as the
window; "already open" from the shortcut is a message box and does not bring the window forward; the
window's icon is the dashboard's own: three builders' choices, kept by the user, Dec 2 (OP-4). *Why:*
without its own profile the launch goes to the browser already running and the placement is dropped.
*Who:* Claude's design, from Chromium's source; the three choices, builders', kept by the user, Dec 2,
about 4:32 PM (the recommendation). *Source:* BUILD-HISTORY §11, §14 item 2,
"Questions waiting"; [`AGENTS.md`][claude], "Stage 4: the window".

**WN-2. The build did not wait for the side monitor.** Stage 4 was built and tested on the main
screen at the monitor's pixel size (Claude's idea), then checked again once it was connected. *Who:*
the user, Nov 28 (the monitor was a day late). **Replaced:** holding stage 4 for it. *Source:* BUILD-HISTORY
§15, §12 stage 4.

**WN-3. Which monitor, and where.** The window goes to the display that is not the primary. The user
set the side monitor left of the main screen, portrait, at 100 % on Nov 30 (about 8:10 AM), and
asked for the window to start there; they confirmed the fix (T098, position and size together) at
about 11:24 AM. A launch that a running Edge takes over is kept, and `open` says so. *Who:* the
display rule, Claude's default (it stood); the monitor's place and the window starting there, the
user; keeping a taken-over launch, the lead's choice over refusing it. *Source:* BUILD-HISTORY §15,
the top of BUILD-HISTORY.

**WN-4. No rotation check while the window is open.** Setting portrait right took a while, and the
user does not want to change it; not to be asked again. *Who:* the user, Nov 30, about 11:28 AM.
*Source:* BUILD-HISTORY §15.

**WN-5. The window follows the game.** It opens when the game starts, and a window the service
opened closes a few minutes after the game exits. It opens by itself only on a side display,
`window.with_game` = "side"; the code's own default is "off", since tests start stand-in games. A
busy terminal holds it open (TL-9), but not once the RSI Launcher has exited (TL-12). The launcher's
exit closes it whoever opened it (TL-13). *Who:* opening and closing with the game, Claude's defaults
(they stood); "side", the user, Nov 28, about 2:15 PM (the recommendation); the code's default and
the hold, Claude's design. *Turned down:* always, the main screen too; never by itself. *Source:*
BUILD-HISTORY §15, §6.

**WN-6. A service that starts while the game runs opens no window.** *Why:* the old page reconnects
by itself, and a new window may take the focus. *Who:* review T037's recommendation, built by T041;
the user agreed, Nov 28, about 7:50 PM. *Source:* BUILD-HISTORY §15, §11.

**WN-7. Claude registers the logon task** once built and tested, then tells the user and shows them
`uninstall`; done at 8:08 PM on Nov 28. *Who:* the user, Nov 27. *Turned down:* the user running
`install`; no autostart. *Source:* BUILD-HISTORY §15.

**WN-8. Never take the focus.** The game should run borderless. Each launch took the foreground in
T008's probe, without the game. With the game, the launch check is done (stage 5, Dec 2): the window
the service opened held the foreground for under a second, the game took it back in the same second
and held it (the lead's focus log), and the user noticed nothing. Still the user's checks: whether
the game keeps the stick while another window has the keyboard, and a service started mid-flight.
*Who:* Claude's design. *Source:* BUILD-HISTORY §11, "Only the user can do these".

**WN-9. The taskbar identity is read, not set.** A pinned shortcut and the window it opens share one
taskbar button only when both carry the same AppUserModelID. Edge gives its app window an id of its
own making (`MSEdge.<app name>.<profile part>.Default` [seen: T627 stage P, nine runs]); `scdash.py
shortcut` reads it from the open window (`window.app_identity`, `winutil.window_app_ids`: the
window's property store, `GetValue` only) and writes the same string on the shortcut
(`winutil.write_shortcut(app_id=)`), so the shortcut is run once with the window open, then pinned.
With no window open it writes no id and exits 3. `status` prints a `Taskbar` line (one button, not
pinned yet, two buttons, the window not open, or not known). The page declares the shortcut's art as
its icon, an ICO of the 16 and 32 pixel frames as a `data:` address (`window.icon_link`, written into
`web/index.html` by `make_icon.py`): the window shows the page's icon, the pinned button the
shortcut's `.ico`. *Why:* setting our own id on Edge's window would be a write into another
program's window at every open, from the command and from the service, with a moment of the wrong
button first, and Edge sets its own id again when it updates the window; an id built from the address
and the folder would follow Edge's rule, which nobody documents and which cuts long parts
[inferred from stage P's ids]. Reading needs nothing at run time. What can move the id: another
`window.profile` folder, Chrome in Edge's place, a change in Edge's rule; `status` says `two` and the
cure is `shortcut --desktop`, unpin, pin again. *Who:* Claude's design, T627. *Turned down:* setting
the id on the window (kept as the fallback if the pinned button and the window do not share one), an
installed web app (no `file://`, no ticket in its launch). *Source:* `.claude/scbot/notes/T627/PLAN.md`
§4.1 (git-ignored). *Seen:* Dec 11, 3:39 PM (stage R): with the user's pins, one taskbar button each for SC Dashboard
(`MSEdge.127.0.0.1_/.browser.Default`) and SC Game Plan, each with its own icon and running; the
fallback was not needed.

**WN-10. The window's profile is seeded before every launch (Dec 11).** Before the dashboard's
browser starts from its profile folder, and the folder is not in use, `open_window` gives the
folder's `Local State` the answer that keeps Chromium from trying a Windows sign-in with an empty
password, and reads it back (`window.seed_for_launch`: `tools/headless.py`'s `seed_profile` and
`seed_ok`, as for the test browsers and the game plan's window). When it does not hold, nothing is
started and the reason is said. One place covers both ways the browser starts, `open` (the shortcut
and the pinned button run it) and the window that opens with the game. It writes two keys in
`Local State` and an empty `First Run`, nothing else (`AGENTS.md`, "One way to open the window",
step 3). A profile in use is not seeded. Under the tests' fence a browser is never started on the
user's real default folder (refused, nothing touched), and every other folder, a test's moved
default included, is seeded (T649, review T648 F1; until then the fenced default was launched
unseeded). *Why:* the profile held only the answer Edge wrote when the folder was made, so a Windows
password change, or a new folder (`window.profile` moved, the folder deleted), would have cost one
counted failed sign-in at the next start: not a lockout, but on Dec 5 such sign-ins from fresh test
profiles locked the user's account (T345). *Who:* the user's yes to plan T627's question U1 ("Yes,
after the icons", Dec 11, about 2:06 PM); built by T647. *Turned down:* leaving the profile as it
was (U1's other option). *Source:* `.claude/scbot/notes/T627/PLAN.md` §3.4 and §9 (git-ignored).

**WN-11. A window minimized during the game comes back by itself (Dec 29).** On Dec 29 the dashboard's
window vanished in the middle of a session. The service's log and the recording showed that it had not
crashed, so it was minimized or covered, and nothing said which. The user, asked what it should do when it is
minimized while the game runs: "Come back by itself", that is: "After about 5 seconds it returns to the
side monitor without taking the keyboard or mouse away from the game. If you minimize it again within a
minute, it stays down for that session. It also records when it was minimized or covered, and by which
program." So, while the game runs, the service looks at the window every 2 s, writes each change to its log
and to the recording with the program's file name alone (never a window's title), and shows a minimized
window again once, not activated (`AGENTS.md`, "The window during the game"). A covered window is never
moved, and a cover under 5 s is not said. `window.restore_during_game`, on by default, switches the coming
back off; the record stays. *Claude's additions:* covered means that another program lies over at least
three of five points of the window; and the window stays minimized when the display it would return to
is gone or is the one the game is on, because a window shown again comes above the others and would hide the
game (a PC with one display). *Who:* the user's answer of Dec 29, 6:38 PM; built by T1243. *Seen* on the real
window and the side monitor on Dec 30, with the game closed and a stand-in for its process: back 7 s after it
was minimized, the focus left where it was, and down for good after the second time. *Not seen yet:* during a
game.

## 8. The rig reference

**RG-1. The rig's reference cards inside the dashboard**, in both orientations, every button and
axis beside the manufacturer's diagrams. *Who:* the user asked for it, Nov 27, and left the layout to
Claude ("ill let u sort that out"), to be shown to them. *Source:* BUILD-HISTORY
§15, §4 item 18.

**RG-2. Picked by hand, and it stays.** No rule chooses it and no change of context drops it; it is
the one section built to be operated (it may scroll, page and filter); alerts show above it. *Who:*
the user asked for a section picked with the mouse (Nov 27); that nothing drops it, and its
scrolling and filter, are Claude's design. *Source:* BUILD-HISTORY §4 item 18, §11.

**RG-3. It cannot drift from the cards or the profile.** Its rows come from the card generator's
tables in `tools/regen_cards.py`, its diagrams are the generator's own crops, each row names the
`MOZA.xml` actions its words describe, and each status quotes the root docs; tests fail on drift.
One exception, by decision: MTQ toggle A's two rows (js2 25, 26), confirmed in flight on Dec 2 (root
`reference/ISSUES.md` item 32), are marked flown without the date the docs give (`STATUS` in
`tools/regen_cards.py`, no `When`; [`RIG.md`](RIG.md), "Status values"). Only the small "Dec 2"
beside the check is lost, and the docs keep the date. Shown, it put 23 px of rows (one line) of the
dials page out of sight at 1920x1080 with the terminal and the ship band on, under Flight, Mining and
Salvage (`test_page_rig.RigLayoutWithTheBand.test_every_row_in_sight_with_the_band_and_without`
fails); the same figure means the dials page has less than 23 px to spare in that shape, so a taller
band would push its rows out of sight too. Since VW-10 (Dec 3) the page draws no Flown mark and no
date beside one, so the exception changes nothing on screen; the data keeps it. *Who:* Claude's design, tightened by two reviews of the rig
data; toggle A undated, T163's builder, kept by the lead, then by the user, Dec 2, about 4:32 PM (the
recommendation; it was OP-5). *Turned down:* the date shown, with the dials page scrolling in that
shape (as Grip front does by the rig pass's decision D1) or the layout given room.
*Source:* BUILD-HISTORY §4 item 18; `design/rig/PASS.md`, "Decisions"; root `AGENTS.md` §8.5; `.claude/scbot/notes/T163/NOTES.md`
(git-ignored); review T165, finding 1.

**RG-4. Pages and filter.** Eight pages, one per diagram view, and Find. The filter (All, Flight,
Mining, Salvage) takes the live views' mode at each open (a builder's departure from "first open
only", kept); under Mining or Salvage a control that keeps its job is white, one that does nothing
gray (settled by the data); no Missile entry, and one feed line under the section (settled by use).
*Who:* Claude's design and builders, recorded in the T013 pass. *Source:* `design/rig/PASS.md`, "The five
questions".

**RG-5. The pass after use (Dec 1).** On the side monitor with the terminal on, five of the eight
drawings sit above their rows, drawn larger (Q1); under Mining and Salvage the rows that do nothing
take one line (Q2); unbound buttons stay dim, dashed numbers (Q3). *Who:* the user, Dec 1, about 4 PM,
each as recommended. *Turned down:* drawings beside the rows; full gray rows; hollow marks or none.
*Source:* BUILD-HISTORY §15; `design/rig/PASS.md`, "Questions".

**RG-6. How the drawings are sized.** The floor comes from the gaps between bound numbers, and rows
in sight come before a larger drawing (the lead's rules after review T148); MOZA's captions are
painted out, the device's engravings stay. *Who:* the pass's designer (D4 to D8) and the lead.
*Turned down:* stacking every page; a 2x image set. *Source:* `design/rig/PASS.md`, "Decisions".

**RG-7. The rig reference cuts none of its own words (Dec 6).** A control's name sits beside its job
when it is whole there and on a line of its own when it is not (the stacked pages' rule,
now every page's); a gray row that does nothing in the mode (RG-5) keeps one line when its job fits and
takes a second when it does not, which changes RG-5 Q2's "one line" for a job wider than its line.
Nothing is drawn smaller for it: the names are at the 18 px floor (PG-2), and PG-15's steps are for the
live views' main words, not the rig reference's rows. Where a page has no spare height, RG-6 stands:
rows in sight come before a larger drawing, so that page's drawing may be a little smaller. The build
comes back to the user before it lands if any drawing would be more than 10 % smaller, a page would
change its arrangement, or a row would leave sight. *Who:* the user, Dec 6, about 3:40 PM, as
recommended (14 cuts found by survey T389: long control names and the jobs of gray rows). *Turned
down:* building first and choosing from before and after captures; leaving the cut texts whole only in
the tooltip and an opened row. *Source:* plan T395 (the lead's notes, `.claude/scbot/notes/T395/`).

**RG-8. Whole words, and the list scrolls where they leave a row out (Dec 7).** RG-7's build came back
to the user as it says: with every name and job whole, Grip front keeps a row or two fewer in sight in
five layouts (four at 1920x1080 with the terminal on under Mining or Salvage, one at 1080x1920 with the
terminal and the band on and a 48 px alert under Salvage, 22 to 21 rows), no arrangement changed and no
drawing more than 10 % smaller (4.2 % at most for Grip front). The user chose "Whole words, list
scrolls": land it as built, no name or job ever cut, the list scrolling by a row or two there. The
review then found two more states of the same kind with an 80 px alert at 1080x1920 (Grip front under
Salvage 21 to 20 of 22, under All 13 to 12), which the lead ruled covered by this answer; and Dials 8.2 %
smaller with a 120 px alert or the pick bar beside a 48 px alert, under the 10 % line. *Who:* the user,
Dec 7, from the before and after table and captures (`dashboard/data/design/rig/t395/`); the 80 px
states, the lead. *Turned down:* shrinking the drawing below its floor so every row stays in sight;
keeping the cut words. *Source:* the build T407 (`.claude/scbot/notes/T407/before_after.md`), its
review (`.claude/scbot/notes/T407-review/`).

**RG-9. The rig reference holds the complete lists off the rig, and Find shows the keys in force
(Dec 14).** One "Off the rig" button, on the head's second row at its left (before the marks'
key), opens a page with four pages of its own, as sub-tabs, picked by hand: Keyboard only (the
actions only the keyboard or mouse carries, by
activity), Ground vehicle, Hand tools (a group per tool family) and On foot. They are the complete
lists the views cut to fit, and the way to them when
the dashboard cannot tell what the user holds; the views' "+N more in the rig reference" and
"keys in the rig reference" point here. Find's opened action has a "Keys" line with the keyboard,
mouse and controller inputs in force, a key the user changed or removed marked as in the views;
the stick's stock default keeps a line of its own. The words for a key are the list builder's;
the page's own wording (`actKey`) is gone, and a list made before the keys were read shows "?".
The pages do not follow the "Rig controls" setting (ST-11 governs the views' blocks). *Who:* the
user, Dec 14, about 10:13 AM (plan T781 Q3: yes, with an on-foot page), and the Designer's
element 4 (T788). One way in, not four tabs: the user, Dec 14, about 3:08 PM, picking the option
"One 'Off the rig' tab (Recommended)", described as "A single tab beside Find opens a page with the
four as sub-tabs. The diagram pages keep exactly today's room. Cost: the four pages are one click
further away." (T815's question.) The other option was "Four tabs, as designed": the design drew
the four as a tab group of their own in the head, and built that way the group wrapped onto a
second row of tabs in portrait, took about 55 px from every diagram page, made the diagrams
smaller and left Salvage's rows no longer all in sight. Built beside Find, the one tab did not fit
either: with the All or Flight filter the row of tabs already fills the side monitor's head
(1,006 of 1,008 px in portrait), and the tab pushed Find 18 to 20 px out of the section (T818's
measurement). Where it sits: the user, Dec 14, about 3:51 PM, picking the option "Second row, left
(Recommended)", described as "On the row below the tabs, at the left, where there's room. Diagram
pages keep exactly today's room; the four pages stay one click away. Cost: it isn't beside Find,
and it's drawn one line tall like the filter buttons, not as a full tab." One case has no room:
at 1920x1080 with the terminal off the head is one row, and with the Flight filter (its label
"Mode · knob 1-3" the longest) only 121 px are left beside the tabs, against the button's 147 px
and its gap (111 px even squeezed). There the key, the filter and the button go to a row of their
own, the head's existing rule for a full row, and the diagram pages lose 66 px, in that shape and
filter only: the lead's call, Dec 14, about 3:56 PM (the user runs the dashboard in portrait on the
side monitor, where the button fits with every filter; that shape only has to keep working). The
user was told and may override it (the options not taken: the button as an icon with no words in
that shape, or the shorter label "Off rig"). *Cost:* each of the four pages is one click further
(the button opens the one shown last), the button is not beside Find, and the 66 px above. *Open
to change:* the order of the tool families and the pane titles. Plan T781 §4.11,
KY-V23 to KY-V26. *Built:* stage P3 (T815, finished by T818), `tests/test_page_rigkeys.py`.

## 9. The game's actions list

**AC-1. Every action the game has, bound or not, from the game's own files**: its
`defaultProfile.xml` and `global.ini` joined with `MOZA.xml`, so it follows each patch. *Who:* the
user asked for it, Nov 28, about 10:40 AM. *Turned down:* a community site, database or API.
*Source:* BUILD-HISTORY §15, §4 item 20.

**AC-2. The service refreshes it by itself, at start only.** It compares six files' sizes and times
with its record and runs the builder as a child only when one changed; a patch installed while the
PC stays on is picked up at the next start. *Who:* the user, Nov 28, about 11:15 AM. *Turned down:*
Claude's recommendation (a session refreshes it after a patch). **Replaced:** the designer's first
draft (a refresh whenever the build changes). *Cost accepted:* a child process, and the zstd package
before Python 3.14. *Source:* BUILD-HISTORY §15; `design/actions/ACTIONS.md` §11.

**AC-3. Everything in scope, inside Find.** All 769 rows (753 named actions) on build
4.10.201.48085; on foot, ground vehicles and menus are marked as played on the gamepad and folded
away at first. *Who:* the user, Nov 28, about 11:15 AM. *Turned down:* the pilot's seat in full and
the rest only where it touches the stick (the recommendation); a ninth tab. *Source:* BUILD-HISTORY
§15; `design/actions/ACTIONS.md` §11.

**AC-4. The design's and the review's choices.** The builder lives in `tools/gamedata.py`, the list
only in the data folder, the game's labels unworded. From review T018: a trigger and an analog value
in place of one "kind", which would have called seven bound buttons axes; a cleared slot with no game
default counts as not bound (Decoupled); the test switch in the environment, never in `config.json`.
*Who:* the designer and the reviewer, accepted by the lead. *Source:* `design/actions/ACTIONS.md` §13.

**AC-5. Dimmed rail entries at 70 %.** **Replaced:** 55 % (2.6:1 in the light look), then 85 %.
*Who:* the user, Dec 1, about 7:47 AM, from a sheet of the three. *Source:* BUILD-HISTORY "Where the build
stands"; [`AGENTS.md`][claude], the rig reference.

**AC-6. No count in Find's bar.** It cut the hint in three of four shapes (review T064); since C2
the Controls list starts with "N of 96 controls match". Two builders' choices, kept by the user, Dec
2 (OP-4): no retry after a fetch that ran out of time; hiding the gamepad's groups while one is chosen
chooses "On foot, ground, menus". *Who:* review T064 for the count; two builders for the rest, kept by
the user, Dec 2, about 4:32 PM (the recommendation). *Source:* [`AGENTS.md`][claude]; BUILD-HISTORY
"Questions waiting".

**AC-7. A view, and what its design turned down.** The actions list changes nothing:
nothing on the page writes `MOZA.xml`, and it does not advise what to bind (Room says which
controls are free, no more). Turned down, each for its reason: a tracked copy of the list in
`web/rig/` (two files that can disagree, and a 155 KB generated file moving in git at every binding
change and patch); building inside the service's own process (the read's memory would enter the
service, and a stall could not be ended); a zstd decoder written in Python (hundreds of lines to
prove, for what Python 3.14 brings); hashing the inputs at every start (six stats do it, and a
needless build costs under a second); building from the Markdown catalog in `reference/` (a
rendering for people, and the user asked for the game's files); building it in
`build_reference.py` (a minute and 520 MB for a list that needs a second); bound and not bound
interleaved in the game's order (two sections per group show "clearly" which is which, as the user
asked); suggesting tap / hold shares (`rig.json` does not say which controls are momentary); a
hand-kept note per action (a second place for what root `AGENTS.md` §4 and `reference/ISSUES.md`
say; an idea for later, if the user wants the reasons on the page); waiting until the archive has
sat unchanged for 60 s before reading it (the before / after check catches the same case from the
other side; the next thing to add if the launcher turns out to write without moving the file's
time); exit codes 1 to 6 (1 and 2 are Python's own). *Who:* the designer, and review T018,
accepted by the lead, Nov 28. *Source:* `design/actions/ACTIONS.md` §1, §13.

## 10. Telemetry

**TM-1. Supported, as an optional second source.** The game's undocumented local stream (speed,
fuel, balance, gear, power; no position, shields or contracts in this build) got its own stage, and
everything works without it. *Who:* the user, Nov 27, with 5.0 expected to widen the stream; the
optional design is Claude's. *Turned down:* leaving it out. *Cautions kept:* undocumented, two terms
of service clauses unsettled, it may vanish. *Source:* BUILD-HISTORY §15, §3.

**TM-2. Its layout is read from the installed game's program file**, read-only, at start, cached in
`data/`, so it follows a patch by itself. *Who:* the user, Nov 27 ("most reliable"). *Turned down:*
field numbers written by hand. *Source:* BUILD-HISTORY §15, §12 stage 6. **Replaced** on Dec 19, 2026 by TM-30:
the layout is CIG's own published one, and no program file of the game is read.

**TM-3. Switched on permanently by a launcher variable**, `GRPC_CLIENT_SERVER_ENABLED=true` for the
user; no game file touched. Set on Nov 27 by about 1:28 PM (the commit that records it, `5d63066`)
and again after the Windows reinstall later that day. While the game runs, any program on the PC can
read the stream; deleting the variable undoes it. *Who:* the user, Nov 27. *Turned down:* Claude's
recommendation, the variable for one session first; a line in `user.cfg`; off until 5.0. *Source:*
BUILD-HISTORY §15.

**TM-4. One read-only method, enforced in the code.** One request built from one constant,
everything capped at a real snapshot's scale, the program file read only while the game runs or once
unchanged for 60 s. *Why:* the same file names services that act on the game, and review found three
ways past an earlier test. *Who:* Claude's design, hardened by review. *Source:* BUILD-HISTORY §8. **Replaced**
on Dec 19, 2026 by TM-30: CIG's client makes the request, and the rule that nothing here may act on the game
is held by `tests/test_telemetry_static.py`.

**TM-5. Readings stay beside the state, never in it**, so they cannot move the log's facts or reach
the session records; the port comes from the log's own announcement; no text from the stream reaches
the page. **Replaced:** a slot inside the state, and a port pattern that never matched the real line.
*Who:* T029's design, Nov 28. *Source:* BUILD-HISTORY §5, §12 stage 6.

**TM-6. A bad telemetry setting means off**, with the reason in `status`. *Who:* the user, Nov 29,
asked shortly before 1:58 PM, from review T077's finding C. *Turned down:* the default (on) with a warning.
*Source:* BUILD-HISTORY §15.

**TM-7. Where the readings go.** The balance is a strip cell; the rest a band under the strip while
seated; VTOL only on a ship whose VTOL the stream has shown moving (since Dec 4 remembered by its
class for the service's run, TM-17; since Dec 8 moving is a change within one stay, TM-19). *Who:* T029's design; the VTOL
rule, "the recommendation, kept, not formally asked" until it was put to the user with OP-4's builders'
choices and kept by the user, Dec 2, about 4:32 PM. *Source:* BUILD-HISTORY §4 item 14, "the
work queue" item 9.

**TM-8. The band's later cells and shape (Dec 1).** Lights, LAMP and a QT fuel bar under H2; the
band wraps when values are long (since TM-9's rework that matters only past the values measured:
every one of them takes 1 line at 1920 px and 2 at 1080); tighter cells at 1920 px and a key that
shrinks away, after review T136 found a line holding the key alone. Its figures are tabular (Dec 2),
so the cells after Speed hold still while the speed's digits change: proportional, they moved up to
10 px between 1,000 and 1,111 m/s, every second in flight. Every state measured still takes 1 line at
1920 px and 2 at 1080 (T202: 2,688 probes, the 16 MODE words, both looks, the terminal on and off; the
least room in portrait 13.4 px, the longest, and 54.8 in a coupled state). **Replaced:** proportional
figures (Dec 1), kept because tabular ones measured wider (T142); under M3's design AB that no longer
held (review T187). *Who:* the user, each change (the cells from their flight feedback); the figures,
Claude's: proportional from T142's measurement, tabular by the lead's decision (Dec 2, 8:57 PM) on
the condition that every state still fit, which T202 measured. *Source:* BUILD-HISTORY "Where the
build stands"; [`AGENTS.md`][claude], "The ship band and the balance" and "Measured (the
band's figures tabular, T202)".

**TM-9. A mode indicator in the band (Dec 2).** The band's first cell, MODE, shows the ship's master
mode (SCM or NAV, inferred from the stream) and the seat's operator mode (GUN, MSL, SCN, MINING,
SALVAGE, from the rig's own controls, off until an HID reader replaces winmm), in the user's own
words, never toned; the key's ring now follows only what the band shows. As first built (T173) the
cell cost a VTOL ship's band a line; the user chose to redesign it to fit (about 4:20 PM), then
design AB (about 5:52 PM): Flight a row under MODE in the first cell, and VTOL a row under Gear, so
every value measured takes 1 line at 1920 px and 2 at 1080, the longest included, and the band no
longer changes height. *Who:* the user: the indicator and its place (Q2, about 8:55 AM), the
redesign, and AB, asked through the lead; T177's Architect recommended A (Flight under MODE alone),
the lead AB under PG-9. The words' forms, the master rule and the ring's rule are Claude's design.
*Turned down:* accepting the wrap; A; VTOL under Gear with MODE alone, other pairs of cells, tighter
cells, and MODE outside the band. *Source:* `design/modes/MODES.md`,
`design/modes/MODE-CELL.md`; [`AGENTS.md`][claude], "The ship band and the balance".

**TM-10. The MODE cell checked in a ship (Dec 3).** The user flew the Golem on Daymar from 7:41 AM
with the rig's reader on, and reported "when i switched modes the dashboard updated", with the mode
knob and the NAV key. The operator rule's flag (`operatormode.CHECKED`) went True, and the master
rule got a flag of its own beside it (`readouts.MASTER_RULE_CHECKED`, True): a master word the rule
made counts as one checked thing, and the key ring takes none of the rule's readings for it. Each
reading still counts where the band draws it on its own, so MAIN keeps the ring in every ship.
*Why:* the report ("updated") checks the rule's output, the word changing with the key, not each
reading it is made from, so none went into `VERIFIED`: the quantum drive's light is drawn nowhere
else, and MAIN, and the SHD lamp going off in NAV, are still open checks. 5.0's own `master_mode`
reading is not covered; the master flag covers every ship, though only the Golem was flown.
*Turned down:* adding the rule's readings to `VERIFIED`, which would mark MAIN and the quantum
drive's light as compared with the cockpit when nobody compared them. *Left open:* the missile
toggle's GUN / MSL flip, though the operator flag covers it too. Later that morning the user added
that during many combinations of knob and stick-toggle presses, at some point the MODE cell did not
reflect the game ("i did alot of combos of button presses and i just noticed that at some point the
SC dashboard did not reflect correctly"); the case is not pinned down (their closest guess: the
toggle with the knob on Scan or Mining), under investigation in task T216. A split of the operator
check by the press that set the mode was proposed, not built. While MAIN keeps `verified` false
that costs nothing on the page (since VW-10 the page draws no ring for it at all); a test fails the day MAIN goes into `VERIFIED` with the toggle not settled (`operatormode.TOGGLE_REPORTED`, review T212). *Who:* the checks, the user's report;
the flag and its reach, Claude's design (T209, from the lead's brief). *Source:*
`design/modes/MODES.md` §2, "Checked in a ship"; [`AGENTS.md`][claude], "Settled since
stage 5".

**TM-11. The MODE cell's operator rule follows the seat's lists and the master word, and shows "?"
where the game's files leave the game open (Dec 3 and 4, T218, fix round T252).** Each seat has a
list of operator modes per master mode with a default [game]; the rule works every press and every
master switch out under each value of the points the files leave open (`LIST`, `KEEP_ON_SWITCH`,
`TOGGLE_BACK`, `SCM_RETURN`, `TOGGLE_ENTERS` in `operatormode.py`, each None until settled) and shows
a word only when all agree. NAV's quantum mode reads `NAV/QTM`; until Dec 9, with `LIST` and
`KEEP_ON_SWITCH` open, every switch into NAV read `NAV/?`. Most switches come
straight after a seat entry with no operator press seen, and those read `NAV/?` because of
`KEEP_ON_SWITCH` alone (an unknown mode kept, or QTM): `KEEP_ON_SWITCH` False would make them
`NAV/QTM` in every fleet seat whatever `LIST` is (T448, Dec 8). The user's word that evening, "regular
NAV QT mode" in the Liberator [told], came after the quantum drive was engaged, and the game shows its
QT engage and exit hints only in the quantum operator mode [game: display conditions], so by itself
it settles neither constant. **Settled Dec 9 (TM-20):** `KEEP_ON_SWITCH` is False, on the user's
capture of that morning with this word beside it; `LIST`, `TOGGLE_BACK`, `SCM_RETURN` and
`TOGGLE_ENTERS` stay open. The session recorder and the user's captures settle each "?", one constant at a
time. *Why:* the user's rule that unknown
shows "?", not a guess; built without the in-game test T216 had planned. *Turned down:* picking
`masterModes` because CIG's Master Modes guide [ref] agrees with it (which list the seat uses is open
until seen); waiting for the in-game test before building. *Who:* the words, the user (NAV/QTM, Dec
3); building without the test, with "?" where the files leave it open, the user (Dec 3, about 11:57
AM); the worlds, Claude's design (T218), reviewed by T235. *Source:* `design/modes/MODES.md`
§2, "The operator rule" and "The open points"; [`AGENTS.md`][claude], "The rig's inputs".

**TM-12. Two unknown forms: the master alone, and the master with "?" (Dec 4).** "SCM" alone means
nothing has been pressed since the seat entry; "SCM/?" means the operator was known and an event the
files do not settle followed ("?" alone with no master word). *Why:* the two say different things
to the pilot: nothing to show yet, against a word lost. *Turned down:* one form for both (the
question review T235 note 6 raised: with the split, the same kind of press can read "NAV" in one
ship and "NAV/?" in another). *Who:* the
split, Claude's (T218), put to the user; kept by the user, Dec 4, about 10:45 AM ("keep both").
*Source:* `design/modes/MODES.md` §2, the wording table.

**TM-13. The pilot seat by its port name, then by its item's name (T218, fix round T252).** Nothing in
the seat item says pilot and the vehicle definitions are encrypted. A pilot port first
(hardpoint_seat_pilot, hardpoint_pilot_seat, hardpoint_seat_pilot_left, hardpoint_pilot_chair);
with none, the seat item named `_Pilot`, not a co-pilot's (review T235 item 2: the Ironclad
Assault's sits on a remote-turret port); with none, one record shared by every seat not named for a
turret. Otherwise no record. *Why:* the stream marks the pilot's seat, and the lists come from the
seat item the loadout puts there [game]. *Who:* Claude's (T218, T252), from the game's files.
*Source:* [`AGENTS.md`][claude], "Reference data: what a reader must know", the Ships row.

**TM-14. A seat whose record is not known follows every record (Dec 4, fix round T252).** A seat not
the pilot's, no seat reported, or a class the table lacks or has no record for: the rule follows
every distinct record of the table (12 of 14) and shows a word only when every record gives it, so
knob 19 (Scanning) reads SCN and knob 20 or 21 reads "?". With no table at all, the rule before
T218. *Why:* T216 §4.2's fallback (the knob's word, GUN and MSL "?" only in NAV) gave MINING and
SALVAGE in seats that may not allow them (review T235 item 3). *Turned down:* that fallback. *Who:*
the lead's decision under the user's rule that unknown shows "?" (Dec 4). *Source:*
`design/modes/MODES.md` §2, "The operator rule".

**TM-15. The session recording holds readings and the operator mode (Dec 3).** For every run of the
game the service writes a file of its own under `data/record/` with the rig's presses, what it sent
the page (the MODE word among it), the game's readings as they change and its own marks, so that
Claude can settle afterwards, from the recording, `Game.log` and the user's captures, what the
retired flight checklist asked. TM-5 ("Readings stay beside the state, never in it") and the mode
design's "Nothing of it is stored or logged" still hold for `state.json`, the summaries, `status` and
`service.log`: the recording is the one exception. The switch, `record.enabled`, is off in the code
and on in the user's own `config.json`, judged alone and failing closed; it is not in the settings
pop-up. *Who:* the user, Dec 3: "just record all the stuff i do in all the sessions and leave that
recording system on by default and we can turn it off in a few days or whatever once you feel you
have enough data"; off in code and on in their config, and no pop-up switch, their answers relayed
about 12:22 PM (review T223's recommendations). The recording's contents, bounds and file rules are
T220's design (DP-10). *Turned down:* on in the code (every clone and test instance would record),
the raw stream, axis values at the poll rate, rows in `service.log` or the summaries. *Built so
far* (2026-12-04): the writer and the setting (stage R1), the rig reader's part (R2) and the
service's part (R3), so a `config.json` with the switch on records each run of the game, and the
reader (`scdash.py record`, R4); the mode design's line holds everywhere but the recording. *Source:* T220's design (git-ignored notes);
`design/modes/MODES.md` §2; [`AGENTS.md`][claude], "The session recorder" and "The
session recorder in the service". **Amended Dec 9 (T539):** the recording now also keeps the game's
state for after the game (every reading as a value, and the closing state in `last.json` and
`closings.jsonl`: TM-21), so it is the dashboard's memory of the last session; the user confirmed on
Dec 9 (T539's question Q3, as recommended) that the recorder stays on for good, with its limits as
they are (30 days of recordings, at most 512 MB).

**TM-16. A recording may mark a binding flown (Dec 3).** When a direct control's reading follows it
with every precondition of the design's §7.2 met (`agreed`), the recording's reader may say the
binding works in a ship, with its evidence lines; the lead writes it into `reference/ISSUES.md`
("flown, by the recording of <date>"). *Who:* the user, Dec 3, about 12:22 PM (the recommendations
of T223's questions). The preconditions are the design's. The reader (`scdash.py record`, stage R4,
built 2026-12-04) gives no `agreed`, `differed` or flown that the recording does not support: what
it cannot settle reads `seen` or `not yet`. A verdict that rests on a reading not changing is watched
5 s past its window (the page stays fresh only 3 s into a silence of the stream); an unexplained
master flip and a skipped knob detent are never `differed` (a missed press, the keyboard and a fast
turn look alike); a ship without VTOL is never `agreed` from the stream, which reads DEPLOYED on an
unpowered VTOL ship too (T262's rulings, built by T261 and T270). *Source:* T220's design §7.2, §7.3
(git-ignored notes); [`AGENTS.md`][claude], "The session recorder's reader".

**TM-17. The VTOL row remembers a ship's class for the service's run (Dec 4).** TM-7's row under
Gear is drawn only for a vehicle whose VTOL the stream has shown other than DEPLOYED (a ship without
VTOL always reads DEPLOYED). T265 found that the flag went with the vehicle's key, so leaving the
seat and sitting down again with VTOL out, one message without the vehicle's name, or a lost stream
hid the row until the VTOL moved again. Now `readouts.Readouts` remembers every class whose VTOL it
has seen moving for as long as the service runs: the class the band names the ship by, never an
entity's or a player's id, in memory only (nothing written), at most 64, the one whose VTOL moved
longest ago going first. A vehicle with no class keeps the old rule. **Replaced** for what counts as
moving, which was any word other than DEPLOYED: a change of the VTOL word within one stay, the only
thing that remembers a class (TM-19, Dec 8). The Liberator still draws no
row: the likeliest reading is that its VTOL thrusters are fixed and always on, so its reading never
leaves DEPLOYED [inferred, T265, from the game's data; the first recorded Liberator flights
settled it in part on Dec 7: the reading never moves, but reads RETRACTED after a bed respawn, TM-19]. *Who:* the user, Dec 4, about 1:50 PM (T265's option 2), not T265's recommendation. *Turned
down:* that recommendation, the rule kept as it was with the reason written down; a per-class flag
from the game's files (forced on, the Liberator's row would read "Out" for ever, and T262 had turned
down a hand-kept class list). *Source:* T265's notes (git-ignored); [`AGENTS.md`][claude], "The
ship band and the balance".

**TM-18. No dashboard alerts from the stream's warning lights (Dec 5).** The stream has ten warning
lights, among them hit, missile and shields; the dashboard raises no alert from them. *Why:* the
game's own HUD and sound say them sooner and closer to the eye. *Who:* the user, Dec 5, between
about 6:00 and 6:45 AM (the recommendation), a question review T301 raised on the plan for every
activity. *Turned down:* missile, hit and shield warnings as alerts. *Source:*
UPDATES §11 (b), §13. **Amended on Dec 19, for the missile alone:** an incoming missile
raises an alert (PG-33); the other nine lights still raise none. It came with plan T1049 ("everything the 5.0 telemetry
now offers"), which had not weighed this entry. Asked about 9:30 AM, with this answer of Dec 5 in front of them, the lead's
recommendation to take the box out, and that it can light up to a second after the game's own warning, the user chose "Keep it" [told].

**TM-19. The VTOL row only for a VTOL reading that changes within one stay (Dec 8).** TM-17's
"shown moving" is now a change of the stream's `vtol` word between two messages of one stay (the
vehicle's part, from its first message to the seat left, the stream lost or another vehicle's key),
both read past the stay's settle second; a reading UNSPECIFIED is no word, and only such a change
remembers the class (TM-17's memory kept; the stay's class, also when a later message of the stay
first names it). **Replaced:** any word other than DEPLOYED, which took a stay's first word for a
move. *Why:* on Dec 7 the band drew a VTOL row ("Out", 20 minutes from 8:14 PM) for the Liberator,
whose reading never moves: DEPLOYED after a retrieval and in flight, RETRACTED after a bed respawn
(four recordings of Dec 7 **[seen]**, T461), and the MTQ's VTOL switch moved neither: pressed in
DEPLOYED stays on Dec 7, and at 5:49:40 to 5:49:42 AM on Dec 5 while it read RETRACTED (recording
`run-2026-12-05T13-24-39`) **[seen]**, with no change. The stay begun RETRACTED after the 7:48 PM respawn marked its class, and the later stay drew
the row from memory: the recording's check U1 read `differed`. A power-on DEPLOYED to RETRACTING is
a change, so the Golem keeps its row **[seen, recordings of Nov 27 and Dec 7]**. *Cost, accepted by
the user:* a VTOL ship sat in with its VTOL already in, of a class the service has not seen change
in this run, draws no row until its VTOL moves. *Who:* the user, Dec 8, by 6:06 AM: "Yes, change
it", asked by the lead with T461's finding and that cost; that the settle second's word is not read
(its first message can be partial, `SETTLE_S`) is Claude's design (T464). *Source:* T461's and
T464's notes (git-ignored); [`AGENTS.md`][claude], "The ship band and the balance".

**TM-20. A switch into NAV goes to NAV's default: `KEEP_ON_SWITCH` is False (Dec 9).** On a master
switch the seat takes the new master's default operator mode, not a mode it was in that the new
master also allows. So a switch into NAV reads `NAV/QTM` in every seat of the fleet (the CombatSeat,
SalvageSeat_Missiles and DRAK_Golem_MiningSeat records), from a seat entry with no press seen or
from any SCM mode, under either `LIST`: both arrays give NAV the default QTM in each. Only a seat
whose record the table does not know can still read `NAV/?`. `LIST` still decides a knob detent 17
or 18 and the toggle in NAV, and `SCM_RETURN` a switch back to SCM; both stay open (TM-11). *Why:*
the user's Game Bar capture of Dec 9, 8:26 AM, shows the Golem OX's HUD at "NAV QT" with a quantum
target set while the band read `NAV/?` [seen]; their word of Dec 8, about 6:02 PM, "regular NAV QT
mode" in the Liberator after a seat entry and the NAV key [told]; and the game shows its "QT ENGAGE"
hint only in the quantum operator mode [game: display conditions]. Neither the capture nor the word
comes from a switch made from Scan or Mining with no quantum target or jump between, so that the
game never keeps a mode NAV allows is not seen [verify]. *Who:* the user's request, Dec 9, about
8:27 AM, to remove the "?" ("please get rid of that question mark"); the constant settled by the
lead's ruling on it (task T507). **Replaced:** `KEEP_ON_SWITCH` open (None), with every switch into
NAV reading `NAV/?`. *Source:* `scdash/operatormode.py`, `KEEP_ON_SWITCH`'s comment;
`design/modes/MODES.md` §2, "The open points"; task T507 (on `main` Dec 9, `f4f0844`).

**TM-21. The recorder keeps a closing state (Dec 9).** *What:* the last known value of each item (a
`tel` reading under its name, the page line's state, place, ship, view and mode words as
`page.<key>`) with the time it last held, folded from the recording's own lines by one module the
writer and the readers share (`scdash/closing.py`), so the file on disk and a fold of the recording
agree by construction. *Where:* `data/record/last.json` (written at the first beat after "game gone",
at the close and every 30 s while open and changed, carrying earlier items forward across
recordings) and `data/record/closings.jsonl` (one line a recording, kept for good, cut to its newest
half past 32 MiB), both git-ignored; read by `python dashboard/scdash.py last`. *Who:* the user's
request of Dec 9 (DP-10's amendment), and their answers that day to T539's questions, each as
recommended: the idle view shows the last balance and the last ship's fuel with their times (Q1, a
Designer's stage), each session's closing state is kept for good (Q2), the recorder stays on (Q3).
The design is plan T539's (git-ignored notes). *Turned down:* a tracker of its own in the service (a
second filter to keep honest), a `last` line in the recording every minute (120 to 240 KB an hour),
the index (its entries go with the rotation), the figure in the `page` line (the checks read the
flag). *On the page* (stage K2): the user chose, Dec 9 about 2:50 PM, from the Designer's captures
(T543), variant 2, a "Last known" block in the idle view (the balance, the last ship and its fuel, each
with its time), and the hand-over: the last known balance stays in the strip's aUEC cell while the game
starts, until the live balance arrives. Turned down: variant 1 (a "Last ship" block and a strip cell
with no game), and the first plan's rule that `last` reaches the page only while no game runs. The
payload's key is `last`; the idle model's is `last_known` (its `last` was taken by the hello line: the
lead's ruling, Dec 9). *Source:* [`AGENTS.md`][claude], "The session recorder" ("The closing state"),
"The closing state on the page" and "The closing state's reader".

**TM-22. Checks K1 to K7 judge only what the recording saw whole (Dec 10).** The page's projection
gained twelve keys for them (stage RC1: counts, bools and the board's own words, never an amount, a
mission id, a title or a place; the pin's service marks "pin set" and "pin cleared" carry no field:
rulings U126, U127). The lead's rulings on review T591, each built in task T596 (`210c431`):
- **F1:** a K check asks first whether the recording saw its window whole (`unseen`, as the older
  checks ask): a window past the recording's end or over dropped lines is "not yet", never agreed or
  differed.
- **F2:** a "complete" notice logged with no objective left open, a few ms after the cargo push that
  completed it (in the 84 logs on this PC on Dec 10, 4 of the 32 complete notices, each 2 to 10 ms
  after a completing push), counts with that push,
  so check K5 judges the push's group instead of passing it by.
- **F3:** check K7 reads the pin only on the pinned contract's own block (a view drawing another
  contract is no evidence either way), and a pin that reads false from 5 s before its contract's end
  on is the end's: noted, no verdict.
- **G1:** the plain `scdash.py record` printout leaves out the "objective upserted" lines (1,356 over
  the 48 recordings on this PC on Dec 10); they stay in `--json` and in the checks' log.
- S4, a small fix the review offered: check K2 judges the tracker's word only when it changes.
*Who:* the lead, Dec 10, on the Reviewer's findings (task T591); open to change. *Turned down:* none
recorded. *Source:* [`AGENTS.md`][claude], "The session recorder's reader" (the K checks).

**TM-23. The facts checks K8 to K15 read stay in the checks' log (Dec 10 to 11).** RC2's new facts (the end
line's reason as "timeout" or "other", the contracts held at an earlier session's end, the seat at a
knob press, a law alert's word, the contract rule's condition, the time to an accept's first
objective notice, an encounter's class, an own ship's channel) are read the way RC1's are, from the
state before and after each event, but they go only into the log the checks read
(`recordread.K_FIELDS`, `log_read`'s third value): `log_entries`, `record --json` and the plain
printout keep RC1's entries as they were, with one new printed kind, `channel_joined` with `own` (the
ship's name and owner are never kept). Five of the eight only gather evidence (K8, K9, K13, K14,
K15: noted, whatever they see); K10, K11 and K12 compare the page with the log. *Who:* the lead,
option (b), ruled when RC2 landed on Dec 11, on the question RC2's Worker sent at about 8:24 PM on
Dec 10 having built (b) (task T599). *Turned down:* option (a), the
new facts on RC1's existing log kinds, which changes what `record` prints and `--json` holds for every
older recording. *Built:* RC2 (`c8685df`, Dec 11); over the 48 recordings on this PC no verdict of K1
to K7 or the older checks changed. *Source:* [`AGENTS.md`][claude], "The session recorder's reader";
UPDATES §8, §14.

**TM-24. The rest of the mode design's answers (Dec 2).** The band's QT row stays as built, so it
appears by itself when a patch sends the quantum fuel; on 4.10 the game sends none, as far as the two
recordings and the stream's layout show (Q5, the lead). After a quit from the game's menu the RSI
Launcher comes back to the front with the focus on Launch, so a stray spacebar starts the game again:
the dashboard closes the launcher's main window the polite way (`WM_CLOSE`, as a click on its X),
once per quit, with `window.close_launcher_after_quit` (Q6, the user, about 9:01 AM; stage LW). It is
the deliberate exception to SV-11's rule that the service closes only its own window, exactly as wide
as `dashboard/AGENTS.md`, "Closing the RSI Launcher's window after a quit", draws it. In Mining the
MODE cell says `MINING`, and the laser's fracture or extract, which rests on an assumed start state,
is built behind `operatormode.LASER_TRACKING`, off until checked (Q7, the user, by about 12:35 PM,
from review T166's finding 2). *Turned down:* the master mode only, or nothing until the game sends a
mode (the user chose the rig's controls; 5.0's layout adds a master mode only [ref]); the browser's
Gamepad API for the rig (the window never has the focus in flight, and whether Chromium gives an
unfocused window gamepad data is not known [verify]); a permanent QT dash, or no QT row (Q5).
*Who:* the user (Q6, Q7) and the lead (Q5), each the recommendation, through the lead. *Source:*
`design/modes/MODES.md`, "Decided (2026-12-02, about 8:55 AM)", §4, §7.

**TM-25. The rig reader reads the MTQ and the AB6 as USB HID devices (Dec 2).** One overlapped
`ReadFile` per device per poll, at 20 Hz, where every queued report's watched buttons count (two
presses whose release the read got are two edges; what a full queue dropped stays unseen); the
devices found through cfgmgr32's interface list, looked up every 10 s while one is missing; a settle
window of 0.5 s from a device's first state; the thread started only once a log session that began
after the game appeared has logged its joystick list, so the game opens its devices first; the cost
target the lead's 0.5 % of one core. winmm's backend is removed, not kept unused. A press made while
another window is in front shows the operator mode as unknown until the next press in the game
("Show unknown", the user, Dec 2, about 5:52 PM; stage H2). `HidD_SetNumInputBuffers` is held back
(the lead's): a queue of 64 to 128 is the change to try if a press is ever seen missed. *Why:*
winmm cost 2 to 4.5 % of one core; the HID read was measured at 0.30 % beside it. *Turned down:*
counting or dropping presses made outside the game (each wrong if the game does the other); a read
always pending with a thread waiting on it, Raw Input, Windows.Gaming.Input and
`HidD_GetInputReport`; SetupAPI for the lookup (2.4 times the CPU) and arrival notifications (a
callback thread to test); 60 Hz newest-only (over the target alone), 30 Hz and 10 Hz (a gap of about
68 ms a quick tap can fall in); every report parsed with `HidP_GetUsages` (about 2,000 parses a
second while the stick moves); an outside library, hidapi or pywinusb (the standard library covers
it, and an outside package needs the user's yes and a build from source). *Who:* the user (Q-H1);
the design's other choices Claude's (T174), reviewed by T182; `HidD_SetNumInputBuffers` the lead's.
*Source:* `design/modes/HID.md` §2, §9, §10.

**TM-26. What the MODE cell's design also turned down (Dec 2).** A shorter word or an icon (the
dash alone is 116 px of cell at 1920 against 17 px of room, so the label and padding are the cost,
not the word, and icons would replace the user's own words); shrinking the key further (it already
shrinks to nothing and never forces a line); MODE over Flight at Flight's place (MODE would not be
first, against Q2); MODE with Speed (Speed's value changes every second, and its unit widens the
value column by 30 px). A new MODE word is measured in the band before it ships. *Who:* the cell's
design (T177), Claude's, open to change. *Source:* `design/modes/MODE-CELL.md`, "Considered and
rejected", "Decisions".

**TM-27. Force feedback is a second row of LAMP's cell (Dec 13, the user's pick of about 6:19 PM; plan T693,
stage B3b-2).** The ship band says whether force feedback is live in a row `FFB` under LAMP, in the two-row form
of MODE / Flight and Gear / VTOL (`.rd--lamp.rd--two`): form A of the Designer's three (T717). The looks and the
words are the Designer's: the filled accent square and "Live" only while effects play; the empty square and the
reason in `--c-text-2` when nothing is wrong; "Dry run" in `--c-text` with the empty square, never the filled
one, and only in place of "Live"; the octagon and the word in `--c-bad` on a fault; "?" in `--c-text-3` when the
service's status is not known. The word and its kind come from the service's block (`service.ffb`, STATE.md
"Force feedback"), none from the page. Not installed, a replay, or the tests' fence: no row, no `rd--two`, and
LAMP's cell and the band exactly as before. The row is not a reading of the stream, so the band's stale look
leaves it alone. No word for a rig mute anywhere: the user, about 6:26 PM, "the effects switch should be in SC
Dashboard only and not in the rig" [told, through the lead]. Portrait keeps the band's two lines and the view's
height with the suite's longest band values and "Not in front" (`test_page_ffb` V3; the mockup measured 1006 px,
the terminal on). *Who:* the user (form A, the words, "Dry run" only in place of "Live", nothing when not
installed: Dec 13, about 6:19 PM; no rig mute: about 6:26 PM); the Designer's looks and words (T717). Built in
T737 and T739. *Source:* `design/ffb/DESIGN.md`, Part 1; the plan's §7.

**TM-28. The stream's reader is chosen by `telemetry.source`: `own`, `both` or `sdk` (Dec 18; plan T1009
stage S4a).** `own` (the default until the plan's stage S6) is the dashboard's own decoder, unchanged;
`both` runs CIG's bridge beside it and compares, the page still fed by `own`; `sdk` is the bridge alone,
with no passphrase in Python (the switches read alone, `telemetry_auth.read_switches`) and no fallback.
`telemetry.capture` has the bridge record in `both` and `sdk`. A wrong value means off, as for `enabled`.
In `sdk`, and for the shadow in `both`, the gate's second way in opens with no log announcement when the
game runs, the program file is there, the switches do not say telemetry is off and the bridge passes its
check, on the switches' port or 2942: no passphrase count is asked for, since the bridge reads the profile
and reports its own `no-passphrase`. Under the tests' fence a reader the service makes points at a program
that does not exist. *Who:* the plan (Architect, T1009) and the lead's rulings of Dec 18, about 12:20 to
12:25 PM (the fence path, the block's keys, the second way in). Built in T1017. *Source:* T1009's PLAN.md
4.3 to 4.6. **Replaced** on Dec 19 by TM-30: one reader, no setting.

**TM-29. The game's own word first: master mode, jump, operator mode (Dec 18; plan T1009 stage B2).** Where
5.0's stream says what a rule of ours works out, its word wins at once, with no blending and no hold: the
master mode (`master_mode`: NAV, SCM, and STEALTH, a word the rule never gives), the jump (`qt_state`
TRAVELING, every other state none, so the speed shows while the drive aligns) and the MODE cell's operator
(`operator_mode`, with TURRET, REFUEL and INACTIVE beside the rig's words). With nothing sent, UNSPECIFIED or
a word we do not know, today's rule decides; each rule runs underneath all along, so it is right the moment
the word goes. The force feedback's master and jump follow the same words. A reading that changes with no rig
press in the 3 s before it (a Stream Deck key, the keyboard) is `not ours` in the recording checks: an
evidence line, never a verdict. Quantum mode under an SCM word still reads `SCM/?`. Guns mode sends
COMBAT [seen, the capture of Dec 19]. *Open until a recording shows it:* what the Golem OX's tractor
view sends **[verify]**; the rig reference has no mode of its own for TURRET, REFUEL, INACTIVE or STEALTH.
*Who:* the user (plan Q4, Dec 18, about 11:46 AM: "the game's own mode first, the rig-press rule as
fallback"); the plan's R-B4 (Architect, T1009); the words TURRET, REFUEL, INACTIVE the Designer's (T1012).
Built in T1029. *Source:* PLAN.md 5.2 and 5.5.

**TM-30. CIG's SDK is the only path to the game's telemetry (Dec 19; plan T1009 stage S7).** The dashboard and
the force feedback service read the stream through the bridge on CIG's own client (`scsdk/`), and our own
reader is out of the tree: the HTTP/2 and gRPC client, the protobuf decoder, the scan of the game's program
file and its cached layout, every read of the passphrase in Python, the `own` and `both` modes, the comparer.
`telemetry.source` and the force feedback service's `stream_source` are accepted with any value and not read.
*Why:* the user's standing rule of Dec 18 that CIG's official SDK is the primary way to the game's data, and
their word of Dec 19 to switch to it as soon as possible: "we shouldnt need our home grown self made shit
anymore if we dont need to" [told]. *The proof:* both readers side by side over one whole session of Dec 19
(49 min 35 s): the dashboard's comparer paired 2,185 snapshots and the force feedback service's 1,983, every
pair the same, 0 different, the bridge there from the first second [seen]; both services have run on the
bridge alone since 6:29 AM that day. The plan's wait of three more sessions was dropped on the user's word.
*What the proof corrected:* the bridge's `gap` was taken for lost frames and is not: it counts frames the game
built and did not send, one being sent about every 50 ms (dashboard/AGENTS.md, "The frames"), so `status` no
longer prints it. *No fallback:* with no bridge that may run there is no stream, and `status` says why. *What
stays ours:* the one table from the stream's names to readings, the whitelist model, and the old captures of Nov
27 (our own `SCDTLM1` format) under `data/telemetry/`, which are the user's: nothing reads or deletes them.
*Not part of it:* driving the AB6. MOZA's SDK stays the way to the base; CIG's is looked at for force feedback
only where it has something specific to Star Citizen (the user, Dec 19, about 6:40 AM) [told], and its
`force_feedback` part is not filled yet (`ffb/AGENTS.md`). *The way back:* the git tag `own-telemetry-reader`, the
last commit with our reader. *Who:* the user; the plan's S7 (Architect, T1009; the user's answer Q7 of Dec 18:
remove the old reader once the SDK path is proven on LIVE). Built in T1043. *Source:* T1009's PLAN.md 4.7.

**TM-31. The model holds every field the game fills, once a second (Dec 19; plan T1049 stage EM).** Only the four private paths (the player's handle, the contract's and the
shard's ids and the shard's name) stay out; the force feedback part, which the game does not fill yet, is counted and no more. Everything moves with the one sample a second the
band already had, flight instruments included. **A fuel of 0 is an empty tank only while the engines' power is on** (the lead, Dec 19; both tanks): with it off 5.0 reads hydrogen at 0 in every
frame [seen], so that 0 is "not known" and raises no red and no alert. A weapon is named from the game's own records (`ship_weapons.json`), since the stream sends its class. *Who:* the
user's word (VW-70); the plan's choices (Architect, T1049), open to change. *Turned down:* a faster road for the instruments. *Source:* `AGENTS.md`, "The whole frame in the model".

**TM-32. The locks are not shown (Dec 19).** The stream's lock state says one thing per ship and never changes, whatever the locks do, so the page warned of "Unlocked" in amber with every door and
port locked. Doors open or closed stays, which follows the switch within a second. *Who:* the user ("its not true", 7:40 PM); the lead took the line off the same minute. *Turned down:* showing it without
the amber: a reading known to be wrong is worse than none. *Source:* `AGENTS.md`, *Known limits*, "The stream's lock state".

## 11. The Claude terminal

**TL-1. A real terminal in the page, running Claude Code and nothing else**, started by the dashboard
in the project root, so the user can alt-tab to it in quantum and ask with nothing typed first. *Who:*
the user asked for it, Nov 27, after the build had started. *Turned down:* a read-only question box; a
separate Windows Terminal window. *Source:* BUILD-HISTORY §15, §4 item 17.

**TL-2. Claude starts with the window**, ready when the user looks, at about 200 MB for the session.
*Who:* the user, Nov 27. *Turned down:* Claude's recommendation, start on first use to save the
memory. *Source:* BUILD-HISTORY §15.

**TL-3. xterm.js as its authors' pinned release file**, with its license and SHA-256 checked by a
test; nothing fetched at run time. *Why a library:* a hand-written terminal would be the riskiest code
in the project. *Who:* the user, Nov 27: one case decided under SP-3, not a rule for other libraries. *Turned down:*
Node.js and a build from source. *Source:* BUILD-HISTORY §15, §5.

**TL-4. What the dashboard's Claude knows at start.** First `SCBOT.md`, added to the system prompt
with a line saying no ramp-up runs unless asked. **Replaced** (Nov 30): a prompt of its own,
`prompts/SCBOT-DASHBOARD.md`; its three questions answered: it writes memory and the game plan page
when asked, it keeps play notes, and the guard labels it DASH-N (T105). *Who:* the user, both times
(Nov 27; Nov 30); loading the brief without a ramp-up is Claude's design. *Source:* BUILD-HISTORY §15,
§12 stage 4b.

**TL-5. Only the dashboard's own window reaches the terminal.** The window the shortcut opens gets a
one-time key, traded for a cookie; a plain tab keeps every view and its terminal region says to open
the window. *Why:* the page's token stops web pages, not local programs (review, Nov 27), and a
browser extension allowed on every site could type into Claude (T020's reasoning). *Who:* the user,
Nov 28, about 2:15 PM (the recommendation). *Turned down:* any page with the token; the window plus a
check of each connection's process; the repo folder locked to the user. *Source:* BUILD-HISTORY §15,
§8.

**TL-6. Its settings stay in `config.json`, trusted as the user's own**; the refusal of risky
arguments is best effort. *Who:* the user, Nov 28, about 7:50 PM (the recommendation). *Turned
down:* a private settings file with an allow-list. *Source:* BUILD-HISTORY §15.

**TL-7. After a restart, a waiting Claude.** After a Windows restart the first window shows a waiting
Claude; "continue or start new" only when a page was open at the restart (within 120 s). A
conversation is continued by its own id, never `--continue`, which could take another session's in
this folder. *Who:* the user, Nov 28, about 7:50 PM (the recommendation); the id rule Claude's design.
*Turned down:* asking after every cut-off run. *Source:* BUILD-HISTORY §15, §12 stage 4b.

**TL-8. Fenced on every side.** The program and its arguments come only from the settings; never with
approvals off; a job object ends all it started; nothing it shows is kept; its output comes by
`fetch()` with the token in a header, not in an address (review of stage 2). *Who:* Claude's design.
*Source:* BUILD-HISTORY §8, §12 stage 4b.

**TL-9. Its region, and the window it holds open.** A column down the right in landscape (41 %, at
most 780 px); a band across the bottom in portrait. **Replaced:** a band of 720 px (37.5 %), which
the user found too large: now a quarter (T108, Nov 30), with a 300 px floor in short portrait frames
(T142, Dec 1). The window is not closed after the game while the terminal is in use. **Replaced**
for the close the RSI Launcher's exit makes: that one is made with the terminal in use too (TL-12,
Dec 7). *Who:* the user
asked for 20 to 25 % (Nov 30); Claude chose a quarter and the 300 px floor; the column and the hold,
Claude's design. *Source:* BUILD-HISTORY §11; [`AGENTS.md`][claude], "The arrangements".

**TL-10. Cleared to be on, with a switch on the page (S4).** The user cleared it once the panel was
reviewed, provided they had a toggle, and has since used the switch (off in the live settings on Dec
1 at 2:35 PM). The switch acts at once; On starts a new conversation; Off ends Claude at once with
no confirmation; closer spacing below 1200 px high. *Who:* the user, Nov 30: the clearance about
11:26 AM, the switch shortly before 11:59 AM (On and the spacing as recommended; Off against the
designer's advice to confirm). *Turned down:* asking "continue or new" at On; a confirmation before
Off; a switch that waits for a restart. *Source:* BUILD-HISTORY §15, "Where the build stands";
`design/settings/S4-terminal-switch.md`, "Decisions".

**TL-11. A quieter start**: no working folder shown and no prompt suggestions (T110). *Who:* the
user's ask, Nov 30. *Source:* [`AGENTS.md`][claude], stage 4b-A; the top of BUILD-HISTORY.

**TL-12. The window closes with the RSI Launcher, the terminal in use or not** (T447). When the
user quits the game and the RSI Launcher exits, the window the service opened is asked to close
even while its Claude terminal is in use: a conversation there can be picked up again with
`/resume`. Only that close loses the hold; the close set for the game's exit while the launcher
stays open (`window.close_after_game_minutes`) is still held while the terminal is in use, as
TL-9 has it. The close's log line then ends ", with the terminal in use" (yes or no only, never
what was typed). **Replaced:** TL-9's hold on every close, Claude's design until then. *Why:* on
Dec 7 at 6:21:22 PM the launcher exited while the terminal counted as in use (a key within the last
30 minutes), and the window stayed open (T446, from `service.log` and the session recording
**[seen]**). *Who:* the user, Dec 7 at before 6:28 PM: "Close with the launcher", asked by the lead with
that finding; that the game's own close keeps the hold is the lead's reading of the answer. Stage
L1's rule was already theirs (Dec 2: "SC Dashboard should exit when RSI Launcher exits only at
that time"). *Source:* [`AGENTS.md`][claude], "Closing with the RSI Launcher";
`design/modes/MODES.md` §3.

**TL-13. The window closes with the RSI Launcher whoever opened it, and at once** (T452). When the RSI
Launcher exits, the dashboard's window is asked to close whether this run of the service opened it, an
earlier run did, or the shortcut or `open` did. It is recognized by the profile folder its browser runs
from (Chromium's own marker for `window.profile`), never by a title or a command line, so no other Edge
window can be taken for it; a dashboard tab in the user's own browser is left alone. The exit is the
first look that finds no launcher process, and a wait on the launcher's processes (a handle that can
only wait) makes that look happen as the last one ends: the close is asked within a second, where it
was 5 to 10 s. **This entry supersedes the mode design's Decided Q3 of Dec 2** ("Which window the launcher
closes: Only the window the service opened", the user), for the launcher's close. **Also replaced:**
the two looks 5 s apart that rode through a restart of the launcher (T170, T191): a launcher that
closes and comes back now closes the window; and "no handle to any process", for the launcher's
processes alone (SV-6, none to the game's, stands). **Kept:** the game's own close stays with a window
this run opened; a launcher that exits while the game runs waits for the game's exit (Q4); TL-12.
**Two things that follow, told to the user:** a window opened by hand before play closes when the
launcher restarts itself at its own start (the mode design recorded one closing and coming back
3.4 s later), and comes back with the game; and a window stays open when the service started after the
launcher had already gone, because that run never saw a launcher exit. *Why:* on Dec 7 a service
restarted in play at 7:12 PM owned no window, and at 7:31 PM the launcher's exit closed nothing
**[seen]**. *Who:* the user, Dec 7 at about 7:31 PM: "can we please fix this so SC dashboard exits at
the exact same time we kill the RSI launcher"; that a window opened by hand closes too: the user's
answer, Dec 7, 2026, by 8:36 PM: "Yes, always close"; the recognition rule, the wait and the end of
the ride-through, Claude's design (plan T452). *Source:* [`AGENTS.md`][claude], "Closing with the RSI
Launcher"; `design/modes/MODES.md` §3.

**TL-14. What the terminal switch's design turned down.** The switch restarting the service (a
restart costs the token, the catch-up, the actions step and the window opened with the game, and a
stop would end Claude for every change); registering the terminal's routes when the switch turns on
(routes registered while the server runs make the guard's rule a matter of timing: a gate after the
guard gives the same refusal without it); a plain 404 while off (the routes exist, and 503 with a
reason says what is going on to a page served on a moment ago); loading xterm.js into a page served
off, with a nonce in every page's policy (it widens every page's policy for a page that may never
turn the terminal on); a switch control (`role="switch"`) in place of the two cells (a new kind of
control in a pop-up whose other choices are cells); whether Claude runs, sent on the state stream
(every page with the token reads that stream, and nothing needs it since Off has no confirmation);
making the other eleven terminal settings live at the switch-on (not asked for, and a running
conversation's program could then differ from the one it started with). *Who:* the switch's design
(T101) and its review T104, Nov 30. *Source:* `design/settings/S4-terminal-switch.md`, "Deliberately
left out", "Considered and turned down".

## 12. Tests and the build process

**BP-1. One lead, a crew, and decisions asked with a recommendation.** The lead tells crew members
what to do, then reviews and approves; each decision goes to the user as a question, recommendation
first, recorded in this file. *Who:* the user asked for it orchestrated, Nov 27. *Source:* BUILD-HISTORY "How
the build is run"; memory `sc-dashboard-project`.

**BP-2. The crew's model, and the lead's.** Opus 5.5 at xhigh for every SCBOT session and crew
member, the Architect included; Fable 5.2 only when the user names it (Nov 29, about 6:20 PM; no
reason given). The lead sessions came under it on Nov 28, about 10:25 AM. **Replaced:** every
sub-agent on Opus (Nov 27), then Opus by default with Fable 5.2 for design and research, the
Architect on Fable (Nov 28).
**Since then:** four roles, the Architect on Fable 5.2 (Dec 4); all on Opus 5.6 (Dec 21); the
Architect on Fable 5.2 again, the other three and the lead on Opus 5.6 (Dec 25). *Who:* the user, each time. *Source:* memory `scbot-crew-and-context-limits`; the
rule as it stands: `SCBOT.md`, `prompts/`.
2027-01-01, the user: no model is required for any role; the Architect's definition keeps Fable 5.2
("keep that one single line").

**BP-3. The crew's limits.** The lead hands the work to a crew; nothing compacts by itself; each
context stops at a line and hands over in files; only a few crew members at once, none starting its
own. A guard installed on Nov 28 holds them. A typed `/compact` is not blocked: with the install,
automatic compaction is off in the user's other projects too, where no guard runs, and there it is
the way out of a full session (it was OP-3, the crew's question 2). *Why:* the lead's context is for
handing out the work, not doing it; no reason was given for the exact numbers. *Who:* the user, Nov
28, about 7:35 AM; `/compact` left open, Claude's default from the review of the prompts (Nov 28),
kept by the user, Dec 2, about 4:32 PM (the recommendation). *Turned down:* blocking a typed
`/compact` too, so that a session at its line can only close. *Source:* memory
`scbot-crew-and-context-limits`; BUILD-HISTORY "Questions waiting" row 2; the rules as they stand:
`SCBOT.md`, `prompts/`.

**BP-4. One piece, one fresh builder, one reviewer, one commit.** Builder, the lead's checks, a
reviewer that tries to break it on a frozen copy, a fix round, the reviewer's confirmation by running,
one commit pushed at once. Every review found real faults the tests had missed. *Who:* Claude's way of
running it; a commit per stage is the user's ("keep shipping to git as you approve the work so its not
one huge commit", Nov 27). *Source:* BUILD-HISTORY "How the build is run".

**BP-5. Reviews go to the Architect; security code as conformance.** Reviews moved from Workers to
the Architect on Nov 28, because the user's description of that role names review; the user kept that
default on Dec 2 (a pass that is mostly running things may still go to a Worker; it was OP-3, the
crew's question 1). After an Architect reviewing the window key was stopped by the
model's safeguards (Nov 29, about 6:15 PM), a review of security code is briefed as conformance
against the written design. *Who:* the move, Claude's reading of the user's role description, kept
by the user, Dec 2, about 4:32 PM (the recommendation); for
that one review, the user chose a conformance review on a Worker (T083, Nov 29); briefing every
security review as conformance from the start is Claude's rule drawn from it. *Turned down:* reviews
back with Workers, as on every stage before Nov 28. *Source:* BUILD-HISTORY "Questions waiting"
row 1; memory `scbot-crew-and-context-limits`; the rules as they stand: `SCBOT.md`, `prompts/`. *Since Dec 4*
(the user; SCBOT-2's crew-roles change, `6cec919`): anything built or drawn is reviewed by a
Reviewer (`scbot-reviewer`, Opus 5.5), a plan by a second Architect (Fable 5.2), and a Worker no
longer takes review passes (a mutation run, the confirming run after a fix round); what this entry
says above about reviews going to the Architect is the record of Nov 28 to Dec 4.
[`prompts/notes/GUARD.md`](../prompts/notes/GUARD.md#questions-waiting-for-the-user), "Questions waiting for
the user", cites BP-5 as the record.

**BP-6. Habits the build learned.** A fix round goes to a fresh builder once the old one is past
about 60 % of its context; the lead tests exactly the tree it commits; parallel builders work in git
worktrees. *Who:* the lead, from what went wrong. *Source:* BUILD-HISTORY "How the build is run".

**BP-7. Unfinished work is snapshotted to a branch**, `wip-dashboard`, after the privacy scan, and
the branch is deleted once all of it is on `main`. The remote branch was deleted only with the
user's OK (first given Nov 28, 11:27 AM, after the permission system declined it). **Replaced**
(Dec 2, about 7:25 AM): cleanup needs no approval, the user's word ("you dont need to ask me to
clean up anything"), so the work-in-progress branch on GitHub, worktrees and their branches and
scratch copies are removed without asking (`SCBOT.md`, "What needs no approval, and what does").
*Who:* the user, Nov 27 ("make sure we keep pushing to git so nothing is lost"), each remote
deletion until Dec 2, and the Dec 2 rule; the mechanism is Claude's. *Source:* BUILD-HISTORY "How
the build is run"; memory `sc-dashboard-project`; `SCBOT.md`.

**BP-8. Tests never touch the live dashboard or the game.** Temporary folders and free ports, never
port 47826, the live data or the real scheduler; no test reaches the real `claude` or the user's
running game (T141); test browsers stay out of Alt+Tab (T114, from the user's counts). *Who:*
Claude's design and the reviews. *Source:* BUILD-HISTORY §13, "How the build is run".

**BP-9. A parallel runner and the test routine.** For a small change, the files it touches; the whole
suite through `tests/run_parallel.py` before any stage or fix round lands (about 4 minutes at -j 10,
36 serial). *Who:* the user, Nov 30, about 4:26 PM, after asking why the suite took so long. *Source:*
[`AGENTS.md`][claude], "Running".

**BP-10. Restart the live service without asking**, even with the game or the panel's Claude
running: read `status` first, tell the user after. *Who:* the user, Dec 1, about 12:50 PM. *Source:*
BUILD-HISTORY "How the build is run".

**BP-11. One session for this plan.** From Nov 29 one session works on this plan only, and another
holds the game plan page and the game memory it writes from. *Who:* the user, Nov 29, at 11:36 AM.
*Source:* BUILD-HISTORY "the work queue".

**BP-12. The end of the build.** The in-game checks wait for one session once telemetry, the
terminal and its switch are done ("no rush", Nov 30); the flown test session, stage 5, comes once
every feature is built (Dec 1, about 7:50 AM). The plan is kept whole as the build's history under a
new name, with this file as the record of decisions (Dec 2, about 5:31 AM). **Replaced:** BUILD-HISTORY §16's last
item, which said to cut the plan to a short record or delete it. **Replaced** (Dec 11): the plan files
and the design folder left the tree; BP-15. *Who:* the user, each part.
*Source:* BUILD-HISTORY §15, §16, the top of BUILD-HISTORY.

**BP-13. The set-up list reaches GitHub over HTTPS only.** Where `README.md`'s fresh-install list
fetches the repo, it uses `gh repo clone` or the HTTPS address, never SSH. *Why:* since Nov 27 this
PC reaches GitHub only over HTTPS, signed in through the GitHub CLI, and holds no SSH key. *Who:*
the user's instruction. *Source:* BUILD-HISTORY §16.

**BP-14. The tests read a fixed test fleet (Dec 7).** The dashboard's tests do not read the user's
fleet: `tests/scdash_testlib.py` sets `SCDASH_TEST_FLEET` to `tests/fleet_fixture.json` (the eleven
ships of Nov 23, each by the game's name of its class), and every `RefData` built without a `fleet`
argument, in the test process and in every process a test starts, reads its fleet from that file.
`tests/views_baseline.py` names the file itself, and the READMEs' captures (`screenshots/capture.py`)
show the test fleet. Only these tests read the real fleet, on purpose: `test_reference.py`'s fleet
tests; `test_fleet.py`'s `RealFleetTest`, which ties every ship of the real fleet by its own name
without naming one; and three of `test_fleet.py`'s `SeamTest` checks, which compare the real fleet's
classes with what `RefData(fleet=refdata.OWN_FLEET)`, an empty variable and a process without the
variable read. A fleet file that cannot be read gives an empty fleet, never the real
one. *Why:* the fleet changes whenever the user buys or melts a ship, and on Dec 7 one such change
broke 79 behavior tests that were about something else. *Who:* Claude's design (the Architect of
T442), open to change. *Turned down:* pointing the tests at each new fleet (the next change breaks
them again); a fixture copy of every reference table (eleven files to keep in step with the game).

**BP-15. The build's plans and designs leave the tree (Dec 11).** The first build's plan and record
(`BUILD-HISTORY.md`), the plan for every activity (`UPDATES.md`), the survey of what each activity
leaves in the log (`SURVEY.md`) and the features' designs with their mockups and captures (`design/`,
192 files) left the tree. They are in the repo's history at the tag `dashboard-build-plans`, which
this file's head and `dashboard/AGENTS.md`, "Where the rest is", name. Before they left, each was
audited section by section against the kept docs: what was still in force and in no kept doc went in
as an addition, a rule or behavior to [`AGENTS.md`][claude] or [`STATE.md`][state], a stage's name to
`AGENTS.md`'s table of them, a decision to an entry here (SV-13, VW-48 to VW-56, PG-27, ST-12,
ST-13, AC-7, TM-24 to TM-26, TL-14). No other tracked file cites them now; this file keeps them in
its `*Source:*` fields, as history. The user's answers of Dec 11, about 8:15 AM, each the
recommendation, through the lead: the crew's own ids (task ids such as T452, rulings such as U85,
"plan T277") stay in comments and Claude docs, since they resolve in the crew's git-ignored notes on
this PC, and only citations of the removed files were rewritten (Q2); the pointer is a named tag,
not a commit hash (Q3); the root `README.md`'s "Status" is two short lists, "Confirmed in a ship"
and "Loaded, not yet tried", with the history left to the issue log (Q4); and designs are no longer
tracked (Q1, BP-16). *Why:* the user, Dec 11, about 7:50 AM: "lets clean up and remove any old plan
files or update files we made on building the dashboard features - those should all be folded into
the dashboard readme docs or whatever as well as shoring up the repo readme so it includes al the
dashboard docs and info how to use it etc. remember the reop README and other human docs are meant
for humans"; earlier that morning: "this is the time to wrap everything up". *Who:* the user; the
fold as an audit and then additions, one writer per kept doc, Claude's design (plan T604). *Turned
down:* leaving the citations and only adding the pointer (about 900 comments would cite files that
are not there); a commit hash in place of the tag; a second sweep that takes the crew's ids out of
every tracked file (well over a thousand more edits, for nothing a reader of the READMEs would see).
*Source:* plan T604, its questions and the four audits' tables (`.claude/scbot/notes/T604/`,
`T604-A1/`, `T604-A2/`, `T607/`, `T608/`, git-ignored).

**BP-16. Designs are not tracked (Dec 11).** A new feature's design, its mockup and its captures go
under the git-ignored `dashboard/data/design/<feature>/`, on this PC only, where drafts already went;
what the user chooses from a design is recorded here, and the look they chose is the page as built
(`web/style.css`), not a mockup. A design file therefore exists only on this PC: in the backup of
the git-ignored folders, or nowhere. **Replaced:** the tracked design folder, whose
mockup of direction B was the reference for the look (PG-1). *Why:* with the folder gone and the
crew's prompts still sending a design there, it would grow back. *Who:* the user, Dec 11, about
8:15 AM ("Untracked, local only", the recommendation), through the lead. *Turned down:* keeping
direction B's mockup as a Designer's tracked starting point (one mockup that no longer matches the
built page in every detail would stay the reference); keeping the 20 design files and removing only
the mockups and captures (their citations would stay, and most of what the user asked to clean up).
*Source:* plan T604's question Q1 (`.claude/scbot/notes/T604/QUESTIONS.md`, git-ignored).

## 13. Standing by default, not yet put to the user

This group is the one list of the dashboard's questions still open for the user. **None is open
since Dec 2, about 4:32 PM.** The user answered the last five that afternoon, OP-1 in a message
(about 4:30 PM) and OP-2 to OP-5 through AskUserQuestion, each the recommended option, and each
answer is in the entry it changes, with *Who:* the user, Dec 2:

- OP-1, the default look turns from cyan to the rig's blue: ST-1.
- OP-2, the light look's toast shadow follows the look: ST-9 (built by T180).
- OP-3, the crew's defaults, both kept: BP-5 (reviews go to the Architect) and BP-3 (a typed
  `/compact` is not blocked). Since Dec 4 reviews go to a Reviewer, and a plan to a second
  Architect (the user; BP-5).
- OP-4, the builders' choices, all kept as built: PG-5 (a countdown over 3 hours away steps back),
  VW-8 (Combat's contract above the tally), VW-6 (three alerts, the first in full), SV-12 (the page's
  33 s), WN-1 (a browser tab is not the window, "already open" is a message box, the window's own
  icon), SV-2 (no priority in the logon task), PG-6 (the strip's mockup icons not drawn), DP-3
  (`timeline` printing shard names), AC-6 (its two) and TM-7 (the VTOL rule).
- OP-5, toggle A's rows on the rig reference kept undated: RG-3.

The history's "Questions waiting" keeps the table they came from. **A new question** is added here
as the next number, OP-6 on (a number is not used twice), in the shape the five had: what stands, then
*Who* made it, *Recommended* (and whose), *The other way* (and what it costs), *Waits on it* and
*Source*. It stands by default meanwhile, in force as built, and goes to the user with
AskUserQuestion when it is asked, the recommendation first; an answered one moves into its group, and
out of this list. The crew's open questions are in [`prompts/AGENTS.md`][promptsq], and the bindings'
in the root `AGENTS.md` §6.

## Link targets

Every reference link to another doc of the repo is defined here, so a renamed file changes one
block. The removed plan and design files are named in plain text, never linked (BP-15).

[claude]: AGENTS.md
[state]: STATE.md
[readme]: README.md
[promptsq]: ../prompts/notes/GUARD.md#questions-waiting-for-the-user
