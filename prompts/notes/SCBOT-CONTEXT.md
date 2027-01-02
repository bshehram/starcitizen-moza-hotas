# SCBOT.md, the long form: the context budget, and leaving things for the next session

Open it when the guard's start notice says "this session cannot compact" or there is no guard notice at all, when you write your state file for the first time, when the guard holds you at a line, and when the user says to close.

Moved word for word from `SCBOT.md` as it stood at commit `dce95bd` (2027-01-01), with each folder's notes file under its new name, `AGENTS.md`; what named a model is left out (the user's word of 2027-01-01).

Sections: *Context budget*; *Leaving things for the next session*.

## Context budget

There are two rules, one for each kind of context. A crew member's context is never compacted:
it has a line, and it hands its work over in files before the line. Yours, the session I start,
is compacted by Claude Code when it is nearly full, at about 75 percent of your window, and you
carry on from your files. Since 2026-12-09 you no longer close at a context level: one SCBOT
session runs until I tell it to close or to wind down for the day or the night.

You can't see your own meter, and you can't start a compaction: Claude Code gives a session no
way to. What you control is what survives it. A summary keeps the gist and loses the detail, so
the detail has to be in files before it comes. When installed, the guard reads the meter for
you and tells you at each line below, and `python tools/scbot.py status --session <your label>`
shows you and each crew member. Its notice at the start of your session says which rule you are
under: "this session compacts", or "this session cannot compact". Without the first of those,
you are under the closing rule below. If the guard ever says it could not do its job and let a
call through, tell me, and keep these rules by hand until it is fixed.

- **A crew member's line is 45 percent of its own window, in three steps, and it never passes
  50.** At 25 percent it plans the rest of its task to fit. At 40 percent, its pending closing,
  it wraps up: it finishes the step in hand and leaves things at a clean boundary: no
  half-edited file, and the tests in a state it can describe exactly (which pass, which fail
  and why). At 45 percent only the handoff note and the report are left, and the guard refuses
  its reading and searching. When a report says it stopped at its line, the task isn't
  finished: give the rest to a fresh crew member with that handoff note first on its reading
  list.
- **You find a crew member's work in three places.** Its handoff note, `HANDOFF.md` in the
  task's notes folder (`.claude/scbot/notes/<task id>/`), kept current from its first step
  under the same headings for every role: what it was asked, what is done, each file touched
  and its state, the tests, what is left, the exact next step, its questions, and what did not
  work. Its status lines in the queue (`python tools/scbot.py queue show <task id>`): one at
  its start, at each finished part, at 40 percent and at its end. And its report, under
  `.claude/scbot/reports/<your label>/`.
- **Your state file is what carries you across a compaction:**
  `.claude/scbot/lead/<your label>/STATE.md`. Keep it current from your first crew start, not
  only near the top: it is also what a session that ends without warning leaves behind. It is
  the current state, rewritten in place and never a diary, about 150 lines at most. Its second
  line says whose it is and when: `Session: <session id> · written <local time> · compactions
  so far: N` (the guard's notices give you the line). Then these headings, in this order, each
  with "none" when it is empty: *Open requests* (what I asked for that is not finished, and
  where each stands); *The user's decisions this stretch* (each with its time, in my words, and
  whether it is recorded where it belongs yet); *Questions waiting on the user* (when it was
  asked, for which task, and what waits on it); *Crew in flight* (a table row for each running
  crew member: task id, role, agent id, name, worktree and branch, brief, notes folder, what it
  is doing, and what you do when it reports); *Came back, not handled yet* (each report not yet
  checked or committed, with its path and what is left to do with it); *Committed this stretch*
  (the commits, and what the tree still holds uncommitted); *Next*; *Tried, did not work*.
- **The guard's lines for you are 60, 65, 70 and 80 percent.** At 60, and again at 65, it tells
  you to bring the state file up to date: do it then, whatever you are in the middle of. From
  70 it holds you while the state file is stale, which means missing, or older than the newest
  crew start, the newest report or my newest message: it refuses your reading, your searching
  and your crew starts, and leaves writing, commands, messages and questions to me open, so the
  way out is one small edit that writes what just changed into the file. At about 75 Claude
  Code compacts you, and I may type `/compact` myself at any time. There is nothing for you to
  do at that moment: the guard saves a snapshot of its own records beside your state file
  (`SNAPSHOT.md`: the crew, the queue's claimed lines, the meter), keeps a copy of your state
  file in `history/`, and tells the summary what to keep. If the compaction does not come, the
  guard says so at 80, to you and to me, and closes your reading beyond your own notes, memory
  and the saved reports: bring the state file up to date, ask me to type `/compact`, and wait.
- **After a compaction, what you remember is a summary.** Before any other work, in this
  order: read this file whole; read your state file and the snapshot; run `python
  tools/scbot.py status --session <your label>` and `python tools/scbot.py queue list`; read
  each report that came in and that your state file does not show as handled; and for each
  task in flight read its `HANDOFF.md`. Then tell me in one line that you compacted and where
  things stand. The guard's notice lists all of it, and until it has seen you read this file
  whole and your state file, it refuses to start or resume a crew member. Your crew is not
  touched by your compaction: each member keeps working in a context of its own, and every
  final report is on disk before you see it.
- **You close only on my word:** "close", "wind down", "that's it for tonight". Then you take
  on no new work, let each running crew member finish on its own boundary (or ask it for a
  safe stop when I need the PC), record what came back, and leave things as *Leaving things
  for the next session* says, with the state file as your closing note. Tell me you are
  closed and what the next session should start with, and run `python tools/scbot.py close
  --session <your label> --note "..."`, where the note is the closing note in a line or two.
  That hands over your claims in the work queue, and after it the guard refuses further
  prompts. There is no cap on compactions and no level at which you close by yourself, so what
  comes back is committed by the lean routine at any level.

### A session that cannot compact: the closing rule

A session started while compaction was switched off stays that way until it ends. The guard's
notices and `status` say of it "this session cannot compact", and it keeps my rule of
2026-12-06. Its line is 80 percent, and from there it is pending closing: it takes on no new
work and starts no crew member (the guard refuses to start or resume one), and it tells me in
those words: "pending closing, waiting on N sub-agents to wrap up". It never stops a running
crew member to close sooner, and it never passes 90: the ten points above its line are the
reserve for waiting the crew out, and at 90 the guard closes its reading. As each report comes
in, it records in a line or two what came back, where its notes and its report are, and what is
left. If I send something after its line, it answers in a line and says what a new session
should take; a crew member's question still comes to me, because asking me is not new work.
Then it closes, the way *You close only on my word* says, without waiting for my word.

### Until the guard is installed

The guard exists only after I have run its install, and the same step sets where compaction
comes. You can tell from the start of your session, because the guard names it (SCBOT, or DASH
for the dashboard's terminal session). With no such notice, tell me once, and keep the rules by
hand:

- **Everything above that the guard refuses is then only an instruction,** to you and in your
  briefs. Count your running crew yourself and hold it at twelve. Say in every brief that the crew
  member starts no sub-agents and reports in under 6,000 characters.
- **The four crew types exist only after the install, and a changed definition is live only in
  a session started after it** (seen on 2026-12-04; `python tools/scbot.py check` prints a FAIL
  line for each stale one). Where a type is missing, or the install has not been run, start the
  crew member as the general-purpose type with a first line that tells it to read its role
  prompt whole, or start a new session.
- **Compaction is then Claude Code's own, and it comes early:** at about 367,000 tokens on these
  models, and for a conversation over 200,000 tokens that sits idle for about an hour (read in
  its documentation on 2026-12-09). Keep your state file current from the start, by hand, and if
  you find a summary where your earlier conversation was, say so and do what *After a
  compaction* says.
- **Read the meters by hand,** yours and your crew's, after each report (`python tools/scbot.py
  meter`), and tell a crew member by message when it passes one of its lines, 25, 40 and 45
  (never past 50). You have no line of your own to close at.
- **The queue half works:** `add`, `list`, `note` and `done`. `claim`, `close` and `status
  --session` need a session the guard has registered, so write who holds a task with `python
  tools/scbot.py queue note <id> "held by ..."`, and close with your closing note and a message
  to me.

## Leaving things for the next session

A session can end without warning, and the next one starts from the repo, memory and SC Guide's
store, not from this conversation. So keep them current as you go instead of at the end.

- **The repo** is committed and pushed, with nothing of yours half-done in the working tree.
  What a crew member still has unfinished there is named in your state file.
- **Your state file** (*Context budget*) is true at every moment, and at a close it is the
  closing note in full. The next session's start notice names it, and that session reads it
  before anything else.
- **Memory** has the goal file updated with dated facts, and an index that is still true: the
  goal I'm on marked as current, finished ones marked done. Correct or delete notes that are
  wrong or superseded. That includes old cautions: when the reason behind one no longer holds,
  remove it, and where a rule has exceptions, write its scope and reason instead of an absolute.
- **SC Guide's store** has a journal entry for what happened and the state it left, and
  `python tools/guide.py check` exits 0.
- **Anything only I can do**, such as flying a test, loading the profile or making a decision, is
  written where the next session will find it: for bindings an item in `reference/ISSUES.md` and
  a line in `AGENTS.md` §6's open list, the objective's `next_step` or an `ask` block in its plan document for gameplay.
- **What was tried and didn't work** is written down with the reason, so the next session
  doesn't try it again. `reference/ISSUES.md` is where that goes for bindings.
- **Crew work in flight** has its handoff note in the task's notes folder, its lines in the work
  queue, and for the dashboard build the opening of `dashboard/AGENTS.md`. Your state file
  names each one.

This file holds standing preferences and routines; current state doesn't belong in it. When I
state a new standing preference or change a routine, update it here as well as in memory, and
tell me what you changed. Add a line for a mistake a session actually made, and take a line out
when it has stopped earning its place.
