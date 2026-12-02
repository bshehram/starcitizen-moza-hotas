"""The logon task (BUILD-HISTORY §6 "Starts by itself" and "One way in", §7, §14 item 1, §15): the service
starts by itself when the user signs in to Windows, and comes back within five minutes if it dies.

`install` registers one Task Scheduler task from an XML definition (`task_xml`):

- a logon trigger that names the user's own account (the only form a non-admin may register
  [ref: Microsoft, MS-TSCH]), repeating every five minutes with no end. The repetition belongs to
  the trigger, so it begins at the next sign-in, not at `install`;
- principal: the same account, `InteractiveToken` (inside the user's desktop session),
  least privilege;
- `ExecutionTimeLimit` PT0S (without it Windows stops a task after 72 hours), both battery
  settings false (both default to true), `MultipleInstancesPolicy` IgnoreNew (with the repetition:
  nothing while the service lives, a relaunch within five minutes when it has died);
- one action: `pythonw.exe` beside the running Python, arguments
  `dashboard\\scdash.py run --background` (plus `--data "<folder>"` for a data folder that is not
  the checkout's own), working directory the repo root. The script is given relative to it, so no
  space of the repo's path is in the arguments (BUILD-HISTORY §14 item 1).

The command is `schtasks`, run by its full path under System32, with an argument list, a timeout,
no console window and the null device for input (`run`, the one place a program is started here).
It is decided by its exit code only: its words are in the user's language. Only the commands run
it: the service never does (BUILD-HISTORY §6: starting a program on a timer costs more than its budget),
and `scdash.service` does not import this module.

**The seams** (the tests): `SCDASH_SCHTASKS` names the scheduler program. Unset, it is System32's
schtasks.exe. `refuse` (what `tests/scdash_testlib.py` sets on import, for every test and every
process a test starts) makes every call raise `Blocked` before anything is started. A JSON list of
strings is a stand-in program and its first arguments; any other text is a program's path. The
Startup folder of the fallback has its own seam, `SCDASH_TEST_STARTUP` (`winutil.startup_folder`).
What the Task Scheduler starts runs outside the test run's job object [verify], so no test may
reach the real scheduler.

What the real scheduler does with this definition (the UTF-16 file, the unquoted paths with spaces,
no elevation needed) is [ref] until the first real `install` on this PC: see dashboard/CLAUDE.md,
"Stage 4: the logon task"."""
import codecs
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

from . import config, winutil

NAME = "SC Dashboard"                    # the task of the checkout's own dashboard/data
SCHTASKS_ENV = "SCDASH_SCHTASKS"         # the seam: see the module's docstring
REFUSE = "refuse"                        # ... the value that refuses every call (the tests')
TIMEOUT_SECONDS = 30.0                   # a schtasks call that takes longer is given up
INTERVAL = "PT5M"                        # the relaunch, on the logon trigger
INFO_NAME = "task.json"                  # data/task.json: what `install` did, for start, status, uninstall
SHORTCUT_SUFFIX = " service.lnk"         # the Startup fallback: "<task name> service.lnk"
NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
SCRIPT_ARG = "dashboard\\scdash.py"      # relative to the working directory, the repo root

DESCRIPTION = ("Starts the Star Citizen side-screen dashboard's service when you sign in, and again "
               "within five minutes if it has stopped; a copy that finds it running exits at once. "
               "Registered by `python dashboard\\scdash.py install`; `uninstall` removes it.")

# Top-level order as the scheduler's own exports have it [seen 2026-11-28: every task on this PC].
# Element order is not significant to it: 86 different Settings orders are stored here.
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

# What the read-back is compared on: (where, kind, the schema's default when the element is absent).
# The scheduler reorders and adds elements, so parsed values are compared, never the text.
FIELDS = (
    ("Triggers", "names", None),
    ("Triggers/LogonTrigger/Enabled", "bool", "true"),
    ("Triggers/LogonTrigger/UserId", "account", None),
    ("Triggers/LogonTrigger/Repetition/Interval", "duration", None),
    ("Triggers/LogonTrigger/Repetition/Duration", "duration", None),        # absent: no end
    ("Triggers/LogonTrigger/Repetition/StopAtDurationEnd", "bool", "false"),
    ("Principals/Principal/UserId", "account", None),
    ("Principals/Principal/LogonType", "text", None),
    ("Principals/Principal/RunLevel", "text", "LeastPrivilege"),
    ("Settings/DisallowStartIfOnBatteries", "bool", "true"),
    ("Settings/StopIfGoingOnBatteries", "bool", "true"),
    ("Settings/ExecutionTimeLimit", "duration", "PT72H"),
    ("Settings/MultipleInstancesPolicy", "text", "IgnoreNew"),
    ("Settings/AllowStartOnDemand", "bool", "true"),
    ("Settings/Enabled", "bool", "true"),
    ("Actions", "names", None),
    ("Actions/Exec/Command", "path", None),
    ("Actions/Exec/Arguments", "text", None),
    ("Actions/Exec/WorkingDirectory", "path", None),
)


class SchedulerError(Exception):
    """schtasks could not be run, or did not answer in time: nothing is known about the task."""


class Blocked(SchedulerError):
    """SCDASH_SCHTASKS refuses every call (the tests' value): no program was started."""


# ---------------------------------------------------------------------------- names and the action

def _key(data_dir):
    return os.path.normcase(str(Path(data_dir).resolve()))


def is_default(data_dir):
    """Is this the checkout's own dashboard/data (the live instance's folder)?"""
    return _key(data_dir) == _key(config.DATA_DIR)


def task_name(data_dir):
    """`SC Dashboard` for the checkout's own data folder; `SC Dashboard <8 hex digits>` for any
    other, the digits from a hash of the folder, so no other instance can replace the live one's
    task. Always derived from the folder, never read from data/task.json, which every account on
    the PC can write (BUILD-HISTORY §8)."""
    if is_default(data_dir):
        return NAME
    return "%s %s" % (NAME, hashlib.sha256(_key(data_dir).encode("utf-8")).hexdigest()[:8])


def shortcut_name(data_dir):
    return task_name(data_dir) + SHORTCUT_SUFFIX


def shortcut_path(data_dir):
    """Where the Startup fallback's shortcut goes: the user's Startup folder (its seam in tests)."""
    return winutil.startup_folder() / shortcut_name(data_dir)


def interpreter(executable=None):
    """pythonw.exe beside the running Python (as `shortcut` finds it), or None when there is none:
    a task that ran python.exe would open a console window at every sign-in."""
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


def action(data_dir, python, repo_root=None):
    """What the task (or the Startup shortcut) runs: {command, arguments, workdir, script}.
    Raises ValueError for a path the task cannot carry."""
    root = Path(repo_root or config.REPO_ROOT).resolve()
    args = [SCRIPT_ARG, "run", "--background"]
    if not is_default(data_dir):
        args += ["--data", str(Path(data_dir).resolve())]
    out = {"command": str(python), "arguments": subprocess.list2cmdline(args), "workdir": str(root),
           "script": str(root / "dashboard" / "scdash.py")}
    for what, key in (("the Python program", "command"), ("the data folder", "arguments"), ("the repo's folder", "workdir")):
        why = _unusable(out[key])
        if why:
            raise ValueError("%s %s" % (what, why))
    return out


def task_xml(user, command, arguments, workdir, description=DESCRIPTION):
    """The task definition as text (pure). Every value is escaped for XML: a path or an account can
    hold `&` or `<`."""
    e = lambda v: escape(str(v))  # noqa: E731
    return TEMPLATE.format(ns=NS, description=e(description), user=e(user), interval=INTERVAL,
                           command=e(command), arguments=e(arguments), workdir=e(workdir))


def intended(user, command, arguments, workdir):
    """What the read-back must say, field by field (the keys of FIELDS)."""
    return {
        "Triggers": ["LogonTrigger"],
        "Triggers/LogonTrigger/Enabled": "true",
        "Triggers/LogonTrigger/UserId": user,
        "Triggers/LogonTrigger/Repetition/Interval": INTERVAL,
        "Triggers/LogonTrigger/Repetition/Duration": None,
        "Triggers/LogonTrigger/Repetition/StopAtDurationEnd": "false",
        "Principals/Principal/UserId": user,
        "Principals/Principal/LogonType": "InteractiveToken",
        "Principals/Principal/RunLevel": "LeastPrivilege",
        "Settings/DisallowStartIfOnBatteries": "false",
        "Settings/StopIfGoingOnBatteries": "false",
        "Settings/ExecutionTimeLimit": "PT0S",
        "Settings/MultipleInstancesPolicy": "IgnoreNew",
        "Settings/AllowStartOnDemand": "true",
        "Settings/Enabled": "true",
        "Actions": ["Exec"],
        "Actions/Exec/Command": command,
        "Actions/Exec/Arguments": arguments,
        "Actions/Exec/WorkingDirectory": workdir,
    }


# ---------------------------------------------------------------------------- reading a definition back

def fields(text):
    """A task definition's values at FIELDS' places (None where an element is absent; the names
    of the triggers and the actions as lists). Raises ValueError for text that is not one."""
    try:
        root = ET.fromstring(text.lstrip("\ufeff \t\r\n"))
    except ET.ParseError as e:
        raise ValueError("not a task definition (%s)" % e) from None
    for el in root.iter():
        if isinstance(el.tag, str):
            el.tag = el.tag.rsplit("}", 1)[-1]
    if root.tag != "Task":
        raise ValueError("not a task definition (its root is %s)" % root.tag[:40])
    out = {}
    for where, kind, _default in FIELDS:
        if kind == "names":
            el = root.find(where)
            out[where] = [c.tag for c in el if isinstance(c.tag, str)] if el is not None else []
        else:
            el = root.find(where)
            out[where] = None if el is None else (el.text or "").strip()
    return out


def readback_texts(raw):
    """The scheduler's read-back (`/Query /XML`'s output) as text, in each encoding it may be in,
    the likeliest first. Sent to a pipe it is single-byte text whose declaration still says
    UTF-16 [seen 2026-11-28], in the console's code page, which is the OEM one for a child with no
    window (437 here) [seen]; which code page carries a non-ASCII path is [verify]."""
    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):
        return [raw.decode("utf-16", "replace")]
    if raw.startswith(codecs.BOM_UTF8):
        return [raw[3:].decode("utf-8", "replace")]
    out = []
    for enc in (("oem", "mbcs", "utf-8") if winutil.IS_WINDOWS else ("utf-8",)):
        try:
            t = raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
        if t not in out:
            out.append(t)
    return out or [raw.decode("latin-1")]


_DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?")


def seconds(v):
    """An ISO 8601 duration as the scheduler writes them (P1DT2H, PT5M, PT0S) in seconds; None for
    none; the text itself when it is not one of those."""
    if v is None or not str(v).strip():
        return None
    m = _DURATION.fullmatch(str(v).strip().upper())
    if not m or str(v).strip().upper() in ("P", "PT"):
        return str(v).strip()
    d, h, mi, s = m.groups()
    return int(d or 0) * 86400 + int(h or 0) * 3600 + int(mi or 0) * 60 + float(s or 0)


def _bool(v):
    t = (v or "").strip().lower()
    return {"1": "true", "0": "false"}.get(t, t)


def _path(v):
    t = (v or "").strip()
    if len(t) >= 2 and t[0] == t[-1] == '"':
        t = t[1:-1]
    return os.path.normcase(os.path.normpath(t)) if t else ""


_SID = re.compile(r"S-1-\d+(?:-\d+)+", re.I)


def same_account(sid, other):
    """Is `other` (a SID, or an account's name, as the scheduler may give it back) the account `sid`?"""
    if not sid or not other:
        return False
    if sid.strip().lower() == other.strip().lower():
        return True
    if _SID.fullmatch(other.strip()):
        return False
    found = winutil.account_sid(other.strip())
    return bool(found) and found.lower() == sid.strip().lower()


def compare(want, got, account=same_account):
    """[(where, intended, found)] for every field of FIELDS that differs; [] when all agree. An
    absent element counts as the schema's default."""
    diffs = []
    for where, kind, default in FIELDS:
        w, g = want.get(where), got.get(where)
        if g is None and default is not None:
            g = default
        if kind == "names":
            same = list(w or []) == list(g or [])
        elif kind == "bool":
            same = _bool(w) == _bool(g)
        elif kind == "duration":
            same = seconds(w) == seconds(g)
        elif kind == "account":
            same = account(w, g)
        elif kind == "path":
            same = _path(w) == _path(g)
        else:
            same = (w or "").strip() == (g or "").strip()
        if not same:
            diffs.append((where, w, got.get(where)))
    return diffs


def verify(want, raw, account=same_account):
    """Compare the scheduler's read-back with what was intended: [] when every field agrees in one
    of the encodings it may be in, else the differences (as `compare` gives them) in the likeliest.
    A read-back that is no task definition at all gives one difference, ("the definition", ...)."""
    first = None
    for text in readback_texts(raw):
        try:
            diffs = compare(want, fields(text), account)
        except ValueError as e:
            diffs = [("the definition", "a task definition", str(e))]
        if not diffs:
            return []
        if first is None:
            first = diffs
    return first


# ---------------------------------------------------------------------------- the scheduler

def system_schtasks():
    """System32's schtasks.exe, by its full path (never found through PATH)."""
    root = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    return Path(root) / "System32" / "schtasks.exe"


def scheduler_argv():
    """The program to run as the scheduler, as the first part of an argument list. Raises Blocked
    when SCDASH_SCHTASKS is `refuse` or not a usable value (see the module's docstring)."""
    seam = os.environ.get(SCHTASKS_ENV)
    if seam is None or seam == "":
        return [str(system_schtasks())]
    if seam.strip().lower() == REFUSE:
        raise Blocked("%s is %r, so no scheduler may be reached from here (the tests set it)" % (SCHTASKS_ENV, REFUSE))
    if seam.lstrip().startswith("["):
        try:
            argv = json.loads(seam)
        except ValueError:
            argv = None
        if not isinstance(argv, list) or not argv or not all(isinstance(a, str) and a for a in argv):
            raise Blocked("%s is not a list of program and arguments" % SCHTASKS_ENV)
        return list(argv)
    return [seam]


def run(args, timeout=TIMEOUT_SECONDS):
    """Run the scheduler with `args` (a list, never a shell string): (exit code, output, errors), the
    last two as bytes. No console window, and the null device as input, so a prompt cannot wait
    for an answer. A run that has not ended within `timeout` is ended by `subprocess.run` through
    the handle it holds (the program this function started, nothing else) and raises
    SchedulerError, as a program that cannot be started does."""
    argv = scheduler_argv() + [str(a) for a in args]
    kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if winutil.IS_WINDOWS else {}
    try:
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, **kw)
    except subprocess.TimeoutExpired:
        raise SchedulerError("schtasks did not answer within %.0f s" % timeout) from None
    except OSError as e:
        raise SchedulerError("schtasks could not be run (%s)" % (e.strerror or e.__class__.__name__)) from None
    return p.returncode, p.stdout or b"", p.stderr or b""


def said(out, err, limit=300):
    """What schtasks said, for a person to read (never decided on): one line, control characters
    out, at most `limit` characters."""
    from .words import clean_text
    raw = (err or b"").strip() or (out or b"").strip()
    try:
        text = raw.decode("oem" if winutil.IS_WINDOWS else "utf-8", "replace")
    except LookupError:
        text = raw.decode("utf-8", "replace")
    text = clean_text(" ".join(text.split()))
    return text[:limit] + ("..." if len(text) > limit else "")


def exists(name):
    """Does the scheduler have a task of this name? (`/Query` exits 0 for one, 1 for none [seen].)"""
    return run(["/Query", "/TN", name])[0] == 0


def create(name, xml_text):
    """`schtasks /Create /TN <name> /XML <file> /F` (creates the task or replaces it). The file is
    UTF-16 with a byte-order mark, as its declaration says, made in the user's own temporary
    folder (it holds the account and the paths, so never under a tracked path) and removed
    afterwards, whatever happened. Returns run()'s answer."""
    scheduler_argv()                     # a refused scheduler (Blocked) writes no file either
    fd, path = tempfile.mkstemp(prefix="scdash-task-", suffix=".xml")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(xml_text.encode("utf-16"))
        return run(["/Create", "/TN", name, "/XML", path, "/F"])
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def query_xml(name):
    return run(["/Query", "/TN", name, "/XML"])


def delete(name):
    """`/Delete /F`: exits 1 when there is no such task [seen by the research agent, BUILD-HISTORY §6]."""
    return run(["/Delete", "/TN", name, "/F"])


def run_task(name):
    """`/Run`: asks the scheduler to start the task now, so it knows the instance (BUILD-HISTORY §6)."""
    return run(["/Run", "/TN", name])


def workdir_of(raw):
    """The working directory a read-back's action names, or None when it cannot be read."""
    for text in readback_texts(raw):
        try:
            return fields(text)["Actions/Exec/WorkingDirectory"]
        except ValueError:
            continue
    return None


def another_checkout(raw, workdir):
    """When a registered task (its read-back `raw`) runs the dashboard of another copy of this repo,
    that copy's folder, else None. Every checkout calls its own data folder's task `SC Dashboard`,
    and git worktrees of this repo exist: without this, `install` or `uninstall` run in one would
    replace or remove the live checkout's task. A folder that no longer holds dashboard\\scdash.py
    (the repo moved) is not another checkout: its task may be replaced."""
    wd = workdir_of(raw)
    if not wd:
        return None
    plain = wd.strip().strip('"')
    if _path(plain) == _path(str(workdir)):
        return None
    return plain if (Path(plain) / "dashboard" / "scdash.py").is_file() else None


_OURS = re.compile(r'"?dashboard[\\/]scdash\.py"?(?:\s|$)', re.I)


def left_alone(raw, workdir):
    """Why `install` must not replace, and `uninstall` must not remove, the task the scheduler
    already holds under our name (its read-back `raw`): (kind, words), or None when it is this
    checkout's dashboard task, or one a repo that moved left behind. Only a task with one action
    whose arguments start with dashboard\\scdash.py is touched; one whose definition cannot be read
    is not touched either (T051 F1, F2: such tasks were replaced or deleted without a word)."""
    found = None
    for text in readback_texts(raw):
        try:
            found = fields(text)
            break
        except ValueError:
            continue
    if found is None:
        return "unreadable", "its definition cannot be read back"
    if found.get("Actions") != ["Exec"] or not _OURS.match(found.get("Actions/Exec/Arguments") or ""):
        runs = found.get("Actions/Exec/Command") or ", ".join(found.get("Actions") or []) or "nothing"
        return "foreign", "it is not a dashboard's task: it runs %s" % runs
    other = another_checkout(raw, workdir)
    if other:
        return "checkout", "it runs the dashboard of another copy of this repo (%s)" % other
    return None


# ---------------------------------------------------------------------------- data/task.json

def info_path(data_dir):
    return Path(data_dir).resolve() / INFO_NAME


def read_info(data_dir):
    """data/task.json when it says how autostart was installed ("task" or "startup"), else None."""
    from .service import read_json
    obj = read_json(info_path(data_dir))
    if isinstance(obj, dict) and obj.get("how") in ("task", "startup"):
        return obj
    return None


def write_info(data_dir, info):
    """Write data/task.json (atomically, never through a junction or a link: BUILD-HISTORY §8)."""
    from .service import link_on_the_way, write_json
    data = Path(data_dir).resolve()
    data.mkdir(parents=True, exist_ok=True)
    bad = link_on_the_way(data, info_path(data), include_self=True)
    if bad is not None:
        raise OSError("%s is a junction or a link: not written through" % bad)
    write_json(info_path(data), info)


def make_info(data_dir, how, act, shortcut=None):
    from .words import iso
    out = {"name": task_name(data_dir), "how": how, "python": act["command"], "script": act["script"],
           "workdir": act["workdir"], "arguments": act["arguments"], "installed": iso(time.time()),
           "about": "Written by `scdash install`: how the service starts by itself at sign-in. "
                    "`start` and `status` read it; `uninstall` removes it."}
    if shortcut is not None:
        out["shortcut"] = str(shortcut)
    return out


# ---------------------------------------------------------------------------- status

def autostart(data_dir, ask=True):
    """`status`'s `autostart` block: how the service starts by itself, and what is wrong with it.
    The scheduler is asked (one `/Query`) only when data/task.json says "task" and `ask` is true.
    Every path goes through service.shown_path (the user's profile folder holds their name)."""
    from .service import shown_path
    info = read_info(data_dir)
    out = {"installed": False, "how": None, "name": task_name(data_dir), "registered": None,
           "scheduler_note": None, "shortcut": None, "shortcut_present": None, "python": None,
           "python_present": None, "script": None, "script_present": None, "installed_at": None,
           "problems": []}
    if info is None:
        return out
    out.update(installed=True, how=info["how"], installed_at=info.get("installed") if isinstance(info.get("installed"), str) else None)
    what = "the task" if info["how"] == "task" else "the Startup shortcut"
    for key, word in (("python", "a Python"), ("script", "a script")):
        v = info.get(key)
        present = isinstance(v, str) and bool(v) and Path(v).is_file()
        out[key] = shown_path(v) if isinstance(v, str) else None
        out[key + "_present"] = present
        if not present:
            out["problems"].append("%s points at %s that is no longer there (%s): `install` repairs it"
                                   % (what, word, out[key] or "none recorded"))
    if info["how"] == "task":
        if ask:
            try:
                out["registered"] = exists(out["name"])
            except SchedulerError as e:
                out["scheduler_note"] = "the scheduler could not be asked: %s" % e
            if out["registered"] is False:
                out["problems"].append("data/task.json names the task, but the scheduler does not have it: "
                                       "`install` registers it again")
    else:
        sc = shortcut_path(data_dir)
        out["shortcut"] = shown_path(sc)
        out["shortcut_present"] = sc.is_file()
        if not out["shortcut_present"]:
            out["problems"].append("the Startup shortcut is gone: `install` writes it again")
    return out
