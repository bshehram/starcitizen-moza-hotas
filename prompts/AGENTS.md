# `prompts/`: the SCBOT crew's prompts

The prompts and settings sources behind the SCBOT crew: one lead session, up to twelve
sub-agents in four roles, and a line on every context. The guard, the work queue and the
installer are one script, `../tools/scbot.py` (tests: `../tools/test_scbot.py`); its state is
under `.claude/scbot/`, git-ignored. **A Read of any file in this folder loads this file, so it
stays under 5,000 characters:** the detail is in `notes/`.

## Rules to know before you edit here

- **Nothing here is live until `python tools/scbot.py install`,** which copies the definitions
  to `.claude/agents/` and the script to `.claude/scbot/bin/`. It changes Claude Code settings,
  so it needs the user's OK, at a quiet moment. After an edit to the script or a definition: the
  tests, then the install; `python tools/scbot.py check` fails until the copies match.
- **If a hook ever blocks everything:** `python tools/scbot.py uninstall`, from a plain
  terminal in the repo root.
- **The guard fails open and never ends an agent.** It only refuses a new tool call, with the
  reason, and every refusal has a way out that needs no reading. Keep both.
- **Each short file has a budget, because it is read whole:** `../SCBOT.md` 15,000 characters,
  a role prompt 7,000, `SCBOT-DASHBOARD.md` 5,000, a definition 1,500 (`tools/test_notes_index.py` fails a little above). A rule is one line there
  and in full in `notes/`: change the line and its long form in the same commit.
- **Some statements are repeated and change together:** the limits (45 percent in three steps,
  twelve, 6,000 characters, the lead's lines), the two modes' words, the handoff note's and the
  state file's headings. `notes/GUARD.md` lists each place; the defaults are in the script.
- **A definition's body is short on purpose:** role guidance goes in the role prompt, which
  the body tells the agent to read first.
- **No model is named here** but in one line: `model:` in `agents/scbot-architect.md` (the
  user's word of 2027-01-01). The other three types run on the model of the session that
  starts them; effort is set in each definition.
- **Standing guidance only, in the user's voice:** no current state in a prompt. A new standing
  preference goes in `../SCBOT.md` and memory first, and in a role prompt only if a crew member
  acts on it.
- **Say what the guard does as "when installed".** Until the install, every limit is only an
  instruction.
- **These files are public:** no name, handle, e-mail, PC name, account detail or path under
  the user's profile.
- **In `notes/`:** no file is named `AGENTS.md`, `CLAUDE.md` or `CLAUDE.local.md` (each would load by itself), and none has an `.xml` name. It needs no README of its own.
- **`SCBOT-README.md` and `README.md` are human docs** and link only to README files; the role
  prompts, `../SCBOT.md` and `notes/` are Claude docs.

## What is here, and when to open it

| File | What it is, and when to open it |
| --- | --- |
| `SCBOT-ARCHITECT.md`, `SCBOT-DESIGNER.md`, `SCBOT-WORKER.md`, `SCBOT-REVIEWER.md` | The role prompts, short form: read whole by a crew member of that role, or by a lead the user starts with `@prompts/<file>`. |
| `SCBOT-DASHBOARD.md` | The brief of the dashboard's terminal session (appended to its system prompt; the guard labels it DASH). |
| `notes/ARCHITECT.md`, `notes/DESIGNER.md`, `notes/WORKER.md`, `notes/REVIEWER.md`, `notes/DASHBOARD.md` | Each of those in full. Open the section a task needs, as the short form says. |
| `notes/CREW-MEMBER.md` | What all four roles do the same way: no guard notice, questions, the context line, the handoff note's format, the report, stopping. |
| `notes/SCBOT-PREFERENCES.md`, `notes/SCBOT-CREW.md`, `notes/SCBOT-CONTEXT.md`, `notes/SCBOT-ROUTINES.md`, `notes/RAMP-UP.md` | `../SCBOT.md` in full, by section; each of its sections says when. |
| `notes/GUARD.md` | Before you edit a prompt, a definition, a settings fragment or the guard: what is repeated where, the labels, *The crew model*, the MCP server `sc-cargodeck`, *Still to do with the user*, *Questions waiting for the user*. |
| `notes/CREW-BUILD.md` | *How a crew build is run*: worktrees, frozen copies, the privacy scan, the snapshot branch, the dashboard's service, browser tests and their guard, what runs while the game runs. Open it before a lead runs a build. |
| `notes/CLAUDE-CODE.md` | *What Claude Code does that this design leans on*: compaction, hooks, transcripts, sub-agents. Open it before you change how the guard reads any of them. |
| `agents/scbot-*.md`, `settings/scbot.*-settings.json` | Sources of the sub-agent definitions and the settings fragments (`_about` is left out at install). |
| `SCBOT-README.md`, `README.md` | The user's own guide: the design, what enforces each limit, the install steps. |
