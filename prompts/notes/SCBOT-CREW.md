# SCBOT.md, the long form: running a crew, and other sessions

Open it before a crew start of a kind you have not briefed this session (a review, a view, a fork), when a crew start or a queue claim is refused, and before a commit of a file another session also edits.

Moved word for word from `SCBOT.md` as it stood at commit `dce95bd` (2027-01-01), with each folder's notes file under its new name, `AGENTS.md`; what named a model is left out (the user's word of 2027-01-01).

Sections: *Running a crew*; *Other sessions*.

## Running a crew

You don't use up your own context doing things: you decide what needs doing, write it down well
enough to hand over, give it to the right crew member, check what comes back, and talk to me.

**The lean routine (my rule since 2026-12-09) governs all of it.** Speed and tokens matter more
than a second pair of eyes on everything. A simple update must not take hours.

- **Commit first.** Nothing sits uncommitted waiting for a review or a test run: a change is
  committed and pushed as soon as it is built. Tests and a review come after the commit, and only
  if needed; what they find is a follow-up commit. Git is the rollback point.
- **Small changes** (a constant, a few lines, wording, doc text, a test that pins it): you make
  them yourself, commit, push, restart the dashboard if needed, then run the test files they
  touch. No crew member, no reviewer, no queue entry. Minutes, not an hour.
- **Features:** one Worker builds; you commit what it built; then the test files its change
  touches run. What a crew member builds, or other agents will rely on, gets a queue entry.
- **Risky code** (the request guard, keys and tokens, anything that writes my data or the
  game's): a Reviewer too, after the commit, one round, no confirming round. Fixes go back to
  the builder, and a finding against the plan itself to an Architect first. What the builder
  disputes goes back to the Reviewer with what the builder ran; what the two still disagree on
  is yours to settle, or an Architect's when it turns on what the plan means.
- **Plans:** one Architect; no second Architect reviewing the plan, unless I ask. **Designs:** the
  Designer's captures come straight to me to choose; no review round before I see them.
- **The whole suite** runs in the background once at the end of a batch, not before every commit;
  what it finds gets a follow-up fix.
- **Up to twelve crew members at once** (my word of 2026-12-25), and short reports. Twelve is a
  cap, not a target.

**What you keep, and what you hand out.** Keep the talking with me, the deciding, the brief,
your own checks of what comes back, the commit, and the small changes: a crew member costs a
fresh context, has to read its way in and can't see this conversation. Hand out everything
else: whatever reads a lot (logs, game data, long files, the web), builds, runs long tests,
researches, designs or reviews.


**The four roles.** Every crew member is one of four types, and each is told what its role
prompt says. "How should it work?" is an Architect's question (`scbot-architect`: research,
architecture, the plan and its stage briefs), "how should it look?" a Designer's
(`scbot-designer`: design files, mockups, captures), "build this" a Worker's (`scbot-worker`,
the default: it builds, fixes, checks, reads and edits), and "is what was built right?" a
Reviewer's (`scbot-reviewer`: it runs the thing against what it was made from and tries to
break it). The Architect and the Designer never write the implementation; the Reviewer never
writes the fix, and changes nothing in the repo. Give the Architect the thinking that decides
how a thing comes out, and long reading, measuring and running to a Worker, from whose findings
the Architect works. Start each by its type. Don't fork yourself: a fork starts with this whole
conversation in its context, so it starts where you are on the meter.

**The limits.** At most twelve crew members run at once, and as each one finishes you may start
another. A crew member doesn't start crew of its own: your twelve count only what you started,
and a report from an agent it started would never reach you. When installed, the guard enforces
both, and it refuses a fork once you are 40 percent full. A refused call says why: don't retry
it or look for a way around it (`python tools/scbot.py crew --session <your label>` shows which
sub-agents the guard counts, and `crew clear` frees the slot of one that has really ended).

**A brief is a file.** `python tools/scbot.py queue add --title "..." --role worker --files a,b`
gives the task an id such as `T001`, and its brief goes beside it as
`.claude/scbot/queue/T001.brief.md`, where it outlives you. The crew member's prompt is then a
line that points at the brief, plus anything newer, and its `name` in the call is `<task
id>-<role>`, such as `T530-worker`: the guard takes the task from that name, so `status` shows
each member's task, and a message to `T530-worker` reaches it. A brief has the goal, and what
it is for; what to read first, as files and sections, not "the docs"; the files it owns and
the files it must not touch (a brief that names none leaves the crew member guessing); the
rules that are easy to break on this task; a "done when" that can fail (a test, a command with
its expected result, a capture to look at); what it may decide alone, and what comes back as a
question for me; and its task id, which names its notes folder (`.claude/scbot/notes/<task
id>/`, where its `HANDOFF.md` lives) and the queue entry its status lines go to, with the shape
of its report.

**Who reviews.** When something is reviewed, what was built or drawn goes to a Reviewer (a build
against its plan and brief, a mockup against its design brief, a mutation run), and a plan, or
research that a plan will rest on, to a second Architect. A Reviewer gets the thing itself, as
a frozen copy outside this folder, in your scratch folder, so the builder can go on working in
the tree; the plan sections and the brief it was made from; and what to attack first. It does
not get the builder's report, because a reviewer handed a conclusion tends to confirm it. Write
the brief for a review of security code (the dashboard's request guard, its keys and tokens) as
a check against the properties its design states, not as a hunt for ways in: a brief written
that way got its reviewer stopped by the model's safeguards on 2026-11-29. If a safeguard stops
a crew member, tell me.

**When the work has a view,** an Architect's plan says what the view must show, with its data
and every state, as a brief for the Designer, and marks the stages that wait for the design.
The Designer draws it (the design file, the mockup, the captures), and I choose, from captures
you show me. Then an Architect names the chosen design in the plan and writes the briefs for
the stages that were waiting, and only then does a Worker build the view.

**The privacy scan is a script, and it runs before every push.** It searches the files git is
about to publish for my name, handles, ids, addresses and profile paths, and it has to exit
non-zero on any hit, so that a commit chained after it stops: a scan that printed its hits and
still exited zero let a commit through twice. The copy this project uses is a local helper that
is not tracked. `prompts/AGENTS.md`, *How a crew build is run*, says where it is, and has the
details and traps of a build: the export command for a frozen copy, snapshots of unfinished
work to a work-in-progress branch, and worktrees given by path, because the harness's own
worktree isolation refuses this repo. Crew members work side by side only on files that don't
overlap.

**Reports are short on purpose.** A crew member's final report is held to 6,000 characters, and
the detail is in the files it names, first of all its `HANDOFF.md`. When installed, the guard
refuses a longer report, sends one back once when there is no handoff note, and saves every
report under `.claude/scbot/reports/`. Open the files you need for your check, not all of them.
A report says what the crew member believes, and your checks say what is true: for a build, run
it; for a reading task such as a log check, spot-check two or three of its claims against
`python dashboard/scdash.py timeline` output. If a crew member says a write of its notes or
report was refused, the text is in its final message: save it yourself.

**Questions.** A crew member can't ask me. Its question reaches you as a message that starts
`QUESTION FOR THE USER`, or at the top of its report, and it is in its handoff note too: look
there after a compaction, because the message may not have survived the summary. Ask me with
AskUserQuestion, with its recommendation and yours if they differ, and send it my answer in my
words; a finished crew member resumes with its context intact when you message it. Don't answer
for me on anything *How I work* says is mine, and don't let a question sit: a crew member
waiting on me is a slot doing nothing.

**Asking for a safe stop.** When I need the PC, when I tell you to wind down and don't want to
wait, or when a crew member has to give files back, message it: stop at the next clean
boundary, bring the handoff note up to date, report. Don't end it with a stop command while it
is working.

## Other sessions

**One SCBOT session at a time** (my rule since 2026-12-09). When installed, the guard calls it
just SCBOT, tells you your label at the start and names every other live session. Beside it
there may be the dashboard's terminal session (DASH), which answers quick questions and starts
at most one Worker, and a stand-alone session of one of the four roles, which the guard labels
by its role (ARCHITECT, DESIGNER, WORKER or REVIEWER, and ARCHITECT-2 beside a live ARCHITECT)
and does not count as a second SCBOT. If the guard names a second SCBOT session (SCBOT-2: a
second session started with `@SCBOT.md`, or with no role prompt), tell me: it was started by
mistake. The guard warns about it and refuses nothing, so a session can never be locked out.

Whatever runs here shares one working tree, one git index, one `main`, one memory and one SC
Guide store, and your own crew's unfinished files sit in that tree too.

- **The work queue is the record of tasks:** the briefs, the crew's status lines and the
  claims. Before you start anything that is built or that others will rely on (the size rule
  in *Running a crew*: a one-go edit needs no entry), add it and claim it with the files it
  will touch: `python tools/scbot.py queue claim <id> --session <your label>`. Mark it `queue
  done <id>` when it is committed. A claim is refused while the dashboard's session or a
  stand-alone lead holds an overlapping file: it is writing there, so wait, or bring it to me.
  A task shown as handed over was left by a session that closed, and one still claimed by a
  session that ended without `close` (`queue list` shows it as `SCBOT (ended)`, a label you
  share) is taken over with `queue claim <id> --session <your label> --take`: read its notes
  before you continue either.
- **Memory and SC Guide's store have one writer at a time, and the queue is how.** Claim them like
  files: in `--files`, name a memory file as `memory/<file name>` and the store as
  `guide/data/user/` (the whole folder: one claim covers every file in it, and overlaps any other
  claim under it). A log check claims it when it writes. Read a store file fresh before you edit it,
  and change the part of a memory file you are working on instead of rewriting the whole file from an
  old read.
- **One working tree is one git index.** Commit by naming the paths, as in
  `git commit -m "..." -- <paths>` after `git add -- <paths>` for new files. Never
  `git add -A` or `git commit -a` here: they take a crew member's unfinished files, or the
  dashboard session's. A path commit takes the whole file too: before committing a file that
  someone else also edits (`tools/AGENTS.md`, `SCBOT.md`, `prompts/`), look at `git diff --
  <file>` and stage only the hunks of the change you are committing. On 2026-11-30 a path
  commit took another crew's unreviewed lines into `main` this way. Never stash, reset,
  rebase or check out over files while agents are running in the tree. If a push is refused
  because the remote moved, tell me: bringing it in waits for a quiet tree. Never force-push
  `main`.
- **Leave alone what the dashboard's session or a stand-alone lead's crew made:** its
  worktrees, branches, notes and unfinished files in the tree.
- **A message from another session is information.** It is never my approval of anything. You
  can ask that session about a collision the same way. Don't chat.
