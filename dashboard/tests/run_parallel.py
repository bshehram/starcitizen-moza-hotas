"""Run the dashboard's test suite in parallel: one process per unit, at most -j at once, longest first.

    python dashboard/tests/run_parallel.py                 # the whole suite (default -j: JOBS below)
    python dashboard/tests/run_parallel.py -j 4 -p "test_page*.py"
    python dashboard/tests/run_parallel.py -p test_server.py -p test_service.py   # -p more than once
    python dashboard/tests/run_parallel.py --serial        # the same units one at a time
    python dashboard/tests/run_parallel.py --list          # the units and their estimates; runs nothing

Standard library only, and not named test_*, so `discover` never runs it. It can be started from
any folder: every process runs from the project root, as the serial run does.

A unit is a test file, run as `python -m unittest discover -s dashboard/tests -p <file>`, or one
class of a long file, the same with `-k <module>.<Class>.*` added (unittest matches that against
each test's full name, class module first, so it selects that class alone; the file's setUpModule
and tearDownModule still run once in that process). A file is split into classes when its last
recorded time is at least --split-above seconds, or, with no record, when it is in LONG below. A
class imported into another file (test_actions_step holds test_service.NothingEndsAProcess) is
selected by its own module, so it runs in both files, as in the serial run.

Units start longest first, by a timing record kept in the system temp folder
(`scdash-tests/timings.json`, merged after each run, so worktrees and exports share it), and by
ESTIMATE on the first run. Each unit's output goes to its own log file in the run's folder
(`scdash-tests/run-<time>-<pid>/`, named on the console; folders over 7 days old are removed at
the next start). The console gets one line per unit as it ends, then the failing units' unittest
blocks, a total in unittest's own form, the wall time and what the run used, and last every line of
a unit's log that starts with *** (a test's word to whoever reads the run, such as test_privacy's
when its log tests skip: the console shows no unit's own output, T368).

Real-browser tests run unless SCDASH_BROWSER_TESTS is set to a value other than empty or "1" (T350
R22), and every test process carries the
browser tripwire (browser_gate.py, T347), which with them on lets only tools/headless.py's own
starts through; each start it refuses, in any process of the run, is a line in the run folder's
browser-refusals.txt, which fails the run. With them on, on Windows, the test-browser guard's state
(tools/headless.py: the account's bad-password count, the latch) is said before the first unit and
in the summary, and a latch at the end fails the run (T350).

Exits 1 when any unit fails, errors, is killed, ends without unittest's summary or cannot be
started, or a browser start was refused, or the guard's latch is set at the end; 130 after Ctrl+C or Ctrl+Break, wherever it comes (the listing included, and a second one
while the running units are being ended, which goes on regardless); 0 otherwise.

Every process it starts is its child, with the runner's console (no window of its own), and on
Windows inside the runner's job object, which the system ends with everything in it when the
runner's handle closes: at its end, killed or not. The test processes put themselves in jobs of
their own inside it (test_service_helpers.contain_the_run). The runner ends only processes it
started, through their handles: all of them on Ctrl+C or Ctrl+Break, and one that passes the
per-unit limit (--limit, minutes), which is said when it fires. Ending a test process also ends
what it started, through that process's own job.
"""
import argparse
import ctypes
import fnmatch
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

# The browser tripwire (T347): this import arms it in the runner and puts its folder on PYTHONPATH in
# the runner's environment, so every unit's process has it before unittest starts (browser_gate.py).
import browser_gate

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent.parent
JOBS = 10                         # the default -j (measured 2026-11-30; dashboard/CLAUDE.md, "Running")
LIMIT_MINUTES = 45.0              # per unit
SPLIT_ABOVE = 150.0               # seconds: a file whose last run took this long is split into classes
# (only the three page files take that long: 310 s and more against 110 s for the next one, so the
# choice does not flip from run to run; a whole file under it ends inside the longest class anyway)
BASE = Path(tempfile.gettempdir()) / "scdash-tests"
KEEP_DAYS = 7

# Seconds, used before a file or class has a record of its own: the order of the first run, and
# which files are split then. Taken from the record of a run at -j 10 on this PC (2026-11-30, the
# game not running, other test runs going) [seen]; test_terminal_switch.py had not landed then, and
# its figure is a guess.
ESTIMATE = {
    "test_page_browser.py": 775, "test_page_rig.py": 380, "test_page_terminal.py": 310,
    "test_window_game.py": 110, "test_open.py": 100, "test_terminal_service.py": 85, "test_cli.py": 85,
    "test_task.py": 75, "test_readouts_service.py": 70, "test_terminal_switch.py": 60, "test_wiring.py": 60,
    "test_window_key.py": 45, "test_telemetry.py": 35, "test_actions_step.py": 30, "test_replay.py": 30,
    "test_server.py": 25, "test_run_parallel.py": 25, "test_terminal.py": 20, "test_service.py": 15,
    # the longest classes
    "test_page_browser.py::test_page_browser.FrameInTheBrowser": 225,
    "test_page_rig.py::test_page_rig.ActionsInTheBrowser": 195,
    "test_page_browser.py::test_page_browser.LightLookInTheBrowser": 165,
    "test_page_browser.py::test_page_browser.ReadoutsInTheBrowser": 130,
    "test_page_rig.py::test_page_rig.RigInAFrame": 90,
    "test_page_rig.py::test_page_rig.RigInTheBrowser": 70,
    "test_open.py::test_open.Opening": 70,
    "test_page_browser.py::test_page_browser.SettingsInTheBrowser": 65,
    "test_page_terminal.py::test_page_terminal.Access": 50,
    "test_page_browser.py::test_page_browser.PageInTheBrowser": 50,
}
OTHER_FILE = 5.0                  # the estimate for any other file
LOUD = "***"                      # a log line that starts with this is repeated at the end of the summary
LOUD_MAX = 40                     # at most this many such lines in all; the rest are counted
LOUD_WIDTH = 300                  # characters of each

# Run in a child process: loads each named file as discover does and prints, per file, its classes
# (module.qualname) with their test counts, in the order discover runs them.
LISTER = r"""
import json, sys, unittest
def leaves(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from leaves(t)
        else:
            yield t
out = {}
for name in sys.argv[2:]:
    classes, where = [], {}
    for t in leaves(unittest.TestLoader().discover(sys.argv[1], pattern=name)):
        key = type(t).__module__ + "." + type(t).__qualname__
        if key not in where:
            where[key] = len(classes)
            classes.append([key, 0])
        classes[where[key]][1] += 1
    out[name] = classes
sys.stdout.write("\n@@UNITS@@" + json.dumps(out) + "\n")
"""

IS_WINDOWS = os.name == "nt"


def say(*parts):
    print(*parts, flush=True)               # each line at once, also when the console is a file
BAR_EQ, BAR_DASH = "=" * 70, "-" * 70


# ---------------------------------------------------------------------------------- Windows calls
class _Win:
    """The runner's job object and the counters it reports (CPU, memory). All of it is optional:
    a call that fails leaves the run going, and the run says what it could not do."""

    def __init__(self):
        from ctypes import wintypes as w
        self.w = w
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = w.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
        k.SetInformationJobObject.restype = w.BOOL
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        k.QueryInformationJobObject.restype = w.BOOL
        k.QueryInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]
        k.AssignProcessToJobObject.restype = w.BOOL
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.GetCurrentProcess.restype = w.HANDLE
        k.CloseHandle.argtypes = [w.HANDLE]
        k.GetSystemTimes.restype = w.BOOL
        k.GetSystemTimes.argtypes = [ctypes.POINTER(ctypes.c_uint64)] * 3
        k.CreateToolhelp32Snapshot.restype = w.HANDLE
        k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
        k.GlobalMemoryStatusEx.restype = w.BOOL

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        class Accounting(ctypes.Structure):
            _fields_ = [("TotalUserTime", ctypes.c_int64), ("TotalKernelTime", ctypes.c_int64),
                        ("ThisPeriodTotalUserTime", ctypes.c_int64), ("ThisPeriodTotalKernelTime", ctypes.c_int64),
                        ("TotalPageFaultCount", w.DWORD), ("TotalProcesses", w.DWORD),
                        ("ActiveProcesses", w.DWORD), ("TotalTerminatedProcesses", w.DWORD)]

        class Memory(ctypes.Structure):
            _fields_ = [("dwLength", w.DWORD), ("dwMemoryLoad", w.DWORD), ("ullTotalPhys", ctypes.c_uint64),
                        ("ullAvailPhys", ctypes.c_uint64), ("ullTotalPageFile", ctypes.c_uint64),
                        ("ullAvailPageFile", ctypes.c_uint64), ("ullTotalVirtual", ctypes.c_uint64),
                        ("ullAvailVirtual", ctypes.c_uint64), ("ullAvailExtendedVirtual", ctypes.c_uint64)]

        class Entry(ctypes.Structure):
            _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("th32ProcessID", w.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", w.DWORD), ("cntThreads", w.DWORD),
                        ("th32ParentProcessID", w.DWORD), ("pcPriClassBase", ctypes.c_long),
                        ("dwFlags", w.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
        self.Extended, self.Accounting, self.Memory, self.Entry = Extended, Accounting, Memory, Entry
        for f in (k.Process32FirstW, k.Process32NextW):
            f.restype = w.BOOL
            f.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]
        self.job = None

    def contain(self):
        """Put the runner in a job of its own that ends every process in it when the runner's handle
        closes (KILL_ON_JOB_CLOSE; breakaway not allowed; the handle is not inheritable). Returns
        "on" or why not."""
        k = self.k
        job = k.CreateJobObjectW(None, None)
        if not job:
            return "CreateJobObject failed (%d)" % ctypes.get_last_error()
        info = self.Extended()
        info.Basic.LimitFlags = 0x2000                      # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            k.CloseHandle(job)
            return "SetInformationJobObject failed (%d)" % ctypes.get_last_error()
        if not k.AssignProcessToJobObject(job, k.GetCurrentProcess()):
            k.CloseHandle(job)
            return "AssignProcessToJobObject failed (%d)" % ctypes.get_last_error()
        self.job = job
        return "on"

    def _query(self, cls, struct):
        out = struct()
        if self.job is None or not self.k.QueryInformationJobObject(self.job, cls, ctypes.byref(out),
                                                                    ctypes.sizeof(out), None):
            return None
        return out

    def job_cpu_and_peak(self):
        """CPU seconds used by every process the job has held, and the peak memory committed by the
        job's processes together (bytes), or (None, None)."""
        acc, ext = self._query(1, self.Accounting), self._query(9, self.Extended)
        cpu = (acc.TotalUserTime + acc.TotalKernelTime) / 1e7 if acc else None
        return cpu, (ext.PeakJobMemoryUsed if ext else None)

    def job_active(self):
        acc = self._query(1, self.Accounting)
        return acc.ActiveProcesses if acc else None

    def job_pids(self):
        w, room = self.w, 4096

        class Ids(ctypes.Structure):
            _fields_ = [("Assigned", w.DWORD), ("InList", w.DWORD), ("Ids", ctypes.c_size_t * room)]
        ids = self._query(3, Ids)
        return None if ids is None else [ids.Ids[i] for i in range(min(ids.InList, room))]

    def system_times(self):
        idle, kernel, user = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
        if not self.k.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        return idle.value, kernel.value + user.value       # kernel time includes idle time

    def memory(self):
        """(total, available) physical memory in bytes, or None."""
        m = self.Memory()
        m.dwLength = ctypes.sizeof(m)
        if not self.k.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        return m.ullTotalPhys, m.ullAvailPhys

    def process_names(self):
        """{pid: exe name} from a snapshot (names only; nothing is opened or ended)."""
        snap = self.k.CreateToolhelp32Snapshot(2, 0)        # TH32CS_SNAPPROCESS
        names = {}
        if not snap or snap == self.w.HANDLE(-1).value:
            return names
        try:
            e = self.Entry()
            e.dwSize = ctypes.sizeof(e)
            ok = self.k.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                names[e.th32ProcessID] = e.szExeFile
                ok = self.k.Process32NextW(snap, ctypes.byref(e))
        finally:
            self.k.CloseHandle(snap)
        return names


class Sampler:
    """System CPU and memory, read about once a second while the run goes."""

    def __init__(self, win):
        self.win, self.last, self.busy = win, None, []
        self.min_avail = self.total = None
        self.peak_active = 0
        self.next = 0.0

    def sample(self, now):
        if self.win is None or now < self.next:
            return
        self.next = now + 1.0
        t = self.win.system_times()
        if t and self.last and t[1] > self.last[1]:
            self.busy.append(1.0 - (t[0] - self.last[0]) / (t[1] - self.last[1]))
        self.last = t
        m = self.win.memory()
        if m:
            self.total = m[0]
            self.min_avail = m[1] if self.min_avail is None else min(self.min_avail, m[1])
        active = self.win.job_active()
        if active:
            self.peak_active = max(self.peak_active, active)


# ------------------------------------------------------------------------------- units and timings
class Unit:
    def __init__(self, file, cls=None, expected=0, estimate=OTHER_FILE):
        self.file, self.cls, self.expected, self.estimate = file, cls, expected, estimate
        self.key = file if cls is None else "%s::%s" % (file, cls)
        if cls is None:
            self.label = file
        else:
            mod, _, name = cls.rpartition(".")
            self.label = "%s %s" % (file, name if mod == file[:-3] else cls)
        self.proc = self.log = self.started = None
        self.seconds = 0.0
        self.outcome = None         # "ok", "failed", "killed", "nostart", "nosummary", "interrupted"
        self.result = {}            # unittest's figures: ran, failures, errors, skipped, ...
        self.note = ""
        self.loud = []              # its log's lines that start with LOUD, read when it finishes

    def argv(self):
        a = [sys.executable, "-u", "-m", "unittest", "discover", "-v", "-s", "dashboard/tests", "-p", self.file]
        if self.cls is not None:
            a += ["-k", self.cls + ".*"]
        return a


def _seconds(table):
    """What a record's table holds that can be used: each name with a finite number of 0 or more. A
    string or a null there crashed every run, in every tree sharing the record, until the file was
    deleted (T113's review, finding 1); what is left out is dropped at the next save."""
    out = {}
    if isinstance(table, dict):
        for k, v in table.items():
            if not isinstance(k, str) or not isinstance(v, (int, float)) or isinstance(v, bool):
                continue
            try:
                f = float(v)                     # a JSON integer of 309 digits or more: OverflowError (T143)
            except (OverflowError, ValueError):
                continue
            if math.isfinite(f) and f >= 0:
                out[k] = f
    return out


def load_timings(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        data = {}
    return {"files": _seconds(data.get("files")), "units": _seconds(data.get("units"))}


def save_timings(path, units):
    """Merge this run's times into the record (read again first: another run may have written). Only
    units that reached unittest's summary count: one ended early (killed, crashed, interrupted) would
    record a short time, and its file could stop being split (seen 2026-11-30)."""
    done = [u for u in units if u.outcome in ("ok", "failed")]
    if not done:
        return
    path = Path(path)
    data = load_timings(path)
    for u in done:
        data["units"][u.key] = round(u.seconds, 1)
    by_file = {}
    for u in units:
        by_file.setdefault(u.file, []).append(u)
    for f, us in by_file.items():
        if all(u in done for u in us):
            data["files"][f] = round(sum(u.seconds for u in us), 1)
    data["version"] = 1
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".timings-", dir=str(path.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        for _ in range(20):
            try:
                os.replace(tmp, str(path))
                return
            except PermissionError:          # another run reading it at that moment
                time.sleep(0.1)
        os.unlink(tmp)
    except OSError as e:
        print("[run_parallel: the timing record was not saved: %s]" % e)


def list_classes(files):
    """{file: [[module.Class, tests], ...]} from a child process, or raises RuntimeError."""
    p = subprocess.run([sys.executable, "-c", LISTER, "dashboard/tests"] + files, cwd=str(ROOT),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300)
    marker = p.stdout.rfind("@@UNITS@@")
    if p.returncode != 0 or marker < 0:
        raise RuntimeError("listing the tests failed (exit %d):\n%s" % (p.returncode, (p.stderr or "")[-3000:]))
    return json.loads(p.stdout[marker + len("@@UNITS@@"):].strip())


def plan(pattern, timings, split_above):
    """`pattern`: one file pattern, or a list of them (`-p` given more than once): a file matching any."""
    pats = [pattern] if isinstance(pattern, str) else list(pattern)
    files = sorted(p.name for p in TESTS.glob("*.py") if any(fnmatch.fnmatch(p.name, x) for x in pats))
    if not files:
        return [], 0
    listing = list_classes(files)
    units, loaded = [], 0
    for f in files:
        classes = listing.get(f, [])
        n = sum(c for _, c in classes)
        if n == 0:                       # a helper module that matches the pattern (test_service_helpers)
            continue
        loaded += n
        est = timings["files"].get(f, ESTIMATE.get(f, OTHER_FILE))
        split = split_above is not None and est >= split_above
        importable = all(not k.startswith("unittest.") for k, _ in classes)
        if split and len(classes) > 1 and importable:
            for k, c in classes:
                u = Unit(f, k, c)
                u.estimate = timings["units"].get(u.key, ESTIMATE.get(u.key, est * c / max(n, 1)))
                units.append(u)
        else:
            u = Unit(f, None, n)
            u.estimate = timings["units"].get(u.key, est)
            units.append(u)
    units.sort(key=lambda u: -u.estimate)
    return units, loaded


# ------------------------------------------------------------------------------ reading a unit log
RAN = re.compile(r"^Ran (\d+) tests? in ([\d.]+)s\s*$", re.M)
VERDICT = re.compile(r"^(OK|FAILED|NO TESTS RAN)(?: \(([^)]*)\))?\s*$", re.M)
HEADER = re.compile(r"^(FAIL|ERROR|UNEXPECTED SUCCESS): ")
FIELDS = ("failures", "errors", "skipped", "expected failures", "unexpected successes")


def read_log(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def parse(text):
    """unittest's figures from a log ({} when its summary is missing) and its error blocks."""
    runs = list(RAN.finditer(text))
    if not runs:
        return {}, ""
    ran = runs[-1]
    result = {"ran": int(ran.group(1))}
    v = VERDICT.search(text, ran.end())
    if not v:
        return {}, ""
    result["verdict"] = v.group(1)
    for part in (v.group(2) or "").split(","):
        name, _, num = part.strip().partition("=")
        if name in FIELDS and num.isdigit():
            result[name] = int(num)
    lines = text[:ran.start()].splitlines()
    start = next((i for i in range(len(lines) - 1) if lines[i] == BAR_EQ and HEADER.match(lines[i + 1])), None)
    end = len(lines)
    while end > 0 and lines[end - 1].strip() == "":
        end -= 1
    if end > 0 and lines[end - 1] == BAR_DASH:
        end -= 1
    blocks = "\n".join(lines[start:end]).rstrip() if start is not None else ""
    return result, blocks


def loud_lines(text):
    """The lines of a log that start with LOUD (***), each cut to LOUD_WIDTH: what a test prints for
    the person reading the run (test_privacy: its log tests skip, and why), which the console would
    otherwise never show, since it carries no unit's own output (T368's review, finding F1)."""
    return [line.rstrip()[:LOUD_WIDTH] for line in text.splitlines() if line.startswith(LOUD)]


def last_line(text):
    for line in reversed(text.splitlines()):
        if line.strip():
            return line.strip()[:200]
    return "(empty log)"


# ------------------------------------------------------------------------------------------- run
def describe(u):
    r = u.result
    if u.outcome == "ok":
        extra = ", ".join("%s=%d" % (f, r[f]) for f in FIELDS if r.get(f))
        return "OK" + (" (%s)" % extra if extra else "")
    if u.outcome == "failed":
        bad = ", ".join("%s=%d" % (f, r[f]) for f in FIELDS[:2] + FIELDS[4:] if r.get(f))
        return "FAILED (%s)" % (bad or ("exit %d" % u.proc.returncode))
    return {"killed": "KILLED at the limit", "nostart": "COULD NOT START", "nosummary": "NO SUMMARY",
            "interrupted": "ENDED (interrupted)"}[u.outcome] + (": " + u.note if u.note else "")


def finish(u, now):
    u.seconds = now - u.started
    text = read_log(u.log)
    u.result, u.blocks = parse(text)
    u.loud = loud_lines(text)
    code = u.proc.returncode
    if u.outcome == "killed":
        u.note = "cut after %.0f s; last line of its log: %s" % (u.seconds, last_line(text))
    elif not u.result:
        u.outcome = "nosummary"
        u.note = "exit %d; last line of its log: %s" % (code, last_line(text))
    elif u.result["verdict"] == "OK" and code == 0:
        u.outcome = "ok"
    else:
        u.outcome = "failed"
        if u.result["verdict"] == "OK":          # unittest said OK, the process did not
            u.note = "exit %d after unittest's OK" % code


def kill(u):
    """End a unit's process through its handle; its own job then ends what it started."""
    try:
        u.proc.kill()
    except OSError:
        pass
    try:
        u.proc.wait(15)
    except subprocess.TimeoutExpired:
        u.note = "still running 15 s after it was ended"


def run(units, jobs, limit_s, logs, sampler, out=say):
    queue, running, done = list(units), [], []
    total = len(units)
    width = max([len(u.label) for u in units] + [20])
    try:
        while queue or running:
            now = time.monotonic()
            while queue and len(running) < jobs:
                u = queue.pop(0)
                u.log = logs / (u.key.replace("::", "__") + ".log")
                u.started = time.monotonic()
                try:
                    with open(u.log, "wb") as fh:
                        u.proc = subprocess.Popen(u.argv(), cwd=str(ROOT), stdin=subprocess.DEVNULL,
                                                  stdout=fh, stderr=subprocess.STDOUT)
                    running.append(u)
                except OSError as e:
                    u.outcome, u.note = "nostart", str(e)
                    done.append(u)
                    out("%3d/%d  %7.1f s  %-*s  %4s tests  %s" % (len(done), total, 0.0, width, u.label, "-", describe(u)))
            for u in list(running):
                if u.proc.poll() is None:
                    if now - u.started > limit_s:
                        out("[run_parallel: %s passed the %g min limit; ending it]" % (u.label, limit_s / 60))
                        u.outcome = "killed"
                        kill(u)
                    else:
                        continue
                u.ended = time.monotonic()
                done.append(u)                       # counted from here: a Ctrl+C inside finish() cannot drop it
                running.remove(u)
                finish(u, u.ended)
                out("%3d/%d  %7.1f s  %-*s  %4s tests  %s" % (len(done), total, u.seconds, width, u.label,
                                                            u.result.get("ran", "-"), describe(u)))
            sampler.sample(now)
            time.sleep(0.2)
    except KeyboardInterrupt:
        end_running(running, done, out)
        return done, True
    return done, False


def uninterrupted(fn):
    """fn() run to its end: a Ctrl+C or Ctrl+Break during it starts it again, so fn must be safe to
    run again from the top."""
    while True:
        try:
            return fn()
        except KeyboardInterrupt:
            continue


def end_running(running, done, out=say):
    """Ctrl+C or Ctrl+Break during the run: every running unit ended through its handle, each counted
    once, and a unit whose process had ended but whose finish() the Ctrl+C cut short finished from its
    log. A second Ctrl+C here does not stop the ending (T113's review, finding 2: it escaped as a
    traceback, exit 0xC000013A, with units still running): the work starts again where it stands,
    and the run then returns its counts as after one."""
    said = []

    def end_all():
        if not said:
            said.append(True)
            out("\n[run_parallel: interrupted; ending the %d running units]" % len(running))
        for u in running:
            if u.outcome != "interrupted" or u.proc.poll() is None:
                u.outcome = "interrupted"
                kill(u)
                u.seconds = time.monotonic() - u.started
                out("  ended %s after %.1f s" % (u.label, u.seconds))
            if u not in done:
                done.append(u)
        for u in done:
            if u.outcome is None:                    # ended, and counted, before its finish() was cut short
                finish(u, getattr(u, "ended", None) or time.monotonic())
    uninterrupted(end_all)


def summary(units, done, interrupted, wall, jobs, logs, win, sampler, job_state, out=say):
    bad = [u for u in done if u.outcome != "ok"]
    for u in bad:
        out("\n" + BAR_EQ)
        out("%s: %s   (log: %s)" % (u.label, describe(u), u.log))
        if getattr(u, "blocks", ""):
            out(u.blocks)
    tot = dict((f, sum(u.result.get(f, 0) for u in done)) for f in ("ran",) + FIELDS)
    unfinished = sum(1 for u in done if u.outcome in ("killed", "nostart", "nosummary"))
    out("\n" + BAR_DASH)
    out("Ran %d tests in %.3fs\n" % (tot["ran"], wall))
    parts = ["%s=%d" % (f, tot[f]) for f in FIELDS if tot[f]]
    if unfinished:
        parts.append("units not finished=%d" % unfinished)
    failed = bool(bad) or interrupted
    if not failed:
        out("OK" + (" (%s)" % ", ".join(parts) if parts else ""))
    else:
        if interrupted:
            parts.append("interrupted: units ended=%d, not started=%d"
                         % (sum(1 for u in done if u.outcome == "interrupted"), len(units) - len(done)))
        out("FAILED (%s)" % ", ".join(parts))
    own = sum(u.seconds for u in done)
    out("\nwall time %.1f s (%.1f min) at -j %d; %d units, their own times add up to %.1f s"
        % (wall, wall / 60, jobs, len(done), own))
    if win is not None:
        cpu, peak = win.job_cpu_and_peak()
        bits = []
        if cpu is not None:
            bits.append("CPU %.1f s (%.1f cores on average)" % (cpu, cpu / max(wall, 0.001)))
        if peak:
            bits.append("peak memory committed by its processes %.2f GB" % (peak / 2 ** 30))
        if sampler.peak_active:
            bits.append("at most %d processes at once" % sampler.peak_active)
        if bits:
            out("the run used: " + "; ".join(bits))
        if sampler.busy:
            hot = sum(1 for b in sampler.busy if b >= 0.95) / len(sampler.busy)
            out("the whole PC: CPU busy %.0f%% on average, at 95%% or more in %.0f%% of the seconds"
                % (100 * sum(sampler.busy) / len(sampler.busy), 100 * hot)
                + ("; least memory available %.1f of %.1f GB" % (sampler.min_avail / 2 ** 30, sampler.total / 2 ** 30)
                   if sampler.min_avail is not None else ""))
    if job_state != "on":
        out("[run_parallel: no job object (%s): a killed run can leave processes behind]" % job_state)
    out("logs: %s" % logs)
    loud = [(u.label, line) for u in sorted(done, key=lambda u: u.label) for line in u.loud]
    if loud:                                     # last, so a test's word to the reader is not lost (T368)
        out("\nsaid by the tests (each line of a unit's log that starts with %s):" % LOUD)
        for label, line in loud[:LOUD_MAX]:
            out("  %s: %s" % (label, line))
        if len(loud) > LOUD_MAX:
            out("  and %d more such lines: see the logs" % (len(loud) - LOUD_MAX))
    return failed


def leftovers(win, out=say):
    """Processes still in the runner's job after every unit ended (the job ends them when the runner
    exits; a test process's own job should have ended them already)."""
    if win is None or win.job is None:
        return
    me = os.getpid()
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        pids = win.job_pids()
        if pids is None or pids == [me]:
            return
        time.sleep(0.5)
    names = win.process_names()
    left = ["%d %s" % (p, names.get(p, "?")) for p in (win.job_pids() or []) if p != me]
    if left:
        out("[run_parallel: still in the run's job after every unit ended, ended with the runner: %s]" % ", ".join(left))


def guard_start(out=say):
    """With real-browser tests on, on Windows: the guard of tools/headless.py (this repo's, through
    browser_gate.helper()) and its state, said in one line before the first unit. (None, None)
    otherwise, or when the helper cannot be loaded (said: the browser tests will error)."""
    if not (browser_gate.enabled() and sys.platform == "win32"):
        return None, None
    helper = browser_gate.helper()
    if helper is None:
        out("[test-browser guard: tools/headless.py could not be loaded, so every real-browser test will error]")
        return None, None
    st = helper.status()
    out(guard_said(st))
    return helper, st


def _count(st):
    acc = st.get("account")
    return "unreadable" if acc is None else "%d%s" % (acc["bad"], ", LOCKED" if acc.get("locked") else "")


def guard_said(st):
    """One console line from headless.status(): the count, the latch, the proof, the state folder."""
    proof = st.get("proof")
    return ("[test-browser guard (tools/headless.py): bad-password count %s; latch %s; proof %s; state folder %s]"
            % (_count(st), "none" if st.get("latch") is None else "SET (%s)" % st["latch"]["path"],
               "none" if not proof else (proof.get("fresh_why_not") or "fresh"), st.get("state_dir")))


def guard_end(before, after, out=say):
    """The summary's guard lines: the count before and after, and the latch. Returns True when the run
    fails: the latch is set at the end, and then the last lines say what to do (T350 plan, §10)."""
    latch = after.get("latch")
    out("[test-browser guard: bad-password count before %s, after %s; latch %s]"
        % (_count(before), _count(after), "none" if latch is None else "SET"))
    if latch is None:
        return False
    out("[run_parallel: the run FAILED: the test-browser guard's latch is set: %s]" % latch["path"])
    out("  " + " ".join(str(latch.get("text", "")).split()))
    out("  Stop all browser work: start nothing that opens a browser, this suite included.")
    out("  Tell your lead, with the latch's text above and the output of: python tools/headless.py status")
    out("  Do not delete the latch: only the user's word removes it.")
    return True


def prune(base):
    cutoff = time.time() - KEEP_DAYS * 86400
    try:
        for p in base.glob("run-*"):
            if p.is_dir() and p.stat().st_mtime < cutoff:
                shutil.rmtree(p, ignore_errors=True)
    except OSError:
        pass


def main(argv=None):
    """The command line. A Ctrl+C or Ctrl+Break anywhere outside the run of the units (the listing of
    the tests, the set-up, the summary) exits 130 with one line, not a traceback (T113's review,
    finding 2); during the run, `run` ends the units first."""
    try:
        return _main(argv)
    except KeyboardInterrupt:
        try:
            say("\n[run_parallel: interrupted]")
        except KeyboardInterrupt:
            pass
        return 130


def _main(argv=None):
    ap = argparse.ArgumentParser(description="Run the dashboard's tests in parallel, longest first.")
    ap.add_argument("-j", "--jobs", type=int, default=JOBS, help="units at once (default %d)" % JOBS)
    ap.add_argument("-p", "--pattern", action="append",
                    help="test files (default test_*.py); give it more than once for several patterns")
    ap.add_argument("--serial", action="store_true", help="the same units one at a time")
    ap.add_argument("--limit", type=float, default=LIMIT_MINUTES, help="minutes per unit (default %g)" % LIMIT_MINUTES)
    ap.add_argument("--split-above", type=float, default=SPLIT_ABOVE,
                    help="split a file into classes when its last run took this many seconds (default %g)" % SPLIT_ABOVE)
    ap.add_argument("--no-split", action="store_true", help="whole files only")
    ap.add_argument("--logs", help="the folder for the units' logs (default: a new one under %s)" % BASE)
    ap.add_argument("--timings", default=str(BASE / "timings.json"), help="the timing record")
    ap.add_argument("--list", action="store_true", help="print the units in their order and stop")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # a log's text in a code page that lacks it: escaped, not a crash
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass
    jobs = 1 if a.serial else a.jobs
    if jobs < 1 or a.limit <= 0:
        ap.error("-j and --limit must be positive")
    split_above = None if a.no_split else a.split_above

    win, job_state = None, "not Windows"
    if IS_WINDOWS:
        try:
            win = _Win()
            job_state = win.contain()
        except (OSError, AttributeError) as e:
            win, job_state = None, str(e)
        if hasattr(signal, "SIGBREAK"):          # Ctrl+Break: the same as Ctrl+C
            signal.signal(signal.SIGBREAK, signal.default_int_handler)

    patterns = a.pattern or ["test_*.py"]
    timings = load_timings(a.timings)
    try:
        units, loaded = plan(patterns, timings, split_above)
    except KeyboardInterrupt:                # the listing's child is ended by subprocess.run, through its handle
        say("\n[run_parallel: interrupted while listing the tests; nothing ran]")
        return 130
    except (RuntimeError, subprocess.TimeoutExpired, ValueError) as e:
        print("[run_parallel: %s]" % e)
        return 1
    if not units:
        print("[run_parallel: no tests in the files matching %s in %s]" % (", ".join(map(repr, patterns)), TESTS))
        return 1
    files = len({u.file for u in units})
    split = len({u.file for u in units if u.cls})
    if a.list:
        for u in units:
            print("%8.1f s  %4d tests  %s" % (u.estimate, u.expected, u.label))
        print("%d units from %d files (%d split into classes), %d tests loaded" % (len(units), files, split, loaded))
        return 0

    BASE.mkdir(parents=True, exist_ok=True)
    prune(BASE)
    logs = Path(a.logs) if a.logs else BASE / ("run-%s-%d" % (time.strftime("%Y%m%d-%H%M%S"), os.getpid()))
    logs.mkdir(parents=True, exist_ok=True)
    print("%d units from %d files (%d split into classes), %d tests loaded, -j %d, limit %g min per unit"
          % (len(units), files, split, loaded, jobs, a.limit))
    say("logs: %s" % logs)
    say(browser_gate.status())
    guard, guard_before = guard_start()         # tools/headless.py's state, with real-browser tests on (T350)
    # Every browser start the tripwire refuses, in any process of the run, adds a line here; any line
    # fails the run, so a refusal that a child process swallowed is still seen (T347).
    refused_file = logs / "browser-refusals.txt"
    try:
        refused_file.unlink()                 # a --logs folder used before: only this run's lines count
    except FileNotFoundError:
        pass
    before = os.environ.get(browser_gate.REFUSALS_ENV)
    os.environ[browser_gate.REFUSALS_ENV] = str(refused_file)

    sampler = Sampler(win)
    t0 = time.monotonic()
    try:
        done, interrupted = run(units, jobs, a.limit * 60, logs, sampler)
    finally:
        if before is None:
            os.environ.pop(browser_gate.REFUSALS_ENV, None)
        else:
            os.environ[browser_gate.REFUSALS_ENV] = before
    wall = time.monotonic() - t0
    try:
        if not interrupted:
            leftovers(win)
        save_timings(a.timings, units)        # every planned unit: a file counts only when all of it ran
        failed = summary(units, done, interrupted, wall, jobs, logs, win, sampler, job_state)
        refused = browser_gate.refusals(refused_file)
        if refused:
            say("[run_parallel: the run FAILED: %d browser start%s refused (T347): a launch to gate with "
                "@browser_gate.real_browser, or a stand-in carrying a browser's name]" % (len(refused), "" if len(refused) == 1 else "s"))
            for line in refused:
                say("  " + line)
            failed = True
        loaded_ran = sum(u.result.get("ran", 0) for u in done)
        if not interrupted and loaded_ran != loaded:
            say("[run_parallel: %d of the %d tests loaded ran: set-ups that skipped or failed, or units that"
                  " did not finish, account for the rest]" % (loaded_ran, loaded))
        if guard is not None:                 # last, so a latch's instructions are the run's last lines
            failed = guard_end(guard_before, guard.status()) or failed
    except KeyboardInterrupt:
        return 130
    return 130 if interrupted else (1 if failed else 0)


if __name__ == "__main__":
    sys.exit(main())
