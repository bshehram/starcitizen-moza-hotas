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

`HelperBrowser` is a real-browser class: skipped without Edge on Windows, and gated
(browser_gate.real_browser), like every browser class; with the gate off it only imports and skips.
`AnswerCheck` tests `answer_ok` on written files and starts nothing.
"""
import json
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


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ProfileSingleton(unittest.TestCase):
    """Plan T452 W-R19: a real test browser started through the harness (`tools/headless.py`) owns
    Chromium's process singleton, a message-only window of class Chrome_MessageWindow whose title is
    its profile folder as given to it, so `winutil.profile_browser(<its profile>)` gives its browser
    process's id: the rule the RSI Launcher's close finds the dashboard's browser by (DECISIONS TL-13).
    A temporary profile folder (the harness's own); nothing is sent to the browser's windows."""

    def test_profile_browser_finds_the_test_browser_by_its_profile_folder(self):
        from scdash import winutil
        edge = T.Edge(T.find_edge())
        try:
            found = winutil.profile_browser(edge.prof)
            pid = edge.proc.pid
            seen = _singletons(pid) if found != (pid,) else []
        finally:
            edge.close()
        self.assertEqual(found, (pid,), "the browser's own singleton windows: %r" % (seen,))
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
