# `prompts/` — working notes for Claude

The prompts and settings sources behind the SCBOT crew: one lead session that is compacted near 75
percent and carries on from its state file, up to twelve sub-agents, and a line on every crew
member's context. The user's own guide is [`SCBOT-README.md`](SCBOT-README.md); it
has the design, the table of what enforces each limit, and the install steps. This file is for
whoever edits the folder, and for any lead or crew member building in this repo: *How a crew build
is run* has the routine and its traps, *Still to do with the user* the guard's first-install
checklist, and *Questions waiting for the user* the crew's open questions.

## What is here

| File | Read by | Notes |
| --- | --- | --- |
| [`SCBOT-ARCHITECT.md`](SCBOT-ARCHITECT.md), [`SCBOT-DESIGNER.md`](SCBOT-DESIGNER.md), [`SCBOT-WORKER.md`](SCBOT-WORKER.md), [`SCBOT-REVIEWER.md`](SCBOT-REVIEWER.md) | Claude: a crew member of that role, or a lead the user starts with `@prompts/<file>` | Claude docs, like [`../SCBOT.md`](../SCBOT.md): they may link to `CLAUDE.md` files and to each other. Written in the user's voice. |
| [`SCBOT-DASHBOARD.md`](SCBOT-DASHBOARD.md) | Claude: the session the dashboard's terminal panel starts, with the file appended to its system prompt (`terminal.brief`) | A Claude doc in the user's voice, read fresh at each start. Not a crew role. Nothing is typed, so the guard knows that session by `SCBOT_SESSION_KIND=dashboard` in its environment, which the panel sets, and labels it DASH (DASH-N from 2026-11-30, T105, to 2026-12-09; see *Labels* below). |
| [`SCBOT-README.md`](SCBOT-README.md), [`README.md`](README.md) | The user | Human docs: they follow the README rule and link only to README files. They name the Claude docs without linking to them. |
| [`agents/scbot-architect.md`](agents/scbot-architect.md), [`agents/scbot-designer.md`](agents/scbot-designer.md), [`agents/scbot-worker.md`](agents/scbot-worker.md), [`agents/scbot-reviewer.md`](agents/scbot-reviewer.md) | Claude Code, once installed | Sub-agent definitions. Sources only: the installed copies are in `.claude/agents/`. |
| `settings/scbot.project-settings.json`, `settings/scbot.user-settings.json` | Claude Code, once merged | Settings fragments. The `_about` key is left out at install. |

The script is [`../tools/scbot.py`](../tools/scbot.py): the guard that the hooks run, the work
queue, and `install` / `uninstall` / `check` / `status` / `close`. Its tests are
`../tools/test_scbot.py`. Its state, the queue, notes, saved reports and the leads' state files
(`lead/<label>/STATE.md`, with the guard's `SNAPSHOT.md` and `history/` beside it) are under
`.claude/scbot/` in the repo root, git-ignored. Research notes from the design session are in
`.claude/scbot/research/`.

## What you need to know

- **Nothing here is live.** Claude Code reads `.claude/settings.json`, `~/.claude/settings.json`
  and `.claude/agents/`. `python tools/scbot.py install` copies and merges these sources into
  place, and the hooks then call the installed copy of the script at
  `.claude/scbot/bin/scbot.py`, so an edit to `tools/scbot.py` cannot break running sessions.
  After editing the script or a definition, run the tests, then `install --scope project`
  again. `python tools/scbot.py check` fails until the copies match. A session that was
  running during the install picks up the hooks at once, but keeps the sub-agent types and
  definitions it loaded at its start (seen 2026-12-04, 11:30 AM: in a running session
  `scbot-architect` started by its type still ran on the old definition's model, and
  `scbot-reviewer` was "not found"). A changed or new type is live only in sessions started
  afterward. So a session that was running when a role's model changed starts that role by its
  type with the model's alias in the call (`model: "fable"` for the Architect since
  2026-12-25): the call's model wins over the definition's (`sub-agents`), and the guard, new at
  once, takes that alias. A missing type runs as the general-purpose type. Claude Code's
  `sub-agents` page now says a changed definition is picked up within seconds, with no restart
  (read 2026-12-25, not seen here); the alias in the call is right either way.
- **Installing changes Claude Code settings,** which needs the user's OK, and a changed hook
  reaches running sessions within seconds. Install only at a quiet moment.
- **The definitions' bodies are short on purpose.** A sub-agent's system prompt is the
  definition's body, and it tells the agent to read its role prompt first. That keeps one
  source for each role, used the same way by a crew member and by a stand-alone lead. Put role
  guidance in the role prompt, not in the body. The body repeats only the rules that must hold
  before the file has been read.
- **Model, effort and the missing `Agent` tool are set in the frontmatter.** Use full model
  IDs: an alias such as `opus` can resolve to the parent's version of that family. Do not
  suggest `claude --agent scbot-worker` for a stand-alone lead: it replaces the whole system
  prompt and, with `Agent` disallowed, such a session cannot run a crew.
- **The numbers appear in several places and have to change together:** the lead's lines in compact
  mode (60 and 65 the state notice, 70 the hold while its state file is stale, 80 the ceiling,
  65 the level under which a lead's automatic compaction is said as early, and between the hold
  and the ceiling Claude Code's own trigger: a window of 783,000, which compacts near 750,000;
  `WINDOW_MIN` in the script, 750,000, is the smallest window `check` passes),
  the lead's lines in closing mode (60, 80, 90: heads-up, pending closing, and reading closed at
  the line + 10, its hard closing), the
  crew's three steps (25 plan the rest to fit, 40 its pending closing and wrap up, 45 only the
  handoff note and the report, never past 50), a fork refused from 40, twelve running at once,
  and 6,000 characters for a crew member's report. They apply to all four crew types alike.
  They are defaults in `tools/scbot.py`, and they are stated in the four role prompts, the four
  definition bodies, `../SCBOT.md` (*Running a crew*, *Context budget*), `SCBOT-DASHBOARD.md`
  (*Your context*) and `SCBOT-README.md`. The window is in the project settings fragment twice,
  as `autoCompactWindow` and as `CLAUDE_CODE_AUTO_COMPACT_WINDOW`.
  The crew's three steps are worded the same in all nine prompt files (the role prompts and the
  definition bodies speak to "you", `../SCBOT.md` of "a crew member"): keep them so. The
  settings fragment carries the twelve a second time, as `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`. Running at once: 6 until 2026-12-04; 8 until
  2026-12-25; 12 since, each the user's choice. The lines: crew 80 / lead 90 (reading closed at 96, the line + 6) until
  2026-12-04; crew 45 (never past 50) / lead 65 (reading closed at 75, the line + 10) from
  then; lead 80 (reading closed at 90) since 2026-12-06, the crew's unchanged, the user's
  choice. On 2026-12-09 the user chose compaction for the lead instead of a close at a line
  (the plan is `.claude/scbot/notes/T529/PLAN.md`): from that plan's install on, the 60, 80 and
  90 are the lines of a session that cannot compact. That plan put the compaction near 90
  percent (a window of 930,000, the lines 75, 80, 85 and 95, early under 80, `WINDOW_MIN`
  900,000); later the same day the user moved it to near 75 percent, with the lines above.
- **Two modes, and the words for them.** In the guard a top-level session is in compact mode
  (Claude Code will compact it) or in closing mode (its hook environment has
  `DISABLE_AUTO_COMPACT` or `DISABLE_COMPACT` set, so it keeps the closing rule of 2026-12-06).
  The prompts say "a session that compacts" and "a session that cannot compact", and the guard's
  start notice carries the words "this session compacts" or "this session cannot compact".
  `../SCBOT.md` (*Context budget*) and `SCBOT-DASHBOARD.md` (*Your context*) tell a session to
  look for those words: keep the three in step. A session that was running at the install that
  switched compaction on stays in closing mode until it ends, because environment values reach
  a session only at its start.
- **Two sets of headings are stated in several places.** The handoff note's (`HANDOFF.md`: Asked,
  Done, Files touched, Tests, Left, Next step, Questions, Tried, did not work, under a line with
  the agent and a `State:` line) are in the four role prompts, word for word the same, in
  `../SCBOT.md` in short, and in the guard's text when it sends a report back. The state file's
  (`STATE.md`: Open requests, The user's decisions this stretch, Questions waiting on the user,
  Crew in flight, Came back, not handled yet, Committed this stretch, Next, Tried, did not work)
  are in `../SCBOT.md` and in the guard's notices. Change them together.
- **A few preferences are restated in the role prompts** because a crew member acts on them:
  the complete result, whose decision a layout is, nothing personal in a tracked file, source
  and license for community code, and the profile-copy rule. Their home is `../SCBOT.md`,
  *How I work*. When one changes there, change it in every role prompt that restates it, in the
  same commit. All four role prompts restate them, each in the form its role acts on.
  `SCBOT-DASHBOARD.md` restates the ones a quick answer runs into (*What I prefer, in short*):
  change it there too.
- **Say what the guard does as "when installed".** Until the user has run the install, every
  limit is an instruction. `../SCBOT.md` and the four role prompts each have an *Until the
  guard is installed* part, and the guide has *Before the install*: keep the six in step, and
  keep every command they name true of the script.
- **Who reviews:** anything built or drawn goes to a Reviewer: a build against its plan and
  brief, a mockup against its design brief, the confirming run after a fix round, and the
  mutation run. A plan, or research a plan rests on, goes to a second Architect. The user's
  rule since 2026-12-04. It is stated in `../SCBOT.md` (*Running a crew*), the four role
  prompts, the descriptions of the four definitions and the guide. Until
  2026-11-28 Workers ran every review here; from then until 2026-12-04 the Architect did by
  default, and a Worker took the passes that were mostly running things (a mutation run, the
  confirming run after a fix round).
- **The crew model:** four types, all at xhigh. The Architect runs on Fable 5.2
  (`claude-fable-5-2`), the user's rule since 2026-12-25 ("update the prompts we have for
  architects so they use the latest fable model at xhigh", task T1181). The Designer, the Worker
  and the Reviewer run on Opus 5.6 (`claude-opus-5-6`), the user's rule since 2026-12-21 ("only
  use latest opus-5-6", task T1093), and so do SCBOT orchestrator sessions, at xhigh too. The
  user's reason for this split when they made it on 2026-12-04: "this way architect can
  focus on design and research and correct implementation using fable-5-2 and come up with the
  plan outputs etc that SCBOT's workers and reviewers can do using opus". Before: on 2026-11-28 two
  types, the Architect on Fable 5.2 and the Worker on Opus 5.5; from 2026-11-29 both on Opus
  5.5, with Fable 5.2 only when the user asked for it by name; from 2026-12-04 four types, the
  Architect on Fable 5.2 and the Designer, the Worker and the Reviewer on Opus 5.5
  (`claude-opus-5-5`); from 2026-12-21 to 2026-12-25 all four on Opus 5.6. Another model for a
  role runs only on the user's word, for one task, as the
  general-purpose type with the model named in the call, because the guard holds the four crew
  types to their model; the lead then puts the type-based rules (the Architect's and the
  Designer's fence against the implementation, the Reviewer's fence against any edit in the
  repo, the report's length) in the brief by hand. It is stated in `../SCBOT.md` (*Which
  model*, *How I work*, *Running a crew*, *Until the guard is installed*), the four role
  prompts, the four definitions (frontmatter and description), the guide, root `../CLAUDE.md`
  (*Crew prompts*) and `CREW_ROLES` in `../tools/scbot.py`: change them together. `python
  tools/scbot.py check` fails when a definition's `model:` line, source or installed copy,
  differs from `CREW_ROLES` (since 2026-11-29), and when a type of `CREW_ROLES` has no
  definition in `prompts/agents/` (since 2026-12-04, review T245). `python tools/test_scbot.py`
  fails when a definition in `prompts/agents/` names another model than `CREW_ROLES`
  (`CrewModels.test_the_repos_own_definitions_name_the_models_crew_roles_gives`, since T1093).
- **A flagged request on Fable 5.2.** Its safety classifiers can flag a request, most often on
  cybersecurity, harmless work included. Inside a sub-agent Claude Code then does one of two
  things, by the user's choice in `/config` (*Switch models when a message is flagged*): it runs
  the request again on an older model (Opus 4.8 for cybersecurity), or the sub-agent fails with
  `Agent terminated early due to an API error` and the refusal's text (`model-config`, read
  2026-12-25, not seen here). So a brief that has an Architect design or rule on security code
  is written as properties to hold, as a review brief is (`../SCBOT.md`, *Who reviews*).
- **A crew member never commits, pushes or stages; a stand-alone lead commits and pushes.**
  For a crew member the role prompt wins over the lead-only habits in `../SCBOT.md`.
- **Dated state lives in two places:** the guide's *What is tested, and what is only
  documented*, and the list below. Whoever runs the first install updates both.
- **The guard fails open and never ends an agent.** It only refuses a new tool call, with the
  reason. Keep both properties: the user's rule is that a sub-agent is never halted in the
  middle of its work, and a guard that failed closed would freeze every session at once. Every
  refusal has a way out that needs no reading: the hold at 70 percent opens on a write of the
  state file, and the gate after a compaction on two reads, which stay open.
- **Labels.** One SCBOT session at a time, called just `SCBOT` (the user's word of 2026-12-09,
  task T556): a top-level session is labeled plain `SCBOT`, and only a second one live beside
  it, started by mistake, gets a number, the lowest free from 2 (`SCBOT-2`), with the warning
  (`ONE_SESSION`); no session is ever refused (`label_for`, `assign_label`). A stand-alone role
  session, its first prompt `@prompts/SCBOT-<ROLE>.md`, is labeled by its role, `ARCHITECT`,
  `DESIGNER`, `WORKER` or `REVIEWER` (`WORKER-2` beside a live `WORKER`), and is neither warned
  nor counted as a rival (`ROLE_SERIES`, `series_of`, `scbot_rivals`; the user's word of
  2026-12-09, task T557). A start cannot see the prompt, so a new session (not the dashboard's)
  starts with an SCBOT label and is settled at its first prompt (`settle_session`): its label,
  the warning, and the state file's notice, which therefore come with that prompt, not the
  start. A session whose first prompt names no prompt file counts as SCBOT. Until then every label was numbered from 1 (`SCBOT-1`, `DASH-1`);
  a record that holds one keeps it and still reads, closes and hands over its claims by it. A
  plain-labeled start with no state file of its own is pointed at the newest
  `lead/<series>-N/STATE.md` another session wrote (`numbered_state_notice`; never for a
  numbered label). The dashboard's terminal session has a series of its own, `DASH`, and
  `DASH-2` beside a live one (`DASHBOARD_KIND` and `supersede_dashboards` in `../tools/scbot.py`, since 2026-11-30): its
  record has `kind` "dashboard" and `prompt_file` "SCBOT-DASHBOARD.md" (a typed `@SCBOT.md` as
  its first prompt replaces it), other sessions' start notices list it apart, and its start
  closes every other live dashboard record as `close --force` does, never looking at the crew
  (claims handed over, the note "superseded by a new dashboard conversation", `superseded_by`;
  under the state lock, each record read afresh), because the panel ends Claude through a job
  object and `SessionEnd` never runs. That close is an inference, so a superseded record whose
  own conversation shows it is running (a prompt, or a start) is open again
  (`reopen_superseded`, review T128 finding 1): a `claude` started inside the dashboard's
  session inherits the variable, and the guard cannot tell it from the panel. A close of its
  own stays. The signal is the variable
  `SCBOT_SESSION_KIND=dashboard` in the program's environment, which the panel always sets
  (`child_environment` in `dashboard/scdash/terminal.py`, every other spelling removed). Not `session_title`:
  any session can be named "Dashboard". `check` fails when a settings file sets the variable.
- **The guard says nothing below a line.** Anthropic's guide for Fable 5.2 says a token budget
  shown to the model changes how much it spends, so there is no running meter.
- **The role prompts hold standing guidance only,** like `SCBOT.md`: no current state, and a
  reason with every rule. When the user states a new standing preference, it goes in `SCBOT.md`
  and memory first, and into a role prompt only if a crew member has to act on it.
- **These files are public.** Nothing personal: no name, handle, e-mail, PC name, account
  detail or path under the user's profile. `~/.claude/` is fine as a generic path.
- **One MCP server is registered for this folder: `sc-cargodeck`** (2026-12-17, the user's ask;
  the primary trade source by the user's word the same morning, `SCBOT.md` *Trade prices and
  routes*), SC CargoDeck's own, at `https://sccargodeck.com/mcp`: streamable HTTP, stateless, read-only, no
  login, ten tools (`find_trade_routes`, `get_commodity_prices`, `search_stations`,
  `search_ships`, `search_blueprints`, `search_items`, `get_mining_info`,
  `get_cargodeck_status`, `search`, `fetch`) [seen, its server card and `tools/list`]. Registered
  with `claude mcp add --transport http --scope local sc-cargodeck https://sccargodeck.com/mcp`,
  which writes `~/.claude.json` under this folder's path, not a tracked file: a project
  `.mcp.json` would ask every client, the panel's included, to approve it. Every session started
  here after that has it (crew members and the dashboard's terminal session too, which runs in
  the repo root); a session already running does not. After a reinstall, run the command again;
  `claude mcp get sc-cargodeck` says whether it connects. The guard has no rule about MCP tools.
  `tools/trade.py routes` asks it too, through the one POST `tools/sctrade/fetch.py` may send
  (`find_trade_routes`, plan T938 R-K, since `014d288`).

## How a crew build is run

How a lead and its crew take a piece of building from brief to `main` in this repo, and the traps
the dashboard's build met on the way. It was the dashboard plan's "How the build is run" until
2026-12-02; that text is in the repo's history (tag `dashboard-build-plans`), and this is
its live part. The crew's rules themselves are not restated: they are in `../SCBOT.md` ("Running a
crew", "Context budget", "Other sessions", "Leaving things for the next session") and the four
role prompts.

- **One piece, one fresh builder, then the lead's checks, then a reviewer that tries to break it,
  then the fix round, the reviewer's confirmation by running, and one commit, pushed at once.**
  Every review of the dashboard's build found real faults the tests had missed. The review, the
  confirmation and any mutation run go to a Reviewer, and a review of the plan itself to a
  second Architect (*Who reviews* above).
- **A review returns its findings in its final report.** The harness refuses a sub-agent's
  `REPORT.md`, and its `FINDINGS.md` too (seen 2026-12-04: "Subagents should return findings as
  text, not write report files"), so a reviewer keeps its working files in its notes folder and
  its scratchpad and puts the findings in the report, which the guard saves under
  `.claude/scbot/reports/<session>/`. A report over the limit is saved whole beside it
  (`<agent>.full.md`) before the guard asks for the short one.
- **A fix round goes to a fresh builder once the old one is past its pending closing, 40 % of its
  context.** Seen on 2026-11-28, when the line was 80 % and the rule was "past about 60 %": three
  builders at 66, 70 and 88 % after two or three rounds each.
- **The lead tests exactly what it is about to commit.** Stage the files by path, then `git
  checkout-index --prefix=<scratch>/ -a` exports the staged tree to a scratch folder outside the
  repo, and the suite runs there. A reviewer gets the same kind of frozen copy. A patch that passed
  in its worktree is run again on `main` before its commit: settings S1 passed in its worktree and
  failed a pixel test twice on `main` (2026-11-29).
- **Builders whose files overlap work in git worktrees** under `.claude/worktrees/`, made from the
  repo root with `git worktree add .claude/worktrees/<task> -b <task> main`. The Agent tool's own
  worktree isolation refuses this repo (it compares the path with a lower-case `c:` against git's
  upper-case `C:`): start the builder without isolation and give it the worktree's path. The
  builder leaves its work uncommitted and writes `changes.patch` into its notes folder.
  - When `main` has moved, bring the worktree up with `git merge --ff-only main` and merge the
    builder's files three ways, file by file, against the commit it started from. `merge3.py` in
    `.claude/scbot/notes/T050/` works on LF text and writes the files back with CRLF: `git
    merge-file` on the CRLF copies against LF blobs made each file one whole conflict.
  - Under `core.autocrlf` a patch once wrote `rig.json` with the wrong line endings: run its
    generator again.
  - To land a worktree's work, or freeze it for a reviewer, copy its changed files over (they are the
    bytes that were tested) rather than `git apply` its patch outside a repo: on 2026-12-05 that wrote a
    new file pinned to LF in `.gitattributes` with CRLF, which a byte check would have failed on. Staged
    blobs are LF under `core.autocrlf`, so compare a staged file with a tested copy with line endings
    normalized.
  - A worktree holds its own copy of `MOZA.xml`. Under a folder whose name starts with a dot the
    game did not list it (seen once: root `reference/ISSUES.md` item 27).
  - Remove a worktree and its branch once its patch is on `main`. `git worktree remove` needs
    `--force` when the worktree still holds changes: use it once the work is confirmed on `main`.
    Since 2026-12-02 cleaning up after the crew needs no approval, the user's word (`../SCBOT.md`,
    "What needs no approval, and what does"); until then it waited for their OK.
- **The lead's scratchpad is shared by its whole crew, so each crew member works under
  `<scratchpad>/<task id>/` only, and deletes only a folder it made.** Seen on 2026-12-03: two
  Workers both used `<scratchpad>/mut` and `<scratchpad>/export`, one `rmtree`d the other's export
  in the middle of its mutation run, and the run broke after 7 of 20 mutations. Say it in every
  brief that has a crew member write scratch files.
- **Edit files with the Edit and Write tools.** A Bash heredoc in this harness altered
  backslashes, and Python's `read_text()` with `write_text()` turned two CRLF files to LF (seen by
  builders on 2026-11-29). A script that rewrites a file reads it with `newline=""`, or as bytes.
- **The privacy scan before every push** is `python dashboard/data/handoff/privscan2.py <repo root>
  [subfolder ...]`, a local helper in a git-ignored folder. It searches the files git would publish
  for the user's handle, ids, addresses, profile paths and e-mail addresses, learned from the local
  logs, and exits with 1 on any hit, so a commit chained after it with `&&` stops. Run on an export
  or a worktree, it needs `PRIVSCAN_LIVE` set to the game's `LIVE` folder, or it learns no names
  and is blind. Name the subfolders a commit touches. It leaves out only a PNG's image data (since
  T141's fix round), so a scan of the whole root is clean; text inside an APNG frame's image data
  is not caught, on purpose.
- **Unfinished work can be snapshotted while agents run** (the user asked that nothing be lost):
  `dashboard/data/handoff/wip_snapshot.ps1`, a local helper, builds a commit from the working tree
  with a temporary index, leaving the tree and the real index alone, and pushes it to the branch
  `wip-dashboard`, only after the scan finds nothing. Delete the branch again each time everything
  on it is on `main`.
- **Files that do not overlap are not the only clash.** A task that loads the PC on purpose (a CPU
  load generator, many copies of a test at once) runs alone, never beside a crew member's browser
  tests: on 2026-12-07 T436's burners held the CPU at 100 % and T407's browser set-up timed out twice
  until the lead paused them. Say in such a brief when its load may run, and hold it while the user
  plays.
- **A restart of the live service while the game runs leaves the dashboard window without an owner.**
  The new instance did not open the window, so it does not close it at the game's exit. Since T452
  (DECISIONS TL-13) it still closes it at the RSI Launcher's exit: that close finds the window by its
  profile folder (before T452 it closed nothing then either: seen 2026-12-07, 7:31 PM, "the service
  has no window of its own open, so nothing is closed"). Only the game's own close, a few minutes
  after the game exits while the launcher stays open, is lost for that run: tell the user when that
  matters.
- **What the tenth session did with unreviewed work at its close:** `T145`'s fix was built but not
  yet reviewed, so the lead kept it only on the branch `wip-dashboard` and put the main tree back to
  `main`, so that a restart of the dashboard's live service (which runs the code on disk) would never
  run unreviewed code. The fix was reviewed, fixed and committed in the next session (2026-12-02).
- **The dashboard's live service runs the code that is on disk, through the logon task.** After a
  commit that changes the service: `python dashboard/scdash.py stop`, then `start`, which goes
  through the task; the open page reloads itself. The user's standing word (2026-12-01): restart it
  without asking, even while it runs (the game or the panel's Claude included); read `status` on its
  own first and tell the user afterwards what was running, since a stop ends the panel's
  conversation (it stays in `/resume`, and the page offers it again). A change to page files only
  (`web/`) needs no restart: the service reads them from disk on each request. While the main tree
  holds an unfinished `service.py`, run the service from an export of `main` in a scratch folder
  (`scdash.py start --data <repo>/dashboard/data --live <LIVE>` from there, which starts it
  directly); it holds the data folder's lock, so the task's relaunch every five minutes should exit
  at once (the life cycle in `../dashboard/CLAUDE.md`, step 2) **[verify: not tried]**. Since T452
  such an instance, with the default profile, also finds the user's dashboard window by that profile
  folder and asks it to close at the RSI Launcher's exit, though it never opened it (DECISIONS TL-13,
  plan case 22): so unreviewed code is not run that way while that window is open.
- **The dashboard's suite uses temporary folders and free ports and never touches port 47826, the
  live data folder or the real Task Scheduler,** so it cannot disturb the live service or its
  data. It may run while the user plays (*While the game runs* below). The routine
  (the user, 2026-11-30): for a small change, the test files it touches; the whole suite, `python
  dashboard/tests/run_parallel.py`, before any stage or fix round goes onto `main` (1,913 tests in
  363 s at `-j 8` on 2026-12-01; `../dashboard/CLAUDE.md`, "Running", has the rest). SC Guide's
  tests are `python -m unittest discover -s tools -p "test_guide*.py"` (the app's browser tests
  among them skip while the game runs).
- **Browser tests and the guard** (T347, plan T350; the user, 2026-12-05: fix first, then
  re-enable, "it is important that we make sure it looks right on screen"). On 2026-12-05 the
  dashboard's headless test browsers locked the user's Windows account 13 times, because Chromium on
  a fresh profile checks whether the Windows password is blank by trying a sign-in with an empty one
  (129 failed logons, T345). Since the fix, proven on 2026-12-05 (T350 stage P), browser tests run
  by default; any value of `SCDASH_BROWSER_TESTS` but empty and `1` switches them off, and a report
  says when that was used (`../dashboard/CLAUDE.md`, "Running", has the rest).
  - Every headless browser, in a test, a capture script or a tool, starts through
    `../tools/headless.py` (or `test_page_browser.Edge`, which does), never through a command line
    of your own. The helper prepares the profile so the browser tries no sign-in, and starts
    nothing unless the account's bad-password count is 0. It starts every browser without Windows' `__COMPAT_LAYER`, under which Edge relaunches itself
    (T475). `CanaryEnded` (a `GuardUnavailable`) comes with a count of 0 and no latch: it is not the
    guard firing. The canary's started process ended inside its hold, so nothing was proven; the crew
    member reports the error's text (pid, exit code, when it ended), and the lead looks for what made
    the browser end or start itself again.
  - No older capture or probe script is run as it is: the old ones stop at their first line and say
    why, and one that is needed again is moved onto the helper first.
  - In a tree without `../tools/headless.py` (a branch, worktree or copy from before commit
    `c4b62e1`), nothing that starts a browser is run, the whole suite included: there the suite
    starts unprepared browsers ten at a time, as on Dec 5 (from before T349's gate, or with
    `SCDASH_BROWSER_TESTS=1` set).
  - **If the count is not 0 and there is no latch** (`GuardUnavailable` says so): an earlier failed
    sign-in is still counted, from whatever source. Nothing is broken and nothing starts. The crew
    member reports it; the lead tells the user that browser tests wait for their next good sign-in
    (locking and unlocking the PC once does it), and starts nothing until
    `python tools/headless.py status` shows 0.
  - **If the guard fires** (`GuardTripped` anywhere, or the latch
    `%LOCALAPPDATA%\scdash\testbrowser\TRIPPED.json` exists):
    1. A crew member stops all browser work, starts nothing again, and reports to its lead with the
       latch file's text and `python tools/headless.py status`.
    2. The lead tells the user at once: one failed sign-in was counted (the count is in the latch),
       which is not a lockout; no test or tool browser will start until they say so.
    3. The lead opens a task for an Architect with the latch, the browsers' file versions and the
       last runs' logs. The causes, most likely first: the browser's own cache race, a single
       failure while the fix works (its sign: one step up, and the test profiles' `Local State`
       show the browser's own write-back, not the seed, so the seed answered the first check and the
       browser's cache a later one); the user's own Edge or Chrome, or the dashboard's window,
       rechecking once, after a Windows password change or on a new profile (ask the user); the
       user's own mistyped password at that minute (ask the user); a launch outside the helper (a
       script with its own command line, a tree without the helper); a browser update that changed
       the check (then the next `prove` fails too).
    4. Nobody deletes `TRIPPED.json` except on the user's word: after "that was me", or after the
       cause is found. The first launch afterwards is `python tools/headless.py prove`, which itself
       needs the count at 0.
- **While the game runs** (the user's rule since 2026-12-10, eased on 2026-12-13, `SCBOT.md` *How I
  work*): VS Code and Claude may stay open while the user plays (from 2026-12-10 to 2026-12-13 the
  user closed them), but nothing heavy runs until the user quits: no test suite, no mutation run,
  no browser, no reference generator and no `Data.p4k` read. Reading, small edits, commits and light
  crew work are fine. The PC lost power under game load three times
  in two days, twice while crew suites ran beside the game. From 2026-12-05 to 2026-12-10 the
  opposite held: crew members ran suites, mutation runs, browser runs and `Data.p4k` reads whether
  or not `StarCitizen.exe` was running ("your work takes priority"). History:
  the older limits went on 2026-11-28 with the 64 GB; from 2026-12-02, after the user felt lag
  while adjusting the mining laser's power during three crew test runs, a crew member only read and
  edited while the game ran; and on 2026-12-05 a long run also had to watch for the game and stop,
  because a check before each run had let two runs overlap it. Renders stay headless: a visible
  window can take the focus from the game.
- **Reports and meters.** The guard saves every final report under
  `.claude/scbot/reports/<session>/`; `python tools/scbot.py status --session SCBOT` and `meter`
  print how full each context is.
- **Earlier agents' scripts, to read before writing new ones** (all git-ignored):
  `dashboard/data/handoff/review/` (the request-guard and front-end attacks, the hostile-line and
  privacy probes of stage 2), `dashboard/data/handoff/session3/` and `session4/` (per piece:
  capture scripts, mutation runs, probes; `session4/views/cap.py` captures any view from a test
  instance), and each crew member's folder in `.claude/scbot/notes/` (C1's captures:
  `T004/fix1/scripts/cap_fix1.py`).
- **Read the clock before writing a time.** The dashboard's fourth session wrote four times from
  memory and had to correct each.
- **The user's decisions are put to them as questions with a recommendation,** and recorded where
  the work keeps its decisions (the dashboard's in `../dashboard/DECISIONS.md`). A rule from the
  docs is not a fact until someone has seen it: the joystick-order check was built on one, raised a
  false alarm with the user in the pilot seat, and was corrected the same hour.
- **A Read of any file under a `dashboard/` folder loads that folder's `dashboard/CLAUDE.md` into the
  reader's context (about 40k tokens), once per folder** (Dec 7-8: TR2's first Worker lost a fifth of
  its budget to a Read of a mockup file in the main checkout, and stopped at its line with the stage
  half done; TR2 then took five Workers). Briefs say: read in the worktree only, the main checkout's
  `dashboard/` with `grep` and `sed -n`, big files in parts, and test output summarized with `grep`,
  never printed whole (another Worker lost about 90 KB to one run's subtest failures). A lead edits
  files under `dashboard/` with a byte-level script, not the Edit tool, which needs a Read first.
- **A stage the plan sizes as one Worker often needs two or three.** Split it in the brief into parts
  with no shared file that run side by side in one worktree (TR2's parts A and B), and put every model
  key the design draws in the model stage, not the page stage (TR2 needed T456 mid-stage).
- **A restart of VS Code ends the crew's background runs, not their transcripts** (Dec 8, about
  10:20 AM): message each crew member to resume; it checks its runs and starts the killed ones again.
  A reviewer's whole suite then runs a second time, so allow for it.

## Still to do with the user

- **The guard's first-install checklist** (moved here on 2026-12-02). The guard is installed and its fixes are live (first
  installed on 2026-11-28, installed again with the user's OK at 5:03 AM on 2026-12-01, and at 11:29 AM on 2026-12-04 with the four crew types). Still to
  walk with the user: the twelve steps in `SCBOT-README.md`, "After the install: the first-install
  checklist", and then record what was seen in that file's "What is tested, and what is only
  documented". **The way out if a hook ever blocks everything:** `python tools/scbot.py
  uninstall`, from a plain terminal in the repo root. Until the guard of
  plan T529 is installed, automatic compaction is off in every project of the user's (the
  install of 2026-12-04). That plan's install turns it on in this project only, near 90 percent
  (near 75 percent from the install after the user moved the point, later on 2026-12-09),
  and leaves it off in the others (the user's answer of 2026-12-09); the guard runs only in this
  one.
- **The first compactions' record** (plan T529). Early in the first session started after that
  install, the user types `/compact` once (their answer of 2026-12-09). Record in
  `SCBOT-README.md`, "What is tested, and what is only documented", what `python tools/scbot.py
  status --session SCBOT` then showed: which of the three hooks fired (`PreCompact`,
  `PostCompact`, `SessionStart` with source `compact`), the tokens before and after, and the
  gate opening after the two reads. Then the same for the first automatic one: the tokens it
  came at, which the documentation implies is near 750,000 with the window at 783,000 (near
  897,000 under the first install's 930,000).

## Questions waiting for the user

The crew's open questions, moved here on 2026-12-02 with their numbers kept. Each goes to the user with AskUserQuestion when it is asked, the
recommendation first; an answered one goes into the place its answer changes, and out of this list.
The dashboard's open questions are in `../dashboard/DECISIONS.md` §13 (none since 2026-12-02), the
bindings' in the root `../CLAUDE.md` §6.

Questions 1 and 2 were answered on 2026-12-02 (about 4:32 PM, through AskUserQuestion, each the
recommended option): reviews to the Architect by default, a pass that is mostly running things
to a Worker (replaced on 2026-12-04 by the Reviewer: *Who reviews* above), and a typed `/compact`
is not blocked. Both are recorded in
`../dashboard/DECISIONS.md`, BP-5 and BP-3.

- **11. Settled 2026-12-11:** the user said yes to the trim of `../SCBOT.md` ("and yes do optional
  things too"); T016 trimmed it from 752 to 645 lines with a coverage table of every rule, nothing in
  force lost (`.claude/scbot/notes/T016/COVERAGE.md`).

## What Claude Code does that this design leans on

Read in the official documentation on 2026-11-28 (`https://code.claude.com/docs/en/`, the page
named in each line). The guard has been installed since 2026-11-28 (installed again on 2026-12-01 and 2026-12-04),
but the first-install checklist in `SCBOT-README.md` has not been walked with the user (*Still to do
with the user* above), so a line here counts as seen working only where it says so.

- **Compaction** (read on 2026-12-09, each page named; the quotes are in
  `.claude/scbot/notes/T529/NOTES.md`, the plan in `PLAN.md` beside it).
  - Nothing gives the model a way to start a compaction: it starts from a typed `/compact`, the
    automatic trigger, idle compaction or the rewind menu (`context-window`, `hooks`,
    `env-vars` describe no other way; that none exists is inferred).
  - The automatic trigger sits about 33,000 tokens under the auto-compact window, and the
    default window on native 1M models is 400,000 (`model-config`). The window is
    `autoCompactWindow` in a settings file, or `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, which wins
    over the setting (`model-config`, `env-vars`). Seen here once: an automatic compaction at
    968,258 tokens on 2026-11-27, with a 1M window.
  - `DISABLE_AUTO_COMPACT=1` switches automatic and idle compaction off and overrides
    `autoCompactEnabled` (`env-vars`); `autoCompactEnabled` and `idleCompaction` are keys of any
    settings file (`settings-reference`).
  - Sub-agents compact automatically too, at the same window; a definition's
    `autoCompactWindow` can only make one compact earlier, and no documented switch turns it
    off for sub-agents only (`sub-agents`). A crew member is held at 45 percent, far below it.
  - When the main conversation compacts, background sub-agents keep running, their
    transcripts are separate files, and their results arrive as completion notices in a later
    turn (`context-window`, `sub-agents`). What happens to a notice that lands while the summary
    is being made is not documented, which is why every report is saved by the guard's own hook.
  - `PreCompact` (matcher `manual` or `auto`) can block. Blocking a proactive compaction skips
    it; blocking one triggered by a context-limit error lets the error surface and the request
    fails. On exit 0 its plain stdout becomes instructions for the summary. `PostCompact` gets
    the trigger and the summary and decides nothing. `SessionStart` then runs with source
    `compact`, and its output is added to the compacted context. Hook context is capped at
    10,000 characters (`hooks`, `context-window`).
  - After a compaction the root `CLAUDE.md` and the memory index are loaded again, and up to
    five recently changed files are read again, one over 5,000 tokens as a path only
    (`context-window`). So `SCBOT.md` does not come back by itself.
  - Settings files are watched, and most edits reach a running session, hooks included
    (`settings`); environment values reach it only at its next start (seen, in the install's
    own message; not in the pages read). Whether `autoCompactEnabled` is read live is not known.
  - Seen on this PC (12 cases, Claude Code 2.1.334): a compaction is one entry in the same
    transcript, `{"type":"system","subtype":"compact_boundary","compactMetadata":{"trigger":...,
    "preTokens":N,"postTokens":N}}`, then a `user` entry with `isCompactSummary`, and no
    `assistant` entry until the next reply. So the newest usage figure in the file is the one
    from before the compaction until the first reply after it.
- `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` (default 20) and
  `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1` (`sub-agents`). Resuming a finished sub-agent takes
  a slot without the limit being checked, which is why the guard checks it too.
- Every sub-agent loses `AskUserQuestion`, and a background sub-agent keeps `SendMessage`
  (`sub-agents`, *Available tools*). So a sub-agent's question travels through its lead.
- Hooks get `session_id`, `transcript_path`, and inside a sub-agent `agent_id` and
  `agent_type`, but no context figure (`hooks`). The status line does get one, but the VS Code
  panel has no status line. The guard reads the transcript instead:
  `<project>/<session>.jsonl`, and `<project>/<session>/subagents/agent-<id>.jsonl` for a
  sub-agent. That format is internal. Seen on this PC with Claude Code 2.1.332: the newest
  `assistant` entry has `message.usage` and `message.model`. Seen on 2026-11-28 in the live
  guard's log: at the first tool call of every session and sub-agent the file holds the prompt,
  its attachments and the request (often over 700 KB) and no `assistant` entry yet, because the
  reply reaches the file after the hook has run. So "no reply and no tool result yet" is the
  start state, not a fault (`turn_written`); until then a no-usage file over 300 KB was called
  unreadable, and every first call warned that the limits were off. The start state lasts at
  most `NO_REPLY_GRACE` (60 s) from the actor's first tool call (`held_to_grace`, a
  `.noreply` marker beside its state), so a format the guard cannot read is still said.
  The reply reaches the file at about the moment the hook runs. Seen twice (2026-11-29, and
  2026-12-06 for two sub-agents in the same second): a first call warned that the limits were
  off, with "no usage", on a transcript the guard reads well at every state the file can stand
  in (task T378). Inferred (strongly): the reply landed between the guard's two reads, so the
  usage read found nothing and the finished-turn read found the reply. Since then both
  reads stop at one size, taken once (`measure_path`): a first call either sees the reply or
  is in the start state, and "no usage" with a finished turn in the same bytes is still
  a fault, at any call. A later call cannot hit this: an earlier reply's usage is already in
  the file.
- Fable models and Opus 4.7 and later have a 1M window (`model-config`). The window is not in
  the transcript, so the script has a table (`window_for`). Update it for a new model. The
  guard corrects the table only when one conversation grows past it (three rising readings in
  one transcript); until 2026-11-28 three odd readings in three transcripts were enough.
- A hook inherits Claude Code's environment (`hooks`, read 2026-11-30: "A hook process inherits
  the parent environment, apart from the `OTEL_*` exporter variables ... and, when
  `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` is set to `1`, the variables it strips"), which is how the
  panel's `SCBOT_SESSION_KIND` and a settings file's `SCBOT_*` values reach the guard.
  `SessionStart`'s `session_title` is the custom title, `--name` included (same page), so with
  `SCBOT_TITLE=1` the guard leaves the panel's "Dashboard".
- `SubagentStart` can add context to a sub-agent and `SessionStart` to a session. `PreToolUse`
  can deny with a reason. It runs before the tool, so it cannot know whether a write will
  succeed: a sub-agent at its cap may read a file it made a write call on only once the file
  has changed since that call (`note_written`, `is_own_path`); until 2026-11-28 a failed Edit
  was enough. A path with a control character or a line separator in it is not recorded.
- Read and Write take `/c/...` and `~/...` as well as `c:/...` (seen 2026-11-28).
  `fold_path` spells a path that way for `repo_path` and `abs_path`; before, the Architect's
  fence took `/c/<repo>/MOZA.xml` to be outside the repo. `SubagentStop` and a `PreToolUse` on `SubagentHandback` see the
  final report (`hooks`).
- `EndConversation` is not offered in the VS Code panel and is not for this (`tools-reference`),
  so a closed session is one whose prompts the guard refuses.
- A fork inherits its parent's whole conversation (`sub-agents`), so the guard refuses one once
  the lead is 40 percent full.
- Sessions on one PC can list and message each other (`cross-session-messaging`). A message
  from a peer is never the user's approval.
