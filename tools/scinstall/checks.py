"""What the parts need, and whether this PC has it (plan T1194, section 6). Every check only looks.

A check takes a `World` and gives

    {"id": "python", "ok": True, "found": "3.15.3", "detail": "...", "sentence": None, "fields": {...}}

- `found` is what was found in a few words, None when nothing was;
- `detail` is for the log: how it was found, or why not;
- `sentence` is the id of the section 9 text to show when it is not ok, None when that section has none;
- `fields` are the values that sentence and the row in W2's table are filled with, and what a later step needs
  (`path`: the program itself). It is always there.

`ok` says that the thing is there and good, not that anybody needs it: `NEEDED_BY` says for which parts it
matters. `look` runs them all, in the plan's order.

Versions come from a program's own `--version`, never from its words in the PC's language (R13). `python`,
`cargo`, `rustc` and `protoc` are looked for at the places where their installers put them; the current PATH may be
older than they are.

`mappings_writable` is the one that writes: it makes an empty file in the game's profiles folder and removes it.
`look` does not run it; the flow does, when the bindings are chosen.
"""
import ntpath
import re

from . import screens
from .world import POWERSHELL_PROBE, PYTHON_PROBE, is_full, join, program_name

FFB, DASHBOARD, GUIDE, BINDINGS = PARTS = ("ffb", "dashboard", "guide", "bindings")
NEEDED_BY = {                            # in the order of the plan's table
    "windows": PARTS, "powershell": PARTS, "winget": PARTS, "python": PARTS,
    "zstandard": (DASHBOARD, GUIDE), "pillow": (), "game": PARTS, "browser": (DASHBOARD, GUIDE), "disk": PARTS,
    "rust": (FFB, DASHBOARD), "protoc": (FFB, DASHBOARD), "cpp": (FFB, DASHBOARD), "bridge": (FFB, DASHBOARD),
    "ab6": (FFB, BINDINGS), "ab9": (FFB,), "mtq": (BINDINGS,),        # force feedback: one of the two bases
    "cockpit": (FFB,), "smart_app_control": (FFB, DASHBOARD),
    "game_closed": (FFB, DASHBOARD, GUIDE),
}

HOME_NAME = "starcitizen-moza-hotas"
OLDEST_BUILD = 19045                     # Windows 10 22H2
WINDOWS_11 = 22000
OLDEST_PYTHON = (3, 12)
OWN_ZSTD = (3, 14)                       # from here on Python has zstandard's work built in
OLDEST_RUST = (1, 88)
GB = 2 ** 30
HOME_GB, BRIDGE_GB = 1, 8
USB = "HKLM\\SYSTEM\\CurrentControlSet\\Enum\\USB\\"
AB6, AB9, MTQ = "VID_346E&PID_1002", "VID_346E&PID_1000", "VID_346E&PID_1101"
APP_CONTROL = "HKLM\\SYSTEM\\CurrentControlSet\\Control\\CI\\Policy"
CPP_TOOLS = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"
GAME, COCKPIT = "StarCitizen.exe", "MOZADeviceService.exe"
DEFAULT_GAMES = "C:\\Program Files\\Roberts Space Industries\\StarCitizen"
LAUNCHED = re.compile(r"Launching Star Citizen (.+?) from \((.+)\)")      # to the last ")": "(x86)" may be in it
IN_THE_GAME = ("user", "client", "0", "controls", "mappings")
WRITE_TEST = "sc-moza-write-test.tmp"    # never an .xml name: the game lists those
QUICK = 60                               # seconds for a program that only says its version


def result(need, ok, found=None, detail="", sentence=None, /, **fields):
    return {"id": need, "ok": bool(ok), "found": found, "detail": detail, "sentence": None if ok else sentence,
            "fields": fields}


def numbers(text):
    """(1, 100, 1) for the first version in a text, () when there is none."""
    m = re.search(r"\d+(?:\.\d+)+", text or "")
    return tuple(int(n) for n in m.group().split(".")) if m else ()


def dotted(version):
    return ".".join(str(n) for n in version)


def version_of(world, path, env=None):
    """What `path --version` answers as numbers; () when it does not answer."""
    if not is_full(path):
        return ()
    ran = world.run([path, "--version"], QUICK, env=env, changes=False)
    return numbers(ran.out) if ran.code == 0 else ()


# -- Windows and its tools -----------------------------------------------------------------------

def windows(world):
    build, bits = world.windows()
    name = "Windows 11" if build >= WINDOWS_11 else "Windows 10" if build >= 10240 else "an older Windows"
    what = "%s, build %d, %d-bit" % (name, build, bits)
    return result("windows", build >= OLDEST_BUILD and bits == 64, what, "", "S1", name=name, bits=bits, what=what,
                  build=build)


def powershell(world):
    path = world.system32("WindowsPowerShell\\v1.0\\powershell.exe")
    ran = world.run([path, "-NoLogo", "-NoProfile", "-Command", POWERSHELL_PROBE], QUICK, changes=False)
    version = numbers(ran.out) if ran.code == 0 else ()
    return result("powershell", version >= (5, 1), dotted(version) or None, path, version=dotted(version))


def winget(world):
    path = world.which("winget")
    if path is None:
        path = join(world.env("LOCALAPPDATA") or "", "Microsoft\\WindowsApps\\winget.exe")
        if not world.is_file(path):
            return result("winget", False, None, "not on PATH and not in WindowsApps", "W0")
    version = version_of(world, path)
    return result("winget", version, dotted(version) or None, path, "W0", version=dotted(version), path=path)


# -- Python --------------------------------------------------------------------------------------

def registered_pythons(world):
    """Every python.exe an installer entered in the registry (PEP 514), once each."""
    found = []
    for hive in ("HKCU", "HKLM"):
        core = hive + "\\Software\\Python\\PythonCore"
        for version in world.reg_subkeys(core):
            key = "%s\\%s\\InstallPath" % (core, version)
            folder = world.reg_value(key, "")
            path = world.reg_value(key, "ExecutablePath") or (join(folder, "python.exe") if folder else None)
            if path and path.lower() not in [f.lower() for f in found]:
                found.append(path)
    return found


def judge_python(world, path):
    """(version, "") for a Python the parts can use, else ((), why not) (plan, section 5.1 step 3; R12)."""
    if "\\windowsapps\\" in path.lower().replace("/", "\\"):
        return (), "the Microsoft Store's"
    if not is_full(path) or program_name(path) != "python" or not world.is_file(path):
        return (), "no such python.exe"
    if not world.is_file(join(ntpath.dirname(path), "pythonw.exe")):
        return (), "no pythonw.exe beside it"
    ran = world.run([path, "-c", PYTHON_PROBE], QUICK, changes=False)
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+) (\d+)", ran.out.strip()) if ran.code == 0 else None
    if not m:
        return (), "it does not answer"
    version, bits = tuple(int(n) for n in m.groups()[:3]), int(m.group(4))
    if version[:2] < OLDEST_PYTHON:
        return (), "%s is older than %s" % (dotted(version), dotted(OLDEST_PYTHON))
    return (version, "") if bits == 64 else ((), "%d-bit" % bits)


def python(world):
    good, notes = [], []
    for path in registered_pythons(world):
        version, why = judge_python(world, path)
        notes.append("%s: %s" % (path, why or dotted(version)))
        if version:
            good.append((version, path))
    detail = "; ".join(notes) or "none in the registry"
    if not good:
        return result("python", False, None, detail)
    version, path = max(good, key=lambda g: g[0])
    return result("python", True, dotted(version), detail, version=dotted(version), path=path)


def python_package(world, need, python):
    """`pip show` for a package, with the Python that `python()` gave."""
    path = python["fields"].get("path")
    if not path:
        return result(need, False, None, "no Python to ask")
    ran = world.run([path, "-m", "pip", "show", need if need == "zstandard" else "Pillow"], QUICK, changes=False)
    m = re.search(r"^Version: (\S+)", ran.out, re.M) if ran.code == 0 else None
    return result(need, m, m.group(1) if m else None, "pip show, exit %s" % ran.code, version=m.group(1) if m else "")


def zstandard(world, python):
    if numbers(python["found"])[:2] >= OWN_ZSTD:
        return result("zstandard", True, "built in", "Python 3.14 and newer have it", version="")
    return python_package(world, "zstandard", python)


def pillow(world, python):
    return python_package(world, "pillow", python)


# -- the game ------------------------------------------------------------------------------------

def is_game_folder(world, path):
    return world.is_file(join(path, "Data.p4k")) or world.is_file(join(path, "Game.log"))


def own_place(source):
    """The game's folder when `source` is its mappings folder, else None."""
    parts = [p for p in re.split(r"[\\/]+", source) if p]
    inside = tuple(p.lower() for p in parts[-len(IN_THE_GAME):]) == IN_THE_GAME
    return "\\".join(parts[:-len(IN_THE_GAME)]) if inside and len(parts) > len(IN_THE_GAME) + 1 else None


def launched_places(world):
    """[(channel, folder)] of the RSI Launcher's log: the newest line of each channel, the newest first."""
    try:
        log = world.read_bytes(join(world.env("APPDATA") or "", "rsilauncher\\logs\\log.log"))
    except OSError:
        return []
    newest = {}
    for m in LAUNCHED.finditer(log.decode("utf-8", "replace")):
        newest.pop(m.group(1), None)
        newest[m.group(1)] = m.group(2).replace("\\\\", "\\").rstrip("\\/")
    return list(newest.items())[::-1]


def find_games(world, live=None, source=None):
    """[(channel, folder)], the first the default: where the game is, by the plan's "Finding the game". A
    folder counts when it holds Data.p4k or Game.log. A `live` that does not count is not replaced by a guess."""
    def named(folder):
        folder = folder.rstrip("\\/")
        return [(re.split(r"[\\/]", folder)[-1], folder)]

    if live:
        ways = [named(live)]
    else:
        said = world.env("SCDASH_LIVE") or world.user_env("SCDASH_LIVE")
        own = own_place(source) if source else None
        ways = [named(said) if said else [], named(own) if own else [], launched_places(world),
                [(name, join(DEFAULT_GAMES, name)) for name in world.list_dir(DEFAULT_GAMES)]]
    for way in ways:
        found = [(channel, folder) for channel, folder in way if is_game_folder(world, folder)]
        if found:
            return sorted(found, key=lambda f: f[0].upper() != "LIVE")
    return []


def game(world, live=None, source=None):
    places = find_games(world, live, source)
    if not places:
        return result("game", False, None, "no folder with Data.p4k or Game.log" + (" at " + live if live else ""),
                      places=[])
    channel, folder = places[0]
    return result("game", True, "%s in %s" % (channel, folder), "%d found" % len(places), channel=channel,
                  folder=folder, places=places, data_p4k=world.is_file(join(folder, "Data.p4k")),
                  log=world.is_file(join(folder, "Game.log")) or world.is_dir(join(folder, "logbackups")))


def game_closed(world):
    running = world.is_running(GAME)
    if running is None:
        return result("game_closed", False, None, "the list of running programs could not be read", known=False)
    return result("game_closed", not running, "running" if running else "closed", GAME, "S6", known=True)


# -- the PC --------------------------------------------------------------------------------------

def browser(world):
    for name, inside, program in (("Microsoft Edge", "Microsoft\\Edge\\Application", "msedge.exe"),
                                  ("Google Chrome", "Google\\Chrome\\Application", "chrome.exe")):
        for variable in ("ProgramFiles(x86)", "ProgramFiles"):
            folder = join(world.env(variable) or "", inside)
            if world.env(variable) and world.is_file(join(folder, program)):
                versions = [numbers(n) for n in world.list_dir(folder) if re.fullmatch(r"\d+(\.\d+){3}", n)]
                return result("browser", True, " ".join([name, dotted(max(versions, default=()))]).strip(),
                              join(folder, program), name=name, path=join(folder, program))
    return result("browser", False, None, "neither under Program Files")


def default_home(world):
    return join(world.env("LOCALAPPDATA") or "", "Programs", HOME_NAME)


def disk(world, home, bridge=False):
    """Room for the program on the home's drive and, with `bridge`, for the build tools on Windows' own."""
    def drive_of(path):
        return ntpath.splitdrive(path)[0].upper()

    def free_gb(path):
        free = world.free_bytes(path)
        return None if free is None else free // GB

    system = (world.env("SystemDrive") or "C:") + "\\"
    asked = [(home, HOME_GB)] + ([(system, BRIDGE_GB)] if bridge else [])
    seen = [(path, need, free_gb(path)) for path, need in asked]
    short = [s for s in seen if s[2] is not None and s[2] < s[1]]
    path, need, free = (short or seen)[0]
    detail = ", ".join("%s %s GB free" % (drive_of(p), "?" if f is None else f) for p, _, f in seen)
    return result("disk", not short, "%s %s GB" % (drive_of(path), "?" if free is None else free), detail, "S4",
                  drive=drive_of(path), free="?" if free is None else free, need=need,
                  other="E:" if drive_of(path) == "D:" else "D:")


def seen_on_usb(world, need, device):
    seen = world.reg_exists(USB + device)
    return result(need, seen, "seen" if seen else None, USB + device)


def ab6(world):
    return seen_on_usb(world, "ab6", AB6)


def ab9(world):
    return seen_on_usb(world, "ab9", AB9)


def base_word(found):
    """The base force feedback plays on, by `look`'s results: "AB6" when the AB6 was seen (the base when both are
    there, as in the service), else "AB9" when the AB9 was, else None. The bindings and the dashboard's joystick
    check go by `ab6` itself: they name that device."""
    return "AB6" if found["ab6"]["ok"] else "AB9" if found["ab9"]["ok"] else None


def mtq(world):
    return seen_on_usb(world, "mtq", MTQ)


def cockpit(world):
    running = world.is_running(COCKPIT)
    return result("cockpit", running, "running" if running else None, COCKPIT)


def smart_app_control(world):
    state = world.reg_value(APP_CONTROL, "VerifiedAndReputablePolicyState")
    words = {0: "off", 1: "on", 2: "evaluation", None: "not on this Windows"}.get(state, "unknown")
    return result("smart_app_control", state != 1, words, "VerifiedAndReputablePolicyState: %s" % state, "S9")


# -- the bridge and its tools --------------------------------------------------------------------

def rust(world):
    folder = join(world.env("CARGO_HOME") or join(world.env("USERPROFILE") or "", ".cargo"), "bin")
    cargo, rustc = join(folder, "cargo.exe"), join(folder, "rustc.exe")
    if not world.is_file(cargo) or not world.is_file(rustc):
        return result("rust", False, None, "no cargo.exe and rustc.exe in " + folder, old=False)
    asking = {"RUSTUP_AUTO_INSTALL": "0"}              # rustup must not fetch a Rust because we asked for its version
    versions = [version_of(world, path, asking) for path in (cargo, rustc)]
    if not all(versions):
        return result("rust", False, None, "rustup is there, but no Rust answers", old=False, path=cargo)
    old = versions[1] < OLDEST_RUST
    return result("rust", not old, dotted(versions[1]), "cargo %s, rustc %s" % tuple(map(dotted, versions)), old=old,
                  version=dotted(versions[1]), path=cargo)


def find_protoc(world):
    installed = join(world.env("LOCALAPPDATA") or "", "Microsoft\\WinGet")
    places = [join(installed, "Links")]
    places += [join(p, "bin") for p in world.folders_like(join(installed, "Packages"), "Google.Protobuf_*")]
    for path in (join(p, "protoc.exe") for p in places):
        if world.is_file(path):
            return path
    return world.which("protoc")


def protoc(world):
    path = find_protoc(world)
    version = version_of(world, path) if path else ()
    return result("protoc", version, dotted(version) or None, path or "not in WinGet's folders and not on PATH",
                  version=dotted(version), path=path)


def cpp(world):
    programs = world.env("ProgramFiles(x86)") or ""
    vswhere = join(programs, "Microsoft Visual Studio\\Installer\\vswhere.exe")
    studio = ()
    if world.is_file(vswhere):
        ran = world.run([vswhere, "-products", "*", "-requires", CPP_TOOLS, "-property", "installationVersion"], QUICK,
                        changes=False)
        studio = max((numbers(line) for line in ran.out.split("\n")), default=()) if ran.code == 0 else ()
    kits = join(programs, "Windows Kits\\10\\Lib")
    sdk = max((numbers(name) for name in world.list_dir(kits)
               if world.is_file(join(kits, name, "um\\x64\\kernel32.lib"))), default=())
    found = "C++ tools %s, Windows SDK %s" % (dotted(studio) or "none", dotted(sdk) or "none")
    return result("cpp", studio and sdk, found if studio or sdk else None, found, studio=dotted(studio), sdk=dotted(sdk))


def bridge(world, repo, python):
    """The bridge of the copy in `repo`, by the repo's own check."""
    script, path = join(repo, "tools\\scsdk.py"), python["fields"].get("path")
    if not path or not world.is_file(script):
        return result("bridge", False, None, "no Python to ask" if not path else "no " + script, fault=False)
    ran = world.run([path, "-X", "utf8", script, "check"], 2 * QUICK, changes=False)
    last = (ran.out.strip().split("\n") or [""])[-1].strip()
    built = ran.code == 0 and last.endswith("bridge: built")
    fault = not built and not last.endswith("bridge: not built")
    return result("bridge", built, "built" if built else None, last or "no answer (%s)" % (ran.why or ran.code),
                  fault=fault)


# -- the one that writes -------------------------------------------------------------------------

def profile_folders(live):
    """The folders in which the write test may have been made: the game's profiles folder, and the two above it."""
    folder = join(live, "user\\client\\0")
    return [folder, join(folder, "controls"), join(folder, "controls", "mappings")]


def take_write_test(world, folder):
    """Remove a write test that a run which was cut off left in a folder: a file of that name with nothing in it. One
    that holds something is not Setup's. Raises OSError."""
    path = join(folder, WRITE_TEST)
    if world.is_file(path) and not world.is_link(path) and not world.file_size(path):
        world.remove_file(path)


def write_test(world, folder):
    """Make an empty file in a folder and remove it at once. Raises OSError when that cannot be done."""
    take_write_test(world, folder)
    path = join(folder, WRITE_TEST)
    world.write_bytes(path, b"", new=True)
    world.remove_file(path)


def mappings_writable(world, live):
    """Whether MOZA.xml can be put into the game's profiles folder: `write_test` there, or in the nearest folder
    above it that exists."""
    folders = profile_folders(live)
    folder = folders[0]
    if not world.is_dir(folder):
        return result("mappings", False, None, "the game has not made %s yet" % folder, folder=folder)
    try:
        for one in folders:
            if world.is_dir(one):
                folder = one
                take_write_test(world, one)
        write_test(world, folder)
    except OSError as e:
        return result("mappings", False, None, type(e).__name__, "S11.game", folder=folder)
    return result("mappings", True, "can be written", folder, folder=folder)


# -- all of them ---------------------------------------------------------------------------------

def is_clone(world, source):
    """A Git clone (a `.git` folder) or a worktree (a `.git` file): it is used in place (plan D5)."""
    path = join(source, ".git")
    return world.is_dir(path) or world.is_file(path)


def program_folder(world, source, home=None):
    """The copy of the repo to look at: the home when the program is there, else the one this runs from."""
    if home is None and not is_clone(world, source):
        home = default_home(world)
    return home if home and world.is_file(join(home, "tools\\scsdk.py")) else source


def look(world, source, home=None, live=None, for_bridge=False):
    """Every check of `NEEDED_BY`, as {id: result}. `source`: the folder this installer runs from; `home` and
    `live`: what the person named, else None; `for_bridge`: count the room the build tools need too."""
    the_python = python(world)
    place = home or (source if is_clone(world, source) else default_home(world))
    found = [windows(world), powershell(world), winget(world), the_python, zstandard(world, the_python),
             pillow(world, the_python), game(world, live, source), browser(world), disk(world, place, for_bridge),
             rust(world), protoc(world), cpp(world), bridge(world, program_folder(world, source, home), the_python),
             ab6(world), ab9(world), mtq(world), cockpit(world), smart_app_control(world), game_closed(world)]
    return {one["id"]: one for one in found}


def row(world, one):
    """The line of W2's table for a result; not for the MOZA devices, which share one (`rows` makes it)."""
    need, ok, fields = one["id"], one["ok"], dict(one["fields"])
    text_id = "W2." + need + ("" if ok else ".no")
    if need == "zstandard" and one["found"] == "built in":
        text_id = "W2.zstandard.own"
    elif need == "rust" and fields["old"]:
        text_id = "W2.rust.old"
    elif need == "bridge" and fields["fault"]:
        text_id = "W2.bridge.fault"
    elif need == "game_closed" and not fields["known"]:
        text_id = "W2.game_closed.unknown"
    elif need == "game_closed" and not ok:
        fields["steps"] = screens.TEXTS["W2.game_closed.two"]
    elif need == "game" and ok:
        room = screens.COLUMN - 4 - len("Star Citizen:  in ") - len(fields["channel"])
        fields["folder"] = screens.short_path(world.shown(fields["folder"]), room)
    return screens.render(text_id, **{name: fields[name] for name in screens.fields_of(text_id)})


def rows(world, found):
    """W2's table for the results of `look`, one line a need, the MOZA devices on one: the base and the MTQ. The base
    is the AB9 only when that is the one this PC has."""
    lines = []
    for need, one in found.items():
        if need == "ab6":
            base = "ab9" if base_word(found) == "AB9" else "ab6"
            seen = {n: screens.TEXTS["W2.moza.yes" if found[n]["ok"] else "W2.moza.no"] for n in (base, "mtq")}
            lines.append("  " + screens.render("W2.moza.ab9" if base == "ab9" else "W2.moza", **seen))
        elif need not in ("ab9", "mtq"):
            lines.append(row(world, one))
    return lines
