"""A real test browser, as tools/headless.py starts it, asked what it does (T350 R21).

One headless Edge through test_page_browser.Edge (so through the helper: a seeded profile, the GPU
off, the guard), then three checks:

- the browser's own report over DevTools (`SystemInfo.getInfo`, key gpu -> featureStatus ->
  gpu_compositing) does not say "enabled": `--disable-gpu` is in force. If the key is missing the
  test fails and prints the whole featureStatus, so the first real run shows the browser's strings;
- the profile's `Local State`, read while the browser runs, holds in its two keys either the seed or
  an answer the browser wrote back over it (`answer_ok`): when its blank-password check runs, the
  browser writes its own value over the seed, and that write-back is part of a pass (plan T350, §4
  and §9). So os_password_blank must be false and os_password_last_changed the seed, or a real date
  (a JSON string of microseconds since 1601-01-01 UTC) that is not in the future;
- the account's bad-password count is the same before and after the browser.

`ProfileSingleton` (plan T452, T473) starts two more through the same helper, one with Windows'
compatibility-layer variable unset and one with it set in the test's own environment (Edge starts
itself again under it, but tools/headless.py leaves it out of the browser's: T475), and checks that
`winutil.profile_browser(<profile folder>)` gives each one's browser process and no other, the browser
process being the one the browser itself names over DevTools, and that it is the process started.

`HelperBrowser` and `ProfileSingleton` are real-browser classes: skipped without Edge on Windows, and
gated (browser_gate.real_browser), like every browser class; with the gate off they only import and
skip. `AnswerCheck` tests `answer_ok` on written files and starts nothing.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

import browser_gate
import test_page_browser as T

UNIX_FROM_1601_S = 11644473600          # seconds from 1601-01-01 to 1970-01-01, UTC
EARLIEST = 946684800                    # 2000-01-01 UTC: an earlier "last changed" is no real answer
CLOCK_SLACK_S = 60
COMPAT_ENV = "__COMPAT_LAYER"           # Windows' compatibility-layer variable: Edge starts itself again under it (T473)
COMPAT_LAYER = "RunAsInvoker"           # its value in the processes of a VS Code started with it [seen 2026-12-08]


def answer_ok(profile, now=None):
    """(ok, what): do the two keys of the profile's Local State hold the seed, or an answer the browser
    wrote back over it (os_password_blank false, os_password_last_changed a real date as a JSON string
    of microseconds since 1601-01-01 UTC, not in the future)?"""
    try:
        doc = json.loads((Path(profile) / "Local State").read_bytes().decode("utf-8"))
    except (OSError, ValueError) as e:
        return False, "Local State cannot be read as JSON (%s)" % e.__class__.__name__
    pm = doc.get("password_manager") if isinstance(doc, dict) else None
    if not isinstance(pm, dict):
        return False, "Local State has no password_manager object"
    blank, changed = pm.get("os_password_blank"), pm.get("os_password_last_changed")
    if blank is not False:
        return False, "os_password_blank is %r, not false" % (blank,)
    if changed == T.headless.SEED_LAST_CHANGED:
        return True, "the seed"
    if not (isinstance(changed, str) and changed.isdigit()):
        return False, "os_password_last_changed is %r, not a JSON string of digits" % (changed,)
    when = int(changed) / 1e6 - UNIX_FROM_1601_S
    now = time.time() if now is None else now
    if not EARLIEST <= when <= now + CLOCK_SLACK_S:
        return False, "os_password_last_changed %s is not a real date in the past" % changed
    return True, "an answer the browser wrote back (%s UTC)" % time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(when))


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class HelperBrowser(unittest.TestCase):
    def test_gpu_compositing_is_off_the_answer_holds_and_no_sign_in_is_counted(self):
        h = T.headless
        before = h.ACCOUNT_READER()
        self.assertIsNotNone(before, "the account's bad-password count cannot be read")
        edge = T.Edge(T.find_edge())
        try:
            info = edge.browser.call("SystemInfo.getInfo")
            answer = answer_ok(edge.prof)
        finally:
            edge.close()
        after = h.ACCOUNT_READER()
        status = (info.get("gpu") or {}).get("featureStatus") or {}
        if "gpu_compositing" not in status:
            self.fail("SystemInfo.getInfo has no gpu.featureStatus.gpu_compositing; the whole featureStatus: %r"
                      % (status,))
        self.assertNotEqual(status["gpu_compositing"], "enabled",
                            "GPU compositing is on in a test browser; featureStatus: %r" % (status,))
        self.assertTrue(answer[0], "the profile's Local State holds neither the seed nor a written-back answer: %s"
                        % answer[1])
        self.assertIsNotNone(after, "the account's bad-password count cannot be read after the browser")
        self.assertEqual(after["bad"], before["bad"], "a failed sign-in was counted while the browser ran")


def _singletons(pid):
    """Diagnostics for ProfileSingleton: the message-only windows of class Chrome_MessageWindow that
    process `pid` owns, as (class, title) with every title only said to be empty or not (a title is a
    path; it is never printed)."""
    from scdash import winutil
    u = winutil._user32
    out, after = [], None
    for _ in range(64):
        hwnd = u.FindWindowExW(winutil._HWND_MESSAGE, after, winutil.PROFILE_CLASS, None)
        if not hwnd:
            break
        after = hwnd
        if winutil._window_pid(hwnd) == pid:
            n = u.GetWindowTextLengthW(hwnd)
            out.append((winutil.PROFILE_CLASS, "a title of %d characters" % n if n else "no title"))
    return out


def _browser_pids(edge):
    """The ids the browser gives over DevTools for its browser process (`SystemInfo.getProcessInfo`,
    the entries of type "browser"; one, when all is well): which process is the browser, as the browser
    itself says, whichever process the harness started."""
    info = edge.browser.call("SystemInfo.getProcessInfo")
    return [p.get("id") for p in (info.get("processInfo") or []) if p.get("type") == "browser"]


def _start_edge(layer):
    """A test Edge through the harness (test_page_browser.Edge, so tools/headless.py), started with
    COMPAT_ENV set to `layer`, or unset when `layer` is None. The variable is put back as it was before
    this returns: a child process takes its environment at its start."""
    old = os.environ.get(COMPAT_ENV)
    try:
        if layer is None:
            os.environ.pop(COMPAT_ENV, None)
        else:
            os.environ[COMPAT_ENV] = layer
        return T.Edge(T.find_edge())
    finally:
        if old is None:
            os.environ.pop(COMPAT_ENV, None)
        else:
            os.environ[COMPAT_ENV] = old


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ProfileSingleton(unittest.TestCase):
    """Plan T452 W-R19: a real test browser started through the harness (`tools/headless.py`) owns
    Chromium's process singleton, a message-only window of class Chrome_MessageWindow whose title is
    its profile folder as given to it, so `winutil.profile_browser(<its profile>)` gives its browser
    process's id and no other: the rule the RSI Launcher's close finds the dashboard's browser by
    (DECISIONS TL-13). A temporary profile folder (the harness's own); nothing is sent to the
    browser's windows.

    The browser process is the one the browser names over DevTools (`_browser_pids`), which was not
    always the process the harness started (T473). Edge started with a Windows compatibility layer in
    its environment (COMPAT_ENV; a VS Code started with RunAsInvoker hands it to every process under
    it) starts itself again with `--edge-skip-compat-layer-relaunch` added, and the process started
    ends with exit code 0 within about half a second; its child is the browser and owns the window
    [seen 2026-12-08, Edge 158.0.4370.61]. tools/headless.py leaves the variable out of every browser's
    environment (T475), so the test makes both starts, whatever environment it runs in, the variable
    unset and then set in the test's own environment, and in each the process started must be the
    browser DevTools names: with that removal taken out, the start with the variable set fails here."""

    def test_profile_browser_finds_the_test_browser_by_its_profile_folder(self):
        from scdash import winutil
        # Unset first: on a first launch the harness's start is its canary, and only a browser that
        # stays the process started holds the canary's watch and writes its proof (tools/headless.py).
        for layer in (None, COMPAT_LAYER):
            with self.subTest(compat_layer=layer):
                edge = _start_edge(layer)
                try:
                    found = winutil.profile_browser(edge.prof)
                    browser = _browser_pids(edge)
                    started = edge.proc.pid
                    seen = _singletons(browser[0]) if len(browser) == 1 and found != (browser[0],) else []
                finally:
                    edge.close()
                    edge.browser.close()                 # the protocol's socket
                self.assertEqual(len(browser), 1, "DevTools names %d browser processes" % len(browser))
                self.assertEqual(found, (browser[0],), "the browser's own singleton windows: %r" % (seen,))
                self.assertEqual(browser[0], started, "with %s %s the process started is not the browser "
                                 "(tools/headless.py starts every browser without it, T475)"
                                 % (COMPAT_ENV, "unset" if layer is None else "set to " + layer))


class AnswerCheck(unittest.TestCase):
    NOW = 1796471643.0                                     # 2026-12-06, an invented "now"

    def check(self, pm, raw=None):
        with tempfile.TemporaryDirectory(prefix="scdash-answer-") as d:
            text = raw if raw is not None else json.dumps({"password_manager": pm, "other": {"kept": 1}})
            (Path(d) / "Local State").write_text(text, encoding="utf-8")
            return answer_ok(d, now=self.NOW)

    def micro(self, unix):
        return str(int((unix + UNIX_FROM_1601_S) * 1e6))

    def test_the_seed_and_a_written_back_answer_pass(self):
        ok, what = self.check({"os_password_blank": False, "os_password_last_changed": T.headless.SEED_LAST_CHANGED})
        self.assertEqual((ok, what), (True, "the seed"))
        ok, what = self.check({"os_password_blank": False, "os_password_last_changed": self.micro(self.NOW - 703034)})
        self.assertTrue(ok, what)
        self.assertIn("wrote back", what)

    def test_anything_else_fails(self):
        for pm in ({"os_password_blank": True, "os_password_last_changed": T.headless.SEED_LAST_CHANGED},
                   {"os_password_last_changed": self.micro(self.NOW - 10)},
                   {"os_password_blank": False},
                   {"os_password_blank": False, "os_password_last_changed": int(self.micro(self.NOW - 10))},
                   {"os_password_blank": False, "os_password_last_changed": self.micro(self.NOW + 3600)},
                   {"os_password_blank": False, "os_password_last_changed": self.micro(EARLIEST - 1)},
                   {"os_password_blank": False, "os_password_last_changed": "-5"}):
            with self.subTest(pm=pm):
                ok, what = self.check(pm)
                self.assertFalse(ok, what)
        for raw in ("not json", "[1, 2]", json.dumps({"password_manager": "x"})):
            with self.subTest(raw=raw):
                self.assertFalse(self.check(None, raw=raw)[0])


if __name__ == "__main__":
    unittest.main()
