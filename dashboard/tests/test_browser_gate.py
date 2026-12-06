"""The real-browser gate and the browser tripwire (browser_gate.py; T349, part 1 of T347).

Nothing here starts a browser, and nothing could if the tripwire were broken: every browser path is
in a folder that does not exist (a broken tripwire gives FileNotFoundError, which fails the test),
every launcher (cmd, explorer, PowerShell, ...) is a program in that folder too, a shell=True command
names a program there, `os.startfile`, `os.system` and `os.spawnv` are called through the installed
wrappers with a recorder in place of the real call, and a child process builds its browser path
itself, under a folder that does not exist either. Also checked, by reading the source with ast: every test file loads the tripwire at
import, and every test class that starts a real Edge carries the gate."""
import ast
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import browser_gate as G

TESTS = Path(__file__).resolve().parent
ON = (None, "", "1")                                  # T350 R22: unset, empty or exactly "1" (None: unset)
OFF = ("0", "false", "off", "no", "00", " 1 ", " 1", "1 ", " ", "true", "yes", "on", "01", "1.0", "\t1")


def gate_env(value):
    """os.environ with SCDASH_BROWSER_TESTS set to `value`, or without it when `value` is None."""
    env = {k: v for k, v in os.environ.items() if k != G.VAR}
    if value is not None:
        env[G.VAR] = value
    return env


class Gate(unittest.TestCase):
    def test_the_decision(self):
        """Unset, empty or exactly "1" is on; every other value is off, even one that reads as yes."""
        for value in ON + OFF:
            env = {} if value is None else {G.VAR: value}
            with self.subTest(value=value):
                self.assertIs(G.enabled(env), value in ON)

    def test_it_reads_this_process_environment_by_default(self):
        for value in ON + OFF:
            with self.subTest(value=value), mock.patch.dict(os.environ, gate_env(value), clear=True):
                self.assertIs(G.enabled(), value in ON)

    def test_the_decorator_runs_unless_switched_off(self):
        def make():
            @G.real_browser
            class Probe(unittest.TestCase):
                def test_it(self):
                    pass
            return Probe
        for value in ON + ("0", "false", "off", " 1 "):
            with self.subTest(value=value), mock.patch.dict(os.environ, gate_env(value), clear=True):
                probe = make()
                result = unittest.TestResult()
                unittest.defaultTestLoader.loadTestsFromTestCase(probe).run(result)
                if value in ON:
                    self.assertFalse(getattr(probe, "__unittest_skip__", False))
                    self.assertEqual((result.testsRun, result.skipped), (1, []))
                else:
                    self.assertTrue(probe.__unittest_skip__)
                    self.assertEqual([why for _, why in result.skipped], [G.REASON])

    def test_the_reason_names_the_variable_and_the_values_that_run(self):
        for words in ("switched off", "SCDASH_BROWSER_TESTS", "other than empty or 1", "unset, empty or 1 runs",
                      "says so in its report"):
            self.assertIn(words, G.REASON)
        self.assertNotIn("until", G.REASON)

    def test_the_status_line_follows_the_variable(self):
        for value in ON:
            with self.subTest(value=value), mock.patch.dict(os.environ, gate_env(value), clear=True):
                self.assertIn("[browser tests: ON (SCDASH_BROWSER_TESTS unset, empty or 1)", G.status())
        for value in ("0", "false", " 1 "):
            with self.subTest(value=value), mock.patch.dict(os.environ, gate_env(value), clear=True):
                line = G.status()
                self.assertIn("[browser tests: OFF (SCDASH_BROWSER_TESTS=%r, switched off" % value, line)
                self.assertIn("they skip", line)

    def test_a_base_class_gate_holds_for_its_subclasses(self):
        with mock.patch.dict(os.environ, {G.VAR: "0"}):
            @G.real_browser
            class Base(unittest.TestCase):
                pass

        class Child(Base):
            def test_it(self):
                pass
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(Child).run(result)
        self.assertEqual([why for _, why in result.skipped], [G.REASON])


class Tripwire(unittest.TestCase):
    """The refusals of a run with the gate off. Each test switches the gate off itself, through the
    variable (so the Python children it starts are off too), and so runs whatever the run's setting."""

    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="scdash-tripwire-")
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.nowhere = self.root / "nowhere"          # never made: nothing in it can start
        self.log = self.root / "refusals.txt"
        p = mock.patch.dict(os.environ, {G.REFUSALS_ENV: str(self.log), G.VAR: "0"})
        p.start()
        self.addCleanup(p.stop)
        self.assertFalse(G.enabled())
        for k in G.NAMED_ENV:
            if k in os.environ:
                q = mock.patch.dict(os.environ)
                q.start()
                self.addCleanup(q.stop)
                os.environ.pop(k)

    def test_it_is_armed_in_this_process(self):
        self.assertTrue(G.armed())
        for name in ("system", "spawnv", "execv", "startfile"):
            fn = getattr(os, name, None)
            if fn is not None:
                self.assertTrue(hasattr(fn, G.MARK), "os.%s is not guarded" % name)
        self.assertEqual(os.environ["PYTHONPATH"].split(os.pathsep)[0], str(G.SITE))

    def test_subprocess_refuses_a_browser_before_any_process(self):
        for name in ("msedge.exe", "MSEdge.EXE", "chrome.exe", "chromium", "google-chrome", "firefox.exe"):
            path = str(self.nowhere / name)
            for how, call in (("Popen list", lambda: subprocess.Popen([path])),
                              ("run string", lambda: subprocess.run('"%s" --headless=new about:blank' % path)),
                              ("check_output", lambda: subprocess.check_output([path, "--version"])),
                              ("executable=", lambda: subprocess.Popen(["anything"], executable=path)),
                              ("a generator", lambda: subprocess.Popen(a for a in [path, "--headless"])),
                              ("a map", lambda: subprocess.Popen(map(str, [Path(path), "--headless"])))):
                with self.subTest(name=name, how=how):
                    with self.assertRaises(G.BrowserLaunchRefused) as cm:
                        call()
                    self.assertIn("T347", str(cm.exception))
                    self.assertIn(name, str(cm.exception))

    def test_the_default_browser_routes_are_refused(self):
        """A launcher (a program in a folder that does not exist) with a web address or a browser."""
        url = "http://127.0.0.1:1/"
        launcher = lambda name: str(self.nowhere / name)   # noqa: E731
        for how, args in (("cmd start", [launcher("cmd.exe"), "/c", "start", "", url]),
                          ("cmd start edge", [launcher("cmd.exe"), "/c", "start microsoft-edge:" + url]),
                          ("explorer", [launcher("explorer.exe"), url]),
                          ("explorer page", [launcher("explorer.exe"), r"C:\x\page.html"]),
                          ("rundll32", [launcher("rundll32.exe"), "url.dll,FileProtocolHandler", url]),
                          ("powershell", [launcher("powershell.exe"), "-Command", "Start-Process '%s'" % url]),
                          ("pwsh", [launcher("pwsh.exe"), "-c", "Start-Process('%s')" % url]),
                          ("a bare --browser=", [launcher("cmd.exe"), "/c", "x", "--browser=msedge"]),
                          ("one string", '"%s" /c start "" %s' % (launcher("cmd.exe"), url))):
            with self.subTest(how=how), self.assertRaises(G.BrowserLaunchRefused):
                subprocess.Popen(args)
        # shell=True: the program here is no launcher, so only the shell flag can refuse it; were
        # it not refused, cmd would only fail to find the program in a folder that does not exist.
        with self.assertRaises(G.BrowserLaunchRefused):
            subprocess.run('"%s" %s' % (self.nowhere / "tool.exe", url), shell=True, capture_output=True)

    def test_other_programs_pass_whatever_their_words(self):
        for args in ([str(self.nowhere / "tasklist.exe"), "/fi", "imagename eq msedge.exe"],
                     [str(self.nowhere / "git.exe"), "log", "--grep=firefox"],
                     [str(self.nowhere / "reg.exe"), "query", r"HKLM\SOFTWARE\Microsoft\Windows\App Paths\chrome.exe"],
                     [str(self.nowhere / "tool.exe"), "http://127.0.0.1:1/"]):
            with self.subTest(args=args), self.assertRaises(FileNotFoundError):
                subprocess.Popen(args)
        r = subprocess.run([sys.executable, "-c", "x = 'chrome'", "--browser=" + str(self.nowhere / "msedge.exe")],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.log.exists(), "nothing was refused")

    def test_a_refusal_is_said_on_stderr(self):
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err), self.assertRaises(G.BrowserLaunchRefused):
            subprocess.Popen([str(self.nowhere / "msedge.exe")])
        self.assertIn("[browser_gate, pid %d] refused to start a browser" % os.getpid(), err.getvalue())

    def test_the_refusal_is_not_an_oserror(self):
        self.assertTrue(issubclass(G.BrowserLaunchRefused, RuntimeError))
        self.assertFalse(issubclass(G.BrowserLaunchRefused, OSError))

    def test_a_browser_named_in_the_environment_is_refused_whatever_its_name(self):
        path = self.nowhere / "renamed.bin"
        with self.assertRaises(FileNotFoundError):
            subprocess.Popen([str(path)])
        for var in G.NAMED_ENV:
            with self.subTest(var=var), mock.patch.dict(os.environ, {var: '"%s"' % path}):
                with self.assertRaises(G.BrowserLaunchRefused):
                    subprocess.Popen([str(path)])

    def test_stand_ins_and_other_programs_go_through(self):
        for name in ("fakebrowser.cmd", "notabrowser.exe", "chromeless.exe", "edge-notes.exe", "msedge.exe.txt"):
            with self.subTest(name=name), self.assertRaises(FileNotFoundError):
                subprocess.Popen([str(self.nowhere / name)])
        r = subprocess.run([sys.executable, "-c", "print('scdash-edge-x --user-data-dir=C:/t/scdash-edge-1')"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(self.log.exists(), "nothing was refused")

    def test_each_refusal_is_written_down(self):
        with self.assertRaises(G.BrowserLaunchRefused):
            subprocess.Popen([str(self.nowhere / "msedge.exe")])
        lines = G.refusals(self.log)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("subprocess: %s" % (self.nowhere / "msedge.exe"), lines[0])
        self.assertIn("pid %d" % os.getpid(), lines[0])

    def test_startfile_system_and_the_os_calls_refuse_before_the_call(self):
        """Through the installed wrappers, with a recorder put in place of the real call (the
        wrapper calls the function in its MARK attribute), so nothing could start even if the
        wrapper let a call through."""
        calls = []

        def recorder(*a, **kw):
            calls.append(a)
            return 0
        if hasattr(os, "startfile"):
            self.assertEqual(getattr(os.startfile, G.KIND), "startfile")
            with mock.patch.object(os.startfile, G.MARK, recorder):
                for target in ("http://127.0.0.1:1/", "HTTPS://example.invalid/", "file:///C:/x/a.txt", "about:blank",
                               "microsoft-edge:http://127.0.0.1:1/", r"C:\x\page.html", r"C:\x\card.SVG",
                               r"C:\x\paper.pdf", str(self.nowhere / "msedge.exe")):
                    with self.subTest(target=target), self.assertRaises(G.BrowserLaunchRefused):
                        os.startfile(target)
                with self.assertRaises(G.BrowserLaunchRefused):
                    os.startfile(str(self.nowhere / "explorer.exe"), "open", "http://127.0.0.1:1/")
                self.assertEqual(calls, [])
                os.startfile(r"C:\x\notes.txt")
                os.startfile(str(self.root), "explore")
                self.assertEqual(len(calls), 2, "a file that is no web page, and a folder, go through")
        calls.clear()
        self.assertEqual(getattr(os.system, G.KIND), "shell")
        with mock.patch.object(os.system, G.MARK, recorder):
            for command in ('start "" "%s" http://127.0.0.1:1/' % (self.nowhere / "chrome.exe"),
                            "start http://127.0.0.1:1/", "start microsoft-edge:http://127.0.0.1:1/",
                            "explorer https://example.invalid/"):
                with self.subTest(command=command), self.assertRaises(G.BrowserLaunchRefused):
                    os.system(command)
            self.assertEqual(calls, [])
            os.system("echo nothing")
            self.assertEqual(len(calls), 1)
        if hasattr(os, "spawnv"):
            self.assertEqual(getattr(os.spawnv, G.KIND), "program")
            with mock.patch.object(os.spawnv, G.MARK, recorder):     # (not `spawn`: test_actions_step reads that as a service)
                with self.assertRaises(G.BrowserLaunchRefused):
                    os.spawnv(os.P_NOWAIT, str(self.nowhere / "msedge.exe"), ["msedge.exe", "--headless"])
                with self.assertRaises(G.BrowserLaunchRefused):
                    os.spawnv(os.P_NOWAIT, str(self.nowhere / "cmd.exe"), ["cmd", "/c", "start", "http://127.0.0.1:1/"])
                os.spawnv(os.P_NOWAIT, str(self.nowhere / "tasklist.exe"), ["tasklist", "/fi", "imagename eq msedge.exe"])
                self.assertEqual(len(calls), 2)

    def test_a_real_sitecustomize_behind_ours_still_runs(self):
        other = self.root / "theirs"
        other.mkdir()
        (other / "sitecustomize.py").write_text("import os\nos.environ['SCDASH_T_THEIRS'] = 'ran'\n", encoding="utf-8")
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(G.SITE), str(other)]))
        code = ("import os, subprocess; print(os.environ.get('SCDASH_T_THEIRS'), "
                "hasattr(subprocess.Popen._execute_child, '__browser_tripwire__'))")
        r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split(), ["ran", "True"], r.stderr)

    def test_a_python_child_carries_it(self):
        code = "import subprocess; print(hasattr(subprocess.Popen._execute_child, '__browser_tripwire__'))"
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.strip(), "True", r.stderr)

    def test_a_python_child_refuses_and_writes_it_down(self):
        child = ("import os, subprocess, sys\n"
                 "subprocess.Popen([os.path.join(sys.argv[1], 'ms' + 'edge.exe')])\n")   # built here: the parent never sees it
        r = subprocess.run([sys.executable, "-c", child, str(self.nowhere)], capture_output=True, text=True, timeout=60)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("BrowserLaunchRefused", r.stderr)
        self.assertNotIn("FileNotFoundError", r.stderr)
        lines = G.refusals(self.log)
        self.assertEqual(len(lines), 1, lines)
        self.assertNotIn("pid %d," % os.getpid(), lines[0], "written by the child")


class Children(unittest.TestCase):
    def test_arm_children_puts_the_folder_first_once(self):
        env = {}
        G.arm_children(env)
        self.assertEqual(env["PYTHONPATH"], str(G.SITE))
        G.arm_children(env)
        self.assertEqual(env["PYTHONPATH"], str(G.SITE))
        env = {"PYTHONPATH": "C:/a" + os.pathsep + "C:/b"}
        G.arm_children(env)
        self.assertEqual(env["PYTHONPATH"].split(os.pathsep), [str(G.SITE), "C:/a", "C:/b"])

    def test_the_folder_holds_only_the_site_hook(self):
        self.assertEqual(sorted(p.name for p in G.SITE.iterdir() if p.name != "__pycache__"), ["sitecustomize.py"])

    def test_it_is_armed_with_the_gate_off_and_with_it_on(self):
        """T350 R19: the gate on no longer disarms it (it then lets the helper's own starts through).
        The gate is turned on by patching enabled(), never through SCDASH_BROWSER_TESTS."""
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", G.VAR)}
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import subprocess, browser_gate as g; "
                "print(g.install(), g.armed(), 'PYTHONPATH' in __import__('os').environ)")
        r = subprocess.run([sys.executable, "-c", code, str(TESTS)], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split(), ["True", "True", "True"], r.stderr)
        with mock.patch.object(G, "enabled", return_value=True):
            self.assertTrue(G.install())
            self.assertTrue(G.armed())
            self.assertIn("only through tools/headless.py", G.status())


class FromTheHelper(unittest.TestCase):
    """T350 R19: with the gate on, a browser start is let through only from inside tools/headless.py's
    own launch call, in that thread; with the gate off, never. Every browser here is a path in a folder
    that does not exist, so a start let through ends in FileNotFoundError and nothing runs. The gate is
    turned on and off by patching enabled(), except in test_the_variable_decides_end_to_end, which sets
    SCDASH_BROWSER_TESTS itself (T350 R22) behind the same folder that does not exist. Also T349's review leftovers:
    a generator command reaches Popen whole, a page in parentheses, batch files, shell=1."""

    def setUp(self):
        d = tempfile.TemporaryDirectory(prefix="scdash-tripwire-")
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.nowhere = self.root / "nowhere"          # never made: nothing in it can start
        self.edge = str(self.nowhere / "msedge.exe")
        p = mock.patch.dict(os.environ, {G.REFUSALS_ENV: str(self.root / "refusals.txt")})
        p.start()
        self.addCleanup(p.stop)
        for k in G.NAMED_ENV:
            if k in os.environ:
                q = mock.patch.dict(os.environ)
                q.start()
                self.addCleanup(q.stop)
                os.environ.pop(k)
        self.assertTrue(G.armed())
        self.helper = G.helper()
        self.assertIsNotNone(self.helper, "tools/headless.py loads")

    def gate(self, on):
        return mock.patch.object(G, "enabled", return_value=on)

    def test_the_helper_is_this_repos_own(self):
        self.assertEqual(G.HELPER, TESTS.parent.parent / "tools" / "headless.py")
        self.assertTrue(G._same_file(self.helper.__file__, G.HELPER))
        self.assertIs(sys.modules["headless"], self.helper)

    def test_gate_on_outside_the_helper_is_refused(self):
        with self.gate(True), mock.patch.object(self.helper, "in_launch", return_value=False):
            with self.assertRaises(G.BrowserLaunchRefused) as cm:
                subprocess.Popen([self.edge, "--headless=new"])
        self.assertIn("only through tools/headless.py", str(cm.exception))

    def test_gate_on_inside_the_helper_reaches_the_program(self):
        with self.gate(True), mock.patch.object(self.helper, "in_launch", return_value=True):
            with self.assertRaises(FileNotFoundError):
                subprocess.Popen([self.edge, "--headless=new"])

    def quiet_guard(self):
        """The helper's guard with a fake account read (count 0), a state folder of the test's own and no
        canary hold (R14), so headless.start and headless.run reach the program in the folder that does
        not exist; the real account and state folder are never read."""
        for p in (mock.patch.dict(os.environ, {self.helper.STATE_ENV: str(self.root / "state")}),
                  mock.patch.object(self.helper, "ACCOUNT_READER", lambda: {"bad": 0, "locked": False, "age_s": 9}),
                  mock.patch.object(self.helper, "CANARY_S", 0.0)):
            p.start()
            self.addCleanup(p.stop)

    def test_gate_off_nothing_is_let_through(self):
        with self.gate(False), mock.patch.object(self.helper, "in_launch", return_value=True):
            with self.assertRaises(G.BrowserLaunchRefused):
                subprocess.Popen([self.edge])
        self.quiet_guard()
        with self.gate(False), self.assertRaises(G.BrowserLaunchRefused):
            self.helper.run(self.edge, self.root / "p1", ["--screenshot=x.png"], timeout=5)

    def test_the_variable_decides_end_to_end(self):
        """T350 R22 through SCDASH_BROWSER_TESTS itself, not a patched enabled(): unset, empty or "1" lets
        the helper's own start reach the program (here one in a folder that does not exist, so nothing
        runs) and still refuses a start from outside it; any other value refuses both, naming the
        variable."""
        for value in ON:
            with self.subTest(value=value), mock.patch.dict(os.environ, gate_env(value), clear=True):
                with mock.patch.object(self.helper, "in_launch", return_value=True), \
                        self.assertRaises(FileNotFoundError):
                    subprocess.Popen([self.edge, "--headless=new"])
                with mock.patch.object(self.helper, "in_launch", return_value=False), \
                        self.assertRaises(G.BrowserLaunchRefused) as cm:
                    subprocess.Popen([self.edge, "--headless=new"])
                self.assertIn("only through tools/headless.py", str(cm.exception))
        for value in ("0", "false", "off", "no", " 1 "):
            for inside in (True, False):
                with self.subTest(value=value, inside=inside), \
                        mock.patch.dict(os.environ, gate_env(value), clear=True), \
                        mock.patch.object(self.helper, "in_launch", return_value=inside), \
                        self.assertRaises(G.BrowserLaunchRefused) as cm:
                    subprocess.Popen([self.edge, "--headless=new"])
                self.assertIn("SCDASH_BROWSER_TESTS is set to a value other than empty or 1", str(cm.exception))

    def test_the_helpers_own_launches_are_let_through_in_their_thread_only(self):
        import threading
        self.quiet_guard()
        with self.gate(True):
            with self.assertRaises(FileNotFoundError):
                self.helper.start(self.edge, self.root / "p1", ["about:blank"])
            with self.assertRaises(FileNotFoundError):
                self.helper.run(self.edge, self.root / "p2", ["--screenshot=x.png"], timeout=5)
            with self.assertRaises(G.BrowserLaunchRefused):
                subprocess.Popen([self.edge])
            inside, release, got = threading.Event(), threading.Event(), []

            def hold(cmd, **kw):                       # the helper's run seam: called inside its launch
                inside.set()
                release.wait(10)
                return subprocess.CompletedProcess(cmd, 0)
            with mock.patch.object(self.helper, "_run", hold):
                t = threading.Thread(target=lambda: got.append(self.helper.run(self.edge, self.root / "p3", [], timeout=5)))
                t.start()
                try:
                    self.assertTrue(inside.wait(10))
                    with self.assertRaises(G.BrowserLaunchRefused):    # another thread is inside, not this one
                        subprocess.Popen([self.edge])
                finally:
                    release.set()
                    t.join(10)
            self.assertEqual(len(got), 1, "the other thread's run went through")

    def test_os_calls_follow_the_same_rule(self):
        calls = []
        rec = lambda *a, **kw: calls.append(a) or 0           # noqa: E731
        fn = os.system
        with mock.patch.object(fn, G.MARK, rec):
            with self.gate(True), mock.patch.object(self.helper, "in_launch", return_value=False):
                with self.assertRaises(G.BrowserLaunchRefused):
                    fn('"%s"' % self.edge)
            with self.gate(True), mock.patch.object(self.helper, "in_launch", return_value=True):
                fn('"%s"' % self.edge)
        self.assertEqual(calls, [('"%s"' % self.edge,)])

    def test_a_headless_from_another_file_is_not_trusted(self):
        import types
        fake = types.ModuleType("headless")
        fake.__file__ = str(self.root / "elsewhere" / "headless.py")
        fake.in_launch = lambda: True
        with mock.patch.dict(sys.modules, {"headless": fake}), self.gate(True):
            self.assertIsNone(G.helper())
            self.assertFalse(G.from_helper())
            with self.assertRaises(G.BrowserLaunchRefused):
                subprocess.Popen([self.edge])

    def test_a_generator_command_naming_no_browser_reaches_popen_whole(self):
        r = subprocess.run(x for x in [sys.executable, "-c", "pass"])
        self.assertEqual(r.returncode, 0)
        r = subprocess.run(map(str, [sys.executable, "-c", "import sys; sys.exit(len(sys.argv))", "a"]))
        self.assertEqual(r.returncode, 2, "every word arrived")

    def test_a_page_in_parentheses_is_a_web_page(self):
        word = r"Start-Process('C:\x\page.html')"
        self.assertEqual(G.launch_refusal([str(self.nowhere / "powershell.exe"), "-c", word]), word)
        with self.assertRaises(G.BrowserLaunchRefused):
            subprocess.Popen([str(self.nowhere / "pwsh.exe"), "-c", word])

    def test_a_batch_file_handed_a_browser_is_refused_and_a_url_passes(self):
        for wrapper in ("wrapper.cmd", "Wrapper.BAT"):
            bat = str(self.nowhere / wrapper)
            with self.subTest(wrapper=wrapper):
                self.assertEqual(G.launch_refusal([bat, r"C:\x\msedge.exe", "--headless"]), r"C:\x\msedge.exe")
                self.assertEqual(G.launch_refusal('"%s" "C:\\y\\chrome.exe" about:blank' % bat), "C:\\y\\chrome.exe")
                self.assertIsNone(G.launch_refusal([bat, "http://127.0.0.1:1/", "C:\\x\\page.html"]))
                self.assertIsNone(G.launch_refusal('"%s" http://127.0.0.1:1/' % bat))
                self.assertIsNone(G.launch_refusal(["C:\\b\\msedge-tools.cmd"]), "the batch file's own name is no browser word")
                with self.assertRaises(G.BrowserLaunchRefused):
                    subprocess.Popen([bat, r"C:\x\msedge.exe"])

    def test_shell_given_as_one_is_read_as_a_shell(self):
        url = "http://127.0.0.1:1/"
        for shell in (1, True, "yes"):
            with self.subTest(shell=shell), self.assertRaises(G.BrowserLaunchRefused):
                subprocess.run('"%s" %s' % (self.nowhere / "tool.exe", url), shell=shell, capture_output=True)


# ------------------------------------------------------------------ the source, read with ast

def _top_imports(tree):
    """Names of the modules a module imports at import time (not inside a function or class)."""
    out, todo = set(), list(tree.body)
    while todo:
        node = todo.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.Import):
            out.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out.add(node.module.split(".")[0])
        todo.extend(ast.iter_child_nodes(node))
    return out


def files_without_the_tripwire(folder):
    """Test files in `folder` that do not import browser_gate at import time, directly or through a
    module of the folder that does."""
    imports = {p.stem: _top_imports(ast.parse(p.read_text(encoding="utf-8"))) for p in folder.glob("*.py")}
    loads = {"browser_gate"}
    grew = True
    while grew:
        grew = False
        for mod, names in imports.items():
            if mod not in loads and names & loads:
                loads.add(mod)
                grew = True
    return sorted(m + ".py" for m in imports if m.startswith("test_") and m not in loads)


def _starts_edge(node):
    return any(isinstance(n, ast.Call) and (getattr(n.func, "id", None) == "Edge" or getattr(n.func, "attr", None) == "Edge")
               for n in ast.walk(node))


def ungated_browser_classes(source):
    """Test classes in `source` that start a real Edge (an `Edge(...)` call, in the class or a base
    class of the module) and carry no `real_browser` gate (on the class or a base of the module)."""
    classes = {n.name: n for n in ast.parse(source).body if isinstance(n, ast.ClassDef)}

    def bases(c):
        return [classes[b.id] for b in c.bases if isinstance(b, ast.Name) and b.id in classes]

    def any_up(c, test, seen=()):
        return test(c) or any(any_up(b, test, seen + (c.name,)) for b in bases(c) if b.name not in seen)

    def is_test(c):
        return any(ast.unparse(b).endswith("Case") for b in c.bases)

    def gated(c):
        return any(ast.unparse(d).endswith("real_browser") for d in c.decorator_list)
    return sorted(c.name for c in classes.values()
                  if any_up(c, is_test) and any_up(c, _starts_edge) and not any_up(c, gated))


# Classes that construct Edge with subprocess.Popen replaced by a Python stand-in.
STAND_IN_EDGES = {"test_page_browser.py": {"EdgeHarness"}}


class TheSource(unittest.TestCase):
    def test_every_test_file_loads_the_tripwire(self):
        self.assertEqual(files_without_the_tripwire(TESTS), [])

    def test_every_class_that_starts_a_real_edge_is_gated(self):
        found = {}
        for p in sorted(TESTS.glob("test_*.py")):
            left = set(ungated_browser_classes(p.read_text(encoding="utf-8"))) - STAND_IN_EDGES.get(p.name, set())
            if left:
                found[p.name] = sorted(left)
        self.assertEqual(found, {}, "a class that starts a real browser needs @browser_gate.real_browser")

    def test_the_checks_can_fail(self):
        src = ("import unittest\nimport browser_gate\nimport test_page_browser as T\n"
               "class Base(unittest.TestCase):\n    def setUp(self):\n        self.edge = T.Edge(T.find_edge())\n"
               "@browser_gate.real_browser\nclass Gated(Base):\n    pass\n"
               "class Ungated(Base):\n    pass\n"
               "class Helper:\n    def go(self):\n        return Edge('x')\n")
        self.assertEqual(ungated_browser_classes(src), ["Base", "Ungated"])
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "helper.py").write_text("import browser_gate\n", encoding="utf-8")
            (d / "test_a.py").write_text("import helper\n", encoding="utf-8")
            (d / "test_b.py").write_text("def f():\n    import browser_gate\n", encoding="utf-8")
            (d / "test_c.py").write_text("import os\n", encoding="utf-8")
            self.assertEqual(files_without_the_tripwire(d), ["test_b.py", "test_c.py"])


if __name__ == "__main__":
    unittest.main()
