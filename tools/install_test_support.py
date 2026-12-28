"""install_test_support - a PC that is only a dict, for the installer's tests (plan T1194, section 14).

    world = FakeWorld(stock_pc())                     a PC with everything section 6 asks for
    world = FakeWorld(stock_pc(runs={"cargo --version": None}))       the same without that answer
    world = FakeWorld({"files": {...}, "runs": {...}})                a PC of its own

The script (each key may be left out):

- `windows` [build, bits]; `env` {name: value}; `python` the Python that runs the installer; `now` an ISO time;
- `reg` {key: {name: value}}: a key exists when it, or one under it, is listed;
- `files` {path: text or bytes}; `dirs` [path]; a file's folders exist by themselves; `links` {path: target};
  `held` [path]: writing, replacing or removing one of these raises PermissionError;
- `free` {"C:": bytes}; `processes` [names], or None when the list cannot be read;
- `runs` {command: answer}. The command is the whole line, or the program's plain name and its arguments
  (`cargo --version`), or the longest beginning of either that is listed with a `*` at its end. The answer is
  a text (exit code 0), [code, text], [None, why], or {"code", "out", "why", "then"}, where `then` is a script
  laid over this one after the run (what an install brings); a list of answers in a tuple gives one a run,
  the last one again and again. **A command that is not listed fails the test.**
- `keys` [answers typed]: with none left, the input is at its end.

What the test reads afterwards: `printed` (every line), `changed` [(method, what)] in order, `ran` [the whole
command lines] with `ran_env` [the variables each was given], and the PC itself (`files`, `reg`, `env_of_user()`).
"""
import datetime
import ntpath
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "install_fixture"
sys.path.insert(0, str(HERE))

from scinstall import world as w  # noqa: E402

PROFILE = "C:\\Users\\example"
LOCAL = PROFILE + "\\AppData\\Local"
PY = LOCAL + "\\Programs\\Python\\Python315\\python.exe"
LIVE = "C:\\Program Files\\Roberts Space Industries\\StarCitizen\\LIVE"
SOURCE = PROFILE + "\\Downloads\\starcitizen-moza-hotas-main"
X86 = "C:\\Program Files (x86)"
CARGO = PROFILE + "\\.cargo\\bin\\"
LAUNCHER_LOG = PROFILE + "\\AppData\\Roaming\\rsilauncher\\logs\\log.log"
VSWHERE = X86 + "\\Microsoft Visual Studio\\Installer\\vswhere.exe"
PROBE = "-c " + w.PYTHON_PROBE
USB = "HKLM\\SYSTEM\\CurrentControlSet\\Enum\\USB\\"
GB = 2 ** 30


def launched(channel, path, day=1):
    """A line of the RSI Launcher's log, as it writes them (invented)."""
    return ('{ "t":"2026-12-%02d 10:00:00.000", "[main][info] ": "[Launcher::launch] Launching Star Citizen %s from '
            '(%s)"  },\r\n' % (day, channel, path.replace("\\", "\\\\")))


def stock_pc(**changes):
    """A script with every need of section 6 met. `changes` are laid over it: a dict's entry of None is taken
    out, any other value replaces the whole key."""
    pc = {
        "windows": [26300, 64], "python": PY, "now": "2026-12-28T11:00:00-08:00",
        "env": {"USERPROFILE": PROFILE, "LOCALAPPDATA": LOCAL, "APPDATA": PROFILE + "\\AppData\\Roaming",
                "TEMP": LOCAL + "\\Temp", "SystemRoot": "C:\\Windows", "SystemDrive": "C:",
                "ProgramFiles": "C:\\Program Files", "ProgramFiles(x86)": X86,
                "PATH": "C:\\Windows\\System32;" + LOCAL + "\\Microsoft\\WindowsApps"},
        "reg": {"HKCU\\Software\\Python\\PythonCore\\3.15\\InstallPath": {"": PY[:-len("python.exe")],
                                                                          "ExecutablePath": PY},
                USB + "VID_346E&PID_1002\\1": {}, USB + "VID_346E&PID_1101\\1": {},
                "HKLM\\SYSTEM\\CurrentControlSet\\Control\\CI\\Policy": {"VerifiedAndReputablePolicyState": 2}},
        "files": {PY: "", PY.replace("python.exe", "pythonw.exe"): "",
                  LOCAL + "\\Microsoft\\WindowsApps\\winget.exe": "", LAUNCHER_LOG: launched("LIVE", LIVE),
                  LIVE + "\\Data.p4k": "", LIVE + "\\Game.log": "",
                  X86 + "\\Microsoft\\Edge\\Application\\msedge.exe": "",
                  X86 + "\\Microsoft\\Edge\\Application\\159.0.4402.78\\msedge.dll": "",
                  X86 + "\\Microsoft\\Edge\\Application\\159.0.4402.9\\msedge.dll": "",
                  CARGO + "cargo.exe": "", CARGO + "rustc.exe": "",
                  LOCAL + "\\Microsoft\\WinGet\\Links\\protoc.exe": "", VSWHERE: "",
                  X86 + "\\Windows Kits\\10\\Lib\\10.0.26100.0\\um\\x64\\kernel32.lib": "",
                  SOURCE + "\\tools\\scsdk.py": ""},
        "dirs": [LIVE + "\\user\\client\\0\\controls\\mappings"],
        "free": {"C:": 140 * GB}, "processes": ["explorer.exe", "mozadeviceservice.exe"],
        "runs": {"powershell -NoLogo*": "5.1.26100.10248\r\n", "winget --version": "v1.30.320\r\n",
                 PY + " " + PROBE: "3.15.3 64\r\n",
                 "python -m pip show Pillow": "Name: Pillow\r\nVersion: 13.0.0\r\n",
                 "cargo --version": "cargo 1.100.1 (abcdef012 2026-11-20)\n",
                 "rustc --version": "rustc 1.100.1 (20ddd0171 2026-11-25)\n",
                 "protoc --version": "libprotoc 36.2\n", "vswhere *": "18.13.12514.329\r\n",
                 "python -X utf8 " + SOURCE + "\\tools\\scsdk.py check":
                     "scsdk: sc-5.0.4 (0123456789ab), 5 files, bridge: built\n"},
        "keys": [],
    }
    return overlaid(pc, changes)


def overlaid(script, changes):
    out = {k: dict(v) if isinstance(v, dict) else v for k, v in script.items()}
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key].update(value)
            out[key] = {k: v for k, v in out[key].items() if v is not None}
        else:
            out[key] = value
    return out


def fold(path):
    return path.replace("/", "\\").rstrip("\\").lower()


class FakeWorld(w.World):
    """The PC of a script (see the top of the file)."""

    def __init__(self, script):
        self.printed, self.changed, self.ran, self.ran_env = [], [], [], []
        self.elapsed = 0.0
        self.script = {}
        self._take(script)

    def _take(self, script):
        self.script = overlaid(self.script, script)
        self.files = {fold(p): (p, d.encode("utf-8") if isinstance(d, str) else d)
                      for p, d in self.script.get("files", {}).items()}
        self.dirs = {fold(p): p for p in self.script.get("dirs", ())}
        self.reg = {k.lower(): (k, dict(v)) for k, v in self.script.get("reg", {}).items()}

    def _keep(self):
        """Write what the run changed back into the script, before another one is laid over it."""
        self.script["files"] = {p: d for p, d in self.files.values()}
        self.script["dirs"] = list(self.dirs.values())
        self.script["reg"] = {k: v for k, v in self.reg.values()}

    def _changes(self, method, what):
        self.changed.append((method, what))

    def env_of_user(self):
        return dict(self.reg.get(w.USER_ENV_KEY.lower(), ("", {}))[1])

    # looking

    def windows(self):
        return tuple(self.script["windows"])

    def this_python(self):
        return self.script["python"]

    def env(self, name):
        return {k.lower(): v for k, v in self.script.get("env", {}).items()}.get(name.lower())

    def reg_exists(self, key):
        return any((k + "\\").startswith(key.lower() + "\\") for k in self.reg)

    def reg_subkeys(self, key):
        under, start = [], key.lower() + "\\"
        for low, (name, _) in self.reg.items():
            if low.startswith(start) and name[len(start):].split("\\")[0] not in under:
                under.append(name[len(start):].split("\\")[0])
        return under

    def reg_value(self, key, name):
        values = self.reg.get(key.lower(), ("", {}))[1]
        return {k.lower(): v for k, v in values.items()}.get(name.lower())

    def is_file(self, path):
        return fold(path) in self.files

    def is_dir(self, path):
        start = fold(path) + "\\"
        return any((p + "\\").startswith(start) for p in self.dirs) or any(p.startswith(start) for p in self.files)

    def is_link(self, path):
        return fold(path) in {fold(p) for p in self.script.get("links", {})}

    def real_path(self, path):
        for link, target in self.script.get("links", {}).items():
            if (fold(path) + "\\").startswith(fold(link) + "\\"):
                return target + path[len(link):]
        return path

    def list_dir(self, path):
        start, names = fold(path) + "\\", {}
        for full in [p for p, _ in self.files.values()] + list(self.dirs.values()):
            if fold(full).startswith(start):
                name = full[len(start):].split("\\")[0]
                names[name.lower()] = name
        return sorted(names.values())

    def read_bytes(self, path):
        if fold(path) not in self.files:
            raise FileNotFoundError(path)
        return self.files[fold(path)][1]

    def file_size(self, path):
        return len(self.read_bytes(path))

    def free_bytes(self, path):
        return self.script.get("free", {}).get(ntpath.splitdrive(path)[0].upper())

    def processes(self):
        running = self.script.get("processes", [])
        return None if running is None else [p.lower() for p in running]

    def now(self):
        return datetime.datetime.fromisoformat(self.script["now"]) + datetime.timedelta(seconds=self.elapsed)

    def monotonic(self):
        return self.elapsed

    def sleep(self, seconds):
        self.elapsed += seconds

    def print_line(self, text):
        self.printed.append(text)

    def read_line(self, prompt):
        keys = self.script.get("keys", [])
        answer = keys.pop(0) if keys else None
        self.printed.extend((prompt + ("" if answer is None else " " + answer)).split("\n"))
        return answer

    # changing

    def _answer(self, args):
        runs = self.script.get("runs", {})
        lines = [" ".join(args), " ".join([w.program_name(args[0])] + args[1:])]
        for line in lines:
            if line in runs:
                return line, runs[line]
        starts = [k for k in runs if k.endswith("*") and any(line.startswith(k[:-1]) for line in lines)]
        if not starts:
            raise AssertionError("the script has no answer for: %s" % lines[1])
        best = max(starts, key=len)
        return best, runs[best]

    def run(self, args, timeout, env=None, attached=False, changes=True, cwd=None, on_line=None):
        args = w.checked_args(args, changes)
        self.ran.append(" ".join(args))
        self.ran_env.append(dict(env or {}))
        if changes:
            self._changes("run", " ".join(args))
        key, answer = self._answer(args)
        if isinstance(answer, tuple):
            if len(answer) > 1:
                self.script["runs"][key] = answer[1:]
            answer = answer[0]
        if isinstance(answer, str):
            answer = {"out": answer}
        elif isinstance(answer, list):
            answer = {"code": answer[0], "out" if answer[0] is not None else "why": answer[1]}
        if answer.get("then"):
            self._keep()
            self._take(answer["then"])
        out = answer.get("out", "").replace("\r\n", "\n").rstrip("\n")
        for line in out.split("\n") if on_line and out else ():
            on_line(line)
        return w.Ran(answer.get("code", 0), "" if attached else out, answer.get("why", ""))

    def _may_write(self, path):
        if fold(path) in {fold(p) for p in self.script.get("held", ())}:
            raise PermissionError(13, "Permission denied", path)

    def write_bytes(self, path, data, new=False, flush=False):
        self._changes("write_bytes", path)
        self._may_write(path)
        if not self.is_dir(ntpath.dirname(path)):
            raise FileNotFoundError(path)
        if new and self.is_file(path):
            raise FileExistsError(path)
        self.files[fold(path)] = (path, bytes(data))

    def replace(self, source, target):
        self._changes("replace", target)
        self._may_write(target)
        data = self.read_bytes(source)
        del self.files[fold(source)]
        self.files[fold(target)] = (target, data)

    def remove_file(self, path):
        self._changes("remove_file", path)
        self._may_write(path)
        folder = ntpath.dirname(path)
        self.read_bytes(path)
        del self.files[fold(path)]
        self.dirs.setdefault(fold(folder), folder)               # the folder stays

    def make_dir(self, path):
        self._changes("make_dir", path)
        self._may_write(path)
        self.dirs[fold(path)] = path

    def remove_dir(self, path):
        self._changes("remove_dir", path)
        if self.list_dir(path):
            raise OSError("not empty: " + path)
        self.dirs.pop(fold(path), None)

    def set_user_env(self, name, value):
        self._changes("set_user_env", name)
        self.reg.setdefault(w.USER_ENV_KEY.lower(), (w.USER_ENV_KEY, {}))[1][name] = value

    def remove_user_env(self, name):
        self._changes("remove_user_env", name)
        self.reg.get(w.USER_ENV_KEY.lower(), ("", {}))[1].pop(name, None)

    def write_shortcut(self, path, target, arguments=(), folder=None, description="", icon=None):
        self._changes("write_shortcut", path)
        self._may_write(path)
        self.files[fold(path)] = (path, w.command_words([target, *arguments]).encode("utf-8"))
