"""Nothing but tools/headless.py builds a headless browser's command line (T347, T350 R18 and R16).

    python tools/test_headless_scan.py

The scan reads every `.py` file git does not ignore, tracked or not (`git ls-files --cached
--others --exclude-standard`, so a new file is seen before it is added): it fails when one other than
tools/headless.py and the files named test_*.py holds `--headless`, or when one other than
tools/headless.py, dashboard/scdash/window.py (the dashboard's own window, which keeps its profile)
and test_*.py holds `--user-data-dir`, or when any file but tools/headless.py, test files included,
calls `_launch(` (the helper's private launch, which marks a start as the helper's own for the
tripwire without seeding anything; a method of a file's own class, `self._launch(`, and its `def` are
not that call). A browser started with a command line of its own skips the helper's seed, which is
what made the failed Windows sign-ins that locked the account on 2026-12-05.
Outside a git checkout (an export without .git) the scan walks the folder instead, leaving out the
git-ignored roots (.claude, dashboard/data, guide/data) and folders whose name starts with a dot.

Also here: tools/regen_cards.py's render_png renders through headless.run with a seeded profile
(R16), shown with a stand-in for the browser, a fake account read and a state folder of the test's
own. Nothing here starts a browser. Standard library only, but the render_png test needs Pillow
(regen_cards.py imports it) and is skipped without it.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import headless  # noqa: E402

HELPER = "tools/headless.py"
SELF = "tools/test_headless_scan.py"         # names the call it looks for, so the _launch rule skips it
RULES = (("--headless", {HELPER}),
         ("--user-data-dir", {HELPER, "dashboard/scdash/window.py"}))
LAUNCH = re.compile(r"(?<!self\.)(?<!def )\b_launch\(")    # the helper's private launch, called
IGNORED_ROOTS = (".claude", "dashboard/data", "guide/data")


def tracked_py(root=REPO):
    """(how the list was made, the repo-relative paths of the `.py` files to scan, with forward slashes):
    every `.py` file git does not ignore, tracked or not."""
    try:
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                            "--", "*.py"], capture_output=True, timeout=60)
        if r.returncode == 0:
            return "git ls-files", sorted({p for p in r.stdout.decode("utf-8", "replace").split("\0") if p})
    except (OSError, subprocess.SubprocessError):
        pass
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel = Path(dirpath).relative_to(root).as_posix()
        rel = "" if rel == "." else rel + "/"
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "__pycache__"
                       and (rel + d) not in IGNORED_ROOTS]
        out += [rel + f for f in filenames if f.endswith(".py")]
    return "a walk of the folder (no git checkout)", sorted(out)


def offenders(texts):
    """{path: [switches it may not hold]} for a {repo-relative path: text} mapping."""
    bad = {}
    for path, text in texts.items():
        if path not in (HELPER, SELF) and LAUNCH.search(text):
            bad.setdefault(path, []).append("_launch(")
        if Path(path).name.startswith("test_"):
            continue
        for switch, allowed in RULES:
            if path not in allowed and switch in text:
                bad.setdefault(path, []).append(switch)
    return bad


def read_all(paths, root=REPO):
    texts = {}
    for p in paths:
        try:
            texts[p] = (root / p).read_text(encoding="utf-8", errors="replace")
        except OSError:                     # listed by git but gone from the tree (deleted, not staged)
            pass
    return texts


class TheScan(unittest.TestCase):
    def test_no_command_line_of_its_own_outside_the_helper(self):
        how, paths = tracked_py()
        self.assertGreater(len(paths), 50, "the list (%s) looks too short to be the repo's" % how)
        bad = offenders(read_all(paths))
        self.assertEqual(bad, {}, "start browsers through tools/headless.py (headless.start / headless.run, or "
                                  "test_page_browser.Edge), never with a command line of your own (scan by %s)" % how)

    def test_the_scan_can_fail(self):
        texts = {"tools/regen_cards.py": "subprocess.run([b, '--headless=new', '--user-data-dir=%s' % p])",
                 "tools/other.py": "'--user-data-dir=x'",
                 "dashboard/scdash/window.py": "['--user-data-dir=x', '--headless']",
                 "tools/headless.py": "--headless=new --user-data-dir=",
                 "dashboard/tests/test_page_browser.py": "--headless=new --user-data-dir=",
                 "tools/fine.py": "no switch here",
                 "dashboard/tests/browser_util.py": "cmd = [edge, '--headless=new']",       # a test folder, not a test
                 "tools/launches.py": "headless._launch(subprocess.Popen, cmd, {})",
                 "dashboard/tests/test_sneaky.py": "H._launch(subprocess.run, [edge], {})",
                 "dashboard/scdash/terminal.py": "def _launch(self, token):\n    self._launch(token)",
                 "tools/test_refuse.py": "def _refuse_launch(cmd, **kw):\n    _refuse_launch(cmd)"}
        self.assertEqual(offenders(texts), {"tools/regen_cards.py": ["--headless", "--user-data-dir"],
                                            "tools/other.py": ["--user-data-dir"],
                                            "dashboard/scdash/window.py": ["--headless"],
                                            "dashboard/tests/browser_util.py": ["--headless"],
                                            "tools/launches.py": ["_launch("],
                                            "dashboard/tests/test_sneaky.py": ["_launch("]})

    def test_untracked_files_are_scanned_and_ignored_ones_are_not(self):
        with tempfile.TemporaryDirectory(prefix="headless-scan-git-") as d:
            root = Path(d)
            git = ["git", "-C", d, "-c", "user.name=scan", "-c", "user.email=scan@example.invalid"]
            try:
                r = subprocess.run(git + ["init", "-q"], capture_output=True, timeout=60)
            except OSError:
                self.skipTest("git is not installed")
            self.assertEqual(r.returncode, 0, r.stderr)
            for rel, text in (("tracked.py", ""), ("new.py", "'--headless=new'"), ("skip.py", "'--headless=new'"),
                              (".gitignore", "skip.py" + chr(10))):
                (root / rel).write_text(text, encoding="utf-8")
            subprocess.run(git + ["add", "tracked.py", ".gitignore"], capture_output=True, timeout=60, check=True)
            how, paths = tracked_py(root)
            self.assertEqual(how, "git ls-files")
            self.assertEqual(paths, ["new.py", "tracked.py"], "an untracked file is scanned, an ignored one is not")
            self.assertEqual(offenders(read_all(paths, root)), {"new.py": ["--headless"]})

    def test_the_walk_leaves_out_the_ignored_roots(self):
        with tempfile.TemporaryDirectory(prefix="headless-scan-") as d:
            root = Path(d)
            for rel in ("tools/a.py", ".claude/b.py", "dashboard/data/c.py", "dashboard/d.py", "guide/data/e.py",
                        "guide/app/h.py", "x/.hidden/f.py", "x/__pycache__/g.py"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("", encoding="utf-8")
            with mock.patch.object(subprocess, "run", side_effect=OSError("no git")):
                how, paths = tracked_py(root)
        self.assertIn("walk", how)
        self.assertEqual(paths, ["dashboard/d.py", "guide/app/h.py", "tools/a.py"])


def _has_pillow():
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


@unittest.skipUnless(_has_pillow(), "regen_cards.py needs Pillow")
class RenderThroughTheHelper(unittest.TestCase):
    """R16: render_png hands its switches to headless.run, on a profile folder inside its temporary
    folder that holds the seed when the browser starts; the stand-in writes the PNG."""

    def setUp(self):
        g = tempfile.TemporaryDirectory(prefix="headless-scan-guard-")
        self.addCleanup(g.cleanup)
        for p in (mock.patch.dict(os.environ, {headless.STATE_ENV: g.name}),
                  mock.patch.object(headless, "ACCOUNT_READER", lambda: {"bad": 0, "locked": False, "age_s": 1000}),
                  mock.patch.object(headless, "CANARY_S", 0.0)):
            p.start()
            self.addCleanup(p.stop)
        import regen_cards
        self.rc = regen_cards

    def test_render_png_runs_through_headless_run(self):
        import io
        from PIL import Image
        seen = []
        buf = io.BytesIO()
        Image.new("RGB", (4, 2), "white").save(buf, "PNG")

        def stand_in(cmd, **kw):
            prof = Path(next(a for a in cmd if a.startswith("--user-data-dir=")).split("=", 1)[1])
            seen.append((list(cmd), kw, headless.seed_ok(prof)[0], prof))
            Path(next(a for a in cmd if a.startswith("--screenshot=")).split("=", 1)[1]).write_bytes(buf.getvalue())
            return subprocess.CompletedProcess(cmd, 0)

        with mock.patch.object(headless, "_run", stand_in), mock.patch("builtins.print"):
            data = self.rc.render_png("C:/nowhere/chrome.exe", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "card", 4, 2)
        self.assertEqual(data, buf.getvalue())
        self.assertEqual(len(seen), 1)
        cmd, kw, seeded, prof = seen[0]
        self.assertEqual(cmd[:2], ["C:/nowhere/chrome.exe", "--headless=new"])
        for switch in ("--disable-gpu", "--no-sandbox", "--hide-scrollbars", "--window-size=4,2",
                       "--force-device-scale-factor=2", "--disable-features=msWindowTabManagerPublic"):
            self.assertIn(switch, cmd)
        self.assertTrue(cmd[-1].startswith("file:") and cmd[-1].endswith("card.svg"), cmd[-1])
        self.assertEqual(kw.get("timeout"), 180)
        self.assertEqual((prof.name, prof.parent.name[:11]), ("profile", "cardrender_"))
        self.assertTrue(seeded or not headless._WINDOWS, "the profile held the seed when the browser started")
        self.assertFalse(prof.parent.exists(), "the temporary folder was removed")

    def test_a_guard_error_goes_on_and_starts_nothing(self):
        if not headless._WINDOWS:
            self.skipTest("the guard exists only on Windows")
        with mock.patch.object(headless, "ACCOUNT_READER", lambda: None), \
                mock.patch.object(headless, "_run", side_effect=AssertionError("a browser was started")):
            with self.assertRaises(headless.GuardUnavailable):
                self.rc.render_png("C:/nowhere/chrome.exe", b"<svg/>", "card", 4, 2)


if __name__ == "__main__":
    unittest.main()
