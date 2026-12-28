"""The one door between the installer and the PC (plan T1194, section 11.1).

Every module of the installer reaches Windows, the disk, the registry, other programs and the person only
through a `World`:

- `RealWorld` does it;
- `DryWorld` wraps another world: what only looks goes through, what would change something is printed as
  `would: <what>` and not done (requirement R2);
- the tests' `FakeWorld` (`tools/install_test_support.py`) plays a PC written down as a dict.

Each method of `World` is marked `@reads` or `@changes`. A changing method that `DryWorld` has no words for
raises `NotInADryRun` there, so a new one cannot slip through a dry run in silence.

**Running a program.** `run` counts as a change unless the caller says `changes=False`, and that is accepted
only for a command `only_reads` knows (a `--version`, a status, a check). So `run([winget, "install", ...],
changes=False)` is an error in every world, not a surprise in a dry run. A program is named by its full path,
never by a bare name that Windows would look for in the current folder; `which` and `system32` give full
paths. The arguments are a list (R13), and there is always a timeout.

**What is printed.** `say` and `ask` pass every line through `shown`, which writes the person's profile folder
as `%USERPROFILE%`.

Paths are strings with backslashes, joined with `join`. Python 3.12 or newer, standard library only.
"""
import csv
import datetime
import fnmatch
import importlib.util
import io
import ntpath
import os
import platform
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import namedtuple
from pathlib import Path

try:
    import winreg
except ImportError:                      # not Windows: the tests that need the registry are skipped there
    winreg = None

join = ntpath.join
ROOT = Path(__file__).resolve().parent.parent.parent           # the repo this copy of the installer sits in

PROFILE_WORD = "%USERPROFILE%"
USER_ENV_KEY = "HKCU\\Environment"
KEPT_LINES = 20000                       # of a program's output: the newest
AFTER_EXIT_S = 2.0                       # how long to wait for the rest of the output of a program that ended
TICK_S = 1.0                             # `on_line(None)` this often while a program prints nothing
OVER_S = 15                              # between two of `say_over`'s lines when the output is not a console
REPLACE_TRIES = 20                       # a virus scanner may hold a new file for a moment

# What a run gave. `code` is the exit code, None when there is none; `why` is "" for a program that ended by
# itself, else "missing" (no such file), "denied" (Windows would not start it), "timeout" or "failed".
Ran = namedtuple("Ran", "code out why")

# The one line that asks a Python for its version and its bits (plan, section 5.1 step 3).
PYTHON_PROBE = "import sys,struct;print('%d.%d.%d %d'%(sys.version_info[:3]+(struct.calcsize('P')*8,)))"
POWERSHELL_PROBE = "$PSVersionTable.PSVersion.ToString()"


class NotInADryRun(Exception):
    """A change was asked of a dry run that has no words for it. It was not made."""


def reads(method):
    method.changes_something = False
    return method


def changes(method):
    method.changes_something = True
    return method


# -- which commands only look --------------------------------------------------------------------

VERSION_ONLY = ("winget", "cargo", "rustc", "rustup", "protoc")
READING_SCRIPTS = {                      # a script of the repo and the first words after it
    "scsdk.py": (("check",),),
    "scffb.py": (("status",), ("probe",), ("sdk", "verify")),
    "scdash.py": (("status",),),
    "guide.py": (("check",), ("status",)),
    "validate_actionmaps.py": ((),),
}


def program_name(path):
    """`python` for C:\\...\\Python.EXE."""
    name = ntpath.basename(path).lower()
    return name[:-4] if name.endswith(".exe") else name


def only_reads(args):
    """True for the commands the installer uses to look: each is named here, everything else changes."""
    name, rest = program_name(args[0]), [str(a) for a in args[1:]]
    if name in VERSION_ONLY:
        return rest == ["--version"]
    if name == "vswhere":
        return True
    if name == "schtasks":
        return rest[:1] == ["/Query"]
    if name == "scbridge":
        return rest[:1] == ["facts"]
    if name == "powershell":
        return rest == ["-NoLogo", "-NoProfile", "-Command", POWERSHELL_PROBE]
    if name != "python":
        return False
    if rest[:2] == ["-X", "utf8"]:
        rest = rest[2:]
    if rest == ["-c", PYTHON_PROBE] or rest[:3] == ["-m", "pip", "show"]:
        return True
    forms = READING_SCRIPTS.get(ntpath.basename(rest[0]).lower(), ()) if rest else ()
    return any(tuple(rest[1:1 + len(form)]) == form for form in forms)


def checked_args(args, changing):
    """The command as a list of strings, or ValueError for one no world may run."""
    if isinstance(args, str) or not args:
        raise ValueError("a command is a list: the program and its arguments")
    args = [str(a) for a in args]
    if not is_full(args[0]):
        raise ValueError("%r is not a full path: use which() or system32()" % args[0])
    if not changing and not only_reads(args):
        raise ValueError("%s is not a command that is known to change nothing" % command_words(args))
    return args


def is_full(path):
    """A path with its drive (or its server) and its root: it means the same from every folder."""
    drive, rest = ntpath.splitdrive(path)
    return bool(drive) and rest[:1] in ("\\", "/")


def command_words(args):
    """A command as a person would type it, for a printed line; nothing is ever started from this text."""
    return subprocess.list2cmdline([str(a) for a in args])


# -- the world -----------------------------------------------------------------------------------

class World:
    """What every world can do. The small methods without a mark are made of the marked ones."""

    # looking

    @reads
    def windows(self):
        """(build number, 32 or 64), such as (26300, 64)."""
        raise NotImplementedError

    @reads
    def this_python(self):
        """The full path of the Python that runs the installer."""
        raise NotImplementedError

    @reads
    def env(self, name):
        """A variable of this process, or None."""
        raise NotImplementedError

    @reads
    def reg_exists(self, key):
        """Whether a key such as `HKLM\\SYSTEM\\...` exists."""
        raise NotImplementedError

    @reads
    def reg_subkeys(self, key):
        """The names under a key; an empty list when the key is not there."""
        raise NotImplementedError

    @reads
    def reg_value(self, key, name):
        """A value of a key ("" is the default value), or None."""
        raise NotImplementedError

    @reads
    def is_file(self, path):
        raise NotImplementedError

    @reads
    def is_dir(self, path):
        raise NotImplementedError

    @reads
    def is_link(self, path):
        """A symbolic link or a junction."""
        raise NotImplementedError

    @reads
    def real_path(self, path):
        """The path with every link in it followed."""
        raise NotImplementedError

    @reads
    def list_dir(self, path):
        """The names in a folder, sorted; an empty list when it cannot be read."""
        raise NotImplementedError

    @reads
    def read_bytes(self, path):
        """A file's bytes. Raises OSError."""
        raise NotImplementedError

    @reads
    def file_size(self, path):
        """A file's size in bytes. Raises OSError."""
        raise NotImplementedError

    @reads
    def free_bytes(self, path):
        """The free bytes of the drive that holds `path` (which need not exist), or None."""
        raise NotImplementedError

    @reads
    def processes(self):
        """The running programs' file names in lower case, or None when the list cannot be read."""
        raise NotImplementedError

    @reads
    def now(self):
        """The local time, with its offset."""
        raise NotImplementedError

    @reads
    def monotonic(self):
        raise NotImplementedError

    @reads
    def sleep(self, seconds):
        raise NotImplementedError

    @reads
    def print_line(self, text):
        """The console, for `say` alone."""
        raise NotImplementedError

    @reads
    def read_line(self, prompt):
        """The console, for `ask` alone."""
        raise NotImplementedError

    # changing

    @changes
    def run(self, args, timeout, env=None, attached=False, changes=True, cwd=None, on_line=None):
        """Run a program and give a `Ran`. `env` is added to this process's environment. `attached`: it has
        the console to itself and `out` is empty. `changes=False` only for what `only_reads` knows.
        `on_line(line)` gets each line as it comes, and None about once a second while none does."""
        raise NotImplementedError

    @changes
    def write_bytes(self, path, data, new=False, flush=False):
        """Write a file; with `new`, FileExistsError when there is one; with `flush` it is on the disk itself when
        this returns, so that a power cut after it cannot leave zeros in its place. Raises OSError."""
        raise NotImplementedError

    @changes
    def replace(self, source, target):
        """Move a file over another in one step. Raises OSError."""
        raise NotImplementedError

    @changes
    def remove_file(self, path):
        raise NotImplementedError

    @changes
    def make_dir(self, path):
        """Make a folder and the ones above it; nothing when it is there."""
        raise NotImplementedError

    @changes
    def remove_dir(self, path):
        """Remove an empty folder. Raises OSError for one that is not."""
        raise NotImplementedError

    @changes
    def set_user_env(self, name, value):
        """Set a variable of the user (`HKCU\\Environment`) and tell the running programs."""
        raise NotImplementedError

    @changes
    def remove_user_env(self, name):
        raise NotImplementedError

    @changes
    def write_shortcut(self, path, target, arguments=(), folder=None, description="", icon=None):
        """Write a `.lnk`; `arguments` is a list, `icon` a file. Raises OSError."""
        raise NotImplementedError

    # made of the others

    def say(self, text=""):
        """Print a text; every line goes through `shown`."""
        for line in str(text).split("\n"):
            self.print_line(self.shown(line))

    def say_over(self, text):
        """Print a line that the next one of these writes over: a count that moves. Here it is an ordinary
        line; the real console rewrites it."""
        self.say(text)

    def ask(self, prompt):
        """The person's answer without the blanks around it, or None when there is no more input."""
        answer = self.read_line(self.shown(prompt))
        return None if answer is None else answer.strip()

    def shown(self, text):
        """`text` with the person's profile folder as %USERPROFILE%, in any case and with either slash."""
        for folder in self.profile_folders():
            parts = [re.escape(p) for p in re.split(r"[\\/]+", folder)]
            text = re.sub(r"[\\/]+".join(parts) + r"(?![\w-]|\.\w)", lambda m: PROFILE_WORD, text, flags=re.I)
        return text

    def profile_folders(self):
        """The profile folder's names, the longest first: USERPROFILE, and the short form (`EXAMPL~1`) that
        TEMP may hold."""
        found = [self.env("USERPROFILE") or ""]
        for name in ("TEMP", "TMP"):
            temp = (self.env(name) or "").rstrip("\\/")
            if temp.lower().endswith("\\appdata\\local\\temp"):
                found.append(temp[:-len("\\appdata\\local\\temp")])
        found = {f.rstrip("\\/") for f in found if ntpath.splitdrive(f)[1].strip("\\/")}
        return sorted(found, key=len, reverse=True)

    def user_env(self, name):
        """A variable of the user as a new program would get it, or None."""
        return self.reg_value(USER_ENV_KEY, name)

    def which(self, name):
        """`name`.exe on PATH as a full path, or None. The current folder is not looked at."""
        for folder in (self.env("PATH") or "").split(";"):
            folder = folder.strip().strip('"')
            if is_full(folder) and self.is_file(join(folder, name + ".exe")):
                return join(folder, name + ".exe")
        return None

    def system32(self, name):
        return join(self.env("SystemRoot") or "C:\\Windows", "System32", name)

    def folders_like(self, folder, pattern):
        """The folders in `folder` whose name fits a pattern such as `Google.Protobuf_*`, as full paths."""
        names = [n for n in self.list_dir(folder) if fnmatch.fnmatchcase(n.lower(), pattern.lower())]
        return [join(folder, n) for n in names if self.is_dir(join(folder, n))]

    def is_running(self, program):
        """Whether a program such as `StarCitizen.exe` runs; None when that cannot be told."""
        running = self.processes()
        return None if running is None else program.lower() in running


READS = tuple(n for n, m in vars(World).items() if getattr(m, "changes_something", None) is False)
CHANGES = tuple(n for n, m in vars(World).items() if getattr(m, "changes_something", None) is True)


# -- the dry run ---------------------------------------------------------------------------------

class DryWorld(World):
    """Another world with its hands tied: it looks, and says what it would do."""

    def __init__(self, world):
        self.world = world

    def would(self, words):
        self.world.say("would: " + words)

    def run(self, args, timeout, env=None, attached=False, changes=True, cwd=None, on_line=None):
        args = checked_args(args, changes)
        if not changes:
            return self.world.run(args, timeout, env=env, attached=attached, changes=False, cwd=cwd,
                                  on_line=on_line)
        self.would("run " + command_words(args))
        return Ran(0, "", "")

    def write_bytes(self, path, data, new=False, flush=False):
        self.would("write %s (%d bytes)" % (path, len(data)))

    def replace(self, source, target):
        self.would("replace %s with %s" % (target, source))

    def remove_file(self, path):
        self.would("delete " + path)

    def make_dir(self, path):
        if not self.world.is_dir(path):
            self.would("make the folder " + path)

    def remove_dir(self, path):
        self.would("remove the folder " + path)

    def set_user_env(self, name, value):
        self.would("set the user variable %s to %s" % (name, value))

    def remove_user_env(self, name):
        self.would("remove the user variable " + name)

    def write_shortcut(self, path, target, arguments=(), folder=None, description="", icon=None):
        self.would("write the shortcut %s, which runs %s" % (path, command_words([target, *arguments])))


def _passed_on(name):
    def method(self, *args, **kwargs):
        return getattr(self.world, name)(*args, **kwargs)
    return method


def _refused(name):
    def method(self, *args, **kwargs):
        raise NotInADryRun("%s has no form for a dry run; nothing was changed" % name)
    return method


for _name in READS:
    setattr(DryWorld, _name, _passed_on(_name))
for _name in CHANGES:
    if _name not in vars(DryWorld):
        setattr(DryWorld, _name, _refused(_name))


# -- this PC -------------------------------------------------------------------------------------

def _hive(key):
    """The hive's handle and the rest of `HKCU\\a\\b`."""
    hive, _, rest = key.partition("\\")
    return {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE}[hive], rest


class RealWorld(World):
    """This PC."""

    def __init__(self):
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):         # a name the window's code page lacks must not stop a run
                stream.reconfigure(errors="replace")
        self._over, self._over_next = 0, 0.0           # the length of a `say_over` line, and when the next may come

    def windows(self):
        return sys.getwindowsversion().build, 64 if platform.machine().endswith("64") else 32

    def this_python(self):
        return sys.executable

    def env(self, name):
        return os.environ.get(name)

    def _open(self, key):
        hive, rest = _hive(key)
        return winreg.OpenKeyEx(hive, rest, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY)

    def reg_exists(self, key):
        try:
            self._open(key).Close()
            return True
        except OSError:
            return False

    def reg_subkeys(self, key):
        names = []
        try:
            with self._open(key) as opened:
                while True:
                    names.append(winreg.EnumKey(opened, len(names)))
        except OSError:                                # no such key, or no more names
            return names

    def reg_value(self, key, name):
        try:
            with self._open(key) as opened:
                return winreg.QueryValueEx(opened, name)[0]
        except OSError:
            return None

    def is_file(self, path):
        return os.path.isfile(path)

    def is_dir(self, path):
        return os.path.isdir(path)

    def is_link(self, path):
        return os.path.islink(path) or os.path.isjunction(path)

    def real_path(self, path):
        return os.path.realpath(path)

    def list_dir(self, path):
        try:
            return sorted(os.listdir(path))
        except OSError:
            return []

    def read_bytes(self, path):
        with open(path, "rb") as f:
            return f.read()

    def file_size(self, path):
        return os.path.getsize(path)

    def free_bytes(self, path):
        path = os.path.abspath(path)
        while not os.path.isdir(path):
            above = os.path.dirname(path)
            if above == path:
                return None
            path = above
        try:
            return shutil.disk_usage(path).free
        except OSError:
            return None

    def processes(self):
        try:
            done = subprocess.run([self.system32("tasklist.exe"), "/FO", "CSV", "/NH"], capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=30, creationflags=_no_window())
        except (OSError, subprocess.TimeoutExpired):
            return None
        rows = csv.reader(io.StringIO(done.stdout.decode("utf-8", "replace")))
        names = [row[0].lower() for row in rows if len(row) > 1]     # the file names are the same in any language
        return names if done.returncode == 0 and names else None

    def now(self):
        return datetime.datetime.now().astimezone()

    def monotonic(self):
        return time.monotonic()

    def sleep(self, seconds):
        time.sleep(seconds)

    def print_line(self, text):
        self._end_over()
        print(text, flush=True)

    def say_over(self, text):
        text = self.shown(text)
        if sys.stdout.isatty():
            print("\r" + text.ljust(self._over), end="", flush=True)
            self._over = len(text)
        elif time.monotonic() >= self._over_next:
            print(text, flush=True)
            self._over_next = time.monotonic() + OVER_S

    def _end_over(self):
        if self._over:
            print()
            self._over = 0

    def read_line(self, prompt):
        self._end_over()
        try:
            return input(prompt)
        except EOFError:
            return None

    def run(self, args, timeout, env=None, attached=False, changes=True, cwd=None, on_line=None):
        args = checked_args(args, changes)
        full = dict(os.environ)
        full.update(env or {})
        full["PYTHONUTF8"] = "1"
        if not changes:
            full["PYTHONDONTWRITEBYTECODE"] = "1"      # a look leaves no __pycache__ behind
        ways = {} if attached else {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE,
                                    "stderr": subprocess.STDOUT, "creationflags": _no_window()}
        try:
            started = subprocess.Popen(args, env=full, cwd=cwd, **ways)
        except FileNotFoundError:
            return Ran(None, "", "missing")
        except OSError as e:                           # 5: access denied; 740: it asks for an administrator
            return Ran(None, str(e), "denied" if getattr(e, "winerror", None) in (5, 740) else "failed")
        ended_by = time.monotonic() + timeout
        lines = []
        try:
            on_time = attached or self._read(started, ended_by, lines, on_line)
            if on_time:
                started.wait(max(0.1, ended_by - time.monotonic()))
        except subprocess.TimeoutExpired:
            on_time = False
        except BaseException:                          # Ctrl+C above all: leave nothing of ours running
            self._end(started)
            raise
        out = "\n".join(lines[-KEPT_LINES:])
        if not on_time:
            self._end(started)
            return Ran(None, out, "timeout")
        return Ran(started.returncode, out, "")

    def _read(self, started, ended_by, lines, on_line):
        """Take the program's lines until it ends; False when the time is up. A program it started and left
        running (a service) may hold the pipe open: the reading stops shortly after the program itself."""
        waiting = queue.Queue()

        def pump():
            for raw in iter(started.stdout.readline, b""):
                waiting.put(raw)
            started.stdout.close()
            waiting.put(None)

        threading.Thread(target=pump, daemon=True).start()
        heard, gone = time.monotonic(), None
        while True:
            try:
                raw = waiting.get(timeout=0.2)
            except queue.Empty:
                raw = b""
            now = time.monotonic()
            if raw is None:
                return True
            if raw:
                heard = now
                lines.append(raw.decode("utf-8", "replace").rstrip("\r\n"))
                if len(lines) > 2 * KEPT_LINES:
                    del lines[:KEPT_LINES]
                if on_line:
                    on_line(lines[-1])
            elif on_line and now - heard >= TICK_S:
                heard = now
                on_line(None)
            if now >= ended_by:
                return False
            if not raw and started.poll() is not None:
                gone = gone or now
                if now - gone >= AFTER_EXIT_S:
                    return True

    def _end(self, started):
        """End a program this world started, and what it started: by its own process id only."""
        if started.poll() is None and sys.platform == "win32":
            subprocess.run([self.system32("taskkill.exe"), "/T", "/F", "/PID", str(started.pid)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=_no_window(), timeout=30)
        if started.poll() is None:
            started.kill()
        started.wait(10)

    def write_bytes(self, path, data, new=False, flush=False):
        with open(path, "xb" if new else "wb") as f:
            f.write(data)
            if flush:
                f.flush()
                os.fsync(f.fileno())

    def replace(self, source, target):
        for left in range(REPLACE_TRIES - 1, -1, -1):
            try:
                os.replace(source, target)
                return
            except PermissionError:
                if not left:
                    raise
                time.sleep(0.1)

    def remove_file(self, path):
        os.remove(path)

    def make_dir(self, path):
        os.makedirs(path, exist_ok=True)

    def remove_dir(self, path):
        os.rmdir(path)

    def set_user_env(self, name, value):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        _tell_windows()

    def remove_user_env(self, name):
        try:
            with winreg.OpenKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, name)
        except FileNotFoundError:
            return
        _tell_windows()

    def write_shortcut(self, path, target, arguments=(), folder=None, description="", icon=None):
        _winutil().write_shortcut(path, target, subprocess.list2cmdline([str(a) for a in arguments]), folder,
                                  description, (icon, 0) if icon else None)


def _no_window():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _tell_windows():
    """Tell the running programs that the user's variables changed (WM_SETTINGCHANGE), so that a program
    started from the Start menu gets the new value without a new sign-in."""
    import ctypes
    from ctypes import wintypes
    send = ctypes.windll.user32.SendMessageTimeoutW
    send.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPCWSTR, wintypes.UINT, wintypes.UINT,
                     ctypes.c_void_p)
    send(0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, None)     # every top-level window; skip one that hangs


def _winutil():
    """The dashboard's own writer of shortcuts, `dashboard/scdash/winutil.py`, loaded by its file: it needs
    nothing else of the dashboard."""
    path = ROOT / "dashboard" / "scdash" / "winutil.py"
    spec = importlib.util.spec_from_file_location("scinstall_winutil", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
