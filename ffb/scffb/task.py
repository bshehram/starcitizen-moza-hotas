"""The logon task (plan T693 A6, R35; stage T1): the service starts by itself when the user signs in
to Windows, and comes back within five minutes if it has died. Modeled on the dashboard's logon task
(`dashboard/scdash/task.py`), with a name, arguments and seam of its own; nothing of that module is
imported, and nothing here touches its task.

`python ffb/scffb.py install` registers one Task Scheduler task, `scffb` (NAME), from an XML
definition (`task_xml`):

- a logon trigger that names the user's own account (the only form a non-admin may register, as the
  dashboard's task found [ref: Microsoft, MS-TSCH]), repeating every five minutes with no end. The
  repetition belongs to the trigger, so it begins at the next sign-in, not at `install`;
- principal: the same account, `InteractiveToken` (inside the user's desktop session), least
  privilege;
- `ExecutionTimeLimit` PT0S (without it Windows ends a task after 72 hours), both battery settings
  false (both default to true), `MultipleInstancesPolicy` IgnoreNew: nothing new while the service
  lives, and a relaunch within five minutes when it has died. A copy started beside a running one
  finds the lock held and exits with 3, loading nothing (plan section 5.2);
- one action: `pythonw.exe` beside the running Python (no console window at each sign-in), arguments
  `ffb\\scffb.py run --background --trace` (the trace since Dec 14, the user's choice: every flight
  can be read with `scffb.py flight`), working directory the repo root. The script is given relative to
  it, so no space of the repo's path is in the arguments.

**The account** is given as its SID, read at run time from this process's own token by the
dashboard's helper (`scdash.winutil.current_user_sid`, the form the dashboard's task uses), never
as a name. It is written only into the definition's temporary file in the user's own temporary
folder, which is removed whatever happens. This module writes no log, no `status.json` and no file
under the repo.

**The scheduler** is `schtasks`, run by its full path under System32 (never found through PATH),
with an argument list, a timeout, no console window and the null device as input (`run`, the one
place a program is started here). It is judged by its exit code only: its words are in the user's
language and are shown, never parsed. Only the commands run it (`install`, `uninstall`, and
`installed()` for a `status` that asks): the service's loop never imports this module.

**The seam** (R19, R35): `SCFFB_SCHTASKS` names a stand-in program, as a path or as a JSON list of
a program and its first arguments (how the tests run a Python stand-in). With `SCFFB_TEST` set (the
tests' fence: `tests/scffb_testlib.py` sets it on import, for every test and every process a test
starts) and no stand-in named, every call raises `Blocked` before anything is started or written,
`install` included. No test reaches the real scheduler: what it starts would run outside the test
run [verify].

What the real scheduler does with this definition is [ref] until stage D1 registers it, on the user's
OK, and reads it back with `schtasks /query /tn scffb`.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

NAME = "scffb"                         # the task's name (the dashboard's is "SC Dashboard")
SCHTASKS_ENV = "SCFFB_SCHTASKS"        # the seam: a stand-in program (see the module's docstring)
TEST_ENV = "SCFFB_TEST"                # the tests' fence: with it and no stand-in, nothing runs
TIMEOUT_SECONDS = 30.0                 # a schtasks call that takes longer is given up
INTERVAL = "PT5M"                      # the relaunch, on the logon trigger
NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
SCRIPT_ARG = "ffb\\scffb.py"           # relative to the working directory, the repo root
RUN_ARGS = ("run", "--background", "--trace")   # what the task asks of the entry script
TEMP_PREFIX = "scffb-task-"            # the definition's temporary file: scffb-task-*.xml
IS_WINDOWS = os.name == "nt"

FFB = Path(__file__).resolve().parent.parent
ROOT = FFB.parent

DESCRIPTION = ("Starts the force feedback service for the MOZA AB6 (ffb/scffb.py), recording each "
               "flight's trace, when you sign in, "
               "and again within five minutes if it has stopped; a copy that finds it running exits "
               "at once. Registered by `python ffb\\scffb.py install`; `uninstall` removes it.")

# The same element order as the dashboard's definition, which is the scheduler's own export order.
TEMPLATE = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="{ns}">
  <RegistrationInfo>
    <Description>{description}</Description>
  </RegistrationInfo>
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
  </Settings>
  <Triggers>
    <LogonTrigger>
      <Repetition>
        <Interval>{interval}</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
      <Enabled>true</Enabled>
      <UserId>{user}</UserId>
    </LogonTrigger>
  </Triggers>
  <Actions Context="Author">
    <Exec>
      <Command>{command}</Command>
      <Arguments>{arguments}</Arguments>
      <WorkingDirectory>{workdir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


class SchedulerError(Exception):
    """schtasks could not be run, or did not answer in time: nothing is known about the task."""


class Blocked(SchedulerError):
    """The seam refuses every call (SCFFB_TEST set and no stand-in named, or a stand-in value that
    is not usable): no program was started and no file was written."""


class Refused(Exception):
    """schtasks ran and exited with a code other than 0: `code`, and `words` (what it said, for a
    person to read)."""

    def __init__(self, code, words):
        super().__init__("schtasks exit %d%s" % (code, (": " + words) if words else ""))
        self.code = code
        self.words = words


# ---------------------------------------------------------------------------- the definition

def interpreter(executable=None):
    """pythonw.exe beside the running Python, or None when there is none: a task that ran python.exe
    would open a console window at every sign-in."""
    pyw = Path(executable or sys.executable).with_name("pythonw.exe")
    return pyw if pyw.is_file() else None


def _unusable(text):
    """Why a value cannot go into the task's action, or None."""
    if "%" in text:
        return "holds a %, which the scheduler reads as the start of an environment variable"
    if "$(" in text:
        return "holds $(, which the scheduler reads as one of its own variables ($(Arg0) and the like)"
    if any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF or ord(c) in (0xFFFE, 0xFFFF) for c in text):
        return "holds a character an XML file cannot carry"
    return None


def action(python, repo_root=None):
    """What the task runs: {command, arguments, workdir}. Raises ValueError for a path the task
    cannot carry."""
    root = Path(repo_root or ROOT).resolve()
    out = {"command": str(python), "arguments": subprocess.list2cmdline([SCRIPT_ARG] + list(RUN_ARGS)),
           "workdir": str(root)}
    for what, key in (("the Python program's path", "command"), ("the repo's path", "workdir")):
        why = _unusable(out[key])
        if why:
            raise ValueError("%s %s" % (what, why))
    return out


def _x(value):
    """The one escape every value of the definition goes through: a path or an account can hold
    `&`, `<` or `>`."""
    return escape(str(value))


def task_xml(user, command, arguments, workdir, description=DESCRIPTION):
    """The task definition as text (pure)."""
    return TEMPLATE.format(ns=NS, description=_x(description), user=_x(user), interval=INTERVAL,
                           command=_x(command), arguments=_x(arguments), workdir=_x(workdir))


def account():
    """The SID of the account this process runs as ("S-1-5-21-..."), read from its own token at run
    time (the dashboard's helper; the entry script puts dashboard/ on the path). Raises OSError
    when it cannot be read."""
    from scdash import winutil
    return winutil.current_user_sid()


# ---------------------------------------------------------------------------- the scheduler

def system_schtasks():
    """System32's schtasks.exe, by its full path."""
    root = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    return Path(root) / "System32" / "schtasks.exe"


def scheduler_argv():
    """The program to run as the scheduler, as the first part of an argument list. Raises Blocked
    under the tests' fence with no stand-in, and for a stand-in value that is not usable."""
    seam = os.environ.get(SCHTASKS_ENV, "")
    if not seam.strip():
        if os.environ.get(TEST_ENV):
            raise Blocked("%s is set and %s names no stand-in, so no scheduler may be reached: "
                          "the tests' fence" % (TEST_ENV, SCHTASKS_ENV))
        return [str(system_schtasks())]
    if seam.lstrip().startswith("["):
        try:
            argv = json.loads(seam)
        except ValueError:
            argv = None
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
            raise Blocked("%s is not a list of a program and its arguments" % SCHTASKS_ENV)
        return list(argv)
    return [seam]


def run(args, timeout=TIMEOUT_SECONDS):
    """Run the scheduler with `args` (a list, never a shell string): (exit code, output, errors), the
    last two as bytes. No console window, and the null device as input, so a prompt cannot wait
    for an answer. A run that has not ended within `timeout` is ended by `subprocess.run` through
    the handle it holds (the program this function started, nothing else) and raises
    SchedulerError, as a program that cannot be started does."""
    argv = scheduler_argv() + [str(a) for a in args]
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}
    try:
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        raise SchedulerError("schtasks did not answer within %.0f s" % timeout) from None
    except OSError as e:
        raise SchedulerError("schtasks could not be run (%s)" % (e.strerror or e.__class__.__name__)) from None
    return p.returncode, p.stdout or b"", p.stderr or b""


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def said(out, err, limit=300):
    """What schtasks said, for a person to read (never decided on): one line, control characters
    out, at most `limit` characters."""
    raw = (err or b"").strip() or (out or b"").strip()
    try:
        text = raw.decode("oem" if IS_WINDOWS else "utf-8", "replace")
    except LookupError:
        text = raw.decode("utf-8", "replace")
    text = _CONTROL.sub(" ", text)
    text = " ".join(text.split())
    return text[:limit] + ("..." if len(text) > limit else "")


def create(xml_text):
    """`schtasks /Create /TN scffb /XML <file> /F` (creates the task, or replaces one of the same
    name). The file is UTF-16 with a byte-order mark, as its declaration says, made in the user's own
    temporary folder (it holds the account's SID and the paths, so never under the repo) and removed
    afterwards, whatever happened. Returns run()'s answer."""
    scheduler_argv()                     # a refused scheduler (Blocked) writes no file either
    fd, path = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".xml")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(xml_text.encode("utf-16"))
        return run(["/Create", "/TN", NAME, "/XML", path, "/F"])
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def installed():
    """Does the scheduler have a task named scffb? (`/Query /TN` exits 0 for one, as the dashboard's
    task module found, and 1 for none [seen 2026-12-13 for scffb].) Raises SchedulerError (Blocked under the fence) when
    the scheduler could not be asked: a `status` that shows this catches it and shows "not known"."""
    return run(["/Query", "/TN", NAME])[0] == 0


def install(executable=None, repo_root=None):
    """Register the logon task, or replace the one of the same name. Returns the action registered
    ({command, arguments, workdir}). Raises Blocked before anything is read, started or written when
    the seam refuses; ValueError when there is no pythonw.exe or a path the task cannot carry;
    OSError when the account cannot be read; SchedulerError when schtasks could not be run;
    Refused when it ran and did not register the task."""
    scheduler_argv()
    python = interpreter(executable)
    if python is None:
        raise ValueError("there is no pythonw.exe beside %s, and a task that ran python.exe would open "
                         "a console window at each sign-in" % shown_path(executable or sys.executable))
    act = action(python, repo_root)
    xml_text = task_xml(account(), act["command"], act["arguments"], act["workdir"])
    code, out, err = create(xml_text)
    if code != 0:
        raise Refused(code, said(out, err))
    return act


def uninstall():
    """Remove the logon task: True when it was removed, False when there was none. Raises Blocked
    (nothing started) when the seam refuses, SchedulerError when schtasks could not be run, Refused
    when the task is there and was not removed. It does not end a running service: `stop` does."""
    if not installed():
        return False
    code, out, err = run(["/Delete", "/TN", NAME, "/F"])
    if code != 0:
        raise Refused(code, said(out, err))
    return True


# ---------------------------------------------------------------------------- the commands

def shown_path(path):
    """A path for the console, with the user's home folder shown as ~ (it holds the account's name)."""
    text = str(path)
    try:
        home = str(Path.home())
    except (RuntimeError, OSError):
        return text
    if home and os.path.normcase(text).startswith(os.path.normcase(home.rstrip("\\/")) + os.sep):
        return "~" + text[len(home.rstrip("\\/")):]
    return text


def cmd_install(args):
    if not IS_WINDOWS:
        print("scffb: the logon task is a Windows feature; nothing was done.")
        return 1
    try:
        act = install()
    except (SchedulerError, Refused) as e:
        print("scffb: the logon task was not registered (%s)." % e)
        return 1
    except (ValueError, OSError) as e:
        print("scffb: the logon task cannot be registered: %s. Nothing was registered." % e)
        return 1
    print('scffb: registered the logon task "%s".' % NAME)
    print("  Runs    %s %s" % (shown_path(act["command"]), act["arguments"]))
    print("  In      %s" % shown_path(act["workdir"]))
    print("  When    at each sign-in of this account, then every five minutes; a copy that finds the "
          "service running exits at once")
    print("  As      this account, with its ordinary rights (not elevated), on its own desktop")
    print("The five-minute relaunch begins at your next sign-in: it belongs to the sign-in trigger. "
          "`schtasks /Run /TN %s` starts it now." % NAME)
    return 0


def cmd_uninstall(args):
    if not IS_WINDOWS:
        print("scffb: the logon task is a Windows feature; nothing was done.")
        return 1
    try:
        removed = uninstall()
    except (SchedulerError, Refused) as e:
        print('scffb: the logon task "%s" was not removed (%s).' % (NAME, e))
        return 1
    if removed:
        print('scffb: removed the logon task "%s". A running service keeps running until '
              "`python ffb/scffb.py stop`." % NAME)
    else:
        print('scffb: no logon task named "%s" is registered; nothing to remove.' % NAME)
    return 0


def register(sub):
    p = sub.add_parser("install", help="install the logon task",
                       description="Register the Task Scheduler task that starts the service at "
                                   "each sign-in and again within five minutes if it has stopped.")
    p.set_defaults(func=cmd_install)
    p = sub.add_parser("uninstall", help="remove the logon task",
                       description="Remove the logon task. A running service keeps running.")
    p.set_defaults(func=cmd_uninstall)
