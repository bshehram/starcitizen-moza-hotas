"""`scdash.py close` and `guide_window.py close`: the part's own window asked to close, and its browser waited for
(plan T1194: Setup runs them before it takes a part away).

No real browser: the stand-in of test_window_game, with a window off every display and Chromium's singleton window
titled with a temporary profile folder. The tests' fence keeps the user's own profile folder out of every look."""
import contextlib
import importlib.util
import io
import os
import subprocess
import sys
import unittest
from unittest import mock

import scdash_testlib                                  # noqa: F401 - it sets the tests' fence
import test_service_helpers as h
import test_window_game as tw
from scdash import config, service, window, winutil

GUIDE_WINDOW = h.REPO / "tools" / "guide_window.py"


@unittest.skipUnless(winutil.IS_WINDOWS, "the window, its processes and WM_CLOSE are Windows")
class Close(unittest.TestCase):
    def setUp(self):
        self.inst = h.Instance()
        self.addCleanup(self.inst.cleanup)
        self.inst.data.mkdir(parents=True)
        self.fake = tw.StandIns(self.inst.dir)
        self.addCleanup(self.fake.cleanup)
        self.profile = (self.inst.dir / "profile").resolve()
        self.config({"profile": str(self.profile)})

    def config(self, settings):
        service.write_json(self.inst.data / "config.json", {"port": self.inst.port, "window": settings})

    def open(self, profile=None, **behave):
        return self.fake.start_other(profile or self.profile, self.inst.port, **dict({"lockfile": True}, **behave))

    def close(self):
        return h.cli("close", "--data", self.inst.data)

    def guide(self, *more):
        return subprocess.run([sys.executable, "-B", str(GUIDE_WINDOW), "close", *more], cwd=str(h.REPO),
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def test_the_window_closes_and_its_browser_has_ended(self):
        mine, other = self.open(), self.open(self.inst.dir / "a browser of the person")
        got = self.close()
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "Closed the dashboard's window (pid %d)." % mine.pid))
        self.assertIsNotNone(mine.poll(), "it returned before the browser had ended")
        self.assertFalse(window.lock_file(self.profile).exists())
        self.assertIsNone(other.poll())
        self.assertFalse(self.fake.has(other, "closed"), "another browser was asked to close")

    def test_no_window_is_no_fault(self):
        got = self.close()
        self.assertEqual((got.returncode, got.stdout.strip()), (0, "No dashboard window is open."))

    def test_one_that_stays_open_is_said_and_left_running(self):
        mine = self.open(ignore_close=True)
        self.assertEqual(window.close_profile(self.profile, seconds=1.0), ("open", mine.pid))
        self.assertTrue(self.fake.has(mine, "closed"), "it was not even asked")
        self.assertIsNone(mine.poll())

    def test_two_that_claim_the_folder_are_left_alone(self):
        both = [self.open(lockfile=False), self.open(lockfile=False)]
        self.assertEqual(window.close_profile(self.profile, seconds=1.0), ("unclear", None))
        self.assertFalse([one for one in both if self.fake.has(one, "closed")])

    def test_the_window_of_another_copys_dashboard_stays_open(self):
        """Every copy's window runs from the same folder. What answers on the port belongs to another data folder."""
        mine = self.open()
        info = {"port_user": "scdash", "healthy": False, "port": self.inst.port}
        spec = importlib.util.spec_from_file_location("scdash_command", h.SCRIPT)
        command = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(command)
        said = io.StringIO()
        with mock.patch.object(service, "instance_info", return_value=info), contextlib.redirect_stdout(said):
            self.assertEqual(command.main(["close", "--data", str(self.inst.data)]), 3)
            self.assertIn("another copy's dashboard answers", said.getvalue())
            self.assertFalse(self.fake.has(mine, "closed"))
            info["healthy"] = True                      # its own dashboard still runs: the window is its own
            self.assertEqual(command.main(["close", "--data", str(self.inst.data)]), 0)
        self.assertTrue(self.fake.has(mine, "closed"))

    def test_a_refused_profile_folder_closes_nothing(self):
        self.config({"profile": str(config.REPO_ROOT / "browser")})
        got = self.close()
        self.assertEqual(got.returncode, 2)
        self.assertIn(window.PROFILE_SETTING, got.stdout)

    def test_the_default_folder_is_fenced_in_a_test(self):
        """Without this fence a test run here would close the window of the person who runs it."""
        self.assertTrue(os.environ.get(window.FENCE_ENV))
        self.config({})
        got = self.close()
        self.assertEqual((got.returncode, got.stdout.strip()), (0, window.FENCE_LINE))

    def test_the_guides_window(self):
        for more in ((), ("--side",)):
            with self.subTest(more=more):
                folder = self.inst.dir / ("guide%s" % "".join(more))
                mine = self.open(folder)
                got = self.guide("--profile", str(folder), *more)
                self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
                self.assertRegex(got.stdout, r"^Closed SC Guide's (side-screen )?window \(pid %d\)\.$" % mine.pid)
                self.assertIsNotNone(mine.poll())
                self.assertEqual(self.guide("--profile", str(folder), *more).stdout.count("is not open."), 1)


if __name__ == "__main__":
    unittest.main()
