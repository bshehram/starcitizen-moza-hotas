# What Claude Code does that this design leans on

Open it before you change how the guard reads a transcript, a hook or a compaction, and when Claude Code behaves differently from what a prompt says.

Moved word for word from `prompts/AGENTS.md (then named for Claude)` as it stood at commit `dce95bd` (2027-01-01), with each folder's notes file under its new name, `AGENTS.md`; what named a model is left out (the user's word of 2027-01-01).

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
  - After a compaction the root `AGENTS.md` and the memory index are loaded again, and up to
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
- The models in use have a 1M window (`model-config`). The window is not in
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
