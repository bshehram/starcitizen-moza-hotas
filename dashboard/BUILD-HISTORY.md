# Side-screen dashboard: the plan and build history

**This is the dashboard's plan and the record of its build sessions, kept whole by the user's
decision (2026-12-02), and no longer kept current.** The plan below was rewritten as the build
went (2026-11-26 to 2026-12-02), with every session's account, measurement and review. What was
decided and why is in [`DECISIONS.md`](DECISIONS.md); how the code works, where the build stands
and what is still open are in [`CLAUDE.md`](CLAUDE.md); how a crew build is run is in
[`../prompts/CLAUDE.md`](../prompts/CLAUDE.md#how-a-crew-build-is-run). This file was
`dashboard/PLAN.md` until 2026-12-02: `dashboard/PLAN.md` and "PLAN §n", anywhere (older notes
and the text below included), mean this file, and its section numbers are unchanged. Other files
named `PLAN.md` under `.claude/scbot/notes/` are not this one.

**Status: being built, stage by stage. Six sessions so far (2026-11-27 to 2026-11-29); the
sixth (SCBOT-1, from about 5 AM on 2026-11-29) closed in the late morning with `main` at
`7531f5c` (actions C1). "Where the build stands" below is the account of what
exists, what is open and what to do next, in order: start there.** The seventh session
(2026-11-29) landed the scan design's review (`T067`), telemetry 6b-B and settings S2, and
confirmed S3 and 4b-C; outside this folder, the crew's switch to Opus 5.5 only (`3d48fdf`,
`902bcd6`). **The eighth session** (SCBOT-1, from 8:07 AM on 2026-11-30) found **the side
monitor connected** (below), landed settings S3 (`6d66d85`), a test fix (`b976a8f`) and terminal
4b-C (`201559f`, merged onto S3 by a Worker), and ran the second-display checks (`T008`); then
the side-screen fix (`23fbc0f`), the dashboard Claude's prompt (`c9d29b0`), the S4 design
(`c4bd616`), **terminal 4b-D, the panel** (`6e396f5`), **telemetry 6b-C, the ship band and the
balance** (`93230e5`), a page timing fix (`48f769a`), the move of root `CLAUDE.md` §6 to
`reference/ISSUES.md` (`6895cce`), **S4-A, the terminal switch's service side** (`65f4607`) and
**the terminal at a quarter of the page in portrait** (`e174dea`). **The terminal is on in the
live settings** since 2:56 PM, and the user saw Claude running in the panel at 2:58 PM; the live
service runs `65f4607` (restarted at about 4:58 PM).

**The ninth session** (SCBOT-1, from 6:46 PM on 2026-11-30 to about 5 AM on 2026-12-01) landed,
each built, reviewed by a second agent, fixed and confirmed by running: **`T059`**, `open` and the
shortcut take a forced layout's shape (`b3243ec`, reviewed by `T124`); **`T114`**, the test browsers
kept out of Windows' Alt+Tab (`cc85f35`, proven by the user's Alt+Tab counts); **S4-B**, the terminal
switch in the settings pop-up (`ab9d76e`, `T107`, reviewed by `T125`); **`T110`**, a quieter Claude
start-up (`c619531`); and **`T105`**, the guard's own label for the dashboard's terminal session,
`DASH-N` (`91d0819`, reviewed by `T128`; **the guard was reinstalled with the user's OK at 5:03 AM
on 2026-12-01**, `check` all good, and the three stale records of the day's panel visits, SCBOT-2, 3
and 5, closed). **The panel's Claude came up as `DASH-1`** at 5:07 AM **[seen in `scbot.py status`]**.
Later that morning: **`T131`** (`0b5e8ca`: the terminal helper test's silent deaths were a rename
racing the test's reads, WinError 5, 2 of 100 idle runs; and `CrewModels` on both line endings;
reviewed by `T132`) and **actions C2** (`63efb98`, `T024`, reviewed by `T133`; the rail's dimmed
entries at 70 %, the user's choice). The whole suite: 1,831 tests, OK, on C2's final tree. The live
service runs `63efb98` (restarted at 8:57 AM). No worktree is left but `T024`'s (its change is on
`main`; remove it with the user's OK).

**The user, about 7:50 AM on 2026-12-01:** they have been opening the dashboard as it grows ("so
far so good"), and **the final test session, stage 5, comes once every feature is built.**

**Every feature is built** (2026-12-01, afternoon): **the scan readings** (`8083058`, `T063`,
reviewed by `T134`; two targets that read alike are named in the key, the user's choice) and **the
ship band's Lights, LAMP and QT-under-H2 cells** (`ce896a4`, `T135`, reviewed by `T136`; from the
user's flight feedback that morning; the band wraps when long, tighter cells at 1920, the key
shrinks away: the user's choices). The whole suite: 1,871 tests, OK. The live service runs
`ce896a4` (restarted at 2:35 PM). **The user used the terminal switch themselves** (the live
`config.json` had it off at 2:35 PM) **[seen]**. Standing words of that day: restart the live
service without asking (`SCBOT.md`); the PTU is a preview, not the game (`SCBOT.md`). **Star
Citizen 5.0** is upkeep now: memory `sc-5-0-watch` (T137's research,
`.claude/scbot/notes/T137/FIVE-OH.md`), a backup of the git-ignored folders at
`D:\SC-backup\2026-12-01` (with the user's OK), and the PTU installed by the user for read-only
checks (`T138`, `.claude/scbot/notes/T138/`). No worktree is left.

**The tenth session** (SCBOT-1, from 2:54 PM on 2026-12-01; another session, SCBOT-2, works on the
game plan page and the game memory meanwhile). Landed: **stage 7's docs** (`8fc02bb`, `T011`: the
fresh-install list in `README.md`, eleven steps each with a check; `021f965`: root `CLAUDE.md`,
`SCBOT.md`'s row, `config.example.json`) and **the rig reference's design pass** (`65598ee`, `T013`,
[`design/rig/PASS.md`](design/rig/PASS.md); the user's three answers in §15). The live
`config.json`'s two brief keys are gone (they equaled the defaults). **The loose ends** (`T012`,
split in two) landed in one commit: `T141`, the service, tests and tools (a hung main loop now shows
as no connection; Cargo's next step; tests fenced off the real game; the parallel runner's faults;
the window texts), reviewed by `T143` with a fix round and a confirming round, and a lead's one-line
lock fix; `T142`, the page, reviewed by `T147`, fixed by a fresh Worker (`T149`), confirmed. The
whole suite: 1,913 tests, OK, on that tree (5:41 PM, -j 8, 363 s). **The rig pass, built** (`d4b6af1`,
`T144` with fix rounds by `T144` and a fresh Worker `T150`, reviewed by `T148` over three rounds,
merged three ways onto the loose ends; the worktree and its branch removed): the five drawings above
their rows on the side monitor, quiet rows, the floor from the numbers' gaps with rows in sight first,
the captions out of the art, a row-content test. The whole suite: 1,927 tests, OK, on that tree.
**The rig follow-up** (`T151`, reviewed by `T148`; 1,929 tests OK on its tree): rows in sight in
the whole-section scroll, the terminal-off fallbacks, rows before the 1.1x gain. **A binding change
the user asked for** (`59d902a`, `T152`): MTQ toggle A up also unlocks all ports, down locks them
(root `reference/ISSUES.md` item 32: written, not loaded; with the Golem's ports unlocked by other
means its ore pods swapped, by the user's report, `4bb4d23`). The privacy scan
helper leaves out only a PNG's image data since `T141`'s fix round (a first version that read text
chunks only missed names, review `T143`), so a scan of the whole root is clean again.

**The eleventh session** (SCBOT-1, from 5:21 AM on 2026-12-02). Landed: **`T145`**, the log reader
no longer names a carried ship for its carrier (`299057e`: fix rounds 1 and 2 by a Worker, confirmed
by `T159`; 34 real logs, only the four affected change, each a correction; whole suite 1,952 OK on
the staged tree); the live service restarted on it at 6:21 AM, and the branch `wip-dashboard` is
no longer needed. **`dashboard/DECISIONS.md`** (`a433ea0`, `T158`, reviewed by `T160`): what was
decided, why, when and by whom. **The user's decision on this file** (about 5:31 AM): it stays whole
as the build's history under a clearer name, with DECISIONS.md giving the reasons; the rename and its
links are the next task (`T158`'s `PHASE2.md`). The logon task's ten-minute stop check is settled
("Only the user can do these"). The 5.0 PTU was removed by the user (disk space), its control list
and text kept on `D:\SC-backup\PTU-5.0.203.25460` (memory `sc-5-0-watch`). **Next:** the rename,
then the user's final test session (stage 5) today, by their choice, with the checklist in the
git-ignored `data/stage5-checklist.md`.

**Next session, in order** (the queue, `python tools/scbot.py queue list`, has each with its notes):
1. **The 5.0 watch** (memory `sc-5-0-watch`): read `T138`'s PTU findings (provisional), keep the
   watch routine, and on LIVE day run its routine.
2. Done in the tenth session: the loose ends (`T012`: `T141`, `T142`, `T149`), the docs and
   routines (`T011`), the rig pass (`T013` designed, `T144`/`T150`/`T151` built), each reviewed and
   on `main`. **Parked at its close, built and not reviewed: `T145`**, the log reader naming the
   carried ship (the Pisces) for the Liberator (found by the game session; in four logs, one feed
   line said the Pisces "was self-destructed" for the Liberator). Its fix (`state.py`, three test
   files, the new sample `tests/samples/carried_ship.log`, one `CLAUDE.md` bullet) is only on the
   branch `wip-dashboard` (`6f61b26`, one commit on `1015a95`): the main tree was put back to `main`
   at the close, so the live service never runs unreviewed code after a restart; the whole suite passed on it
   (1,938, by the builder). Its review `T155` finished: **commit after fixes**
   (`.claude/scbot/reports/SCBOT-1/a5e30ef2739a3085c*.md`, notes `.claude/scbot/notes/T155/`). Right on
   all 33 real logs (only the four affected change, each a correction), but: (1) medium: parts B, C
   and D take `words.fit == 0` as proof a name is another ship's, and about 80 of 240 classes in
   `reference/ships.json` have a display name that does not fit their own class (the Super Hornet
   Mk II, 890 Jump, Nomad, M50, Reliant Kore...): count the class's reference display name as a fit,
   or drop a name only when it fits another known vehicle's class, and show `_class_word` in its
   place; a test pinning HEAD's output for such a ship; (2) low: a ship claimed after a loss with no
   destroy line is named by its class only, and the comment and the `CLAUDE.md` bullet's "under the
   same name" is false: carry the name over or correct the words, with a test; (3) a test for the
   "destroyed" exclusion. **First thing next session:** a fix round on those three (a fresh Worker,
   from the `wip-dashboard` snapshot or the tree), the reviewer's confirmation, commit, restart the
   live service, delete `wip-dashboard`.
3. **The user's final test session** (stage 5), with the checks gathered so far: the S4 switch's six
   (`design/settings/S4-terminal-switch.md`, "The user's checks after the build"), the panel's
   Claude with no working folder and no prompt suggestions (`T110`), a second panel conversation
   closing the first (`T105`), `open --main` with Layout forced each way (`T059`), the scan
   readings against a real scan (Mining and Salvage), the band's Lights and LAMP against the
   cockpit (`T135`), and the in-game ones (focus with the game in front, the ship band against the
   cockpit, a window held by a busy terminal). Added in the tenth session: the rig reference on
   the side monitor (five drawings above their rows, quiet rows under Mining and Salvage: `T144`);
   a "+N more" line where a view cut rows (`T142`); and, for the profile, load `MOZA.xml` and flip
   MTQ toggle A (doors and now ports), then `validate_actionmaps.py` after the quit (root
   `reference/ISSUES.md` item 32).
4. (Moved: C2 is on `main`.)
5. With `terminal.brief` now defaulting to the dashboard prompt (S4-A), the two brief keys in the
   live `config.json` are redundant: harmless, remove them when convenient. The parallel runner's
   review left two small faults (an unchecked value in its timing record; a Ctrl+C outside the
   running units escaping as a traceback) and takes one `-p` per run.

Each task's brief is in `.claude/scbot/queue/`, its notes in `.claude/scbot/notes/<id>/`. Written
2026-11-26, reviewed 2026-11-27 against the user's logs and this PC (corrections are marked
**[seen 2026-11-27]**).

**The side monitor, 2026-11-30 [seen at 8:11 AM in `winutil.monitors()`]:** to the left of the
main 4K screen, in portrait, 1080x1920, bottom edges aligned (Windows bounds -1080,240 to
0,2160). Windows put it at 150 % by default; the user set it to 100 % at about 8:10 AM, as
planned (§15), so the page gets the 1080x1920 its portrait layout was designed for, and both
readings of a window position (physical and scaled) agree on this PC. **First finding:** `open`
said "full screen on the second display", and Edge put the window full screen on the main screen
(the user moved it by hand). Cause, shown by `T008`: `--window-position` is the window's
top-left, and with no `--window-size` Edge gave the window the main screen's default size
(1905x2092), so most of it lay on the main screen, where full screen went. Position and size
together (the side display inset 100 px) land full screen on the side from a fresh profile and
from every remembered placement tried. The user asked for the window to start on the side screen:
the fix is on `main` (`23fbc0f`, `T098`, reviewed by `T099`), and **the user confirmed it at
about 11:24 AM**: the window from the shortcut opens full screen on the side monitor.

## Where the build stands

*Rewritten at 11:07 AM on 2026-11-29 and brought up to date at 11:17 AM (the clock was read
both times), at the close of the sixth build session (SCBOT-1, which began at about 5 AM), as
one account of `main` at `7531f5c`, with a clean main tree and no other worktree. A new session
reads this first. Keep it true by correcting the part a new
fact touches; `git log` has the order in which things happened. Where it is not plain how a fact
is known, it is marked: **[seen]** with what was looked at, "by the lead's report" for something
the sixth session's lead saw and this text could not check again, "by the commit message" or a
named notes file for a figure this text did not measure again, and the user's own words in
quotes.*

### In short

- **On `main`, built and reviewed by a second agent:** stages 1 to 3 whole (the log reader,
  the service, the logic, the page with every live view and the rig reference section), the
  reference tables and the telemetry reader; stage 4 but for the second display (the window
  opening and closing with the game, the logon task); the base-color theme (stage A) and, from
  the sixth session, **settings S1, the light look** (`5c904f4`); the actions list's builder and
  the service's start-up step for it (actions stages 0, A and B); the telemetry readings on the
  board (6b-A and 6b-A2) and, from the seventh session, **the reader run by the service, 6b-B**
  (the page draws nothing of it until 6b-C); and the Claude terminal's
  program (4b-A) with, from the sixth session, **its service side, 4b-B** (`6f461dd`: the
  output stream, the four routes, the rules for starting and ending) and, from the eighth,
  **4b-C, the window key** (`201559f`; `terminal.enabled` stays false outside tests until the
  panel, 4b-D); **actions C1, the game's actions inside Find** (`7531f5c`, `T004`, reviewed by
  `T064`, a fix round, the reviewer's confirming round); and **settings S2, the frame**
  (`c4ea03d`, seventh session) and **S3, the gear and the pop-up** (`6d66d85`, eighth).
- **Outside this folder, on `main` from the sixth session:** the game plan knowledge base's tool,
  `tools/gameplan.py`, stages A and B (`bfd7c95`, `961b23c`). Its `build` writes `data/plan.json`
  whole from `gameplan/data/state.json`, so the board's plan comes from it now: **never edit
  `data/plan.json` by hand** ([`../tools/CLAUDE.md`](../tools/CLAUDE.md)). The live board has
  it loaded **[seen at 10:58 AM in `status`: "Plan loaded; run Sniping, Leg 1: CFP standing to
  800; updated Nov 29, 10:12 AM"]**.
- **Designed and reviewed, not built:** scan readings on the Mining and Salvage views
  ([`design/scan/SCAN.md`](design/scan/SCAN.md), `2b6189f`, `T062`), from the user's choice of
  2026-11-29 (§15). Reviewed by `T067` in the seventh session (buildable after its fixes; the
  lists lacked lone rocks and pieces, which the user chose to show, §15), who folded the fixes
  into the design and retook the captures. Next: the build (`T063`), after S3 and C2.
- **Built today and on `main`:** terminal 4b-D, the panel (`6e396f5`: xterm.js 6.0.0 vendored
  byte-exact; reviewed by `T102` with its brief in `T103.brief.md`, a fix round for keys lost while
  the stream lagged and four more, confirmed; 1,665 tests) and telemetry 6b-C (`93230e5`: reviewed
  by `T100`, a fix round, confirmed; with the fit fix `48f769a`, found on the way: a view's live
  texts were written after its fit, so the every-view test failed now and then on `main` too;
  1,692 tests).
- **Not built:** stage 7 (docs and routines). Since the ninth session every feature is on `main`:
  `T059`, S4 (A and B), actions C2, the scan readings and the band's three new cells. Stage 5 is a
  flown session and the user's verdict, once all is built (the user's word).
- **The second-display checks** (`T008`, 2026-11-30, the game not running; figures in
  `.claude/scbot/notes/T008/NOTES.md`) **[seen]**: with position and size, full screen on the side
  monitor gives the page exactly 1080x1920; `window.FRAME` = (16, 39) is exact (`--main`: window
  1936x1119, page 1920x1080; `--portrait`: 1096x1959, page 1080x1920); `close_windows` closed 18
  real windows, each browser gone within 0.5 s with its lock file, so `--disable-background-mode`
  is not needed; the whole window's private working set 117 MB on Now, 130 to 140 MB on the rig
  reference and in the user's own window (budget 250 MB); a fresh profile held connections to four
  Microsoft and CDN addresses on port 443 for its first two minutes, the user's profile none in
  335 s; **every launch took the foreground**, even with a no-activate start-up state, and a plain
  Tk window started the same way did too, so whether the window takes the focus from the game is
  still the user's check, as is a rotation made while it is open. When Edge already runs from the
  profile, it takes the launch and drops the placement switches; `T098` keeps the launch and says
  so in `open`'s output (the lead's choice; refusing it was the other way).
- **The live service runs through the logon task.** Restarted this morning on S3's code (8:11 AM,
  because the service reads `web/` from disk on each request, so S3's page files in the tree
  needed S3's service) and on 4b-C's (9:22 AM, pid 10128) **[seen in `status`]**. At about 8:10
  AM, before those, the instance from this morning's sign-in had been up about 7 minutes.
- **The suite passes on `201559f`:** 1,605 tests, OK, in 1,679 s, 13 skipped (the usual 12, and
  `test_open`'s shortcut check, which needs a git checkout and passes in the main tree), on an
  export of exactly that tree (the merge Worker's run, 8:52 to 9:20 AM; the lead checked that
  `main` with the two patches gives the same tree, `31e5669`). S3 alone: 1,541 OK in 1,614 s on
  the lead's export of `6d66d85`'s tree. Its gear test passed or failed by the time of day (a long
  place name 0 to 4 px over its box at 1554 px, the first one-row width); fixed in the test
  (`b976a8f`); the same zero slack was at the old edge, 1500 px, before S3 ("Left open").
- **Loaded, not yet flown:** the same two binding changes as at the fifth close (the wing swap,
  and pin on a tap of the COM hat press); no binding, card or rig file changed today **[seen:
  `git diff --stat 1858d1f` over `MOZA.xml`, `web/rig/` and `tools/regen_cards.py`]**, so the rig
  reference still marks 14 rows flown and 20 unverified.
- **Worktrees.** The seventh session's `T043`, `T027` and `merge-trial2`, and this session's merge
  copy `T027m`, are removed with their branches, with the user's OK (about 9:30 AM). Left at the
  close, every one's change on `main`: `T098`, `T028`, `T028m`, `T032`, `T032m`, `T032n`, `T106`,
  `T108`, `T109`, removed with their branches at about 5:05 PM with the user's OK. Only `T113` (the
  parallel runner, its own entry's) remains.
- **Start at "The work queue" below: "Next, in order", then the item it names.**

### What exists on `main`

Every row was built by one agent, checked by the lead, attacked by a second agent on a frozen
copy and fixed before its commit, unless the last column says otherwise. The queue ids (`T0nn`)
name the crew's tasks; each one's notes are in `.claude/scbot/notes/T0nn/`.

| Part | What exists | Commits | How it was checked, and what is not proven |
| --- | --- | --- | --- |
| Reference tables (§10) | `reference/`: location codes and positions, commodities, ores, refineries, ships, contract kinds, shops, the controls per operator mode, and the generator `build_reference.py`. Prices are built into the git-ignored `data/reference/`. | `c4e537c`, `a391e66`, `0da1a24`, `9e548cf`, `bd4fca5` | `--check` passes, and the reference tests. Since `bd4fca5` (`T014`, reviewed by `T030`) the tables hash only the card-table fields `controls.json` reads, and `test_reference` fails while a committed table's hash is stale. The caveats a reader needs are in "Reference data" below. |
| Stage 1: the log reader | `scdash/tail.py`, `records.py`, `events.py`, `state.py`, `pipeline.py`, `summary.py`, `timeline.py`, `names.py`, `words.py`. `python dashboard/scdash.py timeline [log] [--json] [--list --since <date>]`. | `b1c1f4f`, `7448bdb`, `bbb7fe6` | All 409 logs that existed before the reinstall parsed with no error (377 MB in about a second, memory flat). Reviewed twice. |
| Stage 2: the service and its server | `scdash/service.py`, `server.py`, `config.py`, `winutil.py`. `run`, `start`, `stop`, `status [--json]`, `replay <log>`. | `c2d203d`, `40553f9`, `1ca537b`, `0af8188` | Reviewed four times: 101 raw request variants and a hostile page in a real browser got nothing past the request guard. It followed two real game launches on 2026-11-27 without disturbing the log's rotation (§8), and at each of the five game starts it saw on 2026-11-29 it logged "rotation undisturbed" **[seen in `data/service.log`]**. |
| Stage 3: the logic behind the page | `scdash/refdata.py`, `law.py` with `notice_words.txt`, `plan.py`, `rules.py`, `alerts.py`, `views.py`, `board.py`; one entry point, `board.build(state, plans, user, now, game_running)`; `plan.example.json`; [`STATE.md`](STATE.md). | `f094c6c`, `3ea7dc7` | Five review rounds; the last two were about other players' names, which must not reach the page, `state.json` or the summaries. **Not proven:** every beacon, bounty, party, transfer and crime notice shape is the game's own text and has never been seen in a real log. |
| Stage 3: the logic wired into the service | The board in every message; the user's quick timers and hand pick kept in `state.json`; four changing endpoints behind the request guard; `unmapped.json`; the rig files served from `web/rig/`; `replay --plan`. | `ba81853` | Two reviews and two fix rounds; the confirming round ran 106 mutations. What was measured and replayed is in [`CLAUDE.md`](CLAUDE.md), "Stage 3 in the service". |
| Stage 3: the page | `web/index.html`, `app.js`, `style.css`: every view, in landscape and portrait, with the terminal's region on and off; alerts from the board only; the hand pick and the way back to Live; quick timers; the "Live / Rig reference" switcher and the rig reference section; a keepalive event, so a silent service shows as offline after 33 s. | `dd150d2`, `6fa5dd9`, `0da17ca` | One review of the whole page, a fix round, and a second round for its lower tier (33 of 33 mutations caught). Its doc text is in since `0da17ca` (`T021`). **Not proven:** nothing was seen on the 15.6 inch panel, and Salvage only as a hand pick. More in "Left open" below. |
| Rig reference data (§4 item 18) | `tools/regen_cards.py` also writes `web/rig/`: `rig.json`, schema 2 (96 rows in 8 views) and eight diagram images; [`RIG.md`](RIG.md); `tests/test_rig.py`. | `34c482d`, `1b0d305`, `0e7bd17`, `9e548cf`, regenerated in `ddb0aad` | Two reviews and two fix rounds; all 109 marks read against the art. Since `8a8d241` the 7 rows with bound salvage actions carry their activation mode (it was null). |
| The base color (§4 item 19, §11) | `scdash/theme.py`; `theme.base` in `data/config.json` (default `0,0,255`), read by one bounded reader at the start and looked at live; `/theme.css?rev`, the only carrier of the page's colors, swapped by the page with no reload; the rig diagrams drawn as masks; `--base` on `start`, `run` and `replay`. | `260a213` (the design's review), `30c841c` | Designed, reviewed (`T017`), built (`T001`), reviewed (`T034`: no product fault, 12 of 24 mutations missed), a fix round for the tests and the harness (`T039`), a confirming run of 957 tests. **Not proven:** the page beside the lit rig; the side monitor. The user has not seen the theme's captures. |
| Settings S1: the light look ([`design/settings/SETTINGS.md`](design/settings/SETTINGS.md), stage S1) | `theme.appearance` in `data/config.json` (dark, the default; light; system, which follows Windows' app mode through the browser) beside `theme.base`, both picked up while the service runs. The light look mirrors each derived color's luminance around the ground; small status marks on the light ground use the 4.6:1 shades; alerts, the failed preflight and the no-connection banner keep their exact colors on their dark fills in every look; a ring marks the rig diagram's changed numbers in both looks. Nothing on the page sets it yet: the gear and the pop-up are S3. | `5c904f4` | Built (`T006`, in a worktree), reviewed (`T049`), brought onto `main` with the review's F1 to F5 and F7 fixed by a fresh builder over three rounds (`T050`), and confirmed by a separate run (each fix's test seen to fail without it). The pixel test that failed twice on `main` on 2026-11-28 had four causes, all in the test's own captures, not in the page (`.claude/scbot/notes/T050/HANDOFF.md`): raster noise off by exactly one, an alert time stamped per look, the strip clock's digits changing width, and a feed icon's antialiasing with two states. It now compares a pair only under the same strip text, gives a differing surface up to three more pairs, and passes when any dark shot matches any light shot within one unit, with a fixed alert time. 1,285 tests on the staged tree (by the commit message). **Not done:** F6, the toast's shadow in the light look, a look the user decides ("Questions waiting"); THEME.md's own item 2 (`TheReferenceModule` still compares up to `sheet()`). **Not seen by the user.** |
| Settings S2: the frame ([`design/settings/SETTINGS.md`](design/settings/SETTINGS.md), stage S2) | `page.orientation` in `data/config.json` (follow the window, the default; landscape; portrait), picked up live, sent as `service.page`, put in the page's HTML as one of the three words, and in `status` (`Layout` line). The page lays itself out inside a frame: every page-level query is `@container page`, window lengths are frame lengths, and a forced layout in a window of the other shape is drawn smaller and whole, never turned, with a note giving the percentage (the user's answers of 2026-11-29). Every on-screen measurement is divided by `drawnScale()`; the frame's edge is a one-pixel line outside the transform. [`CLAUDE.md`](CLAUDE.md), "The frame". Nothing on the page sets it yet: that is S3. | `c4ea03d` | Built (`T042`, in a worktree, beside 6b-B), reviewed (`T076`: "follow the window" unchanged over 458 old/new pairs, F1 to F7, 14 of 29 mutations uncaught), a fix round by a fresh builder, the reviewer's confirming round (all 14 now caught; the edge partly under the frame in some shapes), a second round with the merge onto 6b-B by another fresh builder (`z-index`, an edge test walking every row), the reviewer's edge probe at 100% on every edge of 14 shapes. 1,496 tests. Left: the 400x300 note breaks inside words; one false pass in the static measure check (a name reused on a later line); "auto" at 400x300 overflows as it did before S2, by the reviewer's judgment right. **Not proven:** the side monitor, a real pointer, any browser but Edge 158. **Not seen by the user.** |
| Settings S3: the gear, the pop-up and the endpoint ([`design/settings/SETTINGS.md`](design/settings/SETTINGS.md), stage S3) | A gear at the end of the strip opens a `<dialog>` outside the frame with the three settings (base color, appearance, layout) and their help lines; `POST /api/settings` behind `CHANGE` writes one key of the user's `config.json` and nothing else (refuse, never repair; a doubled key anywhere refused; the signature checked before each try of the rename; the write read back through the live look; a text the reader would refuse, over 1 MB, refused with 409); a refusal said in the pop-up, or in the toast once it is closed; a Tab trap (Edge 158's `showModal` does not keep Tab inside). The strip takes two rows below 1554 px wide (was 1500), so the gear keeps 44 px and the place and ship stay whole (the user's choice, §15). Accepted and documented: an editor's save that lands within a few milliseconds of a click can be replaced (§15). [`CLAUDE.md`](CLAUDE.md), [`STATE.md`](STATE.md). | this commit | Built (`T043`, in a worktree, beside 4b-C), reviewed (`T081`: a write that could make a file the reader refuses, the gear squeezed, a refusal after close said nowhere, keyboard gaps, 14 of 20 mutations uncaught), a fix round by a fresh builder (25 of 25 mutations caught), confirmed by a fresh Opus Worker (`T093`: each finding shown with the review's own probes, 13 of the 14 survivors caught, 624 page states measured, none under 18 px, none cut). 1,541 tests. Left: four test gaps `T093` named (the Tab trap idle while closed; the radio refocus after the focus moved; "Not sent" on the color's own Apply; the size check by characters), and three nits. **Not proven:** the real window, a real mouse, the side monitor. **Not seen by the user.** |
| The actions list (§4 item 20), stages 0, A and B | `gamedata.py` reads the activation mode in any letter case; `python tools/gamedata.py actions` writes `data/rig/actions.json` (769 named actions, 119 bound, 0.6 s, 83 MB); `scdash/actions.py`: at each start the service keeps the list when six input stats match its record, or runs the builder as a child after the log's first read; `GET /rig/actions.json`, `service.actions`, `SCDASH_ACTIONS` (off in every test). | `0a46c58` (the design's review), `8a8d241`, `9d880d0`, `5ac04a7` | The design reviewed (`T018`: none of its stages buildable as written; now five). Stages 0 and A reviewed (`T038`) with a fix round and a confirming run (44 mutations); stage B (`T003`) reviewed (`T047`), a fix round, 1,155 tests. **Not proven:** the user's three timings ("Only the user can do these"). |
| The actions list in the page (stage C1) | Find's second list: a switch in Find's bar between Controls (the rig's 96) and Actions (`/rig/actions.json`, 769 on 4.10.201.48085), fetched only when wanted, tried once more after 600 ms when a fetch fails; a rail of the game's groups in three parts (the gamepad's folded at first); each row with the control's label, the game's label, the device and place, and its job's mark; an opened row with What, Press, Game default, Name, On the rig and, when nothing is bound, Room as the file has it (never "free"); typing on Controls shows up to eight matching actions with "Show in Actions". [`CLAUDE.md`](CLAUDE.md), "The page (stage 3)", the rig reference. | `7531f5c` | Built (`T004`, in a worktree), reviewed (`T064`: F1 to F6, 31 of 37 mutations uncaught), a fix round by a fresh builder (each fix taken out on a copy is caught, 22 of 22), and the reviewer's confirming round (37 of 37 mutations caught; the light look, markup and the 18 px floor probed; `.claude/scbot/notes/T064/NOTES.md`, round 2); merged onto S1 and 4b-B. 1,411 tests on the staged tree (the suite line in "In short"). Captures: `data/design/actions/c1/fix1/` (40 PNGs, `index.html`). **Not proven:** the user has not seen it; no real mouse. Left for C2 in its queue entry (queue item 4). |
| Telemetry reader (stage 6, first half) | `scdash/telemetry.py`, `telemetry_h2.py`, `telemetry_proto.py`, `telemetry_readings.py`. | `56aca44`, `58e9c16` | 97 tests against a fake stream; reviewed twice; run against the real stream on 2026-11-27 (§3, "The first recording"). |
| Telemetry on the board (6b-A, 6b-A2) | The stream's announcement in the log is an event with its port; `scdash/readouts.py` holds the reader behind a gate (a valid announced port and the game running) and cleans each snapshot into a whitelist model; `board.build(..., readouts=)` takes it beside the state. Since 6b-A2 the gate is asked again after the schema load and every second, and the stream's seat holds while the model is briefly stale. | `97a235a`, `1f0ba2e` | Briefed by `T029`. 6b-A built (`T010`), reviewed (`T036`: 5,760 payloads, no leak); 6b-A2 built (`T046`), reviewed (`T048`: 224 states, 10,752 payloads, no leak). The readings never enter `State`, and no text from the stream reaches the page. The page draws nothing of it yet (6b-C). |
| Telemetry in the service (6b-B) | The service runs the reader behind its gate (a port the instance's own log announces, the game running, and since the fix round the program file present beside the log, `Bin64\<game_process>`), samples it once per loop turn outside the lock, passes the same model to `board.pick` and `board.build`, and never saves `state.json` for a reading; `telemetry.enabled` (a refused value or an unreadable `config.json` means off, the user's decision, §15); `status`'s `telemetry` block and `Telemetry` line, with `why_off` and `detail`. [`CLAUDE.md`](CLAUDE.md), "Stage 6 in the service". | `7b6fe3e` | Built (`T031`), reviewed (`T077`: a log line that broke a replay test under load, the README, a bad setting meaning on, a cached schema that opened the way with no program file, 16 of 30 mutations uncaught), a fix round by a fresh builder, and the reviewer's confirming round (12 of its 13 mattering mutations now caught, 8 of 8 on the round's own rules; 1,455 tests). Measured: a stream with a new speed in every message adds 0.41 to 0.48% of one core and 0.3 MB at most. **Seen with the real game** at 3:38 PM on 2026-11-29, the live service restarted on `7b6fe3e` while the game ran with the user in a pilot seat: condition `streaming` on port 2942, 169 snapshots in the first minute, no decode or protocol error, one connect, seat `pilot`, the ship shown, the schema from the cache; missing, as `T060` said: shield level and faces, hull health, master mode; the service at 28.8 MB **[seen in `status --json`]**. **Not proven:** whether the game takes two clients at once; the readings against the cockpit (6b-C). |
| Stage 4: the window | `scdash.py open` and `shortcut` (`SC Dashboard.lnk`, git-ignored), `scdash/window.py`, `scdash.ico`. One opener for `open` and the service, with a per-profile mutex and a stale-lock rule; the service opens the window when it sees the game start (`window.with_game`: off, side, always; "side" opens only on a second display of the side monitor's size) and, `close_after_game_minutes` after the game exits, closes only a window it opened itself, with `WM_CLOSE`. A service that starts while the game already runs opens nothing (the user's choice, §15). | `b551f9e`, `b218e0c` | The first slice reviewed (`T019`); the rest built (`T007`), reviewed (`T037`), a fix round by a fresh builder (`T041`), a confirming run of 1,107 tests; no test shows a visible window, message box or console. The user saw the window on the main screen on 2026-11-28 (by the lead's report). With one display, "side" opened nothing at today's game starts, as it should **[seen in `data/service.log`]**. **Not proven:** anything on a second display (`T008`); `window.FRAME`; that `WM_CLOSE` closes the real app window; focus with the game in front ([`CLAUDE.md`](CLAUDE.md), "Unverified until checked by hand or with the side monitor"). |
| Stage 4: the logon task | `scdash/task.py`; `install [--print]`, `uninstall`, `start` (and so `open`) through the task, the moved-interpreter check, `status`'s Autostart line. A task under the user's own account (by SID, not elevated), a Startup shortcut when the scheduler refuses the definition, and a task of our name that is not this checkout's left alone. | `a3365ba` | Built (`T022`), reviewed (`T051`), a fix round and a confirming run; no test reaches the real scheduler. **Registered for real at 8:08 PM on 2026-11-28.** Since then it brought the service back at the 5:00 AM sign-in, and both of today's restarts went through it ("In short") **[seen]**. **Not proven:** a `stop` still stopped ten minutes later, the priority the scheduler gives the task ([`CLAUDE.md`](CLAUDE.md), "Stage 4: the logon task", whose "no real task has been registered" is out of date). |
| The terminal's program (stage 4b-A) | `scdash/terminal.py` and the terminal block of `winutil.py`: one program under a Windows pseudo-console, in a job object from birth with kill-on-close; three threads; `command()` with its best-effort refusals. | `fe0aded` | Briefed by `T020`, built (`T009`), reviewed (`T040`), a fix round and a confirming run; 71 tests, every program started a stand-in. **Not proven:** Claude Code itself in the pseudo-console; non-ASCII typed into it. |
| The terminal in the service (stage 4b-B) | `server.ByteStream` (the program's output in order, every byte once across reconnects, a reset only when unread output was really dropped, small pieces joined so the memory bound holds); `terminal.key_bytes()` and `terminal.Terminal` (when the program starts and ends: a reader gone for the set time, the service stopping or dying through the job, a waiting Claude after a restart); four `CHANGE` routes (keys, size, start, stop) and the output stream behind `PRIVATE`, the request guard unchanged; the program and its arguments only from the settings; a private folder outside the repo; `status`'s `terminal` block. [`STATE.md`](STATE.md), "The terminal", has it as built. | `6f461dd` | Built (`T026`, in a worktree) from the `T020` / `T044` briefs and `CONTRACT.md`; reviewed (`T065`: a silent output loss, three races, a memory bound, an unfenced `claude`; 19 of 71 mutations uncaught); a fix round by a fresh builder, confirmed by the reviewer's runs (2,520 boundary cases, 36 stress trials, 80 of 80 mutations); one more attach race fixed after; merged onto S1 (one conflict in `config.CHOICES`, both kept). The test library drops every PATH folder holding a `claude.exe`, so no test can reach the real one. **Off outside tests:** `terminal.enabled` stays false until stage C puts the window's key in front of it. **Not proven:** Claude Code itself behind it. |
| The window key (stage 4b-C) | Only the dashboard's own window reaches the terminal (the user's token option 1, §15): the opener hands the window it starts a one-time ticket, which the service turns into the window's key (`scdash/windowkey.py`, `window.json` in the private folder); the terminal's routes and output stream require it, the request guard otherwise unchanged; the page policy's nonce (one meta line in `index.html`); a window kept open by a busy terminal is held past the game's exit (`window.held` in `status`). [`STATE.md`](STATE.md), "The window's key". | `201559f` | Built (`T027`, in a worktree, beside S3), conformance-reviewed (`T083`), a fix round by a fresh builder, the reviewer's confirming round (1,560 tests on its base), merged onto S3 by a fresh Worker (one conflict, both kept), 1,605 tests. **Not proven:** the real window from the real shortcut carrying its ticket; a window held by a busy terminal (with the user, the game closed). `terminal.enabled` stays false until 4b-D. |
| The survey | [`SURVEY.md`](SURVEY.md): what salvage, hauling, combat and missions leave in the log, with 16 checks for new sessions. | `bc4108f` | Rebuilt without the old logs, from this plan's record, the game's files and five other tools' parsers. |
| The look (§11) | Direction B, "Avionics", tracked in `design/avionics/`. | `7c23588` | The user picked it from captures of every screen in both orientations. |
| The working docs | [`CLAUDE.md`](CLAUDE.md), [`STATE.md`](STATE.md), [`RIG.md`](RIG.md), [`README.md`](README.md). | `fe1ecbc`, and with each stage. This plan: `1858d1f` (this section at the fifth session's close), `3425cec` (the user's settings answers of 2026-11-29), `48507df` (the scan readings choice), and this section at the sixth's close (committed by the lead after `7531f5c`) | Merged from the builders' notes; where a note and the code disagreed, the code won. The doc text still owed is under "Left open". |
| The settings design (§4, queue item 5) | [`design/settings/SETTINGS.md`](design/settings/SETTINGS.md) and `settings.css`: a gear at the end of the strip opens a `<dialog>` with three keys of `config.json` (`theme.base`, `theme.appearance`, `page.orientation`), written by the service through one CHANGE route; a light look that mirrors each luminance around the ground. Three stages, S1 to S3. Captures in the git-ignored `data/design/settings/`. | `d722d74`, `66edf7a`, `3425cec` | Designed (`T005`), reviewed and revised by its reviewer (`T025`). All five of its questions are answered (§15: 1 and 5 on 2026-11-28, 2 to 4 on 2026-11-29, each as recommended). S1 is built (above). |
| The scan readings design (§15, 2026-11-29) | [`design/scan/SCAN.md`](design/scan/SCAN.md) and `scan.css`: on Mining, every reading the current spot can give, sorted, with the plan's targets and look-alikes marked; on Salvage, the readings the game places at a spot (hull pieces, scrap fields, five derelict classes), from the salvage groups the ore presets carry, in a new reference table, `reference/salvage.json`. | `48507df` (the choice), `2b6189f` | Designed (`T062`) from `T060`'s audit of sc-signature, an MIT app the user found (ideas only, nothing of it run). The user's one question is answered (§15). Reviewed and amended by `T067` (seventh session). |

Outside this folder, the sixth session landed the game plan knowledge base's tool
(`tools/gameplan.py`, `tools/test_gameplan.py` with 95 tests on an invented fixture,
`tools/gameplan_fixture/`; stage A `bfd7c95` and stage B `961b23c`, `T055`, each reviewed by
`T069` with a fix round and a confirming run): the page (`gameplan/index.html`, git-ignored) is
hand-written prose with blocks the tool writes from `gameplan/data/state.json` and this folder's
reference tables, and its `build` also writes `data/plan.json`, checked with this folder's own
`plan.normalize()` ([`../tools/CLAUDE.md`](../tools/CLAUDE.md)). The swapped page went live at
about 9:26 AM (`T055`'s queue entry). `SCBOT.md` now says the page is factual and concise, with no
quotes of the user's words (`7f11fce`), and stage B rewrote the page that way (`T070`, folded into
it). The fifth session's guard fixes (`4439201`), bindings docs (`ddb0aad`) and the game plan
page's move into `gameplan/` (`701d160`) are on `main` from before, and the fourth session's crew
setup and binding changes before them.

**Closed in the sixth session**, besides the rows above:

- The fifth session's first item, S1 onto `main`, is done (`T050`; the row above). The queue
  entries `T044`, `T045` and `T049`, which the fifth close's text listed as still claimed, were
  marked done at 8:23 PM that evening.
- The user's answers of about 5:07 AM (SETTINGS.md questions 2 to 4: a forced layout in a
  window of the other shape is drawn smaller and whole; Portrait never turns the picture; `open`
  and the shortcut take the forced layout's shape, queued as `T059`), 5:53 AM (from sc-signature,
  ideas only: the scan readings) and about 6:38 AM (with two target ores, the readings list stays
  and the Goal and Refine pair drops) are in §15.
- The sc-signature audit (`T060`: MIT, its signature values match the game's files, read at
  `f5450ec` and never run; the verdict is in memory `sc-community-tools`). Its second-hand notes
  for the telemetry stages are in `T031` and `T032`.
- The game plan page: brought up to date with the sniper plan as the current objective (`T058`),
  its Liberator fuel figures corrected from the user's trip (`T068`), and `gameplan/` added to the
  system-refresh kit's backup with the user's OK (`T061`). Research into memory: the Golem's
  laser modules (`T066`) and, from the fifth session, the sniper-style missions plan (`T056`).

### The work queue, in order

These are the user's requests and the plan's remaining stages. The crew's queue holds one entry
for each piece (`python tools/scbot.py queue list`; `queue show T042` prints one, with the notes
each builder or reviewer left for the next): the queue says who has what, this plan says what
is to be built. The items keep the numbers the queue's titles cite ("PLAN queue item 4").

**Next, in order** (from each entry's own after-list; which stages may run side by side, in
worktrees, is in `.claude/scbot/notes/T044/NOTES.md`, "Stage order", and in the T045 briefs):

1. **On `main`:** settings S1 to S4 (S4-B `ab9d76e`, ninth session), the window on the side screen
   (`T098`) and a forced layout's shape (`T059`, `b3243ec`), telemetry 6b-A to 6b-C, terminal 4b-A
   to 4b-D with `T110` and the guard's `DASH-N` (`T105`, `91d0819`). The user's checks for 4b-C (the
   real window from the real shortcut carrying its ticket, a window held by a busy terminal) and S4
   are listed at the top ("Next session, in order", item 1).
2. Done: telemetry 6b-C (`93230e5`, eighth session).
3. Done: terminal 4b-C and 4b-D (`201559f`, `6e396f5`, eighth session).
4. **Actions C2, the page's second half** (`T024`): the page's three files are free now. Its entry
   carries what C1's confirming round left.
5. **Scan readings:** the design is reviewed (`T067`, done); the build (`T063`, after S3 and C2:
   it shares `app.js` and `style.css`, adds `reference/salvage.json` and two keys to
   `reference/ores.json` through `build_reference.py`; SCAN.md's "Build brief" names what its
   builder must know).
6. **The knowledge base's stage C** (`T055`, from the T053 brief, "Stage C: what the page never
   had": the blocks of MOVE-MAP's last table from memory), with the three leftovers its entry
   names. **SCBOT-2's, not this build's** (the user, 11:36 AM on 2026-11-29): from the seventh
   session on, SCBOT-1 works on this plan only, and SCBOT-2 owns the game plan page and the game
   memory it writes from.
7. **The second-display checks** (`T008`), once the user has connected the side monitor; then
   **loose ends** (`T012`, `T013`), then **docs and routines** (`T011`), last.

Also in the queue at the close: `T071` (research for the sniper plan, into memory: whether
abandoning a CFP contract costs standing, and the user's real CFP standing; claimed, running),
and `T016` (blocked on a question, item 10).

The items, by subject:

1. **With the user: the guard's first-install checklist.** The install is confirmed and its
   fixes are live. Still to walk: the twelve steps in `prompts/SCBOT-README.md`, "After the
   install: the first-install checklist", and record what was seen in that file's "What is
   tested, and what is only documented", which has not been updated since the install. **The
   way out if a hook ever blocks everything:** `python tools/scbot.py uninstall`, from a plain
   terminal in the repo root. With the install, automatic compaction is off in every project of
   the user's, and the guard runs only in this one.
2. **With the user: flight reports for the two loaded binding changes.** Both are loaded and
   accepted **[seen]**: `validate_actionmaps.py` after the user's 2:09 PM quit on 2026-11-28 gave
   OK 126, no mismatch, no input difference, no leftover, and 5 `NOT-IN-EXPORT` (the usual 3,
   and the two clears of root `reference/ISSUES.md` item 30). Still wanted: the user's report on the six swapped
   wing buttons (js1 49 to 51 and 53 to 55) and on pin with a tap of js2 57. The status marks
   follow it: `STATUS` in `tools/regen_cards.py`, then the cards, `web/rig/`,
   `reference/controls.hand.json`, root `CLAUDE.md` §4 and its §6 list of open items, and
   root `reference/ISSUES.md`.
3. **The base-color theme** (§4 item 19; [`design/theme/THEME.md`](design/theme/THEME.md)):
   stage A is on `main`, and the light look beside it (item 5). THEME.md's stage B is overtaken
   by the settings pop-up, and its open decisions are closed (§15). Left: the user's look at it
   beside the lit rig, and at its captures (`data/design/theme/`).
4. **The bound / not-bound actions view** (§4 item 20;
   [`design/actions/ACTIONS.md`](design/actions/ACTIONS.md) §12). Stages 0, A and B are on
   `main`, and so is C1 (`7531f5c`, the row above). Next: **C2** (`T024`). Its entry carries
   what C1's confirming round left: a switcher race in a page test that should use the `unbusy()`
   wait C1 added; with the count gone from Find's bar (so the hint fits), Controls no longer says
   how many controls match ("25 of 96"): another place for it, or the reason not; the dimmed rail
   entries at 2.64:1 in the light look (3.02:1 dark), to be raised. Under 860 px with the
   terminal on, the list sits under its fold (ACTIONS.md gives it to C2). Then an Architect's
   review of C2, then the user looks at both.
5. **The settings pop-up behind a gear icon** (§4;
   [`design/settings/SETTINGS.md`](design/settings/SETTINGS.md), "The stages and their
   briefs").
   - The user, 2026-11-28, about 11:03 AM: "id like a small gear icon for a settings pop up
     modal and the settings i think we can put there that i can configure from the UI is
     putting in the 0,0,255 color code 'base' for example for the theme to use (while keeping
     our existing alert colors the same across the themes) and also a setting for portrait or
     landscape mode and maybe even a light/dark/system mode as well".
   - **S1, the light look, is on `main`** (`5c904f4`, the row above). Not done in S1: THEME.md's
     own item 2, and the review's F6, a look, which is the user's call ("Questions waiting").
   - **S2, the frame, and S3, the pop-up, are on `main`** (the rows above). Next `T059`.
     SETTINGS.md's five questions are all answered (§15), each as recommended.
6. **The rest of stage 4** (§12 stage 4 with §6, §8, §11 and §15; [`CLAUDE.md`](CLAUDE.md),
   "Stage 4: the window" and "Stage 4: the logon task").
   - Parts 1 and 2 are on `main`, and the task is registered and in use ("In short").
   - `window.FRAME` = (16, 39) is still a guess: check `innerWidth` / `innerHeight` with F12 in
     the window.
   - **The second-display checks** (`T008`), once the side monitor is connected (expected
     2026-11-29; not connected at 10:58 AM): placement, full screen in both orientations, a
     rotation made while the window is open, focus while the game is in front, the window's real
     memory, what still goes online; and with the user, a first look at every view and the rig
     reference on the 15.6 inch panel.
7. **Stage 4b: the Claude terminal in the page** (§4 item 17, §8, §11, §12).
   - The user's decisions are in §15: only the dashboard's own window reaches the terminal; its
     settings stay in `config.json`, trusted, with a best-effort argument refusal; after a
     Windows restart the first window shows a waiting Claude, and "continue or start new" only
     when a page was open at the restart (120 s).
   - **4b-A and 4b-B are on `main`.** The briefs for C and D (`.claude/scbot/notes/T020/briefs/`,
     with `CONTRACT.md`) were revised by `T044`, whose `NOTES.md` has the stages' current file
     lists (the queue entries' `files` are stale). Where 4b-B departs from `CONTRACT.md` is listed
     in [`STATE.md`](STATE.md), "The terminal" (a reset on a restart over an open connection,
     `in_seq` 0 at each start, `terminal.json` written once the program runs, 503 "not running"
     from start to running); D's builder reads it there (`T028`'s entry).
   - Next: **4b-C** (`T027`), **4b-D** (`T028`, xterm.js 6.0.0 vendored with its checksums
     pinned). The entries carry what each needs from 4b-A and 4b-B: the stand-in passes through
     `lead=` and the service's constructor, not `terminal.arguments`; `stop()` can return before
     `on_exit` when the finisher is held past its timeout; while the console host cannot deliver
     output, keys can queue behind a resize; the scenes' risk above; and for D, a person must type
     a snowman and an emoji in the real panel (they arrive on Alt's release).
   - Still the user's, on the ground: whether the game keeps taking stick and throttle input
     while another window has the keyboard (§11, §14).
8. **Stage 5: a flown session with the dashboard, and the user's verdict** (§12).
   - First figures at the pace of real play, by the lead's report from the user's sessions of
     2026-11-28: the service at 26 MB and about a second of CPU in 14 minutes with the game
     running, and the views switching to Travel and Mining by themselves. The user played again
     from 6:01 AM on 2026-11-29: 19 session summaries are in `data/sessions/`, eight of them
     dated 2026-11-29 in UTC **[seen at about 11:00 AM]**. The window opened by itself at none of
     today's five game starts (one display), and no page was connected at 10:58 AM **[seen in
     `data/service.log` and `status`]**; whether the user had the page open in a tab during them
     is not in the notes.
   - Still owed: a session's summary compared with Claude's own reading of the same log, and
     what the user wants changed.
   - As chances come, the 16 checks at the end of [`SURVEY.md`](SURVEY.md): a hauling
     contract, a salvage contract, a bounty, and a contract allowed to fail.
9. **Stage 6, second half, then stage 7.**
   - **6b-A, 6b-A2 and 6b-B are on `main`** (6b-B in the seventh session; left by its review: a
     misspelled top-level key, `"Telemetry"`, is only an unknown setting, so the reader stays on;
     no test pins that the reader's reason is cleaned and cut to 120 characters before it is
     logged). Next: **6b-C** (`T032`: the page's balance cell and ship band). The briefs are
     in `.claude/scbot/notes/T029/briefs/`, revised by `T045`. The entries carry the reviews'
     notes for B (one connection attempt can slip out while the gate closes during the schema
     load; pass `readouts=` to both `board.pick` and `board.build`) and for C (at the main menu
     the readouts block is left-over data: `views.readouts` should give null outside the game
     world, or 6b-C must not draw it on Preflight), and `T060`'s, second-hand until a recording
     checks them: the stream has no shield value, only two shield power flags and the SHLD
     light, which sits at MINOR in normal flight (so alert at MAJOR only, and draw no shield
     bars); the vehicle part may keep arriving after the player leaves the seat.
   - The user still has to compare the readouts with the cockpit once 6b-C shows them (its
     brief has the ten steps). VTOL is shown only on a ship whose VTOL the stream has shown
     moving: the recommendation, kept, not formally asked.
   - **Docs and routines** (`T011`; §16), last: the "set up on a fresh Windows install" section
     of `README.md` made complete (everything the dashboard changes outside the repo, the logon
     task now among them, each step safe to repeat, and Easy Anti-Cheat).
10. **What reviews and builders left open:** the lists in "Left open" below. `T012` the service
    and the page, `T013` the rig reference's rough spots (an Architect's pass, best after the
    side monitor is connected and the user has used the section), `T016` a trim of `SCBOT.md`
    (blocked: only if the user says yes). They are small: hand each to the stage that next
    touches its file where that is simpler.
11. **Scan readings on Mining and Salvage** ([`design/scan/SCAN.md`](design/scan/SCAN.md), the
    user's choices of 2026-11-29 in §15): designed (`T062`), reviewed and amended (`T067`, with the
    user's answer on lone rocks and pieces; captures in the git-ignored `data/design/scan/`,
    round 1's in `round1/`), then `T063`'s build after S3 and actions C2. It adds `reference/salvage.json`, made by
    `build_reference.py` from the salvage groups the ore presets already carry.

### Only the user can do these

In a ship or at the rig (root [`../CLAUDE.md`](../CLAUDE.md) has each item's history):

- Report on the six swapped wing buttons and on pin with a tap of the COM hat press (queue
  item 2).
- In a ship with missiles fitted, in Missile mode with a target locked, hold the launch button
  and say whether anything differs from a tap (root `reference/ISSUES.md` item 28; tried once in a Golem with no
  missiles, which could not show it).
- Flight reports still missing, by the lead's list: strafe on the mini-stick and the COM hat's
  target cycling (root `reference/ISSUES.md` item 20), the salvage bank on the right hat with fire left and right
  on A2 and A3, the tractor trial on the Golem OX, the jettison hold on A1, the docking tap on
  "AP", and the shield faces on the crewed ships (whether the pilot seat owns them on the
  Liberator, the Perseus and the Ironclad Assault).
- On the ground, whether the game still takes stick and throttle input while another window
  has the keyboard. It decides how the Claude terminal may be used in flight.

For the dashboard:

- The side monitor (connected 2026-11-30; the window from the shortcut lands full screen on it,
  confirmed by the user at about 11:24 AM): launch the game without touching mouse or keyboard
  while `fg_log.py` (read only, no window; steps in `.claude/scbot/notes/T008/`) logs which program
  has the foreground, then check keys, stick and throttle on the ground. **A rotation while the
  window is open is not checked, by the user's choice** (2026-11-30, about 11:28 AM: setting
  portrait just right took a while, and they don't want to change it); don't ask for it.
- **One session with the game running**, once telemetry 6b-C, the terminal (4b-D) and its switch
  (S4) are on `main` (the user: "no rush"): the readouts against the cockpit (the ten steps in
  `.claude/scbot/notes/T029/briefs/6b-C.brief.md`), the focus check above, and typing into the
  real terminal panel (a question, a snowman and an emoji).
- Look at what they have not seen: the rig reference in portrait; the theme's captures
  (`data/design/theme/`, `index.html` lists them); the light look (`"appearance": "light"` or
  `"system"` in the `theme` block of `data/config.json`, picked up live until S3 gives it a
  control); and the game's actions in Find (C1; its captures:
  `data/design/actions/c1/fix1/index.html`).
- Fly a session with the dashboard running and say what to change (stage 5).
- The logon task: `python dashboard/scdash.py stop`, and see that it is still stopped ten
  minutes later. **Seen in part on 2026-11-29:** the user ran `stop` at 11:29:40 AM, the task's
  relaunches at 11:30:59 and 11:35:59 each logged "not starting: stopped on purpose", and the
  service was started again at 11:36:52 at the user's word: seven minutes and two relaunches,
  not ten **[seen in `data/service.log`]**. **Settled on 2026-12-02** by the lead (no one at the
  desk, the service unused): `stop` at 5:35:16 AM, the task's relaunches at 5:35:47, 5:40:47 and
  5:45:47 AM each logged "not starting: stopped on purpose", `status` at 5:46:00 AM still "Not
  running ... Stopped on purpose": ten and a half minutes, three relaunches; `start` at 5:46 AM went
  through the task **[seen in `data/service.log` and `status`]**. (That a sign-in brings the dashboard back is seen: the PC started at 5:00:46 AM
  on 2026-11-29, and the service's `pythonw.exe` was created at 5:00:58 AM with `svchost.exe` as
  its parent **[seen in the process table and `status` at about 5:04 AM]**.)
- Time the actions list's start-up step three times: right after a Windows restart (a cold
  cache), while the game is loading, and in the PU. Each: `python dashboard/scdash.py stop`,
  delete `dashboard/data/rig/actions.state.json`, `python dashboard/scdash.py start`, then read
  `actions.took_ms` from `status --json` and the "actions list: built" line in
  `dashboard/data/service.log`. Targets: under 3 s and 100 MB (over 3 s is reported, not a
  failure).
- Compare the telemetry readouts with the cockpit, once stage 6 shows them (ten steps, in
  `.claude/scbot/notes/T029/briefs/6b-C.brief.md`).

### Questions waiting for the user

Each is put with AskUserQuestion, recommendation first. The rows keep their numbers from the
fourth session; answered ones are gone (they are in §15).

| # | Question | Recommendation, and whose | The other way, and what it costs | What waits on it |
| --- | --- | --- | --- | --- |
| 1 | Do reviews go to the Architect by default, or stay with Workers? | **The Architect** (the review of the prompts, 2026-11-28): the user's description of that role names review. `SCBOT.md` and the prompts say so, and the fifth and sixth sessions ran it that way. | Workers again, as on every stage before 2026-11-28: one paragraph in `SCBOT.md` ("Who reviews") and one bullet in each role prompt. | Nothing. Until answered, a review goes to an Architect. |
| 2 | Should a typed `/compact` be blocked as well? | **No, keep it** (the same review). With the install, compaction is off in the user's other projects too, where no guard runs, and there a typed `/compact` is the way out of a full session. | Blocked: "no compacting" holds without exception in this project, and a session at its line can only close. | Nothing. |
| 3 | Should js1 56 (shields to max, a hold) move to the left wing with the other power-assignment buttons? Asked on 2026-11-28, not answered. | None recorded. The left wing is full (49 to 51 the three increases, 52 the reset), so 56 would trade places with one of them, most likely the reset (root `reference/ISSUES.md` item 29). | Staying: the hold sits under the three power toggles on the right wing. | Nothing. A yes is a binding change like root `reference/ISSUES.md` item 29, with the cards and the rig data. |
| 5 | Theme: is it right that the default look turns from cyan to blue? Not put to the user yet. | **Yes** (the designer's decision, open to change; THEME.md, "Decided by the design session and the review"): with the default base `0,0,255` the rig's blue replaces the cyan accent the look was chosen with, and the ground barely changes. It is what the request asks for, and stage A is built that way. | Keeping cyan by default: the page does not match the rig's lights until the user sets a base. | Nothing; a no changes one default. |
| 10 | Shield faces: which seat were they in when the faces worked in the Corsair? Asked, not answered; the docs assume the pilot seat. | - | - | Nothing. |
| 11 | `SCBOT.md` grew from 255 to about 490 lines with the crew rules. Do they want an Architect to trim it? | An offer, not a recommendation. Nothing of theirs may be lost; the prompts' review audited that once. | - | `T016`. |
| 12 | Light look: the toast's shadow stays black at 55 % on the light page (the desk panel's follows the look). Change it? Not put to the user yet. | None recorded: S1's review (`T049`, F6) left it as the design owner's call; its capture is `.claude/scbot/notes/T049/captures/toast_light_0-255-0.png`. | The shadow follows the look, as the desk panel's does (`rgba(24, 32, 48, .22)`). | Nothing. |

Decisions builders made on the way, open to change and not yet shown to the user as such:
`FAR_TIMER_HOURS` = 3 (on Now, a countdown further out steps back and the next step leads);
Combat with a contract puts the contract above the tally; three alerts shown, the first in
full; the page counts the service as gone after two keepalive intervals plus 3 s; for the
window, a browser tab does not count as the window, "already open" from the shortcut is a
message box and does not bring the window forward, and the icon is the dashboard's own
([`CLAUDE.md`](CLAUDE.md), "The page" and "Stage 4: the window"); for the logon task, no
`Priority` in its definition (the scheduler's default, said to be below normal; a
`<Priority>6</Priority>` is the change to try if the window is seen to redraw slowly after the
game, and it is the user's decision); for the actions list (C1, judged acceptable by its
reviewer), no retry after a fetch that ran out of time, and hiding the gamepad's groups while one
of them is chosen chooses "On foot, ground, menus".

### Left open by reviews and builders

Collected from the notes of the fourth to sixth sessions (`data/handoff/session4/<piece>/`,
git-ignored, and `.claude/scbot/notes/T0nn/`) and from the queue entries' notes. None of it
blocked a commit.

**The service and the logic** (`T012`; the hung loop that looked live and Cargo's missing next
step were fixed by `T141`, tenth session):

- **Liveness costs a little at idle** (`T141`, measured by its review `T143` **[seen]**): about 3
  more wake-ups a second (the watchdog's look and the wait's 1 s slices), 0.16 % of one core quiet
  against 0.08 % before; within "effectively zero". One timer doing both jobs would take one back
  ([`CLAUDE.md`](CLAUDE.md), "Liveness follows the main loop").
- Rare disk writes still run under the main lock (`unmapped.json`, a session summary,
  `run.json`, a damaged file's rename): none was measured. A change in flight at the moment of
  a stop is saved, but its client may see a dropped connection (read in the code, not seen).
- Documented limits of the name hiding: an overlapping pair of names still reads "another
  player-Jones"; duplicate keys in `plan.json` are not counted; in a contract against a player,
  every objective outside the known tables is withheld (it fails closed, by design).
- `timeline`, the local console tool, still prints shard names, by decision.

**The page** (`T012`; fixed by `T142` and its fix round `T149`, tenth session: the rows a fit
cuts are counted ("+N more", the current objective never dropped with its pane), no strip text
paints past its box, the clock's and the countdowns' digits are tabular, the terminal band's
300 px floor, the refit on a tick that changes a live text's length, `log_found` drawn, the
fields the page does not draw named in `STATE.md`, the five old mutations and the reconnect
timer each caught by a test):

- **Never seen:** the views on the 15.6 inch panel by the user (it is connected since
  2026-11-30; only the first window was seen there, moved by hand); the Salvage view with real
  data (no log of a salvage session exists); the 4K tab by eye.
- **Left by 6b-C's review** (`T100`, 2026-11-30 **[seen]**): with three alerts and a hand pick,
  Idle (1080x1920, terminal on) scrolls by 11 px and Preflight (1920x1080, terminal on) by 4 px
  (scrolling is the designed fallback). At 760 to 820 px wide with the longest names and no
  balance, the strip's ship takes a fourth row; nothing paints past its box (`T142`).
- The ship band's figures stay proportional: this face's tabular digits are wider than its "8",
  and at 1080 the widest speed would take a third line (`T142`, measured).
- Not drawn, by `T142`'s choice, recorded in `STATE.md`: the mockup's pin and ship icons in the
  strip's place and ship cells (the words carry it, and they would take about 56 px at the 1554 px
  edge). Not yet shown to the user as a choice.
- Fixed but not looked at again: nine quick timers in the panel (the list now scrolls at
  280 px), a change that is never answered (an 8 s limit now).

**The rig reference** (`T013`'s design pass, built as `d4b6af1`; [`design/rig/PASS.md`](design/rig/PASS.md)
has every decision, kept or changed, with its measurement):

- Fixed by `T151` (reviewed by `T148`'s fourth round): the whole-section scroll draws its diagram
  so the rows the floor leaves in sight stay in sight (Right module side-on with 100 to 160 px of
  alerts: 5 to 7 of 13 rows, was 1 to 3); the wide and tall arrangements without the terminal fall
  back to side by side or above the rows before scrolling; rows in sight outrank the 1.1x gain.
- Left by that review, low: on the main screen with the terminal off, a page's first layout at a
  new size takes 260 to 440 ms where the wide fallback searches widths (9 to 20 ms before; the side
  monitor 5 to 42 ms), so dragging a window's edge can stutter: stop the search once rows in sight
  fall, or search by halves. The scroll arrangement's scale is not monotonic with height (Right
  module larger at a 120 px alert than at 100). Tall's last fallback draws at exactly `p.least`
  where the width would allow more.
- Kept by decision: text inside the art stays raster (the device's own engravings; every fact is
  also in type at 18 px or more); diagrams at 2x stay soft; Grip front on the main screen with the
  terminal on scrolls by a few rows (PASS.md D1).
- Not proven: nothing seen on the real panel; a real three-line band (a 48 px alert stood in);
  no real mouse beyond the user's own use.

**The window and the logon task** (`T019`, `T037`, `T051`):

- What only the side monitor or a person can show is listed in [`CLAUDE.md`](CLAUDE.md),
  "Unverified until checked by hand or with the side monitor" (queue item 6). One case left by
  reasoning: between the last look at the process table and `WM_CLOSE`, the window's process
  could end and its id go to a new process with a window of the same handle value.
- **Displays at other scales** (the side-screen fix's review, `T099`, findings 6 and 7, left open
  by the lead: both of the user's displays are at 100 %). `_scaled_rect` places another display
  against the primary's near edge; Chromium's own rule [ref: `ui/display/win/scaling_util.cc`,
  fetched 2026-11-30] keeps a display lined up by its far edge when the far edges meet and keeps
  the offset as a share of the edge. Under the code's estimate the window lies on the side in all
  6,432 made-up layouts the reviewer ran; under Chromium's rule 6,414, with 18 ties (main 100 %,
  side 200 %, ends lined up) that a nearest-display tie-break could send to the main screen; with
  the main at 125 to 200 %, full screen still lands on the side but the window after F11 runs off
  the side's bottom. Were the switches read in physical pixels, 1,440 layouts would go full screen
  on the main screen (§14 item 2, still open). If the user ever changes a display's scale: make
  `_scaled_rect` follow Chromium's rule, and check on the real displays.
- The task's accepted limits (`T051`): a data folder or Python path with a letter outside the
  console's code page fails `install`'s own read-back (this PC's paths are ASCII); the repo
  folder is writable by every account on the PC, so the script the task runs at sign-in can be
  rewritten by any of them (one account here).

**The game plan knowledge base** (`T055`, for stage C, by its stage B fixer): a run's ship over
80 characters or a note over 300 passes the state check and then the build refuses without
naming the field; at 1000 px the Ships and Places tables scroll sideways; day summaries print
".;" where they join headlines.

**Tests** (`T012`, `T042`, from the queue entries' notes):

- Flaky under load, each passing alone: `test_page_browser` "travel overflows its region by
  15 px" (seen by four builders before the fit fix `48f769a`; not seen since),
  `test_page_rig.test_every_number_sits_on_its_mark` (before a wait fix landed), and
  `test_terminal_switch.OnAndOff.test_2_off_with_the_standin_running` ("the stand-in outlived
  the switch": once in a whole-suite run at -j 6 on 2026-12-01, 3 of 3 alone right after). Since
  `T141` no test service can see the real game (`SCDASH_TEST_NO_GAME`, set by the test library
  for the run and every child; a fenced run logs it), and the theme's held-file tests let go
  before their folder is removed.

**Tools and reference** (`T014`, `T015`, `T012`):

- Left by `T014`: `free_port()` in the test helpers closes its socket before the instance binds
  (narrow, never seen to fail); no test checks `_meta.generator`, which any edit of
  `build_reference.py` moves in every table (only `--check` says so); no real launch in the
  default suite takes the breakaway path (a mocked test covers it); the test run's job cannot
  hold what the Task Scheduler starts **[verify]**, so no test may use the real task (the seam
  `SCDASH_SCHTASKS` makes sure of it, `test_task.Net`); the catalog reader follows
  `gamedata.py`'s writer, not strict Markdown, for a backslash right before an escaped pipe (no
  row has one).
- The rig data's code hash agrees across Python versions by construction only: Python 3.12 is
  the one version it was run on.
- The guard, by its review (`T035`): a sub-agent can write its own `.wrote` record and so open
  any file at its cap; `check` never reads a transcript.
- The privacy scan helper skips only a PNG's image data (IDAT and fdAT bodies) since `T141`,
  and scans every other chunk raw plus the decompressed text of zTXt and iTXt (review `T143`: a
  first version that read text chunks only missed names it used to catch). A scan of the whole
  root is clean again. Not caught, on purpose: text inside an APNG frame's image data.

### Reference data: what a reader must know

Everything committed is read from the game's own files, except the UEX yield rows named below.

| Table | The caveat |
| --- | --- |
| All of them | A generator run took about 80 s and 520 MB before 2026-11-28 (35 s that day). It goes online only with `--fetch`, never with `--check`. `_meta.inputs` covers every hand file and the card tables of `tools/regen_cards.py` (as Python parses them, so a comment there moves nothing); `tests/test_reference.py` fails while it is stale. On 2026-11-28 a rebuild took 35 s and `--check` 37 s, game closed (memory not measured). |
| Salvage readings (`salvage.json`, T063) | Made from the mining placement presets' four `Salvage_` groups (22 of 49 presets): 25 classes, readings at 56 of the 79 ore spots, and every preset's in `any`. That a group reads the sum of its pieces is [ref], not seen. `clustering` (`probabilityOfClustering`) is kept as the record gives it: 25 and 40 on the Legendary and Epic rock presets, 0.1 to 0.8 on the hull pieces', whose scale is not known [verify]. The one test made of it is "under 100", which gives the lone rows: a hull piece at 2,000, and in `ores.json` the `alone` reading of 10 Legendary and Epic rock classes, never in `sizes[]`. The cargo containers' 1,700 is listed because it equals the Avenger Titan derelict's; whether a ping shows a container that way is [verify]. Terminus lists Stanton's salvage and belt rocks because the game's own `pyro6.socpak` binds Yela's belt preset there [game]; whether that ring spawns in play is [verify]. No hand file. |
| Contract kinds | **The lookup order is in the file's `_meta.lookup`, and readers must follow it** (`refdata.contract()` does): the contract name, then the generator when all its contracts agree, then the title, then the rules, then "mission" and the unmapped list. Unverified: that a legacy contract prints its generator's name in the marker line. |
| Ships | Cargo is counted in 1.25 m grid cells. Many ships carry their grid outside the default loadout, in a vehicle definition this build stores encrypted; there the cargo comes from the one cargo-grid record named for the class (`cargo_how` says which) **[verify]**. All 11 fleet ships resolve. 226 classes have several grids named for them and carry no figure. |
| Shops | Of 310 shop names, 110 are shared across a chain, so for those the place is the last inventory location in the log. |
| Refining | The game's records hold no numeric cost or time for a method, only a speed and a yield grade with text; nothing was invented. Levski has the shop but not the amenity. `refineries.json` carries UEX yield rows in git, and the user decided on 2026-11-27 that they stay (§15). |
| Prices | `data/reference/prices.json`, git-ignored because prices age by the day: built from UEX's tables saved on 2026-11-27. A copied snapshot file gets a new date, and `--check` then says the prices would change. |
| Controls per mode | The choice of controls is in `controls.hand.json`, each marked flown, unverified or trial as root [`../CLAUDE.md`](../CLAUDE.md) has it. The wording is read from `tools/regen_cards.py` without running it. |

### What the Windows reinstall of 2026-11-27 still means

The user wiped the PC and reinstalled Windows 11 and the game on 2026-11-27. Their
system-refresh kit (theirs, outside this repo) restored the tools, this folder and Claude's
memory. What still matters:

- **Every game log from before that evening is gone for good.** The 409 logs behind the
  **[seen]** counts in §3, in [`CLAUDE.md`](CLAUDE.md) and in the measurements cannot be read
  again: those figures stand as a record. The only real logs on this PC are from sessions
  played since, and the kit backs the game's logs up from now on. A new marker can be learned
  only from a session the user plays, from the game's own files, or second-hand from other
  tools' parsers.
- **The privacy scan and `tests/test_privacy.py` learn the user's handle and ids from the
  local logs.** On a PC with no logs they know only the Windows user and PC names.
- **Easy Anti-Cheat has to be installed by hand after a reinstall.** The game refused to start
  until its own signed installer was run elevated, with the user's OK:
  `LIVE\EasyAntiCheat\EasyAntiCheat_EOS_Setup.exe install <productid>`, the id being the
  `productid` in `Settings.json` beside it.
- **The telemetry variable** `GRPC_CLIENT_SERVER_ENABLED=true` is set for the user with `setx`
  (their standing decision, §15) and has to be set again after a reinstall. With it, the log
  shows the stream registered on `127.0.0.1:2942` **[seen 2026-11-27]**.
- **The logon task has to be registered again after a reinstall** (`python dashboard/scdash.py
  install`, with the user's OK): it lives in the Task Scheduler, not in the repo, and
  `data/task.json` records only what was registered.
- **The repo must sit at this path** (`...\StarCitizen\LIVE\user\client\0\controls\mappings`),
  or Claude's memory for the project does not reconnect.
- **`dashboard/data/` and `gameplan/` are git-ignored** and survive a reinstall only through
  the kit's backup: the user's `plan.json` (now written by `tools/gameplan.py` from
  `gameplan/data/state.json`), the session records, the mockups and captures in `data/design/`,
  every note in `data/handoff/`, and the game plan page. `gameplan/` is in the kit's backup
  since 2026-11-29 (`T061`, with the user's OK); `.claude/scbot/` (the queue, the notes and the
  reports) is git-ignored too.
- CSR's code, when it has to be compared again: clone `archelium/csr` at commit `ba6dad0`.

### How the build is run

The user asked for it to be orchestrated (2026-11-27): one session leads, and a crew of
sub-agents does the work, each in a context of its own. **The crew's rules are not restated
here.** They are in [`../SCBOT.md`](../SCBOT.md) ("Running a crew", "Context budget", "Other
sessions", "Leaving things for the next session"), in the two role prompts
([`../prompts/SCBOT-ARCHITECT.md`](../prompts/SCBOT-ARCHITECT.md) and
[`../prompts/SCBOT-WORKER.md`](../prompts/SCBOT-WORKER.md)), and, for the guard and the queue,
in `prompts/SCBOT-README.md`. What follows is what is particular to this build, and the traps it
has met.

- **One piece, one fresh builder, then the lead's checks, then a reviewer that tries to break
  it, then the fix round, the reviewer's confirmation by running, and one commit, pushed at
  once.** Every review so far found real faults the tests had missed. Every review of the fifth
  and sixth sessions was an Architect's.
- **A review returns its findings in its final report.** The harness refuses a sub-agent's
  `REPORT.md`, so a reviewer keeps its working files in its notes folder and puts the findings
  in the report, which the guard saves under `.claude/scbot/reports/<session>/`.
- **A fix round goes to a fresh builder once the old one is past about 60% of its context.**
  Seen on 2026-11-28: three builders at 66%, 70% and 88% after two or three rounds each. Every
  fix round of the sixth session went to a fresh builder.
- **The lead tests exactly what it is about to commit.** Stage the files by path, then
  `git checkout-index --prefix=<scratch>/ -a` exports the staged tree to a scratch folder
  outside the repo, and the suite runs there. A reviewer gets the same kind of frozen copy.
  **A patch that passed in its worktree is run again on `main` before its commit:** S1 passed
  1,158 tests in its worktree and failed a pixel test twice on `main`; the causes were in the
  test's own captures, found and fixed in three rounds (`T050`, the S1 row above).
- **Parallel builders on overlapping files work in git worktrees** under `.claude/worktrees/`.
  The Agent tool's own worktree isolation refuses this repo (it compares the path with a
  lower-case `c:` against git's upper-case `C:`); start the builder without isolation and give
  it the worktree's path. The builder leaves its work uncommitted and writes `changes.patch`
  into its notes folder. When `main` has moved, the worktree is brought up with `git merge
  --ff-only main` and the builder's files are merged three ways, file by file, against the
  commit it started from (`T050`'s `merge3.py`, which works on LF text and writes the files
  back with CRLF: `git merge-file` on the CRLF copies against LF blobs made each file one whole
  conflict). Seen on 2026-11-29: C1's worktree was brought up twice while it was in review (two
  conflicts in `CLAUDE.md`, both sides kept), and 4b-B's was merged onto S1 (one conflict in
  `config.CHOICES`, both kept). Under `core.autocrlf` a patch once wrote `rig.json` with the
  wrong line endings (run the generator again). A worktree holds its own copy of `MOZA.xml`;
  under a folder whose name starts with a dot the game did not list it (seen once: root
  [`../reference/ISSUES.md`](../reference/ISSUES.md) item 27). Remove worktrees and their branches once their
  patches are on `main`; `git worktree remove` needs `--force` when a worktree still holds
  changes, and that waits for the user's OK (as for the sixth session's three, removed after
  each one's changes were checked against its commit).
- **Edit files with the Edit and Write tools.** Seen by builders on 2026-11-29: a Bash heredoc
  in this harness alters backslashes, and Python's `read_text()` with `write_text()` turned two
  CRLF files to LF. A script that rewrites a file reads it with `newline=""`.
- **The privacy scan before every push** is `python dashboard/data/handoff/privscan2.py <repo
  root> [subfolder ...]`, a local helper that is not tracked. It searches the files git would
  publish for the user's handle, ids, addresses, profile paths and e-mail addresses, learned
  from the local logs, and exits with 1 on any hit, so a commit chained after it with `&&`
  stops. Run on an export or a worktree, it needs `PRIVSCAN_LIVE` set to the game's `LIVE`
  folder, or it learns no names and is blind. Name the subfolders a commit touches: a scan of
  the whole root hits a false "e-mail" inside a card PNG ("Left open", Tools).
- **Unfinished work can be snapshotted while agents run** (the user asked that nothing be
  lost): `dashboard/data/handoff/wip_snapshot.ps1` builds a commit from the working tree with a
  temporary index, leaving the tree and the real index alone, and pushes it to a branch named
  `wip-dashboard`, only after the scan finds nothing. That branch does not exist now. Delete it
  again each time everything on it is on `main`.
- **The live service runs the code that is on disk, and it runs through the logon task.**
  After a commit that changes the service, `python dashboard/scdash.py stop`, then `start`,
  which goes through the task (seen twice on 2026-11-29, "In short"); the open page reloads
  itself. **The user's standing word (2026-12-01): restart it without asking, even while it runs**
  (the game or the panel's Claude included); read `status` on its own first and tell the user
  afterwards what was running, since a stop ends the panel's conversation (it stays in `/resume`,
  and the page offers it again). A change to page files only (`web/`) needs no restart: the service
  reads them from disk on each request. While the tree holds an unfinished `service.py`, run it from an export of `main` in a
  scratch folder (`scdash.py start --data <repo>/dashboard/data --live <LIVE>` from there, which
  starts it directly); it holds the data folder's lock, so the task's relaunch every five
  minutes should exit at once (the life cycle in [`CLAUDE.md`](CLAUDE.md), step 2) **[verify:
  not tried]**.
- **The suite uses temporary folders and free ports and never touches port 47826, the live data
  folder or the real Task Scheduler,** so it can run while the user plays. Run it through
  `discover` (`python -m unittest discover -s dashboard/tests`): a test file run by its path
  cannot import its helper. It takes about 20 minutes (1,411 tests in 1,182 s on `7531f5c`'s
  staged tree, and 1,239 s with the game running; the page's 131 alone about 9 minutes). The knowledge base's own
  tests are `python tools/test_gameplan.py` (95, about 25 s).
- **While the game runs.** With 64 GB the old limits (a small flood test, no reference
  generator, one headless browser at a time) are gone: at 12:39 PM on 2026-11-28, with the game
  running (about 21.7 GB) and six crew agents running suites, 26.7 GB of 63.9 GB was free, and
  the day's game sessions all quit cleanly with no low-memory warning. The game ran for most of
  the sixth session, with suites beside it. Renders stay headless: a visible window can take the
  focus from the game.
- **Reports and meters.** The guard saves every final report under
  `.claude/scbot/reports/<session>/`; `python tools/scbot.py status --session SCBOT-1` and
  `meter` print how full each context is. The guard's first call no longer warns that the
  limits are off: "no reply yet" is the start state for 60 s (`T015`).
- **Earlier agents' scripts, to read before writing new ones:** `data/handoff/review/` (the
  request-guard and front-end attacks, the hostile-line and privacy probes of stage 2),
  `data/handoff/session3/` and `data/handoff/session4/` (per piece: capture scripts, mutation
  runs, probes; `session4/views/cap.py` captures any view from a test instance), and each crew
  member's folder in `.claude/scbot/notes/` (C1's captures: `T004/fix1/scripts/cap_fix1.py`).
- **Read the clock before writing a time.** The fourth session wrote four times from memory
  and had to correct each.
- **The user's decisions are put to them as questions with a recommendation** and recorded in
  §15. A rule from the docs is not a fact until someone has seen it: the joystick-order check
  was built on one, raised a false alarm with the user in the pilot seat, and was corrected the
  same hour (§4).

[`CLAUDE.md`](CLAUDE.md) in this folder has the working notes for the code that exists.

This file is the brief for the Claude session that builds the dashboard. The user starts that
session with `@SCBOT.md` and asks it to continue on this plan. It says what to build, why each
constraint exists, what is already known and what still has to be checked, and how to tell that
each stage is done. It does not repeat the project's own rules: read
[`../SCBOT.md`](../SCBOT.md) and [`../CLAUDE.md`](../CLAUDE.md) first, and follow them where
this plan is silent.

Each fact below carries how it is known, the same way the rest of the project does:

- **[seen]** read from the user's own game logs or files on this PC.
- **[ref]** from documentation or a community source, with the source named. Second-hand.
- **[verify]** my reasoning or an open question. Check it before relying on it.

## 1. What this is

A small background program that reads Star Citizen's own log file while the user plays and shows
what matters right now on a second monitor: where they are, what the plan says to do next, the
numbers they need for the job in hand, timers, and alerts.

The side monitor is a 15.6-inch 1920x1080 screen **without touch**. The user stands it either
way up, landscape (1920x1080) or portrait (1080x1920), as they feel like on the day, so the page
has a layout for each (§11). The user's hands are on a stick and throttle, so nobody operates the
dashboard during play. It has to run itself: pick the right view from what the log shows, and be
readable at a glance from a seat away.

## 2. What the user asked for

| Their words | What it means here |
| --- | --- |
| "a dashboard or something for star citizen" on a second screen | A glance-only display that follows the game by itself. |
| "an html thing in a browser" | A web page, fed by a small Python script. Agreed with the user. |
| "run from within this project in a sub folder that way we keep everything in git" | Code, docs and generic game reference data live in `dashboard/` in this repo. The user's own play data stays in a git-ignored folder, because the repo is public (agreed with the user). |
| "make sure its a service" | It starts by itself, runs in the background, and never runs twice. §6. |
| "idempotent" | Every command can be repeated with the same end result, and the same log always produces the same state. §7. |
| "safe to run" | It cannot harm the game, the PC, the account or the user's privacy. §8. |
| "performant as much as possible" | Memory is tight on this PC while the game runs, and adding RAM is not an option. Every megabyte and every wake-up is a cost. §9. |
| "it will be in either portrait or landscape mode ... depending on my mood" (2026-11-27) | The page has two layouts, 1920x1080 and 1080x1920, and picks one from the shape of its window. There is no setting to change. §11. |
| "a terminal window running claude inside of this dashboard ... so instead of it being a read only dashboard i can alt-tab to it while in quantum and ask questions"; "i dont want to type in claude to start it" (2026-11-27) | A terminal panel in the page that runs Claude Code, and only Claude Code, started by the dashboard itself in this folder. §4 (*The Claude terminal*), §8, §12 stage 4b. |
| "a tab or section that i can select/switch to with the mouse ... that shows the reference cards for the moza rig", "for both portrait/landscape modes", "like a quick reference section" (2026-11-27) | A rig reference section in the page: every button and axis with its diagram, rearranged for the screen, picked with the mouse and kept until the user goes back to the live views. §4 item 18, §11, §12 stage 3. |

## 3. What it can and cannot know

The dashboard reads files only. The game does have a live data feed, but it is off by default
and undocumented, and using it is the user's decision: see *The game's telemetry stream* at the
end of this section.

**Can know, from `LIVE\Game.log` [seen]:** the markers below are in the user's logs. Memory note
`sc-game-log-reading` has the full list with caveats; derive the real patterns from recent files
in `LIVE\logbackups\`, not from the wording here.

| Event | Marker in the log |
| --- | --- |
| Joysticks found at launch, in order | `Connected joystick0: <name> {GUID}` |
| Session start, and its backup name | first line `<time> BackupNameAttachment=" Build(<n>) <date> (<HH MM SS>)"  -- used by backup system`, then `Log started on ...`. Like every line, it starts with the UTC time in angle brackets. |
| Reached the main menu, entered the game world, or respawned | `[CSessionManager::OnClientSpawned] Spawned!`. The same line means three things **[seen 2026-11-27, 69 November logs: 99 at the menu, 80 world entries, 44 respawns]**. At every launch and every return to the menu it marks the menu. The first one after `<Join PU>` is entering the game world. One while already in the world is a respawn, and all 44 followed a downing or a death. On a respawn, `Update Inventory Location` is logged a few milliseconds *before* it, not after. |
| Quantum target chosen | `<Player Selected Quantum Target - Local> ... selected point <CODE>` |
| Route start and fuel estimate | `<Calculate Route> ... Projected Start Location is <name> for route to destination <CODE>` and `... fuel estimate <n>`. These are also logged when a route is only plotted on the map (`Player Requested Fuel to Quantum Target`), so a route line by itself is not a chosen target: only the selection line above is **[seen 2026-11-27: 114 route targets for 99 selections]**. |
| Quantum arrival | `<Quantum Drive Arrived - Arrived at Final Destination>`. The line can be for someone else's ship: on 2026-11-27 one named a Golem OX that was not the user's, while the user's own jump logged a target and no arrival. Match the vehicle id **[seen 2026-11-27]**. Of 83 arrivals in the November logs, 4 were other players' ships. |
| Arrival at a station or landing zone | `RequestLocationInventory Location[<name>]`, `Update Inventory Location`. The first is also written every time the storage screen is opened (93 of 322), so it says where the user is, not that they just arrived **[seen 2026-11-27]**. |
| Ship retrieved | `SetVehicleSpawningInformations - VehicleEntityId: [<id>]`. Usually split over two lines (78 of 80): the first ends with `LandingArea: <handle>'s`, and the second, with its own time prefix, holds the hangar size **[seen 2026-11-27]**. |
| Ship name | notice `You have joined channel '<Ship name> : <handle>'` |
| Left the pilot seat, with ship class | `<Vehicle Control Flow> ... ClearDriver ... '<CLASS>_<id>'` |
| HUD notices | `<SHUDEvent_OnNotification> Added notification "<text>"`: jurisdiction, armistice, monitored space, hangar queue and "Hangar Request Completed", "A Refinery Work Order has been Completed at <station>", "destination is obstructed", medical bed, "Regeneration - Location", "Local Emergency Services". Each notice is logged up to three times and can span lines: see *Reading the lines* below. |
| Contract accepted, completed | notices `Contract Accepted:  <title>: ` and `Contract Complete: <title>: `, each line carrying `MissionId: [<guid>]` (39 and 13 notices in the November logs; counted as lines they are 272 and 77, because each notice is logged up to three times) **[seen 2026-11-27]** |
| Objectives | notices `New Objective: <text>` and `Objective Complete: <text>` (85 and 33 notices) **[seen 2026-11-27]** |
| Contract ended, and how | `<EndMission> Ending mission for player. MissionId[<guid>] ... CompletionType[Complete]` or `[Abandon]`, then `Reason[...]` (20) **[seen 2026-11-27]** |
| Fatal crash into something | `<FatalCollision> Fatal Collision occured for vehicle <CLASS>_<id> [Part: ..., Zone: <zone>, PlayerPilot: 1] after hitting entity: ...` (4) **[seen 2026-11-27]** |
| Blueprint received | `Received Blueprint` |
| Ship destroyed | `<Vehicle Destroyed> Vehicle '<CLASS>_<id>' ... reason [<r>] ... killer '<name>'` (other players' ships appear too: match the entity id) |
| Thrown out of a destroyed ship | `<[ActorState] Dead> ... Actor '<handle>' ... ejected from zone '<CLASS>_<id>' ... due to previous zone being in a destroyed vehicle` (19 in November) **[seen 2026-11-27]**. It is not a death marker by itself: another tool's notes say only about 60% of these coincide with a death **[ref]**. |
| Death with gear lost | a burst of `ItemRecoveryEntitlement` lines, one per item. A fall that only downs the user logs neither this nor the line above (memory note `sc-game-log-reading`). Another tool warns the burst can also be for a body nearby **[ref: CSR]**. |
| Downed, injured | notices `Incapacitated: ...` (36) and `<Minor/Moderate/Severe> Injury Detected - <part> - Tier <n> Treatment Required` (2) **[seen 2026-11-27]**. Downed is not dead: of the 36, 27 were followed by a respawn, 8 by normal activity with no respawn, and 1 by a quit. The "Local Emergency Services" notice was followed by a respawn 23 times out of 23. |
| Refinery order(s) done | notice `A Refinery Work Order has been Completed at <station>` or, for several at once, `<n> Refinery Work Orders have been Completed at <station>` (8 notices and 1) **[seen 2026-11-27]** |
| Clean exit from the game | `<SystemQuit> CSystem::Quit invoked with - cause=30016, reason=Quit via console command, exitCode=0`, in 68 of the 69 November logs **[seen 2026-11-27]**. The reason reads `User closed the application` instead in 12 of them. A log that ends without the line ended in a crash or a kill. |
| The user's own handle | `<Legacy login response> [CIG-net] User Login Success - Handle[<handle>]`, once per launch **[seen 2026-11-27]** |
| A planet or moon coming into range | `<InvalidateAllTerrainCells> Planet OOC_Stanton_4_Microtech invalidated all terrain cells` (376 in 16 logs) **[seen 2026-11-27]**. Fires on loading and on unloading, so it says "near", not "at". |
| What a supply shop offers | `LoadShopInventoryData ... AddingCommodityBox ... shopName[...] commodityName[ResourceType.<Name>]` when a shop lists its goods (153 lines in one log, at a base's admin shop: fuel, ammunition, RMC, metals) **[seen 2026-11-27]**. The line has the name but no resource id, so it cannot name the ids in a sale line: `resources.json` still comes from `Game2.dcb` (§10). |
| Which contract a mission id is | `<CLocalMissionPhaseMarker::CreateMarker> ... missionId [<guid>], generator name [<giver>_<kind>], contract [<internal name>]` (110) **[seen 2026-11-27]** |
| Shop purchases and sales | `SendShopBuyRequest` / `SendShopSellRequest` (shop, price, item) and `ShopFlowResponse ... result[...]` |
| Ore sold to a refinery | `<...FlashCallback_OnSellToRefineryPressed>`, then about a second later `OnRefineryRequest ... SShopRefineryRequest ... shopName[SCShop_RefineryAdmin_ORE]`. Neither says what was sold or for how much. Seen on 2026-11-26 and 2026-11-27. |
| The fabricator screen opened | `ReuseChannel ... blueprint_library.v1.BlueprintLibraryService`, then at once `<Query Inventory> ... Inventory[<fabricator id>:Container:0]`. Nothing else names a placed fabricator: placing it logs nothing, and so does its disappearing **[seen 2026-11-27]**. |
| Commodity sold or bought at a trade terminal | `SendCommoditySellRequest` / `SendCommodityBuyRequest`: shop name, amount in aUEC, a resource id, quantity and box size. Seen 2026-11-26 at the New Babbage TDD. The commodity is an id, not a name. |
| Joined a server | `<Join PU> ... shard[...]` |
| A ship stowed: the user's, or anyone's nearby | `[STOWING ON UNREGISTER] ... Attempting to stow current vehicle [<id>]`. Logged for every hangar around, 1,042 times in the November logs. It is the user's ship only when `<id>` matches their own `SetVehicleSpawningInformations` **[seen 2026-11-27]**. |
| Storage item count | `Freight Inventory Grid InventoryDataRequest Successful ... Item Count:[<n>]`. The count follows the storage screen's filter (156, 34, 42, 156 within 71 seconds with nothing moved), so a change in it is not cargo being loaded or unloaded **[seen 2026-11-27]**. |
| Mining gadget placed, with the rock's ore | `placed 'Mining_Gadget_<name>_<id>' on entity 'MineableRock_<kind>_<ore>_<id>'` |
| Which planet or moon, every 10 minutes | `PHYSICS INSTANCE STATS` block, the `planet cells:` line with a non-zero count |
| Screenshot taken | `ScreenShot: ScreenShots/<name>.jpg` |
| Leaving the game world, and why | `<Channel Disconnected> cause=<n> reason="..."`, with a twin `<Channel Process Disconnection>` line. Counted in the November logs **[seen 2026-11-27]**: 30016 "Player requested disconnect" (54) is the user leaving the server: a quit when `<SystemQuit>` follows (row above), otherwise a return to the menu. 30016 "DisconnectCmd: disconnect light ExitToMenu" (2) is also a return to the menu. After either return the session goes on. 30028 "player inactive" (1) is the inactivity kick. 30010 "Nub destroyed" (160) appears between the menu and the game and is not an end. 30013 appears only on `<Channel Process Disconnection>` (3), with a reason starting "Remote Disconnect - Signal raised ...": the *server* crashed. A crash of the game itself leaves no line at all (the log just stops), so that case is read from the process going away. Other tools say 30016 is also logged for a server drop **[ref, §14]**. One more cause turned up on 2026-11-27, in two launches: 41058 "Player Query failed". |

**What salvage, combat, hauling and missions leave in the log is in [`SURVEY.md`](SURVEY.md)**
(rebuilt 2026-11-27 without the old logs: each line shape with how it is known, the full set of
contract and objective notices from the game's own text, the 113 contract generators and what
each means, 16 things to check in the user's next sessions, and what the log cannot show).

Markers other tools use that are **not** in the user's November logs **[seen 2026-11-27]**:
`Contract Failed:` (real: the text is in the game's files and three tools parse it, so the user
simply had no failed contract; [`SURVEY.md`](SURVEY.md) §1), `granted control token for
'<CLASS>_<id>'` on taking the pilot seat (the logs have only the *releasing* line on leaving it,
so taking a seat is still read from the `You have joined channel` notice), and `<Actor Death>` /
`CActor::Kill` (another tool's code says the publisher removed these in late 2025). Don't build on
them.

**Reading the lines [seen 2026-11-27: 65 November logs, 528,724 lines].**

- **Encoding.** UTF-8 with no byte-order mark. Every line decoded cleanly, and the longest was
  1,181 bytes. Decode with replacement all the same, never strictly: another tool's notes record
  a stray Windows-1252 byte in mission text that stalled its reader for good **[ref: StarStats]**.
- **A notice can span lines.** When a notice's text contains a line break, the log splits it, and
  each piece gets its own time prefix but only the first has the `[Notice] <Tag>` part:

  ```
  <time> [Notice] <SHUDEvent_OnNotification> Added notification "Joined hangar queue.
  <time> Your place: 2. Max. estimated wait: 200.000000 s.: " [3] to queue. New queue size: 1, MissionId: [...]
  ```

  The second line holds the wait estimate that the stuck-queue alert needs. So a timed line with
  no `[Level]` part continues the record above it, and a notice is complete only once its closing
  quote has arrived. The continuation is nearly always the very next line with the same time,
  but not always: once in 2,086 notices a complete `<Vehicle Destroyed>` line sat between the
  two pieces, and 12 of 191 pieces carry a time one millisecond later. Other records split the
  same way (the ship-retrieved line in the table above).
- **A notice is logged up to three times:** the `<SHUDEvent_OnNotification> Added notification`
  record, an indented echo of the quoted text, and an `<UpdateNotificationItem>` line. Match the
  first only, or every notice counts two or three times.
- **Some lines have no time at all:** 7,983 of them (1.5%). They are the inner lines of
  multi-line debug dumps. Skip them, and tell them by the missing time prefix only: the line
  ending does not separate them (2,981 untimed lines end in CR LF, and 2,981 timed lines end in
  a bare LF).
- **No line may stop the reader.** A line that cannot be read (a damaged time prefix, a number
  that is not a number) is skipped and counted, and the offset moves on. The first build of the
  reader stalled for good on one such line; review caught it.
- **Checked because other tools get these wrong.** Across 2,021 notices: every continuation
  piece carried a time prefix (191 of 191), the longest notice was three physical lines, and the
  number after a notice's closing quote never repeated or went backwards inside one log. All 302
  `RequestLocationInventory` lines were for the user, none for another player. The level part is
  not always a single tag: `[SPAM 119][Error]` occurs, so don't assume one bracket.
- **Two families of location code.** Quantum targets look like `LOC_RR_S3_L1` and
  `OOC_Stanton_3b_Wala`. Inventory locations look like `RR_ARC_L1` and `Stanton4_NewBabbage`.
  `locations.json` needs both, and a leg in `plan.json` may list codes from either.
- **Size and speed.** November logs run from 32 KB to 5.4 MB (median 1.4 MB) and grow at about
  0.6 KB a second over a session, with 18 KB written in the first 10 seconds of a launch and
  160 KB in the first 30. Five older logs are far larger: 376 MB, 208 MB, 54 MB, 48 MB and 13 MB,
  all from February and March 2026, from error floods that reached about 3.7 MB a second. A plain
  Python loop with one compiled filter read all of these at about 120 MB a second on this PC.
- **More than the handle is personal.** A log also carries the Windows user name (`username ...
  signedIn`), the PC's name (`<Hostname>`), the account id and character id
  (`<AccountLoginCharacterStatus_Character>`), the player id on many lines, session ids, and
  server addresses. §8 and §13 cover what that means for test samples.

**Where the location codes come from [seen in the game's files, 2026-11-27, build
4.10.201.48085].** The quantum-target codes (`LOC_RR_S3_L1`, `OOC_Stanton_3b_Wala`,
`NewBabbage_LOC`) are not in `global.ini`. They are entity names in the solar system's object
containers inside `Data.p4k`. Each points to a star-map record in `Game2.dcb`, and that record's
own name is the inventory code (`RR_ARC_L1`), with a label that gives the display name. So one
record ties both code families to one place, and `reference/build_reference.py` reads the whole
table from the game (§10). `S1` to `S4` are Stanton 1 to 4: Hurston, Crusader, ArcCorp and
microTech, the same as `HUR` / `CRU` / `ARC` / `MIC`. Three things to know:

- **There are more than two families.** Runtime codes also occur: `NavPoint_Dynamic_<n>`,
  `MISSION_QT_...`, `rs_ext_...`. `locations.json` carries a list of prefixes for those.
- **A code can mean several places.** `ObjectContainer_RestStop` is Baijini Point, Everus Harbor
  or Port Tressler; the inventory location logged on arrival tells which.
- **An L-point's code is its station, not its asteroid field.** `LOC_RR_S3_L4` is ARC-L4 Faint
  Glen Station; the field the user mines is a separate record about 3,500 km away, and nothing
  is logged on reaching it. Leaving the field does show: the route's start is then named
  "ARC L4", the field's own name. So a plan leg, not the log, says that a jump to an L-point is
  a mining stop.
- Some names mislead: Stanton's Nyx Gateway is `RR_JP_StantonMagnus`.

**Can know, from other files:** new Game Bar captures in `%USERPROFILE%\Videos\Captures` (name and
time only), and the plan data Claude maintains (§10).

**Cannot know from the log [seen]:** speed, fuel, shields, cargo, what was mined, the quality of
anything, or the start of a refinery order. The log only records a refinery order when it
completes. Show nothing for these; a gap is better than a guess. The telemetry stream below
covers speed and fuel and nothing else on this list.

**The game's telemetry stream [ref, 2026-11-27: other tools' code and notes, and the names of
settings read from the installed game's program file; switched on and first recorded here that
evening, see "The first recording" below].**

- **What it is.** Since about 4.10.2 the game holds a small local server,
  `sc.game.telemetry.v1.GameTelemetryService`, at `127.0.0.1:2942`: gRPC over plain HTTP/2, no
  sign-in, read-only in this build. The publisher built it. It grew out of the motion-seat
  support announced in May 2026, where staff wrote that telemetry output would be expanded "to
  support other channels and integrations". It is not in any patch notes, and no statement
  permits or forbids outside programs using it.
- **How it is switched on.** Two ways are reported for the user's build. An environment variable
  on the launcher, `GRPC_CLIENT_SERVER_ENABLED=true` (CommandGlass, Wingman AI and others), which
  touches no file. Or a line in `LIVE\user.cfg`, `grpc.client.server.enabled = true` (CSR's
  notes, dated 2026-11-24 on build 13220821). **The variable works [seen 2026-11-27 evening]:**
  with it set for the user and the launcher restarted, the log's start-up block lists
  `[Env Var  ] GRPC_CLIENT_SERVER_ENABLED=true`, and eight seconds in come `<Register Service>
  Service 'sc.game.telemetry.v1.GameTelemetryService' registered` and
  `[sc.game.telemetry.v1.GameTelemetryService]: 127.0.0.1:2942 [Insecure]`. The `user.cfg` way
  was not tried and no `user.cfg` exists. Before that day the logs showed the service was never
  registered. The earlier note that a `user.cfg` line switches it on was half right:
  the other line in circulation, `server.game.telemetry.enabled`, belongs to the 5.0 test builds.
- **What it would add** (build 4.10.201): the aUEC balance, hydrogen fuel, speed, health and the
  other vitals, taking and leaving a seat as events (the log only has leaving), landing gear and
  VTOL state, coupled or decoupled, the ship's warning lights, which systems are powered, and
  countermeasure counts. About 15 to 18 full snapshots a second.
- **What it still would not give:** position or location, shield or hull values, cargo, anything
  about mining, contracts. So it does not close the gaps that matter most to the mining and
  crafting plans.
- **What the installed build really declares [seen 2026-11-27: read from `StarCitizen.exe`,
  build 4.10.201.48085, by two agents with separate extractors that agreed byte for byte].**
  - Two layout files, 28 messages, 131 fields. One service,
    `sc.game.telemetry.v1.GameTelemetryService`, with one method, `TelemetryStream`, which takes
    an empty request and streams snapshots.
  - A snapshot has six parts: vehicle, weapons, events, actor, force feedback, turret.
  - Every reading the plan wants has a field: hydrogen fuel, speed, the aUEC balance (a whole
    number), landing gear, VTOL, coupled, 10 warning lights, 9 power flags, countermeasures by
    type and amount.
  - No field for position or location, shields or hull, master mode, quantum state, cargo or
    contracts. That part of the list above is now first-hand.
  - Four settings exist in the program file, with descriptions: `grpc.client.server.address`
    (default `127.0.0.1:2942`), `server.game.telemetry.stream.interval.ms`,
    `server.game.telemetry.generate.without.clients`, and `server.game.telemetry.test.data`,
    which makes the game send made-up data. None has been set here.
  - **The same program file names other local services** that have nothing to do with
    telemetry: a query service with 11 methods and an editor bridge with pause and resume
    commands. Whether the game answers them on this port is not known. So "read-only" is proven
    for the telemetry service only, and the rule that the dashboard calls one method and no
    other (§8) matters in this build already, not only in 5.0.
  - A connection that is refused takes about 2 seconds to fail on this PC, so each attempt while
    the stream is off costs that long **[seen]**.
- **The first recording [seen 2026-11-27, 5:31 to 5:39 PM, the dashboard's own reader].** Eight
  minutes with `telemetry.capture()` while the user walked to a ship at MIC-L2, sat down,
  powered up and flew off. The file is in `data/telemetry/` (private: it holds the balance); a
  field-by-field summary with the private values masked is beside the survey notes in
  `data/handoff/`. Not yet compared with the cockpit by the user.
  - **The reader works on the real stream.** 7,209 messages, none undecodable, 15.0 a second
    (a message every 63 ms; the longest gap 1.0 s). A message is 96 bytes on foot and about 460
    seated, not the 700 this plan assumed.
  - **On foot only the actor part is sent:** vitals, `locomotion` (`ON_FOOT`, `SEATED`), the
    balance in every message, the air outside. The vehicle and weapons parts began 190.8 s in
    and stayed. `seat_name` appeared 14 s before them, and one `ACTOR_ENTER_SEAT` event came
    with their first message (it arrived this once; other tools saw it miss).
  - **A value that is zero or false is not sent at all.** Speed is absent at rest, `is_landed`
    is present only while landed, each power flag appears when that system comes on (power
    plants and coolers with the first message, weapons, life support and sensors 17 s later,
    engines 2 s after those). So "absent" has to read as off or zero, not as unknown.
  - **Seen changing as the cockpit would:** gear `DEPLOYED`, `RETRACTING`, `RETRACTED`;
    hydrogen fuel as a fraction, 1 down to 0.996, absent until power came on (2 s before the
    engines flag); speed up to 754 m/s in the minute before the quantum jump; boost reserves
    and output; ten warning lights with the values `OFF`, `NOMINAL`, `MINOR_ON`, `MAJOR_ON`;
    countermeasures as decoy 48 and noise 5; two weapons with powered and ready flags.
  - **The quantum jump, read again against the session's log [seen 2026-11-28].** What an
    earlier reading took for "the speed limiter active for two and a half minutes" was the
    jump: `ifcs_speed_limiter.active` came on in the second the jump began (5:35:57 PM; the log's
    "Left MIC-L2 Long Forest Station" is 5:35:58) and went off in the second it ended (5:38:25
    PM, "Arrived at ARC-L4 Faint Glen Station"), and was never on otherwise. Through the jump
    `speed` stayed frozen at its value when the drive engaged (344.78 m/s for 147 s), hydrogen
    fuel did not move, and `quantum_fuel` was never sent. So a speed readout has to go blank in
    a jump. That `limiter.active and not esp.active` marks a jump rests on this one jump
    **[verify]**.
  - **`.active` is not the user's setting** for ESP, G-safe and the speed limiter **[seen
    2026-11-28]**. `ifcs_esp.active` and `ifcs_g_safe.active` are off until the engines are on
    and off in a jump, and G-safe's goes off during each boost, while their `.enabled` stays on
    throughout. The readings `esp`, `g_safe` and `speed_limiter` in `telemetry_readings.py`
    read `.active`, so none of them is the toggle.
  - **Against the quirks below:** `vtol` did **not** always read deployed here: it went
    through `DEPLOYED`, `RETRACTING`, `RETRACTED` and `DEPLOYING`, in a ship that has VTOL.
    `quantum_fuel` never appeared, which fits "always 0". Altitude read 3.4e38 in space, as
    reported. Coupled stayed on throughout (`enabled` and `active` both).
  - **Decoupled and VTOL, settled in a second recording [seen 2026-11-27, 6:03 PM, the user
    flipping both on request].** When the ship is decoupled, `ifcs_coupled.enabled` and
    `ifcs_coupled.active` both stop being sent, within a tenth of a second of each other, and
    both come back together when it is coupled again (seen twice each way). The `ifcs_coupled`
    message itself still comes, empty (317 messages in the second recording), so the readings
    table's `coupled` reads False, not missing **[seen 2026-11-28]**. So the dispute
    between other tools over which of the two means decoupled does not matter in this build:
    either works, and absent means decoupled. `vtol` followed the switch truthfully:
    `RETRACTED`, `DEPLOYING` for two seconds, `DEPLOYED`, then `RETRACTING` for two seconds and
    `RETRACTED`. The coupled changes that fell close to the VTOL ones were the user's own
    presses (they toggled both several times, by their report), so nothing here suggests the
    game couples the ship by itself while VTOL is out.
  - Nothing in it gives a position, a location name, a shield or hull value, or a quantum
    state, as the layout said.
- **Quirks other tools recorded on the live build [ref: Starglance's `docs/FIELDS.md`, CSR's
  `docs/telemetry/NOTES.md`].** Check each against the cockpit before showing it.
  - Ship data arrives 5 to 6 seconds after sitting down, and only while seated.
  - The enter-seat event arrived 3 times in 6. The ship block appearing is the safer signal.
  - `vtol` always reads deployed, `quantum_fuel` always reads 0, and `manufacturer` is empty.
  - Hydrogen fuel is a fraction from 0 to 1 and reads 0 with the engines off.
  - Altitude reads as the largest possible number in space. Treat anything that large as none.
  - Whether decoupled is the `enabled` or the `active` part of `ifcs_coupled` is disputed between
    tools.
  - Two programs can read the stream at once.
- **Its rate can probably be set in the game.** The installed build has a setting
  `server.game.telemetry.stream.interval.ms`, described there as the write interval per client
  ("50 = ~20Hz") **[ref: an agent's read of the setting names in the program file]**. No tool uses
  it and it is untested. If it is honored, 1000 would make the game send one snapshot a second.
  The same strings suggest the game builds no snapshots while nothing is connected.
- **Where it stands (the user, 2026-11-27).** 5.0 is expected within weeks and is expected to
  make this stream much bigger. The 5.0 test builds add shields, master mode, quantum state and
  destination, a named location, jurisdiction and the tracked contract **[ref]**. Only part of
  that is backed by a layout anyone here has seen: CSR's own copy of a 5.0 test-build layout
  adds shields, hull health, master mode and two action methods, and nothing on location,
  quantum state or contracts **[ref, 2026-11-27]**. Treat the longer list as hearsay until 5.0
  is installed and its program file has been read. The user wants
  the dashboard able to use it. So it is designed in from the start as a second, optional source
  (§5) with its own build stage (§12), and the dashboard must work fully without it.
- **Cautions that still hold.**
  - It is undocumented, and the terms of service have a clause against using "features which are
    not documented" for advantage and one against connections "not expressly approved". Whether
    either reaches a read-only local display is unsettled. No trouble has been reported.
  - It may change or vanish: the publisher switched it off in the two newest 5.0 test builds. So
    every telemetry panel disappears cleanly when the stream is not there, and nothing else
    depends on it.
  - In the 5.0 test builds the same port also accepts game actions. The dashboard never uses
    them: it calls the one read-only stream method and nothing else (§8).
  - Switching it on changes something outside this repo (an environment variable for the
    launcher, or a line in the game's `user.cfg`), so the user is asked first, with both ways
    explained (§15).
  - Python's standard library has no HTTP/2 client. CSR has a small one, with a protobuf decoder,
    under the MIT license.

**Others have built this before, and none of them is this [ref: source audits, 2026-11-27].**
The user asked whether an existing community tool could be used instead, on one condition: open
source and run from source, not a precompiled Windows program. A survey found about 90 projects.
Nine were cloned and read line by line; none was run. Almost all are one person's work, weeks or
months old.

| Tool | License, and how it runs | What it is | Why it is not the dashboard |
| --- | --- | --- | --- |
| QuantumWake (`peans99/QuantumWake`) | Apache-2.0. .NET 10 from source; this PC has only .NET 8. | The closest by function: a Now page, flight plans, shopping lists, checklists, and an interface an assistant can push a plan through. | A plan pushed while the page is open does not show until the page is reloaded. No timers beyond refinery orders it reads off screenshots. No joystick check, no telemetry and no plan for it. Small type. An estimated 150 to 350 MB, with a spike near 1 GB after each patch. It can write into the game folder on request, including this repo's folder, and any program on the PC can ask it to. |
| CSR (`archelium/csr`) | MIT. Python, standard library only. | A career-stats report over all the logs, a crash watcher, and a beta live page built around telemetry. | Not a live plan display. **Its code is the best to reuse:** `sc_livelog.py` and `sc_telemetry.py` (§5, §12). |
| Starglance (`bradqui/starglance`) | MIT. Python with heavy packages, plus Node to build its page. | A cockpit gauge page for a second monitor, telemetry first. | Shows only "waiting" without telemetry. No place for the user's own content. |
| SC Telemetry Local (`cariboudundee/sc-telemetry-local`) | MIT. Go. | Telemetry gauges with custom boards. | Boards bind to game fields only. Needs Go. |
| SC Companion (`Na0f3l/Sc-companion`) | MIT. Node 24. | Telemetry HUD, alerts, a memory watch. | Listens on the whole network by default and does not check who is asking. No place for the user's content. |
| sc-log-tracker (`DefaultHahn/sc-log-tracker`) | MIT. One Python file, standard library. | An event feed and session history, built the way this plan is. | Dropped its Now panel, and quits when its tab closes. Good server hardening to learn from. |
| star-citizen-live (`Neorion/star-citizen-live`) | MIT declared. Node, no packages. | An event feed for an org. | Open on all network interfaces, memory grows without limit. |
| StarStats (`TheCodeSaiyan/StarStats-Platform`) | MPL-2.0. Rust; shipped as an installer. | A stats platform around a hosted account. | Calls its server by default; its main views are on a website. |
| CommandGlass (`robertogeek/CommandGlass`) | **No license.** Node from source. | A live page for a tablet, with a key-sending control panel. | Not open source. Spanish first. Listens on the whole network and can send key presses. The user put it at the bottom of the list. |

So the recommendation stands: build this one. The reasons are the things no existing tool does
together: it shows the user's own plan and the numbers for the job in hand, it runs timers, it
checks this rig's joystick order at launch, it switches views by itself for a screen nobody
touches, it is readable from a seat away, it stays light, and it is ready for telemetry. The user
agreed on 2026-11-27: we build (§15).

What the audits change in how it is built:

- **Reuse code from one project, CSR, under its MIT license** (§5). Take ideas, not code, from
  the rest.
- **Traps the other tools hit**, each to be checked against a real log before relying on it
  **[ref]**:
  - A commodity buy line gives its quantity in hundredths of an SCU; a sell line gives SCU.
  - The game announces a contract again after a relog. Keep one contract per mission id.
  - Quantum targets outnumber arrivals about 1.4 to 1: a target is an intention.
  - A shop's name in a purchase line is a template shared across a chain. The place is the last
    inventory location before it.
  - The channel "left" notice is often missing, so leaving a ship is read from the seat line.
  - Tags get renamed between patches (the stow tag was, in mid-2026) and the trailing team tags
    change. Match on the stable middle of a line.
  - A `PSOCacheGen ...log` file in `logbackups` is a launcher shader run, not a session. One is
    there, dated 2026-11-05 **[seen]**. Skip them.
  - With a community language pack, notice text gains markup (`<EM4>`, `[BP]`, `[N Rep]`). The
    user's logs have none **[seen]**, but strip it anyway.

## 4. Features

### First version

1. **Status strip, always visible.** Local time, session length, game state (not running, menu, in
   game, ended), current location, current ship.
2. **Preflight check at launch.** A large pass or fail for the rig: **are the AB6 and the MTQ
   both in the game's list of connected joysticks?** A missing stick base is the failure that
   has cost the user sessions ([`../CLAUDE.md`](../CLAUDE.md) §1), so it gets the loudest alert
   on the page. Also shows the plan's "before you fly" notes.
   - **The order of the list is not a failure by itself.** The first build of this check
     required the AB6 to be listed first and the MTQ second, and failed anything else. On
     2026-11-27 the log listed the keyboard first and the AB6 third, the check went red, and the
     user, in a ship, reported that both devices worked fine. So: both present in the usual
     order is a pass; both present in another order is a pass with a plain note ("listed in a
     different order than usual; this has worked"); either one missing is the red failure.
   - Why the order did not matter is not settled **[verify]**: probably the game's saved
     profile ties each joystick instance to a device by its product id. The profile the game
     writes when that session ends will show which device it held as instance 1.
3. **Now view.** Objectives in order, the next step, needed against held for each material,
   pending orders and timers, what there is to do at the current location, and the active
   contract with its current objective (contract tracking is in the first version: the user's
   decision, §15).
4. **Travel view.** Destination, the legs of the current run with the finished ones marked, and
   what to do on arrival.
5. **Activity views: Mining, Salvage, Combat and Cargo.** One family of four, shown according to
   what the user is doing (§11). The first plan had Mining only; on 2026-11-27 the user asked
   for "the other stuff like salvaging and combat and cargo hauling etc". The four share one
   skeleton, so the same kind of thing is always in the same place.
   - **Mining.** For the run's target ores: the scan numbers for each cluster size in large
     type, the quality figure to take a rock at and the one to skip, look-alike readings for
     that spot, and where to refine with the bonus.
   - **Salvage.** The plan's goal as needed against held (RMC for repairs, for example), the
     next step, the ship's hold in SCU, where to sell RMC and construction materials and at
     what price, and the salvage contract with its current objective when there is one.
   - **Combat.** Ship combat in space first, and on-foot missions as well (the user: "combat as
     in space combat too not just bounty hunting on foot"). It does not need a contract: a fight
     that simply happens still has the ship, the session tally and the controls.
     - *In the pilot seat:* the contract when there is one (bounty, patrol, defense) with its
       reward and its current objective in large type; the session so far (ships the user
       destroyed, ships lost, times downed); the jurisdiction and whether the user is in an
       armistice zone or monitored space; the controls strip; and the telemetry group when the
       stream is on.
     - *On foot (FPS missions):* the rig is not in use there (the user plays on foot with an Xbox controller,
       [`../CLAUDE.md`](../CLAUDE.md) §1), so the controls strip and the ship group go away and
       the contract, the objective, the downed or injured state and where the ship was left
       remain. The log does not record kills on foot (§3), so there is no tally of them.
   - **Cargo.** A hauling contract as a checklist of pickups and drop-offs with the SCU at each
     stop, the current stop and the next, and the total against the ship's cargo grid. For a
     trade run: what was bought, how much and at what price, where the plan says to sell it and
     the expected return, and the session's earnings.
   - **Mission.** The view for a contract that is none of the four above, and the same block
     inside every other view. The user's words: "FPS", "basically missions, etc". Whatever the
     mission is, it is shown one way: who gave it, its title, its reward, and its objectives as
     a checklist with the current one in large type, then where to go next. Several contracts
     can be active at once, so the others are listed under it. The log does not say which one
     the user is tracking; 5.0's telemetry stream is expected to (§3).
   - **Contract kinds are data, not code,** so that new kinds need no new code. The user wants
     5.0's mission types covered: "include the 5.0 shit like guild missions or whatever". A
     first look **[ref: SCMDB's mission list for the 5.0 test build, fetched 2026-11-27]**: the
     guild missions are a new contractor, the Bounty Hunters Guild, with contract boards, and
     all 328 contracts new in 5.0 use mission types that exist today. So no new kind of view
     looks necessary, only new rows in the table. Second-hand, and from a test build
     **[verify when 5.0 is installed]**. So a table in `reference/`
     maps a contract's generator name and title to a kind and a view, anything it does not know
     lands on the Mission view and is written to `data/unmapped.json`, and after a patch the
     table is extended from that build's mission list (the game's files first; SCMDB is the
     scriptable community source for missions) and from the first logs. The giver is shown as
     the log names it, whether that is a faction or a guild.
   - **Each carries the controls for its mode:** a short strip of the handful of stick and
     throttle controls that matter there, because this rig's bindings change with the operator
     mode ([`../CLAUDE.md`](../CLAUDE.md) §5). It is built from the same tables as the printed
     reference cards, so it cannot drift from them.
   - **What they cannot show (§3).** The log has contracts, objectives, places, ships,
     purchases, sales and deaths. It has nothing on cargo aboard, how much was salvaged,
     shields, hull or targets. So these views lean on the contract, the plan and reference
     figures, and show no gauge for anything that cannot be measured. With the telemetry stream
     on, Combat also shows countermeasures left and which systems are powered (feature 14).
   - More activities (medical runs in the Pisces, crafting at the fabricator) get a view when
     the user asks; until then the Now view covers them.
6. **Refinery view.** Which lines to refine and which to leave out, the method the user prefers,
   and the timers.
7. **Selling view.** The sell list with prices, when the plan has one for the current location.
8. **Alerts.** Red: joystick order wrong, downed or dead. Amber: hangar queue stuck past twice its
   estimate, quantum destination obstructed. Green: refinery order completed, blueprint received.
9. **Event feed.** The last 50 events in plain words with local times.
10. **Timers.** From the plan data, plus quick timers added from the page when the user is at
    their desk. A "work order completed" notice clears the matching refinery timer.
11. **Session summary.** When a session ends, a compact record is written to
    `data/sessions/`: duration, places, ships, notices, purchases, deaths. Claude's "check the
    logs" routine can read that instead of parsing the raw log again.
12. **`timeline` command.** Prints the same compact timeline for any log file. It replaces the
    scratch scripts sessions keep rewriting.
13. **`replay` command.** Feeds a past log through the dashboard at speed, so it can be built,
    tested and shown without the game running.

**Views switch by themselves.** A small table of rules maps the state to a view (§11). A view
picked by hand stays until the context next changes.

### With the telemetry stream (its own stage, §12)

Everything above works from the log alone. When the game's telemetry stream (§3) is on, the
dashboard adds:

14. **Ship state on the status strip.** Hydrogen fuel, speed, the aUEC balance, coupled or
    decoupled, landing gear, which systems are powered, and countermeasures left. Several of
    these are things the rig switches with no light of its own: the AB6 wing power panel and the
    gear lever ([`../CLAUDE.md`](../CLAUDE.md) §4). The decoupled toggle came off the rig on
    2026-11-28 (root `reference/ISSUES.md` item 30) and is the keyboard's stock key now, so that readout shows a
    state the stick no longer changes. VTOL was left off until a build reports it truthfully
    (§3, quirks); the second recording shows this build doing so on the Golem (§3) **[seen
    2026-11-27]**. Whether to show it now is the user's question. T029's design (2026-11-28)
    recommends a VTOL cell only on a ship whose VTOL the stream has shown moving; the other way
    is none, since the MTQ's VTOL switch latches and its position already shows the state.
    Until the user answers, the readings table still withholds `vtol`. Where the readouts go, in
    T029's design (not built): the balance as one more cell of the strip, on foot too, and the
    rest in a band under the strip while in a ship's seat.
15. **Taking the pilot seat.** The log only records leaving it. Read it from the ship block
    appearing in the stream, not from the stream's own seat event, which is unreliable (§3).
    In T029's design (not built) the strip's ship cell and the view rules follow the stream when
    it says "in a seat" or "on foot", and the log when it says nothing; taking the seat makes no
    line in the event feed, which stays the log's record.
16. **Whatever 5.0 adds that the views can use:** a named location, quantum destination and
    state, the tracked contract. To be read from the stream itself once 5.0 is installed, not
    from this list.

These parts are hidden whenever the stream is not connected. Nothing in the log-driven views
waits for them.

### The Claude terminal (its own stage, §12 stage 4b)

The user asked for this on 2026-11-27, after the build had started: the dashboard should not be
a read-only display only. They want to alt-tab to it, in quantum for example, and ask Claude a
question with this project's context, without a second window and without typing anything to
get Claude going.

17. **A terminal panel that runs Claude Code.** A real terminal drawn in the page, connected to a
    Claude Code process that the service starts in the project root. It is the same program the
    user runs today, so everything works as they know it: `@SCBOT.md`, approvals, a log
    check that updates memory and the game plan page.
    - **Dedicated.** The panel runs that one program. It is not a general shell, and nothing the
      page sends can choose a different program or different arguments (§8).
    - **It starts with the session brief already loaded** (the user, 2026-11-27: "that
      particular claude that starts in the dashboard uses our starcitizen.md file"; the user
      renamed that file `SCBOT.md` on 2026-11-28). The service hands
      [`../SCBOT.md`](../SCBOT.md) to Claude Code as an addition to its system
      prompt when it starts it, read fresh from the file each time, so the user types a question
      and nothing before it. Loading the brief this way does not set off the ramp-up the brief
      describes for a session opened with the file alone: that takes minutes and would run every
      time the window opens. One line added in front of the brief says so: this session was
      started by the dashboard, the brief applies to every message, and a ramp-up happens only
      when asked for. That line lives in the config, so the user can change it.
    - **Starts with the dashboard window** (the user's choice, §15): Claude is up and waiting by
      the time the user first looks at it. When Claude exits, the panel offers to start it again
      with one key.
    - **Takes the keyboard only when the user comes to it.** The dashboard still never takes
      focus by itself (§11). When the user switches to the window, the terminal has the keyboard.
    - **Does not cost the views their room for nothing.** Each layout gives the terminal a fixed
      region (§11). The views are designed around it, not hidden behind it.
    - **Nothing it shows is kept.** The dashboard does not log, store or parse what passes
      through the terminal. Scrollback lives in the page and is bounded.

The log-driven views work with the terminal switched off (a setting), and `replay` never starts
one.

### The rig reference (part of stage 3's views)

The user asked for this on 2026-11-27, in the second build session: "for both
portrait/landscape modes, can i get a tab or section that i can select/switch to with the mouse
... that shows the reference cards for the moza rig? you will have to re-arrange the diagram and
labels from the cards as is but ill let u sort that out, like a quick reference section".

18. **A rig reference section: the stick and throttle cards, inside the dashboard.** Every
    button and axis of the MHG grip, the AB6 base and the MTQ throttle with what it does, beside
    the manufacturer's numbered diagrams, as on the printed cards in [`../cards/`](../cards/).
    - **Picked with the mouse, and it stays.** A small switcher on the page has "Live" (the
      dashboard choosing views by itself, as everywhere else in this plan) and "Rig reference".
      The reference is never chosen by a rule, and unlike the other hand picks (§11) a change of
      context does not take it away: it stays until the user clicks back to Live. Alerts still
      show across the top while it is open. This is the one part of the page that is meant to
      be operated, so it may scroll, page and filter where the live views may not.
    - **Rearranged for the screen, not the printed card shrunk.** The cards are US-Letter
      sheets with up to 65 rows in 11-point type. At the page's 18-pixel floor (§11) one device
      does not fit one screen, so the section is split by device (grip, base, throttle panel,
      throttle modules), each with its diagram view beside or above its rows, laid out
      separately for landscape and portrait and for the terminal on or off. A filter by
      operator mode (all, flight, mining, salvage) brings the rows that change with the mode to
      the front ([`../CLAUDE.md`](../CLAUDE.md) §5); it starts on the mode the live views think
      the user is in. The layout is Claude's to settle (the user: "ill let u sort that out");
      show it to them in both orientations before calling it done.
    - **It cannot drift from the cards.** The rows come from the same tables the card generator
      holds ([`../tools/regen_cards.py`](../tools/regen_cards.py)), read the way
      `reference/controls.json` already reads them, with the test that fails when a label
      changes. The diagram views are the generator's own crops of the manufacturer art in
      [`../diagrams/`](../diagrams/), written out in the page's colors by the same run that
      makes the cards.
    - **The page's one set of image files.** Everything else on the page is type and inline
      icons (§9, §11). The diagrams are raster art, so they are files, served from the fixed
      list like the rest and loaded only when the section is first opened, so a session that
      never opens it pays nothing. Measure what the open section adds to the window (§9).
    - What state each binding is in (flown, loaded, trial) is shown the way `controls.json`
      already marks it, so the screen does not claim more than [`../CLAUDE.md`](../CLAUDE.md)
      does.
    - Its Find page is to list the game's actions as well, bound and not bound: item 20.

### The base color (designed 2026-11-28, not built)

The user asked for this on 2026-11-28: "for the moza cockpit LED button settings i have all of
the devices set to use 0,0,255 which is the basic blue LED can we use that as the 'mother' color
for the dashboard? can we make it so we have a singular setting that accepts the RGB 0,0,0 format
just like the moza cockpit for the dashboard color theme 'Base' or whatever? this way if i change
the moza rig to 0,255,0 which i think is the default green, we can change that in the dashboard
too and it reflects that so sort of like a theme type thing."

19. **One base color, from which the page takes its colors.** A single setting, written the way
    MOZA Cockpit writes an LED color, so the side screen matches the lights on the stick and
    throttle beside it. The implementer's brief, with the exact math, the token table, the test
    vectors and the tests, is [`design/theme/THEME.md`](design/theme/THEME.md).
    - **The setting** is `theme.base` in `data/config.json`, default `"0,0,255"`. Also accepted:
      `"rgb(0,0,255)"`, `"#0000FF"` and `[0, 0, 255]`. Anything else takes the default, with a
      note in the log, like any other bad setting ([`CLAUDE.md`](CLAUDE.md), "Settings").
    - **What the base controls:** its hue colors the ground, the panes, the line work, the
      text's faint tint and the accent; its saturation sets how strongly the ground, lines and
      text are tinted. Its brightness is ignored. A base with no color (white, gray, black)
      gives a gray page with the look's own cyan accent.
    - **What it does not control:** how light anything is. Every token keeps a luminance of its
      own, so every contrast ratio is the same for every base (§11). Red, amber and green do not
      move, and neither do their shapes and words.
    - **Near a status color the accent turns pale.** On a green, red, orange or yellow rig the
      accent keeps the rig's hue and loses strength until it is about as far from each status
      color as the status colors are from each other. The status color is always the stronger of
      the two, and it alone carries a shape and a word.
    - **Picked up while the service runs.** A change of the file recolors the open page within a
      second with the game running and within about ten seconds without: no restart, no reload.
      The values are computed in the service, served as a stylesheet for the first paint, and
      sent in the message for a change.
    - **The rig reference follows it:** the diagrams' line work is drawn in the text color
      through a mask of the same image files, and the "changes in this mode" highlight is the
      accent.
    - **A second step, if the user says yes (§15):** the same setting as a field on the desk
      panel, writing the same key.
    - Mocked up on the page's own screens under five bases, in the git-ignored
      `data/design/theme/`. **[seen 2026-11-28 by the designer; not yet by the user, and not on
      the side monitor beside the rig]**

### The rig reference: the game's actions, bound and not bound (designed 2026-11-28, not built)

The user asked for this on 2026-11-28, at about 10:40 AM, looking at the rig reference's Find
page: "it would be better i think if it also showed logically and clearly which bindings we do
have bound and which ones exist that we have not bound (like ESP and Decoupled, etc) and if we
can make it pull the available bindings from existing game files so its always updated with the
latest patch in the game, thats better than relying on third party websites databases or APIs".

20. **The game's own actions in the rig reference, each marked bound or not bound.** The
    implementer's brief, with the file's schema, the start-up step, the page's measurements, the
    tests and the three build stages, is [`design/actions/ACTIONS.md`](design/actions/ACTIONS.md).
    - **Read from the installed game's files, and from nothing else.** One builder,
      `python tools/gamedata.py actions`, reads the game's `defaultProfile.xml` and `global.ini`
      out of `Data.p4k`, joins them with `MOZA.xml` and `rig.json`, and writes the list to
      `data/rig/actions.json` (git-ignored; there is no tracked copy).
    - **The service keeps it current by itself, as one step of its start-up** (the user's
      decision, §15). At start it compares the size and time of six files (the game's build
      file, `Data.p4k` itself, the profile, the rig data, the builder, the list) with a small record of the last
      check. Unchanged: the list is kept, and that is all a normal start costs. Anything
      changed: it runs the builder as a child process, after the server is up and the log has
      been read once, with a 30 second limit, so it cannot delay either. Nothing watches for
      changes while the service runs.
    - **What a rebuild costs.** Reading the two game files took 0.31 s; the process peaks at
      58 MB when the archive's 454 MB directory is read in pieces, and at 524 MB with today's
      loader, which is why the loader changes **[seen 2026-11-28, this PC, warm file cache; a
      cold cache and a game loading at the same moment were not measured, and the stage
      measures them]**. The service itself stays on the standard library; the child needs a zstd
      decoder, which is the `zstandard` package on this PC's Python 3.12 and is built in from
      3.14.
    - **A failure keeps the last good list.** The child writes through a temporary file, and the
      page says what failed in a fixed sentence (no game files, no zstd decoder, a time-out).
    - **At start only has one consequence.** A patch installed while the PC stays on is picked
      up when the service next starts, at the next logon. Until then the page shows that the
      running game is a newer build than the list.
    - **Everything the game names is in the list** (the user's decision, §15): 753 named actions
      in 39 groups, 769 rows with the unnamed ones that touch the stick **[game and `MOZA.xml`,
      2026-11-28, 11:19 AM]**. Grouped as the game's Keybindings menu groups them ("Flight -
      Movement", "Vehicles - Weapons"); the names come from the game's file **[game]**.
    - **Three parts, so it stays usable at that size.** In a ship: 431 actions in 21 groups, of
      which 119 were bound, 310 not bound, 1 cleared and one left on the game's own joystick
      default (corrected by the review of 2026-11-28: two of the three "cleared" have no game
      default, so they count as not bound; ACTIONS.md §3). Other seats and cameras: 58. On the gamepad, not the rig (on foot, E.V.A., ground
      vehicles, menus): 280 in 15 groups, folded away at first and marked as played on the
      gamepad, where the rig binds nothing by design ([`../CLAUDE.md`](../CLAUDE.md) §1). It is
      a view of the whole game, not a plan to bind them.
    - **Inside Find, not a ninth tab** (the user's decision, §15). Find gets a switch, Controls
      (the 96) and Actions. One search box covers both lists: typing "esp" on Controls finds no
      control and shows the game's four matching actions.
    - **A row reads like a control's row turned around:** the action's name, then the control's
      number in the badge, or a dash in a dashed outline when nothing is bound. A rail of the
      game's groups shows "bound / all" for each ship group.
    - **From an action to a control.** An opened ship action that is not bound shows the
      controls with nothing bound and the controls that are idle in the operator modes its group
      is live in, taken from `rig.json`. A click on one opens it on its diagram. For a gamepad
      group no room is looked for, and the page says so.
    - **It does not claim more than the tables know.** Where `rig.json` has an unknown cell the
      control is listed as "not known", never as free; where it has no entry for an actionmap the
      page says so and lists only the controls with nothing bound. For an always-live group such
      as Flight - Movement the truthful answer on 2026-11-28 is that no bound button is idle in
      every mode, and the page says that. A binding in `MOZA.xml` that names an action the build
      no longer has is shown in red.
    - Mocked up on the real data of that morning, 23 screens in both orientations with the
      terminal on and off, in the git-ignored `data/design/actions/`. **[seen 2026-11-28 by the
      designer, 13 of the 92 captures; the user saw the first round: "those images look ok"; no
      real pointer, not on the side monitor; the start-up states (reading, not checked, could
      not be read) are designed and not mocked up]**

### Later, each only if the user asks

- Switching views from the keyboard while the game has focus, through a system-wide hotkey
  registered by the service. The hotkey is taken away from every other program, so choose
  combinations the game does not use (check the keyboard column of the action catalog) and ask
  the user first.
- A device watch that flags a stick or throttle dropping off USB.
- Switching views from the stick base's two unbound levers. The page cannot read them: the browser
  exposes at most 32 buttons per device and these are numbered 57 to 62 **[ref: Chromium source,
  §14]**. The service would have to read the stick itself through DirectInput.
- More on contracts than the first version shows: a history, pay and standing per contract, and
  the contract's internal name from the marker line (§3).

## 5. Shape

```
dashboard/
  PLAN.md  README.md  CLAUDE.md
  scdash.py            command-line entry point, run from the project root
  scdash/              the program: Python standard library only
    config.py          paths and defaults
    tail.py            log follower
    events.py          log line -> event
    telemetry.py       the game's telemetry stream -> readings (optional second source, §3)
    state.py           events -> state (a pure function)
    server.py          local web server and event stream
    service.py         main loop, single instance, lifecycle
    terminal.py        the Claude terminal: one pseudo-console, one fixed program (§4, stage 4b)
    winutil.py         the Windows-only calls, each with a harmless fallback elsewhere
  web/                 index.html, app.js, style.css: no outside resources
    vendor/xterm/      the one outside library, a pinned release of xterm.js (§5, stage 4b)
  reference/           generic game data, committed (§10)
  tests/               unit tests and sanitized log samples
  data/                git-ignored: the user's plan data, config, state, session records, logs
```

Data flows one way: `Game.log` -> follower -> events -> state -> page. The state is always a pure
function of the log read so far plus the plan data. That one property gives most of the
idempotence in §7.

**Two sources, one board.** The telemetry stream, when it is on, is a second producer beside
the state: stream -> reader -> readings -> `board.build`, which gets the readings next to the
state (T029's design, 2026-11-28, not built). They never enter `State`, so they can never move
what belongs to the log: the session's last-event time, the event count, and the end time
written for a crashed session. A slot inside the state, as this plan first said, would not
hold: the log reader replaces its `State` whenever a new session starts in the same file
(`LogReader.reset`), `to_dict()` is what `state.json` and the summaries are made from, and
`_forget` rewrites every container the state holds **[seen in the code, 2026-11-28]**. The views
never ask where a value came from. Telemetry values are live readings, not history, so they are shown while the
stream is connected and dropped when it is not; they are never written into the session records
as if the log had said them. The reader decodes about one snapshot a second and lets the rest go
by, since the stream sends 15 or more.

**Where each part starts from [ref: source audit of five log readers, 2026-11-27].** No existing
reader is a base to adopt whole, so the shape above stands. These parts need not be written from
nothing. Line numbers are for CSR at commit `ba6dad0`.

| Part | Start from | Change on the way in |
| --- | --- | --- |
| `tail.py` | §8 as written. sc-log-tracker's tailer shows the same design working (head bytes compared on every poll, bounded reads, the partial last line kept). Idea only. | - |
| Joining a notice's lines | CSR `sc_livelog.py`, lines 42-48 and 173-182 | Require the time prefix on each continuation piece. End only on the closing `" [<id>] to queue`. Never swallow a line that has its own level part, whatever its shape. |
| `events.py` | Written here as small typed records, one per marker in §3. SC Game-log Parser shows the pattern (idea only). Its notice-cleaning helper and several of its line patterns are CSR's (`sc_livelog.py` lines 16-119), credited like the rest: this plan first named only the two ranges above and `LogState`, and was widened on 2026-11-27 when review found those pieces in use. | One cheap test before any pattern: take the tag that follows the fixed-width time prefix and look it up in a table. |
| `state.py` | CSR's `LogState`, `sc_livelog.py` lines 128-434: contracts by mission id, objectives by objective id, quantum target, place history, size caps. | Feed it events, not lines. Remove its fall-back to the wall clock for untimed lines, which breaks §7. Keep one contract per mission id. Add what it lacks: session, ship, hangar queue, refinery, trade, the preflight check. |
| `telemetry.py` | CSR `sc_telemetry.py`, lines 1-450 | §12, stage 6. |
| `server.py` | Written here. sc-log-tracker's checks are the model (idea only): `Host` on every request, a custom header on writes, no address reuse on Windows, and noticing a closed page by peeking at its socket. | - |

Code copied from CSR keeps its copyright line and the MIT permission text, in a
`THIRD_PARTY_NOTICES` file in `dashboard/`. Thirteen of sc-log-tracker's patterns are identical to
older ones in CSR, so anything of that kind is credited to CSR. Nothing is copied from a project
with no license.

**Standard library only**, so there is nothing to install and nothing extra in memory. The repo's
tools must stay usable on a Mac ([`../tools/CLAUDE.md`](../tools/CLAUDE.md)), so keep every
Windows-only call in `winutil.py`: the parser, `timeline` and the tests then run anywhere.

**The one outside library: xterm.js, for the Claude terminal.** Drawing a terminal that Claude
Code's interface works in means handling cursor movement, colors, the alternate screen, pasted
text and a long list of control sequences. Writing that by hand would be the riskiest code in the
project, so the page uses xterm.js (MIT), the terminal that VS Code itself is built on. The user
chose how it comes in (§15): the file its authors publish for one pinned version, copied into
`web/vendor/xterm/` with its license, and its SHA-256 recorded in `THIRD_PARTY_NOTICES`, with a
test that the file still matches. It is served from the repo like the rest of the page; nothing
is fetched at run time. The same goes for its small fit add-on (same project, same license),
which sizes the terminal to its panel. The Python side stays standard library only: the
pseudo-console is reached through `ctypes` (`CreatePseudoConsole`, in Windows since 2018), in
`winutil.py` with the other Windows calls. Elsewhere the standard `pty` module does the same
job, so the panel can work on a Mac too, but that is not a goal.

**The event stream on `http.server` [ref, §14].** Keep the server's default HTTP/1.0 responses:
HTTP/1.1 would need an exact length on every response. Each connected page holds one thread. A
closed page is only noticed when a write fails, so send a keepalive every 15 seconds and catch
the connection errors. It is an event the page hears (`event: keepalive`, since 2026-11-28),
not a comment line, so that the page can tell a service that has gone silent from a quiet one.
Send a `retry:` value so the page reconnects quickly, and cap the number of connected pages:
the browser allows six connections to one address.

## 6. The service

"Service" here means a per-user background process, not a Windows service in the Service Control
Manager sense. A real Windows service is the wrong tool **[ref: Microsoft's service
documentation, §14]**: creating one needs administrator rights, it runs in a separate session
that cannot show a window on the user's desktop, and under the system account it does not see the
user's own settings. The project also asks the user before anything that needs admin rights.

- **Process:** `pythonw.exe dashboard\scdash.py run --background`. No console window. Under
  `pythonw` the standard output streams can be missing, so everything is logged to a file.
  `pythonw.exe` is at `%LOCALAPPDATA%\Programs\Python\Python312\` on this PC, and the `pyw.exe`
  launcher is installed too **[seen 2026-11-27]**. The task names the interpreter by its full
  path, which stops working when Python moves to a new folder on an upgrade: `install` records
  the path it used, and `status` says so when that path is gone.
- **Starts by itself:** a Task Scheduler task registered from an XML file **[ref, §14]**:
  - The logon trigger names the user's own account. That is the only form a non-admin may
    register. `schtasks /Create /SC ONLOGON` means "any user" and is refused with "Access is
    denied".
  - `InteractiveToken`, so it runs inside the user's desktop session and can open a window.
  - `ExecutionTimeLimit` `PT0S`. Without it Windows stops the task after 72 hours.
  - `DisallowStartIfOnBatteries` and `StopIfGoingOnBatteries` both false. Both default to true.
  - `MultipleInstancesPolicy` `IgnoreNew`, and a `WorkingDirectory` set to the project root. The
    default working directory is System32.
  - A five-minute repetition on the trigger. With `IgnoreNew` it does nothing while the service
    is alive, and relaunches it within five minutes if it has died.
  - If registration is still refused without elevation, fall back to a shortcut in the user's
    Startup folder and say so. Never elevate.
- **Stays up by itself:** do not count on the task's `RestartOnFailure`. Field reports say it
  does not fire after a crash or a kill. The main loop catches its own errors, logs them and
  carries on, and the repeating trigger is the backstop.
- **One way in, and a stop that stays stopped.** The repeating trigger has two side effects to
  design around (found in review, 2026-11-27):
  - The scheduler only knows about an instance it started itself. A copy started any other way
    would make it launch a second one every five minutes, each finding the lock and exiting. So
    when the task is installed, `start` goes through it (`schtasks /Run`).
  - A deliberate `stop` would be undone within five minutes. So `stop` also writes a marker file
    in `data/`, a background start that finds the marker exits at once, and `start` removes it.
- **Idles cheaply:** with no game running it does nothing but look for the game process every 10
  seconds. Read the process list with the Toolhelp snapshot calls (`CreateToolhelp32Snapshot`,
  `Process32NextW`) through `ctypes`: they return the names without opening any process. Do not
  run `tasklist`, PowerShell or a WMI query for this: starting a program every 10 seconds costs
  far more than the whole budget in §9.
- **Priority is inherited by the child, not by the browser's whole tree.** A program started by
  a below-normal process starts below normal too **[seen 2026-11-27 with a Python parent and
  child]**. The browser's own process does, but its helpers do not all follow: headless Edge
  started with `launch()`'s flags ran its own process below normal, and of its 15 processes 5
  were below normal, 6 normal, 1 above normal and 3 idle **[seen 2026-11-28, stage 4's review;
  Edge started at normal priority also had 6 normal and 1 above normal]**. Chromium seems to set
  its helpers' priority itself **[verify]**. So part of the window's work runs at normal
  priority beside the game; keep that in mind when measuring.
- **Follows the game:** when the game starts it begins reading the log, and can open the
  dashboard window on the side monitor. When the game has been closed for a few minutes it can
  close the window it opened, to give the memory back. Both are settings (§15).
- **Single instance:** a named mutex is the lock. Binding the port is not enough: Python's
  `http.server` sets `SO_REUSEADDR`, and on Windows that lets a second process bind the same port
  **[seen: local test, 2026-11-26]**. So the listening socket also sets
  `allow_reuse_address = False` and `SO_EXCLUSIVEADDRUSE`, which the same test showed refuses a
  second bind. One gap remains, found while building and confirmed in review **[seen
  2026-11-27]**: when some other program already listens on the port on *all* addresses
  (0.0.0.0), our exclusive bind to 127.0.0.1 still succeeds and takes the local traffic. So
  before binding, `run` first checks whether anything answers on the port, and reports a
  foreign program instead of starting beside it. A probe uses a short connect timeout, because
  a refused connection takes 2 seconds to fail on this PC (4 to the name `localhost`). The scheduler's `IgnoreNew` only stops copies the scheduler itself starts, so the
  mutex has to cover a manual `start` as well. `data/run.json` records the process id, port,
  start time and a random token. A health endpoint returns the program's name, process id and
  start time, which the commands compare with `run.json`, so a foreign program on the port is
  never mistaken for the service. It does not return the token (§8). And when nobody holds the
  mutex, nothing on the port is taken for the service, whatever it answers: a program that
  copied the health answer was once reported as a running instance, and `stop` sent it the old
  token **[seen in review, 2026-11-27; fixed]**.

| Command | What it does | When repeated |
| --- | --- | --- |
| `run` | Runs in the foreground until Ctrl+C. For development. | Refuses if an instance is healthy. |
| `start` | Starts the background process and waits until it answers. | Already running: says so, exits 0. |
| `stop` | Asks the instance to shut down, using the token. | Not running: says so, exits 0. |
| `status` | State, uptime, port, game seen or not, memory in use, last event. `--json` for scripts. | Read-only. |
| `open` | Opens the dashboard window on the side monitor. | A page is already connected: does nothing. |
| `install` | Registers the logon task. | Replaces the same single task. |
| `uninstall` | Removes it. | Nothing to remove: exits 0. |
| `timeline [log]` | Prints the compact timeline of a log. | Read-only. |
| `replay <log>` | Serves the dashboard from a past log on a separate port, with its own data folder. | Never touches the live instance. |

Registering the logon task changes how Windows starts. The user asked for a service, so it is part
of this build, but tell them before running `install` and show them `uninstall`.

`install` runs `schtasks /Create /TN <name> /XML <file> /F`, which creates the task or overwrites
it. `schtasks /Delete /TN <name> /F` exits 1 when there is no task **[seen: local test by the
research agent]**, so `uninstall` treats that as success. After installing, read the task back
with `schtasks /Query /TN <name> /XML` and compare it with what was intended.

## 7. Idempotence

- **Commands:** the table above. Starting twice gives one instance; stopping twice is not an
  error.
- **State from the log:** each event is identified by the session and the byte offset of its
  line. Reading a log in one pass, in pieces of any size, or again after a restart gives the same
  state. Nothing is counted twice.
- **Restart mid-session:** the service reads the current log from the top and arrives at the same
  state as if it had watched live.
- **What the state depends on besides the log.** Three things: the plan data, what the user set
  on the page (quick timers, a view picked by hand), and the clock (countdowns, a queue that has
  waited too long). So the precise promise is: the same log, plan, user settings and clock give
  the same state. To keep it, everything derived from an event uses the event's own time, never
  the time it was read. Two things go wrong otherwise when a restart rereads the log:
  - An alert for something that happened two hours ago pops up again. Alerts expire by event
    time.
  - An old "work order completed" notice clears a newer timer at the same station. A notice
    clears a timer only when the timer's `ready_at` is at or before the notice's time, give or
    take a few minutes. The notice names the station and nothing else ("... Completed at MIC-L2
    Long Forest Station"), so with two orders at one station it clears the earliest that fits.
- **The one thing that cannot be rebuilt** is what the user entered on the page. Quick timers
  live only in `data/state.json`, so that file is their record, not a cache.
- **Files it writes:** written to a temporary file and then renamed into place, so a crash never
  leaves half a file. Only `data/` is ever written.
- **Plan data:** Claude rewrites `data/plan.json` whole each time. The dashboard never edits it.
- **Install:** `install` after `install` leaves one task, and `uninstall` puts things back as
  they were.

## 8. Safety

**The game.**

- Read-only toward the game, always. None of the game's own files is ever written, moved or
  locked. This repo sits inside `LIVE\user\`, so the dashboard's own files are the one thing
  written under `LIVE\`; §10 (*Where its own files live*) keeps those few and small.
- It stays outside the game process: no memory reading, no injection, no overlay in the game
  window, no input sent to the game. It never opens a handle to `StarCitizen.exe`; it only looks
  for the name in the process list.
- Where that stands with the publisher **[ref, §14]**: the game runs with Easy Anti-Cheat, and the
  publisher's notices about it are aimed at programs that change or interfere with game files.
  The terms of service ban macro and cheat utilities and harvesting other players' information.
  Nothing was found that mentions reading the log, in either direction, and no report of trouble
  from a tool that only reads it. That is an absence of objection, not an approval, so stay
  strictly read-only.
- **Telemetry, when it is on (§3).** The reader connects only to `127.0.0.1` on the game's
  telemetry port and calls only the read-only stream method. It never calls a method that makes
  the game do something, whatever a later build offers. It caps the size of what it will accept
  and treats every byte as untrusted. It does not switch the stream on: that is a step the user
  takes.
  - **The one method is enforced in the running code, not only promised.** The request the
    client sends is built once from a single constant, and the one function that writes to the
    socket refuses any other request. A test scans the whole of `dashboard/` for a second path,
    and others try to slip one through. Review found three ways past an earlier, weaker test.
  - **Everything is capped at the scale of a real snapshot** (about 700 bytes): message size,
    bytes and snapshots per second, fields walked, events kept. A server that floods any of
    these is dropped and retried later. Review showed that without those caps a hostile or
    broken stream could hold a core at 100% or grow the service by hundreds of megabytes.
  - **The program file is read with the same full sharing as the log** (§8, *The log must never
    be held open*), and only while the game is running or once the file has sat unchanged for
    60 seconds, so reading the stream's layout cannot get in the way of the launcher patching
    the game. The timing rule is the real protection, because sharing does not cover every case
    **[seen 2026-11-27, tested on a scratch file by two agents]**: while a handle opened with
    read, write and delete sharing is held, another program can delete the file, rename it away,
    overwrite it in place, or swap it with `ReplaceFileW`, but renaming a different file over it
    (`MoveFileEx`, Python's `os.replace`) fails with "access denied". A plain open blocks all of
    those. The read takes about 0.13 seconds. The same holds for the log, where it does not
    bite: the game empties `Game.log` in place, and each poll holds it for about 0.3 ms.
  - A server that stays just under every cap can hold the reader at about 1% of one core for as
    long as it likes: the budget's ceiling, measured in review.
- Other players' names appear in the log. Show them at most in the live feed, and never write
  them to the session records.
- **The log must never be held open.** At each launch the game copies the old `Game.log` into
  `logbackups\` and starts `Game.log` again **[seen 2026-11-26: each backup's creation time is the
  next launch's start, and it has its own file id]**. It empties `Game.log` in place; it does not
  delete and recreate it **[seen 2026-11-27: the file id was still `0x...2800000001d25f` after the
  6:23 PM launch on 2026-11-26, the same id noted before that launch, and the file's creation
  time is still 2026-02-02, the date of the oldest backup; and again across a launch at 5:41 AM
  on 2026-11-27, watched from this side: same id, new first line, and the old session's backup
  created eight seconds after the launch]**. So in this build there is no delete for a reader to
  block. Keep the careful form anyway, in case a patch changes that: open the file
  through `CreateFileW` with read, write and delete sharing, read the new bytes, and close it
  again on every poll. Other tools reopen the file on every read too, and no report of one
  blocking the game turned up **[ref]**. Then prove it: run the follower across a real game
  launch and confirm the backup appears and the new log starts.
  - **Proved [seen 2026-11-27, 12:57 PM].** The stage 1 follower polled `Game.log` once a second
    across a real launch. At 12:57:28 the game emptied the log in place (same file id before and
    after, 117,663 bytes down to 4,457), the old session's backup appeared in `logbackups` in the
    same second at the full 117,663 bytes, and the follower saw the new first line and began the
    new session at offset 0. Over 328 polls, up to the user standing in the game world: no
    error, no unreadable line, and the slowest poll took 2.6 ms.
  - **Proved again with the stage 2 service itself [seen 2026-11-27, 6:13 PM].** The service
    had followed the 5:20 PM session to its quit at offset 744,397 and was still running when
    the user launched the game again. Its own log has the whole sequence: the game process
    appeared at 6:13:04 with the log still the old session's (file id `0x...8f82`, 744,397
    bytes); at 6:13:09 "the session ... ends in the same file, read to offset 744397" and "a
    new session starts in the log at offset 0" with the new first line, the file now 9,185
    bytes under the **same file id and creation time**; and the newest backup,
    `Game Build(13220821) 27 Nov 26 (17 20 01).log`, was created in the launch's own second at
    exactly 744,397 bytes, which the service recognized as the session that had ended in
    place. Both sessions got their summaries, with no error. Earlier the same evening it had
    followed the first launch on the fresh install, where there was no `Game.log` at all until
    the game made one.
- **Where the size comes from matters.** With the game running, `os.stat` gave the same size as
  an open handle in 20 samples out of 20, while the size in a directory listing (`os.scandir`)
  was behind in 4 of the 20, by up to 4 KB **[seen 2026-11-27, Python 3.12, game running]**. So
  `os.stat` or the open handle are both sound, and a directory listing is not. Opening the log
  with full sharing, reading its size and 400 bytes, and closing it took 0.3 ms. The simplest
  sound poll is: open, seek to the saved offset, read to the end, close.
- A session is identified by the first line of the log (`BackupNameAttachment=...`). Compare that
  line on **every** poll, and start a new session from offset 0 when it has changed or the file
  is shorter than the saved offset. The size test alone is not enough: a new log passes 18 KB
  within 10 seconds of a launch and 160 KB within 30, and the shortest November log is 32 KB, so
  after any pause the new log can already be longer than the old offset **[seen 2026-11-27]**.

**The PC.**

- No administrator rights, at install or at run time.
- The server binds to `127.0.0.1` only, so nothing else on the network can reach it.
- It makes no outbound connections, and the page loads nothing from the internet: system fonts,
  no CDN. That covers the service and the page. The browser that shows the page is another
  matter: a new browser profile contacts its maker by itself (updates, safety checks) unless told
  not to. So the switches in §11 that turn that off are required, and what still goes out is
  checked once with the window open **[verify]**.
- It serves a fixed list of its own files. No path from a request is ever used to open a file.
- **Every** request, reads included, must carry a `Host` header of `127.0.0.1:<port>` or
  `localhost:<port>`; anything else is refused. Without that check on reads, a web page that
  points its own domain name at 127.0.0.1 could read the state and the event stream, which hold
  the user's handle and location. It is checked as soon as the request's head is in, before
  the request takes one of the server's 16 worker slots.
- **A connection takes a worker only with a complete head.** One thread reads every new
  connection's head: the first byte within 1 s, all of it within 5 s, at most 16 KB and 40
  header lines, refused the moment it goes over; at most 64 wait, the oldest dropped. Review
  **[seen 2026-11-27]**: before this, a foreign page's preconnect hints held all 16 slots (the
  real page failed 13 of 16 requests), and two local clients sending 6.5 MB heads cost 8.2 s of
  CPU in 10 s and 10 MB that stayed. After: 16 of 16 under the same flood, 1.3 s of CPU for
  sixteen such clients, memory flat. One limit stays: a local flood of about 290 connections a
  second can push out a client that waits 200 ms before sending its head; clients that send at
  once, as browsers and the command line do, always got through.
- **Nothing is written through a link.** No write, sweep or prune goes through a junction or
  symbolic link below `data/` (each part of the path is checked with `lstat`); it is skipped
  and logged once. A junction planted as `data/sessions` had made the service write and sweep
  outside it **[seen in review, 2026-11-27]**.
- **What it prints and logs is data.** `status` cleans every text from the log the way
  `timeline` does, and the shutdown reason is logged through `repr()`, 80 characters at most.
- **An instance nothing can talk to does not stay up.** If `run.json` cannot be written within
  20 s the service exits (code 3), and if the web server's own thread ends it exits (code 4).
  Either way the next start, or the scheduled relaunch, brings up one that works. A failed
  save of the state or of a summary is only retried.
- Requests that change anything (timers, forced view, shutdown) also need the token in a custom
  header and a JSON body. The page finds the token in the HTML the service serves to it; no
  endpoint hands it out. Together with the `Host` check, this stops another web page in the
  user's browser from reading or driving the dashboard.
- Bounded everything: line length, feed length, session records kept, its own log size, request
  heads (16 KB, 40 lines), connections waiting for a head (64), requests served at once (16).
- It runs at below-normal priority, so it yields to the game.
- It only ever closes a browser window it opened itself, identified by process id and start time.

**The Claude terminal (§4).** This is the one part of the dashboard that is not read-only, so it
is fenced on every side.

- **One fixed program.** The service starts Claude Code's own executable with the project root
  as its working directory. It finds the program the way a terminal would, by looking up
  `claude` on the user's PATH once at start (`shutil.which`), and writes the full path it found
  to its log; a path in the local config overrides that. The program and its arguments
  come from the config file and nowhere else: no request carries a command, a path, an argument
  or an environment variable. A test proves that nothing sent to the server can change what is
  started. The session brief it is given (§4) is the file the config names, inside the repo, read
  by the service itself.
- **It is Claude Code that acts, under its own rules.** What the terminal can do to the PC is
  what Claude Code can do in any terminal, with the user's own permission settings and approval
  prompts. The dashboard adds no permissions and skips none: it never starts Claude with a flag
  that turns approvals off.
- **Only the dashboard's own page can reach it.** The terminal's endpoints need the token, the
  `Host` check and a matching `Origin`, like every changing request. Keystrokes are a changing
  request. If the token were known to another page it could type into Claude, which is why no
  endpoint hands the token out and why the server answers 127.0.0.1 only.
- **What the token does and does not stop [seen in review, 2026-11-27].** It stops web pages:
  a foreign page in the user's browser, tried every way the reviewer could think of, never got a
  request past the guard and never saw the token. It does not stop a program running on this
  PC. A plain local client fetched `GET /`, read the token out of the page and shut the service
  down, and the `Sec-Fetch-Site` header the private stream requires is one a local program can
  simply send. The data folder is no barrier either: it inherits the game folder's
  permissions, under which every account on the PC can write it, `config.json` and the code
  included.
  - On a PC with one account, a program already running as the user can do everything the
    terminal could without going near the dashboard, so this adds little there. What it does
    add is reach for things that have a loopback socket but not the user's rights: a sandboxed
    or low-integrity program, WSL 2 in mirrored networking mode, a container with host
    networking.
  - **To decide with the user before 4b is built,** in rising order of effort: (a) keep `GET /`
    free of the token and give it only to the window the service opens itself (in the address's
    fragment on the command line, or a one-time code exchanged for an `HttpOnly`,
    `SameSite=Strict` cookie); (b) accept the terminal's connections only from the browser
    process the service started (`GetExtendedTcpTable` names the owning process without opening
    it); (c) move `run.json` and `config.json` to `%LOCALAPPDATA%`, or give `data/` a
    user-only permission list. **The options are now worked out** in
    `.claude/scbot/notes/T020/RECOMMENDATION.md` (an Architect's reasoning, 2026-11-28; not yet
    put to the user). It recommends (a) alone: the terminal answers only to the dashboard's own
    window. In its form the page's token stays as it is and the terminal gets a key of its own
    (a one-time code in the address's fragment, traded for an `HttpOnly`, `SameSite=Strict`
    cookie), so a plain tab keeps every view and only its terminal region is closed. The case
    it names as realistic is a browser extension allowed on all sites in the everyday browser,
    which could load the page and type into Claude **[verify: reasoning, not tried]**; Claude
    Code's `!` shell mode runs a typed line as a command without Claude's approval **[ref:
    Claude Code's documentation, read 2026-11-28]**.
- **Still nothing toward the game.** The terminal sends no input to the game and reads nothing
  from it. Claude reads the log files the way it always has.
- **No leftovers.** When the window closes, the service stops, or the user ends the panel, the
  Claude process and everything it started are ended (a Windows job object does this even if the
  service is killed). Closing the pseudo-console is not enough by itself **[verify]**.
- **Nothing kept.** No terminal output or input is written to the service log, the state file or
  the session records.
- **Off switch.** `terminal.enabled` in the config. With it off, the endpoints do not exist.
- **Claude Code itself** is installed as a program of its own: `claude.exe` 2.1.332, on the
  user's PATH as a link under `%LOCALAPPDATA%\Microsoft\WinGet\Links\`, and
  `shutil.which("claude")` finds it **[seen 2026-11-28]**. Before the Windows reinstall of
  2026-11-27 the only copy was inside the VS Code extension, in a folder whose name changes with
  each update **[seen 2026-11-27]**. If it is missing, the panel says so and nothing else is
  tried.
  - **If it is ever missing, install it the way the user's system-refresh kit does,** so a
    rebuilt PC matches this one: `winget install --id Anthropic.ClaudeCode -e --source winget
    --scope user`, after checking that `claude --version` does not already work. (The kit is the
    user's own, outside this repo.)
  - What is known about the two ways to install it **[ref: the session that built the kit, from
    Anthropic's set-up documentation, 2026-11-27]**: the winget package is one portable
    `claude.exe` with a link on the user's PATH (the place of the link is now seen, above), and
    it does not update itself (`winget upgrade Anthropic.ClaudeCode`).
    Anthropic's own installer script puts it in `%USERPROFILE%\.local\bin`, does not add that
    folder to PATH, and updates itself. The two places differ, which is why the dashboard looks
    on PATH and not at a fixed path.

**Privacy.** The repo is public.

- The user's handle appears in log lines (channel names, hangar names). It stays in memory and in
  `data/`, and never goes into a tracked file.
- `dashboard/data/` is git-ignored.
- A log line carries more than the handle (§3, *Reading the lines*): the Windows user name, the
  PC's name, the account id, the character and player ids, session ids and server addresses.
  Test samples have every one of these replaced with invented values, not just the handle.
- Before each commit, search the staged changes for the real handle, Windows user name, PC name,
  account id and player id. A test can do this too, reading them from the local config and the
  current log, and skipping when there is none.
- `data/plan.json` holds the user's progress and is never committed. `plan.example.json` shows
  the schema with invented content.

## 9. Performance

Budgets to measure against, not promises. Record the measured figures in `dashboard/CLAUDE.md`.

| What | Budget | Measured 2026-11-27 with a stand-in, game not running **[seen]** |
| --- | --- | --- |
| Service memory | 30 MB or less | 12 MB private, 22 MB working set: Python with a web server, one event stream, `json`, `re`, `ctypes` |
| Service CPU, game running | 0.2% of one core or less, averaged over 10 minutes | No measurable CPU over 10 seconds while pushing one update a second to one page. Log reading not included. |
| Service CPU, no game | effectively zero: one process check every 10 seconds | not measured |
| Reading a whole 5 MB log at startup | 1 second or less | About 0.04 seconds (120 MB a second). The 376 MB log took about 3 seconds. |
| Dashboard window, whole browser process tree | 250 MB or less of *private working set*, the figure Task Manager shows as memory | Edge app window with its own profile, 1100x700: 11 processes, **108 MB** private working set, 292 MB committed, 0.6% of one core for an update a second. The summed working sets read 552 MB, because shared pages are counted in every process: don't use that figure. |
| For comparison, a native window | none set | The same content drawn by Python's own `tkinter`: one process, **12 MB** private working set, 15 MB committed (§15) |
| Telemetry reader, when the stream is on | 1% of one core or less, and no more than 5 MB added to the service | Measured with a played stream (6b-B, 2026-11-29): a new speed in every message adds 0.41 to 0.48% of one core and 0.3 MB at most to the service with the setting off; the real game's stream is not measured yet. One other tool's author reports about 59 MB and 1% of a core for a whole Node service doing this **[ref: SC Companion's README]**. |
| The Claude terminal: what it adds to the service and the window | 5 MB or less in the service; 40 MB or less in the window, with scrollback capped | not built |
| The Claude Code process the terminal runs | None set: it is the user's choice to have it, and it is not the dashboard's own memory. Measure it and write it down. | About **200 MB** private working set each for the two Claude Code processes of a busy VS Code session (194 and 234 MB) **[seen 2026-11-27]**. A fresh one is not measured. |

The stand-in scripts were scratch files and are not in the repo. The figures need taking again on
the real program, with the game running and the window on the side monitor.

**The real service, measured 2026-11-27 (stage 2; by the builder and again by the reviewer; no
game process, a headless page connected):**

| What | Measured | Budget |
| --- | --- | --- |
| Memory, idle | 21 to 23 MB private working set | 30 MB |
| CPU, idle, one page connected | 0.08 to 0.09% of one core, most of it the look at the process list every 10 seconds | "effectively zero" was optimistic |
| CPU, a real log fed at the pace it was written | 0.115% of one core | 0.2% |
| CPU, a replay at 13 to 28 times speed | about 0.5% of one core | none set |
| 100 MB of junk lines appended to the followed log | read in 0.8 s; memory 21.3 to 24.3 MB once, then flat | no growth |
| 300 idle connections at once | threads 3 to 19 and back to 3; memory 24.0 to 24.9 and back | bounded |
| The one-second loop under 33,000 requests in 20 s | 1.01 s between updates on average, 1.03 at worst | keeps its rhythm |

After the fix round of 2026-11-27 (evening): idle is unchanged within noise (0.060% of one core,
21.5 to 23.2 MB); 300 idle connections add no thread; sixteen connections sending oversized
request heads cost 1.3 s of CPU in 10 s with memory flat. [`CLAUDE.md`](CLAUDE.md) has the
table.

Still to measure: the same with the game running, and the Edge app window on the side monitor.

How to stay inside them:

- **Read only what is new.** Once a second, open the log, read just the bytes past the saved
  offset, and close it (§8). Never reread the file. Read in pieces of at most 1 MB, so that an
  error flood (§3: up to 3.7 MB a second) or a restart on a very large log cannot grow the
  service's memory. A flood costs a few percent of one core while it lasts; that is accepted.
- **Filter before matching.** One cheap test decides whether a line matters at all: the tag that
  follows the fixed-width time prefix, looked up in a table (§5). Most lines are discarded after
  that single test. Of the five other readers audited, only one does this; the rest run a pattern
  on every line.
- **Push, never poll.** The page holds one event stream open. The server sends the state only
  when it changes, and merges bursts into at most two sends a second. The state is a few
  kilobytes.
- **A page that does almost nothing.** No framework, no web fonts, no image files (icons are
  inline SVG), and nothing that animates while the page is idle. A short one-off transition when
  a view or an alert changes is allowed: it costs nothing between changes. One one-second timer
  drives the clocks and countdowns. Only the parts that changed are redrawn.
- **Write to disk rarely.** The state file is saved at most every 10 seconds, and only when
  something changed.
- **Clocks from the system time.** Each tick computes the time from the clock instead of counting
  ticks, so a page that was paused or slowed is right again the moment it is visible.
- **Give memory back.** The window can close itself a few minutes after the game exits.

If the window goes over budget, measure with the browser's own task manager (Shift+Esc) before
changing anything. Showing the page in the browser the user already has open would cost roughly
one page less **[ref]**, but the placement switches are then ignored and their extensions run in
the page. The research turned up no way to show an HTML page in tens of megabytes. A native
window does fit in tens of megabytes, at the price of not being a web page: that choice is the
user's, in §15.

## 10. Data

**Where its own files live.** `dashboard/data/` (git-ignored) holds only small text files: the
plan, the config, the state, session records and the service's log. The browser's profile folder
does not go there. It goes in `%LOCALAPPDATA%\scdash\browser`: one 35-second run left 284 files
and 18 MB in it **[seen 2026-11-27]**, and it keeps changing for as long as the window is open.
Inside the repo it would sit in the game's folder and in the VS Code workspace, where the
editor's file watcher would follow every change (the watcher part is my reasoning, not measured).

**`data/plan.json`: the user's plan, local only.** Claude writes it in the same routine that
updates the game plan page, so the page, memory and the dashboard always agree. The dashboard
rereads it when its modified time changes. If it is missing or invalid, the dashboard keeps the
last good copy and shows a small notice.

```json
{
  "updated": "2026-11-26T17:30:00-08:00",
  "preflight": ["Load the MOZA profile in the Keybindings menu"],
  "objectives": [
    {
      "id": "drive-ore",
      "title": "High-quality ore for the Agni and the Huracan",
      "status": "in_progress",
      "next_step": "Run B: mine Agricium and Beryl at CRU-L5",
      "materials": [
        {"name": "Tungsten", "need_scu": 2.22, "held_scu": 2.66, "min_quality": 600}
      ]
    }
  ],
  "run": {
    "name": "Run B",
    "targets": ["Agricium", "Beryl"],
    "legs": [
      {"to": "CRU-L5 field", "codes": ["LOC_RR_S2_L5"], "gm": 40.8, "view": "mining",
       "do": "Mine Agricium and Beryl"},
      {"to": "CRU-L1", "codes": ["LOC_RR_S2_L1"], "gm": 18.3, "view": "refinery",
       "do": "Refine the Beryl only"}
    ]
  },
  "timers": [
    {"id": "t1", "kind": "refinery", "label": "Tungsten order", "location": "MIC-L2",
     "ready_at": "2026-11-26T16:21:00-08:00"}
  ],
  "sell": [
    {"ore": "Taranite", "scu": 7.8, "quality": 310, "price": 28000, "where": "TDD New Babbage"}
  ],
  "notes": ["Free text shown on the Now view"]
}
```

Use the codes the log actually prints, from either family (§3, *Reading the lines*);
`reference/locations.json` has every one. A leg to an L-point field lists the station's
quantum code (`LOC_RR_S2_L5` is CRU-L5 Beautiful Glen Station), because that is the jump the log
shows; the leg's `view` is what makes it a mining stop (§3).

Two things the page has to be honest about:

- **Held amounts are only as fresh as `updated`.** The log cannot see what is mined or carried
  (§3), so nothing moves `held_scu` during play. The page prints the `updated` time beside every
  held figure.
- **Times carry their offset.** Read them with `datetime.fromisoformat` and convert with
  `astimezone()` and no argument. Python's `zoneinfo` has no time-zone data on Windows without an
  extra package, so a zone name such as `America/Los_Angeles` would break the
  standard-library-only rule **[ref: Python's `zoneinfo` documentation]**.

**`reference/`: generic game data, committed.** Nothing here is personal. Every file carries its
source and date, and marks each figure as read from the game's files or taken from a community
source, as [`../CLAUDE.md`](../CLAUDE.md) §11 does. Build them from the memory notes
`sc-4103-gameplay-facts`, `sc-ore-quality-mechanics` and `goal-drive-ore-agni-huracan`:

- `locations.json`: log code -> display name, kind (station, field, landing zone, gateway), body.
- `ores.json`: scan value per rock, cluster sizes, the fixed quality figures, look-alikes.
- `refineries.json`: yield bonus by station and ore. Player-reported, so dated.
- `resources.json`: the resource id in a commodity sale line -> the commodity's name. The names
  come from the `ResourceType.<Name>` records in the game's `Game2.dcb` **[seen 2026-11-26: nine
  ids from a real sale were named this way]**. Memory note `sc-game-log-reading` has those nine
  and the method.

An unknown location code is shown raw and added to `data/unmapped.json`, so the table can grow
from real play.

**Built 2026-11-27.** The four tables are in `reference/`, made by `build_reference.py` from the
installed game's files (about 90 seconds; `--check` says whether they are current). Run it after
every game patch.

- Generated and hand-entered data are separate files: `<name>.json` is output only, and
  `<name>.hand.json` is the only place to type anything in. The generator refuses to overwrite
  an output that was edited by hand.
- What they hold: 3,415 location codes for 1,517 places, all 207 commodity ids, 39 ores with
  their scan readings per cluster size, quality figures and look-alikes, and refinery yields for
  20 stations.
- How it was checked: every location code in the user's November logs resolves (716 of 719
  across all 409 logs; the three that don't are generic names from February and March), every
  commodity id in their sale and purchase lines resolves (28 of 28), and all 23 ores that memory
  holds a scan value for match the game exactly.
- Refinery yields are the one part not from the game: no station yields are in the client's
  records. They are a UEX snapshot (its open API, rows dated 2026-10-16 to 2026-11-19) plus 12
  readings off a refinery terminal on 2026-11-26, which agree with UEX on every value. Each
  figure carries its date and source.
- **Added in the second round (2026-11-27):** positions for distances, the controls per mode,
  ships, contract kinds, shops, the places with a refinery, and prices (the last in the
  git-ignored `data/reference/`). "Where the build stands" at the top has the counts and
  caveats. Still not anywhere, because the game's files do not hold it: a method's cost and
  time as numbers.
- The scan rule, reading = one rock's value x the number of rocks, is community knowledge, not
  from the files. It matches what the user has seen in play.

**`data/state.json`, `data/sessions/`, `data/run.json`, `data/service.log`:** the service's own
files, all local, all bounded.

## 11. The page

- One page, read at arm's length and beyond: large type, high contrast, a dark theme, few things
  per view. If it cannot be read in two seconds, it has too much on it.
- **It has to look good and modern** (the user, 2026-11-27: "make sure our design aesthetic
  looks good and modern"). Readable is the floor, not the goal. How that is made sure of:
  - **One design system, in the stylesheet.** Named colors, a type scale, spacing and corner
    sizes are defined once as CSS custom properties, and every view is built from them. No view
    invents its own color or size.
  - **The user picks the look.** Three different visual directions are mocked up as real HTML
    and CSS with invented data, in both orientations, before the views are built. The user
    chooses one, and its stylesheet becomes the dashboard's (§15).
  - **Checked by looking.** Every view is captured at 1920x1080 and 1080x1920 and looked at by
    the agent that built it and by the reviewing session: alignment, spacing, hierarchy, nothing
    clipped. A view that works but looks rough is not done. Two things learned while capturing
    **[seen 2026-11-27]**: headless Edge's `--virtual-time-budget` hangs while the page holds
    its stream open, so use a plain `--screenshot` (with `--force-prefers-reduced-motion` to
    catch an alert without its fade); and the page's content policy forbids inline `style`
    attributes, so a meter's fill is set from script with `style.setProperty`, not written into
    the markup as the mockup does.
  - **Inside the performance rules (§9).** System fonts only (Windows 11 ships good ones), no
    image files (icons are inline SVG), no outside resources, nothing that moves while the page
    is idle.
- **Two layouts, landscape (1920x1080) and portrait (1080x1920): the user's requirement of
  2026-11-27.** The monitor is stood either way up from one day to the next. The page chooses by
  the shape of its own window (the CSS `orientation` media query), so rotating the display in
  Windows is all the user does: no setting, no reload, no second page. Each view is designed for
  both shapes and checked in both, not designed for one and squeezed into the other.
  - Landscape: the status strip across the full width at the top; under it the current view on
    the left and the Claude terminal down the right; the feed at the bottom of the view.
  - Portrait: the status strip across the top (two rows), the current view at full width, the
    feed under it, and the terminal as a band across the bottom.
  - **Alerts sit across the top of the view in both layouts, and timers live inside the views**
    (the countdown on Now, the timer line on Travel). The first plan put alerts and timers in a
    rail down the side; in landscape that side is the terminal's, and the mockups showed a
    full-width alert reads better anyway.
  - With the terminal on, the view area is close to square in both layouts (1140x1080 and
    1080x1200), so a view keeps one internal arrangement and only its widest pairs stack in
    portrait.
  - The feed is short: 4 lines on Now and 3 on the activity views in landscape, up to 6 in
    portrait.
  - The type sizes in each layout are set for that layout. Do not scale the whole page by the
    window's width: at 1080 wide everything would shrink to just over half.
- **The look is direction B, "Avionics"** (the user's choice on 2026-11-27, §15): a well-made
  instrument panel without the sci-fi costume. Bahnschrift in its condensed and normal widths
  (set with `font-stretch`; it ships with Windows), 1-pixel line work, panes with bracketed
  corners, segmented meters, labeled data blocks, controls as a dotted-leader checklist, a dark
  ground and one accent. Red, amber and green always come with a shape and a word:
  an octagon, a triangle, a check. The terminal's type is Cascadia Mono with Consolas behind it
  (Cascadia comes with Windows Terminal, not with Windows).
  - **The ground and the accent come from one base color** (§4 item 19; designed 2026-11-28,
    not built: until it is, the page has the ink-blue ground and the cyan accent the look was
    chosen with). With the default base `0,0,255` the ground stays ink blue (`#070A0F`; it was
    `#060A0E`) and the accent is the rig's blue at a lightness text can have (`#83ABFF`). The
    rules, in full in [`design/theme/THEME.md`](design/theme/THEME.md):
    - The base gives a hue and a saturation. **Every token keeps its own luminance**, the one
      the look was built with, so the contrast of every pair is the same under every base:
      text 15:1 or better, secondary text 8.8:1, labels 7:1, the accent 7.5:1, on every ground
      **[seen 2026-11-28: computed over 1,445 bases]**. When sRGB cannot show a color that
      strong at that luminance, the color gets weaker, never darker.
    - **Red, amber and green are fixed points** (`#FF8578`, `#FFB23E`, `#4FDB8F`), with their
      fills and the failed-preflight screen's reds. No base moves them.
    - **The accent is never as strong as a status color near that color's hue.** It turns pale
      until its distance from green, amber and red (in OKLab) is at least 0.110, 0.130 and
      0.170; amber and red themselves are 0.136 apart. Blue, violet and most cyans keep the
      full accent. The price on a red, orange or yellow rig is an accent close to the text
      color.
    - **No view names a color of its own.** A new view uses the tokens; a color literal outside
      the stylesheet's token block is a fault a test catches.
  - **The chosen mockup is tracked in `dashboard/design/avionics/`** (`index.html` and
    `style.css`, invented data only), so it survives a fresh clone. The page uses its design
    system, and stage 3 built the views from it.
  - The original working folder, with all three directions: `dashboard/data/design/b/` holds its
    `index.html` and `style.css`, with every screen reachable by a `#name` on the address, and
    `dashboard/data/design/shots/` holds the captures. The folder is git-ignored; the two
    directions that were turned down are beside it.
  - **Make the small labels bigger than the mockup's.** Its condensed capital labels are 14
    pixels, the smallest text of the three directions. Nothing on the real page is under 18.
  - Rough spots the designer listed, to fix when the views are built: an empty band above the
    controls on portrait Combat, loose gaps on the on-foot portrait, stretched side panes on
    Mission, and two cases never captured (six objectives, a very long giver name).
  - Travel shows the short place name large ("CRU-L1") with the full name on the line below.
- **The Claude terminal has a fixed region in each layout** (§4): a column down the right side in
  landscape, 780 pixels wide (41%, about 70 columns of 18-pixel type: the stylesheet's terminal
  token `--t-term` is 18 px, and `tests/test_page_static.py` fails on any type token under 18
  **[seen 2026-11-28; the 70 is arithmetic from 81 columns at 16 px in a spike, verify]**), and
  a band across the bottom in portrait, a quarter of the page's height (480 pixels at 1920, about 18 lines; 720 until T108, 2026-11-30, the user: "maybe 20-25% of the page"). The views are laid out in what remains and stay fully visible
  while the terminal is in use. With the terminal switched off, the views take the whole screen.
  The terminal's type is sized for someone sitting at the keyboard; the views' type is still
  sized for the pilot's seat.
- Numbers the user acts on (scan values, quality figures, countdowns) get the largest type.
- Times are local. American spelling and month-first dates, as everywhere in this project.
- No sound: browsers block it until someone clicks the page.
- **A view switcher, small and out of the way.** Two entries, "Live" and "Rig reference" (§4
  item 18), in the status strip in both layouts. It is sized to be clicked with a mouse from the
  desk and quiet enough not to read as data from the pilot's seat, and it shows which of the two
  is active. A click is all it needs; the page still never takes focus by itself.
- **The rig reference is the one section built to be operated.** It may scroll, page between
  devices and filter by operator mode, because the user comes to it with the mouse. Its type
  keeps the 18-pixel floor. Its diagrams are the only image files on the page and load when it
  is first opened.

**Opening the window [ref, §14].** Use the browser's app mode with a profile folder of its own:

```
msedge.exe --user-data-dir=<%LOCALAPPDATA%\scdash\browser> --app=http://127.0.0.1:<port>/
           --window-position=<x>,<y> --window-size=<w>,<h> --start-fullscreen
           --no-first-run --no-default-browser-check --disable-background-networking
           --disable-component-update --disable-sync
```

- The separate profile folder is required. Without it the launch is handed to the browser that is
  already running, and the placement switches are dropped. The same holds for the profile's own
  browser when it is already running: the new window opens where that browser's own start-up line
  puts windows **[seen 2026-11-30, T008]**, and `open` says so.
- `<x>,<y>` and `<w>,<h>` are a window lying wholly on the side monitor (the monitor inset by a
  margin). Full screen fills the display the window overlaps most, so a point inside the monitor
  with no size is not enough: Edge took the point as the window's top-left, gave the window the
  size it would have on the main screen, and full screen went to the main screen **[seen
  2026-11-30, T008]**. F11 leaves full screen and Alt+F4 closes the window.
- Take the side monitor's bounds from Windows each time the window is opened, never from a
  stored size: a monitor turned to portrait reports 1080x1920 and can sit at a different place on
  the desktop. Whether a full-screen window follows a rotation made while it is open, without
  being reopened, is not known **[verify in stage 4]**.
- Do not use `--kiosk`: it ignores placement and is awkward to leave.
- `--disable-background-networking`, `--disable-component-update`, `--disable-sync` and
  `--no-default-browser-check` are required: they keep the new profile from going online by
  itself (§8). The stand-in window in §9 ran with them **[seen 2026-11-27]**. Leave
  `--disable-gpu` and `--single-process` alone.
- A window that is visible but not focused keeps updating at full rate. One that is minimized or
  fully covered is slowed down, which costs nothing here.
- The game should run in borderless window mode, so a click on the side screen does not minimize
  it.
- Whether the game keeps taking stick and throttle input while another window has focus is not
  known for 4.10. An old report (2020) had the throttle latching when the game lost focus. Until
  it has been tested on the ground, the user should not click the side screen while flying, and
  the dashboard must never take focus by itself.
- Opening the window did not take focus in one test: a background process started the Edge app
  window while another program was in front, and that program was still in front 3 and 25
  seconds later **[seen 2026-11-27; the game was not running]**. Stage 4 repeats it with the game
  in front. On 2026-11-30 it took the foreground every time, from another Edge window and from a
  plain Tk window, also when started with a "show, do not activate" start-up state
  (`SW_SHOWNOACTIVATE`). The probe ran from the crew's shell, whose processes may set the
  foreground (the Tk window took it too), so the service under the Task Scheduler is not shown
  **[seen 2026-11-30, T008; the game was not running]**. The case with the game in front is the
  user's check.
- A service that restarts mid-session opens no window by itself: only a game start the service
  sees opens one (`window.OPEN_AT_SERVICE_START`, off since T041, on T037's recommendation;
  put to the user). Whether a window opened then takes the focus from the game has not been
  checked, and after minutes of flying Windows' foreground lock may have run out. Switched on,
  it must not open a second window: the old page reconnects by itself within seconds, so it
  waits for that before deciding a window is needed.

View rules, kept as a small table in code so they are easy to tune. The first row that fits
wins:

| State | View |
| --- | --- |
| The user has opened the rig reference (§4 item 18) | Rig reference, until they click back to Live. No rule below chooses it and no change of context drops it. |
| No game running | Idle, with the last session's summary |
| Game starting or in the menu | Preflight |
| Downed or dead | Combat when a combat contract is active (the mockup has that screen), otherwise Now; the alert on top either way |
| Quantum target chosen, until arrival | Travel |
| Arrived at a leg of the current run | The view that leg names: Mining, Salvage, Combat, Cargo, Refinery or Selling |
| At a place with a sell list | Selling |
| An active contract | Combat, Cargo, Salvage or Mining when its kind is one of those (Mining was added when the contract table turned out to hold 178 mining contracts); Mission for any other kind, known or not. The kind comes from the contract-kinds table (§4), which reads the generator name in the mission marker line (§3) **[verify: which names occur]**. |
| In the pilot seat of a ship that has one job | That job's view: the Golem is Mining, the Salvation Salvage, the Golem OX Cargo, the M80 Combat. A ship with two jobs (the Hyūn mines and salvages) decides nothing. The ship-to-job table is in `reference/`, with the fleet in [`../CLAUDE.md`](../CLAUDE.md) §11 as its source. |
| Anything else in game | Now, for the current location |

The log does not say which operator mode the seat is in, so the rules above are the best
available signal for the activity. The telemetry stream may say more (§3); if it does, it goes
above the contract row.

## 12. Build order

Commit and push after each stage that works, as the project always does. Each stage ends with a
check that can actually fail.

This list is each stage's specification and its check. Which stages are built is not kept
here: "Where the build stands", at the top of this file, says so. On 2026-11-28 that was stages
1 to 3, the first half of stage 6, and of stage 4 the `open` and `shortcut` commands.

1. **Parser and state, no server.** `tail.py`, `events.py`, `state.py`, `timeline`, tests.
   *Done when:* `timeline` on the log of 2026-11-26 afternoon reproduces the write-up in memory
   (`sc-4103-gameplay-facts`, "Tungsten Run A"), and feeding a log in random-sized pieces gives
   the same state as feeding it whole.
2. **Service and a minimal page.** `run`, `start`, `stop`, `status`, single instance, the event
   stream, the status strip and the feed, `replay`.
   *Done when:* `start` twice leaves one instance, `stop` twice is clean, `replay` of a past log
   shows the session unfolding, a 100 MB flood of junk lines does not grow the service's memory,
   and the follower has been run across a real game launch without disturbing the log rotation.
3. **Views and plan data.** The reference files, `plan.json`, the views, the view rules, alerts,
   timers. The look comes from the direction the user picked (§11, §15).
   - **Before the Salvage, Combat and Cargo views: find out what those activities leave in the
     log.** The stage 1 survey was built around mining sessions. Go through all the logs, not
     only November's, for sessions with bounty, hauling and salvage contracts and with commodity
     trades, and list what is there: objective texts for pickups and drop-offs, the contract's
     generator name, the user's own kills in `<Vehicle Destroyed>` lines, jurisdiction and
     armistice notices, anything on cargo or salvage. For combat, look at ship fights in space
     as well as on-foot missions, with and without a contract: is there any line that shows a
     fight has started (a ship destroyed nearby, damage to the user's ship, a missile warning),
     so the view can come up for a fight nobody planned? CSR's reader tracks hauling drops from the
     log; stage 1 left that out because no November log has one. Add events for what is found,
     with tests, and mark what could not be seen in any log as unverified until the user flies
     it.
   - **Reference data the new views need:** a ship table (class name in the log, display name,
     job, cargo grid in SCU), commodity prices with their date, which shop name in a sale line
     is which place, and a controls table per operator mode generated from the card tables in
     [`../tools/regen_cards.py`](../tools/regen_cards.py), with a test that it still matches
     them.
   - **Plan data for every activity.** `plan.json` (§10) was drawn up for a mining run. A leg's
     `view` can name any activity view, and the run carries what that view shows: targets for
     mining, a goal and a sell point for salvage, the trade for a cargo run. Settle the shape in
     this stage and write `plan.example.json` with one run of each kind.
   - **The rig reference (§4 item 18, asked for on 2026-11-27).** The full card tables into
     `reference/` beside `controls.json`, with the test that fails when a card label changes;
     the diagram views written in the page's colors by the run of
     [`../tools/regen_cards.py`](../tools/regen_cards.py) that makes the cards; the switcher;
     and the section itself, laid out for landscape and portrait, with the terminal on and off.
     In the payload it is a view that only a hand pick selects and that no change of context
     drops.
   *Done when:* the rig reference opens with one click in both orientations, holds every row the
   two printed cards hold (a test compares them with the card tables), stays open through a
   change of context, and the user has seen it; a replay of a mining session shows Preflight, Travel, Mining and Refinery at the
   right moments, a replay of a session with a contract shows Combat, Cargo or Salvage as its
   kind requires (a real session where the logs have one, a built sample where they don't, and
   the report says which), a deliberately wrong joystick order in a test log raises the red
   alert, and
   every view has been captured at 1920x1080 and at 1080x1920 (a headless browser screenshot of
   the replay) and looked at: nothing clipped, nothing overlapping, and the numbers still the
   largest thing on the screen.
4. **Autostart and the window.** `install`, `uninstall`, `open`, opening on the side monitor,
   closing after the game exits.
   *Done when:* after signing out and back in the service is running, starting the game opens the
   window on the side monitor, the window fills it in landscape and in portrait, the game keeps
   focus and stick input when it opens, a `stop` is
   still stopped ten minutes later, and the measured figures are inside the budgets in §9 or the
   overrun is written down with its cause. The side monitor was not connected yet on 2026-11-27.
   **Since 2026-11-28 the stage does not wait for it** (the user's decision, §15): it is built
   and tested with the window on the main screen, at the side monitor's pixel size, and the
   side-monitor items of this check are repeated once it is connected.
   **4b. The Claude terminal** (§4, §8). Built after the window works, because it lives in that
   window. `terminal.py`, the pseudo-console calls in `winutil.py`, the xterm.js files, the
   panel in both layouts, the settings.
   - **Carrying the bytes.** Output goes to the page on a stream of its own, and keystrokes come
     back as small posts, both with what the server already has. Try that first: everything is
     on 127.0.0.1, so the delay should not be felt **[verify by typing in it]**. A hand-written
     WebSocket is the fallback if it is.
   - **The terminal's stream is not an `EventSource`** (settled in the stage 2 review). An
     `EventSource` cannot send a header, so the token would have to ride in the address, and
     addresses end up in logs, in the browser's developer tools and in crash dumps. The page
     reads the stream with `fetch()` instead, which can send the token as a header and works
     over the server's plain close-at-the-end responses. The server guards it like a changing
     request: the token header, the `Host` check, and `Sec-Fetch-Site: same-origin` required,
     which Edge always sends to 127.0.0.1 and no other site can forge. It has a hub of its own
     that serves one reader, so reconnects of the state stream cannot crowd it out. Not a plain
     `Hub`: `Hub.publish()` keeps only the newest payload, right for a state but not for a
     terminal, which needs every byte in order, so the terminal's hub is a subclass with its own
     `serve()` **[seen 2026-11-28 in `scdash/server.py`; a spike ran one]**. No guard
     that accepts a token from the address exists in the server at all.
   - **Start and end.** The service starts Claude when the dashboard window's page connects, and
     ends it when that page has been gone for a minute (a reload must not kill it). A service
     that restarts mid-session cannot keep the old process, so the panel says the session ended
     and offers to continue the same conversation. The service starts Claude with
     `--session-id <uuid>`, keeps the id, and continues with `--resume <uuid>`. Not
     `claude --continue`: it continues "the most recent conversation in the current directory"
     (the program's own help, 2.1.332), and other sessions run in this folder, so it could pick
     up someone else's conversation **[seen 2026-11-28: the help; the consequence is verify]**.
   - **The window must not close under a conversation.** The setting that closes the window a
     few minutes after the game exits (§6) waits while the terminal has had a key press in the
     last 30 minutes or Claude is still writing.
   - **Size.** The terminal is told its size in rows and columns whenever its panel changes
     shape, so turning the monitor re-fits it.
   - **The brief.** The file option is the one to use: `--append-system-prompt-file <file>`
     exists for an interactive start (a missing file gives "Append system prompt file not
     found", exit 1), though `claude --help` names the file form only inside another option's
     text **[seen 2026-11-28, 2.1.332]**. The text cannot go as one argument: `SCBOT.md` is
     35,672 bytes and a Windows command line holds 32,767 characters **[seen: the size; the
     limit is Microsoft's, ref]**. The file passed is the one line of §4 followed by the brief's
     text, written by the service to a folder only the user can write (`%LOCALAPPDATA%\scdash\`),
     not to `data/`, which every account can write (§8) **[T020's design, 2026-11-28, not
     built]**. An option the help does not list can go away, so the service notices a start
     that ends within a second and says why.
   *Done when:* opening the window brings Claude up in the project root with nothing typed; a
   plain question with no `@SCBOT.md` in front is answered by a session that already has
   the brief (ask it what needs the user's approval and compare with the file), and it did not
   start a ramp-up by itself; an approval prompt can be answered from the panel; keys, paste, arrow keys and Ctrl+C behave as in a normal terminal; it re-fits in
   landscape and portrait; closing the window leaves no Claude process or child behind; a request
   without the token, with a foreign `Host` or with a foreign `Origin` cannot reach it; the test
   that nothing sent can change the program passes; and the measured memory of each part is
   written down.
5. **A flown session.** The user plays one session with it running.
   *Done when:* its session summary agrees with Claude's own reading of the same log, and the user
   has said what they want changed.
6. **The telemetry source.** `telemetry.py`, the ship-state parts of the strip, and the seat
   event. It starts with the user's go-ahead to switch the stream on (§15), and with a fresh read
   of what the installed build really sends, because 5.0 changes the list (§3).
   - **Start from CSR's reader, not from nothing.** The first 450 lines of CSR's
     `sc_telemetry.py` are a protobuf decoder, a schema loader and a small HTTP/2 stream client,
     standard library only, MIT: lift them with the copyright notice **[ref: source audit,
     2026-11-27]**. Fix on the way in: no limit on message size, an unbounded number loop, a
     fixed port (take it from the log's `GameTelemetryService]: 127.0.0.1:<port>` line, else
     2942).
   - **The port from the log does not work as built.** `telemetry.port_from_log_line` never
     matches the real line: the game writes it as a continuation piece with no level part and
     ` [Insecure]` after the address, and the pattern wants a level part and nothing after the
     port. On every such line of the eight log backups it gives None **[seen 2026-11-28]**; the
     port is right today only because 2942 is also the default. Nothing hands the reader a log
     line either: the service sees events, not lines. In T029's design (2026-11-28, not built)
     the port comes from the log's announcement line through a log event, no announcement means
     no connection, and `port_from_log_line` goes.
   - **Decode on demand.** Keep only the newest raw message and decode it once a second, so 15
     or more snapshots a second cost almost nothing even if the game-side rate setting is
     ignored.
   - **One request path, as a constant,** with a test that fails if any other path is ever
     requested (§8).
   - **The reader learns the stream's layout from the installed game's program file,** read-only,
     at start, and keeps it in `data/`, never in git: the user's decision (§15). CSR's loader
     does this, keyed on the file's size and date so it rereads after a patch.
   - Retry quietly every 5 to 10 seconds while the game runs, slowing to once a minute after a
     few minutes of refusals. That also covers a build that ships with the stream switched off.
   *Done when:* with the stream on, the strip shows fuel, speed and the coupled, gear and power
   states and they match the cockpit; with the stream off or refused, those parts are simply
   absent and everything else works; the reader stays inside its budget in §9; and a recorded
   stream replays through the tests without the game.
7. **Docs and routines** (§16).

## 13. Tests

Use `unittest` from the standard library, run from the project root.

- Events: one test per marker, on sanitized lines copied from real logs.
- Records: a notice split across lines is read as one notice with its whole text, a notice
  logged three times counts once, and lines with no time are skipped (§3, *Reading the lines*).
- State: the session life cycle, quantum travel, arrivals, a destroyed or stowed ship that is not
  the user's, death and respawn, a return to the menu that is not a session end.
- Restart: rereading a session from the top does not raise old alerts again, and an old
  completion notice does not clear a newer timer (§7).
- Flood: 100 MB of lines that match nothing is read in pieces, without the memory growing.
- Incremental reading: random-sized pieces give the same state as one pass. A partial last line
  is held until its newline arrives.
- Rotation: the log getting shorter, or its first line changing, starts a new session.
- Not a session: a `PSOCacheGen` file in `logbackups` is skipped by `timeline` and the summaries.
- Credit: every file that holds code copied from another project is listed in
  `THIRD_PARTY_NOTICES` (§5).
- Service: second `start`, `stop` with nothing running, the port already taken by something else.
- Server: a changing request without the token is refused, and so is one with a foreign `Host`.
- Terminal: the program started is the configured one whatever a request holds; the endpoints
  refuse a missing token, a foreign `Host` and a foreign `Origin`; they do not exist when the
  terminal is switched off or in `replay`; ending the panel ends the whole process tree (with a
  harmless stand-in program, not Claude); the xterm.js files match their recorded SHA-256.
- Privacy: no tracked file under `dashboard/` contains the user's handle, Windows user name, PC
  name, account id or player id (§8).
- Speed: a 5 MB log parses inside the budget.

## 14. To check before relying on it

Research on the first three points was started on 2026-11-26. Findings are second-hand until the
build confirms them on this PC; each names its source.

1. **Answered, autostart [ref].** A non-admin may register a logon trigger only when it names the
   registering user
   ([Microsoft, MS-TSCH](https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-tsch/d90eccec-83e9-450c-b144-17633c47be9a)),
   and `schtasks /SC ONLOGON` is documented as "any user"
   ([Microsoft, schtasks create](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/schtasks-create)).
   Task defaults, including the 72-hour limit, are in
   [Microsoft's task settings reference](https://learn.microsoft.com/en-us/windows/win32/taskschd/taskschedulerschema-settingstype-complextype).
   Why a real service does not fit is in
   [Microsoft's notes on interactive services](https://learn.microsoft.com/en-us/windows/win32/services/interactive-services).
   That `RestartOnFailure` does not fire after a crash comes from other projects' issue trackers,
   not from Microsoft. Still open: whether the task's command needs quotes around a path with
   spaces, which file encoding `schtasks /XML` accepts, and whether PowerShell's
   `Register-ScheduledTask -AtLogOn -User <self>` also works without elevation. The quoting
   question decides whether the task runs at all here, because the repo's path has spaces in it.
   Giving the script as a relative path (`dashboard\scdash.py`) with the working directory set
   keeps spaces out of the arguments; expect the working directory itself to be wanted without
   quotes **[verify]**. Also open: whether Task Scheduler lowers a task's priority by itself (its
   default task priority is said to be below normal, with lower disk and memory priority too),
   which would make the service's own priority call redundant **[verify]**.
2. **Answered, the window [ref].** Placement switches are read only from a browser process's own
   command line, which is why the separate profile folder is needed
   ([Chromium source](https://chromium.googlesource.com/chromium/src/+/main/chrome/browser/ui/browser_window_state.cc),
   [Eric Lawrence on Chromium startup](https://textslashplain.com/2022/06/15/chromium-startup/)).
   Throttling follows visibility, not focus
   ([Chrome's timer throttling notes](https://developer.chrome.com/blog/timer-throttling-in-chrome-88)).
   The 32-button limit is in
   [Chromium's gamepad code](https://chromium.googlesource.com/chromium/src/+/main/device/gamepad/public/cpp/gamepad.h).
   Event stream behavior is in the
   [HTML standard](https://html.spec.whatwg.org/multipage/server-sent-events.html) and
   [Python's `http.server`](https://docs.python.org/3/library/http.server.html). Memory has no
   official figure: two project reports measured the same engine at about 76 MB for a blank page
   and 113 MB for a small app, and a separate profile cost about 75 MB more than a shared one.
   Still open: the window's real memory on this PC, whether `<x>,<y>` are scaled or physical
   pixels when the main monitor uses display scaling, and whether a game in exclusive full screen
   counts as covering the side monitor.
3. **Answered in part, other tools and policy [ref].** The tools are named in §3; their code is
   the source of the extra markers listed there. Policy sources: the publisher's
   [anti-cheat announcement](https://robertsspaceindustries.com/spectrum/community/SC/forum/1/thread/easy-anti-cheat-coming-in-alpha-3-15-1),
   its [anti-cheat support article](https://support.robertsspaceindustries.com/hc/en-us/articles/4412276152343)
   and the [terms of service](https://robertsspaceindustries.com/en/tos). Community sources say
   the publisher has removed some data from the log over time (other players' deaths, for
   example), so a marker can vanish in a patch: after each patch, run the tests against a fresh
   log. Still open:
   - Whether the game takes stick input while unfocused. Test it on the ground.
   - **Answered [ref, 2026-11-27]:** the opt-in local data stream is real. §3 (*The game's
     telemetry stream*) has what it is, how it is switched on, what it gives and why the first
     version leaves it alone. Still open: any word from the publisher on whether outside programs
     may use it, and whether it survives into the next release.
4. **Answered [seen 2026-11-27].** The game empties `Game.log` in place at launch: the same file
   id before and after a launch, and a creation time that has not changed since February (§8).
5. **Answered in part [seen 2026-11-27].** Contract and objective notices and `<EndMission>` are
   in the user's logs (§3). Nothing marks a refinery order being placed: `OnRefineryRequest`
   appears once in the 65 November logs (the day raw ore was sold at a refinery kiosk) against 58
   completion notices. Still open: what a failed contract logs.
6. **Answered [seen in the game's files, 2026-11-27].** The location codes are not in
   `global.ini`; they come from the solar system's object containers and the star-map records
   (§3, *Where the location codes come from*). `S1` to `S4` and `HUR` / `CRU` / `ARC` / `MIC` are
   the four Stanton planets, as two other tools' tables also have it.
7. Whether below-normal priority has any drawback for a process that wakes once a second. One
   effect is known: the browser's own process inherits it from the service, but its tree does
   not all follow (of its 15 processes 6 ran at normal and 1 above normal, §6) **[seen
   2026-11-28]**.
8. **Answered [seen 2026-11-27, game running].** `os.stat` reports the live log's true size; a
   directory listing lags (§8).
9. Whether opening the window takes focus from the game, and whether a second window can appear
   after a mid-session restart (§11). One test without the game was clean.
10. For the Claude terminal (stage 4b), all **[verify]**: that Claude Code's interface runs
    correctly under a pseudo-console created through `ctypes` by a windowless (`pythonw`) parent;
    that it is usable at the below-normal priority it would inherit from the service (§6), or
    whether it should be started at normal priority; whether the service, started by Task
    Scheduler, sees the program on PATH (where the winget package put it is now seen, §8); which
    xterm.js release to pin; and what a
    fresh Claude Code process really costs in memory. The open question in point 3 matters more
    now: the user will switch away from the game on purpose, so test on the ground whether the
    game still takes stick and throttle input while the dashboard has the keyboard.

## 15. The user's decisions

Use the default unless they say otherwise, and tell them what was chosen.

| Decision | Default |
| --- | --- |
| Start at logon | Yes: they asked for a service |
| Open the window when the game starts | Yes |
| Close the window a few minutes after the game exits | Yes, to give memory back |
| Which monitor | The one that is not the primary |
| Port | 47826 |
| Commit the generic reference data | Yes |
| Keyboard hotkeys for views | Not in the first version |
| Where the browser profile lives | `%LOCALAPPDATA%\scdash\browser`, outside the repo and the game folder (§10) |

**Decided by the user on 2026-11-27**, after the review and the survey of community tools:

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| Build this, or adopt a community tool (§3) | **Build it**, reusing CSR's code for the log state and the telemetry reader (§5). | QuantumWake, the nearest existing tool, with Claude pushing the plan into it. |
| What draws the display | **The web page**, in an Edge app window: about 108 MB in 11 processes (§9). | A native window drawn with Python's `tkinter`: about 12 MB, no web server, plainer. |
| Contract tracking | **In the first version:** the active contract and its current objective on the Now view (§4). | Leaving it for later. |
| The game's telemetry stream (§3) | **Supported**, as stage 6 (§12), with 5.0 close. | Leaving it out. |
| How the telemetry reader learns the stream's layout | **Read it from the installed game's program file**, read-only, at start: "most reliable", in their words. It follows a patch by itself. | Field numbers written into the code by hand. |
| Community tools in general | **No precompiled binaries.** A community tool has to be open source and built or run from source here; otherwise we build our own. Now a standing rule in [`../SCBOT.md`](../SCBOT.md). | - |
| Which way up the side monitor stands | **Either: landscape or portrait, "depending on my mood".** The page has a layout for each and picks by the shape of its window (§11). | A page designed for landscape only, which is what this plan said before. |

**Decided by the user on 2026-11-27, at the start of the build session:**

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| Registering the logon task (§6) | **Claude registers it** once that stage is built and tested, tells the user, and shows them `uninstall`. | The user running `install` themselves; no autostart at all. |
| How the telemetry stream is switched on (§3) | **The launcher variable, permanently:** a per-user Windows environment variable, `GRPC_CLIENT_SERVER_ENABLED=true` (`setx`). No game file is touched. It takes effect the next time the RSI Launcher is started. **Set on 2026-11-27 at about 1:35 PM**, once the reader had passed review and was committed; the launcher was running at the time, so the stream starts with the first session after the launcher is quit and started again. Not yet seen working. | The variable for one session only (the recommendation); a line in the game's `user.cfg`; leaving the stream off until 5.0. |

| Claude inside the dashboard (§4) | **A real terminal in the page**, running Claude Code and nothing else, started by the dashboard. | A question box that can only read; a separate Windows Terminal window placed beside the dashboard. |
| When that Claude starts | **With the dashboard window**, so it is always ready. It holds about 200 MB for the whole play session. | Starting it the first time the user switches to the window (the recommendation, to save the memory in sessions where nothing is asked). |
| How xterm.js comes into the repo (§5) | **The pinned published release file**, with its license and a recorded checksum. | Installing Node.js and building it from source here. |
| Which activities get a view (§4) | **Mining, salvage, combat and cargo hauling**: "the other stuff like salvaging and combat and cargo hauling etc". Medical runs and crafting stay on the Now view until asked for (Claude's reading of "etc"). | Mining only, which is what this plan had. |
| How the page looks (§11) | **"Good and modern": direction B, "Avionics",** picked on 2026-11-27 from three directions mocked up in every screen and both orientations. | A, "Cluster" (calm, typographic, light figures) and C, "Signal" (bold, color-blocked, very large numerals). |
| What the dashboard's Claude knows when it starts | **`SCBOT.md`, loaded by the dashboard**, so nothing is typed before the question. (Loading it without setting off a ramp-up is Claude's design, §4.) | - |

**Decided by the user on 2026-11-27, in the second build session (after the reinstall):**

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| A rig reference inside the dashboard (§4 item 18) | **Yes:** a section picked with the mouse, in both orientations, showing the reference cards for the MOZA rig. How the diagrams and labels are rearranged for the screen is left to Claude ("ill let u sort that out"). | - |
| UEX's refinery yields in the public repo (§10) | **They stay in git:** "leave the uex data in git its fine". Each row keeps its date and source. | Moving them to the git-ignored data folder beside the prices, because UEX's terms welcome use of its API but do not say the data may be republished (Claude's lean). |

**Decided by the user on 2026-11-28, in the fourth build session:**

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| Whether the build waits for the side monitor | **No.** It arrives a day later than expected, and its size is known: 15.6 inches, 1920x1080. Build and test everything now on the main screen, where the user alt-tabs to the dashboard while in the game, then adjust and test again once it is connected ("we can keep working and finish things before montior arrives and adjust if needed after it arrives"). | Holding stage 4 (autostart and the window) until the monitor is connected, which is what this plan said. |

**Asked for by the user on 2026-11-28, at about 10:25 AM** (designed the same morning; not built):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| The page's colors (§4 item 19, §11) | **One base color, set the way MOZA Cockpit sets an LED color, default `0,0,255`:** "can we use that as the 'mother' color for the dashboard? can we make it so we have a singular setting that accepts the RGB 0,0,0 format just like the moza cockpit ... if i change the moza rig to 0,255,0 ... we can change that in the dashboard too and it reflects that so sort of like a theme type thing". | The fixed colors of the look as chosen on 2026-11-27: the ink-blue ground stays (it is the blue rig's ground too), and its cyan accent gives way to the rig's blue. |

The design had two questions for the user
([`design/theme/THEME.md`](design/theme/THEME.md), "The user's decisions"). The first is
answered in substance, and the second is still to be put to them, with captures:

| Question | Recommendation | The other way, and what it costs | Answer |
| --- | --- | --- | --- |
| The same setting as a field on the desk panel, as a second step? | **Yes:** type a color, see the page change, as in MOZA Cockpit. It writes the same key, so there is still one setting. | No: the color is changed in `config.json`, by hand or by asking Claude. Saying yes means the service writes one key of that file, which it only reads today. | **Yes to setting it from the page, in a settings pop-up** (the request below, about 11:03 AM). So the field goes in that pop-up and not on the desk panel, and THEME.md's stage B is taken over by the pop-up's design. |
| On a rig near a status color (green, red, orange, yellow), what is the accent? | **The rig's own hue, pale,** so the page stays one color family and the accent cannot be read as a status. | A strong accent in the look's cyan on those rigs: emphasis as strong as on blue, but two colors on the page where the request was for one. With the pale accent, emphasis is weaker on red, orange and yellow rigs. | Answered at about 2:15 PM the same day: the recommendation, with the ring (`design/settings/SETTINGS.md` question 5, `design/theme/THEME.md`; this cell said "open" until 2026-12-02, review `T160`) |

One more is to be put to them with the same captures: that the default look turns from the
cyan accent it was chosen with to the rig's blue (the designer's decision, open to change).

**Asked for by the user on 2026-11-28, at about 11:03 AM** (not designed; "Where the build
stands", queue item 5):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| Settings on the page | **A pop-up behind a small gear icon:** "id like a small gear icon for a settings pop up modal and the settings i think we can put there that i can configure from the UI is putting in the 0,0,255 color code 'base' for example for the theme to use (while keeping our existing alert colors the same across the themes) and also a setting for portrait or landscape mode and maybe even a light/dark/system mode as well". | Settings only in `config.json`, which is all the page has today. |

**Decided by the user on 2026-11-28, at about 12:05 PM**, before the design (asked by SCBOT-1,
recommendation first):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| How does a portrait or landscape setting combine with the rule of 2026-11-27 that the page picks its layout by the shape of its window (§11)? | **Three choices: "Follow the window" (the default, today's rule), "Landscape" and "Portrait"** (the recommendation). A forced layout in a window of the other shape scales or scrolls; the design says which. | Only Landscape / Portrait, with no automatic choice; no orientation setting at all. |
| Is a light / dark / system choice wanted? | **Yes, in the first version.** | Dark only for now, a light look later as a design pass of its own (the recommendation). So the settings design (`T005`) carries a light look on the base color's derivation, with its own contrast checks and captures. |

**Decided by the user on 2026-11-28, at about 7:50 PM** (asked by SCBOT-1, recommendation first;
each was the recommendation):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| The terminal's settings: a private file and an allow-list of Claude options? (asked about 3:50 PM) | **No: they stay in `config.json`**, trusted as the user's own; the argument refusal is best effort. | A private settings file under `%LOCALAPPDATA%\scdash\` with an allow-list. |
| After a Windows restart, what does the first window's terminal show? | **A waiting Claude.** "Continue or start new" only when a page was still open at the restart (120 s). | Ask after every start that found a run cut off. |
| Combat with telemetry: decoys and noise as two large figures too? | **No:** the ship band shows them on every view. | Large figures where the hero is at least 1,200 px wide. |
| A service that starts while the game already runs: open the window by itself? | **No,** only a game start it sees opens one (`window.OPEN_AT_SERVICE_START` = False). | Opening it then too. |
| Theme on a red, orange or pink rig: alarms told by border, mark and hatching rather than their ground? | **Accept it, and say so** (THEME.md). | Changing the alarm ground on those rigs. |

**Decided by the user on 2026-11-28, at about 2:15 PM**, after the reviews (asked by SCBOT-1,
recommendation first; each was the recommendation):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| Who can reach the Claude terminal (§8, stage 4b)? | **Only the dashboard's own window:** the window the shortcut opens gets a one-time key; a plain tab keeps every view, and its terminal region says to open the window. | Anything that loads the page (today's token); the window plus a check of each connection's owning process; the window plus the repo folder locked to the user's account. |
| Light look: how deep are the small status marks on the light ground? | **The 4.6:1 shades** (`#007845`, `#905E00`, `#D30013`); the alerts keep their own colors on their dark fills. | 7.6:1 shades; every mark on a dark chip. |
| A ring on the rig diagrams' changed numbers? | **Yes, in both looks.** | No ring (on green, red, orange and cyan rigs the highlighted numbers are lost). |
| With one display, does the window open by itself when the game starts? | **Only on a side display** (`window.with_game` = "side"); on one screen the user opens it with the shortcut. | Always, the main screen too; never by itself. |

**Asked for by the user on 2026-11-28, at about 10:40 AM** (designed the same day; not built):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| The game's actions in the rig reference (§4 item 20) | **Show which actions are bound and which are not, from the game's own files:** "which bindings we do have bound and which ones exist that we have not bound (like ESP and Decoupled, etc) ... pull the available bindings from existing game files so its always updated with the latest patch in the game, thats better than relying on third party websites databases or APIs". | A community site, database or API as the source of the action list. |

**Decided by the user on 2026-11-28, at about 11:15 AM**, on its three questions
([`design/actions/ACTIONS.md`](design/actions/ACTIONS.md) §11):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| After a game patch, who refreshes the list of actions? | **The service, by itself, when it starts:** "i want the service to refresh it by itself and not rely on a claude session running externally". And, a few minutes later: "it only needs to refresh itself when it first starts up, which is a small CPU penalty as it checks to make sure it has latest and correct bindings and all that, which is a good thing i think as part of its start up routine". So it is one step of the start-up and nothing watches while the service runs (§4 item 20). | A session refreshing it in the patch routine, with the page only saying when it is out of date (the recommendation). Also a refresh whenever the build changes while the service runs, which the designer drew first. |
| Which groups are in the list? | **Everything:** "scope i think should be everything honestly". Every named action in every group; on foot, ground vehicles and menus are marked as played on the gamepad and folded away at first. | The pilot's seat in full and the rest only where it touches the stick (the recommendation). |
| Where does it live? | **Inside Find:** "yes agree inside of Find is perfect". | A ninth tab, "Actions". |

They also said of the first captures: "those images look ok".

**Decided by the user on 2026-11-29, at about 5:07 AM**, on the settings pop-up's questions 2
to 4 ([`design/settings/SETTINGS.md`](design/settings/SETTINGS.md), "Questions for the user";
asked by SCBOT-1, recommendation first; each was the recommendation):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| "Landscape" or "Portrait" forced in a window of the other shape | **Drawn smaller and whole**, under the 18 px floor only while forced; the pop-up and a note say so with the percentage. | Full size and scrolled. |
| Should Portrait turn the picture a quarter turn? | **No:** Windows' own display setting turns the display; the page follows the window. | A turned page, with softer text and a pointer that moves sideways. |
| With a layout forced, do `open` and the shortcut make the window that shape on the main screen? | **Yes** (`T059`, after S3). | The window stays landscape unless `--portrait` is typed. |

**Decided by the user on 2026-11-29, at about 5:53 AM**, after an Architect's audit of a community
app the user found, sc-signature (`T060`: MIT, its signature values match the game's files, read
at `f5450ec` and never run; the notes are in `.claude/scbot/notes/T060/`, the verdict in memory
`sc-community-tools`):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| The scan lists' room on Mining with two target ores ([`design/scan/SCAN.md`](design/scan/SCAN.md), asked at about 6:38 AM) | **The readings list stays and the Goal and Refine pair drops** (in portrait with the terminal on, the controls strip too). | The list drops first, so the view stays as today with two or more targets. |
| What to take from sc-signature | **Ideas only, from the game's own data:** the hull-debris and panel scan readings on the Salvage view, and a sorted list of every reading the current mining spot can give on the Mining view. No code borrowed, nothing of it run. Designed by `T062`, built by `T063` after S3 and actions C2. | Also running the app itself (screen reading four times a second, an overlay on the game, key presses, a listener on the home network); taking nothing. |
| Lone rocks and salvage pieces in the scan lists (`T067`'s finding 1, asked at about 12:28 PM) | **Shown now, from the game's records:** a spawn that does not cluster pings its bare signature (one Quantainium rock 3,170, one hull piece 2,000), so the lists carry those rows, marked as read from the game's files. The user has seen lone pings in game (values not given). | Only once such a reading is seen in a ship. |
| A bad `telemetry` setting (`T077`'s finding C, asked shortly before 1:58 PM) | **Off:** a value the reader refuses (`"enabled": "false"`, 0, null, a misspelled key, the block not an object) or a `config.json` that cannot be read or is damaged at the start means the service leaves the game's stream alone, with the reason in `status` and the log. No readings show until the file is fixed. | A refused value takes the default, on, with a warning line in the log. |
| An editor's save racing a click in the settings pop-up (`T081`'s F5, asked shortly before 6:42 PM) | **Accepted and documented:** a save that lands within a few milliseconds of a click (during the rename) can be replaced by the pop-up's write; a person is not expected to hit it. | A Windows-only locked rename through ctypes, a round of its own. |
| The strip in windows 1500 to 1553 px wide (`T093`, answered shortly before 7:57 PM) | **Two rows, the names whole:** the gear keeps 44 px and the place and ship are not cut; the view there is about 69 px shorter, and some views scroll in windows 760 to 1080 px high. | One row down to 1500 px, long names cut. |
| The side monitor's display scaling | **100 %** (1920x1080), the user's plan (answered shortly before 7:57 PM). The page's layouts were designed for that size; the 1500 to 1553 px band does not reach it. | 125 % or more (1536x864 at 125 %). |

**2026-11-30** (eighth session; each asked with AskUserQuestion unless quoted):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| The side monitor's place and scale | **Left of the main screen, portrait, 100 %** (set by the user at about 8:10 AM; Windows' default for it was 150 %). | - |
| Where the window opens | "can we make it so when it starts up it starts on the side screen?": built (`23fbc0f`), confirmed by the user at about 11:24 AM. | - |
| A rotation of the side monitor while the window is open | **Not checked, by the user's choice** (about 11:28 AM): setting portrait just right took a while, and they don't want to change it. Don't ask. | - |
| The strip's rows with a balance shown (6b-C, about 11 AM) | **Two rows below 1800 px wide**, so the place, ship and balance stay whole. | One row from 1554 px, the place cut with an ellipsis. |
| Combat in portrait with the terminal's region and a contract (6b-C, about 11 AM) | **Accepted for now:** the band takes the tally's room and the view drops the tally; look again with 4b-D. | Drop the controls first; a thinner band on Combat. |
| The Claude terminal on in the live settings | "yes you are cleared tgo turn the terminal on in live settings just make sure i have a toggle for it in the settings area" (about 11:26 AM): on once 4b-D is reviewed and on `main`; the switch is S4. | - |
| The terminal's switch (S4, shortly before 11:59 AM) | **On starts a new conversation; off ends it at once, with no confirmation** (the help line says the conversation stays in Claude Code's `/resume` list); **closer spacing below 1200 px high** in the pop-up. | Ask "continue or new" at On; a confirmation before Off (the designer's recommendation). |
| A prompt of its own for the dashboard's Claude | Asked for by the user ("we should probably craft a specific prompt for the dashboard-terminal-claude so it just uses that when it comes up and is ready to go"); `prompts/SCBOT-DASHBOARD.md` (`c9d29b0`). Its three questions: **writes memory and the game plan page when asked**, through the queue's claims; **keeps play notes**; **the guard learns its own label (DASH-N)**, after the panel is on (`T105`). | Answers only; no play notes; the guard as it is. |
| Timing of the in-game checks | "no rush, we can tgest with game running once telemetry and terminal is done and anythijng else": one session once 6b-C, 4b-D and S4 are on `main`. | - |

**2026-12-01** (the ninth and tenth sessions; each asked with AskUserQuestion unless quoted; the
ninth session's earlier choices are in "Where the build stands"):

| Decision | Their answer | What was turned down |
| --- | --- | --- |
| The rig reference's drawings on the side monitor with the terminal on (`T013`'s Q1, about 4 PM) | **Five of the eight sit above their rows** (grip side, base, levers, right module, left module), drawn 12 to 66 % larger, the rows under them in two columns ([`design/rig/PASS.md`](design/rig/PASS.md), D2). | Beside the rows, as built (the base at 0.99x with half its pane empty). |
| Rows that do nothing in the mode, under Mining and Salvage (`T013`'s Q2) | **One line each**, no hint, no tag; a click still shows the row whole (D1), so grip front fits. | Full rows; grip front scrolls by about a row. |
| Unbound buttons on the drawings (`T013`'s Q3; the old question 9's fifth part) | **Keep the dim, dashed numbers** (D3). | Hollow marks without numbers; no mark. |

What "permanent" means, so nobody is surprised later: while the game runs, any program on this PC
can read the stream, not only the dashboard. To undo it, delete the variable
(`reg delete HKCU\Environment /v GRPC_CLIENT_SERVER_ENABLED`) and restart the launcher.

## 16. When it ships

- `dashboard/README.md` for people and `dashboard/CLAUDE.md` for Claude, following the docs
  convention in [`../CLAUDE.md`](../CLAUDE.md). Replace the stubs that sit there now.
- **A "set up on a fresh Windows install" section in `dashboard/README.md`,** complete enough to
  follow with nothing else open. The user's system-refresh kit restores the project folder and
  the tools (Python, Git, Edge, Claude Code) and then only points at this README, so everything
  the dashboard changes outside the repo has to be listed there, in order, each step safe to
  repeat: `python dashboard\scdash.py install` for the logon task, the
  `GRPC_CLIENT_SERVER_ENABLED` variable for telemetry, Claude Code's install command and its
  one-time sign-in, and how to check each one took (`status`). Keep the list true as stages add
  to it. Where a step fetches the repo, it uses `gh repo clone` or the HTTPS address, never an
  SSH one: since 2026-11-27 this PC reaches GitHub only over HTTPS, signed in through the GitHub
  CLI (`gh auth login`, once after a reinstall), and holds no SSH key (the user's instruction).
- [`../CLAUDE.md`](../CLAUDE.md): the folder layout, and a short pointer to this folder.
- `dashboard/THIRD_PARTY_NOTICES`: CSR's copyright line and license text, if its code was used
  (§5), and a pointer to it from `dashboard/README.md`.
- `../README.md`: one line that the repo also holds the dashboard.
- [`../SCBOT.md`](../SCBOT.md): a row in "Where things live", and in "Check the logs"
  that `timeline` and the session records exist and that `plan.json` is updated together with the
  game plan page.
- Memory: the update routine in `game-plan-artifact` gains the `plan.json` step, and
  `sc-dashboard-project` records what was built and measured.
- Turn this file into a short record of what was decided and why, or delete it once
  `dashboard/CLAUDE.md` covers it.

## 17. Out of scope

- Anything that reads or writes the game's memory, draws over the game, or sends it input.
- Reading the screen (OCR) to recover what the log leaves out.
- Anything served beyond this PC, or any account or online feature. (Claude Code in the terminal
  panel talks to Anthropic as it always does; that is the user's own program, not the dashboard.)
- Usage reporting of any kind: the dashboard sends nothing about itself or the user anywhere.
  (Reading the *game's* telemetry stream is in scope: §3, stage 6.)
- A general shell in the page. The terminal panel runs Claude Code and nothing else (§8).
