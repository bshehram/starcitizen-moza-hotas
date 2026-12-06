"""The real-browser gate and the browser tripwire of the dashboard's tests (T349, part 1 of T347).

Why. On 2026-12-05 the suite's headless Edge locked the user's Windows account 13 times. Every Edge
or Chrome started with a fresh profile (a new temporary `--user-data-dir`) asks Windows, a little
after start-up, whether the account's password is blank, by trying a sign-in with an empty one;
Windows counts each try as a wrong password and locks the account at 10 in 10 minutes (129 failed
logons that afternoon, all from the suite's browsers; T345). Until T347's proper fix is in and
proven, no test starts a real browser unless the run asks for it.

The gate. `@real_browser` goes on a test class (or a test) that starts a real browser: it is skipped
unless the environment variable SCDASH_BROWSER_TESTS is exactly "1", with REASON as the skip's
reason. On a class that already has `@unittest.skipUnless(find_edge() ...)` it goes under that
line, so on a PC without Edge the older reason shows. A base class's gate holds for its subclasses.

The tripwire. Unless SCDASH_BROWSER_TESTS is "1", importing this module wraps these ways of starting
a program, which then refuse a browser start before any process exists: `subprocess` (all of it,
through `Popen._execute_child`), `os.startfile`, `os.system`, and the `os.spawn*`, `os.exec*` and
`os.posix_spawn*` calls. Refused (`launch_refusal`): a program that is a browser (its file name,
without a trailing ".exe", in BROWSERS: Edge, Chrome, Chromium, the other Chromium browsers and
Firefox, which makes the same check; or the path SCDASH_EDGE or CARD_BROWSER names); a launcher
(LAUNCHERS: cmd and its `start`, PowerShell, explorer, rundll32, a POSIX shell, xdg-open, ...; or
shell=True, or `os.system`) with a word that names a browser or a web address or page, which is how
the default browser is started (`cmd /c start "" <url>`, `explorer <url>`, `rundll32
url.dll,FileProtocolHandler <url>`, `Start-Process <url>`, `microsoft-edge:<url>`); and a web address
or page given to `os.startfile`. Any other program passes whatever its words say (`tasklist /fi
"imagename eq msedge.exe"`, `python -c "x='chrome'"`). The refusal raises BrowserLaunchRefused, a
RuntimeError and not an OSError, so code that handles a program that cannot be started (`except
OSError`) does not swallow it, and the test that reached it errors; it is also written to stderr.
Stand-ins keep working as long as they do not carry a browser's name: the tests' own are
`fakebrowser.cmd`, `notabrowser.exe` and plain Python processes.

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

VAR = "SCDASH_BROWSER_TESTS"                 # "1": real-browser tests run, and there is no tripwire
REFUSALS_ENV = "SCDASH_BROWSER_REFUSALS"     # a file every refusal appends a line to (run_parallel's)
NAMED_ENV = ("SCDASH_EDGE", "CARD_BROWSER")  # paths the test pages and regen_cards.py take a browser from
HERE = Path(__file__).resolve().parent
SITE = HERE / "browser_tripwire"             # the folder put on children's PYTHONPATH

REASON = ("a real-browser test, off until T347's fix is in and proven: each test Edge or Chrome tries a "
          "blank-password Windows sign-in, and on 2026-12-05 those locked the user's account (T345); "
          "SCDASH_BROWSER_TESTS=1 turns these tests on")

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
    """True when real-browser tests are on: SCDASH_BROWSER_TESTS is exactly "1"."""
    env = os.environ if environ is None else environ
    return env.get(VAR) == "1"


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
    launcher (LAUNCHERS) or `shell` is true, any word that names a browser or a web address or page.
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
    text = ("refused to start a browser (%s, through %s): real-browser tests are off until T347's fix is in and "
            "proven, because a test browser tries a blank-password Windows sign-in and those locked the account "
            "(T345). A test that starts a real browser on purpose carries @browser_gate.real_browser; a stand-in "
            "must not carry a browser's name. SCDASH_BROWSER_TESTS=1 turns real-browser tests on." % (hit, what))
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
        if hit:
            refuse(what, hit)
        return getattr(guarded, MARK)(*args, **kw)
    setattr(guarded, MARK, fn)
    setattr(guarded, KIND, kind)
    return guarded


def _guard_execute_child(original):
    """Popen._execute_child(self, args, executable, preexec_fn, close_fds, pass_fds, cwd, env,
    startupinfo, creationflags, shell, ...): the one place every subprocess call goes through, on
    every platform, with `args` and `executable` as given to Popen. Args that are neither a string
    nor a path (a generator, a map) are read into a list once, checked, and that list is passed on."""
    @functools.wraps(original)
    def _execute_child(self, args, executable, *rest, **kw):
        if _text(args) is None:
            args = list(args)
        shell = rest[7] if len(rest) > 7 and isinstance(rest[7], bool) else bool(kw.get("shell"))
        hit = launch_refusal(args, executable, shell)
        if hit:
            refuse("subprocess", hit)
        return original(self, args, executable, *rest, **kw)
    setattr(_execute_child, MARK, original)
    return _execute_child


def armed():
    """True when this process's subprocess module carries the tripwire."""
    import subprocess
    return hasattr(subprocess.Popen._execute_child, MARK)


def install():
    """Arms the tripwire in this process and its Python children, unless enabled(). Safe to call
    again. Returns True when it is armed."""
    if enabled():
        return False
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
        return "[browser tests: ON (%s=1): real browsers start, and no tripwire is armed]" % VAR
    return ("[browser tests: off (%s is not 1; T347): they skip, and a browser start from any test process is "
            "refused]" % VAR)


install()
