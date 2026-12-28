"""The steps that put the missing tools on the PC and build the bridge (plan T1194, sections 7.3 and 7.4).

    H3  zstandard, for a Python older than 3.14          python -m pip install zstandard
    B1  Rust             B2  Protobuf             B3  Microsoft's C++ build tools          winget install ...
    B4  the bridge                                       python tools/scsdk.py build --progress

`STEPS` names them. A step is `step(world, record, options)` and gives a result of `checks.result`. It looks first
and is done with `detail` "already" when the thing is there; it never writes the record, but gives what is to be
recorded in its field `record`. A failure has the id of its section 9 sentence in `sentence` and in `cause`, with
that sentence's values in `fields`; `cause` is "game_running" for the one step that needs the game closed. Under a
`DryWorld` a step says what it would run and is ok with `detail` "dry run".

**winget** has the console to itself, so that its own progress shows, and is judged by its exit code (R13); then the
tool is looked for again. `ANSWERS` says what a code means. When winget says that a program is installed and it is
not there (Build Tools without their C++ parts, a tool whose files are gone), the same line runs once more with
winget's `--force`, which skips that look and nothing else: the installer's hash is still checked.

**The build** is `scsdk.py`'s own, with its own time limits. Its `cargo: ` lines become the one counting line of W4
(`Count`), and the end of its output says why it failed (`why_no_build`). When protoc cannot read one of its paths (a
user name with a letter outside ASCII), it builds in a plain folder under %ProgramData% and deletes that at the end; a
build this step had to end itself could not, so the step does it (`clean_up`). S10 is left for a PC on which no such
folder can be made, and only where another home helps: when the program's own folder is the one with the letter.
"""
import ntpath
import re
from collections import namedtuple

from . import checks, screens
from .world import DryWorld, join

# A program winget installs: the check that finds it, its id there, its name, what its installer is given, the file
# and the host a download is from, its size in GB with everything it brings, and the seconds it may take.
Tool = namedtuple("Tool", "need package name override file host gb timeout")
TOOLS = {
    "B1": Tool("rust", "Rustlang.Rustup", "Rust", "-y --profile minimal --default-toolchain stable",
               "rustup-init.exe", "static.rust-lang.org", 1, 3600),
    "B2": Tool("protoc", "Google.Protobuf", "Protobuf", None, "protoc.exe", "github.com", 0, 1800),
    "B3": Tool("cpp", "Microsoft.VisualStudio.BuildTools", "Microsoft's C++ build tools",
               "--passive --wait --norestart --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 "
               "--add Microsoft.VisualStudio.Component.Windows11SDK.26100",
               "vs_BuildTools.exe", "download.microsoft.com", 4, 4 * 3600),
}
BUILD_GB = 3                             # cargo's downloads and its build folder: 0.7 GB (Dec 28 2026), and some to
                                         # spare; as much in the plain folder, which is on the system drive too
PIP_S = 900
BUILD_S = 2 * 1800 + 600                 # scsdk.py gives cargo's two steps 1,800 s each
CLEAN_S = 120
BUILD_MINUTES = 30
PIECES = 130                             # when Cargo.lock cannot be read
STABLE = {"RUSTUP_TOOLCHAIN": "stable"}
WINGET_INDEX = "cdn.winget.microsoft.com"

# What winget's exit code says. Its own codes are 0x8A15....: github.com/microsoft/winget-cli, returnCodes.md; the
# small numbers are Microsoft's Visual Studio installer's, which winget passes on under its own codes or as they are.
RESTART = (3010, 1641, 0x8A150109, 0x8A15010A, 0x8A15010B)
ALREADY = (0x8A15002B, 0x8A15004F, 0x8A150061, 0x8A15010D, 0x8A15010E, 0x8A150114)
ANSWERS = {
    "no_admin": (740, 1223, 1602, 5004, 0x800704C7, 0x80070005, 0x8A150019, 0x8A15010C),
    "index": (0x8A15000F, 0x8A150045, 0x8A15004B),
    "download": (0x8A150008, 0x8A15002E, 0x8A150040, 0x8A150107),
    "disk": (0x80070070, 0x8A150105),
    "antivirus": (0x800700E1, 0x8A15002D, 0x8A150060),
    "busy": (1001, 1003, 1618, 0x8A150101, 0x8A150102, 0x8A150103, 0x8A150111),
    "policy": (0x8A15003A, 0x8A15010F),
}

PIP_OFFLINE = re.compile(r"NewConnectionError|NameResolutionError|ConnectTimeout|ReadTimeout|Read timed out|"
                         r"Max retries exceeded|getaddrinfo|ProxyError|SSLError|ConnectionResetError")
CARGO_OFFLINE = re.compile(r"failed to (?:download|fetch|clone)|resolve host|network error|connect to server|"
                           r"Timeout was reached|SSL connect error|network failure|unable to update registry", re.I)
DENIED = re.compile(r"os error (?:5|225)\)|WinError (?:5|225)\]|Errno 13\]|PermissionError|LNK1104|"
                    r"BUILD-MISSING|cargo made no ")
DISK_FULL = re.compile(r"os error 112\)|WinError 112\]|Errno 28\]|LNK1180|No space left")
NO_PLAIN_FOLDER = re.compile(r"no plain folder could be made .* in the path of: the repo's folder: nothing built")
NO_LINKER = re.compile(r"linker `?link\.exe`? not found|LNK1181|LNK1104[^\n]*\.lib")
A_PATH = re.compile(r"[`'\"]([A-Za-z]:[\\/][^`'\"]+)[`'\"]")
CARGO_LINE = re.compile(r"cargo:\s+(Compiling|Downloaded|Running)\s+(\S.*)")


# -- results -------------------------------------------------------------------------------------

def done(step, found, detail="already", **fields):
    """The step's result for a thing that is there, by the result of its check."""
    return checks.result(step, True, found["found"], detail, **{**found["fields"], **fields})


def failed(step, sentence, detail, /, cause=None, **fields):
    return checks.result(step, False, None, detail, sentence, cause=cause or sentence, **fields)


def did_not_work(step, detail, line, /, **fields):
    """S12 with a line of the program's, or with one of our own (`why.`)."""
    words = screens.TEXTS["step." + step]
    return failed(step, "S12", detail, step=words, line=line.strip().rstrip("."), **fields)


def why(name, **values):
    """One of the `why.` texts, on one line: it becomes a part of S12."""
    return screens.render("why." + name, **values).replace("\n", " ")


def no_room(world, step, need, detail, always=False):
    """S4 when the system drive has less than `need` GB, else None; `always` when Windows itself said so."""
    drive = (world.env("SystemDrive") or "C:").upper()
    free = world.free_bytes(drive + "\\")
    if not always and (free is None or free >= need * checks.GB):
        return None
    return failed(step, "S4", detail, need=need, drive=drive, free="?" if free is None else free // checks.GB,
                  other="E:" if drive == "D:" else "D:")


def last_lines(text, count):
    return [line for line in text.split("\n") if line.strip()][-count:]


def without_the_bridge(options):
    """What S5 says about the chosen parts."""
    parts = options.get("parts") or {}
    told = [screens.TEXTS["Q3.without_" + part] for part in ("dashboard", "ffb") if parts.get(part)]
    return "; ".join(told or [screens.TEXTS["Q3.without_dashboard"]])


# -- H3 ------------------------------------------------------------------------------------------

def the_python(world, options):
    """The result of `checks.python` for the Python the parts run on."""
    path = options["python"]
    version, bad = checks.judge_python(world, path)
    return checks.result("python", version, checks.dotted(version) or None, bad, version=checks.dotted(version),
                         path=path)


def zstandard(world, record, options):
    parts = options.get("parts") or {}
    if not parts.get("dashboard") and not parts.get("guide"):
        return checks.result("H3", True, None, "neither the dashboard nor the guide was chosen", skipped=True)
    python = the_python(world, options)
    if not python["ok"]:
        return did_not_work("H3", python["detail"], why("no_start", program="Python"))
    found = checks.zstandard(world, python)
    if found["ok"]:
        return done("H3", found)
    ran = world.run([options["python"], "-m", "pip", "install", "zstandard"], PIP_S)
    if isinstance(world, DryWorld):
        return done("H3", found, "dry run")
    found = checks.zstandard(world, python)
    detail = "\n".join(["pip ended with %s" % (ran.why or ran.code)] + last_lines(ran.out, 40))
    if ran.code == 0 and found["ok"]:
        return done("H3", found, detail)
    if ran.why == "timeout":
        return did_not_work("H3", detail, why("timeout", minutes=PIP_S // 60))
    if ran.why:
        return did_not_work("H3", detail, why("no_start", program="Python"))
    if DISK_FULL.search(ran.out):
        return no_room(world, "H3", 1, detail, always=True)
    if DENIED.search(ran.out):
        return failed("H3", "S7", detail, file=blocked_file(ran.out, "zstandard"))
    if PIP_OFFLINE.search(ran.out):
        return failed("H3", "S3", detail, host="pypi.org")
    return did_not_work("H3", detail, (last_lines(ran.out, 1) or [why("absent", program="zstandard")])[0])


# -- B1 to B3 ------------------------------------------------------------------------------------

def rust(world):
    """`checks.rust`; or, when the PC's own default is another or an old Rust, rustup's stable one beside it. Its
    field `env` is then what a build needs to use it: the person's default stays what it is."""
    found = checks.rust(world)
    path = found["fields"].get("path")
    if found["ok"] or not path:
        return found
    version = checks.version_of(world, beside(path, "rustc.exe"), {**STABLE, "RUSTUP_AUTO_INSTALL": "0"})
    if version < checks.OLDEST_RUST:
        return found
    return checks.result("rust", True, checks.dotted(version), "rustup's stable Rust", old=False, path=path,
                         version=checks.dotted(version), env=STABLE)


def beside(path, name):
    return join(ntpath.dirname(path), name)


def look_for(world, need):
    return rust(world) if need == "rust" else getattr(checks, need)(world)


def winget_line(winget, tool):
    """The one form of a winget install (plan, section 5.1)."""
    line = [winget, "install", "--id", tool.package, "--exact", "--source", "winget", "--accept-source-agreements",
            "--accept-package-agreements"]
    return line + (["--override", tool.override] if tool.override else [])


def install(step):
    def run_it(world, record, options):
        return install_tool(world, record, options, step)
    return run_it


def install_tool(world, record, options, step):
    tool = TOOLS[step]
    found = look_for(world, tool.need)
    if found["ok"]:
        return done(step, found)
    rustup = beside(found["fields"]["path"], "rustup.exe") if step == "B1" and found["fields"].get("path") else None
    updates = bool(rustup) and world.is_file(rustup)
    if updates:                                        # Rust is there and too old, or rustup has none yet
        program, line = "rustup", [rustup, "update", "stable"]
    else:
        winget = checks.winget(world)
        if not winget["ok"]:
            return failed(step, "W0", winget["detail"], program=tool.name, address=screens.TEXTS["W0." + tool.need])
        program, line = "winget", winget_line(winget["fields"]["path"], tool)
    short = no_room(world, step, tool.gb + BUILD_GB, "looked at before the install")
    if short:
        return short
    dry = isinstance(world, DryWorld)
    if step == "B3" and not dry:
        world.say(screens.render("B3.before"))
    ran = world.run(line, tool.timeout, attached=True)
    if dry:
        return done(step, found, "dry run")
    found = look_for(world, tool.need)
    detail = ended(program, ran)
    if code_of(ran) in ALREADY and not found["ok"]:
        ran = world.run(line + ["--force"], tool.timeout, attached=True)
        found = look_for(world, tool.need)
        detail += "; with --force " + ended(program, ran)
    return judged(world, record, options, step, program, ran, found, detail)


def code_of(ran):
    """The exit code as Windows' unsigned number: Python and the documents write some of them below zero."""
    return None if ran.code is None else ran.code & 0xFFFFFFFF


def code_words(ran):
    code = code_of(ran)
    return str(ran.why if code is None else code if code < 0x10000 else "0x%08X" % code)


def ended(program, ran):
    return "%s ended with %s" % (program, code_words(ran))


def judged(world, record, options, step, program, ran, found, detail):
    """What an install came to: the tool is there, Windows wants a restart, or the sentence for its exit code."""
    tool, code = TOOLS[step], code_of(ran)
    fields = {}
    if program == "winget" and (found["ok"] or code in RESTART and code != 0x8A15010A):
        before = list(record.get("installed_by_setup") or [])
        fields["record"] = {"installed_by_setup": before + [tool.package] * (tool.package not in before)}
    if code in RESTART:
        return checks.result(step, found["ok"], found["found"], detail, "S13", restart=True, cause="S13", **fields)
    if found["ok"]:
        return done(step, found, detail, **fields)
    if ran.why:
        return did_not_work(step, detail, why("timeout", minutes=tool.timeout // 60) if ran.why == "timeout"
                            else why("no_start", program=program))
    if code == 0 or code in ALREADY:
        return did_not_work(step, detail, why("absent", program=tool.name))
    kind = next((name for name, codes in ANSWERS.items() if code in codes), None)
    if kind is None and code >> 8 in (0x80072E, 0x80072F):       # Windows' own errors of an internet connection
        kind = "download"
    if kind == "no_admin" and step == "B3":
        return failed(step, "S5", detail, without=without_the_bridge(options))
    if kind in ("index", "download"):
        return failed(step, "S3", detail, host=WINGET_INDEX if kind == "index" else tool.host)
    if kind == "disk":
        return no_room(world, step, tool.gb + BUILD_GB, detail, always=True)
    if kind == "antivirus":
        return failed(step, "S7", detail, file=tool.file)
    if kind == "busy":
        return did_not_work(step, detail, why("busy"))
    if kind == "policy":
        return did_not_work(step, detail, why("policy", program=program, code=code_words(ran)), retry=False)
    return did_not_work(step, detail, why("ended", program=program, code=code_words(ran)))


# -- B4 ------------------------------------------------------------------------------------------

class Count:
    """cargo's lines as the one line of W4. A piece is a package of Cargo.lock, counted when cargo compiles it;
    what it downloads and runs moves the line too, and so does every second in which it says nothing."""

    def __init__(self, world, total):
        self.world, self.total = world, total
        self.began, self.pieces, self.last = world.monotonic(), set(), None

    def line(self, line):
        found = CARGO_LINE.match(line or "")
        if found and found.group(1) == "Compiling":
            self.pieces.add(found.group(2))
        now = screens.render("W4.building", done=len(self.pieces), total=self.total,
                             time=minutes_and_seconds(self.world.monotonic() - self.began))
        if now != self.last:
            self.last = now
            self.world.say_over(now)


def minutes_and_seconds(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return "%d min %d s" % (minutes, seconds) if minutes else "%d s" % seconds


def pieces(world, repo):
    """The number of packages in the bridge's Cargo.lock, in tens: "about 130"."""
    try:
        lock = world.read_bytes(join(repo, "scsdk\\bridge\\Cargo.lock"))
    except OSError:
        return PIECES
    return round(len(re.findall(rb"^\[\[package\]\]", lock, re.M)), -1) or PIECES


def bridge(world, record, options):
    repo, python = options["repo"], the_python(world, options)
    found = checks.bridge(world, repo, python)
    if found["ok"]:
        return done("B4", found, record={"bridge": "built"})
    line = [options["python"], "-X", "utf8", join(repo, "tools\\scsdk.py"), "build", "--progress"]
    env = {"SCDASH_LIVE": options.get("live"), "PROTOC": options.get("protoc") or checks.find_protoc(world),
           **rust(world)["fields"].get("env", {})}
    env = {name: value for name, value in env.items() if value}
    if isinstance(world, DryWorld):
        world.run(line, BUILD_S, env=env, cwd=repo)
        return done("B4", found, "dry run")
    if checks.game_closed(world)["found"] == "running":
        return game_runs("StarCitizen.exe runs")
    short = no_room(world, "B4", BUILD_GB, "looked at before the build")
    if short:
        return short
    try:
        ran = world.run(line, BUILD_S, env=env, cwd=repo, on_line=Count(world, pieces(world, repo)).line)
    except BaseException:                              # Ctrl+C above all
        clean_up(world, options)
        raise
    if ran.why == "timeout":
        clean_up(world, options)
    detail = "\n".join(["scsdk.py build ended with %s" % (ran.why or ran.code)] + last_lines(ran.out, 40))
    if ran.code == 0:
        found = checks.bridge(world, repo, python)
        if found["ok"]:
            return done("B4", found, detail, record={"bridge": "built"})
        ran = ran._replace(out=ran.out + "\n" + found["detail"])
        detail += "\nthen: " + found["detail"]
    result = why_no_build(world, ran, detail, repo)
    if result["fields"]["cause"] != "game_running":
        result["fields"]["record"] = {"bridge": "failed"}
    return result


def clean_up(world, options):
    """Delete the plain folder of a build that was ended before it could do so itself."""
    world.run([options["python"], "-X", "utf8", join(options["repo"], "tools\\scsdk.py"), "clean"], CLEAN_S)


def game_runs(detail):
    return failed("B4", "S6", detail, cause="game_running")


def blocked_file(text, otherwise):
    """The file an "access is denied" is about: the last path that stands in quotes."""
    paths = A_PATH.findall(text.replace("\\\\", "\\"))
    return paths[-1] if paths else otherwise


def why_no_build(world, ran, detail, repo):
    """The sentence for a build that failed, by the cause its last lines name (plan, section 7.4)."""
    end = "\n".join(last_lines(ran.out, 80))
    if ran.code == 3 and "StarCitizen.exe runs" in end:
        return game_runs(detail)
    if ran.why == "timeout" or "(TimeoutExpired)" in end:
        return did_not_work("B4", detail, why("timeout", minutes=BUILD_MINUTES))
    if ran.why:
        return did_not_work("B4", detail, why("no_start", program="Python"))
    if "cargo is not installed" in end:
        return did_not_work("B4", detail, why("cargo"))
    if "protoc is not on PATH" in end:
        return did_not_work("B4", detail, why("protoc"))
    if NO_PLAIN_FOLDER.search(end):
        return failed("B4", "S10", detail, path=repo)
    if NO_LINKER.search(end):
        return did_not_work("B4", detail, why("linker"))
    if DISK_FULL.search(end):
        return no_room(world, "B4", BUILD_GB, detail, always=True)
    if DENIED.search(end):
        return failed("B4", "S7", detail, file=blocked_file(end, "scbridge.exe"))
    if CARGO_OFFLINE.search(end):
        hosts = re.findall(r"https?://([\w.-]+)|resolve host: ([\w.-]+)", end)
        return failed("B4", "S3", detail, host="".join(hosts[-1]).rstrip(".") if hosts else "crates.io")
    last = (last_lines(end, 1) or [why("ended", program="scsdk.py", code=code_words(ran))])[0]
    return did_not_work("B4", detail, last)


STEPS = {"H3": zstandard, "B1": install("B1"), "B2": install("B2"), "B3": install("B3"), "B4": bridge}
