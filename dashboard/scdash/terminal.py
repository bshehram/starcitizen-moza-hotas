"""The Claude terminal's program: one run of one program in a pseudo-console (BUILD-HISTORY §4, §8, stage 4b).

Stage 4b-A: nothing here reads a setting, opens a socket or knows about the page. The service
(stage B) decides what to start and calls:

    program, why = find_program(setting)
    text = compose_brief(root, brief, note)            # the service writes it to its own folder
    argv = command(program, brief_file, session_id, resume, arguments)
    run = Session(argv[0], argv[1:], cwd, child_environment(os.environ, persistent_environment_names()),
                  cols, rows, priority, on_output, on_exit)
    run.start(); run.write(b"..."); run.resize(100, 30); run.stop()

**The settings are trusted.** `terminal.program`, `arguments` and `brief` come from the user's
`config.json`, which the user decided on 2026-11-28 (relayed by the lead, T040 finding 1) to keep
there, with no private settings file and no allow-list: they are taken as the user's own.
`refused_argument()` is a best-effort guard against a mistake in them (approvals turned off, the
dashboard's own options repeated, another kind of run), not a boundary: an option it does not know
passes, and so does a program other than Claude Code given by its full path.

What a Session guarantees:
- The program runs in a pseudo-console of its own and inside a job object from its first
  instruction (winutil's "terminal" block). The job ends every process in it when its handle
  closes, so the program and what it started end with `stop()`, with the program's own end
  (anything it left behind), and with this process's end, however this process ends. What it
  started itself is in the job, attached to its console or detached [seen 2026-11-28]; a process
  started through the system's management service (WMI) was not, and outlived `stop()` [seen,
  T040]; a scheduled task or a service would be the same [verify].
- `on_output(data)` gets every byte the console host writes, in order, in pieces of at most 64 KB,
  on the reader's thread. `on_exit(code, seconds)` is called once, after the last output was
  handed over and within half a second of the program's end. The end is read from the process
  handle: the screen pipe does not end when the program does, only when the console is closed
  [seen 2026-11-28, T020 research].
- The pseudo-console is closed on the finisher's thread, never on the reader's (before Windows 11
  24H2 the close waits until the screen pipe is drained [ref: Microsoft's page for the call]).
- `write()` and `resize()` never block: the writer thread empties a queue of at most 1 MB into
  the console and applies the newest size asked for (a storm of sizes is one call). A resize can
  block inside Windows while the console host cannot deliver output [seen, T040], so it never
  runs on a caller's thread or under a lock `stop()` needs.
- Nothing typed and nothing shown is logged or put in an exception's text: sizes and counts only.
"""
import json
import logging
import os
import re
import stat
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from . import winutil

DEFAULT_NOTE = ("This session was started by the dashboard's terminal panel, not typed by the user. Its brief is "
                "prompts/SCBOT-DASHBOARD.md, below, and it applies to every message in this conversation.")
SESSION_NAME = "Dashboard"
BRIEF_MAX_BYTES = 256 * 1024
READ_PIECE = 64 * 1024                   # the most one on_output() call is given
WRITE_QUEUE_BYTES = 1 << 20              # what write() may hold before it says no
WRITE_PIECE = 64 * 1024
COLS = (20, 400)
ROWS = (5, 200)
STOP_SECONDS = 5.0                       # the longest stop() waits for the tree to be gone
STOP_EXIT_CODE = 1                       # the exit code the job's processes get from stop()
EXIT_QUIET_SECONDS = 0.05                # after the program's end: no output for this long ...
EXIT_QUIET_MAX = 0.2                     # ... or this long at most, then the console is closed
DRAIN_SECONDS = 3.0                      # the longest the finisher waits for the reader's last piece
ENV_DROP_PREFIXES = ("CLAUDE", "MCP_", "VSCODE_")
ENV_DEFAULTS = (("CLAUDE_CODE_HIDE_CWD", "1"),               # no working folder in the start-up logo
                ("CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION", "false"))   # no prompt suggestions
BRIEF_OPTION = "--append-system-prompt-file"

# Arguments the configuration may not pass (`command()`, best effort: see the module's docstring).
# The dashboard sets these itself:
OWN_OPTIONS = ("--append-system-prompt-file", "--append-system-prompt", "--system-prompt",
               "--system-prompt-file", "--session-id", "--resume", "--continue", "--print", "--name")
# These take approvals away, bring commands or hooks of their own, or make another kind of run
# (T040, finding 1: each passed the first version; what each does is [ref] Claude Code's CLI
# reference, read 2026-11-28 by the reviewer; none was tried with the real program):
REFUSED_OPTIONS = ("--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "--settings",
                   "--allowedtools", "--allowed-tools", "--permission-mode", "--permission-prompt-tool",
                   "--mcp-config", "--plugin-dir", "--plugin-url", "--agents", "--agent", "--bg", "--background", "--exec",
                   "--remote-control", "--rc", "--remote", "--cloud", "--from-pr", "--bare", "--safe-mode", "--setting-sources", "--worktree",
                   "--fork-session", "--cloud", "--teleport", "--desktop", "--init-only", "--version", "--help")
OWN_SHORT = "rcpnwvh"                    # -r --resume, -c --continue, -p --print, -n --name, -w, -v, -h
APPROVALS_OFF = ("dangerouslyskippermissions", "bypasspermissions")

LOG = logging.getLogger("scdash.terminal")


class TerminalError(Exception):
    """Why something could not be done, in plain words for the panel: at most a file's name, never
    its path, and never anything typed into the terminal or shown by it."""


# ---------------------------------------------------------------------------------- the program

def find_program(setting=None):
    """(path, "") for the program to start, or (None, why).

    No setting: `claude.exe` in the PATH's folders, in their order, each time this is called. Only
    folders given by their full path are looked in, and never the working folder: `shutil.which`
    looks in the working folder first unless NoDefaultCurrentDirectoryInExePath is set, which the
    agents' shells set and a start from the desktop shortcut does not [seen 2026-11-28, T040], and
    the service's working folder is the repo root, which every account can write. A `claude.cmd` or
    a script on the PATH is not started and does not hide a `claude.exe` further on. A setting: that
    path, which must be absolute and name a file. Only a `.exe` is taken, whatever the letter case of
    its ending (the WinGet link is `claude.EXE` on this PC [seen]). `why` names the file by its name
    only."""
    if setting is None:
        for entry in os.environ.get("PATH", "").split(os.pathsep):
            entry = entry.strip().strip('"')
            if not entry or not os.path.isabs(entry):
                continue
            candidate = Path(entry) / "claude.exe"
            try:
                if candidate.is_file():
                    return str(candidate), ""
            except OSError:
                continue
        return None, "claude.exe was not found on the PATH"
    else:
        if not isinstance(setting, str) or not setting.strip():
            return None, "the program setting is empty"
        path = Path(setting.strip())
        if not path.is_absolute():
            return None, "%s is not a full path" % (path.name or "the program setting")
        if not path.is_file():
            return None, "%s was not found" % (path.name or "the program")
    if path.suffix.lower() != ".exe":
        return None, "%s is not a program file (.exe)" % path.name
    return str(path), ""


# ---------------------------------------------------------------------------------- the brief

def _is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)   # reparse point


def compose_brief(root, brief, note=DEFAULT_NOTE):
    """The text for `--append-system-prompt-file`: the note, an empty line, the brief file's text.

    `brief` is a path relative to `root` (the project root) and must resolve, part by part, to a
    plain file inside it: no `..`, no link or junction on the way, a regular file with one name, at
    most 256 KB, UTF-8 (a byte-order mark is dropped), no NUL character. Otherwise TerminalError,
    naming the file by its name only."""
    note = str(note)
    if "\0" in note:
        raise TerminalError("the brief's note holds a NUL character")
    rel = Path(str(brief))
    name = rel.name or str(brief)
    if not str(brief).strip() or rel.is_absolute() or rel.drive or rel.root:
        raise TerminalError("the brief %s must be a path inside the project folder" % name)
    parts = [p for p in rel.parts if p not in ("", ".")]
    if not parts or ".." in parts:
        raise TerminalError("the brief %s must be a path inside the project folder" % name)
    path = Path(root)
    for i, part in enumerate(parts):
        path = path / part
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            raise TerminalError("the brief %s was not found" % name) from None
        except OSError:
            raise TerminalError("the brief %s could not be read" % name) from None
        if _is_link(st):
            raise TerminalError("the brief %s is reached through a link" % name)
        last = i == len(parts) - 1
        if not last and not stat.S_ISDIR(st.st_mode):
            raise TerminalError("the brief %s was not found" % name)
    if not stat.S_ISREG(st.st_mode):
        raise TerminalError("the brief %s is not a plain file" % name)
    if st.st_nlink != 1:
        raise TerminalError("the brief %s has more than one name (a hard link)" % name)
    if st.st_size > BRIEF_MAX_BYTES:
        raise TerminalError("the brief %s is larger than %d KB" % (name, BRIEF_MAX_BYTES // 1024))
    try:
        with open(path, "rb") as f:
            now = os.fstat(f.fileno())
            if (now.st_dev, now.st_ino) != (st.st_dev, st.st_ino):
                raise TerminalError("the brief %s changed while it was read" % name)
            data = f.read(BRIEF_MAX_BYTES + 1)
    except OSError:
        raise TerminalError("the brief %s could not be read" % name) from None
    if len(data) > BRIEF_MAX_BYTES:
        raise TerminalError("the brief %s is larger than %d KB" % (name, BRIEF_MAX_BYTES // 1024))
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise TerminalError("the brief %s is not UTF-8 text" % name) from None
    if "\0" in text:
        raise TerminalError("the brief %s holds a NUL character" % name)
    return note + "\n\n" + text


# ---------------------------------------------------------------------------------- the command line

def _letters(text):
    return "".join(c for c in text.lower() if c.isalnum())


def refused_argument(arguments):
    """Why the configured `arguments` may not be passed, or None. Best effort (the module's
    docstring): an option this does not know passes. Refused, in any letter case and with `=` or as
    two arguments:
    - an argument that is not text or holds a NUL (Windows would cut the command line there, and
      the dashboard's own options at its end would be lost [seen, T040]);
    - a first argument that is not an option: a prompt or a subcommand;
    - `--`, after which the dashboard's own options would be text;
    - the words bypassPermissions or dangerously-skip-permissions anywhere, in any spelling;
    - REFUSED_OPTIONS (approvals taken away, commands or hooks brought in, another kind of run),
      `--permission-mode` with any value among them;
    - OWN_OPTIONS, which the dashboard sets itself, and -r, -c, -p, -n, -w, -v, -h alone or in a
      group of short options."""
    args = list(arguments)
    for i, a in enumerate(args):
        if not isinstance(a, str):
            return "an argument is not text"
        if "\0" in a:
            return "an argument holds a NUL character"
        low = a.strip().lower()
        option = low.split("=", 1)[0][:40]
        if i == 0 and not low.startswith("-"):
            return "the first argument is not an option: it would be a prompt or a command"
        if low == "--":
            return "the argument -- would turn the dashboard's own options into text"
        if any(word in _letters(a) for word in APPROVALS_OFF):
            return "an argument (%s) would turn Claude's approvals off" % (option if option.startswith("-") else "a value")
        if option in REFUSED_OPTIONS:
            return "the argument %s is not passed from the settings" % option
        if option in OWN_OPTIONS:
            return "the argument %s is set by the dashboard itself" % option
        if low.startswith("-") and not low.startswith("--"):
            group = ""
            for c in low[1:]:
                if not c.isalpha():
                    break
                group += c
            hit = sorted(set(group) & set(OWN_SHORT))
            if hit:
                return "the argument -%s is set by the dashboard itself" % hit[0]
    return None


def command(program, brief_path, session_id, resume=False, arguments=(), lead=()):
    """The command line (CONTRACT.md, "The command line"):

        <program> <lead> <arguments> --append-system-prompt-file <brief> --name Dashboard --session-id <id>
        <program> <lead> <arguments> --append-system-prompt-file <brief> --name Dashboard --resume <id>

    The configured arguments, checked by `refused_argument()`, then the dashboard's own; without a
    brief (None) its two words are left out. `lead` is put right after the program and is not
    checked: it is for the tests' stand-in (its path and mode), given by code and never by a
    setting, since a first argument that is not an option is refused. `session_id` must be a
    conversation id (a UUID). Raises TerminalError with the reason."""
    try:
        sid = str(uuid.UUID(str(session_id)))
    except ValueError:
        raise TerminalError("the conversation id is not a UUID") from None
    lead = [str(w) for w in lead or ()]
    if any("\0" in w for w in [str(program), str(brief_path or "")] + lead):
        raise TerminalError("the program, the brief's file or a lead word holds a NUL character")
    args = list(arguments or ())
    why = refused_argument(args)
    if why:
        raise TerminalError(why)
    out = [str(program)] + lead + args
    if brief_path is not None:
        out += [BRIEF_OPTION, str(brief_path)]
    out += ["--name", SESSION_NAME, "--resume" if resume else "--session-id", sid]
    return out


# ---------------------------------------------------------------------------------- the environment

def child_environment(base, persistent_names=()):
    """The program's environment: `base` without every variable whose name starts with CLAUDE,
    MCP_ or VSCODE_ (any letter case), unless the user's or the system's stored environment defines
    that name (`persistent_names`), with TERM=xterm-256color and COLORTERM=truecolor, and with each
    of `ENV_DEFAULTS` (CLAUDE_CODE_HIDE_CWD=1, CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION=false) whose
    name is not already in it, in any letter case. So a stored name keeps the value `base` gives it
    (the user set it on purpose), and an inherited one that is not stored is replaced. And always
    SCBOT_SESSION_KIND=dashboard, under that one spelling, whatever `base` or the stored names say.
    Pure.

    Why: the service is often started from inside a Claude Code session and inherits about twenty
    of its variables, a messaging token among them [seen 2026-11-28]; handed on, they would tell
    the dashboard's Claude it is a child of that session. The defaults are the user's ask
    (2026-11-30): no working folder in Claude Code's start-up logo and no prompt suggestions
    [ref: code.claude.com/docs/en/env-vars, read 2026-11-30]. SCBOT_SESSION_KIND is read by the
    SCBOT guard's hooks, which inherit Claude's environment: it labels this session DASH-N and
    closes the panel's older conversations in its records (tools/scbot.py, DASHBOARD_KIND; T105).
    It is never an `ENV_DEFAULTS` entry: a name without the dropped prefixes passes the copy as
    inherited, so a default would keep any inherited value, an empty one too."""
    keep = {str(n).upper() for n in persistent_names}
    out = {}
    for name, value in dict(base).items():
        up = str(name).upper()
        if up.startswith(ENV_DROP_PREFIXES) and up not in keep:
            continue
        if up in ("TERM", "COLORTERM", "SCBOT_SESSION_KIND"):
            continue
        out[name] = value
    out["TERM"] = "xterm-256color"
    out["COLORTERM"] = "truecolor"
    out["SCBOT_SESSION_KIND"] = "dashboard"      # T105: the SCBOT guard labels this session DASH-N
    have = {str(n).upper() for n in out}
    for name, value in ENV_DEFAULTS:
        if name not in have:
            out[name] = value
    return out


def persistent_environment_names():
    """The names (not the values) of the user's and the system's stored environment variables, upper
    case (winutil.stored_environment_names; empty off Windows)."""
    return frozenset(winutil.stored_environment_names())


def clamp_size(cols, rows):
    """(cols, rows) held to 20..400 by 5..200."""
    return (max(COLS[0], min(COLS[1], int(cols))), max(ROWS[0], min(ROWS[1], int(rows))))


# ---------------------------------------------------------------------------------- one run

class Session:
    """One run of one program in a pseudo-console. See the module's docstring for what it
    guarantees.

    `program` is the program's full path and `arguments` the rest of the command line, as
    `command()` returns them after its first item; `cwd` the working folder; `env` the environment
    (a dict; None: this process's own); `priority` "normal" or "below_normal". `on_output(data)`
    and `on_exit(code, seconds)` are the two callbacks; an exception in one is logged (its type
    only) and the run goes on. Threads: the reader (owns the screen pipe), the writer (owns the
    keyboard pipe) and the finisher (waits on the process handle, then closes the console and the
    job and calls `on_exit`)."""

    def __init__(self, program, arguments, cwd, env, cols, rows, priority, on_output, on_exit, log=None):
        if priority not in winutil.PRIORITY_CLASSES:
            raise ValueError("the priority must be one of %s" % ", ".join(sorted(winutil.PRIORITY_CLASSES)))
        self.program = str(program)
        self.arguments = [str(a) for a in arguments]
        self.cwd = None if cwd is None else str(cwd)
        self.env = None if env is None else dict(env)
        self.cols, self.rows = clamp_size(cols, rows)
        self.priority = priority
        self._on_output = on_output
        self._on_exit = on_exit
        self.log = log or LOG
        self.pid = None
        self.exit_code = None
        self.seconds = None
        self.stopped = False                     # True when stop() ended it
        self.bytes_out = 0
        self.bytes_in = 0
        self.start_seconds = None                # how long start() took
        self._lock = threading.Lock()
        self._state = "new"                      # new, starting, running, ended
        self._job = self._console = self._process = None
        self._started_at = None
        self._last_output = 0.0
        self._last_stats = {"processes": 0, "cpu_seconds": 0.0, "peak_memory": None}
        self._queue = deque()
        self._queued = 0
        self._input_open = False
        self._size_wanted = (self.cols, self.rows)  # under _wake: the newest size asked for
        self._size_applied = None                # under _wake: the console's size now
        self._console_lock = threading.Lock()    # the console handle's users: a resize, the close
        self._wake = threading.Condition(threading.Lock())
        self._finished = threading.Event()
        self._reader_done = threading.Event()
        self._reader = self._writer = self._finisher = None

    # ------------------------------------------------------------------ life

    @property
    def running(self):
        return self._state == "running" and not self._finished.is_set()

    def start(self):
        """Start the program. Raises TerminalError with the reason when it cannot be started; then
        nothing is left open."""
        with self._lock:
            if self._state != "new":
                raise TerminalError("this run was started already")
            self._state = "starting"
        name = Path(self.program).name or "the program"
        if not winutil.pseudo_console_available():
            self._state = "ended"
            self._finished.set()
            raise TerminalError("the terminal needs Windows 10 1809 or later")
        t0 = time.monotonic()
        job = console = in_fd = out_fd = None
        with self._wake:
            made = self._size_wanted
        try:
            job = winutil.kill_on_close_job()
            console, in_fd, out_fd = winutil.pseudo_console(*made)
            process, pid = winutil.start_in_pseudo_console(self.program, self.arguments, self.cwd, self.env,
                                                           self.priority, console, job)
        except (OSError, ValueError) as e:
            # Our ends of both pipes first, so closing the console cannot wait for a reader.
            for fd in (in_fd, out_fd):
                if fd is not None:
                    os.close(fd)
            if console is not None:
                winutil.close_pseudo_console(console)
            if job is not None:
                winutil.close_handle(job)
            self._state = "ended"
            self._finished.set()
            raise TerminalError("%s could not be started: %s" % (name, _plain_reason(e))) from None
        self._job, self._console, self._process, self.pid = job, console, process, pid
        self._started_at = time.monotonic()
        with self._wake:
            self._input_open = True
            # A size asked for while this ran is applied by the writer as soon as it starts.
            self._size_applied = made
        self._reader = threading.Thread(target=self._read, args=(out_fd,), name="terminal-reader", daemon=True)
        self._writer = threading.Thread(target=self._write_out, args=(in_fd,), name="terminal-writer", daemon=True)
        self._finisher = threading.Thread(target=self._finish, name="terminal-finisher", daemon=True)
        started = []
        try:
            for t in (self._reader, self._writer, self._finisher):
                t.start()
                started.append(t)
        except RuntimeError:                     # no thread could be made: end it all again
            self._abort_start(started, in_fd, out_fd)
            raise TerminalError("%s could not be started: no thread could be made for it" % name) from None
        self.start_seconds = time.monotonic() - t0
        with self._lock:
            if self._state == "starting":        # not over a run that has ended already
                self._state = "running"
            if self.stopped and self._job is not None:   # stop() came while this was starting
                winutil.end_job(self._job, STOP_EXIT_CODE)
        self.log.info("terminal: started %s (pid %d) in %.3f s, %dx%d, %s", name, pid, self.start_seconds,
                      self.cols, self.rows, self.priority)

    def _abort_start(self, started, in_fd, out_fd):
        winutil.end_job(self._job, STOP_EXIT_CODE)
        with self._wake:
            self._input_open = False
            self._wake.notify_all()
        if self._writer not in started:
            os.close(in_fd)
        if self._reader not in started:
            os.close(out_fd)
        with self._console_lock:
            console, self._console = self._console, None
        winutil.close_pseudo_console(console)
        winutil.close_handle(self._job)
        winutil.close_handle(self._process)
        self._job = self._console = self._process = None
        self._state = "ended"
        self._finished.set()

    def stop(self, timeout=STOP_SECONDS):
        """End the program and everything it started, and return when they are gone (True), or after
        `timeout` seconds (False). Any number of times, from any thread, callbacks included."""
        with self._lock:
            if self._state in ("new", "ended") or self._finished.is_set():
                if self._state == "new":
                    self._state = "ended"
                    self._finished.set()
                return True
            self.stopped = True
            if self._job is not None:
                winutil.end_job(self._job, STOP_EXIT_CODE)
        me = threading.current_thread()
        if me is self._finisher:                 # from on_exit: the run is over already
            return True
        if me is self._reader:
            # From on_output. The finisher waits for this thread to drain the console, so waiting
            # for the finisher here would wait for ourselves: wait for the job to be empty instead.
            return self._wait_empty(timeout)
        if self._finished.wait(timeout):
            return True
        # The finisher is held up (a callback that does not return, a console host that cannot
        # deliver): the tree is what stop() is for.
        return self._wait_empty(0)

    def _wait_empty(self, timeout):
        end = time.monotonic() + timeout
        while True:
            with self._lock:
                if self._job is None:
                    return True
                try:
                    if winutil.job_accounting(self._job)["processes"] == 0:
                        return True
                except OSError:
                    return False
            if time.monotonic() >= end:
                return False
            time.sleep(0.02)

    # ------------------------------------------------------------------ input

    def write(self, data):
        """Queue `data` (bytes) for the program's keyboard. False, at once, when the queue would
        hold more than 1 MB or nothing runs to take it; it never blocks."""
        data = bytes(data)
        if not data:
            return True
        with self._wake:
            if not self._input_open or self._queued + len(data) > WRITE_QUEUE_BYTES:
                return False
            self._queue.append(data)
            self._queued += len(data)
            self._wake.notify()
        return True

    def queued(self):
        """Bytes waiting to be written to the program."""
        with self._wake:
            return self._queued

    def _write_out(self, fd):
        try:
            while True:
                with self._wake:
                    while self._input_open and not self._queue and self._size_wanted == self._size_applied:
                        self._wake.wait()
                    if not self._input_open:
                        return
                    size = self._size_wanted if self._size_wanted != self._size_applied else None
                    piece = bytearray()
                    while size is None and self._queue and len(piece) < WRITE_PIECE:
                        piece += self._queue.popleft()
                if size is not None:
                    self._apply_size(size)
                    continue
                try:
                    view = memoryview(piece)
                    while view:
                        n = os.write(fd, view)
                        view = view[n:]
                except OSError as e:
                    if self._input_open:
                        self.log.info("terminal: the keyboard pipe closed (%s)", type(e).__name__)
                    return
                finally:
                    with self._wake:
                        self._queued -= len(piece)
                self.bytes_in += len(piece)
        finally:
            with self._wake:
                self._input_open = False
                self._queue.clear()
                self._queued = 0
            try:
                os.close(fd)
            except OSError:
                pass

    def _apply_size(self, size):
        """On the writer's thread: give the console the size. The call can block inside Windows
        while the console host cannot deliver output [seen, T040], so it holds only the console's
        own lock, which stop() never takes."""
        with self._console_lock:
            if self._console is not None:
                try:
                    winutil.resize_pseudo_console(self._console, *size)
                except OSError as e:
                    self.log.warning("terminal: the resize failed (%s)", type(e).__name__)
        with self._wake:
            self._size_applied = size

    # ------------------------------------------------------------------ output

    def _read(self, fd):
        try:
            while True:
                try:
                    data = os.read(fd, READ_PIECE)
                except OSError:
                    break
                if not data:
                    break
                self.bytes_out += len(data)
                self._last_output = time.monotonic()
                try:
                    self._on_output(data)
                except Exception as e:           # noqa: BLE001 - the reader must go on draining
                    self.log.warning("terminal: on_output raised %s", type(e).__name__)
        finally:
            try:
                os.close(fd)
            except OSError:
                pass
            self._reader_done.set()

    # ------------------------------------------------------------------ the end

    def _finish(self):
        code, ended = None, time.monotonic()
        try:
            code, ended = self._wind_up()
        except Exception as e:                   # noqa: BLE001 - stop() and on_exit must still be served
            self.log.warning("terminal: the end of the run failed (%s)", type(e).__name__)
        self.exit_code = code
        self.seconds = ended - self._started_at
        self.log.info("terminal: the program ended with %s after %.1f s (%s; %d bytes out, %d in)",
                      code, self.seconds, "stopped" if self.stopped else "by itself", self.bytes_out, self.bytes_in)
        try:
            self._on_exit(code, self.seconds)
        except Exception as e:                   # noqa: BLE001
            self.log.warning("terminal: on_exit raised %s", type(e).__name__)
        finally:
            self._finished.set()

    def _wind_up(self):
        """The finisher's work: wait for the program's end, let its last output through, end the job,
        close the console, wait for the reader, close the handles. Returns (exit code, end time)."""
        waited = True
        try:
            while not winutil.wait_for_process(self._process, 1.0):
                pass
        except OSError as e:
            waited = False
            self.log.warning("terminal: the wait for the program failed (%s)", type(e).__name__)
        ended = time.monotonic()
        code = winutil.process_exit_code(self._process) if waited else None
        if waited and not self.stopped:
            # Let the console host hand over what the program wrote last: it draws on its own clock,
            # and without this wait the last line came after on_exit [seen 2026-11-28].
            while True:
                now = time.monotonic()
                if now - ended >= EXIT_QUIET_MAX or now - max(ended, self._last_output) >= EXIT_QUIET_SECONDS:
                    break
                time.sleep(0.01)
        with self._lock:
            try:
                self._last_stats = winutil.job_accounting(self._job)
            except OSError:
                pass
            winutil.end_job(self._job, STOP_EXIT_CODE)       # whatever the program left behind
        with self._wake:
            self._input_open = False
            self._wake.notify_all()
        # The handle is taken out under the console's lock, so no resize uses it once it is closed.
        # A resize blocked inside Windows holds that lock; after DRAIN_SECONDS the console is
        # closed all the same (the call is then inside the kernel, past reading the handle), and
        # the close ends the console host, which ends the blocked call.
        held = self._console_lock.acquire(timeout=DRAIN_SECONDS)
        try:
            console, self._console = self._console, None     # a resize sees None from here on
        finally:
            if held:
                self._console_lock.release()
        # The console is closed here, on the finisher's thread, never on the reader's (rule 5); it
        # then ends its screen pipe, and the reader hands over its last piece and stops.
        winutil.close_pseudo_console(console)
        if not self._reader_done.wait(DRAIN_SECONDS):
            self.log.warning("terminal: the reader did not finish within %.0f s", DRAIN_SECONDS)
        self._writer.join(DRAIN_SECONDS)
        end = time.monotonic() + STOP_SECONDS
        while True:                              # the tree is gone a moment after end_job()
            with self._lock:
                try:
                    self._last_stats = winutil.job_accounting(self._job)
                except OSError:
                    break
            if self._last_stats["processes"] == 0 or time.monotonic() >= end:
                break
            time.sleep(0.02)
        with self._lock:
            winutil.close_handle(self._job)
            winutil.close_handle(self._process)
            self._job = self._process = None
            self._state = "ended"
        return code, ended

    # ------------------------------------------------------------------ the rest

    def resize(self, cols, rows):
        """Ask for a new size, held to 20..400 by 5..200, and return it. It never blocks: the writer
        thread applies the newest size asked for; before the start the size is the one the console
        is made with, and one asked for while start() runs is applied once it has."""
        cols, rows = clamp_size(cols, rows)
        with self._wake:
            self.cols, self.rows = cols, rows
            self._size_wanted = (cols, rows)
            self._wake.notify()
        return cols, rows

    def stats(self):
        """{"processes", "cpu_seconds", "peak_memory"} of the run's job, for `status`; the last
        figures once it has ended."""
        with self._lock:
            if self._job is not None:
                try:
                    self._last_stats = winutil.job_accounting(self._job)
                except OSError:
                    pass
            return dict(self._last_stats)

    def wait(self, timeout=None):
        """Wait until the run has ended and on_exit has been called. True when it has."""
        return self._finished.wait(timeout)


def _plain_reason(e):
    """An exception's message for the panel, without the path of any file in it."""
    text = str(e.args[-1] if isinstance(e, OSError) and e.args and isinstance(e.args[-1], str) else e)
    return text[:160]


# ================================================================================== stage 4b-B
# The keys and the part that decides (dashboard/STATE.md, "The terminal"). The service makes one
# `Terminal` when `terminal.enabled` is true and the mode is live, and registers its routes.

KEY_MODES = ("utf8", "key_records")
_SURROGATE = re.compile("[\ud800-\udfff]")
_UNSHOWN = re.compile("[\x00-\x1f\x7f-\x9f​-‏ -‮⁦-⁩﻿]")


def key_bytes(text, mode="utf8"):
    """The bytes for `Session.write()` for text typed on the page (CONTRACT.md, "Keys outside
    ASCII"). "utf8": the text's UTF-8. "key_records": ASCII unchanged, and each UTF-16 unit at or
    above 0x80 as `ESC [ 0 ; 0 ; <the unit, decimal> ; 1 ; 0 ; 1 _`, which this PC's console host
    turns into one key press carrying the unit [seen, T040]. A lone surrogate raises TerminalError
    in both modes (UTF-8 cannot carry one, and half a character would hold back the keys after it).
    Pure; the text is never put in the error."""
    if not isinstance(text, str):
        raise TerminalError("the keys are not text")
    if _SURROGATE.search(text):
        raise TerminalError("the keys hold a lone surrogate")
    if mode == "utf8":
        return text.encode("utf-8")
    if mode != "key_records":
        raise ValueError("the key mode must be one of %s" % ", ".join(KEY_MODES))
    if text.isascii():
        return text.encode("ascii")
    out = bytearray()
    for ch in text:
        o = ord(ch)
        if o < 0x80:
            out.append(o)
            continue
        units = ch.encode("utf-16-le")
        for i in range(0, len(units), 2):
            out += b"\x1b[0;0;%d;1;0;1_" % (units[i] | units[i + 1] << 8)
    return bytes(out)


STATES = ("idle", "starting", "running", "exited", "failed", "missing")
AT_ONCE_SECONDS = 3.0            # a run that ends this soon with a code other than 0 ended "at once"
RUNNING_AFTER_SECONDS = 2.0      # `starting` with no output for this long is `running` all the same
INTERRUPTED_SECONDS = 120.0      # after the service's start: a cut-off run no reader came back for is let go
BUSY_KEY_SECONDS = 30 * 60.0     # busy(): a key within this long ...
BUSY_OUTPUT_SECONDS = 60.0       # ... or output within this long (BUILD-HISTORY §12)
WHY_MAX = 200
DEFAULT_COLS, DEFAULT_ROWS = 80, 24
STATE_FILE = "terminal.json"     # {"session": "<uuid>", "running": true or false}
BRIEF_FILE = "brief.md"
STATE_FILE_MAX = 4096
WHY_STOPPED = "Stopped."
WHY_LINGER = "Ended after the dashboard window was closed."
WHY_RESUME_FAILED = "The last conversation could not be continued, so this is a new one."
WHY_OFF = "The terminal was switched off."   # stage S4 (design/settings/S4-terminal-switch.md)
OFF_ERROR = "the terminal is off"            # the routes' 503 while the switch is off


def _shown(text):
    """A text for a status: control and bidi characters taken out, at most WHY_MAX characters."""
    return _UNSHOWN.sub("", text or "")[:WHY_MAX]


class _Run:
    """One start: its token, whether it continues a conversation, the conversation's id, its
    Session, the stream's run number, when it started (the clock's), its first output, and whether
    the deciding object stopped it."""

    __slots__ = ("token", "resume", "session_id", "session", "stream_run", "started", "first_output", "stopped")

    def __init__(self, token, resume, session_id):
        self.token = token
        self.resume = resume
        self.session_id = session_id
        self.session = None
        self.stream_run = None
        self.started = None
        self.first_output = None
        self.stopped = False


class Terminal:
    """The part that decides (CONTRACT.md; dashboard/STATE.md, "The terminal"): one per service,
    with its own lock. It owns the stream's status, at most one Session, and the rules for when the
    program starts and ends.

    `settings` is the `terminal` block, read once; `root` the project root (the program's working
    folder, and where the brief is looked for); `files` the private folder's reader and writer
    (`read(name, limit)` -> bytes or None, `write(name, data)` -> the file's path); `stream` a
    `server.ByteStream`, whose two callbacks this sets; `lead` the tests' words for the command line
    (code's, never a setting's); `clock` the interval clock and `wall` the time of day.

    Threads. A page's request thread runs a route (`keys`, `size`, `start`, `stop`); the stream's
    callbacks run in the stream's request thread; the Session's reader thread runs `_output`, which
    only feeds the stream, notes the time and, at a run's first piece, sets an Event (it takes no
    lock of this object's or the service's); the finisher runs `_exited`. One thread of this
    object's (`scdash-terminal`) sleeps until the next moment something is due (the two seconds of
    `starting`, the linger, the 120 s of `interrupted`) or it is poked; nothing polls. This
    object's lock is never held while a Session is started or stopped, or a file written.

    Stage S4 (design/settings/S4-terminal-switch.md): `enabled` is the switch at the start, and
    `switch(on)` the one way to change it while the service runs. Off is a gate inside this
    object's lock: a start, a stop, a key, a size and the autostart are refused while it is closed,
    and `busy()` says no. Turning it off ends the run on a thread of its own
    (`scdash-terminal-off`), never under the caller's lock."""

    def __init__(self, settings, root, files, stream, lead=(), log=None, clock=time.monotonic, wall=time.time,
                 environ=None, session_class=None, enabled=True, on_event=None):
        self.settings = dict(settings)
        self.root = Path(root)
        self.files = files
        self.stream = stream
        self.lead = tuple(str(w) for w in lead or ())
        self.log = log or LOG
        self.clock = clock
        self.wall = wall
        self.environ = environ
        self.session_class = session_class or Session
        self.key_mode = self.settings.get("non_ascii_keys", "utf8")
        self._on_event = on_event                # stage R3: the recorder's marks (`_event`), or None
        self.event_errors = 0                    # ... an on_event that raised (counted, nothing else)
        self._lock = threading.Lock()
        self._file_lock = threading.Lock()       # one writer of terminal.json at a time: the newest state
        self._state = "idle"
        self._since = wall()
        self._why = ""
        self._exit_code = None
        self._session_id = None                  # the conversation `start {"resume": true}` continues
        self._running_flag = False               # what terminal.json says
        self._interrupted = False
        self._cols, self._rows = DEFAULT_COLS, DEFAULT_ROWS
        self._in_seq = 0
        setting = self.settings.get("program")
        self._program = (Path(setting.strip()).name if isinstance(setting, str) and setting.strip() else "") \
            or "claude.exe"
        self._run = None                         # the current _Run
        self._last_session = None                # the newest Session, for its figures
        self._token = 0
        self._visit_used = False                 # a program was started since the service's start or the last linger end
        self._closing = False
        self._reader_on = False
        self._ever_attached = False
        self._began = None
        self._no_reader_since = None
        self._last_key = None
        self._last_output = None
        self._poke = threading.Event()
        self._timer = None
        self._off = not enabled                  # stage S4: the switch, read under the lock
        self._off_threads = []                   # the `scdash-terminal-off` threads still ending a run
        stream.on_attach = self._attached
        stream.on_idle = self._idle

    # ------------------------------------------------------------------ life

    def begin(self):
        """When the service holds its lock: terminal.json read (a run cut off by the service's
        end is `interrupted`), the first status, the timer thread."""
        now = self.clock()
        kept = self._read_state_file()
        with self._lock:
            self._began = self._no_reader_since = now
            if kept is not None:
                self._session_id, running = kept
                self._running_flag = running
                if running:
                    self._interrupted = True
                    self.log.info("terminal: the last run was cut off by the service's end; the page is asked")
            self._publish()
        self._timer = threading.Thread(target=self._timers, name="scdash-terminal", daemon=True)
        self._timer.start()

    def close(self, timeout=STOP_SECONDS):
        """At the service's stop: the program and its tree ended (at most `timeout` seconds), the
        timer thread ended. terminal.json is left as it is, `running` true on purpose. Stage S4:
        every `scdash-terminal-off` thread still ending a run is joined too, within the same
        `timeout` (two quick flips can leave two), so the terminal is still ended first at a stop
        that comes during an off."""
        end = time.monotonic() + timeout
        with self._lock:
            self._closing = True
            rec, self._run = self._run, None
            self._token += 1
            if rec is not None:
                rec.stopped = True
            offs = list(self._off_threads)
        self._poke.set()
        if rec is not None and rec.session is not None:
            if not rec.session.stop(timeout):
                self.log.warning("terminal: the program's tree was not gone within %.0f s of the stop", timeout)
        for t in offs:
            t.join(max(0.0, end - time.monotonic()))
            if t.is_alive():
                self.log.warning("terminal: a run switched off was not ended within %.0f s of the stop", timeout)
        if self._timer is not None:
            self._timer.join(1.0)

    def busy(self):
        """True when a key came within 30 minutes or output within 60 seconds (BUILD-HISTORY §12: the window
        must not close under a conversation). Reads two times and never waits. Stage S4: no while
        the switch is off, so a switched-off terminal never holds the window open."""
        if self._off:
            return False
        now, key, out = self.clock(), self._last_key, self._last_output
        return (key is not None and now - key < BUSY_KEY_SECONDS) or (out is not None and now - out < BUSY_OUTPUT_SECONDS)

    # ------------------------------------------------------------------ the switch (stage S4)

    @property
    def enabled(self):
        return not self._off

    def switch(self, on):
        """Stage S4 (design/settings/S4-terminal-switch.md, "The terminal"): the one way to turn the
        terminal off or on while the service runs. Returns at once, whatever runs.

        Off: under the lock the gate is closed first (`_off`), so a start, a key or an attach that
        got past the route's check a moment earlier is refused here; then the run is ended as the
        linger ends one, whatever the state (`idle`, WHY_OFF, the exit code cleared, `interrupted`
        and `running` false, the autostart due again), and the stream starts a new run (none of the
        ended conversation's screen stays in memory or is replayed after an On). Outside the lock,
        on a thread of its own, terminal.json is written with `running` false, then the tree ended
        (`_finish_end`, at most 5 s). On: the gate opened, `interrupted` dropped and the autostart
        due, so the next reader starts a new conversation.

        Before `begin()` only the flags are set: no thread, no file, and `begin()` publishes the
        first status. A switch to the position it is in changes nothing."""
        on = bool(on)
        record = False
        with self._lock:
            if self._closing or self._off == (not on):
                return
            if self._began is None:                  # the service's first look, before begin()
                self._off = not on
                if on:
                    self._interrupted = False
                    self._visit_used = False
                    self._why = ""                   # not "switched off" while on (review T112)
                else:
                    self._why = WHY_OFF
                return
            if not on:
                self._off = True
                rec = self._end_run(WHY_OFF, linger=True)
                self.stream.new_run()
                # Started here, so `close()` never finds one it cannot join; it waits for this lock
                # in `_record` before it writes anything.
                t = threading.Thread(target=self._finish_end, args=(rec,), name="scdash-terminal-off", daemon=True)
                t.start()
                self._off_threads = [x for x in self._off_threads if x.is_alive()] + [t]
            else:
                self._off = False
                if self._interrupted:                # a cut-off run is let go, as after the 120 s
                    self._interrupted = False
                    self._running_flag = False
                    record = True
                self._visit_used = False
                self._why = ""                       # not "switched off" while on (review T112)
                self._publish()
        # no log line here: the service logs the one line of each flip ("terminal off (was on)")
        self._event("terminal on" if on else "terminal off")
        if record:
            self._record()
        self._poke.set()

    # ------------------------------------------------------------------ the routes (bodies checked by the service)

    def start(self, resume):
        with self._lock:
            if self._closing:
                return 503, {"error": "shutting down"}
            if self._off:
                return 503, {"error": OFF_ERROR}
            if self._state in ("starting", "running"):
                return 409, {"error": "already running"}
            token = self._claim("")
        self._launch(token, bool(resume))
        return 200, {"ok": True}

    def stop(self):
        with self._lock:
            if self._closing:
                return 503, {"error": "shutting down"}
            if self._off:
                return 503, {"error": OFF_ERROR}
            if self._run is None and self._state not in ("starting", "running"):
                return 200, {"ok": True}                # nothing runs: the state, its reason and `interrupted` stay
            rec = self._end_run(WHY_STOPPED)
        self._finish_end(rec)
        return 200, {"ok": True}

    def keys(self, seq, text):
        try:
            data = key_bytes(text, self.key_mode)
        except TerminalError as e:
            return 400, {"error": str(e)}
        with self._lock:
            if self._closing:
                return 503, {"error": "shutting down"}
            if self._off:
                return 503, {"error": OFF_ERROR}
            rec = self._run
            if rec is None or rec.session is None or rec.started is None or not rec.session.running:
                return 503, {"error": "not running"}
            if seq == self._in_seq:
                return 200, {"ok": True, "seq": seq}        # a retry after a lost answer: not written again
            if seq != self._in_seq + 1:
                return 409, {"error": "out of order", "expected": self._in_seq + 1}
            if not rec.session.write(data):
                return 503, {"error": "input is backed up"}
            self._in_seq = seq
            self._last_key = self.clock()
            self._publish()
        return 200, {"ok": True, "seq": seq}

    def size(self, cols, rows):
        with self._lock:
            if self._closing:
                return 503, {"error": "shutting down"}
            if self._off:
                return 503, {"error": OFF_ERROR}
            self._cols, self._rows = clamp_size(cols, rows)
            rec = self._run
            self._publish()
        if rec is not None and rec.session is not None:
            rec.session.resize(cols, rows)              # never blocks: the writer applies the newest
        return 200, {"ok": True}

    # ------------------------------------------------------------------ what `status` shows

    def info(self):
        """`status`'s block: no conversation id and no path."""
        now, wall = self.clock(), self.wall()
        with self._lock:
            state, since, reader, name = self._state, self._since, self._reader_on, self._program
            key, out, session = self._last_key, self._last_output, self._last_session
        stats = session.stats() if session is not None else {"processes": 0, "cpu_seconds": 0.0, "peak_memory": None}
        return {"enabled": True, "state": state, "seconds": max(0, int(wall - since)), "reader": reader,
                "program": _shown(name), "since_key_s": None if key is None else int(now - key),
                "since_output_s": None if out is None else int(now - out),
                "processes": stats.get("processes"), "cpu_seconds": stats.get("cpu_seconds"),
                "peak_memory": stats.get("peak_memory")}

    def status_object(self):
        with self._lock:
            return self._status_object()

    # ------------------------------------------------------------------ inside (the lock held where named)

    def _status_object(self):
        """Under the lock: the stream's status (CONTRACT.md, "The status object")."""
        return {"state": self._state, "since_ms": int(self._since * 1000), "exit_code": self._exit_code,
                "why": _shown(self._why), "resumable": self._session_id is not None,
                "interrupted": bool(self._interrupted and self._state == "idle"),
                "cols": self._cols, "rows": self._rows, "in_seq": self._in_seq, "program": _shown(self._program),
                "scrollback": self.settings.get("scrollback"), "caution": self.settings.get("caution")}

    def _publish(self):
        self.stream.set_status(self._status_object())

    def _set(self, state, why=None, exit_code=None):
        """Under the lock: a new state, published. `why` None keeps the one there."""
        if state != self._state:
            self.log.info("terminal: %s -> %s%s", self._state, state, "" if exit_code is None else " (code %s)" % exit_code)
        self._state = state
        self._since = self.wall()
        if why is not None:
            self._why = why
        self._exit_code = exit_code
        self._publish()

    def _claim(self, why):
        """Under the lock: a start is on its way (`starting`); its token."""
        self._token += 1
        self._visit_used = True
        self._interrupted = False
        self._set("starting", why=why)
        return self._token

    def _end_run(self, why, linger=False):
        """Under the lock: the current run ended by this object (stop, linger): `idle` with `why`,
        terminal.json to say `running` false. Returns the run, to be stopped outside the lock."""
        rec, self._run = self._run, None
        self._token += 1
        if rec is not None:
            rec.stopped = True
        self._interrupted = False
        self._running_flag = False
        if linger:
            self._visit_used = False              # the next reader gets an autostart again
        self._set("idle", why=why)
        return rec

    def _finish_end(self, rec):
        """Outside the lock: terminal.json written, then the run's tree ended. The file first: the
        state already says `idle`, and a service killed during the stop's wait (up to 5 s) must not
        find `running` true at its next start and call the run `interrupted` (T065 F3)."""
        self._record()
        if rec is not None and rec.session is not None:
            rec.session.stop(STOP_SECONDS)
        self._poke.set()

    def _settle(self, token, state, why):
        """A start that ended before a program ran: `missing` or `failed`, with the reason."""
        with self._lock:
            if token != self._token or self._closing:
                return
            self._run = None
            self._running_flag = False
            self._set(state, why=why)
        self._record()

    def _launch(self, token, resume):
        """Outside the lock: find the program, write the brief, start the Session. A fault nobody
        foresaw (an exception other than the ones `_launch_steps` turns into a reason) is logged by
        its type and leaves the state `failed`, never `starting`, with any Session it made stopped:
        from a route it would have been a 500, and from the stream's attach callback a silence."""
        try:
            self._launch_steps(token, resume)
        except Exception as e:                      # noqa: BLE001 - never left in `starting`
            self.log.warning("terminal: the start failed (%s)", type(e).__name__)
            self._abandon(token, "The program could not be started (%s)." % type(e).__name__)

    def _abandon(self, token, why):
        """Outside the lock: the start of `token` given up after a fault: `failed`, its Session (if
        it made one) stopped, terminal.json to say `running` false."""
        with self._lock:
            if token != self._token or self._closing:
                return
            rec, self._run = self._run, None
            self._token += 1
            if rec is not None:
                rec.stopped = True
            self._running_flag = False
            self._set("failed", why=why)
        if rec is not None and rec.session is not None:
            try:
                rec.session.stop(STOP_SECONDS)
            except Exception as e:                  # noqa: BLE001 - the state is set; the stop is best effort
                self.log.warning("terminal: the failed start's program could not be stopped (%s)", type(e).__name__)
        self._record()

    def _launch_steps(self, token, resume):
        s = self.settings
        program, reason = find_program(s.get("program"))
        if program is None:
            return self._settle(token, "missing", reason)
        try:
            brief_path = None
            if s.get("brief") is not None:
                text = compose_brief(self.root, s["brief"], s.get("brief_note", DEFAULT_NOTE))
                brief_path = self.files.write(BRIEF_FILE, text.encode("utf-8"))
            with self._lock:
                kept = self._session_id
            resume = bool(resume and kept)
            sid = kept if resume else str(uuid.uuid4())
            argv = command(program, brief_path, sid, resume, s.get("arguments") or (), lead=self.lead)
            env = child_environment(os.environ if self.environ is None else self.environ,
                                    persistent_environment_names())
        except TerminalError as e:
            return self._settle(token, "failed", str(e))
        except OSError as e:
            return self._settle(token, "failed", "the terminal's own files could not be written (%s)" % type(e).__name__)
        rec = _Run(token, resume, sid)
        with self._lock:
            if token != self._token or self._closing:
                return                              # stopped while it was being prepared
            try:
                rec.session = self.session_class(
                    argv[0], argv[1:], self.root, env, self._cols, self._rows, s.get("priority", "below_normal"),
                    lambda data: self._output(rec, data), lambda code, seconds: self._exited(rec, code, seconds),
                    log=self.log)
            except (TerminalError, ValueError) as e:
                self._run = None
                self._set("failed", why=str(e))
                return
            self._program = Path(program).name
            self._run = rec
            self._last_session = rec.session
            self._in_seq = 0
            rec.stream_run = self.stream.new_run()
            self._publish()
        try:
            rec.session.start()
        except TerminalError as e:
            return self._settle(token, "failed", str(e))
        with self._lock:
            rec.started = self.clock()
            current = self._run is rec and not rec.stopped
            if current:
                self._session_id = sid
                self._running_flag = True
                self.log.info("terminal: %s %s", "continued the conversation in" if resume else "started", self._program)
        if current:
            self._event("terminal started", {"resume": resume})
            self._record()
        self._poke.set()

    # ------------------------------------------------------------------ the Session's callbacks

    def _output(self, rec, data):
        """On the Session's reader thread: feed the stream, note the time. No lock of this object's."""
        self.stream.feed(data, run=rec.stream_run)
        now = self.clock()
        self._last_output = now
        if rec.first_output is None:
            rec.first_output = now
            self._poke.set()                        # `running` at the first output, from the timer thread

    def _exited(self, rec, code, seconds):
        """On the Session's finisher thread. A run that is not the current one, or that this object
        stopped, changes nothing: its state was set by the stop."""
        self._event("terminal ended", {"code": code if isinstance(code, int) and not isinstance(code, bool) else None,
                                       "job_empty": self._job_empty(rec)})
        token = None
        with self._lock:
            if self._run is not rec or rec.stopped or self._closing:
                return
            self._run = None
            self._running_flag = False
            at_once = code != 0 and seconds is not None and seconds < AT_ONCE_SECONDS and not rec.session.stopped
            if at_once and rec.resume:
                token = self._claim(WHY_RESUME_FAILED)
            elif at_once:
                self._set("failed", why="Claude ended at once (code %s)." % code, exit_code=code)
            else:
                self._set("exited", why="", exit_code=code)
        if token is not None:
            self._launch(token, False)
        else:
            self._record()

    @staticmethod
    def _job_empty(rec):
        """Stage R3: whether the run's job held no process once it ended (the session's last figures),
        or None when the session cannot say."""
        try:
            n = rec.session.stats().get("processes")
        except Exception:                        # noqa: BLE001 - a stand-in session, or no figures
            return None
        return n == 0 if isinstance(n, int) and not isinstance(n, bool) else None

    def _event(self, what, fields=None):
        """Stage R3, the session recorder: `on_event(what, fields)` with a fixed word and fixed words or
        numbers, from whatever thread made the mark. Guarded: a raise is counted in `event_errors` and
        changes nothing this class does."""
        cb = self._on_event
        if cb is None:
            return
        try:
            cb(what, fields or {})
        except Exception:                        # noqa: BLE001 - a mark never changes what this does
            self.event_errors += 1

    # ------------------------------------------------------------------ the stream's callbacks

    def _attached(self):
        """A reader has attached. Told outside the stream's lock, so it can come late: after that
        reader, and a newer one, have gone (T065 N1). So what counts is whether the stream holds a
        reader now: with none, nothing changes and nothing is started (the going was already told,
        and the linger runs on)."""
        token = None
        with self._lock:
            self._ever_attached = True
            if not self.stream.attached:
                return
            self._reader_on = True
            self._no_reader_since = None
            if (not self._closing and not self._off and self.settings.get("autostart") and self._state == "idle"
                    and not self._interrupted and not self._visit_used):
                token = self._claim("")
        if token is not None:
            self._launch(token, False)
        self._poke.set()

    def _idle(self):
        """The stream's last reader has gone. The stream calls this and `_attached` outside its
        lock, so a reloaded page's attach can come before the old page's going is told (T065 F2):
        a reader attached now means this news is old, and it is dropped. Asked under this object's
        lock: the stream marks a reader attached before it calls `_attached`, so whichever of the
        two takes the lock second sees the newer reader."""
        with self._lock:
            if self.stream.attached:
                return
            self._reader_on = False
            self._no_reader_since = self.clock()
        self._poke.set()

    # ------------------------------------------------------------------ the timers

    def _linger_from(self, rec):
        """Under the lock: when the run's linger started (the last reader gone, or its start)."""
        return max(self._no_reader_since if self._no_reader_since is not None else rec.started, rec.started)

    def _due(self):
        """Under the lock: the clock's next moment something is due, or None."""
        due, rec = [], self._run
        if self._state == "starting" and rec is not None and rec.started is not None:
            due.append(rec.started + RUNNING_AFTER_SECONDS)
        if self._interrupted and not self._ever_attached and self._began is not None:
            due.append(self._began + INTERRUPTED_SECONDS)
        if self._state in ("starting", "running") and rec is not None and rec.started is not None \
                and not self._reader_on and not self.stream.attached:
            due.append(self._linger_from(rec) + float(self.settings.get("linger_seconds", 60)))
        return min(due) if due else None

    def _timers(self):
        while True:
            with self._lock:
                if self._closing:
                    return
                due = self._due()
            self._poke.wait(None if due is None else max(0.0, due - self.clock()) + 0.01)
            self._poke.clear()
            try:
                self.tick()
            except Exception as e:                  # noqa: BLE001 - the timers must go on
                self.log.warning("terminal: a timer failed (%s)", type(e).__name__)

    def tick(self):
        """What is due now: `running` after the first output or two seconds, `interrupted` let go
        120 s after the service's start with no reader, the linger's end. Tests call it after
        moving the clock."""
        now = self.clock()
        ended, record = None, False
        with self._lock:
            if self._closing:
                return
            rec = self._run
            if self._state == "starting" and rec is not None and rec.started is not None and \
                    (rec.first_output is not None or now - rec.started >= RUNNING_AFTER_SECONDS):
                self._set("running")
            if self._interrupted and not self._ever_attached and self._began is not None and \
                    now - self._began >= INTERRUPTED_SECONDS:
                self._interrupted = False
                self._running_flag = False
                self.log.info("terminal: no page came back for the cut-off run; the next window gets a new one")
                self._publish()
                record = True
            if self._state in ("starting", "running") and rec is not None and rec.started is not None and \
                    not self._reader_on and not self.stream.attached and \
                    now - self._linger_from(rec) >= float(self.settings.get("linger_seconds", 60)):
                ended = self._end_run(WHY_LINGER, linger=True)
        if ended is not None:
            self._finish_end(ended)
        elif record:
            self._record()

    # ------------------------------------------------------------------ terminal.json

    def _read_state_file(self):
        """(session id, running) from terminal.json, or None when there is none that fits."""
        try:
            raw = self.files.read(STATE_FILE, STATE_FILE_MAX)
        except OSError:
            raw = None
        if not raw:
            return None
        try:
            obj = json.loads(raw.decode("utf-8"))
            sid = str(uuid.UUID(str(obj["session"])))
        except (ValueError, KeyError, TypeError, AttributeError):
            self.log.warning("terminal: %s is not one this service wrote; it is not used", STATE_FILE)
            return None
        return sid, obj.get("running") is True

    def _record(self):
        """terminal.json as the state is now: the newest writer writes the newest state."""
        with self._file_lock:
            with self._lock:
                sid, running = self._session_id, self._running_flag
            if sid is None:
                return
            try:
                self.files.write(STATE_FILE, json.dumps({"session": sid, "running": running}).encode("utf-8"))
            except OSError as e:
                self.log.warning("terminal: %s could not be written (%s)", STATE_FILE, type(e).__name__)
