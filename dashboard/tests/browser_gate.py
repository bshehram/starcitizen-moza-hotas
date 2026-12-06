"""The real-browser gate and the browser tripwire of the dashboard's tests (T349, part 1 of T347).

Why. On 2026-12-05 the suite's headless Edge locked the user's Windows account 13 times. Every Edge
or Chrome started with a fresh profile (a new temporary profile folder) asks Windows, a little
after start-up, whether the account's password is blank, by trying a sign-in with an empty one;
Windows counts each try as a wrong password and locks the account at 10 in 10 minutes (129 failed
logons that afternoon, all from the suite's browsers; T345). T347's fix is tools/headless.py, which
seeds each profile with the answer so the browser asks nothing, and guards every launch (T350). The
fix was proven on 2026-12-05 (stage P of T350), and since then real-browser tests run by default (T350
R22); in a test process no browser starts at all except through the helper.

The gate. `@real_browser` goes on a test class (or a test) that starts a real browser. It runs when
the environment variable SCDASH_BROWSER_TESTS is unset, empty or exactly "1" (`enabled()`). Any other
value ("0", "false", "off", "no", "00", " 1 ", anything) switches real-browser tests off: the test is
skipped with REASON, which names the variable, and the tripwire below refuses every browser start. On
a class that already has `@unittest.skipUnless(find_edge() ...)` it goes under that line, so on a PC
without Edge the older reason shows. A base class's gate holds for its subclasses. When the guard's
latch is set, or the account's bad-password count is not 0, a gated test does not skip: its browser
start raises (`headless.GuardTripped`, `headless.GuardUnavailable`) and the test errors, so a run
cannot pass quietly without its browser tests.

The tripwire. Importing this module wraps these ways of starting a program, which then refuse a
browser start before any process exists, with the gate on or off: `subprocess` (all of it,
through `Popen._execute_child`), `os.startfile`, `os.system`, and the `os.spawn*`, `os.exec*` and
`os.posix_spawn*` calls. Refused (`launch_refusal`): a program that is a browser (its file name,
without a trailing ".exe", in BROWSERS: Edge, Chrome, Chromium, the other Chromium browsers and
Firefox, which makes the same check; or the path SCDASH_EDGE or CARD_BROWSER names); a launcher
(LAUNCHERS: cmd and its `start`, PowerShell, explorer, rundll32, a POSIX shell, xdg-open, ...; or
shell=True, or `os.system`) with a word that names a browser or a web address or page, which is how
the default browser is started (`cmd /c start "" <url>`, `explorer <url>`, `rundll32
url.dll,FileProtocolHandler <url>`, `Start-Process <url>`, `microsoft-edge:<url>`); and a web address
or page given to `os.startfile`; and a batch file (`.cmd`, `.bat`) with a word that names a browser
(not a web address: the tests' stand-in `fakebrowser.cmd` is given URLs). Any other program passes
whatever its words say (`tasklist /fi
"imagename eq msedge.exe"`, `python -c "x='chrome'"`). The refusal raises BrowserLaunchRefused, a
RuntimeError and not an OSError, so code that handles a program that cannot be started (`except
OSError`) does not swallow it, and the test that reached it errors; it is also written to stderr.
Stand-ins keep working as long as they do not carry a browser's name: the tests' own are
`fakebrowser.cmd`, `notabrowser.exe` and plain Python processes.

The one start let through (T350 R19): with the gate on (`enabled()`), a start made inside
tools/headless.py's own launch call, in the same thread: `from_helper()`, which asks the helper's
`in_launch()`, of this repo's `tools/headless.py` only (`helper()`). With the gate off, nothing is let
through. So a test with a command line of its own is refused whether browser tests are on or off;
`test_page_browser.Edge` starts its browser through the helper.

Not covered: a process started without those calls (ctypes `CreateProcessW`, as winutil starts the
terminal's program; `_winapi.CreateProcess` called directly, as multiprocessing does), and the
children named below.

Python processes a test starts are covered too: the tripwire puts browser_tripwire/ (which holds
only a sitecustomize.py that loads this module) first on PYTHONPATH in this process's environment,
which every child inherits, and Python imports sitecustomize at start-up. Not covered: a child started
with -I, -E or -S, a Python with a `._pth` file (which ignores PYTHONPATH; test_launcher_window's
stand-in is one), a child given an environment of its own without PYTHONPATH, and any child that is
not Python. Every refusal, in
any process, also appends one line to the file SCDASH_BROWSER_REFUSALS names, when it is set:
run_parallel.py sets it for each run and fails the run when the file has lines, so a refusal a
child swallowed still fails the run.

How it is loaded. scdash_testlib imports it, and so every test file that imports scdash_testlib or
test_service_helpers; the test files that import neither import it themselves (test_browser_gate
checks that every test file does, one way or the other); and run_parallel.py imports it, so every
unit's process has it through PYTHONPATH before unittest starts. Standard library only.

What test_browser_gate checks in the source: a test class that calls `Edge(...)` itself, or through
a base class in the same module, carries the gate. A real browser started another way (a
module-level helper, setUpModule, a direct Popen of find_edge()'s path, a base class from another
module) is not found there; the tripwire refuses it at run time, as an error rather than a skip.
"""
import functools
import os
import re
import sys
import time
from pathlib import Path

VAR = "SCDASH_BROWSER_TESTS"                 # unset, "" or "1": real-browser tests run; any other value: off
REFUSALS_ENV = "SCDASH_BROWSER_REFUSALS"     # a file every refusal appends a line to (run_parallel's)
NAMED_ENV = ("SCDASH_EDGE", "CARD_BROWSER")  # paths the test pages and regen_cards.py take a browser from
HERE = Path(__file__).resolve().parent
SITE = HERE / "browser_tripwire"             # the folder put on children's PYTHONPATH

REASON = ("a real-browser test, switched off: SCDASH_BROWSER_TESTS is set to a value other than empty or 1 "
          "(unset, empty or 1 runs these tests, T350 R22); a run that switches them off says so in its report")

# File names without ".exe", lower case. Window.find_browser() returns msedge.exe or chrome.exe from
# App Paths and the install folders, or one of window.ON_PATH from PATH; regen_cards.py and
# gameplan.py look for the same programs.
BROWSERS = frozenset({
    "msedge", "msedge_proxy", "msedgewebview2", "microsoft-edge", "microsoft-edge-stable",
    "microsoft-edge-beta", "microsoft-edge-dev", "chrome", "chrome_proxy", "google-chrome",
    "google-chrome-stable", "google-chrome-beta", "google-chrome-unstable", "chromium", "chromium-browser",
    "brave", "brave-browser", "vivaldi", "opera", "firefox", "x-www-browser", "sensible-browser",
})
# Programs that start whatever their words name, a web address in the default browser included:
# `cmd /c start "" <url>`, `explorer <url>`, `rundll32 url.dll,FileProtocolHandler <url>`, PowerShell's
# `Start-Process <url>`, a POSIX shell, xdg-open. `start` is cmd's own command (shell=True, os.system).
LAUNCHERS = frozenset({"cmd", "start", "powershell", "pwsh", "explorer", "rundll32", "wscript", "cscript",
                       "mshta", "sh", "bash", "dash", "zsh", "xdg-open", "open", "gio", "gnome-open", "kde-open"})
WEB_ADDRESS = re.compile(r"(?i)(?:^|[^a-z0-9.+-])(?:https?|ftp|file|about|data|microsoft-edge|edge|chrome):")
WEB_FILES = (".html", ".htm", ".xhtml", ".shtml", ".svg", ".url", ".mht", ".mhtml", ".pdf")

# os calls that start a program (those this platform lacks are left alone): how each is read.
OS_CALLS = {"system": "shell", "startfile": "startfile"}
OS_CALLS.update((n, "program") for n in ("spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp",
                                         "spawnvpe", "execl", "execle", "execlp", "execlpe", "execv", "execve",
                                         "execvp", "execvpe", "posix_spawn", "posix_spawnp"))
MARK = "__browser_tripwire__"                # on every wrapper: the function it wraps (called through it)
KIND = "__browser_tripwire_kind__"           # on an os call's wrapper: how its arguments are read


class BrowserLaunchRefused(RuntimeError):
    """A browser start the tripwire stopped. A RuntimeError, so `except OSError` does not catch it."""


def enabled(environ=None):
    """True when real-browser tests are on: SCDASH_BROWSER_TESTS is unset, empty or exactly "1" (T350
    R22). Every other value is off, whatever it looks like ("0", "false", "off", "no", "00", " 1 ")."""
    env = os.environ if environ is None else environ
    return env.get(VAR, "") in ("", "1")


def real_browser(obj):
    """The gate: `obj` (a test class or a test) skipped with REASON unless enabled() at import."""
    import unittest
    return unittest.skipUnless(enabled(), REASON)(obj)


# ---------------------------------------------------------------- what names a browser

_TOKEN = re.compile(r'"([^"]*)"|(\S+)')


def _text(value):
    return os.fsdecode(value) if isinstance(value, (str, bytes, os.PathLike)) else None


def _words(text):
    """`text` itself, then its words (a quoted word whole)."""
    return [text] + [q or b for q, b in _TOKEN.findall(text)]


def _norm(path):
    return os.path.normcase(os.path.normpath(path))


def _named():
    """The paths SCDASH_EDGE and CARD_BROWSER name, normalized."""
    return {_norm(v.strip().strip('"')) for v in (os.environ.get(k) for k in NAMED_ENV) if v and v.strip()}


def _stem(word):
    """A program's name: the last part of a path, lower case, without a trailing ".exe"."""
    name = re.split(r"[\\/]", word.strip().strip("\"'"))[-1].lower()
    return name[:-4] if name.endswith(".exe") else name


def _browser_word(word, named):
    word = word.strip().strip("\"'")
    if not word:
        return False
    for piece in {word, word.rsplit("=", 1)[-1]}:          # `--browser=C:\...\msedge.exe` too
        if _stem(piece) in BROWSERS or (named and _norm(piece) in named):
            return True
    return False


def _web_word(word):
    """A web address anywhere in the word (`'https://...'`, `Start-Process('microsoft-edge:...')`) or a
    web page (`page.html`), which a launcher opens in the default browser."""
    w = word.strip().strip("\"'()")
    return bool(WEB_ADDRESS.search(w)) or w.lower().endswith(WEB_FILES)


def launch_refusal(args, executable=None, shell=False):
    """The word that makes a launch a browser start, or None. `args` is a command line or a list of
    words, as given to Popen. Refused: the program (`executable`, else the first word) when it is a
    browser (BROWSERS, or the path SCDASH_EDGE or CARD_BROWSER names); and, when the program is a
    launcher (LAUNCHERS) or `shell` is true, any word that names a browser or a web address or page;
    when it is a batch file (`.cmd`, `.bat`), any word that names a browser (a web address passes: the
    tests' stand-ins are batch files given URLs).
    Any other program passes, whatever its words say (`tasklist /fi "imagename eq msedge.exe"`,
    `python -c "x='chrome'"`): a Python child carries the tripwire itself."""
    named = _named()
    one = _text(args)
    if one is not None:
        items, first = [one], next(iter(q or b for q, b in _TOKEN.findall(one)), None)
    else:
        items = [t for t in map(_text, args) if t is not None]
        first = items[0] if items else None
    program = _text(executable) if executable is not None else first
    if program and _browser_word(program, named):
        return program
    if not shell and program and program.strip().strip("\"'").lower().endswith((".cmd", ".bat")):
        words = items[1:] if one is None else _words(one)[2:]     # the batch file's words, after its name
        for item in words:
            for word in _words(item):
                if _browser_word(word, named):
                    return word
        return None
    if shell or (program and _stem(program) in LAUNCHERS):
        for item in items:
            for word in _words(item):
                if _browser_word(word, named) or _web_word(word):
                    return word
    return None


def web_target(value):
    """`value` when it is a web address or a web page (what os.startfile opens in the browser)."""
    text = _text(value)
    if text is None:
        return None
    low = text.strip().strip('"').lower()
    return text if WEB_ADDRESS.match(low) or low.endswith(WEB_FILES) else None


def _os_refusal(kind, args, kw):
    """The word that makes an os call a browser start, or None."""
    if kind == "shell":                                    # os.system(command)
        return launch_refusal(_text(args[0]) if args else kw.get("command") or "", shell=True)
    if kind == "startfile":                                # os.startfile(path, operation, arguments, ...)
        path = args[0] if args else kw.get("filepath")
        extra = kw.get("arguments", args[2] if len(args) > 2 else None)
        words = [path] + ([extra] if _text(extra) else [])
        return launch_refusal(words) or web_target(path)
    flat = []                                              # spawn*(mode, path, args...), exec*(path, ...)
    for a in args:
        if _text(a) is not None:
            flat.append(a)
        elif isinstance(a, (list, tuple)):
            flat.extend(x for x in a if _text(x) is not None)
    return launch_refusal(flat)


# ---------------------------------------------------------------- the one start let through (R19)

HELPER = HERE.parent.parent / "tools" / "headless.py"


def _same_file(a, b):
    try:
        return _norm(str(Path(a).resolve())) == _norm(str(Path(b).resolve()))
    except (OSError, TypeError, ValueError):
        return False


def helper():
    """This repo's tools/headless.py as a module: the `headless` already imported when it is that file,
    else loaded from <repo>/tools under that name. None when a `headless` from another file is loaded
    or the helper cannot be loaded (then nothing is let through)."""
    mod = sys.modules.get("headless")
    if mod is not None:
        return mod if _same_file(getattr(mod, "__file__", None) or "", HELPER) else None
    import importlib.util
    mod = None
    try:
        spec = importlib.util.spec_from_file_location("headless", HELPER)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["headless"] = mod
        spec.loader.exec_module(mod)
        return mod
    except Exception:                                      # noqa: BLE001 - no helper: nothing is let through
        if mod is not None and sys.modules.get("headless") is mod:
            sys.modules.pop("headless", None)
        return None


def from_helper():
    """True only while this thread is inside the helper's own Popen / run call (`headless.in_launch()`)."""
    try:
        mod = helper()
        return mod is not None and mod.in_launch() is True
    except Exception:                                      # noqa: BLE001
        return False


def let_through():
    """A browser start the tripwire found is let through only when the gate is on and it comes from the
    helper's own launch (R19); with the gate off, never."""
    return enabled() and from_helper()


# ---------------------------------------------------------------- the tripwire

def _note(what, hit):
    """One line in the run's refusals file, when one is named. Never raises."""
    target = os.environ.get(REFUSALS_ENV)
    if not target:
        return
    try:
        with open(target, "a", encoding="utf-8") as f:
            f.write("%s pid %d, %s: %s (in %s)\n" % (time.strftime("%H:%M:%S"), os.getpid(), what, hit,
                                                      " ".join(sys.argv[:3]) or "?"))
    except OSError:
        pass


def refuse(what, hit):
    """Writes the refusal down (the run's file, and stderr, so a plain unittest run shows one a child
    swallowed), then raises BrowserLaunchRefused."""
    _note(what, hit)
    if enabled():
        text = ("refused to start a browser (%s, through %s): in a test process a browser starts only through "
                "tools/headless.py (headless.start / headless.run, or test_page_browser.Edge, which uses it), which "
                "seeds the profile so the browser tries no blank-password Windows sign-in; those locked the account "
                "(T345, T347). A stand-in must not carry a browser's name." % (hit, what))
    else:
        text = ("refused to start a browser (%s, through %s): real-browser tests are switched off, because "
                "SCDASH_BROWSER_TESTS is set to a value other than empty or 1, and then no browser starts from a test "
                "process (T347, T350). A test that starts a real browser on purpose carries @browser_gate.real_browser; "
                "a stand-in must not carry a browser's name. Unset SCDASH_BROWSER_TESTS, or set it to 1, to turn "
                "real-browser tests on; even then a browser starts only through tools/headless.py." % (hit, what))
    try:
        sys.stderr.write("[browser_gate, pid %d] %s\n" % (os.getpid(), text))
        sys.stderr.flush()
    except (OSError, ValueError, AttributeError):
        pass
    raise BrowserLaunchRefused(text)


def guard(fn, what, kind):
    """`fn` (an os call) wrapped: a call that would start a browser (`_os_refusal`, read as `kind`)
    raises BrowserLaunchRefused before anything runs. The wrapper calls the function in its MARK
    attribute, so a test can put a recorder there and call the installed wrapper safely."""
    @functools.wraps(fn)
    def guarded(*args, **kw):
        hit = _os_refusal(kind, args, kw)
        if hit and not let_through():
            refuse(what, hit)
        return getattr(guarded, MARK)(*args, **kw)
    setattr(guarded, MARK, fn)
    setattr(guarded, KIND, kind)
    return guarded


def _guard_execute_child(original):
    """Popen._execute_child(self, args, executable, preexec_fn, close_fds, pass_fds, cwd, env,
    startupinfo, creationflags, shell, ...): the one place every subprocess call goes through, on
    every platform, with `args` and `executable` as given to Popen. Args that are neither a string
    nor a path (a generator, a map) are read into a list once, checked, and that list is passed on.
    `shell` is found by its place in `original`'s signature and read as true or false (`shell=1` too)."""
    import inspect
    try:
        at = list(inspect.signature(original).parameters).index("shell") - 3     # after self, args, executable
    except (TypeError, ValueError):
        at = 7                                             # its place in CPython 3.8 to 3.14, Windows and POSIX

    @functools.wraps(original)
    def _execute_child(self, args, executable, *rest, **kw):
        if _text(args) is None:
            args = list(args)
        shell = bool(rest[at]) if 0 <= at < len(rest) else bool(kw.get("shell"))
        hit = launch_refusal(args, executable, shell)
        if hit and not let_through():
            refuse("subprocess", hit)
        return original(self, args, executable, *rest, **kw)
    setattr(_execute_child, MARK, original)
    return _execute_child


def armed():
    """True when this process's subprocess module carries the tripwire."""
    import subprocess
    return hasattr(subprocess.Popen._execute_child, MARK)


def install():
    """Arms the tripwire in this process and its Python children, with the gate on or off (with it on,
    the helper's own starts are let through, R19). Safe to call again. Returns True when it is armed."""
    import subprocess
    if not hasattr(subprocess.Popen._execute_child, MARK):
        subprocess.Popen._execute_child = _guard_execute_child(subprocess.Popen._execute_child)
    for name, kind in OS_CALLS.items():
        fn = getattr(os, name, None)
        if fn is not None and not hasattr(fn, MARK):
            setattr(os, name, guard(fn, "os." + name, kind))
    arm_children()
    return True


def arm_children(environ=None):
    """Puts SITE first on PYTHONPATH in `environ` (this process's environment by default), once."""
    env = os.environ if environ is None else environ
    site = str(SITE)
    parts = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
    if not any(_norm(p) == _norm(site) for p in parts):
        env["PYTHONPATH"] = os.pathsep.join([site] + parts)


def refusals(path):
    """The lines of a refusals file, or [] when there is none."""
    try:
        return [ln for ln in Path(path).read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
    except OSError:
        return []


def status():
    """One line for a run's console: whether real-browser tests run, and whether the tripwire is armed."""
    if enabled():
        return ("[browser tests: ON (%s unset, empty or 1): real browsers start only through tools/headless.py; any "
                "other browser start from a test process is refused]" % VAR)
    return ("[browser tests: OFF (%s=%r, switched off: any value but empty or 1): they skip, and a browser start "
            "from any test process is refused]" % (VAR, os.environ.get(VAR, "")))


install()
