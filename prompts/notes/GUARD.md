# The crew's setup: what whoever edits `prompts/` or `tools/scbot.py` has to know

Open it before you edit a role prompt, a definition, a settings fragment or the guard: which statements are repeated where and change together (the numbers, the two modes' words, the two sets of headings, who reviews), the labels, the MCP server, and what is still to do with the user.

Moved word for word from `prompts/AGENTS.md (then named for Claude)` as it stood at commit `dce95bd` (2027-01-01), with each folder's notes file under its new name, `AGENTS.md`; what named a model is left out (the user's word of 2027-01-01).

Sections: *The folder*; *What is here*; *What you need to know*; *Still to do with the user*; *Questions waiting for the user*.

## The folder

The prompts and settings sources behind the SCBOT crew: one lead session that is compacted near 75
percent and carries on from its state file, up to twelve sub-agents, and a line on every crew
member's context. The user's own guide is [`SCBOT-README.md`](../SCBOT-README.md); it
has the design, the table of what enforces each limit, and the install steps. This file is for
whoever edits the folder, and for any lead or crew member building in this repo: *How a crew build
is run* has the routine and its traps, *Still to do with the user* the guard's first-install
checklist, and *Questions waiting for the user* the crew's open questions.

## What is here

| File | Read by | Notes |
| --- | --- | --- |
| [`SCBOT-ARCHITECT.md`](../SCBOT-ARCHITECT.md), [`SCBOT-DESIGNER.md`](../SCBOT-DESIGNER.md), [`SCBOT-WORKER.md`](../SCBOT-WORKER.md), [`SCBOT-REVIEWER.md`](../SCBOT-REVIEWER.md) | Claude: a crew member of that role, or a lead the user starts with `@prompts/<file>` | Claude docs, like [`../SCBOT.md`](../../SCBOT.md): they may link to `AGENTS.md` files and to each other. Written in the user's voice. |
| [`SCBOT-DASHBOARD.md`](../SCBOT-DASHBOARD.md) | Claude: the session the dashboard's terminal panel starts, with the file appended to its system prompt (`terminal.brief`) | A Claude doc in the user's voice, read fresh at each start. Not a crew role. Nothing is typed, so the guard knows that session by `SCBOT_SESSION_KIND=dashboard` in its environment, which the panel sets, and labels it DASH (DASH-N from 2026-11-30, T105, to 2026-12-09; see *Labels* below). |
| [`SCBOT-README.md`](../SCBOT-README.md), [`README.md`](../README.md) | The user | Human docs: they follow the README rule and link only to README files. They name the Claude docs without linking to them. |
| [`agents/scbot-architect.md`](../agents/scbot-architect.md), [`agents/scbot-designer.md`](../agents/scbot-designer.md), [`agents/scbot-worker.md`](../agents/scbot-worker.md), [`agents/scbot-reviewer.md`](../agents/scbot-reviewer.md) | Claude Code, once installed | Sub-agent definitions. Sources only: the installed copies are in `.claude/agents/`. |
| `settings/scbot.project-settings.json`, `settings/scbot.user-settings.json` | Claude Code, once merged | Settings fragments. The `_about` key is left out at install. |

The script is [`../tools/scbot.py`](../../tools/scbot.py): the guard that the hooks run, the work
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
  afterward. A missing type runs as the general-purpose type. Claude Code's `sub-agents` page
  now says a changed definition is picked up within seconds, with no restart (read 2026-12-25,
  not seen here).
- **Installing changes Claude Code settings,** which needs the user's OK, and a changed hook
  reaches running sessions within seconds. Install only at a quiet moment.
- **The definitions' bodies are short on purpose.** A sub-agent's system prompt is the
  definition's body, and it tells the agent to read its role prompt first. That keeps one
  source for each role, used the same way by a crew member and by a stand-alone lead. Put role
  guidance in the role prompt, not in the body. The body repeats only the rules that must hold
  before the file has been read.
- **Effort and the missing `Agent` tool are set in the frontmatter.** So is the Architect's
  `model:` line, the one place a model is named; a model named there is a full model ID,
  because an alias can resolve to the parent's version of that family. Do not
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
  the agent and a `State:` line) are in `CREW-MEMBER.md`, in
  the guard's notice at a member's start, and in its text when it sends a report back. The state file's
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
- **The crew model** (the user's word of 2027-01-01): four types, and no model is required for
  a role. Only the Architect's definition keeps a `model:` line; the Designer, the Worker and
  the Reviewer run on the model of the session that starts them. Effort is set in each
  definition. The guard's side of it is `CREW_ROLES` in `../tools/scbot.py`.
- **A flagged request.** A model's safety classifiers can flag a request, most often on
  cybersecurity, harmless work included. Inside a sub-agent Claude Code then does one of two
  things, by the user's choice in `/config` (*Switch models when a message is flagged*): it runs
  the request again on another model, or the sub-agent fails with
  `Agent terminated early due to an API error` and the refusal's text (`model-config`, read
  2026-12-25, not seen here). So a brief that has an Architect design or rule on security code
  is written as properties to hold, as a review brief is (`../SCBOT.md`, *Reviews*; in full in `SCBOT-CREW.md`, *Who reviews*).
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
- **The guard says nothing below a line.** Anthropic's guidance says a token budget shown to
  the model changes how much it spends, so there is no running meter.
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
bindings' in the root `../AGENTS.md` §6.

Questions 1 and 2 were answered on 2026-12-02 (about 4:32 PM, through AskUserQuestion, each the
recommended option): reviews to the Architect by default, a pass that is mostly running things
to a Worker (replaced on 2026-12-04 by the Reviewer: *Who reviews* above), and a typed `/compact`
is not blocked. Both are recorded in
`../dashboard/DECISIONS.md`, BP-5 and BP-3.

- **11. Settled 2026-12-11:** the user said yes to the trim of `../SCBOT.md` ("and yes do optional
  things too"); T016 trimmed it from 752 to 645 lines with a coverage table of every rule, nothing in
  force lost (`.claude/scbot/notes/T016/COVERAGE.md`).
