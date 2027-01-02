# The logon task (`install`, `uninstall`, `start` through it)

Moved word for word from `dashboard/CLAUDE.md` as it was at commit dce95bd, lines 4530-4686. A section it calls "above" or "below" that is not here: the index in `dashboard/AGENTS.md`, or `grep -rn "<its name>" dashboard/notes/`.

Sections:

- What `install` registers; the account is a SID
- The file and the scheduler; the read-back
- `install`'s outcomes; a task of our name that is not this checkout's
- `uninstall`; `start` through the task; `status`
- The seams, and why no test can reach the real scheduler
- Unverified until the first real `install`; known limits

## Stage 4: the logon task (`install`, `uninstall`, `start` through it), 2026-11-28

The user agreed on 2026-11-27
that Claude registers the task once it is built and tested, tells them, and shows them
`uninstall`. `scdash/task.py` and four commands of `scdash.py`. Built and tested against a
stand-in scheduler (T022). **Registered for real on 2026-11-28 at 8:08 PM** ("SC Dashboard"): the
service runs through it, and on 2026-11-29 it started the service 12 s after the 5:00 AM sign-in
**[seen: the process table, parent `svchost.exe`]**. What the real scheduler does beyond that (the
read-back of this definition, the priority it gives, a `stop` that stays stopped) is still [ref] or
[verify] below unless marked.

**What `install` registers** (`task.task_xml`, printed by `install --print`):

- Name `SC Dashboard` for the checkout's own `dashboard/data`, `SC Dashboard <8 hex digits>` (a
  hash of the folder) for any other, so no other instance can replace the live one's task. Always
  derived from the folder, never read from `data/task.json` (every account can write `data/`).
- One `LogonTrigger` naming the user's account, with a `Repetition` of `PT5M` and no `Duration`
  (no end), `StopAtDurationEnd` false. The relaunch belongs to the trigger, so it begins at the
  next sign-in, not at `install`; `install` says so.
- `Principal`: the same account, `InteractiveToken`, `LeastPrivilege`.
- `Settings`: `ExecutionTimeLimit` PT0S, `DisallowStartIfOnBatteries` and
  `StopIfGoingOnBatteries` false, `MultipleInstancesPolicy` IgnoreNew, `AllowStartOnDemand` true
  (`start` needs `/Run`), `Enabled` true. No `Priority`: the scheduler's default is said to be
  below normal ([verify]); the service sets its own below-normal priority anyway.
- One `Exec`: `pythonw.exe` beside the running Python (no `pythonw.exe`: refused, since
  `python.exe` would open a console window at every sign-in), arguments
  `dashboard\scdash.py run --background` (plus `--data "<folder>"` for another data folder, quoted
  by `subprocess.list2cmdline`), working directory the repo root. The script is relative to it,
  so the repo's spaces are not in the arguments. `Command` and `WorkingDirectory` are not quoted:
  Defender's own tasks on this PC have an unquoted `Command` with spaces, and they run [seen
  2026-11-28]; no task here has a `WorkingDirectory` with a space, so that one is [verify].
- A path holding `%` is refused (the scheduler expands variables in these fields: Microsoft's own
  tasks use `%windir%` [seen]). Every value is XML-escaped (`&`, `<`).
- **The account is a SID** (`winutil.current_user_sid()`): what the scheduler stores for a user's
  task (the Principal of a task Brave registered as the user [seen]), read from this process's own
  token through `GetCurrentProcessToken()`'s pseudo-handle (-4), so no environment variable can
  change it; no quoting; survives a rename. `OpenProcessToken` is not used (and the source scan
  forbids the substring `OpenProcess`).

**The file and the scheduler.** `task.create` writes the definition as UTF-16 with a byte-order
mark (as its declaration says) to a `mkstemp` file in the user's own `%TEMP%` (it holds the SID and
paths: never under a tracked path), runs `schtasks /Create /TN <name> /XML <file> /F`, and removes
the file whatever happened. Every `schtasks` call is `task.run`: System32's `schtasks.exe` by its
full path (`%SystemRoot%`), an argument list, `CREATE_NO_WINDOW`, the null device as input, a 30 s
timeout (then `subprocess.run` ends it through its own handle and the call raises
`SchedulerError`). Decided by exit code only; its words are shown to the user (`task.said`, one
line, OEM code page), never parsed. Only the commands run it: no module of the package imports
`task.py`, and importing `scdash.service` does not load it (`test_task.Net`).

**The read-back** (`task.verify`): `schtasks /Query /TN <name> /XML`, compared with `intended()`
field by field (`FIELDS`), never as text. Seen on this PC [2026-11-28, read-only queries of other
tasks]: sent to a pipe it is single-byte text whose declaration still says UTF-16 (so it is decoded
first and parsed as a str: as bytes ElementTree refuses it); the child's console is code page 437
(OEM); element order varies freely (86 different `Settings` orders among 184 tasks). So the
candidates are tried in order OEM, ANSI, UTF-8 (a byte-order mark decides alone), an absent element
counts as the schema's default, durations compare in seconds, paths by `normcase` without quotes,
and an account given back by name is looked up (`winutil.account_sid`). Which code page carries a
non-ASCII path is [verify]: a path the scheduler cannot write back would read as a difference.

**`install`'s outcomes:**

- Registered and the read-back agrees: `data/task.json` (`name`, `how` "task", `python`, `script`,
  `workdir`, `arguments`, `installed`), an earlier Startup shortcut of ours removed, a note when a
  service started directly is running now (`stop`, `start` hands it to the task), and the
  `uninstall` command. Exit 0.
- The read-back differs (or cannot be read): each field named, intended against found; the task
  is deleted again and a `task.json` that names a task removed, so nothing half right stays
  registered. Exit 1.
- `/Create` refused (any non-zero exit: refused without elevation is the expected case, but
  the exit code cannot tell it from a definition the scheduler rejects): a shortcut
  `<task name> service.lnk` in the user's Startup folder (`winutil.startup_folder()`,
  FOLDERID_Startup, [seen] to be `%APPDATA%\...\Startup` here), same target, arguments and working
  directory; `task.json` with `how` "startup"; said plainly, with the scheduler's words, that it has
  no five-minute relaunch, and that `install --print` shows the definition if the words are not
  "access denied". Exit 0. Unless a task of that name still stands (an earlier `install`): then
  it is left as it is, nothing written, exit 1. Never elevates, never asks to.
- The scheduler blocked (the tests' seam), not answering, or no `schtasks`: nothing written, no
  fallback, exit 1.
- **A task of our name that is not this checkout's** (`task.left_alone`, before `/Create` and
  before `/Delete`): `install` and `uninstall` touch an existing task only when its read-back can
  be read and its one action's arguments start with `dashboard\scdash.py`; otherwise they refuse,
  name it, change nothing and exit 1 (the review T051, F1 and F2: a same-name task of another
  program was replaced and deleted, and an unreadable one was replaced, failed the read-back and
  was deleted). Every checkout also calls its own data folder's task `SC Dashboard`, and worktrees
  of this repo exist: a dashboard task whose working directory is another folder that still holds
  `dashboard\scdash.py` is refused too (`task.another_checkout`); one left by a repo that moved
  (its folder gone) is replaced.
- A path holding `$(` is refused as `%` is: the scheduler substitutes `$(Arg0)` to `$(Arg31)` in
  the arguments [ref, T051 F5].

**`uninstall`:** `/Query /XML` first; the task deleted if there is one and it is ours (the rule
above), and believed gone only when a `/Query` afterwards finds no task (here and in `install`'s
undo: T051 N14); the Startup shortcut of our name removed if present (also the one `task.json`
names, only when its file name is ours); then `task.json`, once nothing failed (so a failed run can
be repeated with the same facts). Nothing to remove: said, exit 0. A blocked scheduler: "nothing was removed", exit 1. It
does not stop a running instance, and says so.

**`start` through the task** (`_through_the_task`, called by `_ensure_running`, so `open` follows):
after the stop marker is removed and only when no instance answers, with `task.json` saying "task",
no `--port`, `--log`, `--live`, `--process` or `--base` (the task runs with `--data` alone), its
Python still there (the moved-interpreter check), and the scheduler still having the task:
`schtasks /Run`, then the same wait for health. The exit code of the instance cannot be read (the
scheduler started it), so a timeout looks at the instance's lock first: held, the instance is this
folder's own and slow or hung ("did not answer within N s", exit 1, no second start); not held, a
program on the port is said as before (exit 2); otherwise the scheduler took the run and started
nothing (with `IgnoreNew`, while it still counts an earlier start as running: T051 F3), and the
instance is started directly, which is said. Each other case starts directly as before and says
why, ending with "the scheduler does not know this instance". A Startup-shortcut install never
asks the scheduler (`test_task` N13).

**`status`:** an `autostart` block in `--json` (`installed`, `how`, `name`, `registered`,
`scheduler_note`, `shortcut` and `shortcut_present`, `python` and `python_present`, `script` and
`script_present`, `installed_at`, `problems`) and one `Autostart` line in every branch of the text.
The scheduler is asked (one `/Query`) only when `task.json` says "task". **The moved-interpreter
check** reads `task.json`'s `python` (run.json is gone exactly when it matters): gone, it says the
task points at a Python that is no longer there and that `install` repairs it. Every path goes
through `service.shown_path`.

**The seams, and why no test can reach the real scheduler.** `SCDASH_SCHTASKS`: unset, System32's
`schtasks.exe`; `refuse` makes every call raise `task.Blocked` before a program is started (and
`create` before it writes its file); a JSON list is a stand-in program with its first arguments;
other text, a program's path. `scdash_testlib` sets `refuse` on import, whatever was there, for
the test process and every process a test starts; `SCDASH_TEST_STARTUP` gets a temporary folder
like the Desktop's. What the Task Scheduler starts runs outside the test run's job object (T014's
review, [verify]), so a test through it could leave a service running, and one that ran
`uninstall` would delete the user's task. `test_task.Net` proves the net: with the library
imported, no scheduler call starts a program, the default without the seam is System32's
`schtasks.exe` (looked at, not run), and `install` and `uninstall` run as programs fail and change
nothing. The other tests name a stand-in (`STANDIN` in `test_task.py`, written into the test's
own folder) that records every call and answers from a script; its `/Query /XML` answers the way
the real one does here (single-byte, UTF-16 declared, reordered, elements added and a default left
out), and its `/Run` starts the task's own command line as its child, inside the run's job.

**Unverified until the first real `install`** (the lead's, with the user's OK; the checklist is in
the T022 notes): that `schtasks /XML` takes the UTF-16 file; that an unquoted `WorkingDirectory`
with spaces works; that a non-admin may register the self-naming logon trigger; what the read-back
looks like for this definition (an unexpected normalization would read as a difference, and
`install` would remove the task again and name the field); whether the scheduler lowers the task's
priority itself; whether a window the service opens stays inside the task's job. Only the user can
report the sign-out and sign-in test and that a `stop` is still stopped ten minutes later (both seen
since: a sign-in brought the service back on 2026-11-29, and a `stop` stayed stopped for ten
minutes on 2026-12-02; "What is still open").

**Known limits** (the review T051, accepted): a data folder or Python path with a letter outside
the console's code page reads back as `?` and fails `install`'s own read-back, so the task is
removed again (seen through the stand-in; what the real scheduler sends is [verify]; this PC's
paths are ASCII). The repo folder is writable by every account on the PC [seen by T051: Users
full control, inherited], so the script the task runs at sign-in can be rewritten by any of them
(one account here). The definition sets no `Priority`, so the task runs at the scheduler's default
7 [ref]: below-normal CPU, and also a low I/O and memory priority [ref, verify]. A program a
process starts takes its CPU priority class (the service's window browser is started below normal
anyway) and, it is said, its I/O and memory priority [verify]: then the window's browser would read
its disk and keep its memory at low priority while the game runs, so it could redraw more slowly
after it has been paged out. Helpers Chromium starts get the priority Chromium sets [seen, T019]. A
`<Priority>6</Priority>` (normal I/O and memory, below-normal CPU) is the change to try if that is
seen; the user's decision.
