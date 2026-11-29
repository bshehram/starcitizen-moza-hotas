"""The Claude terminal's program: one run of one program in a pseudo-console (PLAN §4, §8, stage 4b).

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
import logging
import os
import stat
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from . import winutil

DEFAULT_NOTE = ("This session was started by the dashboard's terminal panel. The brief below applies to "
                "every message. Do not run its ramp-up unless the user asks for one.")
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
    that name (`persistent_names`), and with TERM=xterm-256color and COLORTERM=truecolor. Pure.

    Why: the service is often started from inside a Claude Code session and inherits about twenty
    of its variables, a messaging token among them [seen 2026-11-28]; handed on, they would tell
    the dashboard's Claude it is a child of that session."""
    keep = {str(n).upper() for n in persistent_names}
    out = {}
    for name, value in dict(base).items():
        up = str(name).upper()
        if up.startswith(ENV_DROP_PREFIXES) and up not in keep:
            continue
        if up in ("TERM", "COLORTERM"):
            continue
        out[name] = value
    out["TERM"] = "xterm-256color"
    out["COLORTERM"] = "truecolor"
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
