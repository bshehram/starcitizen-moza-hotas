#!/usr/bin/env python3
"""SCBOT crew guard, work queue and installer.

One file, standard library only. It does three jobs:

  hook      Run by Claude Code hooks (JSON on stdin). It measures how full a session's or a
            sub-agent's context is from the transcript, tells the agent at set lines, refuses
            what the user's rules refuse (new sub-agents past the session's line, more running
            sub-agents than the crew limit, a sub-agent starting sub-agents, reading past a
            sub-agent's cap, an over-long final report from a crew role, a write to the
            implementation by an Architect or a Designer, a write in the repo outside the notes
            folder by a Reviewer, automatic compaction), and saves every sub-agent's final
            report to a file.
  queue     A small board of task files that several sessions can claim from without colliding.
  install   Copies this script, the sub-agent definitions and the settings into place
            (uninstall, check, status, crew and meter go with it).

The design and the reasons are in prompts/SCBOT-README.md. Nothing here runs until `install`
has been run: the hooks call the installed copy under .claude/scbot/bin/, not this file.

Two properties hold everywhere, and the tests check both:

- The guard never stops an agent. It only refuses a new tool call, with the reason.
- It fails open, and says so. When it cannot do its job (state it cannot write, a transcript it
  cannot find or read, a model it has no window for, a fault of its own) the call goes ahead,
  the session and the user are told (at most once every few minutes per cause), and the fault
  goes to .claude/scbot/guard.log. The hooks start it through LAUNCHER, which cannot exit with
  code 2, the code Claude Code reads as "block": a missing, moved or broken script lets every
  call and prompt through.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

ONE_M = 1_000_000
SMALL = 200_000
USAGE_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
              "output_tokens")
# The four crew roles: sub-agent type -> (the model the role is written for, the alias the Agent
# tool takes). A role is only ever read from the agent type Claude Code puts in the hook input.
# History, the user's rules: the Architect ran on Fable 5.2 until 2026-11-29; from then until
# 2026-12-04 the crew was two types, the Architect and the Worker, both on Opus 5.5. Since
# 2026-12-04 it is four: the Architect on Fable 5.2 again, the Worker, and two new types on Opus
# 5.5, the Designer (the look of a page) and the Reviewer (reviews what was built against its
# plan). From 2026-12-21 all four ran on Opus 5.6, the Architect included (the user's word:
# "only use latest opus-5-6"). Since 2026-12-25 the Architect is on Fable 5.2 again (the user's
# word: "update the prompts we have for architects so they use the latest fable model at
# xhigh"), the other three stay on Opus 5.6. All four at xhigh effort. The user may ask for
# another model by name, but an Agent call
# cannot show whose request it carries, so role_mismatch refuses any other model for a crew role
# either way: that member then runs as the general-purpose type with the model named in the call
# (prompts/CLAUDE.md, *The crew model*). The aliases are the Agent tool's own model choices
# [seen 2026-12-04: sonnet, opus, haiku, fable]. `check` holds the model: line of each sub-agent
# definition, the source in prompts/agents/ and the installed copy, to this table (model_line),
# since 2026-11-29: before, a definition could name one model and this table another, as one did
# that day, and nothing said so.
CREW_ROLES = {
    "scbot-architect": ("claude-fable-5-2", "fable"),
    "scbot-designer": ("claude-opus-5-6", "opus"),
    "scbot-worker": ("claude-opus-5-6", "opus"),
    "scbot-reviewer": ("claude-opus-5-6", "opus"),
}
# The documented way to start a lead is to type one of these first (prompts/SCBOT-README.md).
# It only names the prompt in `status` and lets the guard mention a model mismatch; nothing is
# refused because of it, and a lead is never fenced like its crew type (crew_pre_tool runs only
# inside a sub-agent). SCBOT-DASHBOARD.md is never typed: see DASHBOARD_KIND.
PROMPT_FILES = {"SCBOT.md": "", "SCBOT-ARCHITECT.md": "scbot-architect",
                "SCBOT-DESIGNER.md": "scbot-designer", "SCBOT-WORKER.md": "scbot-worker",
                "SCBOT-REVIEWER.md": "scbot-reviewer", "SCBOT-DASHBOARD.md": ""}
# A stand-alone role session, one whose first prompt is `@prompts/SCBOT-<ROLE>.md`, is labeled
# by its role (ARCHITECT, then ARCHITECT-2 beside a live one), not as a second SCBOT, and is not
# warned about (the user's word of 2026-12-09, T557: "just individual SCBOT, and other specific
# stand alone sessions if I want"). Every other session that is not the dashboard's is an SCBOT
# session (series_of).
ROLE_SERIES = {"SCBOT-ARCHITECT.md": "ARCHITECT", "SCBOT-DESIGNER.md": "DESIGNER",
               "SCBOT-WORKER.md": "WORKER", "SCBOT-REVIEWER.md": "REVIEWER"}
# The dashboard's terminal panel runs a Claude Code session with prompts/SCBOT-DASHBOARD.md
# appended to its system prompt, so nothing typed names a prompt file, and the panel ends that
# program through a job object, so SessionEnd does not run (Session.stop -> winutil.end_job, read
# 2026-11-30; a terminated process runs no more code). The panel sets SCBOT_SESSION_KIND=dashboard
# in the program's environment, which a hook inherits [ref: code.claude.com/docs/en/hooks, read
# 2026-11-30: "A hook process inherits the parent environment"]. Such a session is labeled from
# its own series, DASH (label_for), so the user's SCBOT stays with the session they start, and
# its start closes every other live dashboard record the way `close` does (supersede_dashboards):
# one panel runs one conversation, so an older one still marked live is one the panel ended.
# Without the variable nothing here applies.
DASHBOARD_KIND = "dashboard"
DASHBOARD_PROMPT = "SCBOT-DASHBOARD.md"
SUPERSEDED_NOTE = "superseded by a new dashboard conversation"
# Every tool the hook can see that starts an agent.
AGENT_TOOLS = ("Agent", "Task", "Workflow")
# Paths (relative to the repo root, or to a worktree's) that are implementation. A sub-agent of
# a type in NO_IMPLEMENTATION does not edit these with Write, Edit, MultiEdit or NotebookEdit
# (implementation_block): the Architect, and since 2026-12-04 the Designer.
IMPLEMENTATION = ("MOZA.xml", "tools/*.py", "dashboard/scdash.py", "dashboard/scdash/*",
                  "dashboard/web/*", "dashboard/tests/*", "dashboard/reference/*.py",
                  "cards/*", "reference/*")
# Type -> (the role's name, what its output is, what to do instead), for the refusal.
NO_IMPLEMENTATION = {
    "scbot-architect": ("Architect", "research notes, plans and briefs",
                        "Write the change as a plan or as a brief for a Worker instead."),
    "scbot-designer": ("Designer", "design files, mockups and captures",
                       "Put your mockups and captures under a design/ folder (the one your "
                       "brief gives you): the page itself is a Worker's, so describe the change "
                       "in your design notes and your report instead."),
}
# A sub-agent of this type changes nothing in the repo (reviewer_block, since 2026-12-04): a
# reviewer reports what it finds and does not fix it. Only the notes folder of the main checkout,
# .claude/scbot/notes/, stays open to its write tools, for its notes. The rest of .claude/scbot/
# is refused like any other path in the repo: bin/scbot.py is the installed guard every hook
# runs, and state/, queue/, reports/ and installed.json are the guard's own records. The guard
# saves a sub-agent's report itself (handback, on_subagent_stop): that is this hook writing, not
# a write tool of the agent's, so the fence does not touch it. Until review T245 (2026-12-04,
# finding F1) all of .claude/scbot/ was open. Commands stay open, as for every type: the fence
# catches a slip, it is not a wall.
REVIEWER = "scbot-reviewer"
REVIEWER_OPEN = ".claude/scbot/notes/"

# What stays open once a line is passed. Every tool not listed is refused in that state. "any"
# means the call is open whatever it touches. "own" (a sub-agent) means only its own notes
# folder (.claude/scbot/notes/agent-<id>/), its saved report files, and files it wrote or
# edited itself in this run, so that Edit on its own handoff note keeps working (Edit needs
# the file read first) wherever its brief put it. A write call that failed left the file as
# it was and does not count (is_own_path). "notes" (a lead) means a file under
# .claude/scbot/ (its notes, its crew's saved reports) or in a Claude memory folder
# (~/.claude/projects/<project>/memory/). One table, so that the tests can walk it
# (test_scbot.AllowLists).
OPEN_AT = {
    # A sub-agent at its cap: bring the work to a boundary, write the handoff, report.
    # ToolSearch is here because SendMessage, TaskStop and Monitor can be deferred tools that
    # have to be loaded first.
    "crew-cap": {
        "Write": "any", "Edit": "any", "MultiEdit": "any", "NotebookEdit": "any",
        "Bash": "any", "PowerShell": "any", "TaskOutput": "any", "Monitor": "any",
        "TaskStop": "any", "KillShell": "any", "SendMessage": "any",
        "SubagentHandback": "any", "TodoWrite": "any", "ToolSearch": "any", "Read": "own",
    },
    # A lead past its reserve line: record the results, leave the notes and memory, commit,
    # tell the user, close.
    "lead-reserve": {
        "Write": "any", "Edit": "any", "MultiEdit": "any", "NotebookEdit": "any",
        "Bash": "any", "PowerShell": "any", "TaskOutput": "any", "Monitor": "any",
        "TaskStop": "any", "KillShell": "any", "SendMessage": "any", "TodoWrite": "any",
        "ToolSearch": "any", "AskUserQuestion": "any", "Artifact": "any", "Read": "notes",
    },
}

# The hooks run this with the interpreter that ran `install`, as
#   <python> -I -S -c LAUNCHER <absolute path of .claude/scbot/bin/scbot.py>
# It cannot exit with code 2: the first atexit entry (run last) ends the process with 0 whatever
# happened before, after stdout and stderr are flushed; a missing script ends it at once. It
# holds no double quote, backslash or line break, so it survives any quoting on the way. The
# script is loaded through the import system, so its compiled copy is cached between calls.
HOOK_MARK = "scbot-guard-hook"
LAUNCHER = ("import os,sys,atexit;atexit.register(os._exit,0);"
            "atexit.register(sys.stderr.flush);atexit.register(sys.stdout.flush);"
            "M='" + HOOK_MARK + "';p=sys.argv[1] if len(sys.argv)>1 else '';"
            "os.path.isfile(p) or sys.exit();"
            "import importlib.util as u;s=u.spec_from_file_location('scbot_guard',p);"
            "m=u.module_from_spec(s);s.loader.exec_module(m);m.main([p,'hook'])")


def env_int(name, default):
    try:
        return int(os.environ.get(name, ""))
    except ValueError:
        return default


# Every value a user can set, with its default: `check` prints them all with their current
# values, so the guide's table can be held against the script.
SETTINGS = (
    ("SCBOT_LEAD_LIMIT", 80, "a lead that cannot compact is pending closing at this percent"),
    ("SCBOT_LEAD_STATE", 60, "a lead that compacts is told to bring its state file up to date"),
    ("SCBOT_LEAD_HOLD", 70, "a lead that compacts is held from here while its state file is "
                            "stale"),
    ("SCBOT_LEAD_CEILING", 80, "a lead that compacts and was not compacted: reading closes"),
    ("SCBOT_LEAD_COMPACT_MIN", 65, "a lead's automatic compaction under this is said as early"),
    ("SCBOT_CREW_COMPACT_BLOCK", 60, "a sub-agent's automatic compaction under this is blocked"),
    ("SCBOT_CREW_LIMIT", 45, "percent at which a sub-agent is at its cap"),
    ("SCBOT_CREW_MAX", 12, "sub-agents running at once per session"),
    ("SCBOT_REPORT_MAX_CHARS", 6000, "longest final report from a crew role"),
    ("SCBOT_FORK_MAX", 40, "a fork is refused from this percent of the lead's context"),
    ("SCBOT_SILENT_MINUTES", 30, "a sub-agent silent this long no longer counts as running"),
    ("SCBOT_WARN_MINUTES", 5, "a fail-open warning is repeated at most this often per cause"),
    ("SCBOT_CONTEXT_WINDOW", 0, "overrides every window size, in tokens (0: not set)"),
    ("SCBOT_TITLE", "", "1 names each session's tab after its label"),
    ("SCBOT_GUARD", "", "off switches the guard off"),
    ("SCBOT_ROOT", "", "the repo root (for tests; found from the script's path otherwise)"),
    ("CLAUDE_CODE_DISABLE_1M_CONTEXT", "", "Claude Code's own: 1 makes every window 200,000"),
)
DERIVED = ("the state notice is repeated at the state line + 5; "
           "lead heads-up = lead limit - 20; lead reserve = lead limit + 10 (at most 98); "
           "crew heads-up = crew limit - 20; crew wrap-up = crew limit - 5; a session is live "
           "for 24 h after its last call; a start that was let through holds a slot for 120 s "
           "until Claude Code reports it; `crew clear` needs --force for a sub-agent active in "
           "the last 5 minutes; a transcript still showing no reply 60 s after its first "
           "tool call is a fault; a window is corrected after 3 rising readings above the "
           "table in one transcript, and never above 1,000,000 unless SCBOT_CONTEXT_WINDOW "
           "says so")
LIVE_HOURS = 24          # a lead can sit open overnight; after this its label is free again
RESERVE_TTL = 120        # seconds a start that was let through holds a slot before it is seen
RECENT = 300             # `crew clear` leaves alone a sub-agent active this recently (seconds)


def load_limits():
    """The lines, from the environment. Read at every call, so tests and settings can change
    them; the defaults are in SETTINGS."""
    global LEAD_LIMIT, CREW_LIMIT, CREW_MAX, REPORT_MAX, FORK_MAX, SILENT, WARN_EVERY
    global LEAD_HEADS_UP, LEAD_LOW, CREW_HEADS_UP, CREW_WRAP
    global LEAD_STATE, LEAD_STATE_AGAIN, LEAD_HOLD, LEAD_CEILING, LEAD_COMPACT_MIN
    global CREW_COMPACT_BLOCK
    defaults = {name: value for name, value, _ in SETTINGS}
    LEAD_LIMIT = env_int("SCBOT_LEAD_LIMIT", defaults["SCBOT_LEAD_LIMIT"])
    # A lead that compacts (compact_mode): the state notice, the hold while its state file is
    # stale, and the ceiling, for a compaction that did not come (plan T529, section 1).
    LEAD_STATE = env_int("SCBOT_LEAD_STATE", defaults["SCBOT_LEAD_STATE"])
    LEAD_STATE_AGAIN = LEAD_STATE + 5
    LEAD_HOLD = env_int("SCBOT_LEAD_HOLD", defaults["SCBOT_LEAD_HOLD"])
    LEAD_CEILING = env_int("SCBOT_LEAD_CEILING", defaults["SCBOT_LEAD_CEILING"])
    LEAD_COMPACT_MIN = env_int("SCBOT_LEAD_COMPACT_MIN", defaults["SCBOT_LEAD_COMPACT_MIN"])
    CREW_COMPACT_BLOCK = env_int("SCBOT_CREW_COMPACT_BLOCK", defaults["SCBOT_CREW_COMPACT_BLOCK"])
    CREW_LIMIT = env_int("SCBOT_CREW_LIMIT", defaults["SCBOT_CREW_LIMIT"])
    CREW_MAX = env_int("SCBOT_CREW_MAX", defaults["SCBOT_CREW_MAX"])
    REPORT_MAX = env_int("SCBOT_REPORT_MAX_CHARS", defaults["SCBOT_REPORT_MAX_CHARS"])
    FORK_MAX = env_int("SCBOT_FORK_MAX", defaults["SCBOT_FORK_MAX"])
    # How long a running sub-agent's transcript may stay silent before it no longer counts.
    # The longest silence a live one has is one tool call plus one reply: a Bash call is capped
    # at 10 minutes by default, and a long reply at xhigh takes a few. 30 minutes is three
    # times the longest tool call, so a live sub-agent is never dropped, while a dead one (a
    # crash, Esc, a closed window: no stop event) holds a slot for half an hour at most, and
    # `crew clear` frees it at once.
    SILENT = 60 * env_int("SCBOT_SILENT_MINUTES", defaults["SCBOT_SILENT_MINUTES"])
    WARN_EVERY = 60 * env_int("SCBOT_WARN_MINUTES", defaults["SCBOT_WARN_MINUTES"])
    LEAD_HEADS_UP = LEAD_LIMIT - 20
    LEAD_LOW = min(LEAD_LIMIT + 10, 98)               # the reserve is nearly used
    CREW_HEADS_UP = CREW_LIMIT - 20
    CREW_WRAP = CREW_LIMIT - 5


load_limits()

# The two modes of a top-level session (plan T529, 2026-12-09). Claude Code compacts a session
# unless DISABLE_AUTO_COMPACT or DISABLE_COMPACT is set in its environment [read: env-vars,
# 2026-12-09], and a hook inherits that environment [read: hooks]. So the guard reads its own
# environment: with either set to a true value the session cannot compact and keeps the closing
# rule of 2026-12-06 (closing mode, today's code path); otherwise it compacts (compact mode).
# A session started before the install that switched compaction on still holds the variable,
# and both Claude Code and the guard keep it on the closing rule until it ends.
COMPACT_OFF = ("DISABLE_AUTO_COMPACT", "DISABLE_COMPACT")
NOT_TRUE = ("", "0", "false", "no", "off")
# The headings of a lead's state file (SCBOT.md, *Context budget*), in their order.
STATE_HEADINGS = ("Open requests", "The user's decisions this stretch",
                  "Questions waiting on the user", "Crew in flight",
                  "Came back, not handled yet", "Committed this stretch", "Next",
                  "Tried, did not work")


def compact_off_by():
    """The variable that keeps this hook's session from compacting, or "" when none does."""
    for name in COMPACT_OFF:
        if str(os.environ.get(name, "")).strip().lower() not in NOT_TRUE:
            return name
    return ""


def compact_mode():
    """True when Claude Code will compact this hook's session (compact mode)."""
    return not compact_off_by()


def now():
    """The clock. One function, so that a test can move it."""
    return time.time()


# --------------------------------------------------------------------------------------------
# Paths and small helpers

def find_root():
    """The repo's main checkout. Works from tools/, from the installed copy under
    .claude/scbot/bin/, and from a worktree under .claude/worktrees/<name>/."""
    forced = os.environ.get("SCBOT_ROOT")
    if forced:
        return Path(forced)
    here = Path(__file__).resolve()
    parts = here.parts
    for i, part in enumerate(parts):
        if part == ".claude" and i > 0:
            return Path(*parts[:i])
    return here.parents[1]


def configure(root):
    global ROOT, ROOT_REAL, BASE, STATE, QUEUE, REPORTS, NOTES, LEADS
    ROOT = Path(root)
    try:
        ROOT_REAL = ROOT.resolve()
    except OSError:
        ROOT_REAL = ROOT
    BASE = ROOT / ".claude" / "scbot"
    STATE = BASE / "state"
    QUEUE = BASE / "queue"
    REPORTS = BASE / "reports"
    NOTES = BASE / "notes"
    LEADS = BASE / "lead"          # lead/<label>/STATE.md, SNAPSHOT.md, history/


configure(find_root())


def stamp(t=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now() if t is None else t))


def rel(path):
    """A path as the agent should type it: relative to the repo root, forward slashes."""
    try:
        return Path(path).resolve().relative_to(ROOT_REAL).as_posix()
    except (ValueError, OSError):
        return str(path)


def clean(text, limit=96):
    """An id as one safe file name: letters, digits, '-', '_' and '.', never '.' or '..'."""
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", str(text or ""))[:limit]
    return "" if not name.strip(".") else name


def bare_id(agent_id):
    text = str(agent_id or "")
    return clean(text[6:] if text.startswith("agent-") else text)


# --------------------------------------------------------------------------------------------
# Faults: what keeps the guard from doing its job. None of them refuses anything.

FAULT_TEXT = {
    "state": ("it cannot write its records under .claude/scbot/ ({detail}). Its checks ran on "
              "what it could read, but what it keeps (labels, the crew count, notices) may be "
              "out of date"),
    "lock": ("a lock file under .claude/scbot/ stayed held ({detail}), so this call went ahead "
             "without the step that needed it"),
    "missing": ("it cannot find this conversation's transcript ({detail}), so the context limits "
                "are not enforced here"),
    "unreadable": ("it cannot read this conversation's context use from its transcript "
                   "({detail}), so the context limits are not enforced here"),
    "model": ("it has no context window for the model {detail}, so the context limits are not "
              "enforced here. SCBOT_CONTEXT_WINDOW sets one"),
    "window": ("{detail}"),
    "reading": ("it read a context figure it cannot believe ({detail}), so it left the limits "
                "off for this call and did not use the figure to correct its window table"),
    "error": ("it hit a fault of its own ({detail}) and let this call through unchecked"),
    "input": ("it got hook input it could not read ({detail}), so nothing was checked"),
}


class Call:
    """What one hook call found wrong with the guard itself, by cause. A cause is said once
    per WARN_EVERY to each actor (the lead, or one sub-agent), since each has to know."""

    def __init__(self, session_id="", event="", actor="lead"):
        self.session_id, self.event, self.actor, self.faults = session_id, event, actor, {}


CALL = None


def fault(cause, detail):
    """Note that the guard could not do part of its job. In a hook the call goes ahead and the
    fault is said (see add_faults); on the command line it is printed."""
    detail = str(detail)[:300]
    if CALL is None:
        print("scbot: %s" % FAULT_TEXT.get(cause, "{detail}").format(detail=detail),
              file=sys.stderr)
        return
    CALL.faults.setdefault(cause, detail)


def log(message):
    try:
        BASE.mkdir(parents=True, exist_ok=True)
        with open(BASE / "guard.log", "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (stamp(), message))
    except OSError:
        pass


# --------------------------------------------------------------------------------------------
# Files. Nothing here raises in a hook: a failed write is a fault, and the decision goes on.

def read_record(path, tries=3):
    """(object, status) with status 'ok', 'missing' or 'unreadable'. A file another process
    holds, or one caught half written, is tried again before it counts as unreadable."""
    for attempt in range(tries):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f), "ok"
        except FileNotFoundError:
            return None, "missing"
        except (OSError, ValueError):
            if attempt + 1 < tries:
                time.sleep(0.01 * (attempt + 1))
    return None, "unreadable"


def read_json(path, default=None):
    value, status = read_record(path, tries=2)
    return value if status == "ok" else default


def write_bytes(path, data):
    """Write a whole file through a temporary file and a rename. On Windows the rename fails
    while another process has the target open, so it is tried again for about half a second.
    False (and a fault) if it cannot be done."""
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and not os.access(path, os.W_OK):
            raise PermissionError("read-only: %s" % rel(path))
        tmp = path.with_name("%s.%d-%d.tmp" % (path.name, os.getpid(), int(time.time() * 1e6)))
        with open(tmp, "wb") as f:
            f.write(data)
    except OSError as error:
        fault("state", "%s: %s" % (rel(path), error))
        return False
    for attempt in range(8):
        try:
            os.replace(tmp, path)
            return True
        except PermissionError:
            time.sleep(0.015 * (attempt + 1))
        except OSError:
            break
    try:
        os.unlink(tmp)
    except OSError:
        pass
    fault("state", "could not replace %s" % rel(path))
    return False


def write_json(path, obj):
    return write_bytes(path, (json.dumps(obj, indent=1, ensure_ascii=False) + "\n")
                       .encode("utf-8"))


def write_text(path, text):
    return write_bytes(path, text.encode("utf-8"))


def set_marker(path, t, text=""):
    """A marker file whose modified time is the moment of an event. It is written in place (no
    rename), so a reader holding it open cannot make the write fail, and no lock is needed."""
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.utime(path, (t, t))
        return True
    except OSError as error:
        fault("state", "%s: %s" % (rel(path), error))
        return False


def mtime(path):
    try:
        return os.stat(path).st_mtime
    except OSError:
        return 0.0


class LockBusy(Exception):
    pass


LOCK_WAIT = 2.0        # seconds; well inside the hooks' 10 s timeout


class Lock:
    """A lock file made with exclusive create. A holder does a few file operations and lets go
    within milliseconds, so a lock older than `stale` seconds, or dated in the future (a clock
    set back), was left by a killed process and is broken."""

    def __init__(self, path, wait=None, stale=10.0):
        self.path, self.stale = Path(path), stale
        self.wait = LOCK_WAIT if wait is None else wait

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        end = time.time() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if abs(time.time() - self.path.stat().st_mtime) > self.stale:
                        os.unlink(self.path)
                        continue
                except OSError:
                    pass
            except PermissionError:        # Windows: the old lock is being deleted
                pass
            if time.time() > end:
                raise LockBusy(rel(self.path))
            time.sleep(0.02)

    def __exit__(self, *exc):
        try:
            os.unlink(self.path)
        except OSError:
            pass


# --------------------------------------------------------------------------------------------
# Measuring a context from its transcript

def boundary_of(entry, offset):
    """A compaction's boundary entry as the guard keeps it, or None for any other entry. Seen
    on this PC (12 cases, Claude Code 2.1.334, plan T529 F12): one entry
    {"type": "system", "subtype": "compact_boundary", "compactMetadata": {"trigger": ...,
    "preTokens": N, "postTokens": N}} in the same transcript, then the summary."""
    if entry.get("type") != "system" or entry.get("subtype") != "compact_boundary":
        return None
    meta = entry.get("compactMetadata")
    meta = meta if isinstance(meta, dict) else {}

    def count(key):
        value = meta.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 \
            else None
    return {"at": offset, "uuid": str(entry.get("uuid") or ""),
            "time": str(entry.get("timestamp") or ""), "trigger": str(meta.get("trigger") or ""),
            "pre": count("preTokens"), "post": count("postTokens")}


ASSISTANT_TYPE = re.compile(rb'"type"\s*:\s*"assistant"')   # an entry's own type, unescaped


def unread_reply(line, main_only):
    """Whether a transcript line is a reply from a model (as turn_written counts one: not
    synthetic, its message an object) that holds no usage the guard can read."""
    try:
        entry = json.loads(line)
    except ValueError:                       # a line still being written is not a reply yet
        return False
    if not isinstance(entry, dict) or entry.get("type") != "assistant" or \
            (main_only and entry.get("isSidechain")):
        return False
    message = entry.get("message")
    if not isinstance(message, dict) or str(message.get("model") or "").startswith("<"):
        return False
    usage = message.get("usage")
    try:
        return not sum(int(usage.get(k) or 0) for k in USAGE_KEYS) > 0
    except (TypeError, ValueError, AttributeError):
        return True


def read_usage(path, main_only, size=None, marks=None, odd=None):
    """(tokens, model) from the newest assistant entry that carries usage, or None when there
    is none. Raises OSError when the file cannot be read. `size`, when given, is where the
    file ends for this reading (see measure_path); bytes past it are not read.

    A compaction's boundary (boundary_of) met before any such entry ends the search: a figure
    from before a compaction is never used (plan T529, R4). The reading is then the boundary's
    postTokens, with the model of the newest reply before it ("" when there is none), or None
    when the boundary has no postTokens. In a main transcript (main_only) a sub-agent's entry,
    boundaries included, does not count. `marks`, a list, gets the boundary when one ended
    the search.

    A reply after that boundary with no usage the guard can read (unread_reply) means a format
    it does not understand, not "no reply yet": the result is then None, whatever the boundary
    holds, and `odd`, a list, gets the reply's place in the file, for measure_path to say as a
    fault (review T535 finding 1: the reading stuck at postTokens through 50 such replies).

    The transcript format is internal to Claude Code and can change with a version. A
    synthetic entry (model '<synthetic>', written for an error) and one with no usage are
    passed over. Seen on this PC (2026-12-09): none of 24,181 replies in the 80 newest
    transcripts, 828 of them after a boundary, was without usage."""
    size = os.path.getsize(path) if size is None else size
    block, scanned, tail = 1 << 18, 0, b""
    boundary = unread = None
    with open(path, "rb") as f:
        pos = size
        while pos > 0 and scanned < (96 << 20):
            step = min(block, pos)
            pos -= step
            f.seek(pos)
            chunk = f.read(step)
            scanned += step
            if b"\n" not in chunk and pos > 0:
                tail = chunk + tail          # one very long line: keep going, in bigger steps
                block = min(block * 2, 8 << 20)
                continue
            lines = (chunk + tail).split(b"\n")
            start = pos
            if pos > 0:
                tail, lines = lines[0], lines[1:]
                start += len(tail) + 1
            else:
                tail = b""
            offsets = []
            for line in lines:
                offsets.append(start)
                start += len(line) + 1
            for line, offset in zip(reversed(lines), reversed(offsets)):
                if boundary is None and b"compact_boundary" in line:
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        entry = None
                    if isinstance(entry, dict) and not (main_only and entry.get("isSidechain")):
                        boundary = boundary_of(entry, offset)
                    if boundary:
                        if isinstance(marks, list):
                            marks.append(boundary)
                        if unread is not None:       # a reply after it the guard cannot read
                            if isinstance(odd, list):
                                odd.append(unread)
                            return None
                        if not boundary["post"]:
                            return None
                        continue
                if b"assistant" not in line:
                    continue
                if b'"usage"' not in line:
                    if boundary is None and unread is None and ASSISTANT_TYPE.search(line) \
                            and unread_reply(line, main_only):
                        unread = offset
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or entry.get("type") != "assistant" or \
                        (main_only and entry.get("isSidechain")):
                    continue
                message = entry.get("message") or {}
                if not isinstance(message, dict):
                    continue
                model = str(message.get("model") or "")
                if model.startswith("<"):
                    continue
                if boundary:                 # only its model: the figure is the boundary's
                    return boundary["post"], model
                usage = message.get("usage") or {}
                try:
                    total = sum(int(usage.get(k) or 0) for k in USAGE_KEYS)
                except (TypeError, ValueError, AttributeError):
                    total = 0
                if total > 0:
                    return total, model
                if unread is None:
                    unread = offset
    if boundary:
        return boundary["post"], ""
    return None


def turn_written(path, main_only, size=None):
    """Whether the transcript shows a finished turn: an entry of a reply from a model (not a
    synthetic one), or a tool's result. Read from the start, stopping at the first one found;
    a file longer than 96 MB with none counts as having one. Raises OSError. `size`, when
    given, is where the file ends for this reading (see measure_path): a line that runs past
    it is cut there, and nothing after it is read.

    Seen on this PC (2026-11-28): at the first tool call of a session or a sub-agent the
    transcript holds the prompt, its attachments and the request, often over 700 KB, and no
    reply yet: the reply's entry is written after the hook has run."""
    scanned = 0
    with open(path, "rb") as f:
        for line in f:
            if size is not None:
                if scanned >= size:
                    break
                line = line[:size - scanned]
            scanned += len(line)
            if scanned > (96 << 20):
                return True
            if b"assistant" not in line and b"tool_result" not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict) or (main_only and entry.get("isSidechain")):
                continue
            message = entry.get("message")
            if not isinstance(message, dict):
                continue
            if entry.get("type") == "assistant" and \
                    not str(message.get("model") or "").startswith("<"):
                return True
            content = message.get("content")
            if entry.get("type") == "user" and isinstance(content, list) and any(
                    isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
                return True
    return False


def last_usage(path, main_only):
    """read_usage, with None for a file that cannot be read."""
    try:
        return read_usage(path, main_only)
    except OSError:
        return None


def table_window(model):
    """The context window Claude Code gives a model, from the model configuration docs, or
    None for a model the table does not know. The transcript does not record it."""
    name = (model or "").lower()
    family = re.search(r"(fable|mythos|opus|sonnet|haiku)", name)
    if not family and "[1m]" not in name:
        return None
    if os.environ.get("CLAUDE_CODE_DISABLE_1M_CONTEXT") == "1":
        return SMALL
    if "[1m]" in name or family.group(1) in ("fable", "mythos"):
        return ONE_M
    digits = [int(p) for p in re.split(r"[-\[\]._]", name) if p.isdigit() and len(p) < 3]
    version = tuple(digits[:2]) if digits else (0,)
    first_big = {"opus": (4, 7), "sonnet": (5,), "haiku": (5, 5)}[family.group(1)]
    return ONE_M if version >= first_big else SMALL


LEARNED = None
CONFIRM_READINGS = 3     # rising readings above the table's window, in one transcript, that
#                          correct it (window_for)
SEEN_KEPT = 30           # readings above the table kept per model, across transcripts


def learned_windows():
    """state/windows.json: {"windows": {model: window}, "seen": {model: [reading, ...]}}."""
    global LEARNED
    if LEARNED is None:
        data = read_json(STATE / "windows.json", {}) or {}
        if not isinstance(data, dict):
            data = {}
        windows = data.get("windows") if isinstance(data.get("windows"), dict) else {}
        seen = data.get("seen") if isinstance(data.get("seen"), dict) else {}
        LEARNED = {"windows": windows, "seen": seen}
    return LEARNED


def window_for(model, tokens=0, source=""):
    """The window to measure against, or None for a model the guard does not know.

    SCBOT_CONTEXT_WINDOW sets it outright, to any size. Otherwise it is the table's figure,
    unless readings have proved the table wrong. One reading never does: a reading above the
    table's window is measured against 1,000,000 for that reading only, and the table is
    corrected (to 1,000,000, never more) once one conversation of that model has grown past
    it: CONFIRM_READINGS readings above it in one transcript, each larger than the one before.
    That is what a table that is wrong looks like, because a context only grows while
    compaction is off. A reading at or under the window ends that transcript's run, and a
    smaller one starts it again, so odd readings in several transcripts, or spikes between
    ordinary readings, never add up to a correction. Only a hook call writes the correction
    (state/windows.json); a command never does. A reading above 1,000,000 is not a window at
    all: measure_path treats it as a bad reading."""
    forced = env_int("SCBOT_CONTEXT_WINDOW", 0)
    if forced > 0:
        return forced
    table = table_window(model)
    if table is None:
        return None
    learned = learned_windows()
    try:
        corrected = int(learned["windows"].get(model) or 0)
    except (TypeError, ValueError, OverflowError):    # hand-edited (1e400 is infinite): none
        corrected = 0
    window = max(table, min(ONE_M, corrected))
    if tokens > ONE_M:
        return window
    if CALL is None or not source or tokens <= 0:   # a command, or no reading: count nothing
        return window if tokens <= window else ONE_M
    name = Path(str(source)).name
    seen = learned["seen"].get(model)
    seen = [r for r in seen if isinstance(r, str)] if isinstance(seen, list) else []

    def figure_of(reading):
        try:
            return int(reading.rpartition("|")[2])
        except ValueError:
            return 0
    run = [figure_of(r) for r in seen if r.rpartition("|")[0] == name]
    if tokens <= window:
        if run:                                 # back under: this transcript's run is over
            learned["seen"][model] = [r for r in seen if r.rpartition("|")[0] != name]
            write_json(STATE / "windows.json", learned)
        return window
    if run and tokens == run[-1]:               # the same reading again: nothing new
        return ONE_M
    if run and tokens < run[-1]:                # not growing: start this transcript's run again
        seen, run = [r for r in seen if r.rpartition("|")[0] != name], []
    seen = (seen + ["%s|%d" % (name, tokens)])[-SEEN_KEPT:]
    learned["seen"][model] = seen
    count = sum(1 for r in seen if r.rpartition("|")[0] == name)
    if count >= CONFIRM_READINGS:
        learned["windows"][model] = ONE_M
        log("window for %s corrected from %d to %d (%d rising readings above it in %s, the "
            "latest %d tokens)" % (model, window, ONE_M, count, name, tokens))
        fault("window", "the guard's table gave model %s a window of %s tokens, and one "
              "conversation has grown past it on %d readings in a row (the latest %s), so the "
              "table is wrong. The guard now measures that model against %s. Tell the user, so "
              "that the table in tools/scbot.py can be fixed" % (
                  model, format(window, ","), count, format(tokens, ","),
                  format(ONE_M, ",")))
    write_json(STATE / "windows.json", learned)
    return ONE_M


def agent_transcript(main_transcript, agent_id):
    """<project>/<session>.jsonl -> <project>/<session>/subagents/agent-<id>.jsonl, or the path
    itself when it already names that sub-agent's own file."""
    path = Path(main_transcript)
    bare = bare_id(agent_id)
    if path.name in ("agent-%s.jsonl" % bare, "%s.jsonl" % bare):
        return path
    folder = path.with_suffix("") / "subagents"
    for name in ("agent-%s.jsonl" % bare, "%s.jsonl" % bare):
        if (folder / name).exists():
            return folder / name
    return folder / ("agent-%s.jsonl" % bare)


def measure_path(path, main_only, fallback=""):
    """{'pct','tokens','window','model','path'}, or {'fault': cause, 'detail': ...}, or None
    when there is nothing to measure yet: a transcript with no usage in it and no finished turn
    (see turn_written), whatever its size. No usage after a finished turn is a fault: the
    transcript's format may have changed.

    Both reads stop at one size, taken once: the file as it stood at that moment. Claude Code
    appends the reply's entries at about the moment a tool call's hook runs. Seen 2026-11-29
    and 2026-12-06 (task T378): three first tool calls faulted with "no usage" on transcripts
    the guard reads well at every state the file can stand in. Inferred (strongly): the
    reply's entries landed between the two reads, so the usage read found nothing and the
    turn read found the reply. Within one size, no usage and a finished turn means a reply
    with no usage the guard can read, which is a real fault.

    After a compaction (read_usage) the result also carries the boundary ("boundary"), and a
    boundary with no postTokens gives {'after_compaction': True, 'boundary', 'path'}: no figure
    until the next reply, and no fault (plan T529, R4). A reply after the boundary with no usage
    the guard can read is a fault, with or without postTokens, carrying the boundary so the
    compaction is still recorded (review T535 finding 1). `fallback` stands in for the model of
    a boundary's reading with no reply before it (the session record's model)."""
    marks, odd = [], []
    try:
        size = os.path.getsize(path)
        found = read_usage(path, main_only, size, marks=marks, odd=odd)
    except FileNotFoundError:
        return {"fault": "missing", "detail": rel(path)}
    except OSError as error:
        return {"fault": "unreadable", "detail": "%s: %s" % (rel(path), error.__class__.__name__)}
    if odd:
        return {"fault": "unreadable", "detail": "no usage in a reply after the compaction in %s"
                % rel(path), "boundary": marks[0]}
    if marks and not found:
        return {"after_compaction": True, "boundary": marks[0], "path": str(path)}
    if not found:
        try:
            if turn_written(path, main_only, size):
                return {"fault": "unreadable", "detail": "no usage in %s" % rel(path)}
        except OSError:
            pass
        return None
    tokens, model = found
    model = model or str(fallback or "")
    m = measured(path, tokens, model)
    if marks:
        m["boundary"] = marks[0]
    return m


def measured(path, tokens, model):
    """measure_path's result for one reading."""
    largest = env_int("SCBOT_CONTEXT_WINDOW", 0) or ONE_M
    if tokens > largest and table_window(model) is not None:
        return {"fault": "reading", "detail": "%s tokens for model %s in %s, more than any "
                "window it has" % (format(tokens, ","), model, rel(path)),
                "model": model, "tokens": tokens}
    window = window_for(model, tokens, path)
    if not window:
        return {"fault": "model", "detail": "'%s'" % model, "model": model, "tokens": tokens}
    return {"pct": 100.0 * tokens / window, "tokens": tokens, "window": window, "model": model,
            "path": str(path)}


NO_REPLY_GRACE = 60      # seconds after its first tool call that an actor may show no reply


def held_to_grace(m, marker, path):
    """measure_path's "nothing to measure yet", bounded in time, for a PreToolUse hook. The
    reply that holds a tool call reaches the transcript a fraction of a second after the hook
    (seen 2026-11-28), so an actor still showing no usage and no finished turn NO_REPLY_GRACE
    after its first tool call has a transcript the guard does not understand: a format it
    cannot read is then a fault, whatever the format is. `marker` (the actor's own file beside
    its other state) keeps the moment of that first call; nothing else writes it."""
    if m is not None or not path:
        return m
    first = mtime(marker)
    if not first:
        set_marker(marker, now())
        return None
    waited = now() - first
    if waited <= NO_REPLY_GRACE:
        return None
    return {"fault": "unreadable", "detail": "no usage and no reply in %s, %d s after its first "
            "tool call" % (rel(path), waited)}


def measure(transcript, agent_id=None, fallback=""):
    """Context use of a main conversation, or of one of its sub-agents when agent_id is given.
    See measure_path for what comes back; None also when no transcript is named."""
    if not transcript:
        return None
    path = Path(os.path.expanduser(str(transcript)))
    if agent_id:
        path = agent_transcript(path, agent_id)
    return measure_path(path, main_only=not agent_id, fallback=fallback)


def figure(m):
    return "%.0f%% (%s of %s tokens)" % (m["pct"], format(m["tokens"], ","),
                                         format(m["window"], ","))


def shown(m):
    if not m:
        return "not measured yet"
    if "pct" in m:
        return figure(m)
    if m.get("after_compaction"):
        return "not measured since its compaction (no reply yet)"
    return "unknown (%s: %s)" % (m.get("fault"), m.get("detail", ""))


# --------------------------------------------------------------------------------------------
# Sessions

def session_dir(session_id):
    return STATE / (clean(session_id) or "unknown")


def all_sessions():
    out = []
    if STATE.is_dir():
        for folder in STATE.iterdir():
            if folder.is_dir():
                record = read_json(folder / "session.json")
                if isinstance(record, dict) and record.get("id"):
                    out.append(record)
    return out


def is_live(record):
    return not record.get("ended") and not record.get("closed") and \
        now() - record.get("seen_t", 0) < LIVE_HOURS * 3600


def live_sessions():
    """The live session records. A folder untouched for longer than a session stays live is
    passed over unread, so the cost does not grow with every session ever registered."""
    out = []
    try:
        entries = list(os.scandir(STATE))
    except OSError:
        return out
    for entry in entries:
        try:          # a file's age, so the file clock: time.time(), not now()
            if not entry.is_dir() or \
                    time.time() - entry.stat().st_mtime > (LIVE_HOURS + 1) * 3600:
                continue
        except OSError:
            continue
        record = read_json(Path(entry.path) / "session.json")
        if isinstance(record, dict) and record.get("id") and is_live(record):
            out.append(record)
    return out


def save_session(record):
    if record.get("_volatile"):
        return False
    return write_json(session_dir(record["id"]) / "session.json", record)


def dashboard_env():
    """Whether this hook runs for the dashboard's terminal session (DASHBOARD_KIND)."""
    return os.environ.get("SCBOT_SESSION_KIND", "").strip().lower() == DASHBOARD_KIND


def is_dashboard(record):
    return record.get("kind") == DASHBOARD_KIND


def mark_dashboard(record):
    """Make a record the dashboard's: its kind, and its prompt file unless one was typed."""
    record["kind"] = DASHBOARD_KIND
    if not record.get("prompt_file"):
        record["prompt_file"] = DASHBOARD_PROMPT


def label_for(series, taken):
    """The label a new session of a series gets, given the labels other live sessions hold. The
    user's word of 2026-12-09: one SCBOT session at a time, called just SCBOT, so the first is
    the series' plain name (SCBOT, or DASH for the dashboard's terminal session). A second live
    one, started by mistake, gets the lowest free number from 2 (SCBOT-2, DASH-2): it is never
    refused, and the start notice tells the user (ONE_SESSION). Until then every label was
    numbered from 1 (SCBOT-1); a record that holds such a label keeps it, and an old SCBOT-1 does
    not stop a new session from being plain SCBOT."""
    if series not in taken:
        return series
    number = 2
    while "%s-%d" % (series, number) in taken:
        number += 1
    return "%s-%d" % (series, number)


def label_series(label):
    """A label's series: SCBOT for SCBOT, SCBOT-1 and SCBOT-2, DASH for DASH and DASH-2, WORKER
    for WORKER-2."""
    return re.sub(r"-(\d+|\?)$", "", str(label or ""))


def series_of(record):
    """The series a session is labeled in: DASH for the dashboard's terminal session, the role
    (ROLE_SERIES) for a stand-alone role session, known from the prompt file typed first, and
    SCBOT for every other one, a session whose first prompt has not come yet included. A start
    cannot know the prompt, so a new session's label is settled at its first prompt
    (settle_session)."""
    if is_dashboard(record):
        return "DASH"
    return ROLE_SERIES.get(record.get("prompt_file") or "", "SCBOT")


def assign_label(record, settle=False):
    """Give a record the label of its series (series_of) that no other live session holds
    (label_for: the plain name, and a number from 2 only beside a live one), and save it, under
    the state lock so that two new sessions cannot take the same one. With `settle` (a session's
    first prompt) a label already of the series is kept, unless it is numbered and the plain one
    is free; returns the old label when the label changed, else None."""
    series = series_of(record)

    def pick():
        taken = {r.get("label") for r in live_sessions() if r.get("id") != record["id"]}
        old = record.get("label") or ""
        if settle and label_series(old) == series and (old == series or series in taken):
            return None
        record["label"], record["label_t"] = label_for(series, taken), now()
        save_session(record)
        return old if record["label"] != old else None
    try:
        with Lock(STATE / ".lock"):
            return pick()
    except LockBusy as busy:
        fault("lock", busy)
        return pick()              # a clash this leaves is mended by keep_label_unique


def keep_label_unique(record):
    """Labels are unique among live sessions. When two hold one (a session that sat idle past
    LIVE_HOURS lost its label to a new one, then came back; or a label given without the
    lock), the one that took it last keeps it and the other is given a new one. Returns the
    old label when this record was the one renamed."""
    mine = (record.get("label_t", 0), record["id"])
    rivals = [r for r in live_sessions()
              if r.get("id") != record["id"] and r.get("label") == record.get("label")]
    if not rivals or all(mine > (r.get("label_t", 0), r["id"]) for r in rivals):
        return None
    old = record.get("label")
    assign_label(record)
    log("session %s renamed from %s to %s (the label was held by another live session)"
        % (record["id"], old, record["label"]))
    return old


def load_session(inp, create=True):
    sid = clean(inp.get("session_id")) or "unknown"
    path = session_dir(sid) / "session.json"
    record, status = read_record(path)
    if status == "ok" and isinstance(record, dict) and record.get("label"):
        record["id"] = sid
        return record
    if status == "unreadable":
        # Held by another process, or damaged. Do not make a new record over it: work on a
        # copy in memory that is never saved, and say so.
        fault("state", "cannot read %s" % rel(path))
        return {"id": sid, "label": "DASH-?" if dashboard_env() else "SCBOT-?",
                "_volatile": True, "seen_t": now()}
    if not create:
        return None
    record = {"id": sid, "label": "", "started": stamp(), "seen_t": now(),
              "transcript": lead_transcript_of(inp) or "", "model": str(inp.get("model") or "")}
    if dashboard_env():
        mark_dashboard(record)
    assign_label(record)
    return record


def lead_transcript_of(inp):
    """The main transcript named in a hook input. Inside a sub-agent the path may already be the
    sub-agent's own file, which is not the lead's."""
    path = str(inp.get("transcript_path") or "")
    if not path or Path(path).parent.name == "subagents":
        return ""
    return path


def touch_session(record, inp):
    """Keep the record current without writing it on every call. Returns the old label when
    the session had to be renamed."""
    renamed = None
    changed = False
    if now() - record.get("seen_t", 0) > 60:
        record["seen_t"] = now()
        changed = True
        renamed = keep_label_unique(record)
    path = lead_transcript_of(inp)
    if path and record.get("transcript") != path:
        record["transcript"] = path
        changed = True
    if record.get("ended"):        # a call after SessionEnd: the session is running again
        record.pop("ended", None)
        changed = True
    if changed:
        save_session(record)
    return renamed


def renamed_text(record, old):
    return ("SCBOT guard: this session is now %s. Its label %s was given to another live "
            "session while this one was idle. Use %s from here on." % (
                record["label"], old, record["label"]))


# --------------------------------------------------------------------------------------------
# A lead's mode and its state file (plan T529)

def note_mode(record):
    """Keep the session's mode in its record, as this hook call's environment gives it, so that
    `status`, `crew` and `meter` (run from a shell, whose environment is not the session's) can
    print it. Returns True in compact mode."""
    compacts = compact_mode()
    mode, why = ("compact", "") if compacts else ("closing", compact_off_by())
    if record.get("mode") != mode or record.get("mode_why", "") != why:
        record["mode"], record["mode_why"] = mode, why
        save_session(record)
    return compacts


def mode_text(record):
    """The mode in the words the prompts look for, from the record (not from this process):
    SCBOT.md (*A session that cannot compact*) says `status` says "this session cannot
    compact", and the start notice uses the same two phrases."""
    mode = record.get("mode")
    if mode == "compact":
        return "this session compacts"
    if mode == "closing":
        return "this session cannot compact (%s set)" % (record.get("mode_why") or
                                                         "compaction off")
    return "mode not recorded yet"


def lead_dir(record):
    return LEADS / (clean(record.get("label")) or "unlabeled")


def state_file(record):
    """The lead's state file: .claude/scbot/lead/<label>/STATE.md (plan T529, section 2)."""
    return lead_dir(record) / "STATE.md"


def local_time(t=None):
    """A time as the prompts write it: 2026-12-09 2:14 PM."""
    text = time.strftime("%Y-%m-%d %I:%M %p", time.localtime(now() if t is None else t))
    return re.sub(r" 0(\d:)", r" \1", text)


def compactions_of(record):
    found = record.get("compactions")
    return [c for c in found if isinstance(c, dict)] if isinstance(found, list) else []


def header_line(record):
    """The state file's second line, ready to paste."""
    return "Session: %s · written %s · compactions so far: %d" % (
        record.get("id"), local_time(), len(compactions_of(record)))


def state_notice_text(record, m):
    return ("SCBOT guard: this session's context is at %s. Bring your state file up to date now, "
            "whatever you are in the middle of: %s. Its second line, ready to paste: `%s`. Its "
            "headings, in order: %s. Claude Code compacts this session at about 75%% of its "
            "context, and from %d%% the guard holds your reading and crew starts while the file "
            "is older than your newest crew event or the user's newest prompt." % (
                figure(m), rel(state_file(record)), header_line(record),
                "; ".join(STATE_HEADINGS), LEAD_HOLD))


def state_notice(record, m):
    """The state notice at LEAD_STATE and again at LEAD_STATE_AGAIN, once each per compaction
    cycle (a compaction starts a new cycle), on a prompt or a tool call (R3). None when not
    due."""
    if not m or "pct" not in m or m["pct"] < LEAD_STATE:
        return None
    line = LEAD_STATE_AGAIN if m["pct"] >= LEAD_STATE_AGAIN else LEAD_STATE
    cycle = len(compactions_of(record))
    told = record.get("state_told")
    told = told if isinstance(told, dict) and told.get("cycle") == cycle else \
        {"cycle": cycle, "lines": []}
    if line in told["lines"]:
        return None
    told["lines"] = sorted(set(told["lines"]) | {line, LEAD_STATE})
    record["state_told"] = told
    save_session(record)
    return state_notice_text(record, m)


def ceiling_text(record, m):
    return ("SCBOT guard: this session's context is at %s, past %d%%. The compaction that should "
            "have come at about 75%% did not. Reading beyond this session's own notes, memory "
            "and the saved reports is closed, so that it does not run into the context limit. "
            "Bring your state file (%s) up to date, ask the user to type `/compact`, and wait. "
            "Still open: %s." % (figure(m), LEAD_CEILING, rel(state_file(record)),
                                 open_list("lead-reserve")))


def ceiling_user_text(record, m):
    return ("SCBOT guard: %s is at %s and was not compacted at about 75%%. Type `/compact` in "
            "that session." % (record["label"], figure(m)))


def at_ceiling(m):
    return bool(m) and "pct" in m and m["pct"] >= LEAD_CEILING


def tell_user_once(record, result, cause, text):
    """Add `text` for the user (systemMessage) to a hook result, at most once per WARN_EVERY."""
    if warned_recently(record.get("id"), cause):
        return result
    result = dict(result or {})
    result["systemMessage"] = (result.get("systemMessage", "") + " " + text).strip()
    return result


ONE_SESSION = ("SCBOT guard: %s is live in this repo beside %s. The user's rule is one SCBOT "
               "session at a time: tell the user.")


def second_session_told(record):
    """The line for a session that was live first when another SCBOT session started, once, at
    its next prompt (R20; nothing is refused). The new session leaves its label in a marker in
    this session's state folder."""
    path = session_dir(record["id"]) / "second.txt"
    try:
        other = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        os.unlink(path)
    except OSError:
        pass
    return ONE_SESSION % (other or "another SCBOT session", record.get("label"))


def settled(record):
    """Whether a session's series is known: the dashboard's always, any other once its first
    prompt has been read (prompt_checked)."""
    return is_dashboard(record) or bool(record.get("prompt_checked"))


def scbot_rivals(record):
    """The other live SCBOT sessions an SCBOT session is warned about (ONE_SESSION): every other
    live session of the SCBOT series whose first prompt has been read, since until then it may
    still be a role session. None for the dashboard's session or a role session (T557)."""
    if record.get("_volatile") or series_of(record) != "SCBOT":
        return []
    return [r for r in live_sessions() if r.get("id") != record["id"]
            and series_of(r) == "SCBOT" and r.get("prompt_checked")]


def one_session_lines(record):
    """ONE_SESSION for an SCBOT session live beside another SCBOT session, and a marker in the
    other's state folder, so that it is told once at its next prompt (second_session_told).
    Nothing is refused."""
    rivals = scbot_rivals(record)
    if not rivals:
        return []
    for other in rivals:
        set_marker(session_dir(other["id"]) / "second.txt", now(), record["label"])
    return [ONE_SESSION % (record["label"], ", ".join(r["label"] for r in rivals))]


def settle_session(record):
    """At a session's first prompt, once the prompt file typed first is known (T557): the label
    of its series (assign_label with settle), the one-session warning when it is an SCBOT session
    beside another one, and the notice of a state file an earlier session left under its label.
    A start leaves the last two to this moment, so that a role session is neither warned as a
    second SCBOT nor pointed at SCBOT's handover. Returns the lines to say."""
    lines = []
    old = assign_label(record, settle=True)
    if old:
        role = ROLE_SERIES.get(record.get("prompt_file") or "")
        lines.append(
            "SCBOT guard: this session is %s from here on (its start called it %s)%s. Its state "
            "file is %s. `python tools/scbot.py status --session %s` shows it and its crew." % (
                record["label"], old,
                ", a stand-alone %s session: it was started with prompts/%s, and the rule of one "
                "SCBOT session at a time does not count it" % (role, record["prompt_file"])
                if role else "", rel(state_file(record)), record["label"]))
    lines += one_session_lines(record)
    earlier = earlier_state_notice(record)
    if earlier:
        lines.append(earlier)
    return lines


def mode_notice(record):
    """The start notice's sentence on the mode (R20): "this session compacts" or "this session
    cannot compact", in the words the prompts look for. The window is the model's, from the
    table (a start reads no transcript, so it corrects no window)."""
    if record.get("mode") == "compact":
        window = window_for(record.get("model")) or ONE_M
        return ("Rules it enforces here: this session compacts: Claude Code compacts it at about "
                "75%% of its context (window %s tokens), it does not close at a context level, "
                "its state file is %s, header line `%s`; it closes only when the user says so. "
                "The guard tells it to bring the state file up to date at %d%% and %d%%, holds its "
                "reading and crew starts from %d%% while that file is stale, and after a "
                "compaction refuses crew starts until SCBOT.md and the state file are read again."
                % (format(window, ","), rel(state_file(record)), header_line(record), LEAD_STATE,
                   LEAD_STATE_AGAIN, LEAD_HOLD))
    return ("Rules it enforces here: this session cannot compact (%s is set in its environment: "
            "it was started before compaction was switched on, or compaction is off): it keeps "
            "the closing rule, pending closing at %d%% of its context (it takes on no new work, "
            "starts no new sub-agents, waits for the ones still running, records their results "
            "and closes), with reading closed at %d%%." % (
                record.get("mode_why") or compact_off_by() or "DISABLE_AUTO_COMPACT",
                LEAD_LIMIT, LEAD_LOW))


# --------------------------------------------------------------------------------------------
# Compaction and recovery (plan T529, G2)
#
# Under .claude/scbot/lead/<label>/: STATE.md (the lead writes it; the guard reads only its time,
# and its second line for R12), SNAPSHOT.md (the guard writes it at each PreCompact of the lead)
# and history/STATE-<yyyymmdd-hhmmss>.md (the guard's copies). The moments the hold compares the
# state file with: record["hold_t"] (a reading first at LEAD_HOLD; cleared under it and at each
# compaction), record["prompt_t"] (each prompt) and the marker state/<sid>/crew.t (each start,
# stop and hand-back of a crew member: a marker, because those events come from the sub-agents'
# hooks, which run beside the lead's and would race its record).
#
# record["compactions"]: one entry {"t", "trigger", "pre", "post", "seen", "key"} per compaction
# however many of its signals report it (R9): PostCompact, SessionStart with source "compact",
# the meter meeting a boundary not recorded yet, and PreCompact (left as record["precompact"]
# and folded into the next entry). "key" is the boundary's uuid (or its place in the file), read
# from the transcript at each signal; a signal that cannot read it joins the newest entry that
# lacks it. A new entry sets record["recover"] = {"t", "need": [repo-relative paths]} (R11).

MERGE_S = 600            # seconds within which two hook signals without a key are one compaction
ROW_MAX = 12             # crew rows and queue lines in the recovery text (R10)
CONTEXT_MAX = 5900       # the recovery text's length; a hook's context is capped at 10,000


def snapshot_file(record):
    return lead_dir(record) / "SNAPSHOT.md"


def note_crew_event(session_id):
    set_marker(session_dir(session_id) / "crew.t", now())


def clock(t):
    """A moment as 2:14:07 PM."""
    return time.strftime("%I:%M:%S %p", time.localtime(t)).lstrip("0")


def clip(text, limit):
    text = re.sub(r"[\r\n|]+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def started_t(record):
    try:
        return time.mktime(time.strptime(str(record.get("started") or ""), "%Y-%m-%d %H:%M:%S"))
    except (ValueError, OverflowError):
        return 0.0


def keep_in_history(path, why):
    """Copy a state file to history/STATE-<yyyymmdd-hhmmss>.md beside it, unless the newest copy
    there holds the same bytes. Returns the copy's path, or None when there is nothing to keep."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if not data:
        return None
    folder = Path(path).parent / "history"
    try:
        copies = sorted(folder.glob("STATE-*.md"), key=lambda p: (mtime(p), p.name))
    except OSError:
        copies = []
    try:
        if copies and copies[-1].read_bytes() == data:
            return copies[-1]
    except OSError:
        pass
    name = time.strftime("STATE-%Y%m%d-%H%M%S", time.localtime(now()))
    target, n = folder / (name + ".md"), 2
    while target.exists():
        target, n = folder / ("%s-%d.md" % (name, n)), n + 1
    if write_bytes(target, data):
        log("kept %s as %s (%s)" % (rel(path), rel(target), why))
        return target
    return None


def is_state_file(record, raw, cwd=None):
    found = repo_path(raw, cwd, strip_worktree=False)
    return found is not None and found == repo_path(str(state_file(record)),
                                                    strip_worktree=False)


CLOCK_SLACK = 1.0        # seconds: a file's time on Windows can trail time.time() a little


def hold_moments(record):
    """[(what, t)]: the moments the hold compares the state file with, each capped at now(). A
    moment later than now() means the clock stepped back since it was taken (review T535
    finding 2), and it would hold the session until the clock caught up with it."""
    found, at = [], now()
    for what, t in (
            ("the moment this session reached %d%%" % LEAD_HOLD, record.get("hold_t")),
            ("the newest start, stop or report of a crew member",
             mtime(session_dir(record["id"]) / "crew.t")),
            ("the user's newest prompt", record.get("prompt_t"))):
        if isinstance(t, (int, float)) and not isinstance(t, bool) and t:
            found.append((what, min(t, at)))
    return found


def settle_moments(record):
    """Bring a moment later than now() back to now(), in the record and in the crew marker, so
    that a write of the state file after this call is newer than every moment. Capping at the
    reading alone (hold_moments) is not enough: a capped moment moves with the clock, and the
    hold would come back a second after the write. Returns whether anything moved."""
    at, moved = now(), False
    for key in ("hold_t", "prompt_t"):
        t = record.get(key)
        if isinstance(t, (int, float)) and not isinstance(t, bool) and t > at:
            record[key], moved = at, True
    marker = session_dir(record["id"]) / "crew.t"
    if mtime(marker) > at:
        set_marker(marker, at)
        moved = True
    if moved:
        log("the clock stepped back: the hold's moments of session %s moved to now"
            % record.get("id"))
        save_session(record)
    return moved


def state_stale(record):
    """Why the state file is not fresh (plan T529, section 2), or "": missing, empty, or older
    than the hold moment, the newest crew event or the user's newest prompt (the newest of
    those it is older than is named), each capped at now() (hold_moments)."""
    try:
        info = os.stat(state_file(record))
    except OSError:
        return "missing"
    if info.st_size == 0:
        return "empty"
    older = [(t, what) for what, t in hold_moments(record) if info.st_mtime + CLOCK_SLACK < t]
    if not older:
        return ""
    t, what = max(older)
    return "older than %s (%s)" % (what, clock(t))


def newest_moment(record):
    return max([t for _, t in hold_moments(record)] or [0.0])


def hold_moment(record, m):
    """Keep record["hold_t"]: set when a reading first reaches LEAD_HOLD, cleared under it.
    True when the reading is at or past the line; False without a reading (fail open)."""
    if not m or "pct" not in m:
        return False
    if m["pct"] < LEAD_HOLD:
        if record.get("hold_t"):
            record.pop("hold_t", None)
            save_session(record)
        return False
    if not record.get("hold_t"):
        record["hold_t"] = now()
        save_session(record)
    return True


def hold_refusal(inp, record, tool, tool_input, m):
    """The hold (R5): from LEAD_HOLD in compact mode, while the state file is not fresh, every
    call that lead-reserve does not leave open (and a resume of a finished member) is refused.
    A write of the state file is always open. Its way out needs no reading: write the file. When
    a write call of it was made after the newest moment and the file is still not fresh (a path
    that cannot be written), the hold fails open, with a fault said."""
    if not hold_moment(record, m):
        return None
    settle_moments(record)
    cwd = inp.get("cwd")
    if tool in WRITE_TOOLS and is_state_file(record, written_path(tool, tool_input), cwd):
        record["state_try_t"] = now()
        save_session(record)
        return None
    resumes = tool == "SendMessage" and finished_member(record, tool_input.get("to"))
    if not resumes and open_in("lead-reserve", tool, tool_input, cwd):
        return None
    why = state_stale(record)
    if not why:
        return None
    tried = record.get("state_try_t")
    if isinstance(tried, (int, float)) and tried >= newest_moment(record):
        fault("state", "the state file %s is still %s after a write of it, so the hold is lifted "
              "until the next prompt or crew event" % (rel(state_file(record)), why))
        return None
    return out_deny(
        "SCBOT guard: this session's context is at %s, past its %d%% hold line, and its state "
        "file %s is %s. Until it is fresh, reading beyond .claude/scbot/ and memory, searching, "
        "and starting or resuming crew members are held. Write what changed, then carry on. Its "
        "second line, ready to paste: `%s`. Still open: %s." % (
            figure(m), LEAD_HOLD, rel(state_file(record)), why, header_line(record),
            open_list("lead-reserve")))


def boundary_key(b):
    return str(b.get("uuid") or "at:%s" % b.get("at")) if isinstance(b, dict) else ""


def newest_boundary(record, inp=None):
    """The newest main-chain boundary at the end of the lead's transcript, as the meter keeps it,
    or None. Reads no window (so it learns none)."""
    path = record.get("transcript") or lead_transcript_of(inp or {})
    if not path:
        return None
    marks = []
    try:
        read_usage(Path(os.path.expanduser(str(path))), True, marks=marks)
    except OSError:
        return None
    return marks[0] if marks else None


def recover_need(record):
    """What a lead reads again after a compaction before crew starts open (R11): SCBOT.md, and
    a stand-alone lead's role prompt, unless it is the dashboard's session (whose prompt file is
    not SCBOT.md); and the state file when one newer than the session's start exists, else the
    snapshot."""
    prompt = record.get("prompt_file") or ""
    need = []
    if not (is_dashboard(record) and prompt != "SCBOT.md"):
        if PROMPT_FILES.get(prompt):
            need.append("prompts/" + prompt)
        need.append("SCBOT.md")
    state = state_file(record)
    fresh = mtime(state) and mtime(state) >= started_t(record)
    need.append(rel(state if fresh else snapshot_file(record)))
    return need


def note_compaction(record, signal, trigger="", boundary=None):
    """Record one compaction however many of its signals report it, and set recover (and clear
    the hold's moment) for a new one (R9). Returns the entry."""
    key = boundary_key(boundary) if boundary else ""
    entries = compactions_of(record)
    entry = next((e for e in entries if key and e.get("key") == key), None)
    if entry is not None and signal in (entry.get("seen") or []):
        return entry
    if entry is None and entries:
        last = entries[-1]
        seen = last.get("seen") or []
        # The meter sees a compaction only after its hooks, so a hook never joins an entry the
        # meter has seen; the meter joins the newest one it has not, whatever its age.
        joins = signal == "meter" or ("meter" not in seen and
                                      now() - float(last.get("t") or 0) <= MERGE_S)
        if (not last.get("key") or not key) and signal not in seen and joins:
            entry = last
    new = entry is None
    if new:
        entry = {"t": now(), "trigger": "", "pre": None, "post": None, "seen": []}
        entries.append(entry)
    seen = [s for s in entry.get("seen") or [] if isinstance(s, str)]
    before = record.pop("precompact", None)
    if isinstance(before, dict):
        if "PreCompact" not in seen:
            seen.insert(0, "PreCompact")
        entry["trigger"] = entry.get("trigger") or str(before.get("trigger") or "")
    if signal not in seen:
        seen.append(signal)
    entry["seen"] = seen
    if key:
        entry["key"] = key
    entry["trigger"] = entry.get("trigger") or str(trigger or (boundary or {}).get("trigger")
                                                   or "")
    for name in ("pre", "post"):
        if not isinstance(entry.get(name), int) and isinstance((boundary or {}).get(name), int):
            entry[name] = boundary[name]
    record["compactions"] = entries
    if new:
        record["recover"] = {"t": now(), "need": recover_need(record)}
        for name in ("hold_t", "state_try_t"):
            record.pop(name, None)
        log("compaction %d of session %s seen by %s (trigger %s)" % (
            len(entries), record.get("id"), signal, entry["trigger"] or "?"))
    save_session(record)
    return entry


def note_meter_boundary(record, m):
    """A boundary the meter met and nobody recorded (R9). A record from before this plan has no
    "compactions": its newest boundary is taken as known, not as a new compaction."""
    boundary = (m or {}).get("boundary")
    if not boundary:
        return
    if "compactions" not in record:
        record["compactions"], record["known_boundary"] = [], boundary_key(boundary)
        save_session(record)
    elif record.get("known_boundary") != boundary_key(boundary):
        note_compaction(record, "meter", boundary=boundary)


def gate_step(record, tool, tool_input, cwd=None):
    """The re-read after a compaction (R11): (what is still to read, or None when nothing is,
    and whether this call finished it). A Read of a needed file counts (SCBOT.md and a role
    prompt only whole: no offset, no limit); a file that does not exist is never needed."""
    recover = record.get("recover")
    if not recover:
        return None, False
    need = recover.get("need") if isinstance(recover, dict) else None
    need = [n for n in need or [] if isinstance(n, str) and (ROOT / n).exists()]
    if tool == "Read":
        read = repo_path(tool_input.get("file_path"), cwd, strip_worktree=False)
        whole = tool_input.get("offset") in (None, "", 0, 1) and not tool_input.get("limit")
        need = [n for n in need if not (read == n.lower() and (
            whole or not (n == "SCBOT.md" or n.startswith("prompts/"))))]
    if not need:
        record.pop("recover", None)
        save_session(record)
        return None, True
    if need != recover.get("need"):
        recover["need"] = need
        save_session(record)
    return need, False


def gate_text(need):
    return ("SCBOT guard: this session was compacted, and starting or resuming crew members waits "
            "until it has read again, with the Read tool: %s (SCBOT.md and a role prompt whole, "
            "with no offset and no limit). Reading, searching, commands and answering the user "
            "are open." % "; ".join(need))


def with_context(result, event, text):
    """Add a line to a hook result: to a refusal's reason, or to the context."""
    if not text:
        return result
    spec = (result or {}).get("hookSpecificOutput") or {}
    if spec.get("permissionDecision") == "deny":
        spec["permissionDecisionReason"] += " " + text
        return result
    result = dict(result or {})
    spec = result.setdefault("hookSpecificOutput", {"hookEventName": event})
    spec["additionalContext"] = (spec.get("additionalContext", "") + "\n" + text).strip()
    return result


def crew_since(record):
    """Members running (or silent), and those stopped since the state file was written (every
    member when there is none): the snapshot's and the recovery text's crew."""
    rows, _ = member_rows(record)
    written = mtime(state_file(record))
    return [r for r in rows if r["state"] != "done" or not written or r["last"] >= written]


CREW_HEAD = ("| Task | Type | Agent id | Name | State | Last active | Report | Handoff |\n"
             "| --- | --- | --- | --- | --- | --- | --- | --- |")


def crew_row(row):
    meta = row["meta"]
    handoff = handoff_path(row["id"], meta)
    state = handoff_state(handoff)
    last = clock(row["last"]) if row["last"] else "?"
    return "| %s |" % " | ".join(clip(cell, width) for cell, width in (
        (member_task(meta) or "-", 10), (meta.get("type") or "agent", 16), (row["id"][:12], 12),
        (meta.get("name") or meta.get("desc") or "-", 30),
        ("done %s" % last if row["state"] == "done" else row["state"], 16), (last, 11),
        (meta.get("report") or "-", 60),
        ("%s: %s" % (rel(handoff), state) if state else "%s (none yet)" % rel(handoff), 90)))


def queue_lines():
    """The queue's claimed and handed-over tasks, one line each, as `queue list` prints them."""
    out = []
    for task in queue_tasks():
        state = task["state"]
        if state == "open" and task.get("handover"):
            state = "handed-over"
        elif state != "claimed":
            continue
        out.append("%s  %-11s %-9s %-8s %s" % (task.get("id"), state, task.get("role") or "-",
                                               task.get("owner") or "-",
                                               clip(task.get("title"), 80)))
    return out


def reading_text(m):
    if m and "pct" in m:
        return "%s of %s (%.1f%%)" % (format(m["tokens"], ","), format(m["window"], ","), m["pct"])
    return shown(m)


def snapshot_text(record, m, trigger):
    """SNAPSHOT.md, from the guard's records only (plan T529, section 3)."""
    state = state_file(record)
    written = mtime(state)
    lines = ["# %s snapshot (written by the guard at a compaction)" % record["label"],
             "Session: %s · %s %s · trigger %s · context %s" % (
                 record["id"], time.strftime("%Y-%m-%d", time.localtime(now())), clock(now()),
                 trigger, reading_text(m)),
             "State file: %s" % ("%s, written %s before this" % (
                 rel(state), age_text(max(0, now() - written))) if written else
                 "none (%s)" % rel(state)), "", "## Crew"]
    rows = crew_since(record)
    lines += [CREW_HEAD] + [crew_row(r) for r in rows] if rows else \
        ["No crew member is running or has stopped since the state file was written."]
    lines += ["", "## Queue"] + (queue_lines() or ["Nothing is claimed or handed over."])
    return "\n".join(lines) + "\n"


def summary_text(record):
    """The summary's instructions, plain text, under 2,000 characters (R7)."""
    written = mtime(state_file(record))
    running, _ = crew_count(record)
    crew = "; ".join("%s %s %s" % (member_task(member_meta(record["id"], b)) or "no task", b,
                                    member_meta(record["id"], b).get("name") or "no name")
                     for b in running[:CREW_MAX]) or "none is running"
    text = ("Instructions for this summary, from the SCBOT guard: this conversation is %s "
            "(session %s). Keep the label %s. Keep what the user asked and decided since %s, in "
            "their own words. Keep each running crew member's task id, agent id and name (%s). "
            "Keep every question still waiting on the user. The rest is in two files the session "
            "reads after the compaction: %s (its state file) and %s (the guard's snapshot of its "
            "crew and the queue)." % (
                record["label"], record["id"], record["label"],
                local_time(written) if written else "the session's start (it has no state file)",
                clip(crew, 900), rel(state_file(record)), rel(snapshot_file(record))))
    return text[:1990]


def member_compaction(inp):
    """(bare id, transcript path) of the sub-agent a compaction hook is for (an agent_id in the
    input, or a transcript under subagents/), or (None, None) for the lead's own."""
    raw = str(inp.get("transcript_path") or "")
    bare = bare_id(inp.get("agent_id"))
    under = bool(raw) and Path(raw).parent.name == "subagents"
    if not bare and under:
        bare = bare_id(Path(raw).stem)
    if not bare:
        return None, None
    if under:
        return bare, Path(os.path.expanduser(raw))
    return bare, agent_transcript(Path(os.path.expanduser(raw)), bare) if raw else None


def on_pre_compact(inp):
    """R7, R8: a sub-agent's automatic compaction under CREW_COMPACT_BLOCK is blocked (a window
    is set too low: a crew member is held at CREW_LIMIT). The lead's own is never blocked: the
    snapshot is written, the state file kept in history/, and the summary's instructions printed
    as plain text ({"_plain": ...}; see run_hook and cmd_hook)."""
    trigger = str(inp.get("trigger") or "auto")
    bare, path = member_compaction(inp)
    if bare:
        if trigger != "auto" or path is None:
            return None
        m = measure_path(path, main_only=False)
        if not m or "pct" not in m or m["pct"] >= CREW_COMPACT_BLOCK:
            return None
        log("blocked an automatic compaction of sub-agent %s in session %s at %s: a window is "
            "set too low" % (bare, inp.get("session_id"), figure(m)))
        result = out_block(
            "SCBOT guard: an automatic compaction of this sub-agent came at %s, under %d%%, so a "
            "compaction window is set too low (a crew member is held at %d%% and never needs "
            "one). It was blocked. `python tools/scbot.py check` finds where the window is set."
            % (figure(m), CREW_COMPACT_BLOCK, CREW_LIMIT))
        record = load_session(inp, create=False)
        marker = (crew_dir(record["id"]) if record else STATE) / ("%s.early" % bare)
        if not marker.exists() and set_marker(marker, now()):
            result["systemMessage"] = (
                "SCBOT guard: blocked an automatic compaction of sub-agent %s at %s: a "
                "compaction window is set too low. `python tools/scbot.py check` finds where."
                % (bare, figure(m)))
        return result
    record = load_session(inp)
    m = measure(record.get("transcript") or lead_transcript_of(inp),
                fallback=record.get("model") or "")
    record["precompact"] = {"t": now(), "trigger": trigger}
    if trigger == "auto" and m and "pct" in m and m["pct"] < LEAD_COMPACT_MIN:
        log("an automatic compaction of %s came early, at %s" % (record["label"], figure(m)))
        record["early"] = (
            "SCBOT guard: the automatic compaction of %s came at %s, under %d%%: early. Claude "
            "Code should compact this session at about 75%%; a window set too low makes it come "
            "early. `python tools/scbot.py check` finds where. Tell the user." % (
                record["label"], figure(m), LEAD_COMPACT_MIN))
    save_session(record)
    keep_in_history(state_file(record), "compaction")
    write_text(snapshot_file(record), snapshot_text(record, m, trigger))
    return {"_plain": summary_text(record)}


def on_post_compact(inp):
    """R9: record the lead's compaction. It says nothing (PostCompact decides nothing)."""
    if member_compaction(inp)[0]:
        return None
    record = load_session(inp)
    note_compaction(record, "PostCompact", str(inp.get("trigger") or ""),
                    newest_boundary(record, inp))
    return None


def ordinal(n):
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(
        n % 10, "th"))


def recovery_text(record, entry):
    """SessionStart with source compact (R10): what to read, the crew, the queue, the gate. Under
    CONTEXT_MAX characters whatever the crew's and the queue's size."""
    n, pre = len(compactions_of(record)), entry.get("pre")
    at = "at %s tokens" % format(pre, ",") if isinstance(pre, int) else \
        "at a token count the guard did not see"
    state, snap, label = rel(state_file(record)), rel(snapshot_file(record)), record["label"]
    prompt = record.get("prompt_file") or ""
    if is_dashboard(record) and prompt != "SCBOT.md":
        steps = ("read %s (or %s, when the state file is older than this conversation) and the "
                 "last 20 lines of .claude/scbot/notes/dashboard/play-notes.md" % (state, snap))
    else:
        steps = ("read prompts/%s whole; " % prompt) if PROMPT_FILES.get(prompt) else ""
        steps += ("read SCBOT.md whole; read %s and %s; run `python tools/scbot.py status "
                  "--session %s` and `python tools/scbot.py queue list`; read each report listed "
                  "below that your state file does not show as handled; for each task in flight, "
                  "read its HANDOFF.md" % (state, snap, label))
    lines = ["SCBOT guard: your conversation was just compacted (compaction %d of this session, "
             "%s). What you remember is a summary. Before any other work, in this order: %s. "
             "Then tell the user in one line that you compacted and where things stand." % (
                 n, at, steps)]
    need = (record.get("recover") or {}).get("need") if isinstance(
        record.get("recover"), dict) else None
    need = [n for n in need or [] if isinstance(n, str) and (ROOT / n).exists()]
    if need:
        lines.append("Starting or resuming crew members is refused until you have read, with the "
                     "Read tool: %s (SCBOT.md and a role prompt whole, no offset or limit)."
                     % "; ".join(need))
    rows = crew_since(record)
    if rows:
        lines += ["Crew, running or stopped since your state file was written:", CREW_HEAD]
        lines += [crew_row(r) for r in rows[:ROW_MAX]]
        if len(rows) > ROW_MAX:
            lines.append("%d more: `python tools/scbot.py status --session %s` shows them."
                         % (len(rows) - ROW_MAX, label))
    else:
        lines.append("Crew: none running, and none stopped since your state file was written.")
    queue = queue_lines()
    if queue:
        lines += ["Queue, claimed and handed over:"] + queue[:ROW_MAX]
        if len(queue) > ROW_MAX:
            lines.append("%d more: `python tools/scbot.py queue list` shows them."
                         % (len(queue) - ROW_MAX))
    text = "\n".join(lines)
    while len(text) > CONTEXT_MAX and len(lines) > 1:
        lines.pop(-2 if len(lines) > 2 else -1)
        text = "\n".join(lines)
    return text[:CONTEXT_MAX]


def earlier_state_notice(record):
    """R12: the label's state file was written by another session. Said at a start, and the
    file kept in history/ then, so the new session's first write loses nothing. None when the
    file is this session's or there is none."""
    path = state_file(record)
    second = state_second_line(path)
    if second is None:
        return numbered_state_notice(record)
    found = re.match(r"\s*Session:\s*([^\s·]+)", second)
    owner, written = (found.group(1) if found else ""), mtime(path)
    if owner == record["id"] or (not owner and written >= started_t(record)):
        return None
    whose = state_writer(owner)
    kept = keep_in_history(path, "written by an earlier session")
    return ("SCBOT guard: the state file %s was written by %s, last at %s. It is that session's "
            "handover: read it before anything else. Your first write replaces it%s." % (
                rel(path), whose, local_time(written),
                "; the guard has kept it as %s" % rel(kept) if kept else ""))


def state_second_line(path):
    """A state file's second line (the one that names its session), or None when it cannot be
    read."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return (f.readline(), f.readline())[1]
    except OSError:
        return None


def numbered_state_notice(record):
    """The first start as a plain label (SCBOT, DASH) finds no state file of its own: the
    handover then sits under the numbered label the last session of the series had before
    2026-12-09 (lead/SCBOT-1/STATE.md). Said at the start with the newest such file another
    session wrote; nothing is copied, since this session's writes go to its own file. None for a
    numbered label, so that a second session started by mistake is not pointed at another
    live session's file as its handover."""
    label = str(record.get("label") or "")
    if not label or label_series(label) != label:
        return None
    best = None
    try:
        entries = list(os.scandir(LEADS))
    except OSError:
        return None
    for entry in entries:
        if not entry.is_dir() or entry.name == label or label_series(entry.name) != label:
            continue
        path = Path(entry.path) / "STATE.md"
        second = state_second_line(path)
        if second is None:
            continue
        found = re.match(r"\s*Session:\s*([^\s·]+)", second)
        owner = found.group(1) if found else ""
        if owner == record["id"]:
            continue
        if best is None or mtime(path) > best[0]:
            best = (mtime(path), path, owner)
    if best is None:
        return None
    written, path, owner = best
    return ("SCBOT guard: this session's state file %s does not exist yet. The newest state file "
            "of the %s sessions is %s, written by %s, last at %s: it is that session's handover, "
            "read it before anything else. Write your own state to %s." % (
                rel(state_file(record)), label, rel(path), state_writer(owner),
                local_time(written), rel(state_file(record))))


def state_writer(owner):
    """The session a state file's second line names, as the notices say it."""
    other = read_record(session_dir(clean(owner)) / "session.json")[0] if clean(owner) else None
    if isinstance(other, dict):
        return "session %s (%s, %s)" % (owner, other.get("label") or "no label",
                                        session_state(other))
    if owner:
        return "session %s (no record of it is left)" % owner
    return "an earlier session (its second line names none)"


# --------------------------------------------------------------------------------------------
# A crew member's task and handoff note (plan T529, section 7)

TASK_IN = re.compile(r"\bT\d{3,6}\b")


def member_task(meta):
    """The task of a crew member: the first T<digits> in its name, else in its description."""
    for key in ("name", "desc"):
        found = TASK_IN.search(str((meta or {}).get(key) or ""))
        if found:
            return found.group(0)
    return ""


def handoff_path(bare, meta):
    """Where a member's handoff note is expected: its task's notes folder, else its own."""
    task = member_task(meta)
    return NOTES / (task if task else "agent-%s" % bare) / "HANDOFF.md"


HANDOFF_HEADINGS = ("Asked", "Done", "Files touched", "Tests", "Left", "Next step", "Questions",
                    "Tried, did not work")


def keep_ask(record, token, tool_input):
    """R13: a crew start's name and description, kept beside its reservation for SubagentStart
    to bind: PostToolUse brings them only after a foreground member has ended."""
    ask = {"type": str(tool_input.get("subagent_type") or "general-purpose"),
           "name": str(tool_input.get("name") or ""),
           "desc": str(tool_input.get("description") or "")}
    if not (ask["name"] or ask["desc"]):
        return
    path = crew_dir(record["id"]) / ("%s.ask" % (clean(token) or "a%d" % int(now() * 1e6)))
    if write_json(path, ask):
        try:
            os.utime(path, (now(), now()))
        except OSError:
            pass


def bind_ask(record, kind, inp):
    """(name, description) for a member at its start: the SubagentStart input's own when it
    carries them (logged once), else the one kept start of its type that is waiting; with none,
    or several (which is which is not known), ("", "")."""
    if inp.get("name") or inp.get("description"):
        marker = BASE / "subagentstart-name.seen"
        if not marker.exists() and set_marker(marker, now()):
            log("SubagentStart carried a name or a description (%r, %r): used instead of the "
                "kept start" % (str(inp.get("name") or "")[:40],
                                str(inp.get("description") or "")[:40]))
        return str(inp.get("name") or ""), str(inp.get("description") or "")
    waiting = []
    for path in crew_dir(record["id"]).glob("*.ask"):
        if now() - mtime(path) > RESERVE_TTL:
            try:
                os.unlink(path)
            except OSError:
                pass
            continue
        ask = read_json(path, {})
        if isinstance(ask, dict) and ask.get("type") == kind:
            waiting.append((path, ask))
    if len(waiting) != 1:
        return "", ""
    try:
        os.unlink(waiting[0][0])
    except OSError:
        pass
    return str(waiting[0][1].get("name") or ""), str(waiting[0][1].get("desc") or "")


def handoff_hint(bare, meta, kind):
    """R14: where the member's handoff note goes, and its queue command, with the values known."""
    task = member_task(meta)
    where = rel(handoff_path(bare, meta)) if task else (
        "HANDOFF.md in your task's notes folder, or %s" % (rel(NOTES / ("agent-%s" % bare)) + "/"))
    role = kind[len("scbot-"):] if kind.startswith("scbot-") else (kind or "agent")
    return ("Your handoff note: %s; a status line: `python tools/scbot.py queue note %s --session "
            "%s-%s \"<text>\"`." % (where, task or "<task id>", role, bare[:6]))


def handoff_found(record, bare, meta):
    """R14: a HANDOFF.md not older than the member's first start, in its task's notes folder,
    its agent-<id> folder, or among the files it wrote itself (a brief may name another
    folder). The path found, or None."""
    first = started_t({"started": meta.get("started")})
    places = [NOTES / ("agent-%s" % bare) / "HANDOFF.md"]
    if member_task(meta):
        places.insert(0, handoff_path(bare, meta))
    try:
        places += [Path(name) for name, _ in wrote_records(crew_dir(record["id"]) / (
            "%s.wrote" % bare)) if name.endswith("/handoff.md")]
    except OSError:
        pass
    for place in places:
        if mtime(place) and mtime(place) + CLOCK_SLACK >= first:
            return place
    return None


def handoff_back(record, bare, meta, run):
    """R14: the text that sends a final report back for its handoff note, at most once per run
    (counted apart from the length check), or None."""
    if handoff_found(record, bare, meta) or meta.get("handoff_back") == run:
        return None
    update_meta(record["id"], bare, lambda m: m.update(handoff_back=run))
    where = handoff_path(bare, meta)
    return ("Your report is saved, but no HANDOFF.md of yours was found newer than your start. "
            "Write or refresh it first: %s (or the notes folder your brief names), with an "
            "`Agent:` line, a `State:` line and the headings %s. Then hand back your report "
            "again." % (rel(where), "; ".join(HANDOFF_HEADINGS)))


def handoff_state(path):
    """The `State:` line of a handoff note, or ""."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for _, line in zip(range(12), f):
                if line.startswith("State:"):
                    return line.strip()
    except OSError:
        pass
    return ""


# --------------------------------------------------------------------------------------------
# The crew of a session
#
# A member's state is kept in marker files in state/<session>/crew/, named by its agent id:
#   <id>.start   modified time = its last start (SubagentStart)
#   <id>.stop    modified time = its last stop (SubagentStop, SessionEnd, crew clear); the text
#                says why
#   <id>.seen    modified time = its last tool call, refreshed at most once a minute
#   <id>.json    what is known about it: type, description, model, report, transcript
#   <token>.res  a start the guard let through and has not seen begin yet (RESERVE_TTL)
# A member runs when its start is newer than its stop and something of it (start, tool call or
# transcript) is newer than SILENT. Stops and starts need no lock and no rename, so neither a
# leftover lock nor a reader holding a file can lose one.

def crew_dir(session_id):
    return session_dir(session_id) / "crew"


def member_meta(session_id, bare):
    meta = read_json(crew_dir(session_id) / ("%s.json" % bare), {})
    return meta if isinstance(meta, dict) else {}


def update_meta(session_id, bare, change):
    """Read, change and write one member's facts. Facts are for display; if the lock stays
    held the change is made without it rather than lost."""
    path = crew_dir(session_id) / ("%s.json" % bare)

    def apply():
        meta = member_meta(session_id, bare)
        change(meta)
        meta["id"] = bare
        write_json(path, meta)
        return meta
    try:
        with Lock(crew_dir(session_id) / ".lock", wait=min(LOCK_WAIT, 0.5)):
            return apply()
    except LockBusy as busy:
        fault("lock", busy)
        return apply()


def member_transcript(record, bare, meta=None):
    meta = member_meta(record["id"], bare) if meta is None else meta
    if meta.get("transcript"):
        return meta["transcript"]
    if record.get("transcript"):
        return str(agent_transcript(record["transcript"], bare))
    return ""


def crew_marks(session_id):
    """(marks by member id, live reservations as (time, path, target))."""
    marks, reserved = {}, []
    try:
        entries = list(os.scandir(crew_dir(session_id)))
    except OSError:
        return marks, reserved
    for entry in entries:
        stem, _, kind = entry.name.rpartition(".")
        if kind not in ("start", "stop", "seen", "res"):
            continue
        try:
            t = entry.stat().st_mtime
        except OSError:
            continue
        if kind == "res":
            if now() - t < RESERVE_TTL:
                try:
                    target = Path(entry.path).read_text(encoding="utf-8").strip()
                except OSError:
                    target = ""
                reserved.append((t, entry.path, target))
            else:
                try:
                    os.unlink(entry.path)
                except OSError:
                    pass
        else:
            marks.setdefault(stem, {})[kind] = t
    return marks, reserved


def member_state(record, bare, mark, meta=None):
    """'running', 'silent' (started, never stopped, but quiet past SILENT), 'done' or 'new'.

    A tool call of its own after its stop (one cleared by hand, or resumed without a start
    event) means it is at work: it counts again. So does a silent one that acts again."""
    start, stop, seen = mark.get("start", 0.0), mark.get("stop", 0.0), mark.get("seen", 0.0)
    if not start:
        return "new"
    if start <= stop and seen <= stop:
        return "done"
    last = max(start, seen)
    if now() - last <= SILENT:
        return "running"
    path = member_transcript(record, bare, meta)
    if start > stop and path and now() - mtime(path) <= SILENT:
        return "running"
    return "silent"


def crew_count(record):
    """(running member ids, live reservations)."""
    marks, reserved = crew_marks(record["id"])
    running = [bare for bare, mark in sorted(marks.items())
               if member_state(record, bare, mark) == "running"]
    return running, reserved


def reserve(record, token, target=""):
    """Count the running sub-agents and, if there is room, hold a slot for a start the guard
    lets through, all under the crew lock: four starts in one message cannot all pass the
    count. Returns (allowed, running ids, reservations)."""
    folder = crew_dir(record["id"])
    try:
        with Lock(folder / ".lock"):
            running, reserved = crew_count(record)
            if target and target in running:
                return True, running, reserved
            if len(running) + len(reserved) >= CREW_MAX:
                return False, running, reserved
            set_marker(folder / ("%s.res" % (clean(token) or "r%d" % int(now() * 1e6))),
                       now(), target)
            return True, running, reserved
    except LockBusy as busy:
        fault("lock", "%s; the crew count was not checked" % busy)
        return True, [], []


def record_start(record, bare, t):
    """A start was seen: mark it, and let it take the slot held for it (one for this id, else
    the oldest), both under the crew lock so that a count in between sees it once. If the lock
    stays held, both are done without it rather than lost."""
    def take():
        set_marker(crew_dir(record["id"]) / ("%s.start" % bare), t)
        _, reserved = crew_marks(record["id"])
        mine = [r for r in reserved if r[2] == bare] or sorted(r for r in reserved if not r[2])
        if mine:
            try:
                os.unlink(mine[0][1])
            except OSError:
                pass
    try:
        with Lock(crew_dir(record["id"]) / ".lock"):
            take()
    except LockBusy as busy:
        fault("lock", busy)
        take()


def end_crew(record, reason):
    """Mark every running or silent member stopped, for an event that ends them all."""
    marks, reserved = crew_marks(record["id"])
    for bare, mark in marks.items():
        if member_state(record, bare, mark) in ("running", "silent"):
            set_marker(crew_dir(record["id"]) / ("%s.stop" % bare), now(), reason)
    for _, path, _ in reserved:
        try:
            os.unlink(path)
        except OSError:
            pass


def crew_line(record, bare):
    meta = member_meta(record["id"], bare)
    text = "%s %s" % (meta.get("type") or "agent", bare[:10])
    if meta.get("desc"):
        text += " (%s)" % meta["desc"][:40]
    return text


def running_list(record, running, reserved):
    parts = [crew_line(record, bare) for bare in running]
    if reserved:
        parts.append("%d starting" % len(reserved))
    return "; ".join(parts)


def finished_member(record, target):
    """The id of a crew member that has started before and is not running now, named by its id
    or its name, or None."""
    target = str(target or "")
    if not target or target == "main":
        return None
    marks, _ = crew_marks(record["id"])
    bare = bare_id(target)
    if bare not in marks:
        bare = next((b for b in marks if member_meta(record["id"], b).get("name") == target),
                    None)
    if bare is None or not marks[bare].get("start"):
        return None
    return None if member_state(record, bare, marks[bare]) == "running" else bare


def report_path(record, bare):
    return REPORTS / (record.get("label") or "unlabeled") / ("%s.md" % bare)


def step_notice(session_id, actor, pct, band):
    """True once per whole percent per band, so a notice is not repeated on every call."""
    path = session_dir(session_id) / "actors" / ("%s.json" % clean(actor))
    seen = read_json(path, {}) or {}
    key = "%s:%d" % (band, int(pct) if band in ("limit", "wrap", "low", "pending") else 0)
    if seen.get("last") == key:
        return False
    seen["last"] = key
    write_json(path, seen)
    return True


def clear_hint(record):
    return ("`python tools/scbot.py crew --session %s` lists them with when each was last "
            "active. Wait for one to finish: a sub-agent whose stop was never seen stops "
            "counting by itself once it has been silent for %d minutes. Do not clear one "
            "yourself; if one looks stuck, tell the user." % (record["label"], SILENT // 60))


# --------------------------------------------------------------------------------------------
# Hook outputs

CONTEXT_EVENTS = ("SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse",
                  "SubagentStart", "SubagentStop")


def out_context(event, text):
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}


def out_deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def out_block(reason):
    return {"decision": "block", "reason": reason}


def warned_recently(session_id, cause):
    """True when this cause was already said in this session within WARN_EVERY. Kept beside the
    state, or in the temp folder when the state cannot be written."""
    import tempfile
    key = "%s|%s" % (session_id or "-", cause)
    places = [BASE / "warned.json",
              Path(tempfile.gettempdir()) / ("scbot-warned-%s.json" % clean(
                  ROOT.as_posix().lower())[-60:])]
    for place in places:
        seen = read_json(place, {}) or {}
        if not isinstance(seen, dict):
            seen = {}
        if now() - float(seen.get(key, 0) or 0) < WARN_EVERY:
            return True
        seen = {k: t for k, t in seen.items() if now() - float(t or 0) < max(WARN_EVERY, 3600)}
        seen[key] = now()
        global CALL
        held, CALL = CALL, None          # a failure here is not itself a fault to say
        try:
            ok = write_json_quiet(place, seen)
        finally:
            CALL = held
        if ok:
            return False
    return False


def write_json_quiet(path, obj):
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(path).with_name("%s.%d.tmp" % (Path(path).name, os.getpid()))
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f)
        os.replace(tmp, path)
        return True
    except OSError:
        return False


def add_faults(event, result):
    """Say the call's faults: to the model through the event's context (or the refusal's
    reason) and to the user through systemMessage, each cause at most once per WARN_EVERY."""
    if CALL is None or not CALL.faults:
        return result
    said, causes = [], []
    for cause, detail in CALL.faults.items():
        if not warned_recently("%s/%s" % (CALL.session_id, CALL.actor), cause):
            log("fault %s in session %s (%s): %s" % (cause, CALL.session_id, event, detail))
            said.append(FAULT_TEXT.get(cause, "{detail}").format(detail=detail))
            causes.append(cause)
    if not said:
        return result
    text = "SCBOT guard: " + ". Also, ".join(said) + "."
    if any(cause != "window" for cause in causes):
        text += " The call went ahead. Tell the user; `python tools/scbot.py check` may say why."
    result = dict(result or {})
    result["systemMessage"] = (result.get("systemMessage", "") + " " + text).strip()
    specific = result.get("hookSpecificOutput")
    if specific and specific.get("permissionDecision") == "deny":
        specific["permissionDecisionReason"] += " " + text
    elif event in CONTEXT_EVENTS and not result.get("decision"):
        specific = result.setdefault("hookSpecificOutput", {"hookEventName": event})
        specific["additionalContext"] = (specific.get("additionalContext", "") + "\n" + text) \
            .strip()
    return result


def note_measure_fault(m, missing_ok=False):
    """A reading that failed is a fault, except a missing file where one is not expected yet."""
    if m and "fault" in m and not (missing_ok and m["fault"] == "missing"):
        fault(m["fault"], m.get("detail", ""))


# --------------------------------------------------------------------------------------------
# Hook events

def supersede_dashboards(own_id):
    """Close every other live dashboard record of this repo as `close --force` closes a session
    (it never looks at the crew): its claims handed over and the record closed, with
    SUPERSEDED_NOTE (and `superseded_by`, so that its own conversation's next start or prompt can
    tell this from a close of its own: reopen_superseded). Nothing else is done to it: no agent is
    ended, and its crew's markers are left as they are. Under the state lock, each record read
    afresh, so the close is not made over a stale copy and does not interleave with a label
    being given. A record's own hooks save it without the lock, so a save of the old
    conversation in the same moment can still undo the close; that conversation is running,
    which is reopen_superseded's case, and labels are mended by keep_label_unique. Returns
    [(label, handed task ids)]."""
    try:
        with Lock(STATE / ".lock"):
            return _supersede(own_id)
    except LockBusy as busy:
        fault("lock", busy)
        return _supersede(own_id)


def _supersede(own_id):
    out = []
    for other in live_sessions():
        if other.get("id") == own_id or not is_dashboard(other):
            continue
        fresh, status = read_record(session_dir(other["id"]) / "session.json")
        if status != "ok" or not isinstance(fresh, dict) or not is_live(fresh):
            continue
        other = dict(fresh, id=other["id"])
        handed, busy = hand_over_claims(other, SUPERSEDED_NOTE,
                                        "handed over: a new dashboard conversation started")
        if busy:
            fault("lock", busy)
        other["closed"], other["note"], other["superseded_by"] = stamp(), SUPERSEDED_NOTE, own_id
        if save_session(other):
            log("session %s (%s) closed: %s%s" % (other["id"], other.get("label"),
                                                 SUPERSEDED_NOTE, "; handed over %s"
                                                 % ", ".join(handed) if handed else ""))
            out.append((other.get("label") or "?", handed))
    return out


def take_dashboard(record):
    """At a start with SCBOT_SESSION_KIND=dashboard: a record made before the guard knew the
    variable becomes the dashboard's and takes a DASH label, and one an earlier start closed as
    superseded is open again, since its conversation is the one in the panel now (the panel
    resumes a conversation by its id). A close of its own stays."""
    if record.get("_volatile"):
        return
    if not is_dashboard(record):
        old = record.get("label")
        mark_dashboard(record)
        assign_label(record)
        log("session %s is the dashboard's terminal session: %s is now %s"
            % (record["id"], old, record["label"]))
    if record.get("superseded_by"):
        for key in ("closed", "note", "superseded_by"):
            record.pop(key, None)


def reopen_superseded(record):
    """A record a dashboard start closed as superseded, whose own conversation has just shown it
    is running (a prompt, or a start without the variable): open again, renamed in its series if
    another live session took its label. That close was an inference, and a running conversation
    must never be refused (review T128, finding 1: a `claude` started from inside the dashboard's
    session inherits the variable; the panel's conversation can be resumed elsewhere; a second
    dashboard service has a terminal of its own). Returns the text to tell it, or None."""
    if record.get("_volatile") or not record.get("superseded_by"):
        return None
    old = record.get("label")
    for key in ("closed", "note", "superseded_by"):
        record.pop(key, None)
    record["seen_t"] = now()
    save_session(record)
    keep_label_unique(record)
    log("session %s (%s) is running after all: open again as %s"
        % (record["id"], old, record["label"]))
    return ("SCBOT guard: this conversation was closed in the guard's records as \"%s\", yet it "
            "is still running, so it is open again%s. Any queue task it held was handed back "
            "at that close: `python tools/scbot.py queue list` shows them; claim again what it "
            "still writes." % (SUPERSEDED_NOTE, " as %s (%s is held by another session)" % (
                record["label"], old) if record["label"] != old else ""))


def on_session_start(inp):
    dashboard = dashboard_env()
    superseded = []
    if dashboard and clean(inp.get("session_id")):
        # Before the record is made or loaded, so that the label the old one held is free.
        superseded = supersede_dashboards(clean(inp.get("session_id")) or "unknown")
    record = load_session(inp)
    reopened = None
    if dashboard:
        take_dashboard(record)
    else:
        reopened = reopen_superseded(record)
    if inp.get("model"):
        record["model"] = str(inp["model"])
    record["seen_t"] = now()
    record.pop("ended", None)
    if lead_transcript_of(inp):
        record["transcript"] = lead_transcript_of(inp)
    if str(inp.get("source") or "") == "resume":
        # The sub-agents of the earlier run of this session ended with its process.
        end_crew(record, "session resumed: its earlier sub-agents did not survive")
    renamed = keep_label_unique(record) if not record.get("_volatile") else None
    save_session(record)
    note_mode(record)
    if str(inp.get("source") or "") == "compact":
        # R10: the crew's records stay as they are; the compaction is recorded (R9) and the
        # session told what to read again.
        entry = note_compaction(record, "SessionStart", boundary=newest_boundary(record, inp))
        result = out_context("SessionStart", recovery_text(record, entry))
        pre = entry.get("pre")
        result["systemMessage"] = "%s compacted (the %s time in this session) at %s tokens. " \
            "State: %s" % (record["label"], ordinal(len(compactions_of(record))),
                           format(pre, ",") if isinstance(pre, int) else "?",
                           rel(state_file(record)))
        return result
    if "compactions" not in record:
        # A boundary already in the transcript (a resumed session) is not a new compaction.
        found = newest_boundary(record, inp)
        record["compactions"] = []
        if found:
            record["known_boundary"] = boundary_key(found)
        save_session(record)
    # A new session's series is known only at its first prompt (series_of): the state file's
    # notice and the one-session warning wait for it there (settle_session, T557).
    earlier = earlier_state_notice(record) \
        if settled(record) and not record.get("_volatile") else None
    others = [r for r in live_sessions() if r.get("id") != record["id"]]
    sessions = [r for r in others if not is_dashboard(r)]
    panels = [r for r in others if is_dashboard(r)]
    lines = []
    if renamed:
        lines.append(renamed_text(record, renamed))
    if reopened:
        lines.append(reopened)
    lines += [
        "SCBOT guard (installed by the user): this top-level session is %s%s." % (
            record["label"], ", the dashboard's terminal session" if is_dashboard(record) else ""),
        mode_notice(record) + " A sub-agent is capped at %d%% of its own context. At most "
        "%d sub-agents run at once, and a sub-agent cannot start sub-agents. The guard says "
        "when a line is reached; it shows no running meter." % (CREW_LIMIT, CREW_MAX),
    ]
    if sessions:
        lines.append("Other live sessions in this repo, each with its own crew: %s."
                     % "; ".join(r["label"] for r in sessions))
        if settled(record):
            lines += one_session_lines(record)
    if panels:
        lines.append("Live in this repo as well: %s." % "; ".join(
            "%s (the dashboard's terminal: answers questions, starts at most one Worker)"
            % r["label"] for r in panels))
    if not others:
        lines.append("No other live SCBOT session is registered in this repo.")
    if superseded:
        lines.append("Earlier dashboard conversations still registered as live were closed, "
                     "with the note \"%s\" (the panel had ended them): %s." % (
                         SUPERSEDED_NOTE, "; ".join(
                             "%s%s" % (label, ", which handed over %s" % ", ".join(handed)
                                       if handed else "") for label, handed in superseded)))
    tasks = queue_tasks()
    if tasks:
        count = {}
        for task in tasks:
            key = "handed over" if task["state"] == "open" and task.get("handover") \
                else task["state"]
            count[key] = count.get(key, 0) + 1
        listed = ", ".join("%d %s" % (n, k) for k, n in sorted(count.items())
                           if k not in ("done", "dropped"))
        if listed:
            lines.append("Work queue: %s. `python tools/scbot.py queue list` shows it." % listed)
    lines.append("`python tools/scbot.py status --session %s` shows this session and its crew "
                 "with each one's context use." % record["label"])
    if record.get("closed"):
        lines.append("This session closed itself on %s. Its closing note: %s." % (
            record["closed"], record.get("note") or "none recorded"))
    if earlier:
        lines.append(earlier)
    result = out_context("SessionStart", "\n".join(lines))
    if os.environ.get("SCBOT_TITLE") == "1" and not inp.get("session_title"):
        result["hookSpecificOutput"]["sessionTitle"] = record["label"]
    return result


def prompt_file_of(prompt):
    """The role prompt a lead was started with: the first thing typed is `@<file>` (the guide's
    way to start one). Anything else names none. A name somewhere inside a prompt never counts."""
    found = re.match(r"\s*@(?:\./)?(?:prompts[/\\])?"
                     r"(SCBOT(?:-ARCHITECT|-DESIGNER|-WORKER|-REVIEWER)?\.md)\b", prompt or "")
    return found.group(1) if found else ""


def lead_line(record, m):
    """Pending closing follows the meter: on at LEAD_LIMIT, off again when a reading falls
    below it (a typed /compact, a corrected window, a reopened session). Without a reading the
    guard fails open and nothing is pending. Returns (pct, pending, change).

    In compact mode nothing is ever pending (plan T529, R1): a record that carries pending
    from a closing-mode run loses it."""
    if record.get("mode") == "compact":
        if record.get("pending"):
            record.pop("pending", None)
            record.pop("pending_pct", None)
            save_session(record)
        return (m["pct"] if m and "pct" in m else None), False, None
    if not m or "pct" not in m:
        return None, False, None
    pct = m["pct"]
    pending = pct >= LEAD_LIMIT
    change = None
    if pending and not record.get("pending"):
        record["pending"], record["pending_pct"], change = stamp(), round(pct, 1), "on"
    elif not pending and record.get("pending"):
        record.pop("pending", None)
        record.pop("pending_pct", None)
        change = "off"
    if change:
        save_session(record)
    return pct, pending, change


def back_under_text(m):
    return ("SCBOT guard: this session's context is back to %s, under its %d%% line, so it is "
            "no longer pending closing." % (figure(m), LEAD_LIMIT))


def on_user_prompt(inp):
    record = load_session(inp)
    reopened = reopen_superseded(record)
    renamed = touch_session(record, inp)
    if record.get("closed"):
        return out_block(
            "%s closed itself on %s and takes no more prompts. Start a new session. Its closing "
            "note: %s. To reopen it anyway: python tools/scbot.py reopen --session %s" % (
                record["label"], record["closed"], record.get("note") or "none recorded",
                record["id"]))
    lines = [renamed_text(record, renamed)] if renamed else []
    if reopened:
        lines.append(reopened)
    compacts = note_mode(record)
    second = second_session_told(record)
    if second:
        lines.append(second)
    m = measure(record.get("transcript") or lead_transcript_of(inp),
                fallback=record.get("model") or "")
    note_measure_fault(m, missing_ok=True)          # a new session may have no file yet
    note_meter_boundary(record, m)                  # R9
    record["prompt_t"] = now()                      # the hold's newest prompt (R5)
    early = record.pop("early", None)
    save_session(record)
    if early:
        lines.append(early)
    if not record.get("prompt_checked"):
        record["prompt_checked"] = True
        typed = prompt_file_of(str(inp.get("prompt") or ""))
        if typed or not is_dashboard(record):       # the dashboard's keeps its own unless typed
            record["prompt_file"] = typed
        save_session(record)
        if not is_dashboard(record) and not record.get("_volatile"):
            lines += settle_session(record)
        want = CREW_ROLES.get(PROMPT_FILES.get(record["prompt_file"], ""), ("",))[0]
        model = (m or {}).get("model") or record.get("model") or ""
        if want and model and want not in model:
            lines.append("SCBOT guard: %s was started with %s, which is written for %s at xhigh "
                         "effort. Its model is %s. The model of a top-level session is the "
                         "user's choice in the client." % (record["label"],
                                                          record["prompt_file"], want, model))
    pct, pending, change = lead_line(record, m)
    if compacts:
        if at_ceiling(m):
            lines.append(ceiling_text(record, m))
            result = out_context("UserPromptSubmit", "\n".join(lines))
            return tell_user_once(record, result, "ceiling", ceiling_user_text(record, m))
        notice = state_notice(record, m)
        if notice:
            lines.append(notice)
    elif pending:
        lines.append(pending_text(record, m))
    elif change == "off":
        lines.append(back_under_text(m))
    elif pct is not None and pct >= LEAD_HEADS_UP and step_notice(
            record["id"], "lead-prompt", pct, "heads-up"):
        lines.append(heads_up_text(m))
    if lines:
        return out_context("UserPromptSubmit", "\n".join(lines))
    return None


def heads_up_text(m):
    return ("SCBOT guard: this session's context is at %s. At %d%% it becomes pending closing "
            "(no new work, no new sub-agents). Start nothing large that cannot finish or be "
            "handed over before then." % (figure(m), LEAD_LIMIT))


def pending_text(record, m):
    running, reserved = crew_count(record)
    text = ("SCBOT guard: this session's context is at %s, past its %d%% line. It is pending "
            "closing: it takes on no new work and starts or resumes no sub-agents. "
            % (figure(m), LEAD_LIMIT))
    if running or reserved:
        n = len(running) + len(reserved)
        text += ("%d sub-agent%s still running (%s). They finish on their own boundary; do not "
                 "stop them. " % (n, "s are" if n > 1 else " is",
                                  running_list(record, running, reserved)))
    else:
        text += "No sub-agent is running. "
    text += ("Each final report is saved under %s. What is left for this session: record each "
             "result and where its notes are, bring the repo, memory and notes to a state the "
             "next session can start from, tell the user it is pending closing or closed, then "
             "run `python tools/scbot.py close --session %s --note \"<closing note>\"`."
             % (rel(REPORTS / record["label"]), record["label"]))
    return text


def role_mismatch(tool_input):
    kind = str(tool_input.get("subagent_type") or "")
    if kind not in CREW_ROLES:
        return None
    model_id, alias = CREW_ROLES[kind]
    asked = str(tool_input.get("model") or "")
    if asked and asked != alias and asked != model_id:
        return ("The %s role runs on %s only (the user's rule). This call asks for model '%s'. "
                "Leave `model` out: the definition sets it." % (kind, model_id, asked))
    effort = str(tool_input.get("effort") or "")
    if effort and effort != "xhigh":
        return ("The %s role runs at xhigh effort only (the user's rule). This call asks for "
                "'%s'. Leave `effort` out: the definition sets it." % (kind, effort))
    return None


def fold_path(raw):
    """A tool's file path spelled as the harness reads it: forward slashes, a leading ~ for the
    home folder, and on Windows /c/... for c:/... (seen 2026-11-28: Claude Code's Read and Write
    take both spellings). Until then the guard took /c/<repo>/x to be outside the repo."""
    text = str(raw or "").replace("\\", "/")
    if text == "~" or text.startswith("~/"):
        text = os.path.expanduser("~").replace("\\", "/").rstrip("/") + text[1:]
    if os.name == "nt" and re.match(r"/[A-Za-z](/|$)", text):
        text = text[1] + ":/" + text[3:]
    return text


# What the fences (implementation_block, reviewer_block) do not fold, on purpose. Windows accepts
# spellings of a path in the repo that repo_path takes as outside it, so both fences let them
# through: an 8.3 short name (C:/PROGRA~1/...), the //?/C:/... prefix, and an admin share
# (//localhost/c$/...). The implementation fence also lets through a name Windows trims or reads
# as a stream of the same file: a trailing dot (MOZA.xml.) and an alternate data stream
# (tools/scbot.py::$DATA); the Reviewer's fence refuses those two, since they are still in the
# repo [seen 2026-12-04, review T245 and a probe of this function]. The fences are for an agent
# that means well and slips, and commands stay open to every type anyway, so these are not
# folded: do not take a fence to be a wall.
def repo_path(raw, cwd=None, strip_worktree=True):
    """A tool's file path relative to the repo root (or to its worktree), lower case with
    forward slashes; None for a path outside the repo. With strip_worktree False a path in a
    worktree keeps its .claude/worktrees/<name>/ prefix: relative to the main checkout."""
    text = fold_path(raw)
    if not text:
        return None
    if not (text.startswith("/") or re.match(r"[A-Za-z]:/", text)):
        text = (str(cwd or ROOT).replace("\\", "/").rstrip("/") + "/" + text)
    text = os.path.normpath(text).replace("\\", "/").lower()
    for root in {ROOT.as_posix().lower().rstrip("/"), ROOT_REAL.as_posix().lower().rstrip("/")}:
        if text.startswith(root + "/"):
            text = text[len(root) + 1:]
            parts = text.split("/")
            if strip_worktree and len(parts) > 3 and parts[0] == ".claude" and \
                    parts[1] == "worktrees":
                text = "/".join(parts[3:])
            return text
    return None


def written_path(tool, tool_input):
    """The file a write tool's call would change, as given; "" for any other tool."""
    if tool not in WRITE_TOOLS:
        return ""
    return tool_input.get("file_path") or tool_input.get("notebook_path") or ""


def implementation_block(kind, tool, tool_input, cwd=None):
    """The refusal when a sub-agent of a type in NO_IMPLEMENTATION would change a file of
    IMPLEMENTATION, in the repo or in a worktree; None otherwise."""
    if kind not in NO_IMPLEMENTATION:
        return None
    path = repo_path(written_path(tool, tool_input), cwd)
    if not path:
        return None
    from fnmatch import fnmatchcase
    role, output, instead = NO_IMPLEMENTATION[kind]
    for pattern in IMPLEMENTATION:
        if fnmatchcase(path, pattern.lower()):
            return ("%s is part of the implementation, and the %s role does not change it (the "
                    "user's rule: its output is %s). %s" % (path, role, output, instead))
    return None


def reviewer_block(kind, tool, tool_input, cwd=None):
    """The refusal when a sub-agent of type REVIEWER would change a file in the repo, a worktree
    under .claude/worktrees/ included; None for a path under REVIEWER_OPEN (the main checkout's
    notes folder), a path outside the repo, another type or another tool. The refusal names the
    notes folder by its absolute path: a reviewer refused in a worktree's own .claude/scbot/
    would otherwise be sent to the folder it just tried (review T245, finding F5)."""
    if kind != REVIEWER:
        return None
    path = repo_path(written_path(tool, tool_input), cwd, strip_worktree=False)
    if not path or path.startswith(REVIEWER_OPEN):
        return None
    return ("%s is in the repo, and the Reviewer role changes nothing in the repo (the user's "
            "rule: a reviewer reports what it finds and does not fix it). Put probes, test "
            "checkouts and mutated copies in your scratchpad, outside the repo, your notes "
            "under %s (the main checkout's notes folder, in the folder your brief names), and "
            "the change you want made in your report." % (path, NOTES.as_posix() + "/"))


def is_note_path(raw, cwd=None):
    """A file under .claude/scbot/ in the repo, or in a Claude memory folder."""
    path = repo_path(raw, cwd)
    if path is not None and path.startswith(".claude/scbot/"):
        return True
    text = str(raw or "").replace("\\", "/").lower()
    return bool(re.search(r"/\.claude/projects/[^/]+/memory/", text))


WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")


def abs_path(raw, cwd=None):
    """A tool's file path, absolute, with forward slashes, its case kept: for opening it."""
    text = fold_path(raw)
    if not text:
        return ""
    if not (text.startswith("/") or re.match(r"[A-Za-z]:/", text)):
        text = str(cwd or ROOT).replace("\\", "/").rstrip("/") + "/" + text
    return os.path.normpath(text).replace("\\", "/")


def norm_path(raw, cwd=None):
    """A tool's file path, absolute, forward slashes, lower case: for comparing two paths."""
    return abs_path(raw, cwd).lower()


def file_state(path):
    """What a file holds now, to tell whether a write landed on it: 'absent', or its size,
    modification time and a hash of its first 4 MB ('?' when it cannot be looked at, 'other'
    for what is not a regular file: a folder or a device, which is never opened, because
    reading a console device such as //./CON waits for input and would hang the hook)."""
    import hashlib
    import stat
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return "absent"
    except (OSError, ValueError):            # ValueError: a path with a NUL in it
        return "?"
    if not stat.S_ISREG(info.st_mode):
        return "other"
    digest = ""
    try:
        with open(path, "rb") as f:
            digest = hashlib.sha1(f.read(4 << 20)).hexdigest()
    except (OSError, ValueError):
        pass
    return "%d:%d:%s" % (info.st_size, info.st_mtime_ns, digest)


# A path holding one of these could forge a line of a .wrote record (control characters, which
# take in tab, line feed, carriage return and form feed, and the Unicode line separators).
SEPARATORS = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
WROTE_LINE = re.compile(r"([^\t]+)(?:\t(absent|\?|other|\d+:\d+:[0-9a-f]{0,40}))?")


def wrote_records(path):
    """(path, state) for each well-formed line of a .wrote record; state is None for a line
    written before states were kept. The record is split on line feeds only, as it is written
    (splitlines also splits at form feeds and Unicode line breaks, which a path could hold),
    and a line that is not a path, or a path, a tab and a state, is passed over. Raises
    OSError."""
    text = Path(path).read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")
    for line in text.split("\n"):
        match = WROTE_LINE.fullmatch(line)
        if match:
            yield match.group(1), match.group(2)


def note_written(record, bare, raw, cwd=None):
    """Remember a file a sub-agent is about to write or edit, with what it holds before the
    call, so that it may still read it at its cap once the write has landed (is_own_path).
    The hook runs before the tool, so this cannot know yet whether the call will succeed. A
    path with a control character or a line separator in it is not recorded."""
    path = norm_path(raw, cwd)
    if not path or SEPARATORS.search(path):
        return
    wrote = crew_dir(record["id"]) / ("%s.wrote" % bare)
    try:
        if any(name == path for name, _ in wrote_records(wrote)):
            return                          # the first state is the one to compare with
    except OSError:
        pass
    try:
        wrote.parent.mkdir(parents=True, exist_ok=True)
        with open(wrote, "a", encoding="utf-8") as f:
            f.write("%s\t%s\n" % (path, file_state(abs_path(raw, cwd))))
    except OSError as error:
        fault("state", "%s: %s" % (rel(wrote), error))


def is_own_path(record, bare, raw, cwd=None):
    """A sub-agent's own notes folder, its report files, or a file it wrote in this run: one
    it made a write call on and that has changed since that call began. A write call that
    failed (an Edit whose old text was not found, a Write on a file not read first) leaves the
    file as it was, so it opens nothing. A line from before the state was recorded (no tab)
    still counts, for a sub-agent running across a reinstall."""
    inside = repo_path(raw, cwd)
    if inside is not None:
        if inside.startswith(".claude/scbot/notes/agent-%s/" % bare.lower()):
            return True
        report = rel(report_path(record, bare)).lower()
        if inside in (report, report[:-3] + ".full.md"):
            return True
    path = norm_path(raw, cwd)
    if not path:
        return False
    try:
        records = list(wrote_records(crew_dir(record["id"]) / ("%s.wrote" % bare)))
    except OSError:
        return False
    for name, before in records:
        if name == path:
            return before is None or file_state(abs_path(raw, cwd)) != before
    return False


def open_in(state, tool, tool_input, cwd=None, own=None):
    """Whether OPEN_AT leaves this call open in that state. `own` tells a sub-agent's own
    files (see is_own_path)."""
    scope = OPEN_AT[state].get(tool)
    raw = tool_input.get("file_path") or tool_input.get("notebook_path")
    if scope == "any":
        return True
    if scope == "notes":
        return is_note_path(raw, cwd)
    if scope == "own":
        return bool(own and own(raw, cwd))
    return False


def on_pre_tool(inp):
    record = load_session(inp)
    agent_id = bare_id(inp.get("agent_id"))
    renamed = touch_session(record, inp) if not agent_id else None
    tool = str(inp.get("tool_name") or "")
    tool_input = inp.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    if agent_id:
        return crew_pre_tool(inp, record, agent_id, tool, tool_input)
    result = lead_pre_tool(inp, record, tool, tool_input)
    if renamed:
        text = renamed_text(record, renamed)
        if result and "permissionDecisionReason" in result.get("hookSpecificOutput", {}):
            result["hookSpecificOutput"]["permissionDecisionReason"] += " " + text
        elif result:
            spec = result["hookSpecificOutput"]
            spec["additionalContext"] = text + "\n" + spec.get("additionalContext", "")
        else:
            result = out_context("PreToolUse", text)
    return result


def crew_pre_tool(inp, record, bare, tool, tool_input):
    """A tool call inside a sub-agent."""
    if tool in AGENT_TOOLS:
        return out_deny("Sub-agents cannot start sub-agents in this setup (the user's rule). "
                        "Do the work yourself. If the task should be split, say so in your "
                        "report and your lead will split it.")
    if tool == "SendMessage" and finished_member(record, tool_input.get("to")):
        return out_deny("A message to a finished sub-agent starts it running again, and a "
                        "sub-agent does not start sub-agents (the user's rule). Ask your lead.")
    kind = str(inp.get("agent_type") or "")
    blocked = implementation_block(kind, tool, tool_input, inp.get("cwd")) or \
        reviewer_block(kind, tool, tool_input, inp.get("cwd"))
    if blocked:
        return out_deny(blocked)
    seen = crew_dir(record["id"]) / ("%s.seen" % bare)
    if now() - mtime(seen) > 60:
        set_marker(seen, now())
    if tool in WRITE_TOOLS:
        note_written(record, bare, tool_input.get("file_path") or tool_input.get(
            "notebook_path"), inp.get("cwd"))
    if tool == "SubagentHandback":
        return handback(record, inp, bare, str(tool_input.get("message") or ""))
    path = None
    own = str(inp.get("transcript_path") or "")
    candidates = []
    if own:
        candidates.append(agent_transcript(own, bare))
    if record.get("transcript"):
        candidates.append(agent_transcript(record["transcript"], bare))
    meta_path = member_meta(record["id"], bare).get("transcript") if not any(
        c.exists() for c in candidates) else None
    if meta_path:
        candidates.insert(0, Path(meta_path))
    for candidate in candidates:
        if candidate.exists():
            path = candidate
            break
    if path is None:
        fault("missing", "no transcript for sub-agent %s (looked for %s)" % (
            bare, ", ".join(rel(c) for c in candidates) or "nothing named"))
        return None
    m = held_to_grace(measure_path(path, main_only=False),
                      crew_dir(record["id"]) / ("%s.noreply" % bare), path)
    note_measure_fault(m)
    if not m or "pct" not in m:
        return None
    pct = m["pct"]
    hint = handoff_hint(bare, member_meta(record["id"], bare), kind)       # R14
    if pct >= CREW_LIMIT:
        text = ("SCBOT guard: your context is at %s, at the %d%% cap for a sub-agent (the "
                "user's rule). Reading and searching are closed. Bring your work to a clean "
                "boundary, write your handoff note (what is done, what is left, where "
                "everything is, what you would do next) in your notes folder, then hand "
                "back your report. Still open: %s. %s" % (figure(m), CREW_LIMIT, open_list(
                    "crew-cap"), hint))
        if not open_in("crew-cap", tool, tool_input, inp.get("cwd"),
                       own=lambda raw, cwd: is_own_path(record, bare, raw, cwd)):
            return out_deny(text)
        if step_notice(record["id"], bare, pct, "limit"):
            return out_context("PreToolUse", text)
        return None
    if pct >= CREW_WRAP and step_notice(record["id"], bare, pct, "wrap"):
        return out_context("PreToolUse", (
            "SCBOT guard: your context is at %s. Your cap is %d%%. Finish the step in hand "
            "and bring the work to a clean boundary now, then write your handoff note and "
            "report. Open nothing large. %s" % (figure(m), CREW_LIMIT, hint)))
    if CREW_HEADS_UP <= pct < CREW_WRAP and step_notice(record["id"], bare, pct, "heads-up"):
        return out_context("PreToolUse", (
            "SCBOT guard: your context is at %s. Your cap is %d%%: at %d%% you are asked to "
            "wrap up, and at the cap reading and searching close. Plan to finish or to hand "
            "over before then, and keep detail in files. %s" % (figure(m), CREW_LIMIT, CREW_WRAP,
                                                                 hint)))
    return None


def open_list(state):
    names = sorted(k for k, v in OPEN_AT[state].items() if v == "any")
    notes = sorted(k for k, v in OPEN_AT[state].items() if v == "notes")
    own = sorted(k for k, v in OPEN_AT[state].items() if v == "own")
    text = ", ".join(names)
    if notes:
        text += ", and %s for files under .claude/scbot/ and memory files" % ", ".join(notes)
    if own:
        text += (", and %s for your own notes folder, your report files and the files you "
                 "wrote yourself" % ", ".join(own))
    return text


def lead_pre_tool(inp, record, tool, tool_input):
    """A tool call of the top-level session."""
    transcript = record.get("transcript") or lead_transcript_of(inp)
    m = measure(transcript, fallback=record.get("model") or "")
    if m is None and not transcript:
        m = {"fault": "missing", "detail": "no transcript_path in the hook input"}
    m = held_to_grace(m, session_dir(record["id"]) / "lead.noreply",
                      Path(os.path.expanduser(str(transcript))) if transcript else None)
    note_measure_fault(m)
    note_meter_boundary(record, m)                          # R9
    need, done = gate_step(record, tool, tool_input, inp.get("cwd"))
    if need and (tool in AGENT_TOOLS or tool == "SendMessage" and finished_member(
            record, tool_input.get("to"))):
        return out_deny(gate_text(need))                    # R11, in both modes
    early = record.pop("early", None)
    if early:
        save_session(record)
    if note_mode(record):
        result = compact_pre_tool(inp, record, tool, tool_input, m)
    else:
        result = closing_pre_tool(inp, record, tool, tool_input, m)
    if done:
        result = with_context(result, "PreToolUse", "SCBOT guard: re-read done: crew starts are "
                              "open.")
    return with_context(result, "PreToolUse", early)


def closing_pre_tool(inp, record, tool, tool_input, m):
    """A tool call of a lead that cannot compact: the closing rule of 2026-12-06 (R2)."""
    pct, pending, change = lead_line(record, m)

    if tool in AGENT_TOOLS:
        if pending:
            return out_deny(pending_text(record, m))
        refused = start_refusal(inp, record, tool, tool_input, pct)
        if refused:
            return refused
        return out_context("PreToolUse", back_under_text(m)) if change == "off" else None
    if tool == "SendMessage":
        bare = finished_member(record, tool_input.get("to"))
        if bare and pending:
            return out_deny("This session is pending closing. A message to a finished "
                            "sub-agent starts it running again, which is new work. Record where "
                            "its notes are instead: the next session can resume it.")
        refused = resume_refusal(record, bare)
        if refused:
            return refused
        if change != "off":
            return None
    if pct is None:
        return None
    if pct >= LEAD_LOW and not open_in("lead-reserve", tool, tool_input, inp.get("cwd")):
        return out_deny(
            "SCBOT guard: this session's context is at %s and its reserve is nearly used. Open "
            "no more files or reports beyond its own notes, memory and the saved reports. "
            "Still open: %s. Write one line per sub-agent in the closing note (what it was "
            "doing and that its report is under %s), tell the user, and run "
            "`python tools/scbot.py close --session %s --note \"<closing note>\"`."
            % (figure(m), open_list("lead-reserve"), rel(REPORTS / record["label"]),
               record["label"]))
    if pending and step_notice(record["id"], "lead", pct, "pending"):
        return out_context("PreToolUse", pending_text(record, m))
    if change == "off":
        return out_context("PreToolUse", back_under_text(m))
    if LEAD_HEADS_UP <= pct < LEAD_LIMIT and step_notice(record["id"], "lead", pct, "heads-up"):
        return out_context("PreToolUse", heads_up_text(m))
    return None


def start_refusal(inp, record, tool, tool_input, pct):
    """The refusal of a crew start (Agent, Task, Workflow) for anything but the lead's line: a
    fork past FORK_MAX, a crew role asked for another model or effort, a full crew. None when
    the start may go ahead, with a slot held for it."""
    if tool != "Workflow" and str(tool_input.get("subagent_type") or "") == "fork" \
            and pct is not None and pct >= FORK_MAX:
        return out_deny(
            "A fork starts with this whole conversation, so it would begin at about %.0f%% "
            "of its context against a cap of %d%%. Start a crew member (%s) with a written "
            "brief instead." % (pct, CREW_LIMIT, ", ".join(CREW_ROLES)))
    wrong = role_mismatch(tool_input) if tool != "Workflow" else None
    if wrong:
        return out_deny(wrong)
    token = str(inp.get("tool_use_id") or "")
    allowed, running, reserved = reserve(record, token)
    if not allowed:
        return out_deny(
            "SCBOT guard: %d sub-agents are running, the most one session runs at once (the "
            "user's rule): %s. Start the next one when one of them has finished. %s"
            % (len(running) + len(reserved), running_list(record, running, reserved),
               clear_hint(record)))
    if tool != "Workflow":
        keep_ask(record, token, tool_input)                # R13
    return None


def resume_refusal(record, bare):
    """The refusal of a message that would start finished member `bare` again with the crew
    full; None (with a slot held) when it may go ahead, or when `bare` is None."""
    if not bare:
        return None
    allowed, running, reserved = reserve(record, "resume-%s" % bare, target=bare)
    if not allowed:
        return out_deny(
            "A message to a finished sub-agent starts it running again, and %d are "
            "already running (%s). Send it when one has finished. %s"
            % (len(running) + len(reserved), running_list(record, running, reserved),
               clear_hint(record)))
    return None


def compact_pre_tool(inp, record, tool, tool_input, m):
    """A tool call of a lead that compacts (plan T529). Nothing is refused for its level below
    the ceiling (R1): the state notice at LEAD_STATE and LEAD_STATE_AGAIN (R3); at LEAD_CEILING
    what lead-reserve leaves open, and the user told to type /compact (R6)."""
    pct, _, _ = lead_line(record, m)
    resumes = tool == "SendMessage" and finished_member(record, tool_input.get("to"))
    if at_ceiling(m) and (resumes or not open_in("lead-reserve", tool, tool_input,
                                                  inp.get("cwd"))):
        return tell_user_once(record, out_deny(ceiling_text(record, m)), "ceiling",
                              ceiling_user_text(record, m))
    if at_ceiling(m):
        if not step_notice(record["id"], "lead", pct, "ceiling"):
            return None
        return tell_user_once(record, out_context("PreToolUse", ceiling_text(record, m)),
                              "ceiling", ceiling_user_text(record, m))
    held = hold_refusal(inp, record, tool, tool_input, m)          # R5
    if held:
        return held
    if tool in AGENT_TOOLS:
        refused = start_refusal(inp, record, tool, tool_input, pct)
        if refused:
            return refused
    elif tool == "SendMessage":
        refused = resume_refusal(record, finished_member(record, tool_input.get("to")))
        if refused:
            return refused
    notice = state_notice(record, m)
    return out_context("PreToolUse", notice) if notice else None


def handback(record, inp, bare, message):
    """Save a sub-agent's final report. A crew role's report is held to a length the lead's
    reserve can take, and sent back at most twice in one run, so a refusal can never loop."""
    path = report_path(record, bare)
    crew_role = str(inp.get("agent_type") or "") in CREW_ROLES
    if crew_role and len(message) > REPORT_MAX:
        full = path.with_name(path.stem + ".full.md")
        write_text(full, message)
        run = mtime(crew_dir(record["id"]) / ("%s.start" % bare))
        meta = member_meta(record["id"], bare)
        count = meta.get("sent_back") or [0, 0]
        sent = count[1] if count[0] == run else 0
        if sent < 2:
            update_meta(record["id"], bare, lambda m: m.update(sent_back=[run, sent + 1]))
            return out_deny(
                "Your report is %s characters, and a final report is held to %s so that a lead "
                "waiting on %d sub-agents can take them all in. Nothing is lost: the full text "
                "is saved at %s. Hand back a summary under the limit that names that file and "
                "your notes folder." % (format(len(message), ","), format(REPORT_MAX, ","),
                                        CREW_MAX, rel(full)))
    write_text(path, message)

    def change(meta):
        meta["report"] = rel(path)
        meta["handback_t"] = now()
    meta = update_meta(record["id"], bare, change) or {}
    note_crew_event(record["id"])                    # the hold's newest crew event (R5)
    if crew_role:
        back = handoff_back(record, bare, meta, mtime(crew_dir(record["id"]) / (
            "%s.start" % bare)))                     # R14
        if back:
            return out_deny(back)
    return None


def on_post_tool(inp):
    """After an Agent call of the lead: the slot held for it is no longer needed (the agent
    started, or never will), and the new sub-agent's description is kept. The call's agentId
    is never used to make a running member: only SubagentStart does that."""
    if inp.get("tool_name") not in ("Agent", "Task") or inp.get("agent_id"):
        return None
    record = load_session(inp, create=False)
    if not record:
        return None
    token = clean(inp.get("tool_use_id"))
    for kind in ("res", "ask") if token else ():
        try:
            os.unlink(crew_dir(record["id"]) / ("%s.%s" % (token, kind)))
        except OSError:
            pass
    response = inp.get("tool_response")
    if not isinstance(response, dict) or not response.get("agentId"):
        return None
    tool_input = inp.get("tool_input") if isinstance(inp.get("tool_input"), dict) else {}
    bare = bare_id(response["agentId"])

    def change(meta):
        desc = tool_input.get("description") or response.get("description")
        if desc:
            meta["desc"] = str(desc)
        if tool_input.get("name"):
            meta["name"] = str(tool_input["name"])
        if response.get("resolvedModel"):
            meta["model"] = str(response["resolvedModel"])
    update_meta(record["id"], bare, change)
    return None


def on_subagent_start(inp):
    bare = bare_id(inp.get("agent_id"))
    if not bare:
        return None
    record = load_session(inp)
    kind = str(inp.get("agent_type") or "")
    t = now()
    record_start(record, bare, t)
    note_crew_event(record["id"])                    # the hold's newest crew event (R5)
    name, desc = bind_ask(record, kind, inp)         # R13

    def change(meta):
        meta["runs"] = int(meta.get("runs", 0) or 0) + 1
        meta["type"] = kind or meta.get("type") or ""
        meta.setdefault("started", stamp(t))
        if inp.get("agent_transcript_path"):
            meta["transcript"] = str(inp["agent_transcript_path"])
        if name and not meta.get("name"):
            meta["name"] = name
        if desc and not meta.get("desc"):
            meta["desc"] = desc
    meta = update_meta(record["id"], bare, change) or {}
    text = (
        "SCBOT guard (installed by the user): you are a sub-agent, a crew member of session %s "
        "in the repo at %s. Your agent id is %s. What holds for every sub-agent here: you "
        "cannot start sub-agents. You have no AskUserQuestion tool, so a question for the user "
        "goes to your lead, who asks: send it with SendMessage to \"main\" and carry on with "
        "what does not depend on the answer, or put it at the top of your report if nothing "
        "else is left. Your context cap is %d%% of your window: the guard tells you at %d%% and "
        "%d%%, and at the cap reading and searching close while writing your handoff and "
        "reporting stay open." % (record["label"], ROOT.as_posix(), bare, CREW_LIMIT,
                                  CREW_HEADS_UP, CREW_WRAP))
    if kind in CREW_ROLES:
        text += (" A final report over %s characters is sent back with a request for a summary, "
                 "so keep detail in files and report their paths." % format(REPORT_MAX, ","))
    text += (" Unless your brief names a notes folder, use %s. Your final report is also saved "
             "at %s." % (rel(NOTES / ("agent-%s" % bare)) + "/", rel(report_path(record, bare))))
    if kind in CREW_ROLES:
        text += (" Keep HANDOFF.md current from your first step, under an `Agent:` line and a "
                 "`State:` line, with the headings %s; a final report is sent back once when "
                 "none newer than your start is found. Leave a status line in the queue at each "
                 "step. %s" % ("; ".join(HANDOFF_HEADINGS), handoff_hint(bare, meta, kind)))
    return out_context("SubagentStart", text)


def on_subagent_stop(inp):
    bare = bare_id(inp.get("agent_id"))
    if not bare:
        return None
    record = load_session(inp, create=False)
    if not record:
        return None
    folder = crew_dir(record["id"])
    start = mtime(folder / ("%s.start" % bare))
    meta = member_meta(record["id"], bare)
    if not start and not meta:                 # one of Claude Code's own helper agents
        return None
    final = str(inp.get("last_assistant_message") or "")
    handed = float(meta.get("handback_t") or 0) >= start > 0
    saved = None
    if not handed and final:
        target = report_path(record, bare)
        sent = (meta.get("sent_back") or [0, 0])
        sent = sent[1] if sent[0] == start else 0
        if str(inp.get("agent_type") or meta.get("type") or "") in CREW_ROLES and \
                len(final) > REPORT_MAX and not inp.get("stop_hook_active") and sent < 2:
            full = target.with_name(target.stem + ".full.md")
            write_text(full, final)
            update_meta(record["id"], bare, lambda m: m.update(sent_back=[start, sent + 1]))
            return out_block(
                "Your final message is %s characters, and a final report is held to %s. The "
                "full text is saved at %s. End with a summary under the limit that names that "
                "file and your notes folder." % (format(len(final), ","),
                                                 format(REPORT_MAX, ","), rel(full)))
        if write_text(target, final):
            saved = rel(target)
        if str(inp.get("agent_type") or meta.get("type") or "") in CREW_ROLES and \
                not inp.get("stop_hook_active"):
            back = handoff_back(record, bare, meta, start)          # R14, with no hand-back tool
            if back:
                if saved:
                    update_meta(record["id"], bare, lambda m: m.update(report=saved))
                return out_block(back)
    set_marker(folder / ("%s.stop" % bare), now(), "stopped")
    note_crew_event(record["id"])                    # the hold's newest crew event (R5)

    def change(m):
        if saved:
            m["report"] = saved
        m["stopped"] = stamp()
        if inp.get("agent_transcript_path"):
            m["transcript"] = str(inp["agent_transcript_path"])
    update_meta(record["id"], bare, change)
    return None


def on_session_end(inp):
    record = load_session(inp, create=False)
    if record:
        record["ended"] = stamp()
        save_session(record)
        end_crew(record, "session ended")
    return None


HOOKS = {"SessionStart": on_session_start, "UserPromptSubmit": on_user_prompt,
         "PreToolUse": on_pre_tool, "PostToolUse": on_post_tool,
         "SubagentStart": on_subagent_start, "SubagentStop": on_subagent_stop,
         "PreCompact": on_pre_compact, "PostCompact": on_post_compact,
         "SessionEnd": on_session_end}


def run_hook(inp):
    """One hook call: the handler's decision plus any faults, said. Never raises."""
    global CALL
    event = str(inp.get("hook_event_name") or "")
    CALL = Call(clean(inp.get("session_id")), event, bare_id(inp.get("agent_id")) or "lead")
    result = None
    try:
        load_limits()
        handler = HOOKS.get(event)
        result = handler(inp) if handler else None
    except Exception as error:          # fail open: a guard fault must not stop the work
        import traceback
        where = traceback.extract_tb(error.__traceback__)[-1]
        fault("error", "%s: %s, at line %d" % (error.__class__.__name__, error, where.lineno))
        result = None
    try:
        if event == "PreCompact" and not (result or {}).get("decision"):
            # An allowed PreCompact's stdout is the summary's instructions (plan T529, F7):
            # its faults go to the log only.
            for cause, detail in CALL.faults.items():
                log("fault %s in session %s (PreCompact, not said): %s" % (
                    cause, CALL.session_id, detail))
            return result
        return add_faults(event, result)
    except Exception as error:
        log("could not say a fault: %r" % (error,))
        return result
    finally:
        CALL = None


def cmd_hook(_args):
    if os.environ.get("SCBOT_GUARD", "").lower() == "off":
        return 0
    try:
        raw = sys.stdin.buffer.read()
        try:
            inp = json.loads(raw.decode("utf-8", "replace") or "{}")
        except ValueError:
            inp = None
        if isinstance(inp, dict):
            result = run_hook(inp)
        else:
            log("hook input is not a JSON object: %r" % raw[:80])
            result = None if warned_recently("", "input") else {
                "systemMessage": "SCBOT guard: " + FAULT_TEXT["input"].format(
                    detail="not a JSON object") + "."}
        if result and "_plain" in result:          # an allowed PreCompact: plain text
            sys.stdout.buffer.write(str(result["_plain"]).encode("utf-8"))
            sys.stdout.flush()
        elif result:
            sys.stdout.buffer.write(json.dumps(result).encode("ascii"))
            sys.stdout.flush()
    except Exception as error:          # fail open
        log("hook error: %r" % (error,))
    return 0


# --------------------------------------------------------------------------------------------
# status, crew, meter, close, reopen

def option(args, name, default=None):
    if name in args:
        index = args.index(name)
        if index + 1 < len(args):
            return args[index + 1]
    return default


def resolve_session(name):
    """(record, error). A label is looked up among live sessions only, so a closed or stale
    session that once had it cannot be hit; any session is found by its id."""
    if not name:
        return None, "needs --session <label or session id>"
    records = all_sessions()
    by_id = [r for r in records if r.get("id") == name]
    if by_id:
        return by_id[0], None
    live = [r for r in records if r.get("label") == name and is_live(r)]
    if len(live) == 1:
        return live[0], None
    if len(live) > 1:
        return None, ("%s is held by %d live sessions (%s). Name one by its session id."
                      % (name, len(live), ", ".join(r["id"] for r in live)))
    old = [r for r in records if r.get("label") == name]
    if old:
        return None, ("no live session is %s now. Sessions that had that label: %s. Name one "
                      "by its session id." % (name, ", ".join(
                          "%s (%s)" % (r["id"], session_state(r)) for r in old)))
    return None, "no session %s is registered" % name


def session_state(record):
    if record.get("closed"):
        return "closed"
    if record.get("ended"):
        return "ended"
    if not is_live(record):
        return "stale"
    return "pending closing" if record.get("pending") else "live"


def member_rows(record):
    marks, reserved = crew_marks(record["id"])
    rows = []
    for bare in sorted(marks, key=lambda b: marks[b].get("start", 0)):
        if not marks[bare].get("start"):
            continue
        meta = member_meta(record["id"], bare)
        state = member_state(record, bare, marks[bare], meta)
        stop_text = ""
        if state == "done":
            try:
                stop_text = (crew_dir(record["id"]) / ("%s.stop" % bare)).read_text(
                    encoding="utf-8").strip()
            except OSError:
                pass
        last = max(marks[bare].get("start", 0), marks[bare].get("seen", 0),
                   mtime(member_transcript(record, bare, meta)) if member_transcript(
                       record, bare, meta) else 0)
        rows.append({"id": bare, "meta": meta, "state": state, "last": last, "why": stop_text})
    return rows, reserved


def cmd_status(args):
    label = option(args, "--session")
    records = sorted(all_sessions(), key=lambda r: r.get("seen_t", 0), reverse=True)
    if label:
        record, error = resolve_session(label)
        if not record:
            print(error)
            return 1
        records = [record]
    elif "--all" not in args:
        records = [r for r in records if session_state(r) in ("live", "pending closing")]
    if not records:
        print("no live SCBOT session is registered (use --all for ended ones)")
        return 0
    for record in records:
        m = measure(record.get("transcript"), fallback=record.get("model") or "")
        running, reserved = crew_count(record)
        print("%s  %s  %s  %s  context %s  running %d of %d  started %s%s" % (
            record["label"], record.get("id"), session_state(record), mode_text(record),
            shown(m), len(running) + len(reserved), CREW_MAX, record.get("started", "?"),
            "  prompt %s" % record["prompt_file"] if record.get("prompt_file") else ""))
        if label:
            for text in lead_lines(record):
                print("  " + text)
            print_crew(record)
            if record.get("note"):
                print("  closing note: %s" % record["note"])
    return 0


COMPACTION_SIGNALS = ("PreCompact", "PostCompact", "SessionStart")


def lead_lines(record):
    """What `status --session` says of a lead beyond its first line (R17): its compactions,
    what the re-read after one still needs, and its state file's age."""
    lines = []
    found = compactions_of(record)
    lines.append("compactions %d" % len(found))
    for number, c in enumerate(found, 1):
        seen = [str(s) for s in c.get("seen") or []]
        missing = [s for s in COMPACTION_SIGNALS if s not in seen]

        def count(key):
            return format(c[key], ",") if isinstance(c.get(key), int) else "?"
        lines.append("  %d. %s  trigger %s  tokens %s before, %s after  seen %s%s" % (
            number, stamp(c["t"]) if isinstance(c.get("t"), (int, float)) else c.get("t", "?"),
            c.get("trigger") or "?", count("pre"), count("post"), ", ".join(seen) or "none",
            "  missing: %s" % ", ".join(missing) if missing else ""))
    recover = record.get("recover")
    if recover:
        need = recover.get("need") if isinstance(recover, dict) else None
        lines.append("recover: still to read %s" % (", ".join(str(n) for n in need)
                                                     if need else "(not worked out yet)"))
    path = state_file(record)
    written = mtime(path)
    if written:
        age = max(0, now() - written)
        lines.append("state file: %s, written %s ago" % (rel(path), age_text(age)))
    else:
        lines.append("state file: none (%s)" % rel(path))
    return lines


def age_text(seconds):
    if seconds < 90:
        return "%d s" % seconds
    if seconds < 5400:
        return "%d min" % round(seconds / 60)
    return "%.1f h" % (seconds / 3600)


def print_crew(record):
    rows, reserved = member_rows(record)
    for row in rows:
        meta = row["meta"]
        mm = measure_path(Path(member_transcript(record, row["id"], meta)), False) \
            if member_transcript(record, row["id"], meta) else None
        print("  %-12s %-16s %-8s last active %s  context %s  %s" % (
            row["id"][:12], meta.get("type") or "agent", row["state"],
            stamp(row["last"]) if row["last"] else "?", shown(mm),
            meta.get("report") or meta.get("desc") or row["why"] or ""))
        handoff, task = handoff_path(row["id"], meta), member_task(meta)
        brief = QUEUE / ("%s.brief.md" % task) if task else None
        print("  %12s task %s%s  handoff %s%s" % (
            "", task or "-", "  brief %s" % rel(brief) if brief and brief.exists() else "",
            rel(handoff),
            ": " + handoff_state(handoff) if handoff_state(handoff) else " (none yet)"))
    if reserved:
        print("  %d start(s) let through and not seen yet (each holds a slot for at most %d s)"
              % (len(reserved), RESERVE_TTL))
    if not rows and not reserved:
        print("  no sub-agents")


def cmd_crew(args):
    """crew --session L: the members and what each counts as. crew clear --session L ID|--all:
    mark a member that has really ended as stopped, for one whose stop was never seen."""
    record, error = resolve_session(option(args, "--session"))
    if not record:
        print("crew %s" % error)
        return 1
    if args and args[0] == "clear":
        rest = [a for a in args[1:] if not a.startswith("--") and a != option(args, "--session")]
        rows, reserved = member_rows(record)
        if "--all" in args:
            targets = [r["id"] for r in rows if r["state"] in ("running", "silent")]
            for _, path, _ in reserved:
                try:
                    os.unlink(path)
                except OSError:
                    pass
        elif rest:
            want = bare_id(rest[0])
            targets = [r["id"] for r in rows if r["id"] == want or r["id"].startswith(want)
                       or r["meta"].get("name") == rest[0]]
            if len(targets) != 1:
                print("crew clear: %s matches %d members of %s. `crew --session %s` lists them."
                      % (rest[0], len(targets), record["label"], record["label"]))
                return 1
        else:
            print("crew clear needs a member id (or --all)")
            return 1
        last = {r["id"]: r["last"] for r in rows}
        recent = [b for b in targets if now() - last.get(b, 0) < RECENT]
        if recent and "--force" not in args:
            print("Nothing was cleared. %s %s active in the last %d minutes, so %s probably still "
                  "running. Wait, or pass --force (a cleared sub-agent that makes another tool "
                  "call counts again)." % (", ".join(crew_line(record, b) for b in recent),
                                           "was" if len(recent) == 1 else "were", RECENT // 60,
                                           "it is" if len(recent) == 1 else "they are"))
            return 1
        for bare in targets:
            set_marker(crew_dir(record["id"]) / ("%s.stop" % bare), now(), "cleared by hand")
            print("cleared: %s" % crew_line(record, bare))
        return 0
    running, reserved = crew_count(record)
    print("%s: %d of %d running, %s" % (record["label"], len(running) + len(reserved), CREW_MAX,
                                        mode_text(record)))
    print_crew(record)
    return 0


def claude_dir(home=None):
    if home:
        return Path(home) / ".claude"
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        return Path(os.environ["CLAUDE_CONFIG_DIR"])
    return Path.home() / ".claude"


def project_folder(root, home=None):
    """Claude Code's transcript folder for a project: its path with every character that is
    not a letter or a digit turned into '-'. Matched without regard to case."""
    projects = claude_dir(home) / "projects"
    want = re.sub(r"[^A-Za-z0-9]", "-", str(Path(root)))
    if (projects / want).is_dir():
        return projects / want
    try:
        for entry in os.scandir(projects):
            if entry.is_dir() and entry.name.lower() == want.lower():
                return Path(entry.path)
    except OSError:
        pass
    return projects / want


def recent_transcripts(folder, hours):
    out = []
    try:
        for entry in os.scandir(folder):
            if entry.name.endswith(".jsonl") and now() - entry.stat().st_mtime < hours * 3600:
                out.append((entry.stat().st_mtime, Path(entry.path)))
    except OSError:
        pass
    return [p for _, p in sorted(out, reverse=True)]


def cmd_meter(args):
    """The context of the current session and of each of its sub-agents, in percent."""
    root = Path(option(args, "--root") or ROOT)
    folder = project_folder(root, option(args, "--home"))
    path = option(args, "--transcript")
    name = option(args, "--session")
    record = None
    if name:
        record, error = resolve_session(name)
        if record and record.get("transcript"):
            path = record["transcript"]
        elif (folder / ("%s.jsonl" % clean(name))).exists():
            path = str(folder / ("%s.jsonl" % clean(name)))
        else:
            print("meter: %s" % (error or "no transcript known for %s" % name))
            return 1
    if not path:
        for var in ("CLAUDE_SESSION_ID", "CLAUDE_CODE_SESSION_ID"):
            sid = clean(os.environ.get(var))
            if sid and (folder / ("%s.jsonl" % sid)).exists():
                path = str(folder / ("%s.jsonl" % sid))
                break
    if not path:
        newest = recent_transcripts(folder, 24 * 365)
        if not newest:
            print("meter: no transcript in %s" % folder)
            return 1
        path = str(newest[0])          # the session running this command wrote last
    path = Path(path)
    if record is None:
        record = read_json(session_dir(path.stem) / "session.json")
    label = record.get("label") if isinstance(record, dict) else None
    fallback = (record.get("model") or "") if label else ""
    print("session %s%s: %s%s" % (path.stem, " (%s)" % label if label else "",
                                  shown(measure_path(path, True, fallback)),
                                  "  " + mode_text(record) if label else ""))
    sub = path.with_suffix("") / "subagents"
    window = 24 * 365 if "--all" in args else 24
    for agent in recent_transcripts(sub, window):
        bare = bare_id(agent.stem)
        kind = state = ""
        if isinstance(record, dict) and record.get("id"):
            meta = member_meta(record["id"], bare)
            kind = meta.get("type") or ""
            marks, _ = crew_marks(record["id"])
            if bare in marks:
                state = member_state(record, bare, marks[bare], meta)
        print("  sub-agent %-12s %-16s %-8s %s" % (bare[:12], kind or "-", state or "-",
                                                   shown(measure_path(agent, False))))
    return 0


def cmd_close(args):
    record, error = resolve_session(option(args, "--session"))
    if not record:
        print("close %s" % error)
        return 1
    running, reserved = crew_count(record)
    if (running or reserved) and "--force" not in args:
        print("%s still has %d sub-agent(s) running: %s" % (
            record["label"], len(running) + len(reserved),
            running_list(record, running, reserved)))
        print("Wait for them: each finishes on its own, and its report is saved under %s. %s"
              % (rel(REPORTS / record["label"]), clear_hint(record)))
        return 1
    note = option(args, "--note") or ""
    kept = keep_in_history(state_file(record), "close")      # plan T529, section 4
    if kept:
        print("state file kept as %s" % rel(kept))
    handed, busy = hand_over_claims(record, note or "closed without a note")
    if busy:
        print("the queue is locked (%s); its tasks were not handed over" % busy)
    record.pop("superseded_by", None)          # a close of its own: its next start keeps it
    record["closed"] = stamp()
    record["note"] = note
    if not save_session(record):
        print("could not save the session record; it is not closed")
        return 1
    print("%s is closed. It takes no more prompts (reopen: python tools/scbot.py reopen "
          "--session %s)." % (record["label"], record["id"]))
    if handed:
        print("handed over: %s" % ", ".join(handed))
    return 0


def hand_over_claims(record, note, why="handed over at close"):
    """Open again every task `record` holds, with `note` as its handover: what `close` does to
    the queue, and supersede_dashboards too. Returns (task ids, None), or (the ids handed so far,
    the lock's message) when the queue's lock stayed held."""
    handed = []
    try:
        with Lock(QUEUE / ".lock"):
            for task in queue_tasks():
                if task["state"] == "claimed" and task.get("owner_id") == record["id"]:
                    task.update({"state": "open", "handover": note, "owner": "",
                                 "owner_id": ""})
                    task_log(task, record["label"], why)
                    save_task(task)
                    handed.append(task["id"])
    except LockBusy as busy:
        return handed, str(busy)
    return handed, None


def cmd_reopen(args):
    name = option(args, "--session") or ""
    record = next((r for r in all_sessions() if r.get("id") == name), None)
    if record is None:
        record, error = resolve_session(name)
        if not record:
            closed = [r for r in all_sessions() if r.get("label") == name and r.get("closed")]
            if len(closed) == 1:
                record = closed[0]
            else:
                print("reopen %s" % error)
                return 1
    for key in ("closed", "ended", "superseded_by"):
        record.pop(key, None)
    record["seen_t"] = now()
    keep_label_unique(record)
    save_session(record)
    print("%s is open again. Pending closing follows its meter: it is pending again if its "
          "context is still past its line." % record["label"])
    return 0


# --------------------------------------------------------------------------------------------
# The work queue

TASK_ID = re.compile(r"T\d{3,6}$")


def read_task(path):
    """A task file as a dict, or None. A task whose `state` is missing or not a text reads as
    "unknown", which no verb treats as claimed or open: before 2026-11-30 such a file made every
    session's start notice raise (review T128, finding 5)."""
    task = read_json(path)
    if not isinstance(task, dict):
        return None
    if not isinstance(task.get("state"), str):
        task["state"] = "unknown"
    return task


def queue_tasks():
    tasks = []
    if QUEUE.is_dir():
        for path in sorted(QUEUE.glob("T*.json")):
            task = read_task(path)
            if task is not None and TASK_ID.match(str(task.get("id", ""))):
                tasks.append(task)
    return tasks


def save_task(task):
    task["updated"] = stamp()
    write_json(QUEUE / ("%s.json" % task["id"]), task)


def task_log(task, who, what):
    task.setdefault("log", []).append("%s %s: %s" % (stamp(), who or "?", what))


def norm_files(path):
    """A file or pattern in a task's list, compared without case, './', backslashes or a
    trailing slash."""
    text = str(path).strip().replace("\\", "/").lower()
    while text.startswith("./"):
        text = text[2:]
    return re.sub(r"/+", "/", text).rstrip("/")


def overlap(a, b):
    from fnmatch import fnmatchcase
    for x in a:
        for y in b:
            xs, ys = norm_files(x), norm_files(y)
            xd = re.sub(r"(/\*\*?)+$", "", xs)          # dashboard/scdash/** -> dashboard/scdash
            yd = re.sub(r"(/\*\*?)+$", "", ys)
            if xs == ys or fnmatchcase(xs, ys) or fnmatchcase(ys, xs) \
                    or xs.startswith(yd + "/") or ys.startswith(xd + "/") or xd == yd:
                return "%s and %s" % (x, y)
    return None


RUNNING = ("live", "pending closing")
UNREADABLE = "record unreadable"
# The holder states that count as live in the queue: a running session, and one whose record is
# there but cannot be read, so that a damaged file never lets a claim past a session that may be
# working (review T269, F3). A missing record does not count.
LIVE_STATES = RUNNING + (UNREADABLE,)


def sessions_by_id():
    """The registered sessions by id. A record whose id is not a text is left out: it cannot be
    a claim's holder, and a list as a key raised (review T269, F8)."""
    return {r["id"]: r for r in all_sessions() if isinstance(r.get("id"), str)}


def holder_state(holder_id, records):
    """The state of the session holding a claim (session_state). "no record" when the id names
    no session folder with a session.json, an empty id or one that is not a text included;
    UNREADABLE when that file is there but gives no record of this id (it cannot be read or
    parsed, or its id is missing, not a text, or another)."""
    if not isinstance(holder_id, str) or not holder_id:
        return "no record"
    record = records.get(holder_id)
    if record is None and clean(holder_id) == holder_id and \
            read_record(session_dir(holder_id) / "session.json")[1] != "missing":
        return UNREADABLE
    return session_state(record) if record else "no record"


def holder_of(task):
    """A task's holder id, or "" when it has none or it is not a text."""
    holder_id = task.get("owner_id") or ""
    return holder_id if isinstance(holder_id, str) else ""


def holder_text(task, records):
    """Who holds a claimed task, for a message: its label while that session is running, and its
    label, session id and state when it is not. A session that ended without `close` keeps its
    claims, and a new session may carry the same label (T267, 2026-12-04)."""
    holder_id = holder_of(task)
    state = holder_state(holder_id, records)
    if state in RUNNING:
        return task.get("owner") or holder_id
    return "%s (session %s, %s)" % (task.get("owner") or "?", holder_id or "not recorded", state)


def cmd_queue(args):
    if not args:
        args = ["list"]
    verb, rest = args[0], args[1:]
    who = option(rest, "--session", "")
    owner, owner_error = resolve_session(who) if who else (None, None)
    if verb == "list":
        tasks = queue_tasks()
        if "--all" not in rest:
            tasks = [t for t in tasks if t["state"] not in ("done", "dropped")]
        if not tasks:
            print("the queue is empty")
        records = sessions_by_id() if tasks else {}
        for task in tasks:
            state = task["state"]
            if state == "open" and task.get("handover"):
                state = "handed-over"
            holder = task.get("owner") or "-"
            if state == "claimed":
                held = holder_state(task.get("owner_id") or "", records)
                if held not in RUNNING:
                    holder = "%s (%s)" % (holder, held)
            print("%s  %-11s %-9s %-8s %s" % (task["id"], state, task.get("role") or "-",
                                             holder, task["title"]))
        return 0
    if verb == "add":
        title = option(rest, "--title")
        if not title:
            print("queue add needs --title")
            return 1
        after = [a for a in (option(rest, "--after", "") or "").split(",") if a]
        bad = [a for a in after if not TASK_ID.match(a)]
        if bad:
            print("queue add: --after takes task ids like T001, not %s" % ", ".join(bad))
            return 1
        with Lock(QUEUE / ".lock"):
            numbers = [int(t["id"][1:]) for t in queue_tasks()]
            task = {"id": "T%03d" % (max(numbers, default=0) + 1), "title": title,
                    "role": option(rest, "--role", ""), "state": "open", "owner": "",
                    "owner_id": "",
                    "files": [f for f in (option(rest, "--files", "") or "").split(",") if f],
                    "brief": option(rest, "--brief", ""), "notes": option(rest, "--notes", ""),
                    "after": after, "created": stamp(), "log": []}
            task_log(task, who, "added")
            save_task(task)
        print("%s added. Brief file: %s" % (task["id"], task["brief"] or rel(
            QUEUE / ("%s.brief.md" % task["id"]))))
        return 0
    task_id = rest[0] if rest and not rest[0].startswith("--") else None
    if not task_id or not TASK_ID.match(task_id) or not (QUEUE / ("%s.json" % task_id)).exists():
        print("queue %s needs a task id that exists, like T001 (python tools/scbot.py queue list)"
              % verb)
        return 1
    path = QUEUE / ("%s.json" % task_id)
    if verb == "show":
        print(json.dumps(read_json(path), indent=1, ensure_ascii=False))
        return 0
    with Lock(QUEUE / ".lock"):
        task = read_task(path)
        if not isinstance(task, dict):
            print("%s cannot be read" % task_id)
            return 1
        holder_id = task.get("owner_id") or ""
        if verb in ("done", "drop", "handover") and task["state"] == "claimed" and \
                holder_id and (not owner or owner["id"] != holder_id):
            print("%s is claimed by %s. Only its holder marks it %s. If %s has really ended "
                  "without closing, take the task over first: python tools/scbot.py queue claim "
                  "%s --session %s --take" % (task_id, holder_text(task, sessions_by_id()), verb,
                                              task.get("owner"), task_id,
                                              owner["label"] if owner else "<your label>"))
            return 1
        if verb == "claim":
            if not owner:
                print("queue claim needs --session <your label>%s" % (
                    " (%s)" % owner_error if owner_error else ""))
                return 1
            records = sessions_by_id()
            # A take-over: the task is claimed by another session. It needs --take only while
            # that session counts as live (LIVE_STATES, a record that cannot be read included);
            # one that ended, closed, went stale or has no record is taken without it.
            taking = task["state"] == "claimed" and holder_id != owner["id"]
            if taking:
                held = holder_state(holder_id, records)
                if held in LIVE_STATES and "--take" not in rest:
                    print("%s is claimed by %s, which is %s. Not claimed. If %s has really "
                          "ended (it crashed or was closed without `close`), take it over with: "
                          "python tools/scbot.py queue claim %s --session %s --take"
                          % (task_id, task["owner"], held, task["owner"], task_id,
                             owner["label"]))
                    if held == UNREADABLE:
                        print("Its session record, %s, cannot be read, so it counts as live."
                              % rel(session_dir(holder_id) / "session.json"))
                    return 1
            elif task["state"] not in ("open", "claimed"):
                print("%s is %s. Not claimed." % (task_id, task["state"]))
                return 1
            # The overlap rule (T267, 2026-12-04): no claim goes through while another session
            # that counts as live holds an overlapping file, except that --take on a holder that
            # counts as live declares it ended, and it keeps its other claims, overlapping or
            # not. A claim never counts the taker's own claims. A fresh claim counts every other
            # session's claim, live or not, so a dead session's work is taken over, with its
            # log, before anyone else works its files. A take-over declares the session it
            # takes from ended, so it passes over that session's other claims and the claims
            # of every session that is no longer live, and counts only another live session's
            # claim. Before, a take-over counted them all: three overlapping tasks of one
            # ended session each refused the other two, and none could be taken over or done.
            # Each claim a take-over passes over is printed and named in the task's log (review
            # T269, F2): an ended or stale session comes back at its next call.
            passed = []
            for other in queue_tasks():
                other_holder = other.get("owner_id") or ""
                if other["id"] == task_id or other["state"] != "claimed" \
                        or other_holder == owner["id"]:
                    continue
                other_state = holder_state(other_holder, records)
                clash = overlap(task.get("files", []), other.get("files", []))
                if taking and (other_holder == holder_id or other_state not in LIVE_STATES):
                    if clash:
                        passed.append("%s (%s, session %s, %s)" % (
                            other["id"], other.get("owner") or "?",
                            holder_of(other) or "not recorded", other_state))
                    continue
                if clash and "--force" not in rest:
                    print("%s touches files that %s (%s, %s) already holds: %s. "
                          "Not claimed." % (task_id, other["id"], other["owner"],
                                            other["title"], clash))
                    if other_state == UNREADABLE:
                        print("The session record of %s, %s, cannot be read, so it counts as "
                              "live. If that session has ended, --force claims past it (and "
                              "past every other check of this claim)." % (
                                  holder_text(other, records),
                                  rel(session_dir(other_holder) / "session.json")))
                    elif other_state not in LIVE_STATES:
                        print("%s is no longer live. Take %s over first: python "
                              "tools/scbot.py queue claim %s --session %s --take" % (
                                  holder_text(other, records), other["id"], other["id"],
                                  owner["label"]))
                    return 1
            waiting = [a for a in task.get("after", []) if not TASK_ID.match(a) or
                       (read_json(QUEUE / ("%s.json" % a)) or {}).get("state") != "done"]
            if waiting and "--force" not in rest:
                print("%s waits for %s. Not claimed." % (task_id, ", ".join(waiting)))
                return 1
            for line in passed:
                print("passed over the overlapping claim of %s" % line)
            if passed:
                task_log(task, who, "passed over overlapping claims: %s" % "; ".join(passed))
            if holder_id and holder_id != owner["id"]:
                task_log(task, who, "taken over from %s" % task.get("owner"))
            task.update({"state": "claimed", "owner": owner["label"], "owner_id": owner["id"]})
            task_log(task, who, "claimed")
        elif verb == "note":
            task_log(task, who, " ".join(a for a in rest[1:] if a != "--session" and a != who))
        elif verb == "handover":
            task.update({"state": "open", "owner": "", "owner_id": "",
                         "handover": option(rest, "--notes", "") or "no notes named"})
            if option(rest, "--left"):
                task["left"] = option(rest, "--left")
            task_log(task, who, "handed over")
        elif verb == "block":
            task["state"] = "blocked"
            task["question"] = option(rest, "--question", "")
            task_log(task, who, "blocked: %s" % task["question"])
        elif verb == "unblock":
            task["state"] = "claimed" if task.get("owner") else "open"
            task_log(task, who, "unblocked")
        elif verb in ("done", "drop"):
            task["state"] = "done" if verb == "done" else "dropped"
            if option(rest, "--commit"):
                task["commit"] = option(rest, "--commit")
            task_log(task, who, verb)
        else:
            print("unknown queue command %s" % verb)
            return 1
        save_task(task)
    print("%s: %s" % (task_id, task["state"]))
    return 0


# --------------------------------------------------------------------------------------------
# install, uninstall, check
#
# The installer touches a settings file only through these rules: it refuses a file it cannot
# parse as strict JSON (comments included) and says why; it backs the file up before it writes;
# it adds only hook entries marked with HOOK_MARK and removes only those; it never rewrites a
# file where nothing of it is; it keeps the file's indent, line endings and byte order mark. It
# records what it is about to do in installed.json before doing it, so that an interrupted
# install can be undone by `uninstall`, and an untouched file is restored byte for byte.

def sha(path):
    import hashlib
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def sha_text(path):
    """A hash that ignores line endings: a copy checked out with CRLF is still current."""
    import hashlib
    try:
        return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


OLD_HOOK = re.compile(r"\.claude[/\\]scbot[/\\]bin[/\\]scbot\.py")


def is_our_hook(hook):
    """A hook entry this script installed: the launcher's mark, or the previous version's form,
    `python -S ${CLAUDE_PROJECT_DIR}/.claude/scbot/bin/scbot.py hook` (or any entry that runs the
    installed copy under .claude/scbot/bin/)."""
    if not isinstance(hook, dict):
        return False
    parts = [str(hook.get("command", ""))] + [str(a) for a in (hook.get("args") or [])]
    return any(HOOK_MARK in p or OLD_HOOK.search(p) for p in parts)


def install_record(path):
    """installed.json, in this version's form. The previous version kept {target: {"keys":
    {key: old value or null}, "env": {...}}} with no version: read as such, with no byte
    restore (its backups are not known), and null taken as "was not there"."""
    record = read_json(path, {}) or {}
    if not isinstance(record, dict):
        return {}
    if record.get("version") == 2:
        return record
    targets = {}
    for target, memo in record.items():
        if not isinstance(memo, dict):
            continue
        rec = {"keys": {}, "env": {}, "state": "installed", "existed": True,
               "byte_restore": False, "backup": "", "before_sha": None, "after_sha": None}
        for kind in ("keys", "env"):
            for name, old in (memo.get(kind) or {}).items():
                rec[kind][name] = {"had": old is not None, "value": old}
        targets[target] = rec
    return {"version": 2, "targets": targets, "migrated": True} if targets else {}


def hook_entry(python, script, timeout=10):
    return {"type": "command", "command": str(python),
            "args": ["-I", "-S", "-c", LAUNCHER, str(script)], "timeout": timeout}


def read_settings(path):
    """(object, style, raw bytes, error). A missing file is ({}, default style, None, None)."""
    path = Path(path)
    if path.is_dir():
        return None, None, None, "%s is a folder, not a file" % path
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {}, ("\n", "  ", True, False), None, None
    except OSError as error:
        return None, None, None, "cannot read %s: %s" % (path, error)
    bom = raw.startswith(b"\xef\xbb\xbf")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, None, raw, "%s is not UTF-8" % path
    if not text.strip():
        return {}, ("\n", "  ", True, bom), raw, None
    try:
        obj = json.loads(text)
    except ValueError as error:
        return None, None, raw, ("%s is not strict JSON (%s). Claude Code may read it, comments "
                                 "and all, but merging into it would lose what JSON cannot "
                                 "hold. Remove the comments or trailing commas, or add the "
                                 "entries by hand" % (path, error))
    if not isinstance(obj, dict):
        return None, None, raw, "%s holds a JSON %s, not an object" % (path, type(obj).__name__)
    for key, kind in (("hooks", dict), ("env", dict)):
        if key in obj and not isinstance(obj[key], kind):
            return None, None, raw, "%s: \"%s\" is not an object" % (path, key)
    for event, groups in (obj.get("hooks") or {}).items():
        if not isinstance(groups, list):
            return None, None, raw, "%s: hooks.%s is not a list" % (path, event)
    newline = "\r\n" if "\r\n" in text else "\n"
    found = re.search(r'^([ \t]+)"', text, re.M)
    return obj, (newline, found.group(1) if found else "  ", text.endswith("\n"), bom), raw, None


def dump_settings(obj, style):
    newline, indent, trailing, bom = style
    text = json.dumps(obj, indent=indent, ensure_ascii=False).replace("\n", newline)
    data = (text + (newline if trailing else "")).encode("utf-8")
    return (b"\xef\xbb\xbf" + data) if bom else data


def without_ours(obj):
    """A copy of a settings object with every hook entry marked as ours taken out. A group, an
    event or a hooks block that taking ours out leaves empty is dropped; one that was empty
    already is the user's and stays."""
    obj = json.loads(json.dumps(obj))
    hooks = obj.get("hooks")
    if not isinstance(hooks, dict):
        return obj
    took = False
    for event in list(hooks):
        groups, emptied = [], False
        for group in hooks[event]:
            if isinstance(group, dict) and isinstance(group.get("hooks"), list) and \
                    any(is_our_hook(h) for h in group["hooks"]):
                group = dict(group, hooks=[h for h in group["hooks"] if not is_our_hook(h)])
                took = emptied = True
                if not group["hooks"]:
                    continue
            groups.append(group)
        if groups or not emptied:
            hooks[event] = groups
        else:
            del hooks[event]
    if took and not hooks:
        del obj["hooks"]
    return obj


def has_ours(obj):
    return json.dumps(without_ours(obj), sort_keys=True) != json.dumps(obj, sort_keys=True)


def merged(current, fragment, memo, python, script):
    """The settings with the fragment merged in. memo keeps, per key and env name, whether it
    was there before the first install and its value then."""
    obj = without_ours(current)
    for key, value in fragment.items():
        if key == "env":
            env = obj.setdefault("env", {})
            for name, val in value.items():
                memo["env"].setdefault(name, {"had": name in env, "value": env.get(name)})
                memo["env"][name]["set"] = val
                env[name] = val
        elif key == "hooks":
            hooks = obj.setdefault("hooks", {})
            for event, groups in value.items():
                for group in groups:
                    ours = dict((k, v) for k, v in group.items() if k != "hooks")
                    ours["hooks"] = [hook_entry(python, script, h.get("timeout", 10))
                                     for h in group.get("hooks", [])]
                    hooks.setdefault(event, []).append(ours)
        elif not key.startswith("_"):
            memo["keys"].setdefault(key, {"had": key in obj, "value": obj.get(key)})
            memo["keys"][key]["set"] = value
            obj[key] = value
    return obj


def retire(obj, fragment, memo):
    """Take out of merged settings every key and env name that an earlier install set (memo)
    and the fragment no longer carries: the value from before the first install is put back
    (the name removed when there was none), unless it was changed by hand since (restore_value),
    and the name leaves the record either way. An env object this leaves empty is removed. Why
    (plan T529, R15): merged only adds, and the record of 2026-12-04 holds DISABLE_AUTO_COMPACT,
    which left in place would override the new switch, so no session would ever compact.
    Returns one line per name."""
    lines = []
    wanted_env = fragment.get("env") if isinstance(fragment.get("env"), dict) else {}
    for name in sorted(memo.get("env", {})):
        if name in wanted_env:
            continue
        env = obj.get("env") if isinstance(obj.get("env"), dict) else {}
        before = dict(env)
        kept = restore_value(env, name, memo["env"].pop(name))
        if env != before and not env and "env" in obj:
            del obj["env"]
        lines.append("env %s: %s" % (name, kept or (
            "put back to %s" % json.dumps(env.get(name)) if name in env else "removed")))
    for key in sorted(memo.get("keys", {})):
        if key in fragment:
            continue
        kept = restore_value(obj, key, memo["keys"].pop(key))
        lines.append("%s: %s" % (key, kept or (
            "put back to %s" % json.dumps(obj.get(key)) if key in obj else "removed")))
    return lines


def compact_off_left(root, home, work, targets):
    """install's warning lines (review T535 finding 5): DISABLE_AUTO_COMPACT or DISABLE_COMPACT
    still set true in the project or the user settings file once this install is done. retire
    takes out only what an earlier install set, so a value there before the first install (put
    back), one with no install record, one set by hand, or one in a file outside --scope stays,
    and no session would compact. `work` holds the files this install writes, as they will be;
    the other file is read as it is."""
    files = {str(target): new for target, _, _, _, _, new, _ in work}
    lines = []
    for target in (root / ".claude" / "settings.json", home / ".claude" / "settings.json"):
        obj = files.get(str(target))
        outside = obj is None
        if outside:
            obj = read_settings(target)[0]
        memo = (targets.get(str(target)) or {}).get("env") or {}
        for name, value in compact_off_set(obj or {}):
            if outside and name in memo:
                why = "it is outside this install's --scope (install with --scope all to retire it)"
            elif not targets.get(str(target)):
                why = "there is no install record for this file, so install did not set it"
            else:
                why = "it was there before the first install, or was set by hand since"
            lines.append("warning: %s still sets %s=%s after this install: %s. No session "
                         "compacts while it is set. Remove it, then restart the session: an "
                         "environment value reaches a session only at its start." % (
                             target, name, value, why))
    return lines


def install_paths(args):
    root = Path(option(args, "--root") or ROOT)
    home = Path(option(args, "--home") or Path.home())
    source = Path(__file__).resolve().parents[1]
    return root, home, source


def python_runs(python):
    import subprocess
    try:
        run = subprocess.run([str(python), "-I", "-S", "-c", "import sys;print(sys.version_info[0])"],
                             capture_output=True, timeout=20)
        return run.returncode == 0 and run.stdout.strip() == b"3"
    except Exception:              # not found, not runnable, refused arguments: not Python 3
        return False


def lines_crossed(root, home):
    """Sessions of this repo that the guard would hold at once: leads whose transcript was
    written in the last day and is at or past the lead's line, and sub-agents active within
    SILENT at or past their cap."""
    found = []
    for path in recent_transcripts(project_folder(root, home), LIVE_HOURS):
        m = measure_path(path, True)
        if m and "pct" in m and m["pct"] >= LEAD_LIMIT:
            found.append("session %s at %s: it would be pending closing at its next tool call"
                         % (path.stem, figure(m)))
        for agent in recent_transcripts(path.with_suffix("") / "subagents", SILENT / 3600.0):
            mm = measure_path(agent, False)
            if mm and "pct" in mm and mm["pct"] >= CREW_LIMIT:
                found.append("sub-agent %s of session %s at %s: reading would close for it"
                             % (agent.stem, path.stem, figure(mm)))
    return found


def cmd_install(args):
    root, home, source = install_paths(args)
    if not (source / "prompts" / "settings").is_dir():
        print("run install from the repo's own copy: python tools/scbot.py install")
        return 1
    scope = option(args, "--scope", "project")
    dry = "--dry-run" in args
    base = root / ".claude" / "scbot"
    python = Path(option(args, "--python") or sys.executable)
    try:
        python = python.resolve()
    except OSError:
        pass
    script = Path(os.path.abspath(base / "bin" / "scbot.py"))
    if not python_runs(python):
        print("refused: %s does not run as Python 3 with -I -S. Pass --python <path>." % python)
        return 1
    plan = []
    if scope in ("project", "all"):
        plan.append((root / ".claude" / "settings.json", "project"))
    if scope in ("user", "all"):
        plan.append((home / ".claude" / "settings.json", "user"))
    if not plan:
        print("--scope is project, user or all")
        return 1
    record_path = base / "installed.json"
    record = install_record(record_path)
    if record.pop("migrated", None):
        print("found an install by the previous version: its hooks are replaced by this one's")
    record.update(version=2, python=str(python), script=str(script))
    targets = record.setdefault("targets", {})
    work = []
    for target, label in plan:                  # every check before any write
        current, style, raw, error = read_settings(target)
        if error:
            print("refused: %s. Nothing was changed." % error)
            return 1
        fragment = read_json(source / "prompts" / "settings" / ("scbot.%s-settings.json" % label))
        if not isinstance(fragment, dict):
            print("refused: the settings fragment for %s cannot be read" % label)
            return 1
        rec = targets.get(str(target)) or {"keys": {}, "env": {}}
        rec = json.loads(json.dumps(rec))
        rec.setdefault("keys", {})
        rec.setdefault("env", {})
        new = merged(current, fragment, rec, python, script)
        for text in retire(new, fragment, rec):
            print("retire: %s: %s (set by an earlier install, no longer in the fragment)"
                  % (target, text))
        work.append((target, label, current, style, raw, new, rec))
    for text in compact_off_left(root, home, work, targets):
        print(text)
    crossed = lines_crossed(root, home)
    if crossed:
        print("Installing would hold these at once:")
        for line in crossed:
            print("  " + line)
        if not dry and "--yes" not in args:
            print("refused: pass --yes to install anyway, or install when they have closed.")
            return 1
    if dry:
        for target, _, _, style, _, new, _ in work:
            print("--- %s would be:" % target)
            print(dump_settings(new, style).decode("utf-8"))
        print("would copy %s -> %s" % (source / "tools" / "scbot.py", script))
        return 0
    import hashlib
    if scope in ("project", "all"):
        # The script first, so that the hooks never point at a file that is not there yet.
        copies = [(source / "tools" / "scbot.py", base / "bin" / "scbot.py")]
        copies += [(p, root / ".claude" / "agents" / p.name)
                   for p in sorted((source / "prompts" / "agents").glob("scbot-*.md"))]
        record["copies"] = sorted(set(record.get("copies", [])) | {str(d) for _, d in copies})
        if not write_json(record_path, record):
            print("refused: cannot write %s" % record_path)
            return 1
        for src, dst in copies:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(src.read_bytes())
            print("copied: %s" % dst)
    for target, label, current, style, raw, new, rec in work:
        data = dump_settings(new, style)
        old = targets.get(str(target))
        if raw is not None and data == raw:
            print("same:   %s" % target)
            if not old:            # ours already there with no record: never restore by bytes
                rec.update(state="installed", existed=True, byte_restore=False,
                           after_sha=sha(target), before_sha=None, backup="")
            targets[str(target)] = rec
            continue
        if old and old.get("state") == "installed" and old.get("after_sha") != sha(target):
            rec["byte_restore"] = False       # edited since our last write: restore surgically
        stamp_now = time.strftime("%Y%m%d-%H%M%S")
        if not old:
            # A file that already holds entries of ours (the previous version's form) must
            # never get those bytes back: they would run a script that is gone.
            rec.update(existed=raw is not None, byte_restore=not has_ours(current), backup="",
                       before_sha=hashlib.sha256(raw).hexdigest() if raw is not None else None)
        if raw is not None:                    # always a backup before a write
            backup = target.with_name("%s.scbot-backup-%s" % (target.name, stamp_now))
            backup.write_bytes(raw)
            print("backup: %s" % backup)
            if not old:
                rec["backup"] = str(backup)
        rec.update(state="installing", after_sha=hashlib.sha256(data).hexdigest())
        targets[str(target)] = rec
        if not write_json(record_path, record):        # the record first, then the file
            print("refused: cannot write %s" % record_path)
            return 1
        target.parent.mkdir(parents=True, exist_ok=True)
        if not write_bytes(target, data):
            print("failed: could not write %s; `uninstall` undoes what was done" % target)
            return 1
        rec["state"] = "installed"
        write_json(record_path, record)
        print("wrote:  %s" % target)
    write_json(record_path, record)
    print("done. New sessions pick this up when they start; a running session picks up the "
          "hooks at once and the environment values at its next start. Run "
          "`python tools/scbot.py check`.")
    return 0


def restore_value(holder, name, memo):
    """Put a key or env value back as it was before the install, unless it was changed by hand
    since (then it is left as the user set it)."""
    if "set" in memo and name in holder and holder[name] != memo["set"]:
        return "kept %s (changed since the install)" % name
    if memo.get("had"):
        holder[name] = memo.get("value")
    else:
        holder.pop(name, None)
    return None


def cmd_uninstall(args):
    root, home, _source = install_paths(args)
    scope = option(args, "--scope", "all")
    base = root / ".claude" / "scbot"
    record_path = base / "installed.json"
    record = install_record(record_path)
    record.pop("migrated", None)
    targets = record.get("targets", {})
    paths = []
    if scope in ("project", "all"):
        paths.append(root / ".claude" / "settings.json")
    if scope in ("user", "all"):
        paths.append(home / ".claude" / "settings.json")
    failed = False
    for target in paths:
        rec = targets.get(str(target))
        current, style, raw, error = read_settings(target)
        if error:
            print("left alone: %s" % error)
            failed = True
            continue
        if not rec and not has_ours(current):
            print("nothing installed: %s (not touched)" % target)
            continue
        now_sha = sha(target) if raw is not None else None
        targets.pop(str(target), None)
        if rec and rec.get("state") == "installing" and now_sha == rec.get("before_sha"):
            print("unchanged (the install stopped before writing it): %s" % target)
            continue
        if rec and rec.get("byte_restore") and now_sha == rec.get("after_sha"):
            # Untouched since the install wrote it: put the old bytes back exactly.
            if not rec.get("existed"):
                target.unlink()
                print("removed (it did not exist before the install): %s" % target)
                continue
            if rec.get("backup") and sha(rec["backup"]) == rec.get("before_sha"):
                write_bytes(target, Path(rec["backup"]).read_bytes())
                print("restored byte for byte: %s" % target)
                continue
        # Edited since, or no usable backup: take out only what the install put in.
        obj = without_ours(current)
        notes = []
        for name, memo in (rec or {}).get("env", {}).items():
            env = obj.setdefault("env", {})
            notes.append(restore_value(env, name, memo))
            if not env:
                del obj["env"]
        for key, memo in (rec or {}).get("keys", {}).items():
            notes.append(restore_value(obj, key, memo))
        data = dump_settings(obj, style)
        if data != raw:
            backup = target.with_name("%s.scbot-uninstall-%s" % (
                target.name, time.strftime("%Y%m%d-%H%M%S")))
            backup.write_bytes(raw)
            write_bytes(target, data)
            print("cleaned: %s (backup %s)" % (target, backup.name))
        for text in filter(None, notes):
            print("  " + text)
        if not rec:
            print("  no install record for it: only the guard's hooks were taken out")
    if scope in ("project", "all"):
        listed = record.get("copies") or [str(base / "bin" / "scbot.py")] + [
            str(p) for p in sorted((root / ".claude" / "agents").glob("scbot-*.md"))]
        for name in listed:
            path = Path(name)
            if path.exists():
                path.unlink()
                print("removed: %s" % path)
        record["copies"] = []
        cache = base / "bin" / "__pycache__"
        if cache.is_dir():
            import shutil
            shutil.rmtree(cache, ignore_errors=True)
    if record:
        if targets or record.get("copies"):
            record["targets"] = targets
            write_json(record_path, record)
        else:
            try:
                record_path.unlink()
            except OSError:
                pass
    print("done. The queue, notes and reports under %s are left in place." % base)
    return 1 if failed else 0


def frontmatter(path):
    """(keys, problem): the top-level keys of a sub-agent definition's frontmatter, the block
    between its first two --- lines, as {key: [each value given]}. A byte order mark and CRLF
    or CR line endings are read as nothing. Only a line that starts at its first column is a
    key: the lines of a folded description are indented. A value loses its quotes, or a ` #`
    comment. keys is None, and problem says why, when there is no such block to read."""
    try:
        text = Path(path).read_bytes().decode("utf-8-sig")
    except OSError as error:
        return None, "cannot be read (%s)" % error
    except UnicodeDecodeError:
        return None, "is not UTF-8"
    lines = re.split(r"\r\n?|\n", text)
    if lines[0].rstrip() != "---":
        return None, "does not start with a --- line, so it has no frontmatter"
    keys = {}
    for text_line in lines[1:]:
        if text_line.rstrip() == "---":
            return keys, ""
        found = re.match(r"([A-Za-z_][\w-]*)[ \t]*:(.*)$", text_line)
        if not found:
            continue
        value = found.group(2).strip()
        quoted = re.match(r"([\"'])(.*?)\1(?:[ \t]+#.*)?$", value)
        if quoted:
            value = quoted.group(2)
        else:
            value = re.split(r"(?:^|[ \t])#", value, maxsplit=1)[0].strip()
        keys.setdefault(found.group(1), []).append(value)
    return None, "has no closing --- line after its frontmatter"


def model_line(path, shown):
    """(good, text) for `check`: whether a sub-agent definition's model: line names the model
    CREW_ROLES holds its type to. The type is the definition's name: (the agent type Claude Code
    puts in the hook input, which the guard reads a role from), or the file's name without .md
    when it has none. shown is the path to print."""
    keys, problem = frontmatter(path)
    if keys is None:
        return False, "model of %s: the file %s" % (shown, problem)
    kind = (keys.get("name") or [Path(path).stem])[0]
    models = keys.get("model") or []
    want = CREW_ROLES.get(kind, ("",))[0]
    if not want:
        return False, "model of %s is %s, but CREW_ROLES has no type %s" % (
            shown, ", ".join(models) or "not set", kind)
    if not models:
        return False, "model of %s: no model: line, and CREW_ROLES gives type %s %s" % (
            shown, kind, want)
    if len(models) > 1:
        return False, "model of %s: %d model: lines (%s), and CREW_ROLES gives type %s %s" % (
            shown, len(models), ", ".join(models), kind, want)
    if models[0] != want:
        return False, "model of %s is %s, but CREW_ROLES gives type %s %s" % (
            shown, models[0] or "empty", kind, want)
    return True, "model of %s is %s, as CREW_ROLES gives type %s" % (shown, want, kind)


WINDOW_MIN = 750_000      # a compaction window under this compacts a lead well before 75%
#                           (900,000 and 90% until the user moved the point on 2026-12-09)


def windows_set(obj, where=""):
    """(where, value) for every compaction window a settings object sets: the key
    autoCompactWindow at any depth (modelSettings included) and the variable
    CLAUDE_CODE_AUTO_COMPACT_WINDOW in its env."""
    found = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = "%s.%s" % (where, key) if where else str(key)
            if key == "autoCompactWindow":
                found.append((here, value))
            elif key == "env" and not where and isinstance(value, dict):
                for name, val in value.items():
                    if str(name).upper() == "CLAUDE_CODE_AUTO_COMPACT_WINDOW":
                        found.append(("env.%s" % name, val))
            else:
                found += windows_set(value, here)
    return found


def compact_off_set(obj):
    """[(name, value)]: the variables of COMPACT_OFF that a settings object's env sets to a
    true value (compact_off_by's rule)."""
    env = obj.get("env") if isinstance(obj, dict) and isinstance(obj.get("env"), dict) else {}
    return [(name, value) for name, value in env.items()
            if str(name).upper() in COMPACT_OFF and str(value).strip().lower() not in NOT_TRUE]


PCT_OVERRIDE = "CLAUDE_AUTOCOMPACT_PCT_OVERRIDE"


def compaction_lines(settings, line):
    """`check`'s lines on compaction (plan T529, R16). The fragment's own lines (the project's
    autoCompactEnabled true, idleCompaction false, its window, PostCompact hooked) come from
    the fragment loop; these catch what another file sets against them. Since review T535
    finding 6 also: CLAUDE_AUTOCOMPACT_PCT_OVERRIDE in any file's env (it moves the trigger
    away from the window the plan sets the lead's lines by, and only lower [read: env-vars,
    2026-12-09]) and autoCompactEnabled written as a string (the setting is a boolean; what
    Claude Code makes of "false" in quotes is not documented)."""
    for label, obj in settings.items():
        env = obj.get("env") if isinstance(obj.get("env"), dict) else {}
        for name, value in compact_off_set(obj):
            line(False, "%s settings set %s=%s, which keeps every session from compacting "
                 "(the lead could then only close at a line)" % (label, name, value))
        for name, value in env.items():
            if str(name).upper() == PCT_OVERRIDE:
                line(False, "%s settings set %s=%s, which moves where a session compacts away "
                     "from the compaction window the lead's lines are set by: remove it" % (
                         label, name, value))
        if isinstance(obj.get("autoCompactEnabled"), str):
            line(False, "%s settings write autoCompactEnabled as the string %s: it takes true "
                 "or false without quotes" % (label, json.dumps(obj["autoCompactEnabled"])))
        for where, value in windows_set(obj):
            try:
                good = int(value) >= WINDOW_MIN
            except (TypeError, ValueError):
                good = False
            if not good:
                line(False, "%s settings set the compaction window %s to %s, under %s: a lead "
                     "would be compacted well before 75%%" % (label, where, value,
                                                             format(WINDOW_MIN, ",")))
        for group in (obj.get("hooks") or {}).get("PreCompact", []) \
                if isinstance(obj.get("hooks"), dict) else []:
            if isinstance(group, dict) and group.get("matcher") == "auto" and \
                    any(is_our_hook(h) for h in group.get("hooks") or []):
                line(False, "%s settings run the guard on PreCompact for automatic compactions "
                     "only (matcher auto): a typed /compact gets no snapshot" % label)
    local = settings.get("project local") or {}
    if local.get("autoCompactEnabled") is False:
        line(False, "project local settings set autoCompactEnabled false, so this project's "
             "sessions do not compact")
    for label in ("project local", "user"):
        if (settings.get(label) or {}).get("idleCompaction") is True:
            line(False, "%s settings turn idleCompaction on" % label)
    shell = compact_off_by()
    if shell:
        print("note  this shell has %s set: this shell's session was started before the switch "
              "(it keeps the closing rule until it ends)" % shell)
    if os.environ.get(PCT_OVERRIDE, "").strip():
        print("note  this shell has %s=%s set: a session started with it compacts away from "
              "the compaction window" % (PCT_OVERRIDE, os.environ[PCT_OVERRIDE]))


def cmd_check(args):
    import subprocess
    root, home, source = install_paths(args)
    base = root / ".claude" / "scbot"
    ok = True

    def line(good, text):
        nonlocal ok
        ok = ok and good
        print("%s  %s" % ("PASS" if good else "FAIL", text))

    line(sha_text(base / "bin" / "scbot.py") == sha_text(source / "tools" / "scbot.py"),
         "installed guard matches tools/scbot.py")
    named = set()
    for src in sorted((source / "prompts" / "agents").glob("scbot-*.md")):
        installed = root / ".claude" / "agents" / src.name
        line(sha_text(installed) == sha_text(src),
             "sub-agent definition %s is installed and current" % src.name)
        # CREW_ROLES is this script's own table; the first line says whether the installed
        # guard is this script.
        line(*model_line(src, "prompts/agents/" + src.name))
        if installed.is_file():
            line(*model_line(installed, ".claude/agents/" + src.name))
        keys, _ = frontmatter(src)
        named.add(((keys or {}).get("name") or [src.stem])[0])
    # A crew type with no definition. The loop above walks the definition files, so it said
    # nothing about a type of CREW_ROLES whose file is missing, and check passed (review T245,
    # finding F3). The type is the definition's name: line, else its file name, as in
    # model_line (a file with no frontmatter to read counts by its file name, and fails its
    # model line). A type whose source is there and whose installed copy is not already fails
    # the line "is installed and current" above (sha_text of a missing file is None).
    for kind in sorted(CREW_ROLES):
        line(kind in named, "crew type %s has a sub-agent definition in prompts/agents/" % kind)
    files = {"project local": root / ".claude" / "settings.local.json",
             "project": root / ".claude" / "settings.json",
             "user": home / ".claude" / "settings.json"}
    settings = {}
    for label, path in files.items():
        obj, _, _, error = read_settings(path)
        if error:
            line(False, "%s settings: %s" % (label, error))
            obj = {}
        settings[label] = obj
    ran = set()
    for label in ("project", "user"):
        wanted = read_json(source / "prompts" / "settings" / (
            "scbot.%s-settings.json" % label), {}) or {}
        for event in wanted.get("hooks", {}):
            ours = [h for g in settings[label].get("hooks", {}).get(event, [])
                    if isinstance(g, dict) for h in g.get("hooks", []) if is_our_hook(h)]
            line(bool(ours), "%s settings run the guard on %s" % (label, event))
            for hook in ours:
                command = [hook.get("command", "")] + list(hook.get("args") or [])
                if json.dumps(command) in ran:
                    continue
                ran.add(json.dumps(command))
                line(python_runs(hook.get("command", "")),
                     "the hooks' interpreter runs: %s" % hook.get("command"))
                try:
                    run = subprocess.run(command, input=b'{"hook_event_name": "ScbotCheck"}',
                                         capture_output=True, timeout=20)
                    good = run.returncode == 0
                except Exception:
                    good = False
                line(good, "the hook command, as written in the settings, runs and exits 0")
                script = Path(command[-1]) if command else None
                line(bool(script) and script.is_file(),
                     "the hook names the installed script: %s" % script)
        for name, value in wanted.get("env", {}).items():
            line(settings[label].get("env", {}).get(name) == value,
                 "%s settings env %s = %s" % (label, name, value))
        for key, value in wanted.items():
            if key not in ("env", "hooks") and not key.startswith("_"):
                line(settings[label].get(key) == value, "%s settings %s = %s" % (
                    label, key, json.dumps(value)))
    compaction_lines(settings, line)
    for label, obj in settings.items():
        env_names = {str(k).upper(): v for k, v in (obj.get("env") or {}).items()} \
            if isinstance(obj.get("env"), dict) else {}
        if str(env_names.get("SCBOT_SESSION_KIND", "")).strip():   # any spelling: Windows
            line(False, "%s settings set SCBOT_SESSION_KIND, which only the dashboard's "
                 "terminal sets, for its own session: from a settings file every session counts "
                 "as the dashboard's, and each start closes the others" % label)
        if obj.get("disableAllHooks"):
            line(False, "%s settings set disableAllHooks, so the guard does not run" % label)
    print("")
    print("values that can be set (environment of this command, then the default):")
    for name, default, what in SETTINGS:
        current = os.environ.get(name)
        for label in ("project local", "project", "user"):
            value = (settings[label].get("env") or {}).get(name)
            if value is not None and current is None:
                current = "%s (%s settings)" % (value, label)
        print("  %-32s default %-8s now %-24s %s" % (
            name, default if default != "" else "-", current if current is not None else "-",
            what))
    print("  derived: %s" % DERIVED)
    print("all good" if ok else "not fully installed: see the FAIL lines")
    return 0 if ok else 1


USAGE = """usage: python tools/scbot.py <command>

  status [--session LABEL] [--all]      sessions, and one session's crew with context use
  meter [--session LABEL|ID] [--transcript PATH] [--all]
                                        the context of this session and of each sub-agent, in %
  crew --session LABEL                  a session's sub-agents and whether each counts as running
  crew clear --session LABEL ID|--all [--force]
                                        free the slot of a sub-agent that has really ended (one
                                        active in the last 5 minutes only with --force)
  queue list [--all]                    the work queue
  queue add --title T [--role architect|designer|worker|reviewer] [--files a,b] [--after T001]
            [--session L]
  queue show|claim|note|handover|block|unblock|done|drop <id> [--session L] ...
  close --session LABEL --note "TEXT"   close a session (TEXT is the closing note itself, a
                                        line or two) and hand over its claimed tasks
  reopen --session LABEL|ID
  install [--scope project|user|all] [--dry-run] [--yes] [--python PATH]
                                        see prompts/SCBOT-README.md first
  uninstall [--scope project|user|all]
  check                                 is everything installed and current, does each sub-agent
                                        definition name its role's model; every setting
  hook                                  (called by Claude Code, JSON on stdin)
  <command> --help | -h                 that command's usage; nothing is read or written
"""


COMMANDS = {"hook": cmd_hook, "status": cmd_status, "meter": cmd_meter, "crew": cmd_crew,
            "queue": cmd_queue, "close": cmd_close, "reopen": cmd_reopen,
            "install": cmd_install, "uninstall": cmd_uninstall, "check": cmd_check}
HELP_FLAGS = ("-h", "--help")


def command_help(name):
    """What `<command> --help` prints: that command's lines of USAGE (T546)."""
    out, keep = [], False
    for line in USAGE.splitlines()[1:]:
        words = line.split()
        if words and line.startswith("  ") and not line.startswith("   "):
            keep = words[0] == name                 # a command's first line, not a continuation
        if keep and words:
            out.append(line)
    return "usage: python tools/scbot.py %s ...\n\n%s\n\n--help or -h prints this and changes " \
           "nothing." % (name, "\n".join(out))


def main(argv):
    commands = COMMANDS
    if len(argv) < 2 or argv[1] != "hook":
        # A path the console cannot print (a piped console on Windows takes the ANSI code page)
        # must not stop a command half way: print it escaped instead.
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(errors="backslashreplace")
            except (AttributeError, ValueError, OSError):
                pass
    if len(argv) >= 2 and argv[1] in HELP_FLAGS:
        print(USAGE)
        return 0
    if len(argv) < 2 or argv[1] not in commands:
        print(USAGE)
        return 0 if len(argv) < 2 else 1
    if any(arg in HELP_FLAGS for arg in argv[2:]):
        # T546: `install --help` ran the install (seen 2026-12-09, 2:36 PM). A help flag anywhere
        # after a command prints its usage and returns before anything is read or written.
        print(command_help(argv[1]))
        return 0
    if argv[1] != "hook":
        load_limits()
    return commands[argv[1]](argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
