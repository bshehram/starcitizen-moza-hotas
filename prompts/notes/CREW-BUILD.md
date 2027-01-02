# How a crew build is run, and its traps

Open it before a lead runs a build with worktrees, a frozen copy for a reviewer, the privacy scan, a work-in-progress snapshot or a restart of the dashboard's service, and when a browser test's guard fires (`GuardTripped`, `GuardUnavailable`, `CanaryEnded`).

Moved word for word from `prompts/AGENTS.md (then named for Claude)` as it stood at commit `dce95bd` (2027-01-01), with each folder's notes file under its new name, `AGENTS.md`; what named a model is left out (the user's word of 2027-01-01).

Sections: *How a crew build is run*.

## How a crew build is run

How a lead and its crew take a piece of building from brief to `main` in this repo, and the traps
the dashboard's build met on the way. It was the dashboard plan's "How the build is run" until
2026-12-02; that text is in the repo's history (tag `dashboard-build-plans`), and this is
its live part. The crew's rules themselves are not restated: they are in `../SCBOT.md` ("Running a
crew", "Context budget", "Other sessions", "Leaving things for the next session") and the four
role prompts.

**The lean routine in `SCBOT.md`, *Running a crew*, comes first** (the user, 2026-12-09): commit
first, a review only for risky code and only one round, the whole suite once at the end of a
batch. The full round below is for risky code.

- **For risky code: one piece, one fresh builder, then the lead's checks, then a reviewer that tries
  to break it, then the fix round, the reviewer's confirmation by running, and one commit.**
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
  at once (the life cycle in `../../dashboard/notes/service.md`, step 2) **[verify: not tried]**. Since T452
  such an instance, with the default profile, also finds the user's dashboard window by that profile
  folder and asks it to close at the RSI Launcher's exit, though it never opened it (DECISIONS TL-13,
  plan case 22): so unreviewed code is not run that way while that window is open.
- **The dashboard's suite uses temporary folders and free ports and never touches port 47826, the
  live data folder or the real Task Scheduler,** so it cannot disturb the live service or its
  data. **Not while the user plays** (the PC lost power under that load). The routine: for a
  change, the test files it touches; the whole suite, `python
  dashboard/tests/run_parallel.py`, once at the end of a batch (1,913 tests in
  363 s at `-j 8` on 2026-12-01; `../../dashboard/notes/running.md` has the rest). SC Guide's
  tests are `python -m unittest discover -s tools -p "test_guide*.py"` (the app's browser tests
  among them skip while the game runs).
- **Browser tests and the guard** (T347, plan T350; the user, 2026-12-05: fix first, then
  re-enable, "it is important that we make sure it looks right on screen"). On 2026-12-05 the
  dashboard's headless test browsers locked the user's Windows account 13 times, because Chromium on
  a fresh profile checks whether the Windows password is blank by trying a sign-in with an empty one
  (129 failed logons, T345). Since the fix, proven on 2026-12-05 (T350 stage P), browser tests run
  by default; any value of `SCDASH_BROWSER_TESTS` but empty and `1` switches them off, and a report
  says when that was used (`../../dashboard/notes/running.md` has the rest).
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
- **A Read of any file in a folder loads that folder's `AGENTS.md` into the reader's context, once.** Since
  Jan 1, 2027 that is small (the dashboard's is about 6,000 tokens; its long file cost about 40,000 and
  stopped a Worker at its line on Dec 7-8). Briefs still say: read in the worktree only, big files in
  parts, and test output summarized with `grep`, never printed whole (another Worker lost about 90 KB to
  one run's subtest failures).
- **A stage the plan sizes as one Worker often needs two or three.** Split it in the brief into parts
  with no shared file that run side by side in one worktree (TR2's parts A and B), and put every model
  key the design draws in the model stage, not the page stage (TR2 needed T456 mid-stage).
- **A restart of VS Code ends the crew's background runs, not their transcripts** (Dec 8, about
  10:20 AM): message each crew member to resume; it checks its runs and starts the killed ones again.
  A reviewer's whole suite then runs a second time, so allow for it.
