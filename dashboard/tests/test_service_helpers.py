"""Helpers for the service, server, command-line and replay tests (no tests of its own).

Nothing here touches the real dashboard/data/, the real port or the real Game.log: every test
instance gets a temporary data folder, a free port, a log of its own, and a process name to
watch that no real program has.

Nothing here ends a process by its number: the tests run while the user plays, and a number can
belong to someone else by the time it is used. A process a test started itself is ended through
the Popen object it holds (the handle it was created with); an instance started with the `start`
command is stopped through its own shutdown endpoint, with a bounded wait; anything that will not
stop fails the test and names its pid.

A run that is killed runs none of that (no tearDown, no cleanup, no atexit), so on Windows the run
also holds a job object (`contain_the_run`, done on import): every process the run starts is in it,
and the system ends them all when the run's handle to the job closes, which happens when the run
ends, killed or not. Set SCDASH_TEST_NO_JOB=1 to run without it (then `start` and `open` really
launch out of the caller's job, and a killed run can leave their processes behind).

The job cannot hold what the Task Scheduler starts [verify; from T014's review]: the scheduler's
own service starts a task's program, not this run. So no test may go through the real scheduler:
scdash_testlib sets SCDASH_SCHTASKS to "refuse" on import, and `start` through the logon task
(stage 4) is tested only with a stand-in scheduler that starts the instance as its own child,
inside this job (test_task.py)."""
import ctypes
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import scdash_testlib as lib
from scdash import config, service, winutil

REPO = lib.DASHBOARD.parent
SCRIPT = lib.DASHBOARD / "scdash.py"
TERMINAL_HOST = lib.TESTS / "terminal_host.py"   # stage 4b-B: an instance with the terminal's lead (Instance.spawn)
RUN_A = lib.sample_path("run_a.log")          # the afternoon of 2026-11-26, sanitized
NO_JOB = "SCDASH_TEST_NO_JOB"


# ---------------------------------------------------------------------------- the run's job object
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


def _job_structs():
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class Io(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                    "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class Extended(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Io), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]
    return Extended


def _kernel32():
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.restype = wintypes.BOOL
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.restype = wintypes.BOOL
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.IsProcessInJob.restype = wintypes.BOOL
    k.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.QueryInformationJobObject.restype = wintypes.BOOL
    k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.c_void_p]
    return k


JOB = None                 # the run's job handle, held (never closed) until the run ends
JOB_STATE = "not tried"    # "on", "off" (SCDASH_TEST_NO_JOB), "not Windows", or why it failed


def contain_the_run():
    """Put this test run in a job object of its own that ends every process in it when the run's
    last handle to it closes: at the run's end, or when the run is killed (TerminateProcess runs no
    tearDown, cleanup or atexit, and Windows does not end a process's children with it). Breakaway is
    not allowed, so `start` and `open`, which ask for it first (service.launch_background,
    window.launch), take their fallback and stay in the job; test_cli.Breakaway keeps that first
    attempt tested. Only processes this run starts from now on are in it, and nothing is ended by its
    number. The handle is not inheritable, so a child cannot keep the job alive. Nested in a job the
    run is already in, which Windows allows from 8 on. Called once, on import; returns JOB_STATE."""
    global JOB, JOB_STATE
    if JOB is not None or JOB_STATE != "not tried":
        return JOB_STATE
    if os.environ.get(NO_JOB) == "1":
        JOB_STATE = "off"
        return JOB_STATE
    if not winutil.IS_WINDOWS:
        JOB_STATE = "not Windows"
        return JOB_STATE
    k = _kernel32()
    job = k.CreateJobObjectW(None, None)
    if not job:
        JOB_STATE = "CreateJobObject failed (%d)" % ctypes.get_last_error()
        return JOB_STATE
    info = _job_structs()()
    info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not k.SetInformationJobObject(job, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info),
                                     ctypes.sizeof(info)):
        JOB_STATE = "SetInformationJobObject failed (%d)" % ctypes.get_last_error()
        k.CloseHandle(job)
        return JOB_STATE
    if not k.AssignProcessToJobObject(job, k.GetCurrentProcess()):
        JOB_STATE = "AssignProcessToJobObject failed (%d)" % ctypes.get_last_error()
        k.CloseHandle(job)
        return JOB_STATE
    JOB, JOB_STATE = job, "on"
    return JOB_STATE


def in_the_job(proc_handle):
    """Is the process behind this handle (a Popen object's `_handle`, or the run's own) in the run's job?"""
    from ctypes import wintypes
    if JOB is None:
        return False
    k = _kernel32()
    out = wintypes.BOOL()
    if not k.IsProcessInJob(proc_handle, JOB, ctypes.byref(out)):
        raise OSError(ctypes.get_last_error(), "IsProcessInJob failed")
    return bool(out.value)


def job_pids():
    """The process ids in the run's job now, the run's own included (read from the job, no handle to
    any process), or None without the job."""
    from ctypes import wintypes
    if JOB is None:
        return None
    room = 256

    class Ids(ctypes.Structure):
        _fields_ = [("Assigned", wintypes.DWORD), ("InList", wintypes.DWORD), ("Ids", ctypes.c_size_t * room)]
    ids = Ids()
    if not _kernel32().QueryInformationJobObject(JOB, 3, ctypes.byref(ids), ctypes.sizeof(ids), None):  # basic process id list
        raise OSError(ctypes.get_last_error(), "QueryInformationJobObject failed")
    return [ids.Ids[i] for i in range(min(ids.InList, room))]


def assert_only_the_run_left(seconds=15.0):
    """For a module's tearDownModule: every process its tests started has ended, so the run's job
    holds the run alone again. A clean-up left out (an addCleanup that is missing) then fails here
    instead of being covered without a word by the job at the run's end; the error names what is
    left. Waits up to `seconds` for processes that are ending (a stopped instance lets go of its
    lock a moment before it exits). Does nothing without the job."""
    if JOB is None:
        return
    me = os.getpid()
    if wait_until(lambda: job_pids() == [me], seconds, 0.2):
        return
    names = dict((p, n) for p, n in winutil.process_list())
    left = ["%d %s" % (p, names.get(p, "?")) for p in job_pids() if p != me]
    raise AssertionError("still running in the run's job after its tests: %s (a clean-up is missing)" % ", ".join(left))


if contain_the_run() not in ("on", "off", "not Windows"):
    sys.stderr.write("\n[test_service_helpers: no job object for this run (%s): a killed run can leave the "
                     "processes it started running]\n" % JOB_STATE)

# The actions list's start-up step (scdash/actions.py) runs the real builder on the real Data.p4k
# unless SCDASH_ACTIONS says otherwise, and every test instance's game folder is the real install.
# So the run itself has `off`, and so has every process it starts: `cli()` and `Instance.spawn()`
# set it in their child's environment, and any other start inherits it from here. A test of the
# step names the stand-in instead (tests/actions_standin.py), in its own process or through the
# `actions` argument of those two.
ACTIONS_ENV = "SCDASH_ACTIONS"
ACTIONS_STANDIN = Path(__file__).resolve().parent / "actions_standin.py"

# The price table of every instance `Instance.spawn` starts (T368): tests/prices_fixture.json, through
# SCDASH_TEST_PRICES (refdata.PRICES_ENV), unless the caller's `env` names the variable itself. A service
# reads prices from the checkout's git-ignored data/reference/prices.json, not from its own data folder, so
# before this a browser scene drew this PC's prices in the main checkout and none in a worktree or a fresh
# clone. Only spawned instances get it: tests in this process that build RefData() still read the
# checkout's file (test_catalog's real-table tests want it).
PRICES_ENV = "SCDASH_TEST_PRICES"
TEST_PRICES = Path(__file__).resolve().parent / "prices_fixture.json"
os.environ[ACTIONS_ENV] = "off"


def free_port():
    """A port nothing listens on now (never the live or replay default)."""
    for _ in range(20):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        if port not in (config.PORT, config.REPLAY_PORT):
            return port
    raise RuntimeError("no free port")


def wait_until(fn, timeout=10.0, step=0.05):
    end = time.monotonic() + timeout
    while True:
        v = fn()
        if v or time.monotonic() >= end:
            return v
        time.sleep(step)


def raw_request(port, data, timeout=5.0):
    """Send raw bytes, return (status, {header: value}, body bytes). Gives up after `timeout`
    seconds in all, so a server that keeps a connection open (an event stream) cannot hang a test."""
    end = time.monotonic() + timeout
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
        s.sendall(data)
        chunks = []
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            s.settimeout(left)
            try:
                b = s.recv(65536)
            except (socket.timeout, ConnectionResetError, ConnectionAbortedError):
                break
            if not b:
                break
            chunks.append(b)
    raw = b"".join(chunks)
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split()[1]) if lines and len(lines[0].split()) > 1 else 0
    headers = {}
    for ln in lines[1:]:
        k, _, v = ln.partition(":")
        headers[k.strip().lower()] = v.strip()
    return status, headers, body


def request(port, method, path, headers=None, body=None, host=None):
    """Build and send one HTTP/1.0 request. `host=False` sends no Host header."""
    hdr = {} if headers is None else dict(headers)
    if host is None:
        host = "127.0.0.1:%d" % port
    lines = ["%s %s HTTP/1.0" % (method, path)]
    if host is not False:
        lines.append("Host: %s" % host)
    data = b""
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        hdr.setdefault("Content-Length", str(len(data)))
    for k, v in hdr.items():
        lines.append("%s: %s" % (k, v))
    return raw_request(port, ("\r\n".join(lines) + "\r\n\r\n").encode("latin-1") + data)


def window_cookie(port, token, data_dir, private_dir=None):
    """Stage 4b-C: the terminal's window key, got the way the dashboard's window gets it: a ticket
    written where `open` writes it (windowkey.write_ticket, in the instance's private folder:
    `private_dir` when the instance was given one), posted to POST /api/terminal/enter with the
    page's token and origin. Returns the `Cookie` header's value, `scdash_term_<port>=<key>`.
    Each call is a new key, which ends the stream readers on the instance's last one."""
    from scdash import windowkey
    ticket = windowkey.write_ticket(service.PrivateFiles(Path(data_dir), private_dir))
    status, headers, body = request(port, "POST", "/api/terminal/enter", {
        "Origin": "http://127.0.0.1:%d" % port, "Sec-Fetch-Site": "same-origin", "Content-Type": "application/json",
        "X-SCDash-Token": token}, {"ticket": ticket})
    if status != 200 or "set-cookie" not in headers:
        raise AssertionError("the window could not enter: %s %r" % (status, body[:200]))
    return headers["set-cookie"].split(";", 1)[0]


def cli(*args, timeout=60, actions="off"):
    """Run `python dashboard/scdash.py <args>` from the repo root, with SCDASH_ACTIONS `actions`
    (`off`: no actions step in an instance it starts; a path: that stand-in)."""
    env = dict(os.environ)
    env.pop(config.LIVE_ENV, None)
    env[ACTIONS_ENV] = str(actions)
    p = subprocess.run([sys.executable, str(SCRIPT)] + [str(a) for a in args], cwd=str(REPO),
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, env=env)
    return p


def log_bytes(fraction=1.0):
    """run_a.log cut at a line boundary near `fraction` of its length."""
    data = RUN_A.read_bytes()
    if fraction >= 1.0:
        return data
    cut = data.rfind(b"\n", 0, int(len(data) * fraction)) + 1
    return data[:cut]


def without_quit(data):
    """The log with its quit line (and what follows it) removed: a crash."""
    at = data.find(b"<SystemQuit>")
    if at < 0:
        return data
    return data[:data.rfind(b"\n", 0, at) + 1]


class FakeGame:
    """A harmless stand-in for the game's process: a copy of a small system program under a name
    nothing else uses, so the service's process check finds it by name."""

    def __init__(self, folder):
        self.name = "scdashfake%s.exe" % uuid.uuid4().hex[:8]
        self.folder = Path(folder)
        self.proc = None

    def start(self):
        if winutil.IS_WINDOWS:
            src = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "PING.EXE"
            exe = self.folder / self.name
            shutil.copyfile(src, exe)
            self.proc = subprocess.Popen([str(exe), "-n", "3600", "127.0.0.1"], stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            self.name = self.name[:15].replace(".exe", "")
            exe = self.folder / self.name
            shutil.copyfile(shutil.which("sleep"), exe)
            os.chmod(exe, 0o755)
            self.proc = subprocess.Popen([str(exe), "3600"])
        wait_until(lambda: winutil.process_running(self.name), 10)
        return self

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(10)
        wait_until(lambda: not winutil.process_running(self.name), 10)

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


def end_instance(data_dir, procs=(), seconds=15.0):
    """Clean-up: stop the instance of this data folder through its shutdown endpoint, end the
    processes the test started itself through their Popen handles, and fail loudly, naming the pid,
    if the instance still holds its lock afterwards.

    While the folder's lock is held, run.json is read again and a healthy instance asked to stop,
    each one once: an instance still coming up (lock taken, run.json not written yet, or not
    answering yet) is asked as soon as it answers. Read once at the start, as before T014, such an
    instance was never asked, outlived the test, and the clean-up blamed it."""
    paths = service.Paths(data_dir)
    end = time.monotonic() + seconds
    asked, run = set(), None
    while paths.lock().held_elsewhere() and time.monotonic() < end:
        now = service.read_json(paths.run)
        if service.valid_run(now):
            run = now
            key = (run["pid"], run["started"])
            if key not in asked:
                info = service.instance_info(paths)     # run.json's own port, never the live one
                if info["healthy"]:
                    asked.add(key)
                    try:
                        service.ask_to_stop(info, "test clean-up")
                    except Exception:                  # noqa: BLE001
                        pass
        time.sleep(0.1)
    for proc in procs:
        end_popen(proc)
    if paths.lock().held_elsewhere():
        raise AssertionError("the test instance in %s (pid %s) did not stop; it was left running"
                             % (data_dir, run["pid"] if run else "unknown"))


def end_popen(proc, seconds=15.0):
    """End a process this test started, through its own Popen handle; fail if it will not end."""
    if proc.poll() is None:
        proc.kill()
        try:
            proc.wait(seconds)
        except subprocess.TimeoutExpired:
            raise AssertionError("process %d did not end" % proc.pid) from None


def remove_tree(path, seconds=15.0):
    """Remove a folder, retrying while a process that is ending still holds a file in it."""
    end = time.monotonic() + seconds
    while True:
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.exists(path) or time.monotonic() >= end:
            return not os.path.exists(path)
        time.sleep(0.2)


class Instance:
    """A temporary data folder and a log for one test instance; cleans up after itself."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="scdash-test-"))
        self.data = self.dir / "data"
        self.log = self.dir / "Game.log"
        self.port = free_port()
        self.procs = []                                # processes this test started itself

    def write_log(self, data, mode="wb"):
        with open(self.log, mode) as f:
            f.write(data)

    def args(self, *extra, process=None):
        out = ["--data", self.data, "--port", self.port, "--log", self.log]
        if process:
            out += ["--process", process]
        return out + list(extra)

    def spawn(self, process=None, actions="off", terminal=None, env=None):
        """Start an instance as a child of this test (`run --background`), so the test holds its
        handle and can crash it with `crash()`. Waits until it answers its health check, which is
        before its first message (`first_state` waits for that one). SCDASH_ACTIONS is `actions`
        (`off`, or the stand-in's path). `terminal` (stage 4b-B): the stand-in's mode, or (mode,
        code), given to the service as the terminal's lead through `terminal_host.py`; `env`: more
        variables for the instance (SCDASH_TEST_PRICES is the test price table, PRICES_ENV, unless `env`
        names it)."""
        cmd = [sys.executable, str(SCRIPT), "run", "--background"] + [str(a) for a in self.args(process=process)]
        if terminal is not None:
            lead = [terminal] if isinstance(terminal, str) else [str(w) for w in terminal]
            cmd = [sys.executable, str(TERMINAL_HOST)] + lead + ["--"] + cmd[2:]
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW} if winutil.IS_WINDOWS else {}
        child = dict(os.environ, **{ACTIONS_ENV: str(actions), PRICES_ENV: str(TEST_PRICES)})
        child.update(env or {})
        proc = subprocess.Popen(cmd, cwd=str(REPO), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env=child, **kw)
        self.procs.append(proc)
        paths = service.Paths(self.data)
        ok = wait_until(lambda: proc.poll() is not None or service.instance_info(paths, self.port)["healthy"], 20)
        if not ok or proc.poll() is not None:
            raise AssertionError("the spawned instance did not come up (exit %s)" % proc.poll())
        return proc

    def crash(self, proc):
        """The crash a test needs: the instance ends at once, through the handle the test holds."""
        end_popen(proc)
        return proc.pid

    def cleanup(self):
        try:
            end_instance(self.data, self.procs)
        finally:
            if not remove_tree(self.dir):
                raise AssertionError("could not remove %s" % self.dir)


# ---------------------------------------------------------------------------- the game's stream (stage 6b-B)
# A stream a test plays to an instance of its own (tests/test_readouts_service.py; the page's tests
# of stage 6b-C use it too). Values a test looks for in files and logs are ones chance cannot
# produce: a three-digit speed is in every time stamp. The speed is a 32-bit float on the wire, which
# the decoder reads to 7 significant digits (telemetry_proto, "%.7g"), so it has 7: the brief's
# 271,828,182 arrives as 271,828,200.
STREAM_BALANCE = 918273645546
STREAM_SPEED = 271828100
STREAM_TAG = b"    [sc.game.telemetry.v1.GameTelemetryService]: 127.0.0.1:"


def role_blobs():
    """The fake's descriptors (build 4.10.201's names and numbers) plus `actor.state.crew_role`, as
    the (name, bytes) pairs a program file holds: what tests/test_readouts.py's
    `_schema_with_role()` builds its schema from, made through the fake's own helpers the same way."""
    import test_telemetry_fake as fake
    from unittest import mock
    from scdash import telemetry_proto as proto
    real_m, real_f = fake.mdesc, fake.file_desc

    def mdesc(name, fields, *a, **k):
        if name == "ActorState":
            fields = list(fields) + [fake.fdesc("crew_role", 2, proto.T_ENUM, "ActorCrewRole")]
        return real_m(name, fields, *a, **k)

    def file_desc(name, messages=(), enums=(), *a, **k):
        if name.endswith("types.proto"):
            enums = list(enums) + [fake._enum("ActorCrewRole", "ACTOR_CREW_ROLE_",
                                              ("UNSPECIFIED", "PILOT", "GUNNER", "CREW"))]
        return real_f(name, messages, enums, *a, **k)

    with mock.patch.object(fake, "mdesc", mdesc), mock.patch.object(fake, "file_desc", file_desc):
        types = fake.types_proto()
    return [("sc/game/telemetry/v1/api.proto", fake.api_proto()), ("sc/game/telemetry/v1/types.proto", types)]


class PlayedStream:
    """The game's stream for one test instance: a FakeServer on a free port in this process, a
    synthetic program file where the instance looks for it (`<folder>/Bin64/<process>`, beside the
    instance's log), and the log line that announces the port. Importing the fake also refuses any
    connect to the game's port 2942 in this process.

        stream = PlayedStream(inst.dir, game.name)   # `folder`: the folder the log is in; `process`: FakeGame.name
        inst.write_log(stream.announce(log))          # the log with the announcement after its first line
        stream.seat(speed=..., fuel=...)              # from now on: in a seat (test_readouts.ship_msg's keywords)
        stream.foot(); stream.silent(); stream.resume(); stream.close(); stream.reopen()
        stream.connections                            # how many connections the fake has accepted

    `program=False` writes no program file (the instance's reader then has no layout). Nothing is
    sent before `seat()`, `foot()` or `play()`: a connection stays open and silent."""

    RATE = 15.0                       # messages a second, as the game sends them [seen 2026-11-27, recordings]

    def __init__(self, folder, process, program=True, rate=RATE):
        import test_telemetry_fake as fake           # noqa: F401 - also refuses port 2942 in this process
        import test_readouts as rd
        from test_telemetry_proto import synthetic_exe
        from scdash import telemetry_proto as proto
        self._fake, self._rd = fake, rd
        blobs = role_blobs()
        self.schema = proto.Schema.from_blobs(blobs)
        self.exe = Path(folder) / "Bin64" / process
        if program:
            self.exe.parent.mkdir(parents=True, exist_ok=True)
            self.exe.write_bytes(synthetic_exe(blobs))
        self.rate = rate
        self._messages = []
        self._held = False
        self._servers = []
        self._server = fake.FakeServer([], rate=rate)
        self._servers.append(self._server)
        self.port = self._server.port
        if self.port == fake.GAME_PORT:                # never: a free port is asked for; checked all the same
            self.cleanup()
            raise AssertionError("a played stream on the game's port")

    # -- the log ----------------------------------------------------------

    def line(self, t=None):
        """The announcement line: `t` is a time stamp as the log writes it (`<...Z>`, bytes or
        text), or None for now (UTC)."""
        if t is None:
            t = "<%s>" % time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        if isinstance(t, str):
            t = t.encode("ascii")
        return t + STREAM_TAG + b"%d [Insecure]\r\n" % self.port

    def announce(self, log):
        """`log` (bytes) with the announcement right after its first line, carrying that line's own
        time stamp: inside the start-up block, where the game writes it."""
        first, sep, rest = log.partition(b"\n")
        m = service.TS_RE.match(first)
        return first + sep + self.line(m.group(0) if m else None) + rest

    # -- what is sent -----------------------------------------------------

    def encode(self, obj):
        """One message of the stream, from a dict by field name (test_readouts' builders)."""
        return self._fake.encode(self.schema, self._fake.RESPONSE, obj)

    def seated_message(self, balance=STREAM_BALANCE, role="PILOT", **readings):
        obj = self._rd.seated(role=role, **readings)
        obj["actor"]["state"]["uec_balance"] = balance
        return self.encode(obj)

    def play(self, messages):
        """From now on the fake cycles `messages` at `rate` a second, on every connection."""
        self._messages = list(messages)
        self._server.play(self._messages)

    def seat(self, balance=STREAM_BALANCE, role="PILOT", **readings):
        """From now on: in a vehicle's seat. `readings`: test_readouts.ship_msg's keywords (cls,
        speed, fuel, gear, vtol, coupled, limiter, esp, power, cm, entity, lights, lamp, qt)."""
        self.play([self.seated_message(balance, role, **readings)])

    def foot(self, balance=STREAM_BALANCE):
        """From now on: on foot."""
        self.play([self.encode({"actor": self._rd.actor("ON_FOOT", balance=balance)})])

    def silent(self):
        """Connected and sending nothing (every connection stays open)."""
        self._held = True
        self._server.hold(True)

    def resume(self):
        """Sending again."""
        self._held = False
        self._server.hold(False)

    def close(self):
        """The server gone: every connection closed, nothing listening on the port."""
        self._server.close()

    def reopen(self, seconds=10.0):
        """Back on the same port, playing what it played and held as it was. A bind refused while
        Windows still holds the port is tried again for up to `seconds`."""
        end = time.monotonic() + seconds
        while True:
            try:
                srv = self._fake.FakeServer(self._messages, rate=self.rate, port=self.port)
                break
            except OSError:
                if time.monotonic() >= end:
                    raise
                time.sleep(0.1)
        srv.hold(self._held)
        self._server = srv
        self._servers.append(srv)

    @property
    def connections(self):
        return sum(s.connections for s in self._servers)

    def cleanup(self):
        for s in self._servers:
            s.close()


def state(port):
    """/api/state's message, or None while the instance has sent none (503, as right after a start:
    `first_state`). Raises service.NotListening when nothing listens on the port."""
    status, raw = service.http_call(port, "GET", "/api/state")
    return json.loads(raw.decode("utf-8")) if status == 200 else None


FIRST_STATE_SECONDS = 30.0


def first_state(port, seconds=FIRST_STATE_SECONDS):
    """The instance's first message, waited for: what /api/state answers once it has a state.

    An instance answers its health check, and `start` and `Instance.spawn` return, before its first
    read of the log has sent a state. Until then /api/state answers 503 "no state yet", which `state`
    gives as None (dashboard/CLAUDE.md, "`start` returns before the first read is done"). How long
    that lasts is the start-up's own work (the catalogs, the log's read) at below-normal priority:
    it grows with the service and with the PC's load, and it has outgrown a test's next line again
    and again (test_cli in T014, test_replay, test_wiring's ThemeFlag in T141, T616 and T618). So a
    test that starts an instance and then reads its state, or the first read's lines in
    service.log, calls this first, and reads the message it returns.

    Raises AssertionError when no message came within `seconds`, with what the port answered last:
    nothing listening, the 503, or a request that failed."""
    last = ["it was never asked"]

    def look():
        try:
            status, raw = service.http_call(port, "GET", "/api/state")
            if status == 200:
                return json.loads(raw.decode("utf-8"))
            last[0] = "HTTP %d %s" % (status, raw[:120].decode("utf-8", "replace"))
        except service.NotListening:
            last[0] = "nothing listens there"
        except (OSError, ValueError, http.client.HTTPException) as e:
            last[0] = "the request failed (%s: %s)" % (e.__class__.__name__, e)
        return None

    message = wait_until(look, seconds)
    if not message:
        raise AssertionError("no state from port %d within %.0f s: %s" % (port, seconds, last[0]))
    return message


def status(port):
    st, raw = service.http_call(port, "GET", "/api/status")
    return json.loads(raw.decode("utf-8")) if st == 200 else None
