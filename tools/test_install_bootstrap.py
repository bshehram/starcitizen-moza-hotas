"""Tests for the files that run before Python exists: Install.cmd, .gitattributes, tools/scinstall/bootstrap.ps1
and tools/scinstall/VERSION (plan T1194, stage 1; requirements R1, R2, R3, R12 and R22).

    python tools/test_install_bootstrap.py     (or: python -m unittest discover -s tools -p "test_install_bootstrap.py")

The first class reads the files as bytes and runs anywhere. The rest runs them under Windows PowerShell 5.1, always
as copies in a temporary folder with an invented tools/install.py beside them, and is skipped off Windows.

Nothing is installed and winget is never started: a small driver script loads bootstrap.ps1 with a dot, replaces the
functions that reach outside (the registry, winget, the start of a program) and then calls Invoke-Setup. The person's
folder, name and PC in these runs are invented, so a log lands in the temporary folder. Set BOOTSTRAP_TOOL to test
another copy of bootstrap.ps1 (a mutation run).
"""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

try:
    import winreg
except ImportError:                    # not Windows: what needs it is skipped
    winreg = None

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INSTALL_CMD = ROOT / "Install.cmd"
ATTRIBUTES = ROOT / ".gitattributes"
VERSION = HERE / "scinstall" / "VERSION"
BOOTSTRAP = Path(os.environ.get("BOOTSTRAP_TOOL") or HERE / "scinstall" / "bootstrap.ps1").resolve()
WINDOWS = os.name == "nt"
POWERSHELL = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
# A folder name with everything that breaks careless quoting: a space, a quote, &, (, ), !, % and other letters.
AWKWARD = "Sam's Rock & Roll (1)! 100% \u0141\u00f3d\u017a"

S2 = ("You opened this inside the ZIP. Right-click the ZIP, choose Extract All, then double-click Install.cmd in the "
      "new folder.")
INSTALL_LINES = [
    "@echo off",
    "rem Sets up the parts of this repo that you choose. Plain script: open it in Notepad to read it.",
    "title Star Citizen on a MOZA rig: setup",
    'if not exist "%~dp0tools\\scinstall\\bootstrap.ps1" echo ' + S2 + "& pause & exit /b 2",
    '"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass '
    '-File "%~dp0tools\\scinstall\\bootstrap.ps1" %* && ((goto) 2>nul & cmd /c exit 0)',
    'if not "%errorlevel%"=="0" pause & exit /b %errorlevel%',
]
ATTRIBUTE_LINES = [
    "Install.cmd                     text eol=crlf",
    "tools/scinstall/bootstrap.ps1   text eol=crlf",
    "tools/scinstall/VERSION         export-subst",
    "videos/clips                    export-ignore",
]
# Requirement R3's words, the ones section 5.1 adds, and what would be a download of our own (R5).
FORBIDDEN = [
    "Set-ExecutionPolicy", "Unblock-File", "Add-MpPreference", "Set-MpPreference", "RunAs", "reg add", "reg.exe",
    "Invoke-Expression", "iex ", "SmartScreen", "VerifiedAndReputable", "Defender", "EnableLUA", "ConsentPrompt",
    "Set-ItemProperty", "New-ItemProperty", "SetValue", "Invoke-WebRequest", "Invoke-RestMethod", "WebClient",
    "HttpClient", "BitsTransfer", "curl", "http:", "https:",
]
UAC_LOOK = "$rights.uacswitch = $policy.getvalue('enablelua')"
AS_ADMINISTRATOR = ('This was started with "Run as administrator", so it could set up the wrong Windows account. Close '
                    "this window and double-click Install.cmd instead. Nothing was changed.")
POLICIES = "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System"
B0 = """\
Star Citizen on a MOZA rig: setup
This window sets up the parts you choose. It asks before it installs anything.
(If it ever seems stuck: a click inside this window pauses it. Press Enter.)

"""
NEED = """\
This needs Python, a free program from python.org that the parts run on.
%s
"""
P1 = NEED + """\
Install Python 3.15 now, for your user only? About 150 MB, 2 minutes, no
administrator rights. Windows' own installer tool (winget) fetches it.
[Y/n] """
NONE = "I found none on this PC that the parts can use."
STORE = "I found only the Microsoft Store's Python here, which the parts cannot use."
S1 = "This needs 64-bit Windows 10 (22H2) or Windows 11. This PC has %s. Nothing was changed."
W0 = ("Windows' installer tool (winget) is missing on this PC. Either open the Microsoft Store, update 'App Installer', "
      "and run this again; or install Python yourself: python.org/downloads/windows, 'Windows installer (64-bit)' of "
      "the newest version, then run this again.")
W0B = ("Python was not installed (winget ended with %s). Check your internet connection and run this again. Or install "
       "it yourself: python.org/downloads/windows, 'Windows installer (64-bit)' of the newest version, then run this "
       "again.")
W0C = "Leave out the \\ at the end of the folder's name and run this again."
WINGET = ["install", "--id", "Python.Python.3.15", "--exact", "--source", "winget", "--scope", "user",
          "--accept-source-agreements", "--accept-package-agreements", "--override",
          "/passive InstallAllUsers=0 InstallLauncherAllUsers=0 PrependPath=1 Include_test=0"]

STUB = """\
import json, os, sys
with open(os.environ["STUB_OUT"], "w", encoding="utf-8") as f:
    json.dump({"argv": sys.argv[1:], "utf8": sys.flags.utf8_mode, "log": os.environ.get("SCINSTALL_LOG"),
               "tty": [sys.stdin.isatty(), sys.stdout.isatty()], "here": os.path.dirname(os.path.dirname(__file__))}, f)
sys.exit(int(os.environ.get("STUB_EXIT", "0")))
"""

# What every driven run starts from: no Python, no winget, and a stand-in for the start of a program that lets
# through only the Python these tests run on. A test puts its own lines after these.
STAND_INS = """\
$script:RealStart = ${function:Start-Attached}
$script:Pythons = @()
function Get-RegisteredPython { $script:Pythons }
function Get-Rights { $script:Rights }
$script:Rights = New-Object PSObject -Property @{ Elevated = $false; UacSwitch = 1; FilterAdministrator = $null; Sid = '' }
function Test-StorePython { $false }
function Find-Winget { '' }
function Start-Attached([string]$Exe, [string[]]$List) {
    if ($Exe -eq $env:TEST_PYTHON) {
        & $Exe @List
        $script:LastCode = $LASTEXITCODE
        return
    }
    [IO.File]::WriteAllText($env:TEST_STARTED, (ConvertTo-Json @{ exe = $Exe; list = $List }))
    $script:LastCode = $script:WingetCode
    $script:Pythons = $script:PythonsAfter
}
$script:WingetCode = 0
$script:PythonsAfter = @()
"""
# The script's own start of a program again, for the runs that have a Python and so never come to winget.
REAL_START = "${function:Start-Attached} = $script:RealStart\n"
HAVE_WINGET = "function Find-Winget { 'C:\\Fake\\winget.exe' }\n"


def quoted(text):
    return "'" + str(text).replace("'", "''") + "'"


def real_folder(path):
    """The folder by its whole name. Windows' temporary folder may be given by a short one (C:\\Users\\EXAMPL~1\\...),
    and a program that asks where its own file is gets the whole one: the two are the same folder and no other is."""
    assert path.is_dir(), path
    return Path(os.path.realpath(path))


def flat(text):
    return " ".join(text.split())


class TheFiles(unittest.TestCase):
    """Read as bytes; nothing runs."""

    def crlf_lines(self, path):
        data = path.read_bytes()
        self.assertEqual([b for b in data if b > 127], [], "%s is not plain ASCII" % path.name)
        self.assertTrue(data.endswith(b"\r\n"))
        self.assertEqual(data.count(b"\r\n"), data.count(b"\n"), "%s has a line end that is not CRLF" % path.name)
        self.assertEqual(data.count(b"\r\n"), data.count(b"\r"))
        return data.decode("ascii").split("\r\n")[:-1]

    def test_install_cmd_is_the_plans_lines(self):
        self.assertEqual(self.crlf_lines(INSTALL_CMD), INSTALL_LINES)

    def test_bootstrap_is_ascii_with_crlf(self):
        self.assertGreater(len(self.crlf_lines(BOOTSTRAP)), 100)

    def test_no_forbidden_word(self):
        for path in (INSTALL_CMD, BOOTSTRAP):
            text = path.read_text(encoding="ascii").lower()
            if path == BOOTSTRAP:                       # UAC's switch is looked at, in this one place, and never set
                self.assertEqual(text.count(UAC_LOOK), 1)
                text = text.replace(UAC_LOOK, "")
            for word in FORBIDDEN:
                self.assertNotIn(word.lower(), text, "%s in %s" % (word, path.name))

    def test_the_bypass_is_asked_for_once(self):
        self.assertEqual(INSTALL_CMD.read_text(encoding="ascii").count("Bypass"), 1)
        self.assertNotIn("Bypass", BOOTSTRAP.read_text(encoding="ascii"))

    def test_gitattributes_is_these_lines(self):
        self.assertEqual(ATTRIBUTES.read_bytes().replace(b"\r\n", b"\n").decode("ascii"),
                         "\n".join(ATTRIBUTE_LINES) + "\n")

    def test_version_is_one_line(self):
        line = VERSION.read_bytes().replace(b"\r\n", b"\n").decode("ascii")
        if (ROOT / ".git").exists():
            self.assertEqual(line, "$Format:%H %cI$\n")
        else:   # GitHub's ZIP: git archive has put the commit and its date in
            self.assertRegex(line, r"\A(\$Format:%H %cI\$|[0-9a-f]{40} \d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(Z|[+-]\d\d:\d\d))\n\Z")


@unittest.skipUnless(WINDOWS and POWERSHELL.is_file(), "Windows PowerShell 5.1 is not here")
class Runs(unittest.TestCase):
    """A copy of the files in a temporary folder, with an invented install.py and an invented person."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="scinstall-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.source = self.tmp / AWKWARD
        (self.source / "tools" / "scinstall").mkdir(parents=True)
        self.bootstrap = self.source / "tools" / "scinstall" / "bootstrap.ps1"
        shutil.copyfile(BOOTSTRAP, self.bootstrap)
        shutil.copyfile(VERSION, self.bootstrap.with_name("VERSION"))
        self.cmd = self.source / "Install.cmd"
        shutil.copyfile(INSTALL_CMD, self.cmd)
        self.install_py = self.source / "tools" / "install.py"
        self.install_py.write_text(STUB, encoding="utf-8")
        self.stub_out = self.tmp / "stub.json"
        self.started = self.tmp / "started.json"
        person = self.tmp / "Users" / "sam.example"
        self.local = person / "AppData" / "Local"
        self.local.mkdir(parents=True)
        self.env = dict(os.environ, STUB_OUT=str(self.stub_out), TEST_STARTED=str(self.started),
                        TEST_PYTHON=sys.executable, LOCALAPPDATA=str(self.local), USERPROFILE=str(person),
                        USERNAME="sam.example", COMPUTERNAME="PC-EXAMPLE")
        for name in ("SCINSTALL_LOG", "STUB_EXIT", "PSModulePath"):   # a PowerShell 7 parent's module path upsets 5.1
            self.env.pop(name, None)

    def powershell(self, script, *args, **kw):
        kw.setdefault("input", "")
        run = subprocess.run([str(POWERSHELL), "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                              str(script), *args], capture_output=True, text=True, env=self.env, timeout=120, **kw)
        self.assertEqual(run.stderr, "")
        return run

    def driver(self, arguments="", lines=""):
        path = self.tmp / "driver.ps1"
        path.write_text("Set-StrictMode -Version 2\n. %s %s\n%s%s\nInvoke-Setup\nexit $script:ExitCode\n"
                        % (quoted(self.bootstrap), arguments, STAND_INS, lines), encoding="utf-8-sig")
        return path

    def drive(self, arguments="", lines="", typed=""):
        return self.powershell(self.driver(arguments, lines), input=typed)

    def python_lines(self):
        """The Python these tests run on, as a registered one."""
        if not Path(sys.executable).with_name("pythonw.exe").is_file():
            self.skipTest("this Python has no pythonw.exe beside it")
        return "$script:Pythons = @(%s)\n" % quoted(sys.executable)

    def stub(self):
        return json.loads(self.stub_out.read_text(encoding="utf-8"))

    def logs(self):
        return sorted((self.local / "starcitizen-moza-hotas" / "setup" / "logs").glob("*"))

    def said(self, run, words, code):
        """The run ended with these words and this code, in lines of at most 78 characters."""
        self.assertEqual(run.returncode, code, run.stdout)
        self.assertTrue(flat(run.stdout).endswith(words), run.stdout)
        lines = run.stdout.replace("[Y/n] ", "[Y/n] \n").splitlines()   # Enter is not echoed into a pipe
        self.assertLessEqual(max(map(len, lines[-3:])), 78)

    def nothing_started(self):
        self.assertFalse(self.stub_out.exists(), "install.py ran")
        self.assertFalse(self.started.exists(), "winget was started")

    # --- the self test ---

    def test_self_test_passes(self):
        run = self.powershell(self.bootstrap, "-SelfTest", "-Home", "D:\\SC MOZA")
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertRegex(run.stdout, r"(?m)^(39|[4-9]\d) cases, 0 failed$")
        self.nothing_started()
        self.assertEqual(self.logs(), [])

    def test_self_test_can_fail(self):
        text = self.bootstrap.read_text(encoding="ascii")
        self.assertIn("$PythonFloor = '3.12.0'", text)
        self.bootstrap.write_text(text.replace("$PythonFloor = '3.12.0'", "$PythonFloor = '3.9.0'"), encoding="ascii")
        run = self.powershell(self.bootstrap, "-SelfTest")
        self.assertEqual(run.returncode, 1)
        self.assertIn("FAILED", run.stdout)

    def test_self_test_reaches_nothing_outside(self):
        throwing = "".join("function %s { throw 'reached outside' }\n" % name for name in (
            "Get-Windows", "Get-RegisteredPython", "Test-StorePython", "Invoke-Quiet", "Find-Winget", "Start-Attached",
            "Read-Line", "Start-Log", "Write-Note"))
        self.assertEqual(self.drive("-SelfTest", throwing).returncode, 0)

    # --- the hand-over ---

    # --- "Run as administrator" ---

    def test_run_as_administrator_stops_before_anything_else(self):
        for arguments in ("", "-DryRun", "-Check", "-Home 'D:\\SC MOZA'"):
            with self.subTest(arguments):
                run = self.drive(arguments, HAVE_WINGET + self.python_lines() + REAL_START + "$script:Rights.Elevated = $true\n", "y\n")
                self.said(run, AS_ADMINISTRATOR, 2)
                self.assertEqual(flat(run.stdout), AS_ADMINISTRATOR)              # not even the welcome before it
                self.nothing_started()
                self.assertEqual(self.logs(), [])

    def test_where_every_program_is_elevated_it_goes_on(self):
        for more in ("$script:Rights.UacSwitch = 0", "$script:Rights.Sid = 'S-1-5-21-1-2-3-500'", "$script:Rights.Sid = 'S-1-5-21-1-2-3-504'"):
            with self.subTest(more):
                run = self.drive("", self.python_lines() + REAL_START + "$script:Rights.Elevated = $true\n" + more + "\n")
                self.assertEqual((run.returncode, run.stdout), (0, B0))
                self.assertTrue(self.stub_out.exists())
                self.stub_out.unlink()

    def test_the_rights_it_reads_are_this_windows_own(self):
        """The look itself, against what Python sees: whether the token is elevated, UAC's switch and the account."""
        def policy(name):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, POLICIES, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as key:
                    return winreg.QueryValueEx(key, name)[0]
            except OSError:
                return None
        driver = self.tmp / "rights.ps1"
        driver.write_text(". %s\nConvertTo-Json (Get-Rights)\n" % quoted(self.bootstrap), encoding="utf-8-sig")
        got = json.loads(self.powershell(driver).stdout)
        whoami = subprocess.run([str(POWERSHELL.parents[2] / "whoami.exe"), "/user", "/fo", "csv", "/nh"], capture_output=True, text=True)
        self.assertEqual(got.pop("Sid"), whoami.stdout.strip().rsplit(",", 1)[1].strip('"'))
        self.assertEqual(got, {"Elevated": bool(ctypes.windll.shell32.IsUserAnAdmin()), "UacSwitch": policy("EnableLUA"),
                               "FilterAdministrator": policy("FilterAdministratorToken")})

    def test_hands_over_with_its_arguments(self):
        self.env["STUB_EXIT"] = "3"
        run = self.drive("-Home 'D:\\SC MOZA\\' -Live 'E:\\' -Answers 'my answers.json'",
                         self.python_lines() + REAL_START)
        self.assertEqual(run.returncode, 3)
        self.assertEqual(run.stdout, B0)
        got = self.stub()
        self.assertEqual(got["argv"], ["--bootstrap", "--home", "D:\\SC MOZA", "--live", "E:\\",
                                       "--answers", "my answers.json"])
        self.assertEqual(Path(got["here"]), real_folder(self.source))
        self.assertEqual(got["utf8"], 1)
        self.assertEqual([got["log"]], [str(p) for p in self.logs()])

    def test_every_exit_code_comes_through(self):
        for code in (0, 1, 2, 3, -5):
            self.env["STUB_EXIT"] = str(code)
            run = self.drive("", self.python_lines() + REAL_START)
            self.assertEqual(run.returncode & 0xFFFFFFFF, code & 0xFFFFFFFF)

    def test_the_program_keeps_the_window(self):
        """install.py asks questions, so it must get the window itself and not a pipe: the run is given a console of
        its own that shows nothing."""
        driver = self.driver("", self.python_lines() + REAL_START)
        child = subprocess.Popen([str(POWERSHELL), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(driver)],
                                 env=self.env, creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(child.wait(timeout=120), 0)
        self.assertEqual(self.stub()["tty"], [True, True])

    def test_the_real_registry_through_install_cmd(self):
        """The whole chain as a person starts it, in a dry run: the one test that reads the real registry."""
        if not self.registered():
            self.skipTest("no Python that the parts can use is registered on this PC")
        run = self.command('-DryRun -Home "D:\\SC MOZA"')
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(self.stub()["argv"], ["--bootstrap", "--dry-run", "--home", "D:\\SC MOZA"])
        self.assertIsNone(self.stub()["log"])
        self.assertRegex(run.stdout, r"(?m)^Python \d+\.\d+\.\d+ at .*python\.exe: ok$")

    def registered(self):
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"Software\Python\PythonCore", 0,
                                    winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as core:
                    for i in range(winreg.QueryInfoKey(core)[0]):
                        tag = winreg.EnumKey(core, i)
                        folder = Path(winreg.QueryValue(core, tag + r"\InstallPath"))
                        if (re.fullmatch(r"3\.(1[2-9]|[2-9]\d)", tag) and (folder / "python.exe").is_file()
                                and (folder / "pythonw.exe").is_file() and "WindowsApps" not in str(folder)):
                            return True
            except OSError:
                pass
        return False

    # --- a dry run ---

    def test_dry_run_writes_nothing(self):
        before = sorted(self.source.rglob("*"))
        run = self.drive("-DryRun", self.python_lines())
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(self.stub()["argv"], ["--bootstrap", "--dry-run"])
        self.assertIsNone(self.stub()["log"])
        self.assertIn("Starting: tools\\install.py --bootstrap --dry-run\n", run.stdout)
        self.assertFalse((self.local / "starcitizen-moza-hotas").exists())
        self.assertEqual(sorted(self.source.rglob("*")), before)

    def test_check_writes_nothing(self):
        """-Check changes nothing, so it leaves no log either, and install.py is told of none."""
        before = sorted(self.source.rglob("*"))
        run = self.drive("-Check", self.python_lines())
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertEqual(self.stub()["argv"], ["--bootstrap", "--check"])
        self.assertIsNone(self.stub()["log"])
        self.assertFalse((self.local / "starcitizen-moza-hotas").exists())
        self.assertEqual(sorted(self.source.rglob("*")), before)

    def test_dry_run_without_install_py(self):
        self.install_py.unlink()
        python = Path(self.env["USERPROFILE"]) / "Python" / "python.exe"
        python.parent.mkdir()
        python.write_bytes(b"")
        python.with_name("pythonw.exe").write_bytes(b"")
        lines = ("$script:Pythons = @(%s)\nfunction Invoke-Quiet { New-Object PSObject -Property @{ Code = 0; Output = "
                 "\"3.12.10 64`r`n\" } }\n" % quoted(python))
        run = self.drive("-DryRun", lines)
        self.assertEqual(run.returncode, 2, run.stdout)
        self.assertIn("\nPython 3.12.10 at %USERPROFILE%\\Python\\python.exe: ok\n"
                      "Would start: tools\\install.py --bootstrap --dry-run\n"
                      "tools\\install.py is not there, so nothing was started.\n", run.stdout)
        self.assertNotIn("sam.example", run.stdout)

    def test_dry_run_prints_the_install(self):
        run = self.drive("-DryRun", HAVE_WINGET, "y\n")
        self.assertEqual(run.returncode, 2)
        self.assertIn(P1 % NONE, run.stdout)
        self.assertIn("\nWould run: winget %s \"%s\"\n" % (" ".join(WINGET[:-1]), WINGET[-1]), run.stdout)
        self.nothing_started()
        self.assertFalse((self.local / "starcitizen-moza-hotas").exists())

    # --- no Python: screen P1 ---

    def test_yes_installs_and_goes_on(self):
        for typed in ("y\n", "\n", "YES\n", "what\ny\n"):
            self.stub_out.unlink(missing_ok=True)
            after = self.python_lines().replace("Pythons", "PythonsAfter")
            run = self.drive("", HAVE_WINGET + after, typed)
            again = "Type one of: Y, N, Q\n[Y/n] " if typed.startswith("what") else ""
            self.assertEqual(run.stdout, B0 + P1 % NONE + again + "Python %d.%d.%d is installed.\n" % sys.version_info[:3])
            self.assertEqual(run.returncode, 0)
            self.assertEqual(json.loads(self.started.read_text(encoding="utf-8")),
                             {"exe": "C:\\Fake\\winget.exe", "list": WINGET})
            self.assertEqual(self.stub()["argv"], ["--bootstrap"])

    def test_no_and_quit_install_nothing(self):
        no = "Without Python I cannot go on. Nothing was changed.\n"
        quit_ = "Nothing more was changed.\n"
        again = "Type one of: Y, N, Q\n[Y/n] "
        for typed, rest in (("n\n", no), ("No\n", no), ("q\n", quit_), ("", quit_), ("what\nn\n", again + no),
                            ("what\nwhat\ny\n", again + quit_)):
            run = self.drive("", HAVE_WINGET, typed)
            self.assertEqual((run.returncode, run.stdout), (3, B0 + P1 % NONE + rest), repr(typed))
            self.nothing_started()

    def test_an_unattended_run_takes_the_default(self):
        answers = self.tmp / "answers.json"
        after = self.python_lines().replace("Pythons", "PythonsAfter")
        answers.write_text("{}", encoding="ascii")
        run = self.drive("-Answers " + quoted(answers), HAVE_WINGET + after)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertTrue(self.started.exists())
        self.started.unlink()
        answers.unlink()   # a file that is not there answers nothing
        self.assertEqual(self.drive("-Answers " + quoted(answers), HAVE_WINGET + after).returncode, 3)
        self.assertFalse(self.started.exists())

    def test_without_winget(self):
        """Nobody is asked for a yes that cannot be carried out."""
        for lines, why in (("", NONE), ("function Test-StorePython { $true }\n", STORE)):
            run = self.drive("", lines, "y\n")
            self.said(run, W0, 2)
            self.assertIn(B0 + NEED % why, run.stdout)
            self.assertNotIn("[Y/n]", run.stdout)
            self.nothing_started()

    def test_an_install_that_brought_no_python(self):
        for code, shown in ((-1978335226, "0x8A150006"), (0, "0"), (1602, "1602")):
            run = self.drive("", HAVE_WINGET + "$script:WingetCode = %d\n" % code, "y\n")
            self.said(run, W0B % shown, 1)
            self.assertFalse(self.stub_out.exists())

    def test_the_stores_python_is_named(self):
        store = self.local / "Microsoft" / "WindowsApps" / "Python" / "python.exe"
        store.parent.mkdir(parents=True)
        store.write_bytes(b"")
        store.with_name("pythonw.exe").write_bytes(b"")
        never = "function Invoke-Quiet { throw 'the Store Python was started' }\n"
        for lines in ("$script:Pythons = @(%s)\n" % quoted(store) + never, "function Test-StorePython { $true }\n"):
            run = self.drive("", HAVE_WINGET + lines, "n\n")
            self.assertIn(P1 % STORE, run.stdout)
            self.assertEqual(run.returncode, 3)

    def test_a_python_that_does_not_do(self):
        """Too old, 32-bit, mute, without pythonw.exe, or gone: P1 comes, and the log says why."""
        folder = self.tmp / "P"
        folder.mkdir()
        python = folder / "python.exe"
        python.write_bytes(b"")
        (folder / "pythonw.exe").write_bytes(b"")
        quiet = "function Invoke-Quiet { New-Object PSObject -Property @{ Code = %d; Output = '%s' } }\n"
        cases = [(0, "3.11.9 64", "older than 3.12"), (0, "3.13.1 32", "not 64-bit"), (0, "", "it did not say its version"),
                 (1, "3.13.1 64", "it did not say its version")]
        for code, output, why in cases:
            run = self.drive("-DryRun", HAVE_WINGET + "$script:Pythons = @(%s)\n" % quoted(python) + quiet % (code, output), "n\n")
            self.assertEqual(run.returncode, 3, run.stdout)
            self.assertIn(": not used, %s\n" % why, run.stdout)
        (folder / "pythonw.exe").unlink()
        run = self.drive("-DryRun", HAVE_WINGET + "$script:Pythons = @(%s)\n" % quoted(python) + quiet % (0, "3.13.1 64"), "n\n")
        self.assertIn(": not used, no pythonw.exe beside it\n", run.stdout)
        python.unlink()
        run = self.drive("-DryRun", HAVE_WINGET + "$script:Pythons = @(%s)\n" % quoted(python) + quiet % (0, "3.13.1 64"), "n\n")
        self.assertEqual(run.returncode, 3)
        self.assertNotIn("python.exe", run.stdout)

    def test_a_python_that_hangs_is_let_go(self):
        lines = ("$ProbeSeconds = 1\n$ran = Invoke-Quiet %s '-c \"import time;time.sleep(60)\"'\n"
                 "Write-Host \"code $($ran.Code)\"\nexit 0\n" % quoted(sys.executable))
        start = time.monotonic()
        self.assertEqual(self.drive("", lines).stdout, "code -1\n")
        self.assertLess(time.monotonic() - start, 30)

    # --- the stops ---

    def test_an_old_windows(self):
        windows = ("function Get-Windows { New-Object PSObject -Property @{ Major = 10; Minor = 0; Build = %d; Is64 = $%s } "
                   "}\nfunction Get-RegisteredPython { throw 'too late' }\n")
        self.said(self.drive("", windows % (19044, "true")), S1 % "Windows 10, build 19044, 64-bit", 2)
        self.said(self.drive("", windows % (19045, "false")), S1 % "Windows 10, build 19045, 32-bit", 2)
        self.nothing_started()

    def test_no_install_py(self):
        self.install_py.unlink()
        self.said(self.drive("", "function Get-RegisteredPython { throw 'too late' }\n"), S2, 2)

    def test_a_quote_mark_in_a_value(self):
        """-Home "D:\\SC MOZA\\" -DryRun arrives as one value: the dry run asked for must not become a real one."""
        for tail in ('-Home "D:\\SC MOZA\\" -DryRun', '-Live "D:\\SC MOZA\\"', '-Answers "D:\\SC MOZA\\" -DryRun'):
            run = self.command(tail)
            self.assertEqual(run.returncode, 2, run.stdout)
            self.assertIn(W0C, run.stdout)
            self.nothing_started()
            self.assertEqual(self.logs(), [])

    def test_a_switch_typed_wrong_is_refused(self):
        for tail in ("-DryRn", "--dry-run", "dry"):
            run = self.command(tail)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertIn("bootstrap.ps1", run.stderr)   # PowerShell's own words, in the PC's language
            self.nothing_started()

    def test_an_unexpected_error_is_one_sentence(self):
        self.said(self.drive("", "function Get-Windows { throw 'It broke.' }\n"),
                  "Getting ready did not work: It broke. The whole output is in the log.", 1)
        self.assertIn("It broke", self.logs()[0].read_text(encoding="utf-8"))

    # --- the log ---

    def test_the_log_names_nobody(self):
        python = self.python_lines()
        after = python.replace("Pythons", "PythonsAfter")
        run = self.drive("-Home " + quoted(self.env["USERPROFILE"] + "\\SC MOZA"), HAVE_WINGET + after, "y\n")
        self.assertEqual(run.returncode, 0, run.stdout)
        (log,) = self.logs()
        self.assertRegex(log.name, r"\Asetup-20\d{6}-\d{6}\.log\Z")
        data = log.read_bytes()
        self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
        text = data.decode("utf-8")
        for line in text.splitlines():
            self.assertRegex(line, r"\A\d\d:\d\d:\d\d bootstrap: \S")
        for part in ("Windows 1", "PowerShell 5.1", "P1: Y", "running: winget install --id Python.Python.3.15 ",
                     "winget ended with 0", "said: Python ", 'Starting: tools\\install.py --bootstrap --home '
                     '"%USERPROFILE%\\SC MOZA"', "tools\\install.py ended with 0"):
            self.assertIn(part, text)
        self.assertNotIn("sam.example", text.lower())
        self.assertNotIn("pc-example", text.lower())

    def test_no_place_for_a_log_is_no_stop(self):
        (self.local / "starcitizen-moza-hotas").write_text("a file where the folder should be", encoding="ascii")
        self.assertEqual(self.drive("", self.python_lines()).returncode, 0)
        self.assertIsNone(self.stub()["log"])

    # --- Install.cmd ---

    def command(self, tail=""):
        """Install.cmd as Explorer and cmd.exe start it. Its input is NUL, so that pause goes on by itself."""
        shell = os.environ.get("ComSpec", "cmd.exe")
        return subprocess.run('"%s" /d /s /c ""%s" %s"' % (shell, self.cmd, tail), capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, env=self.env, timeout=120)

    def test_install_cmd_alone_as_inside_the_zip(self):
        shutil.rmtree(self.source / "tools")
        run = self.command()
        self.assertEqual(run.returncode, 2)
        lines = run.stdout.splitlines()
        self.assertEqual(lines[0], S2)
        self.assertGreater(len("".join(lines[1:])), 0, "it did not pause")   # pause's words are in the PC's language
        self.assertEqual(run.stderr, "")

    def test_install_cmd_pauses_on_every_code_but_0_and_passes_it_on(self):
        """pause sets the code back to 0, so a failed unattended run would look like a good one."""
        for code in (0, 1, 3, -5):
            self.bootstrap.write_text("exit %d\r\n" % code, encoding="ascii")
            run = self.command()
            self.assertEqual(bool(run.stdout.strip()), code != 0, code)
            self.assertEqual(run.returncode & 0xFFFFFFFF, code & 0xFFFFFFFF)
            self.assertEqual(run.stderr, "", code)

    def test_install_cmd_may_be_deleted_while_it_runs(self):
        """*Remove* deletes the program's folder, this file in it, while cmd.exe is still reading it."""
        self.bootstrap.write_text("Remove-Item -LiteralPath '%s'\r\nexit 0\r\n" % str(self.cmd).replace("'", "''"),
                                  encoding="utf-8-sig")
        run = self.command()
        self.assertFalse(self.cmd.exists())
        self.assertEqual((run.returncode, run.stdout, run.stderr), (0, "", ""))

    def test_install_cmd_typed_at_a_prompt_or_called_leaves_it_open(self):
        """After a good run the window a person typed it in stays, and a batch file that called it goes on."""
        self.bootstrap.write_text("exit 0\r\n", encoding="ascii")
        shell = os.environ.get("ComSpec", "cmd.exe")
        typed = subprocess.run([shell, "/d", "/q"], capture_output=True, text=True, env=self.env, timeout=120,
                               input=".\\Install.cmd\necho code %errorlevel%, still here\n", cwd=self.source)
        self.assertIn("code 0, still here", typed.stdout)
        caller = self.source / "caller.cmd"
        caller.write_text("@call .\\Install.cmd\n@echo code %errorlevel%, still here\n", encoding="ascii")
        run = subprocess.run([shell, "/d", "/c", ".\\caller.cmd"], capture_output=True, text=True, cwd=self.source,
                             stdin=subprocess.DEVNULL, env=self.env, timeout=120)
        self.assertEqual((run.stdout, run.stderr), ("code 0, still here\n", ""))


if __name__ == "__main__":
    unittest.main()
