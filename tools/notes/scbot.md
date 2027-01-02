# `scbot.py`: the SCBOT crew guard

The hooks' script, the work queue and the installer: the lead's compaction, the hold, the gate, the crew's handoff, the queue's claim rules and the session labels.

Moved word for word out of the always-loaded notes of `tools/` as commit `dce95bd` had them (2027-01-01), so that those stay small. A date in it is the date of the fact. A bare file name in it (`README.md`, `BENCH.md`) is a file of `tools/`; only the targets of relative links were rewritten for this folder.

Sections:
- What it is, and its two properties
- The lead compacts instead of closing
- The queue's overlap rule
- Labels, a stand-alone role session, `--help`

## What it is, and its two properties

- **`scbot.py` is the SCBOT crew guard** ([`../prompts/AGENTS.md`](../../prompts/AGENTS.md)):
  the script Claude Code's hooks run (`hook`), the work queue (`queue`), and `install` /
  `uninstall` / `check` / `status` / `meter` / `crew` / `close`. Standard library only.
  The hooks call an installed copy under `.claude/scbot/bin/`, so after any edit run
  `python tools/test_scbot.py` and then `python tools/scbot.py install --scope project`
  (a Claude Code settings change: the user's OK first). It must keep two properties: it
  fails open, and it only ever refuses a new tool call, never ends an agent.
  `test_scbot.py` runs entirely in temporary folders.

## The lead compacts instead of closing

  **The lead compacts instead of closing** (plan T529, `.claude/scbot/notes/T529/PLAN.md`, the
  user's choice of 2026-12-09; built as T535, R1 to R20 in the plan):
  - **Two modes, from the hook's own environment** (`compact_mode`): with `DISABLE_AUTO_COMPACT`
    or `DISABLE_COMPACT` set to a true value (anything but empty, `0`, `false`, `no`, `off`) a
    lead is in closing mode and keeps the closing rule of 2026-12-06 unchanged
    (`closing_pre_tool`: 60, 80, 90); otherwise it compacts (`compact_pre_tool`): nothing is
    pending, the state notice at 60 and 65 once per compaction cycle, the hold from 70, reading
    closed at 80 with the user told to type `/compact`, around Claude Code's compaction near 75
    (the user's point since 2026-12-09, a window of 783,000; until then near 90, with the lines
    at 75, 80, 85 and 95). Each hook keeps the mode in the record
    (`note_mode`), and `status`, `crew` and `meter` print it from there ("this session compacts",
    "this session cannot compact (DISABLE_AUTO_COMPACT set)"), never from the shell's environment.
    The start notice carries the same two phrases, the words `SCBOT.md` tells a session to look
    for (`status` used "mode compacts" until review T535 finding 3).
    The tests clear both variables in `Sandbox` and a closing-mode test calls `closing()`.
  - **Files** under `.claude/scbot/lead/<label>/`: `STATE.md` (the lead's; the guard reads its
    time, and its second line for R12), `SNAPSHOT.md` (the guard's, rewritten at each `PreCompact`
    of the lead: the crew running or stopped since the state file was written, the queue's
    claimed and handed-over lines) and `history/STATE-<yyyymmdd-hhmmss>.md` (copies, at a
    compaction, at `close` and when a start finds another session's file; a copy is skipped when
    the newest one holds the same bytes).
  - **The meter across a compaction** (`read_usage`, `boundary_of`): a main-chain
    `compact_boundary` met before any reply ends the search, so a figure from before it is never
    used; its `postTokens` is the reading, and without one there is none (and no fault) until the
    next reply. A sub-agent's boundary counts only in its own transcript. A reply after the
    boundary that holds no usage the guard can read (`unread_reply`: not synthetic, no positive
    usage) is a fault, `unreadable`, with or without `postTokens`, and the fault carries the
    boundary so the compaction is still recorded (review T535 finding 1; before, the reading
    stuck at `postTokens`). Seen 2026-12-09: none of 24,181 replies in the 80 newest transcripts,
    828 of them after a boundary, was without usage.
  - **Three hooks and the meter record one compaction** (`note_compaction`): `PreCompact` (left as
    `record["precompact"]`), `PostCompact`, `SessionStart` with source `compact`, and the meter
    meeting a boundary not recorded yet. Entries are keyed by the boundary's uuid, read from the
    transcript at each signal; a hook that reads none joins the newest entry the meter has not
    seen within `MERGE_S`. A record with no `compactions` key (a session live before this) takes
    the boundary already in its transcript as known. A new entry sets `record["recover"]` and
    ends the hold's moment.
  - **`PreCompact`** never blocks a lead's own compaction, in either mode or trigger: it writes the
    snapshot, keeps the state file, and prints the summary's instructions as **plain text**
    (`{"_plain": ...}`, which `cmd_hook` writes as it is; on an allowed `PreCompact` a fault goes
    to the log only, since stdout is read as instructions). A lead's automatic one under
    `SCBOT_LEAD_COMPACT_MIN` is logged and said once at its next call as early. A sub-agent's
    automatic one (an `agent_id`, or a transcript under `subagents/`) under
    `SCBOT_CREW_COMPACT_BLOCK` is blocked (a window set too low) and said once per sub-agent.
  - **`SessionStart` with source `compact`** ends no crew record and returns the recovery text
    (`recovery_text`: what to read in order, the gate's list, at most 12 crew rows and 12 queue
    lines, under 5,900 characters whatever their sizes) and a one-line `systemMessage`. The
    dashboard's session is told its state file and the play notes; a stand-alone lead its role
    prompt first.
  - **The hold** (`hold_refusal`, compact mode, from `SCBOT_LEAD_HOLD`): while the state file is
    missing, empty, or older than the moment the session reached the line (`hold_t`), its newest
    crew event (the marker `state/<sid>/crew.t`, touched at each start, stop and hand-back) or the
    user's newest prompt (`prompt_t`), what `lead-reserve` does not leave open is refused, and a
    resume. A write of the state file is always open; a write call of it after the newest moment
    that leaves the file stale (a path that cannot be written) lifts the hold with a fault said.
    File times are compared with one second of slack (`CLOCK_SLACK`). Each moment is capped at
    now (`hold_moments`), and under the hold a moment later than now (the clock stepped back) is
    moved back to now in the record and the crew marker (`settle_moments`, logged), so a write
    of the state file after it holds; a cap at the reading alone moves with the clock and would
    hold again a second after the write (review T535 finding 2).
  - **The gate** (`gate_step`, both modes): while `recover` is set, `Agent`, `Task`, `Workflow`
    and a `SendMessage` to a finished member are refused until the lead has read, with the Read
    tool, `SCBOT.md` and a role prompt whole (no offset, no limit) and the state file (the
    snapshot when no state file newer than the session's start exists); the dashboard's session
    only the state file or the snapshot. A file that does not exist is never needed.
  - **A state file from an earlier session** (`earlier_state_notice`): said in the start notice
    with that session's state and the file's time, and the file kept in `history/` then; for a
    new session, at its first prompt instead, once its label is settled (T557, *Labels* below).
  - **The crew's handoff** (R13, R14): a member's task is the first `T<digits>` in its name, else
    its description. The `Agent` call's name and description are kept beside the reservation
    (`<token>.ask`) and bound at `SubagentStart` when exactly one of that type is waiting
    (`bind_ask`; a name in the `SubagentStart` input itself wins). The start text and the 25, 40
    and 45 notices name the handoff note and the `queue note` command (`handoff_hint`). At a crew
    role's final report (the hand-back, or the stop for one without it) the report is saved and
    sent back once per run when no `HANDOFF.md` newer than the first start is in the task's notes
    folder, the `agent-<id>` folder or among the files the member wrote (`handoff_back`; counted
    apart from the length check). `Sandbox` takes that check as met unless a test calls
    `handoff_check()`, since most tests stop members that wrote no note.
  - **`install` retires** what an earlier install set and the fragment dropped (`retire`: the
    value from before the first install put back, one line printed each, `--dry-run` too), so the
    old `DISABLE_AUTO_COMPACT` leaves both settings files. **`check`** fails on that variable or
    `DISABLE_COMPACT` set true in any of the three settings files, the project's
    `autoCompactEnabled` not true or `idleCompaction` not false, the local file switching either
    back, a compaction window under 750,000 (`WINDOW_MIN`; 900,000 until 2026-12-09) anywhere, `PostCompact` not hooked, and
    a `PreCompact` hook of ours still matching `auto`, `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` in any
    file's env, and `autoCompactEnabled` written as a string (review T535 finding 6); it notes a
    shell started before the switch, or with that variable set. `install` prints a `warning:`
    line for each `DISABLE_AUTO_COMPACT` or `DISABLE_COMPACT` still set true in the project or the
    user file once it is done (`compact_off_left`: there before the first install, no install
    record, set by hand, or outside `--scope`), and says the session must be restarted; it still
    exits 0 (review T535 finding 5).
  - Tests: the classes `Compact` (G1), `Recovery` (G2) and `Handoff` (R13, R14), and the R15 and
    R16 tests in `Install`; 211 tests in about 18 s (2026-12-09, after the fix round T535F). Each rule was taken out of a
    copy: G1 18 of 18, G3's install and check 11 of 11, G2 51 of 51, R13 and R14 16 of 16 caught
    (the scripts are in the builders' scratchpads; their lists in `.claude/scbot/notes/T535/`).

## The queue's overlap rule

  **The queue's overlap rule** (`cmd_queue`, since T267, 2026-12-04, with review T269's fix
  round): a claim is refused while another session that counts as live holds an overlapping
  file. One exception is by assertion: `--take` on a holder that still counts as live
  declares it ended, and that session keeps its other claims, overlapping or not. Counting as
  live (`LIVE_STATES`): a live or pending-closing session, and one whose `session.json` is there
  but cannot be read or parsed, or gives no text id or a different one (F3: the queue fails
  safe there; `--force` is the way past, and it skips every other check of the claim too).
  A missing record does not count, and a holder id that is not a text reads as no record (F8:
  before, it raised).
  - An ordinary claim, of an open task, counts every other session's overlapping claim, live
    or not, and when that holder is not live it names the task to take over first.
  - A take-over (a task claimed by another session; `--take` is needed only while that session
    counts as live) passes over the claims of the session it takes from and of every session
    that does not count as live (ended, closed, stale, or with no record). It prints each
    overlapping claim it passed over, with the task, the label, the session id and the state,
    and names them in the taken task's log (F2: an ended or stale session comes back at its
    next call). Before, it counted them all, and three overlapping tasks of one session that
    ended without `close` each refused the other two (none could be taken over or marked done).
  - `done`, `drop` and `handover` of a claimed task are refused to anyone but its holder, by
    session id; after a take-over that is the taker. A blocked task has no holder check, nor
    have `block`, `unblock` and `note`, and `--session` takes any session id: the check catches
    mistakes, it is not a lock. A blocked task's files are not counted by the overlap check, and
    `unblock` gives the task back to its owner without one (both older than T267).
  - A session that ends without `close` keeps its claims on purpose (a call after `SessionEnd`
    opens it again), so `queue list` and the refusals name such a holder with its state, and
    its id in a refusal.
  - Its tests are the last eleven of the `Queue` class. Faults put into the rule: the
    builder's 23 all caught; of the review's 8 (`mutate2.py`), 7 caught and 1 equivalent
    (X7). The builder's script is in `.claude/scbot/notes/T267/`.

## Labels, a stand-alone role session, `--help`

  Labels (since T556, 2026-12-09, the user's word: one SCBOT session, called just SCBOT) are
  plain `SCBOT`, and `DASH` for the dashboard's terminal session; only a second one live beside
  it gets a number, the lowest free from 2 (`SCBOT-2`, `DASH-2`), with the start notice's
  warning, and nothing is refused (`label_for`). A record labeled `SCBOT-1` from before keeps its
  label and still reads, closes and hands over by it, and a plain-labeled start with no state
  file of its own is pointed at the newest `lead/<series>-N/STATE.md` another session wrote
  (`numbered_state_notice`). Tests: the `PlainLabels` class (6; 217 tests in all, 18 s, on
  2026-12-09); 7 of 7 faults put into the rules were caught (the script is in the T556 notes).
  From 2026-11-30 to then they were `SCBOT-N` and `DASH-N`, numbered from 1.
  **A stand-alone role session** (T557, the user's word of 2026-12-09: "just individual SCBOT,
  and other specific stand alone sessions if I want"), whose first prompt is
  `@prompts/SCBOT-<ROLE>.md`, is labeled by its role (`ROLE_SERIES`: `ARCHITECT`, `DESIGNER`,
  `WORKER`, `REVIEWER`, and `WORKER-2` beside a live `WORKER`), is not warned, and is no rival
  of an SCBOT session (`series_of`, `scbot_rivals`). Only a second session of the SCBOT series
  (started with `@SCBOT.md`, or with no role prompt) is `SCBOT-2` with the warning. A start
  cannot see the prompt, so a new session that is not the dashboard's gets an SCBOT label at its
  start and is settled at its first prompt (`settle_session`, `assign_label(settle=True)`): the
  label of its series (a line says so when it changes, with the new state file), then the
  one-session warning and the markers on the other SCBOT sessions (`one_session_lines`), then the
  state file's notice (`earlier_state_notice`). The start gives the last two only to a settled
  session (`settled`: the dashboard's, or one whose first prompt was read), so a role session is
  never pointed at SCBOT's handover. An SCBOT session started beside a role session still waiting
  for its first prompt may get `SCBOT-2` and takes plain `SCBOT` at its own first prompt once it
  is free. Tests: the `RoleLabels` class (6), and R11, R12 and R20 read their notices at the first
  prompt; all fail on the script of b1ee5c7.
  **`<command> --help` or `-h`** (T546: `install --help` ran the install, 2026-12-09, 2:36 PM),
  anywhere after a command, prints that command's lines of `USAGE` (`command_help`) and exits 0
  before anything is read or written; alone it prints the whole `USAGE`. Tests: the
  `HelpWritesNothing` class (3: every command in `COMMANDS` with both flags and with its options,
  in process and `install --help` as a process, each compared with the whole sandbox tree before
  and after); on b1ee5c7's script `install --help` installs into the sandbox and the test fails.
  226 tests in all, about 20 s, on 2026-12-09. Never run a `--help` of the real script on this
  machine to try it: the sandbox test is the way. The dashboard's
  session (since 2026-11-30) is the one the panel marks with `SCBOT_SESSION_KIND=dashboard` in Claude's environment; such a
  session's start closes every other live dashboard record the way `close --force` does, and a
  prompt from one closed so opens it again ([`../prompts/AGENTS.md`](../../prompts/AGENTS.md),
  *Labels*). Its tests are the `Dashboard` class (19) and one `check` test in `Install`. Each rule
  was taken out of a copy, by the builder's script and the reviewer's (git-ignored, in
  `.claude/scbot/notes/T105/` and `T128/`), in the fix round of 2026-11-30: 30 of 30 caught, and
  of the reviewer's 30, 28 caught and 2 equivalent (`prompt-files-entry-gone`,
  `handover-busy-drops-partial`).
