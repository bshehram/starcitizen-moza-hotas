"""Stage 4b-D: the Claude terminal in the page (xterm.js 6.0.0, vendored), in headless Edge.

What is checked, by the numbers of the stage brief (`.claude/scbot/notes/T020/briefs/4b-D-page.brief.md`):
the scenes never reach the real `claude` (first); with the terminal off nothing of it loads (1); the
stand-in's first lines, the red token and the exact 24-bit colors, and no policy violation (2); keys in
order, pastes whole, Shift+Enter, Ctrl+C, F11 (3); the size posted before the stream, turned, shorter,
hidden (4); a reload, with a replay that types nothing and one Ctrl+L after a cut (5); bracketed paste
across a cut (6); an exit and its choices (7); a restarted service (8); missing and failed (9); locked,
and the ticket (10); taken (11); the hint, the caution and the focus (12); the 18 px floor and the
drag (13); the service gone and back (14); the looks (15). The fix round of review T103 adds, by its
findings: a late stream loses no key and a 409 is sent again with the number it names (F1, C:
`LateStatus`); taken back, the size is posted again before the stream (F3: `TakenBack`); a link in
the output opens nothing (L: `Links`); a new run starts on a reset terminal, keys typed while none
ran or waiting when it ended reach nothing, and a reset is drawn where it stands in the stream (G, I,
J, F5: `NewRun`); a pair at a piece's edge and a lone half (D, E: `Pieces`); five failures, and a
count of failures that ends with its program (H, F6: `Failures`). T108 (2026-11-30): the region in
portrait is a quarter of the frame's height, from one value of the stylesheet, and landscape is as it
was (`StaticRules.test_the_portrait_band_is_one_share_of_the_frame_s_height`, `PortraitBand`). Stage S4-B:
the ticket posted with the terminal off (test 1, changed on purpose), the reload rule (`SwitchReload`), the switch in the settings pop-up
(`SwitchInThePopUp`) and its room (`SwitchRoom`).

Every instance is a real service started through `terminal_host.py`, so the program is the running
Python and the stand-in (`terminal_standin.py`) is its lead: no test starts the real `claude`, shows a
window, or touches port 47826, the live data folder or the real private folder (scdash_testlib). The
window's key is got the way the window gets it: a ticket written where `open` writes it
(`windowkey.write_ticket`), and the page opened at `/#t=<ticket>`. Skipped without Edge, like the other
browser tests (set SCDASH_EDGE to its path)."""
import hashlib
import json
import os
import re
import subprocess
import sys
import textwrap
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib
import test_page_browser as T
import test_service_helpers as H
from scdash import service, windowkey

WEB = lib.DASHBOARD / "web"
STANDIN_HELLO = '"mode": "raw"'

# Put ahead of the page's own script on every load: what the tests read back. Policy violations, page
# errors, every fetch (its path, method, body size, the address at the call and its status), and what
# a copy put on the clipboard. Nothing here changes what the page does.
WATCH = r"""(() => {
  const W = window.__t = { viol: [], err: [], req: [], copied: [] };
  document.addEventListener("securitypolicyviolation", (e) => W.viol.push(e.violatedDirective + " " + e.blockedURI));
  window.addEventListener("error", (e) => W.err.push(String(e.message)));
  document.addEventListener("copy", (e) => { try { W.copied.push(e.clipboardData.getData("text/plain")); } catch (x) { W.copied.push(null); } });
  const f = window.fetch;
  window.fetch = function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    const body = init && typeof init.body === "string" ? init.body : "";
    const rec = { url: url, method: (init && init.method) || "GET", bytes: new TextEncoder().encode(body).length,
                  at: Date.now(), address: document.URL, status: null,
                  body: url === "/api/terminal/size" || url === "/api/terminal/start" ? body
                        : url === "/api/terminal/in" ? body.slice(0, 120) : "" };
    W.req.push(rec);
    const p = f.apply(this, arguments);
    p.then((r) => { rec.status = r.status; }, () => { rec.status = -1; });
    return p;
  };
})();"""
SCREEN = "[...document.querySelectorAll('#term-screen .xterm-rows > div')].map((d) => d.textContent).join('\\n')"
SUMMARY = "window.scdash && window.scdash.term ? window.scdash.term() : null"
# The screen as the program wrote it: a row xterm.js marks as soft-wrapped (`isWrapped`, from the page's
# summary, `wraps`) runs on from the row above, so a word the wrap split is found whole wherever the wrap
# falls, and a line that ends at the last column, or a row filled with a background, stays a line of its
# own. The stand-in's first line names every variable of its environment, so each name the service adds
# or the test run carries moves that wrap (T110's two names split '"mode": "raw"' at 95 columns; T114,
# review T125 F4).
LINES = ("(() => { const t = %s; const w = t && t.wraps ? t.wraps : [];"
         " return [...document.querySelectorAll('#term-screen .xterm-rows > div')].map((d) => d.textContent)"
         ".map((r, i) => (i > 0 && !w[i] ? '\\n' : '') + r).join(''); })()" % SUMMARY)
# The terminal's band in portrait, in percent of the frame's height (T108: the user, 2026-11-30, "maybe
# 20-25%" of the page, where it took 37.5 %; the lead chose 25). The stylesheet holds it once, in --term-h:
# another share is that value and this one.
PORTRAIT_SHARE = 25
# ...and never less than this many px (T142, item 4): in portrait windows under about 1100 px tall a
# quarter left the "missing" state's button cut (style.css). --term-h is max(PORTRAIT_SHARE cqh,
# PORTRAIT_FLOOR px), so the floor holds in frames under 1200 px tall (a quarter of 1200 is 300).
PORTRAIT_FLOOR = 300
# modifiers of Input.dispatchKeyEvent
ALT, CTRL, SHIFT = 1, 2, 8


def open_page(edge, url, before=(WATCH,), width=1920, height=1080, focus=True):
    """A page at `url` with the Network domain on before it loads (so its first request is seen) and
    the focus emulated (headless has no window to give it); `before` runs ahead of the page's script."""
    r = edge.browser.call("Target.createTarget", {"url": "about:blank"})
    tid = r["targetId"]
    for _ in range(100):
        for t in edge._list():
            if t.get("id") == tid and t.get("webSocketDebuggerUrl"):
                page = T.Target(t["webSocketDebuggerUrl"])
                page.target_id = tid
                for m in ("Page.enable", "Runtime.enable", "Network.enable"):
                    page.call(m)
                if focus:
                    page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
                page.size(width, height)
                for src in before:
                    page.call("Page.addScriptToEvaluateOnNewDocument", {"source": src})
                page.call("Page.navigate", {"url": url})
                return page
        time.sleep(0.05)
    raise RuntimeError("no page target")


def close_page(edge, page):
    try:
        edge.browser.call("Target.closeTarget", {"targetId": page.target_id}, timeout=10)
    except Exception:                                  # noqa: BLE001 - the tab may be gone with its browser
        pass
    page.close()


def key(page, name, text=None, mods=0, code=None, vk=None):
    """One real key: down (with its text, which makes the browser's keypress) and up."""
    if vk is None:
        vk = ord(name.upper()) if len(name) == 1 and name.isalnum() else {"Enter": 13, "F11": 122, "Escape": 27}.get(name, 0)
    if code is None:
        code = ("Key" + name.upper()) if len(name) == 1 and name.isalpha() else ("Digit" + name) if name.isdigit() else name
    down = {"type": "keyDown", "key": name, "code": code, "modifiers": mods, "windowsVirtualKeyCode": vk}
    if text is not None:
        down.update(text=text, unmodifiedText=text)
    page.call("Input.dispatchKeyEvent", down)
    page.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": name, "code": code, "modifiers": mods, "windowsVirtualKeyCode": vk})


def paste(page, text):
    """A paste as the browser makes one: a paste event with the text on its clipboard data, at the
    element that holds the keyboard (xterm.js's own textarea)."""
    page.js("(() => { const dt = new DataTransfer(); dt.setData('text/plain', %s);"
            " document.activeElement.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); })()"
            % json.dumps(text))


class TermScene(T.Scene):
    """A Scene whose terminal runs the stand-in, with its key log and its start reports in files of the
    scene's own folder."""

    def __init__(self, mode="raw", until="2026-11-27T00:03:10.000Z", term_settings=None, settings=None, game=True,
                 sample="run_a.log"):
        self.keys_file = None
        super().__init__(sample, until=until if sample == "run_a.log" else None,
                         plan=T.RUN_A_PLAN if sample == "run_a.log" else None, terminal=mode, game=game,
                         settings=settings, term_settings=term_settings)
        self.keys_file = self.inst.dir / "keys.txt"
        self.reports_file = self.inst.dir / "reports.txt"
        self.env.update(SCDASH_STANDIN_KEYS=str(self.keys_file), SCDASH_STANDIN_REPORTS=str(self.reports_file))

    def ticket(self):
        return windowkey.write_ticket(service.PrivateFiles(self.inst.data, None))

    def window_url(self):
        return self.url + "#t=" + self.ticket()

    def keys(self):
        try:
            return self.keys_file.read_text(encoding="ascii").split()
        except OSError:
            return []

    def key_bytes(self):
        return b"".join(bytes.fromhex(k) for k in self.keys())

    def reports(self):
        try:
            return [json.loads(ln) for ln in self.reports_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        except OSError:
            return []

    def restart(self):
        """The instance killed and started again on the same port and data folder."""
        self.inst.crash(self.proc)
        self.proc = self.inst.spawn(process=self.game.name, terminal=self.term_lead, env=self.env)
        H.wait_until(lambda: H.state(self.inst.port) is not None, 20)


@browser_gate.real_browser
class BrowserCase(unittest.TestCase):
    """One headless Edge for the class; each test's pages are closed after it, and none may have
    raised a policy violation or a page error by then."""

    @classmethod
    def setUpClass(cls):
        path = T.find_edge()
        if not path:
            raise unittest.SkipTest("Edge not installed (set SCDASH_EDGE)")
        cls.edge = T.Edge(path)

    @classmethod
    def tearDownClass(cls):
        cls.edge.close()

    def setUp(self):
        self.pages = []

    def tearDown(self):
        for p in self.pages:
            try:
                watched = p.js("window.__t ? [window.__t.viol, window.__t.err] : [[], []]")
            except Exception:                          # noqa: BLE001 - a page that is gone has nothing to say
                watched = [[], []]
            close_page(self.edge, p)
            self.assertEqual(watched[0], [], "a securitypolicyviolation")
            self.assertEqual(watched[1], [], "a page error")

    def scene(self, *a, **kw):
        sc = TermScene(*a, **kw).start()
        self.addCleanup(sc.stop)
        return sc

    def page(self, url, **kw):
        p = open_page(self.edge, url, **kw)
        self.pages.append(p)
        return p

    def summary(self, page):
        return page.js(SUMMARY) or {}

    def wait_state(self, page, state, timeout=20):
        ok = page.wait("(() => { const t = %s; return !!t && t.state === %s && !t.replaying; })()" % (SUMMARY, json.dumps(state)),
                       timeout)
        self.assertTrue(ok, "the panel never reached %s: %r" % (state, self.summary(page)))

    def screen(self, page):
        """The screen's text, its lines as the program wrote them (LINES), for the checks either way."""
        return page.js(LINES) or ""

    def wait_screen(self, page, text, timeout=15):
        """Until `text` is on the screen, in a line as the program wrote it (LINES: not split by a wrap)."""
        ok = page.wait("(%s).includes(%s)" % (LINES, json.dumps(text)), timeout)
        self.assertTrue(ok, "%r never on the screen: %r" % (text, self.screen(page)[-600:]))

    def wheel(self, page, rows):
        """The mouse wheel over the terminal's screen, `rows` rows down (up when negative)."""
        x, y = page.center("#term-screen")
        h = page.js("(() => { const r = document.querySelector('#term-screen .xterm-rows > div'); return r ? r.getBoundingClientRect().height : 22; })()")
        page.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": 0, "deltaY": rows * h})
        time.sleep(0.1)

    def to_bottom(self, page):
        """The screen scrolled down until it no longer moves (one wheel event moves it a few rows at most)."""
        last = None
        for _ in range(400):
            now = self.screen(page)
            if now == last:
                return
            last = now
            self.wheel(page, 20)
        self.fail("the screen never reached the bottom")

    def wait_output(self, page, text, timeout=15):
        """Until `text` is in the terminal's output, on the screen or above it (T142, item 4). Only the
        rows on the screen are drawn, so a first line longer than the screen (the stand-in's hello, which
        names every variable of its environment and the arguments) can leave the start of the output
        above them: TerminalOn.test_2's read of the screen failed once in a full run that way. From the
        bottom, the screen is scrolled up with the wheel, three rows at a time, until the text is found or
        the screen stops moving (the top); then it is put back at the bottom. Returns whether the text had
        to be looked for above the screen."""
        end = time.monotonic() + timeout
        found = "(%s).includes(%s)" % (LINES, json.dumps(text))
        while True:
            self.to_bottom(page)                         # a resize can leave the screen above the bottom
            if page.js(found):
                return False
            above = False
            while True:
                before = self.screen(page)
                self.wheel(page, -3)
                if page.js(found):
                    above = True
                    break
                if self.screen(page) == before:          # the top
                    break
            self.to_bottom(page)
            if above:
                return True
            if time.monotonic() >= end:
                self.fail("%r never in the output: %r" % (text, self.screen(page)[-600:]))
            time.sleep(0.3)

    def running(self, sc, url=None, **kw):
        page = self.page(url or sc.window_url(), **kw)
        self.wait_state(page, "running")
        self.wait_screen(page, "READY")
        self.focus_term(page)
        return page

    def focus_term(self, page):
        page.js("document.querySelector('#term-screen textarea').focus()")

    def wait_keys(self, sc, n, timeout=20):
        ok = H.wait_until(lambda: len(sc.keys()) >= n, timeout, 0.05)
        self.assertTrue(ok, "only %d of %d keys arrived" % (len(sc.keys()), n))

    def requests(self, page, prefix):
        return [r for r in page.js("window.__t.req") if r["url"].startswith(prefix)]

    def network(self, page):
        page.pump(0.3)
        return [e["params"]["request"]["url"] for e in page.take_events("Network.requestWillBeSent")]

    def words(self, page):
        return page.js("document.getElementById('term-words').textContent")


# ---------------------------------------------------------------- the rules, read as text

def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def js_code():
    import test_page_static as S
    return S.strip_js_comments(read("app.js"))


def term_block():
    js = js_code()
    a = js.index("const TERM_ON =")
    b = js.index("window.scdash = Object.freeze(")
    return js[a:b]


class StaticRules(unittest.TestCase):
    def test_no_call_focuses_the_window_or_opens_a_dialog_or_a_window(self):
        js = js_code()
        for bad in (r"\bwindow\.focus\s*\(", r"\bself\.focus\s*\(", r"\btop\.focus\s*\(", r"(?<![\w.])focus\s*\(\s*\)",
                    r"\balert\s*\(", r"\bconfirm\s*\(", r"\bprompt\s*\(", r"\bwindow\.open\s*\(", r"\bopen\s*\(\s*[\"']"):
            hits = [m.group(0) for m in re.finditer(bad, js)]
            self.assertEqual(hits, [], bad)
        # the settings pop-up's own, and since plan T693 stage B3b-2 force feedback's window, opened over it
        self.assertEqual(re.findall(r"\b(\w+\.\w+)\.showModal\(", js), ["sp.dlg", "fw.dlg"], "the two dialogs' own, and nothing else")

    def test_onbinary_is_never_used(self):
        self.assertNotIn("onBinary", js_code())

    def test_no_color_literal_for_the_terminal(self):
        block = term_block()
        self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b(?![\w-])", re.sub(r"\"#\"", "", block)), "a hex color")
        for lit in re.findall(r"\"[^\"\n]*\"|'[^'\n]*'", block):
            self.assertNotRegex(lit, r"(?i)^.(rgb|hsl|light-dark|color\(|#[0-9a-f]{3})", "a color written in app.js: %s" % lit)
        self.assertNotIn("getPropertyValue", block, "a token is read through a probe's computed color, never as text")
        self.assertIn("getComputedStyle(p).color", block)

    def test_the_wrapper_is_the_one_cssText_and_wraps_two_things_only_once(self):
        import test_page_static as S
        js = js_code()
        self.assertEqual(len(re.findall(r"\.cssText\b", js)), 1)
        _, body = S.function_at(js, js.index("function termWrap("))
        self.assertIn(".cssText", body)
        self.assertIn("if (tm.wrapped) return;", body)
        assigned = re.findall(r"([\w.]+\.prototype\.\w+)\s*=", js)
        self.assertEqual(sorted(assigned), ["Document.prototype.createElement", "Element.prototype.setAttribute"])
        callers = [S.function_at(js, m.start())[0] for m in re.finditer(r"\btermWrap\(\)", js)
                   if not js[:m.start()].endswith("function ")]
        self.assertEqual(callers, ["termStart"], "installed once, after the terminal was found on and live")

    def test_the_ticket_leaves_the_address_and_is_kept_nowhere(self):
        import test_page_static as S
        js = js_code()
        self.assertEqual(len(re.findall(r"history\.replaceState\(", js)), 1)
        name, body = S.function_at(js, js.index("history.replaceState("))
        self.assertEqual(name, "termTakeTicket")
        self.assertLess(body.index("replaceState"), body.index("return m"), "the fragment goes before the ticket is used")
        for bad in ("localStorage", "sessionStorage", "indexedDB", "document.cookie", "console.log"):
            self.assertNotIn(bad, term_block(), bad)

    def test_the_three_files_load_as_elements_of_their_own_from_vendor(self):
        block = term_block()
        self.assertEqual(re.findall(r"setAttribute\(\"src\", (\"[^\"]*\")\)", block),
                         ['"/vendor/xterm/xterm.js"', '"/vendor/xterm/addon-fit.js"'])
        self.assertEqual(re.findall(r"setAttribute\(\"src\"", js_code()), ['setAttribute("src"'] * 2, "no other src set")


    def test_the_bar_is_one_line_of_one_height(self):
        """A bar that grew with the caution (which comes and goes with the window's focus) would resize
        Claude at each focus change [seen 2026-11-30]: one line, one height, the folder aside meanwhile.
        (In the browser the caution fits beside the folder's absence, so only this check sees a wrap.)"""
        css = read("style.css")
        bar = re.search(r"\n\.term__bar \{([^}]*)\}", css).group(1)
        for want in ("flex-wrap: nowrap", "height: 52px", "white-space: nowrap"):
            self.assertIn(want, bar)
        self.assertNotIn("min-height", bar)
        self.assertIn(".term__bar.is-caution .term__cwd { display: none; }", css)

    def test_the_portrait_band_is_one_share_of_the_frame_s_height(self):
        """T108: the band is --term-h, declared once, on :root, as a share of the frame's height (cqh, with no
        ceiling in pixels: it was min(720px, 37.5cqh)), and used once, as the last row of the portrait grid
        with the terminal on. So another share is one value to change. Since T142 it has a floor in pixels
        (PORTRAIT_FLOOR), for the "missing" state's button in short portrait windows."""
        import test_page_static as S
        css = S.strip_css_comments(read("style.css"))
        rules = S.innermost_rules(css)
        declared = [(ctx, sel, v.strip()) for ctx, sel, body in rules
                    for p, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]*)", body) if p == "--term-h"]
        self.assertEqual(declared, [((), ":root", "max(%dcqh, %dpx)" % (PORTRAIT_SHARE, PORTRAIT_FLOOR))])
        used = [(ctx, sel, p) for ctx, sel, body in rules
                for p, v in re.findall(r"(--[\w-]+|[a-z-]+)\s*:\s*([^;]*)", body) if re.search(r"var\(\s*--term-h\s*[,)]", v)]
        self.assertEqual(used, [(("@container page (orientation: portrait)",), ".app", "grid-template-rows")])


class Palette(unittest.TestCase):
    """The sixteen terminal colors, 4.5:1 or better on --c-term in their look under a sweep of bases,
    except the ground's own kind (the stage brief)."""

    def test_contrast_on_the_ground_in_each_look(self):
        sys.path.insert(0, str(lib.DASHBOARD))
        from scdash import theme
        import test_page_static as S

        def lum(h):
            c = [int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
            c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

        def ratio(a, b):
            la, lb = sorted((lum(a), lum(b)), reverse=True)
            return (la + 0.05) / (lb + 0.05)
        bases = [(r, g, b) for r in range(0, 256, 51) for g in range(0, 256, 51) for b in range(0, 256, 51)]
        grounds = {"dark": {theme.derive(b)["tokens"]["--c-term"] for b in bases},
                   "light": {theme.derive(b, theme.LIGHT)["tokens"]["--c-term"] for b in bases}}
        exempt = {"dark": {"--c-ansi-black"}, "light": {"--c-ansi-white", "--c-ansi-bright-white"}}
        root, _ = S.root_split(read("style.css"))
        self.assertEqual(len(S.ANSI), 16)
        for name, (light, dark) in S.ANSI.items():
            self.assertEqual(S.halves(root[name]), (light, dark), name)
            for look, color in (("dark", dark), ("light", light)):
                if name in exempt[look]:
                    continue
                worst = min(ratio(color, g) for g in grounds[look])
                self.assertGreaterEqual(worst, 4.5, "%s in the %s look: %.2f" % (name, look, worst))


# ---------------------------------------------------------------- the scenes never reach the real claude

# Run in a child process, so that a PATH folder holding a `claude.exe` can be put in place before the
# test library's fence runs (it runs once, at import) or after it. The `claude.exe` is an empty file:
# nothing can run from it, so even a fence that fails starts nothing. The child starts a Scene with the
# terminal on, enters with the window's key, reads the terminal stream's statuses and prints them.
FENCE_CHILD = textwrap.dedent(r'''
    import json, os, sys, tempfile, time
    from pathlib import Path
    when, tests = sys.argv[1], sys.argv[2]
    fake = Path(tempfile.mkdtemp(prefix="scdash-fakeclaude-"))
    (fake / "claude.exe").write_bytes(b"")
    def plant():
        os.environ["PATH"] = str(fake) + os.pathsep + os.environ.get("PATH", "")
    if when == "before":
        plant()
    sys.path.insert(0, tests)
    import scdash_testlib
    if when == "after":
        plant()
    import test_page_browser as T, test_service_helpers as H, test_terminal_service as TS
    sc = T.Scene("run_a.log", terminal=True)
    if when == "before":     # as the tests that write their own config.json do: the terminal on, no program
        (sc.inst.data / "config.json").write_text(json.dumps({"terminal": {"enabled": True}}), encoding="utf-8")
    sc.start()
    try:
        token = json.loads((sc.inst.data / "run.json").read_text(encoding="utf-8"))["token"]
        cookie = H.window_cookie(sc.port, token, sc.inst.data)
        ev = TS.Events(sc.port, token=token, extra=("Cookie: " + cookie,))
        def settled():
            states = [s.get("state") for s in ev.statuses()]
            if "running" in states:
                return b"READY" in ev.text()
            return any(st not in ("idle", "starting") for st in states)
        ev.wait(settled, 20)
        out = {"statuses": ev.statuses(), "dropped": scdash_testlib.PATH_FOLDERS_DROPPED,
               "text": ev.text().decode("utf-8", "replace")[:4000]}
        ev.close()
    finally:
        sc.stop()
        (fake / "claude.exe").unlink()
        fake.rmdir()
    print("RESULT " + json.dumps(out))
''')


def fence_child(when):
    p = subprocess.run([sys.executable, "-c", FENCE_CHILD, when, str(lib.TESTS)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=180, cwd=str(lib.DASHBOARD.parent))
    lines = [ln for ln in p.stdout.splitlines() if ln.startswith("RESULT ")]
    if p.returncode != 0 or not lines:
        raise AssertionError("the child failed (%s): %s" % (p.returncode, p.stderr[-3000:]))
    return json.loads(lines[-1][7:])


class TheScenesAreFenced(unittest.TestCase):
    """The scenes of the page's browser tests (test_page_browser.Scene, and every test that writes its
    own config.json with the terminal on) can never start the real `claude`: once the page reads the
    terminal's stream, `terminal.program` null with `autostart` on would start `claude.exe` from the
    PATH (the risk T026 named for this stage). Two fences, each shown to hold where the other is out of
    the way: a Scene with the terminal on names the running Python and the stand-in, whatever the PATH
    holds; and scdash_testlib drops every PATH folder holding a `claude.exe`, for this process and every
    process a test starts, so a config.json that names no program finds none."""

    def test_a_scene_runs_the_stand_in_whatever_claude_the_path_holds(self):
        r = fence_child("after")          # a claude.exe put on the PATH after the library's fence ran
        programs = {s.get("program") for s in r["statuses"]}
        self.assertEqual(programs, {os.path.basename(sys.executable)}, r["statuses"])
        self.assertIn("running", [s.get("state") for s in r["statuses"]], r["statuses"])
        self.assertIn('"mode": "raw"', r["text"], "the stand-in said hello")

    def test_a_config_that_names_no_program_finds_no_claude_on_the_path(self):
        r = fence_child("before")         # a claude.exe on the PATH before the fence: the fence drops it
        self.assertGreaterEqual(r["dropped"], 1, "the fence dropped the folder")
        states = [(s.get("state"), s.get("why")) for s in r["statuses"]]
        self.assertIn(("missing", "claude.exe was not found on the PATH"), states, r["statuses"])
        self.assertNotIn("running", [s[0] for s in states])
        self.assertNotIn("failed", [s[0] for s in states], "nothing was started")


# ---------------------------------------------------------------- 1 to 4: off, the screen, keys, sizes

NATIVE = ("[Document.prototype.createElement, Element.prototype.setAttribute, document.createElement]"
          ".map((f) => Function.prototype.toString.call(f).includes('[native code]'))")
RED_AND_RGB = r"""(() => {
  const spans = [...document.querySelectorAll('#term-screen .xterm-rows span')];
  const find = (w) => spans.find((s) => s.textContent.includes(w));
  const probe = document.querySelector('#term-probes [data-c="red"]');
  const red = find('RED'), rgb = find('RGB');
  return { red: red ? getComputedStyle(red).color : null, token: getComputedStyle(probe).color,
           rgb: rgb ? getComputedStyle(rgb).color : null, rgbGround: rgb ? getComputedStyle(rgb).backgroundColor : null };
})()"""


class TerminalOff(BrowserCase):
    def test_1_off_nothing_of_it_loads_and_nothing_is_wrapped(self):
        """Changed on purpose by stage S4-B (the design's test 16): with the terminal off the window's
        ticket is still posted to `enter`, once, so the window keeps its key when the terminal is turned
        on; nothing else of the terminal loads, and the address loses the fragment before the post."""
        sc = self.scene(mode=None)
        page = self.page(sc.window_url())
        self.assertTrue(page.wait("document.getElementById('app').dataset.view !== 'none'", 20))
        time.sleep(1.5)
        urls = self.network(page)
        self.assertTrue(any(u.endswith("/app.js") for u in urls), urls)
        self.assertEqual([u for u in urls if "/vendor/" in u], [])
        self.assertEqual([u.split("/", 3)[3] for u in urls if "/api/terminal/" in u], ["api/terminal/enter"],
                         "the ticket's post and no other terminal request")
        enter = self.requests(page, "/api/terminal/")
        self.assertEqual([(r["url"], r["status"]) for r in enter], [("/api/terminal/enter", 200)], "the key is given")
        self.assertNotIn("#", enter[0]["address"], "the fragment left the address before the post")
        self.assertEqual(page.js(NATIVE), [True, True, True])
        self.assertEqual(page.js("document.querySelectorAll('script').length"), 1, "app.js alone")
        self.assertEqual(page.js("document.documentElement.dataset.terminal"), "off")
        self.assertEqual(page.js("document.URL"), sc.url, "the ticket's fragment leaves the address")
        # a fragment that is not a ticket's leaves the address too, and is posted nowhere
        other = self.page(sc.url + "#t=no*ticket")
        self.assertTrue(other.wait("document.getElementById('app').dataset.view !== 'none'", 20))
        time.sleep(1)
        self.assertEqual([u for u in self.network(other) if "/api/terminal/" in u or "/vendor/" in u], [])
        self.assertEqual(other.js("document.URL"), sc.url)


class TerminalOn(BrowserCase):
    def test_2_the_first_lines_the_red_token_the_24_bit_colors_both_ways_up(self):
        """The stand-in's hello is found whole where xterm.js's soft wrap splits it (review T125 F4): a first
        scene measures the terminal's columns both ways up and where '"mode": "raw"' falls in the stand-in's
        first line; the scene checked is given one more environment variable, named so that the wrap splits
        that text both ways up (WRAP_PAD), so the page's wrap flags are what finds it."""
        sizes = ((1920, 1080), (1080, 1920))
        probe = self.scene()
        cols = []
        for w, h in sizes:
            page = self.running(probe, width=w, height=h)
            cols.append(self.summary(page)["cols"])
        line = json.dumps(probe.reports()[-1], sort_keys=True)
        name = wrap_pad(line.index(STANDIN_HELLO), cols, len(STANDIN_HELLO))
        sc = TermScene(mode="raw")
        sc.env[name] = "1"
        sc.start()
        self.addCleanup(sc.stop)
        for (w, h), c in zip(sizes, cols):
            page = self.running(sc, width=w, height=h)
            line = json.dumps(sc.reports()[-1], sort_keys=True)
            start = line.index(STANDIN_HELLO) % c
            self.assertGreater(start + len(STANDIN_HELLO), c, "at %d columns the wrap splits the hello (it starts at %d)" % (c, start))
            self.wait_output(page, STANDIN_HELLO)        # on the screen, or above it (T142)
            self.wait_screen(page, "RGB")
            c = page.js(RED_AND_RGB)
            self.assertEqual(c["red"], c["token"], "the 16-color red is the red token's")
            self.assertNotEqual(c["red"], page.js("getComputedStyle(document.querySelector('#term-probes [data-c=\"foreground\"]')).color"))
            self.assertEqual((c["rgb"], c["rgbGround"]), ("rgb(215, 119, 87)", "rgb(61, 1, 0)"), "exactly the stand-in's 24-bit pair")
            self.assertEqual(page.js(NATIVE)[:2], [False, False], "the two wrappers are in")
            self.assertEqual(page.js("document.querySelectorAll('style:not([nonce])').length"), 0)
            self.assertGreaterEqual(page.js("document.querySelectorAll('style[nonce]').length"), 1, "xterm.js's styles carry the nonce")
            self.assertEqual(page.js("document.querySelector('#term-screen .xterm-rows') && getComputedStyle(document.querySelector('#term-screen .xterm-rows')).fontSize"),
                             "18px", "the terminal's type is --t-term")
        # A screen of a few rows, where the hello is surely above the rows drawn: it is still found (T142;
        # what the 18 rows of 1080x1920 can come to when the stand-in's environment is long).
        page.size(1280, 320)
        self.assertTrue(page.wait("(() => { const t = %s; const r = document.getElementById('term-screen').getBoundingClientRect();"
                                  " return !!t && t.rows <= 7 && !!t.posted && t.posted[1] === t.rows && r.height > 40; })()" % SUMMARY, 10),
                        "the screen did not shrink: %r" % self.summary(page))
        time.sleep(0.6)
        self.assertFalse(page.js("(%s).includes(%s)" % (LINES, json.dumps(STANDIN_HELLO))), "the hello is on the screen: the check bites nothing")
        self.assertTrue(self.wait_output(page, STANDIN_HELLO), "found above the screen")
        self.wait_screen(page, "READY", 2)               # and the screen is back at the bottom

    def test_3_keys_in_order_pastes_whole_shift_enter_ctrl_c_and_f11(self):
        sc = self.scene()
        page = self.running(sc)
        base = len(sc.keys())
        chars = "abcdeghijlmnopstuvwyz0123456789" * 10
        for ch in chars:
            key(page, ch, text=ch)
        self.wait_keys(sc, base + len(chars))
        self.assertEqual(sc.key_bytes()[-len(chars):].decode("ascii"), chars, "300 keys, in order")
        # a paste of 50,000 characters arrives whole
        big = "".join("abcdeghijlmnopstuvwyz0123456789"[(i * 7) % 31] for i in range(50000))
        before = len(sc.keys())
        paste(page, big)
        self.wait_keys(sc, before + len(big), 60)
        got = sc.key_bytes()[-len(big):]
        self.assertEqual(hashlib.sha256(got).hexdigest(), hashlib.sha256(big.encode()).hexdigest())
        # 9,000 control characters arrive whole, and no request's body was over 64 KB
        ctl = "".join(chr(c) for c in [1, 2, 4, 5, 6, 7, 8, 11, 12, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26]) * 410
        ctl = ctl[:9000]
        before = len(sc.keys())
        paste(page, ctl)
        self.wait_keys(sc, before + len(ctl), 60)
        self.assertEqual(sc.key_bytes()[-len(ctl):], ctl.encode())
        sent = self.requests(page, "/api/terminal/in")
        self.assertLessEqual(max(r["bytes"] for r in sent), 64 * 1024)
        self.assertTrue(all(r["status"] == 200 for r in sent), [r["status"] for r in sent])
        # Shift+Enter is a line feed; Ctrl+C without a selection is 03
        before = len(sc.keys())
        key(page, "Enter", text="\r", mods=SHIFT)
        key(page, "c", mods=CTRL)
        self.wait_keys(sc, before + 2)
        self.assertEqual(sc.keys()[before:], ["0a", "03"])
        # F11 sends nothing
        key(page, "F11")
        time.sleep(1.0)
        self.assertEqual(len(sc.keys()), before + 2, "F11 is the window's")
        # Ctrl+C with a selection: nothing arrives, the clipboard has the text
        self.wait_screen(page, "KEY 03")
        self.drag_over(page, "KEY 03")
        key(page, "c", mods=CTRL)
        time.sleep(1.0)
        self.assertEqual(len(sc.keys()), before + 2, "a copy types nothing")
        self.assertEqual(page.js("window.__t.copied.slice(-1)[0]"), "KEY 03")

    def drag_over(self, page, word):
        """A real drag with the pointer over `word` on the screen, from its first cell to its last."""
        x0, x1, y = page.js(r"""(() => {
          const rows = [...document.querySelectorAll('#term-screen .xterm-rows > div')];
          const i = rows.findIndex((r) => r.textContent.includes(%s));
          const row = rows[i], text = row.textContent, col = text.indexOf(%s);
          const r = row.getBoundingClientRect(), cols = window.scdash.term().cols, w = r.width / cols;
          return [r.left + (col + 0.3) * w, r.left + (col + %d - 0.3) * w, r.top + r.height / 2];
        })()""" % (json.dumps(word), json.dumps(word), len(word)))
        page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x0, "y": y})
        page.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x0, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
        for k in range(1, 9):
            page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x0 + (x1 - x0) * k / 8, "y": y, "button": "left", "buttons": 1})
        page.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x1, "y": y, "button": "left", "buttons": 0, "clickCount": 1})
        time.sleep(0.3)

    def test_4_the_size_before_the_stream_turned_shorter_and_hidden(self):
        sc = self.scene()
        page = self.running(sc)
        reqs = [r for r in page.js("window.__t.req") if r["url"].startswith("/api/terminal/")]
        first_size = next(i for i, r in enumerate(reqs) if r["url"] == "/api/terminal/size")
        first_out = next(i for i, r in enumerate(reqs) if r["url"] == "/api/terminal/out")
        self.assertLess(first_size, first_out, "the size is posted before the stream is asked for")
        s = self.summary(page)
        self.assertEqual(s["posted"], [s["cols"], s["rows"]], "the posted size is the terminal's own")
        first = json.loads(reqs[first_size]["body"])
        self.assertEqual(sc.reports()[-1]["size"], [first["cols"], first["rows"]], "the program started at the size posted first")
        self.assertEqual([first["cols"], first["rows"]], [s["cols"], s["rows"]], "and keeps it")
        time.sleep(0.5)
        self.assertNotIn("SIZE", self.screen(page), "no resize at the start (the words' strip is not the program's size)")
        # turned
        page.size(1080, 1920)
        self.assertTrue(page.wait("(() => { const t = %s; return t.posted && t.posted[0] !== %d; })()" % (SUMMARY, s["cols"]), 10))
        t = self.summary(page)
        self.wait_screen(page, "SIZE %d %d" % (t["cols"], t["rows"]))
        self.assertEqual(t["posted"], [t["cols"], t["rows"]])
        # the region 52 px shorter: in landscape the region runs the window's height below the strip, so
        # a window 52 px shorter is a region 52 px shorter
        page.size(1920, 1080)
        self.assertTrue(page.wait("(() => { const t = %s; return t.posted && t.posted[0] === %d; })()" % (SUMMARY, s["cols"]), 10))
        rows = self.summary(page)["rows"]
        page.size(1920, 1028)
        self.assertTrue(page.wait("(() => { const t = %s; return t.posted && t.posted[1] < %d; })()" % (SUMMARY, rows), 10))
        self.assertEqual(self.summary(page)["posted"][0], s["cols"])
        # hidden: nothing is posted
        n = len(self.requests(page, "/api/terminal/size"))
        page.js("document.getElementById('terminal').style.setProperty('display', 'none')")
        page.size(1920, 900)
        time.sleep(1.0)
        self.assertEqual(len(self.requests(page, "/api/terminal/size")), n, "a hidden region posts nothing")


# ---------------------------------------------------------------- 5 and 6: a reload, a replay, a cut

# xterm.js's answer to the stand-in's palette question, as a key request's JSON carries it. It is counted in
# what the page sends: this PC's console host drops that answer on the program's input, so the stand-in
# never reads it [seen 2026-11-30: the page sent `ESC ] 4 ; 1 ; rgb:f0f0/7171/7878 ESC \`, the stand-in got nothing].
ANSWER = '\\u001b]4;1;rgb:'


class Reload(BrowserCase):
    def reload(self, page):
        page.call("Page.reload")
        time.sleep(0.5)
        self.wait_state(page, "running")
        time.sleep(1.5)                         # the replay drawn, and time for anything it would send
        self.focus_term(page)

    def answers(self, page):
        return sum(r["body"].count(ANSWER) for r in self.requests(page, "/api/terminal/in"))

    def test_5_a_reload_redraws_types_nothing_and_after_a_cut_sends_one_ctrl_l(self):
        sc = self.scene()
        page = self.running(sc)
        key(page, "Q", text="Q", mods=SHIFT)    # the stand-in asks its terminal a question
        self.assertTrue(page.wait("window.__t.req.some((r) => r.body.includes(%s))" % json.dumps(ANSWER), 10),
                        "the live question is answered")
        self.assertEqual(self.answers(page), 1)
        # a reload with the whole run kept: the question is replayed, and the page sends no answer
        n = len(sc.keys())
        self.reload(page)
        self.wait_screen(page, "ASKED")
        self.assertEqual(self.answers(page), 0, "the replay's question was not answered into the program")
        self.assertNotIn("0c", [k for k in sc.keys()[n:]], "no Ctrl+L without a cut")
        # more than the service keeps (256 KB), then a reload: the head (with the question) and the tail
        key(page, "F", text="F", mods=SHIFT)
        self.wait_screen(page, "FLOODDONE", 30)
        n = len(sc.keys())
        self.reload(page)
        self.wait_screen(page, "FLOODDONE")
        self.assertEqual(sc.keys()[n:].count("0c"), 1, "exactly one Ctrl+L after a cut")
        self.assertEqual(self.answers(page), 0, "the head's question again answered by nobody")
        # typing goes on, and no refused key request is left unanswered
        n = len(sc.keys())
        for ch in "go on":
            key(page, ch, text=ch)
        self.wait_keys(sc, n + 5)
        self.assertEqual(sc.key_bytes()[-5:], b"go on")
        sent = self.requests(page, "/api/terminal/in")
        self.assertTrue(sent and sent[-1]["status"] == 200, [r["status"] for r in sent])
        self.assertTrue(all(r["status"] in (200, 409) for r in sent), [r["status"] for r in sent])

    def test_6_bracketed_paste_outlives_a_cut(self):
        sc = self.scene()
        page = self.running(sc)
        key(page, "B", text="B", mods=SHIFT)    # bracketed paste on, in the run's first bytes
        self.wait_screen(page, "BRACKETED")
        key(page, "F", text="F", mods=SHIFT)
        self.wait_screen(page, "FLOODDONE", 30)
        self.reload(page)
        self.focus_term(page)
        n = len(sc.keys())
        paste(page, "pasted")
        want = b"\x1b[200~pasted\x1b[201~"
        self.assertTrue(H.wait_until(lambda: want in sc.key_bytes()[len(b"".join(bytes.fromhex(k) for k in sc.keys()[:n])):], 10),
                        sc.key_bytes()[-80:])


# ---------------------------------------------------------------- 7 to 9: the states and their choices

CHOICES = "[...document.querySelectorAll('#term-choices button')].map((b) => b.textContent)"
STRIP = ("(() => { const s = document.getElementById('term-state'); return s.hidden ? null : "
         "[...s.querySelectorAll('p')].filter((p) => !p.hidden).map((p) => p.textContent); })()")


class States(BrowserCase):
    def starts(self, sc):
        return [r["argv"] for r in sc.reports()]

    def test_7_an_exit_shows_its_words_keeps_the_screen_and_starts_again_or_resumes(self):
        sc = self.scene()
        page = self.running(sc)
        time.sleep(3.5)                         # an end within 3 s of the start is a failed start
        key(page, "X", text="X", mods=SHIFT)
        self.wait_state(page, "exited")
        self.assertEqual(self.words(page), "Claude ended (code 7).")
        self.assertEqual(page.js(CHOICES), ["Enter: start again", "R: continue the last conversation"])
        self.assertIn("BYE", self.screen(page), "the last screen stays")
        self.assertTrue(page.js("document.getElementById('terminal').classList.contains('is-idle')"), "dimmed")
        self.assertFalse(page.js("document.getElementById('term-end').hidden === false"), "no End without a program")
        key(page, "Enter", text="\r")
        self.assertTrue(H.wait_until(lambda: len(self.starts(sc)) == 2, 15), self.starts(sc))
        self.assertIn("--session-id", self.starts(sc)[-1], "Enter starts a new conversation")
        self.wait_state(page, "running")
        self.wait_screen(page, "READY")
        self.focus_term(page)
        time.sleep(3.5)
        key(page, "X", text="X", mods=SHIFT)
        self.wait_state(page, "exited")
        key(page, "r", text="r")
        self.assertTrue(H.wait_until(lambda: len(self.starts(sc)) == 3, 15), self.starts(sc))
        self.assertIn("--resume", self.starts(sc)[-1], "R hands it --resume")

    def test_8_a_restarted_service_reloads_the_page_offers_two_choices_and_starts_nothing(self):
        sc = self.scene()
        page = self.running(sc)
        page.js("window.__before = 1")
        sc.restart()
        self.assertTrue(page.wait("window.__before === undefined", 30), "the page reloaded itself")
        self.wait_state(page, "interrupted")
        self.assertEqual(self.words(page), "The dashboard service restarted, so the Claude session ended.")
        self.assertEqual(page.js(CHOICES), ["Enter: continue it", "N: start a new one"])
        time.sleep(3)
        self.assertEqual(len(self.starts(sc)), 1, "nothing starts until a choice is taken")
        page.js("document.getElementById('terminal').focus()")
        key(page, "Enter", text="\r")
        self.assertTrue(H.wait_until(lambda: len(self.starts(sc)) == 2, 15), self.starts(sc))
        self.assertIn("--resume", self.starts(sc)[-1], "continuing it resumes the conversation")
        self.wait_state(page, "running")

    def test_9_missing_and_failed_with_why_as_text_and_the_install_line(self):
        tricky = "<img src=x onerror=alert(1)>.exe"
        sc = self.scene(term_settings={"program": str(Path(tempfile_dir()) / tricky)})
        page = self.page(sc.window_url())
        self.wait_state(page, "missing")
        self.assertEqual(page.js(STRIP), ["Claude Code was not found on this PC.", "%s was not found" % tricky,
                                          "Install it with winget install --id Anthropic.ClaudeCode -e --source winget --scope user"])
        self.assertEqual(page.js("document.querySelectorAll('#terminal img').length"), 0, "the why stays text")
        self.assertEqual(page.js(CHOICES), ["Enter: look again"])
        n = len(self.requests(page, "/api/terminal/start"))
        page.js("document.getElementById('terminal').focus()")
        key(page, "Enter", text="\r")
        self.assertTrue(page.wait("window.__t.req.filter((r) => r.url === '/api/terminal/start').length === %d" % (n + 1), 10))
        # failed: a program file that cannot be started
        bad = Path(tempfile_dir()) / "broken.exe"
        bad.write_bytes(b"not a program")
        sc2 = self.scene(term_settings={"program": str(bad)})
        page2 = self.page(sc2.window_url())
        self.wait_state(page2, "failed")
        strip = page2.js(STRIP)
        self.assertEqual(strip[0], "Claude could not be started.")
        self.assertTrue(strip[1], "with its why")
        self.assertEqual(page2.js(CHOICES), ["Enter: try again"])


# ---------------------------------------------------------------- 10 to 12: who may use it, and the keyboard

LOCKED = ("The Claude terminal runs only in the dashboard's own window. Open it with the SC Dashboard shortcut. "
          "If this is that window, close it and open it again.")
HINT = "document.getElementById('term-hint').textContent"
CAUTION = "document.getElementById('term-caution').hidden === false"


class Access(BrowserCase):
    def test_10_a_plain_page_is_locked_asks_seldom_and_works_and_a_window_s_address_loses_its_ticket(self):
        sc = self.scene()
        page = self.page(sc.url)
        self.assertTrue(page.wait("(%s || {}).state === 'locked'" % SUMMARY, 20), self.summary(page))
        self.assertEqual(self.words(page), LOCKED)
        self.assertEqual(page.js(CHOICES), [])
        page.click("#sw-rig")
        self.assertTrue(page.wait("document.getElementById('app').dataset.view === 'reference'", 15), "a view can be picked")
        time.sleep(33)
        outs = [r["at"] for r in self.requests(page, "/api/terminal/out")]
        self.assertEqual(len(outs), 2, outs)
        self.assertGreaterEqual(outs[1] - outs[0], 29500, "asked again after 30 s, not sooner")
        self.assertEqual(len(sc.reports()), 0, "nothing started")
        # the window: its address has no fragment before its first terminal request
        win = self.page(sc.window_url())
        self.wait_state(win, "running")
        first = [r for r in win.js("window.__t.req") if r["url"].startswith("/api/terminal/")][0]
        self.assertEqual(first["url"], "/api/terminal/enter")
        self.assertNotIn("#", first["address"])
        self.assertEqual(win.js("document.URL"), sc.url)

    def test_11_taken_stops_asking_and_takes_it_back_on_enter(self):
        sc = self.scene()
        first = self.running(sc)
        second = self.page(sc.url)                 # the same browser profile holds the window's key
        self.wait_state(second, "running")
        self.assertTrue(first.wait("(%s || {}).state === 'taken'" % SUMMARY, 10))
        self.assertEqual(self.words(first), "The Claude terminal is open in another dashboard window.")
        self.assertEqual(first.js(CHOICES), ["Enter: use it here"])
        n = len(self.requests(first, "/api/terminal/"))
        first.js("document.getElementById('term-screen').style.setProperty('height', '300px')")   # a refit asks nothing either
        time.sleep(10)
        self.assertEqual(len(self.requests(first, "/api/terminal/")), n, "no terminal request in 10 s")
        first.js("document.getElementById('terminal').focus()")
        key(first, "Enter", text="\r")
        self.wait_state(first, "running")
        self.assertTrue(second.wait("(%s || {}).state === 'taken'" % SUMMARY, 10), "the other window is told")


    def test_10b_a_key_that_could_not_be_kept_says_so_and_asks_seldom(self):
        """`enter` answered 503 "the window's key could not be kept" (STATE.md, "The window's key"): the
        window has no key, its stream meets the 403, and the region says what to do. The 503 is the
        service's real answer, put in place of the request by a script ahead of the page's own (making a
        window.json that can be neither written nor removed is stage C's test)."""
        stub = ("(() => { const f = window.fetch; window.fetch = function (input, init) {"
                " if (input === '/api/terminal/enter') return Promise.resolve(new Response("
                "'{\"error\": \"the window\\'s key could not be kept\"}', { status: 503, headers: { 'Content-Type': 'application/json' } }));"
                " return f.apply(this, arguments); }; })();")
        sc = self.scene()
        page = self.page(sc.window_url(), before=(WATCH, stub))
        self.assertTrue(page.wait("(%s || {}).state === 'keyless'" % SUMMARY, 20), self.summary(page))
        self.assertEqual(self.words(page), "This window's key to the Claude terminal could not be kept. "
                                           "Close the window and open it again with the SC Dashboard shortcut.")
        self.assertEqual(page.js(CHOICES), [])
        self.assertEqual(len(sc.reports()), 0, "nothing started")


class Keyboard(BrowserCase):
    def test_12_the_hint_follows_the_focus_and_the_caution_needs_all_four(self):
        sc = self.scene()
        page = self.running(sc)
        self.assertEqual(page.js(HINT), "Typing here")
        self.assertTrue(page.js(CAUTION), "focus, a ship in the strip, the game running and caution on")
        self.assertTrue(page.js("document.querySelector('.term__cwd').offsetWidth === 0"), "the folder steps aside")
        sizes = len(self.requests(page, "/api/terminal/size"))
        page.js("document.getElementById('sw-live').focus()")
        self.assertTrue(page.wait("%s === 'Click to type'" % HINT, 5))
        # the window loses the focus: another tab is brought to the front (real focus, no emulation)
        page.call("Emulation.setFocusEmulationEnabled", {"enabled": False})
        other = self.page("about:blank", before=(), focus=False)
        self.edge.browser.call("Target.activateTarget", {"targetId": other.target_id})
        self.assertTrue(page.wait("%s === 'Alt+Tab here to type'" % HINT, 5), (page.js(HINT), page.js("document.hasFocus()")))
        self.assertFalse(page.js(CAUTION), "no caution without the focus")
        # the window given the focus with nothing else holding it: the terminal takes the keyboard
        page.js("document.activeElement.blur()")
        self.edge.browser.call("Target.activateTarget", {"targetId": page.target_id})
        self.assertTrue(page.wait("%s === 'Typing here'" % HINT, 5), (page.js(HINT), page.js("document.hasFocus()")))
        page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        time.sleep(0.5)
        self.assertEqual(len(self.requests(page, "/api/terminal/size")), sizes, "the caution coming and going resizes nothing")
        # the name box and the settings pop-up keep their keys
        n = len(sc.keys())
        page.click("#sw-more")
        page.js("document.getElementById('q-label').focus()")
        page.js("window.dispatchEvent(new Event('focus'))")
        for ch in "zz":
            key(page, ch, text=ch)
        self.assertEqual(page.js("document.getElementById('q-label').value"), "zz")
        key(page, "Escape")
        page.click("#sw-gear")
        self.assertTrue(page.wait("document.getElementById('settings').open", 5))
        page.js("window.dispatchEvent(new Event('focus'))")
        key(page, "z", text="z")
        time.sleep(1.0)
        self.assertEqual(len(sc.keys()), n, "neither lost a key to the terminal")

    def test_12b_no_caution_without_the_setting_the_game_or_a_ship(self):
        for kw in ({"term_settings": {"caution": False}}, {"game": False}, {"sample": "built_onfoot.log"}):
            sc = self.scene(**kw)
            page = self.running(sc)
            time.sleep(0.5)
            if "sample" in kw:
                strip_ship = page.js("document.getElementById('s-ship').textContent")
                self.assertIn(strip_ship, ("On foot", "No ship", ""), "this scene's strip names no ship")
            self.assertFalse(page.js(CAUTION), kw)
            self.assertEqual(page.js(HINT), "Typing here")


# ---------------------------------------------------------------- 13 to 15: the floor, gone and back, the looks

# The panel's own words, outside xterm.js's text grid: the size drawn (the computed size times what zoom and a
# transform do: the drawn box over the layout box, a half pixel of the layout's rounding allowed), and the grid's.
FLOOR = r"""(() => {
  const out = [], root = document.getElementById('terminal');
  for (const el of root.querySelectorAll('*')) {
    if (el.closest('.xterm') || el.closest('#term-probes')) continue;
    if (![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const kw = el.offsetWidth ? r.width / el.offsetWidth : 1, kh = el.offsetHeight ? r.height / el.offsetHeight : 1;
    const k = el.offsetWidth >= el.offsetHeight ? kw : kh;
    const drawn = parseFloat(getComputedStyle(el).fontSize) * k;
    if (drawn < 18 - 0.5 * k) out.push([el.id || el.className || el.tagName, el.textContent.slice(0, 30), drawn]);
  }
  const rows = root.querySelector('.xterm-rows');
  return { small: out, grid: rows ? getComputedStyle(rows).fontSize : null, drawn: out.length };
})()"""
GROUND = r"""(() => {
  let el = [...document.querySelectorAll('#term-screen .xterm-rows span')].find((s) => s.textContent.includes('READY'))
           || document.querySelector('#term-screen .xterm-rows > div');
  while (el && getComputedStyle(el).backgroundColor === 'rgba(0, 0, 0, 0)') el = el.parentElement;
  const probe = (n) => getComputedStyle(document.querySelector('#term-probes [data-c="' + n + '"]')).color;
  const red = [...document.querySelectorAll('#term-screen .xterm-rows span')].find((s) => s.textContent.includes('RED'));
  const ready = [...document.querySelectorAll('#term-screen .xterm-rows span')].find((s) => s.textContent.includes('READY'));
  return { ground: el ? getComputedStyle(el).backgroundColor : null, text: ready ? getComputedStyle(ready).color : null,
           red: red ? getComputedStyle(red).color : null,
           want: { ground: probe('background'), text: probe('foreground'), red: probe('red') } };
})()"""


class Floor(BrowserCase):
    SIZES = ((1920, 1080), (1080, 1920), (3840, 2160))

    def check(self, page, what):
        for w, h in self.SIZES:
            page.size(w, h)
            time.sleep(0.4)
            f = page.js(FLOOR)
            self.assertEqual(f["small"], [], "%s at %dx%d" % (what, w, h))
            if f["grid"] is not None:
                self.assertEqual(f["grid"], "18px", "the grid's type is --t-term")
        page.size(1920, 1080)
        time.sleep(0.3)

    def test_13_no_panel_text_under_18_px_in_any_state_either_way_up_and_in_a_4k_tab(self):
        sc = self.scene()
        page = self.running(sc)
        self.check(page, "running, with the caution")
        time.sleep(3.0)
        key(page, "X", text="X", mods=SHIFT)
        self.wait_state(page, "exited")
        self.check(page, "exited, two choices")
        miss = self.scene(term_settings={"program": str(tempfile_dir() / "claude.exe")})
        mpage = self.page(miss.window_url())
        self.wait_state(mpage, "missing")
        self.check(mpage, "missing, the why and the install line")
        other = T.Edge(T.find_edge())
        self.addCleanup(other.close)
        lpage = open_page(other, sc.url)
        self.addCleanup(close_page, other, lpage)
        self.assertTrue(lpage.wait("(%s || {}).state === 'locked'" % SUMMARY, 20))
        self.check(lpage, "locked, the longest words")

    def drag_selects(self, page, word):
        TerminalOn.drag_over(self, page, word)
        key(page, "c", mods=CTRL)
        time.sleep(0.5)
        return page.js("window.__t.copied.slice(-1)[0]")

    def not_full_size(self):
        """The two frames not drawn at full size: a 4K tab (zoom 1.5) and a portrait layout forced on a
        landscape window (drawn at 0.5625)."""
        sc = self.scene()
        page = self.running(sc, width=3840, height=2160)
        s = self.summary(page)
        self.assertTrue(40 <= s["cols"] <= 120 and 20 <= s["rows"] <= 80, s)
        forced = self.scene(settings={"page": {"orientation": "portrait"}})
        fpage = self.running(forced, width=1920, height=1080)
        scale = fpage.js("(() => { const f = document.getElementById('stage'); return f.getBoundingClientRect().width / f.offsetWidth; })()")
        self.assertLess(scale, 0.9, "the portrait frame is drawn smaller in a landscape window")
        fs = self.summary(fpage)
        self.assertTrue(60 <= fs["cols"] <= 140 and 10 <= fs["rows"] <= 60, fs)
        return ((sc, page, "the 4K tab (zoom 1.5)"), (forced, fpage, "a frame drawn at %.4f" % scale))

    def test_13b_not_at_full_size_the_columns_are_sane_and_the_pointer_selects_nothing(self):
        """A wrong selection is worse than none (the stage brief): there a drag selects nothing, Ctrl+C
        is the program's again, and a press still gives the terminal the keyboard."""
        for sc, page, what in self.not_full_size():
            page.js("document.getElementById('sw-live').focus()")
            n = len(sc.keys())
            copies = page.js("window.__t.copied.length")
            self.drag_selects(page, "READY")
            self.assertEqual(page.js("window.__t.copied.length"), copies, "%s: nothing to copy" % what)
            self.wait_keys(sc, n + 1)
            self.assertEqual(sc.keys()[n:], ["03"], "%s: nothing selected, so Ctrl+C went to the program" % what)
            self.assertEqual(page.js(HINT), "Typing here", "%s: the press gave the terminal the keyboard" % what)

    @unittest.expectedFailure
    def test_13c_not_at_full_size_a_drag_selects_the_text_under_the_pointer(self):
        """Expected to fail: what it measured [seen 2026-11-30, scratch probe_drag.py]. xterm.js 6.0.0 maps
        the pointer with clientX minus its screen's getBoundingClientRect (screen pixels) onto cells it
        measures in layout pixels, so outside full size the drag lands elsewhere: in the 4K tab (zoom 1.5)
        a drag over "READY" at the drawn cells selected nothing, and selected "READY" only at coordinates
        divided by 1.5; in the portrait frame drawn at 0.5625 it selected "GRA". The page therefore keeps
        pointer selection from the terminal there (test 13b). What to do beyond that is a design question
        for the lead; the vendored file is not edited."""
        for sc, page, what in self.not_full_size():
            self.assertEqual(self.drag_selects(page, "READY"), "READY", what)


class GoneAndBack(BrowserCase):
    def test_14_the_service_gone_and_back_the_banner_then_the_terminal_without_a_reload(self):
        sc = self.scene()
        page = self.running(sc)
        page.js("window.__before = 1")
        # gone: the instance this test started is suspended (its streams go quiet, the same process comes back)
        import ctypes
        ntdll = ctypes.WinDLL("ntdll")
        handle = ctypes.c_void_p(int(sc.proc._handle))
        self.assertEqual(ntdll.NtSuspendProcess(handle), 0)
        try:
            self.assertTrue(page.wait("!document.getElementById('offline').hidden", 45), "the banner")
            self.assertTrue(page.js("document.body.classList.contains('is-offline')"), "the panel dims with the rest")
        finally:
            ntdll.NtResumeProcess(handle)
        self.assertTrue(page.wait("document.getElementById('offline').hidden", 30), "the banner goes")
        self.wait_state(page, "running")
        self.assertEqual(page.js("window.__before"), 1, "no reload")
        self.focus_term(page)
        n = len(sc.keys())
        key(page, "k", text="k")
        self.wait_keys(sc, n + 1)


class Looks(BrowserCase):
    def colors(self, page):
        g = page.js(GROUND)
        self.assertEqual({k: g[k] for k in ("ground", "text", "red")}, g["want"])
        return g["want"]

    def test_15_the_light_look_the_system_scheme_and_a_new_revision_recolor_it(self):
        sc = self.scene(settings={"theme": {"appearance": "light"}})
        page = self.running(sc)
        light = self.colors(page)
        self.assertEqual(light["red"], "rgb(180, 35, 24)", "the light look's red")
        # under "System" the scheme changes the look with no reload and no message
        sysc = self.scene(settings={"theme": {"appearance": "system"}})
        page2 = self.running(sysc)
        page2.js("window.__before = 1")
        page2.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "dark"}]})
        time.sleep(0.5)
        dark = self.colors(page2)
        page2.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]})
        self.assertTrue(page2.wait("(() => { const g = %s; return g.red === g.want.red && g.want.red !== %s; })()"
                                   % (GROUND, json.dumps(dark["red"])), 5))
        self.assertEqual(self.colors(page2)["red"], "rgb(180, 35, 24)")
        self.assertEqual(page2.js("window.__before"), 1, "no reload")
        # a new revision of the theme (another base color): the ground follows
        before = self.colors(page)["ground"]
        conf = sc.inst.data / "config.json"
        data = json.loads(conf.read_text(encoding="utf-8"))
        data["theme"] = {"appearance": "light", "base": "0,160,60"}
        conf.write_text(json.dumps(data), encoding="utf-8")
        self.assertTrue(page.wait("(() => { const g = %s; return g.want.ground !== %s && g.ground === g.want.ground; })()"
                                  % (GROUND, json.dumps(before)), 20), page.js(GROUND))


# ---------------------------------------------------------------- the fix round of review T103 (2026-11-30)

# Ahead of the page's script and of WATCH (so that WATCH records what these answer): the terminal's
# stream held back `window.__lag` ms, its order kept (review T103's probe, made a test); and for the key
# requests, `window.__f.fail` answers of 503 made up in the page (each after `failMs`, the service never
# asked), `ok` answers of 200 made up the same way (after `hold` ms), and real answers held back `hold`
# ms. With all of them at 0 nothing changes.
FAULTS = r"""(() => {
  window.__lag = 0;
  const F = window.__f = { fail: 0, failMs: 0, hold: 0, ok: 0 };
  const f = window.fetch;
  const made = (status, text, ms) => new Promise((ok) => setTimeout(() => ok(new Response(text,
    { status: status, headers: { "Content-Type": "application/json" } })), ms));
  window.fetch = function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    if (url === "/api/terminal/in" && F.fail > 0) {
      F.fail -= 1;
      return made(503, '{"error": "input is backed up"}', F.failMs);
    }
    if (url === "/api/terminal/in" && F.ok > 0) {
      F.ok -= 1;
      return made(200, JSON.stringify({ ok: true, seq: JSON.parse(init.body).seq }), F.hold);
    }
    const p = f.apply(this, arguments);
    if (url === "/api/terminal/in") return p.then((r) => F.hold ? new Promise((ok) => setTimeout(() => ok(r), F.hold)) : r);
    if (url !== "/api/terminal/out") return p;
    return p.then((r) => {
      if (!r.ok || !r.body) return r;
      let chain = Promise.resolve();
      const ts = new TransformStream({
        transform(chunk, ctl) {
          const at = Date.now() + window.__lag;
          chain = chain.then(() => new Promise((ok) => setTimeout(ok, Math.max(0, at - Date.now()))))
                       .then(() => { try { ctl.enqueue(chunk); } catch (e) { /* the stream is gone */ } });
        },
        flush() { return chain; } });
      return new Response(r.body.pipeThrough(ts), { status: r.status, headers: r.headers });
    });
  };
})();"""
# Ahead of the page's script: a dialog or a window asked for is recorded, and none opens.
DIALOGS = r"""(() => {
  const D = window.__d = [];
  window.confirm = function (m) { D.push("confirm " + m); return false; };
  window.alert = function (m) { D.push("alert " + m); };
  window.prompt = function (m) { D.push("prompt " + m); return null; };
  window.open = function (u) { D.push("open " + u); return null; };
})();"""
TOAST = "document.getElementById('toast').hidden ? '' : document.getElementById('toast').textContent"
NOT_TYPED = "Not typed: the dashboard service did not take the keys. What was waiting was dropped."


def served_instead(text):
    """Ahead of the page's script: the terminal's stream answered in the page with `text`, all of it in
    one piece, and then held open (no new connection); `window.__push(more)` sends more of it, in one
    piece. Everything else goes to the real instance."""
    return r"""(() => {
  const text = %s;
  const f = window.fetch;
  window.fetch = function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    if (url !== "/api/terminal/out") return f.apply(this, arguments);
    const body = new ReadableStream({ start(c) {
      window.__push = (more) => c.enqueue(new TextEncoder().encode(more));
      c.enqueue(new TextEncoder().encode(text)); } });
    return Promise.resolve(new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } }));
  };
})();""" % json.dumps(text)


def more(events):
    """Events of the terminal stream as the service writes them (CONTRACT, "The stream")."""
    return "".join("event: %s\ndata: %s\n\n" % (ev, data) for ev, data in events)


def event_stream(events):
    """The terminal stream's text from its start."""
    return "retry: 3000\n\n" + more(events)


def out_event(data):
    import base64
    return ("out", base64.b64encode(data).decode("ascii"))


def status_text(state="running", since_ms=1795900000000, in_seq=0, exit_code=None):
    return json.dumps({"state": state, "since_ms": since_ms, "exit_code": exit_code, "why": "", "resumable": False,
                       "interrupted": False, "cols": 67, "rows": 43, "in_seq": in_seq, "program": "claude.exe",
                       "scrollback": 5000, "caution": False})


RUNNING = status_text()


def a_new_run(since_ms, text=b"NEXT RUN\r\n"):
    """A new run as the service may send it over an open connection: when the run changed before its
    serve thread looked, the newest status (already `running`) goes first and the `reset` after it, in
    one write [read: server.ByteStream.serve]."""
    return more([("status", status_text(since_ms=since_ms)), ("reset", '{"cut": false}'), out_event(text), ("live", "{}")])
LETTERS = "abcdeghijlmnoprstuvwyz"           # none of them a stand-in command (those are capitals)


def since(sc, n):
    """What the stand-in read after its first `n` keys, as bytes."""
    return b"".join(bytes.fromhex(k) for k in sc.keys()[n:])


class LateStatus(BrowserCase):
    """F1 and C: a status the stream brings late never takes the keys' number back (a key sent with the
    number the service took last is answered 200 and not written), and a 409 is sent again with the
    number it names."""

    def seqs(self, page):
        out = []
        for r in self.requests(page, "/api/terminal/in"):
            try:
                out.append((json.loads(r["body"])["seq"], r["status"]))
            except ValueError:
                out.append((None, r["status"]))
        return out

    def letters(self, page, n, gap):
        sent = ""
        for i in range(n):
            ch = LETTERS[i % len(LETTERS)]
            key(page, ch, text=ch)
            sent += ch
            time.sleep(gap)
        return sent

    def test_f1_every_key_arrives_once_with_and_without_a_late_stream(self):
        sc = self.scene()
        page = self.running(sc, before=(FAULTS, WATCH))
        time.sleep(1)
        n = len(sc.keys())
        sent = self.letters(page, 10, 0.2)                 # the stream on time
        page.js("window.__lag = 300")                      # 300 ms late: each status after the answers it follows
        time.sleep(1)
        sent += self.letters(page, 20, 0.2)
        H.wait_until(lambda: len(sc.keys()) >= n + len(sent), 10, 0.05)
        time.sleep(1.5)
        self.assertEqual(since(sc, n).decode("ascii", "replace"), sent, "every key once, in order: %r" % self.seqs(page))
        taken = [s for s, st in self.seqs(page) if st == 200]
        self.assertEqual(taken, sorted(set(taken)), "no number sent twice: %r" % self.seqs(page))

    def test_c_a_409_is_sent_again_with_the_number_it_names(self):
        sc = self.scene()
        page = self.running(sc, before=(FAULTS, WATCH))
        time.sleep(1)
        page.js("window.__lag = 3000")                     # the page hears of the next keys 3 s late
        time.sleep(0.5)
        n = len(sc.keys())
        at = self.summary(page)["seq"]
        # two keys from elsewhere (the page's own hook, which leaves the terminal's number alone)
        page.js("(async () => { await window.scdash.post('/api/terminal/in', {seq: %d, d: 'm'});"
                " await window.scdash.post('/api/terminal/in', {seq: %d, d: 'n'}); })()" % (at + 1, at + 2))
        key(page, "p", text="p")                           # sent as at + 1: refused with a 409 naming at + 3
        self.wait_keys(sc, n + 3)
        time.sleep(3.5)                                    # the late statuses are in
        key(page, "r", text="r")
        self.wait_keys(sc, n + 4)
        time.sleep(0.5)
        self.assertEqual(since(sc, n), b"mnpr")
        self.assertEqual(self.seqs(page)[-3:], [(at + 1, 409), (at + 3, 200), (at + 4, 200)], self.seqs(page))


class TakenBack(BrowserCase):
    def test_f3_taken_back_the_page_posts_its_size_again_before_its_stream(self):
        sc = self.scene()
        first = self.running(sc)                                     # 1920 x 1080
        own = self.summary(first)
        second = self.page(sc.url, width=1080, height=1920)          # the same profile, so the same key
        self.wait_state(second, "running")
        other = self.summary(second)
        self.assertNotEqual([own["cols"], own["rows"]], [other["cols"], other["rows"]])
        self.assertTrue(first.wait("(%s || {}).state === 'taken'" % SUMMARY, 10))
        last_size = "(() => { const l = (%s).split('\\n').map((x) => x.trim()).filter((x) => x.startsWith('SIZE '));" \
                    " return l.length ? l[l.length - 1] : null; })()" % SCREEN
        self.assertTrue(second.wait("%s === %s" % (last_size, json.dumps("SIZE %d %d" % (other["cols"], other["rows"]))), 10),
                        "the program drew for the second page")
        n = len(first.js("window.__t.req"))
        first.js("document.getElementById('terminal').focus()")
        key(first, "Enter", text="\r")
        self.wait_state(first, "running")
        after = [r for r in first.js("window.__t.req")[n:] if r["url"] in ("/api/terminal/size", "/api/terminal/out")]
        self.assertTrue(after and after[0]["url"] == "/api/terminal/size", "the size first, then the stream: %r" % after)
        self.assertEqual(json.loads(after[0]["body"]), {"cols": own["cols"], "rows": own["rows"]})
        want = "SIZE %d %d" % (own["cols"], own["rows"])
        self.assertTrue(first.wait("%s === %s" % (last_size, json.dumps(want)), 10), first.js(last_size))


class Links(BrowserCase):
    def test_l_a_link_in_the_output_opens_nothing_and_asks_nothing(self):
        sc = self.scene()
        page = self.running(sc, before=(DIALOGS, WATCH))
        key(page, "L", text="L", mods=SHIFT)
        self.wait_screen(page, "LINKED")
        x, y = page.js(r"""(() => {
          const rows = [...document.querySelectorAll('#term-screen .xterm-rows > div')];
          const row = rows.find((r) => r.textContent.includes('LINKHERE ')), col = row.textContent.indexOf('LINKHERE ');
          const r = row.getBoundingClientRect(), w = r.width / window.scdash.term().cols;
          return [r.left + (col + 4) * w, r.top + r.height / 2];
        })()""")
        page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x - 40, "y": y + 40})
        page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        self.assertTrue(page.wait("!!document.querySelector('#term-screen .xterm-cursor-pointer')", 5),
                        "xterm.js took it for a link (the console host passed the OSC 8 on)")
        url, tabs = page.js("document.URL"), len(self.edge._list())
        page.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1})
        page.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "buttons": 0, "clickCount": 1})
        time.sleep(1)
        self.assertEqual(page.js("window.__d"), [], "no dialog and no window asked for")
        self.assertEqual(page.js("document.URL"), url)
        self.assertEqual(len(self.edge._list()), tabs, "no new tab or window")


class NewRun(BrowserCase):
    def test_g_i_a_new_run_starts_on_a_reset_terminal_and_keys_typed_while_none_ran_reach_nothing(self):
        sc = self.scene()
        page = self.running(sc)
        key(page, "B", text="B", mods=SHIFT)                # a mode the next run does not set: bracketed paste
        self.wait_screen(page, "BRACKETED")
        time.sleep(3.5)                                     # an end within 3 s of the start is a failed start
        key(page, "X", text="X", mods=SHIFT)
        self.wait_state(page, "exited")
        self.assertIn("BYE", self.screen(page))
        n = len(sc.keys())
        self.focus_term(page)
        for ch in "xyz":                                    # typed while no program runs (no choice among them)
            key(page, ch, text=ch)
        time.sleep(0.5)
        key(page, "Enter", text="\r")
        self.wait_state(page, "running")
        self.wait_screen(page, "READY")
        self.assertNotIn("BYE", self.screen(page), "the new run starts on a reset terminal")
        self.focus_term(page)
        paste(page, "pasted")
        self.assertTrue(H.wait_until(lambda: b"pasted" in since(sc, n), 10), since(sc, n))
        time.sleep(0.5)
        self.assertEqual(since(sc, n), b"pasted", "nothing typed while none ran, and no bracketed paste left over")

    def test_j_keys_waiting_when_the_program_ends_are_not_typed_into_the_next_run(self):
        """Keys waiting behind a request when the program ends are dropped; and that request's answer,
        come after the next run began, does not set the next run's number."""
        sc = self.scene()
        page = self.running(sc, before=(FAULTS, WATCH))
        time.sleep(3.5)
        n = len(sc.keys())
        page.js("window.__f.hold = 6000")                   # the next key's answer comes 6 s late
        t0 = time.time()
        for ch in "abc":                                    # "a" taken by the program, "b" and "c" waiting behind it
            key(page, ch, text=ch)
        time.sleep(0.3)
        page.js("window.__f.hold = 0")
        page.js("document.getElementById('term-end').click()")
        self.wait_state(page, "idle")
        page.js("document.getElementById('terminal').focus()")
        key(page, "Enter", text="\r")                       # "start Claude", before the late answer is in
        self.wait_state(page, "running")
        sent = len(self.requests(page, "/api/terminal/in"))  # what the new run is sent from here (its focus reports too)
        self.assertLess(time.time() - t0, 5.5, "the next run began before the late answer came")
        time.sleep(max(0, 6.5 - (time.time() - t0)))        # the late answer is in
        self.focus_term(page)
        key(page, "q", text="q")
        self.wait_keys(sc, n + 2)
        time.sleep(1)
        self.assertEqual(since(sc, n), b"aq")
        after = [(r["body"], r["status"]) for r in self.requests(page, "/api/terminal/in")[sent:]]
        self.assertTrue(after and all(st == 200 for _, st in after),
                        "the new run's keys taken at once, with the new run's numbers (no 409): %r" % after)

    def test_f5_a_reset_is_drawn_where_it_stands_in_the_stream(self):
        old = b"".join(b"OLDLINE %03d\r\n" % i for i in range(300))
        text = event_stream([("status", RUNNING), ("reset", '{"cut": false}'), out_event(old), ("live", "{}"),
                             ("reset", '{"cut": false}'), out_event(b"NEWSCREEN\r\n"), ("live", "{}")])
        sc = self.scene()
        page = self.page(sc.window_url(), before=(WATCH, served_instead(text)))
        self.wait_state(page, "running")
        self.wait_screen(page, "NEWSCREEN")
        time.sleep(1)
        screen = self.screen(page)
        self.assertNotIn("OLDLINE", screen, "what came before the reset is not drawn after it")
        self.assertTrue(screen.startswith("NEWSCREEN"), screen[:200])


class Races(BrowserCase):
    """I, J and the piece's run where the service's own order does not cover them: a new run's `running`
    status can come before its `reset`, in one piece (`a_new_run`), and so before the reset drops what
    waits (with a real instance the reset came first in every try: `NewRun`). Played on a stream
    answered in the page; the key requests are answered in the page too (`window.__f.ok`)."""

    def start(self):
        sc = self.scene()
        first = event_stream([("status", RUNNING), ("reset", '{"cut": false}'), out_event(b"FIRST RUN\r\n"), ("live", "{}")])
        page = self.page(sc.window_url(), before=(FAULTS, WATCH, served_instead(first)))
        self.wait_state(page, "running")
        self.wait_screen(page, "FIRST RUN")
        self.focus_term(page)
        return page

    def push(self, page, text):
        page.js("window.__push(%s)" % json.dumps(text))

    def bodies(self, page, start=0):
        return [r["body"] for r in self.requests(page, "/api/terminal/in")[start:]]

    def test_i_keys_typed_while_exited_are_not_sent_when_the_next_run_comes(self):
        page = self.start()
        self.push(page, more([("status", status_text("exited", 1795900005000, 0, 7))]))
        self.wait_state(page, "exited")
        self.focus_term(page)
        for ch in "xyz":                                    # typed while no program runs
            key(page, ch, text=ch)
        time.sleep(0.3)
        page.js("window.__f.ok = 100")
        self.push(page, a_new_run(1795900009000))
        self.wait_screen(page, "NEXT RUN")
        time.sleep(0.5)
        self.assertEqual(self.bodies(page), [], "nothing typed while none ran is sent")

    def test_j_keys_waiting_when_the_program_ended_are_not_sent_into_the_next_run(self):
        page = self.start()
        page.js("window.__f.ok = 1; window.__f.hold = 1500")    # the first key's answer comes 1.5 s late
        for ch in "abc":                                    # "a" on its way, "b" and "c" waiting behind it
            key(page, ch, text=ch)
        self.push(page, more([("status", status_text("idle", 1795900005000, 1))]))
        self.wait_state(page, "idle")
        time.sleep(2)                                       # the late answer is in
        n = len(self.bodies(page))
        page.js("window.__f.ok = 100; window.__f.hold = 0")
        self.push(page, a_new_run(1795900009000))
        self.wait_screen(page, "NEXT RUN")
        time.sleep(0.5)
        self.assertEqual(self.bodies(page, n), [], "what waited when the program ended is not sent")

    def test_an_answer_that_comes_after_a_new_run_began_does_not_set_the_new_run_s_number(self):
        page = self.start()
        page.js("window.__f.ok = 100; window.__f.hold = 2000")  # the answer to "a" comes 2 s late
        key(page, "a", text="a")
        time.sleep(0.3)
        page.js("window.__f.hold = 0")
        self.push(page, more([("status", status_text("exited", 1795900005000, 1, 7))]) + a_new_run(1795900009000))
        self.wait_screen(page, "NEXT RUN")
        time.sleep(2.2)                                     # the late answer is in
        self.focus_term(page)
        n = len(self.bodies(page))
        key(page, "q", text="q")
        self.assertTrue(page.wait("window.__t.req.filter((r) => r.url === '/api/terminal/in').length > %d" % n, 5))
        time.sleep(0.3)
        self.assertEqual([json.loads(b) for b in self.bodies(page, n)], [{"seq": 1, "d": "q"}],
                         "the new run's first key carries the new run's first number")


class Pieces(BrowserCase):
    def test_d_a_pair_at_a_piece_s_edge_stays_whole(self):
        sc = self.scene()
        page = self.running(sc, before=(FAULTS, WATCH))
        time.sleep(1)                                       # the console host's focus reports are sent first
        n, sent = len(sc.keys()), len(self.requests(page, "/api/terminal/in"))
        text = "a" * 8191 + "\U0001F600" + "b" * 10           # the pair's first half is the 8,192nd unit
        paste(page, text)
        self.wait_keys(sc, n + len(text))
        time.sleep(0.5)
        self.assertEqual(since(sc, n), text.encode("utf-8"))
        self.assertEqual([r["status"] for r in self.requests(page, "/api/terminal/in")[sent:]], [200, 200], "two pieces")

    def test_e_a_lone_half_arrives_as_a_replacement_character(self):
        sc = self.scene()
        page = self.running(sc, before=(FAULTS, WATCH))
        n = len(sc.keys())
        page.js(r"""(() => { const t = document.querySelector('#term-screen textarea');
          t.dispatchEvent(new InputEvent('input', { data: 'x\ud800y', inputType: 'insertText', bubbles: true })); })()""")
        self.wait_keys(sc, n + 3, 10)
        time.sleep(0.5)
        self.assertEqual(since(sc, n), "x�y".encode("utf-8"))


class Failures(BrowserCase):
    def test_h_five_failures_in_a_row_drop_what_waits_and_say_so(self):
        sc = self.scene()
        page = self.running(sc, before=(FAULTS, WATCH))
        time.sleep(1)                                       # the console host's focus reports are sent first
        n, sent = len(sc.keys()), len(self.requests(page, "/api/terminal/in"))
        page.js("window.__f.fail = 1e9")
        key(page, "h", text="h")
        self.assertTrue(page.wait("(%s) === %s" % (TOAST, json.dumps(NOT_TYPED)), 15), page.js(TOAST))
        self.assertEqual(len(self.requests(page, "/api/terminal/in")) - sent, 5, "five tries")
        page.js("window.__f.fail = 0")
        time.sleep(1.5)
        self.assertEqual(len(self.requests(page, "/api/terminal/in")) - sent, 5, "and no more")
        key(page, "k", text="k")
        self.wait_keys(sc, n + 1)
        time.sleep(1)
        self.assertEqual(since(sc, n), b"k", "the dropped key never arrives, the next one does")

    def test_f6_a_count_of_failures_ends_with_the_program_it_was_counted_for(self):
        sc = self.scene()
        page = self.running(sc, before=(FAULTS, WATCH))
        time.sleep(3.5)
        n = len(sc.keys())
        page.js("window.__f.failMs = 400; window.__f.fail = 1e9")
        key(page, "a", text="a")                            # it fails, and would be tried again
        page.js("document.getElementById('term-end').click()")
        self.wait_state(page, "idle")
        time.sleep(1.5)                                     # the try in flight fails and finds no program: dropped
        self.assertEqual(page.js(TOAST), "", "dropped with the program, not after five failures")
        # The new run's first four requests fail, then one is taken. Its first request is xterm.js's own
        # focus report, sent when the console host switches focus reports on [seen 2026-11-30]: its
        # success would end any count of failures, so the faults are in place before the run starts.
        page.js("window.__f.fail = 4; window.__f.failMs = 0")
        page.js("document.getElementById('terminal').focus()")
        key(page, "Enter", text="\r")
        self.wait_state(page, "running")
        self.wait_screen(page, "READY")
        self.focus_term(page)
        key(page, "z", text="z")
        self.wait_keys(sc, n + 1, 15)
        time.sleep(0.5)
        self.assertEqual(since(sc, n), b"z")
        self.assertEqual(page.js(TOAST), "")


# ---------------------------------------------------------------- T108: the region's size in each layout

# The terminal region in the frame's own lengths (offsets are from the frame, .stage, the region's offset
# parent), the frame's size, and the region's height as drawn on the screen; `above` is the bottom of the
# rows that span the whole width in landscape (the strip, and the ship band when it has a box).
REGION = r"""(() => {
  const t = document.getElementById('terminal'), st = document.getElementById('stage');
  const above = Math.max(...[...document.querySelectorAll('.strip, #band')].filter((e) => e.getClientRects().length)
                         .map((e) => e.offsetTop + e.offsetHeight));
  return { w: t.offsetWidth, h: t.offsetHeight, left: t.offsetLeft, top: t.offsetTop, above: above,
           frame: [st.offsetWidth, st.offsetHeight], drawn_h: t.getBoundingClientRect().height,
           drawn_frame_h: st.getBoundingClientRect().height };
})()"""

# The terminal's region in its own frame's pixels, the choices under its words (text, top, bottom), and
# the lowest edge that clips them (the region, or a box inside it that hides its overflow).
CHOICES_IN_BAND = r"""(() => {
  const t = document.getElementById('terminal');
  let clip = t.getBoundingClientRect().bottom;
  for (let n = document.getElementById('term-choices'); n && n !== t.parentElement; n = n.parentElement)
    if (getComputedStyle(n).overflowY !== 'visible') clip = Math.min(clip, n.getBoundingClientRect().bottom);
  const choices = [...document.querySelectorAll('#term-choices button')].filter((b) => b.getClientRects().length)
    .map((b) => { const r = b.getBoundingClientRect(); return [b.textContent, r.top, r.bottom]; });
  return { h: t.offsetHeight, clip: clip, choices: choices };
})()"""


class PortraitBand(BrowserCase):
    """T108 (2026-11-30): with the terminal on, its region in portrait is PORTRAIT_SHARE % of the frame's
    height, across the frame's whole width at its bottom, in every portrait frame, a forced one drawn smaller
    included (there it is drawn at the frame's scale); in landscape it is the column it was (41 % of the
    frame's width, at most 780 px, from under the strip to the bottom). The terminal takes its region's size:
    95x18 at 1080x1920 (95x30 with the band of 720 px it had), 67x43 at 1920x1080, Cascadia Mono at 18 px
    [seen 2026-11-30]."""

    PINNED = {(1080, 1920): [95, 18], (1920, 1080): [67, 43]}

    def settle(self, page, where):
        time.sleep(0.6)                                 # past the ResizeObserver and TERM_FIT_MS
        ok = page.wait("(() => { const t = %s; return !!t && t.state === 'running' && !!t.posted"
                       " && t.posted[0] === t.cols && t.posted[1] === t.rows; })()" % SUMMARY, 10)
        self.assertTrue(ok, "%s: the size posted is not the terminal's own: %r" % (where, self.summary(page)))
        return page.js(REGION), self.summary(page)

    def check(self, page, where):
        r, s = self.settle(page, where)
        fw, fh = r["frame"]
        if fh > fw:
            self.assertAlmostEqual(r["h"], max(fh * PORTRAIT_SHARE / 100, PORTRAIT_FLOOR), delta=1,
                                   msg="%s: the band is %d %% of the frame's height %d, %d px at least: %r"
                                       % (where, PORTRAIT_SHARE, fh, PORTRAIT_FLOOR, r))
            self.assertEqual((r["left"], r["w"], r["top"] + r["h"]), (0, fw, fh), "%s: across the bottom: %r" % (where, r))
        else:
            self.assertAlmostEqual(r["w"], min(780, fw * 0.41), delta=1, msg="%s: the column as it was: %r" % (where, r))
            self.assertEqual((r["left"] + r["w"], r["top"], r["top"] + r["h"]), (fw, r["above"], fh),
                             "%s: down the right, from under the strip: %r" % (where, r))
        if (fw, fh) in self.PINNED:
            self.assertEqual([s["cols"], s["rows"]], self.PINNED[(fw, fh)], "%s: the terminal's size" % where)
        return r

    def test_the_missing_state_keeps_its_button_in_a_short_portrait_window(self):
        """T142, item 4: in portrait windows about 1100 px tall or less a quarter of the height left the
        "missing" state's "Enter: look again" 13 px below the band (seen at 900x1000 and 700x1000, left by
        the terminal's quarter, e174dea). The band has a floor, PORTRAIT_FLOOR px: every choice is inside
        it, and the side monitor's band (480 px) is as it was."""
        miss = self.scene(term_settings={"program": str(tempfile_dir() / "claude.exe")})
        page = self.page(miss.window_url(), width=900, height=1000)
        self.wait_state(page, "missing")
        for w, h in ((900, 1000), (700, 1000), (1080, 1100), (1080, 1200), (1080, 1920)):
            page.size(w, h)
            time.sleep(0.4)
            got = page.js(CHOICES_IN_BAND)
            tag = "%dx%d: %r" % (w, h, got)
            self.assertTrue(got["choices"], "no choice drawn: " + tag)
            self.assertEqual([c for c in got["choices"] if c[2] > got["clip"] + 0.5], [], "a choice cut by the band: " + tag)
            self.assertAlmostEqual(got["h"], max(h * PORTRAIT_SHARE / 100, PORTRAIT_FLOOR), delta=1, msg=tag)
        self.assertAlmostEqual(page.js(REGION)["h"], 480, delta=1, msg="the side monitor's band")

    def test_the_band_is_a_share_of_the_frame_s_height_and_the_column_is_as_it_was(self):
        sc = self.scene()
        page = self.running(sc, width=1080, height=1920)
        for w, h in ((1080, 1920), (1920, 1080), (1080, 1300), (900, 1400), (900, 1000), (1280, 720), (1080, 1920)):
            page.size(w, h)
            r = self.check(page, "%dx%d" % (w, h))
            self.assertEqual(r["frame"], [w, h], "the frame is the window")
        portrait = self.scene(settings={"page": {"orientation": "portrait"}})
        ppage = self.running(portrait, width=1920, height=1080)
        r = self.check(ppage, "portrait forced on 1920x1080")
        k = r["drawn_frame_h"] / r["frame"][1]
        self.assertLess(k, 0.9, "the portrait frame is drawn smaller in a landscape window")
        self.assertAlmostEqual(r["drawn_h"], r["h"] * k, delta=1, msg="the band is drawn at the frame's scale: %r" % r)
        landscape = self.scene(settings={"page": {"orientation": "landscape"}})
        lpage = self.running(landscape, width=1080, height=1920)
        self.check(lpage, "landscape forced on 1080x1920")


# ---------------------------------------------------------------- S4-B: the switch in the settings pop-up

# Stage S4-B (TerminalOff.test_1 changed on purpose; the static part is test_page_static.TerminalSwitch).
# Every scene runs the
# stand-in as its program; a scene "off" is one whose config.json says `"enabled": false` beside it.
SWITCH_HELP = {
    "off": "Off: no Claude, and the views take the terminal's room. On starts Claude in the dashboard's own window. "
           "Changing it reloads every open dashboard page.",
    "window": "Claude runs in this window's panel. Off ends Claude's conversation at once; it stays in Claude Code's own "
              "/resume list. Changing it reloads every open dashboard page.",
    "tab": "Claude runs in the dashboard's own window, not in this tab. Off ends Claude's conversation at once; it stays "
           "in Claude Code's own /resume list. Changing it reloads every open dashboard page.",
    "replay": "No terminal in a replay.",
}
TURNING = "Turning the terminal %s. Every open dashboard page reloads when the service has it."
POPUP = r"""(() => {
  const d = document.getElementById('settings'), a = document.activeElement;
  const help = document.getElementById('set-term-help'), err = document.getElementById('set-term-err');
  return { open: d.open, inside: d.contains(a),
           focus: !a ? null : a.id ? a.id : a.name ? a.name + ':' + a.value : a.tagName,
           radios: [...d.querySelectorAll('input[name="terminal"]')].map((r) => [r.value, r.checked, r.disabled]),
           help: help.textContent, helpKids: help.childElementCount,
           err: err.hidden ? null : err.textContent, errKids: err.querySelectorAll('span *').length,
           busy: [...d.querySelectorAll('[aria-busy=true]')].map((e) => e.textContent.trim()) };
})()"""
DRAWN = "document.getElementById('view-host') && !document.getElementById('view-wait')"
LABEL = '#settings label.seg__b:has(input[name="terminal"][value="%s"])'
VK = {"Tab": 9, "ArrowLeft": 37, "ArrowRight": 39, "Escape": 27}


def press(page, name, shift=False):
    """A key the browser handles itself (Tab, an arrow in a radio group): down and up, no text."""
    for kind in ("rawKeyDown", "keyUp"):
        page.call("Input.dispatchKeyEvent", {"type": kind, "key": name, "code": name, "modifiers": SHIFT if shift else 0,
                                             "windowsVirtualKeyCode": VK[name]})


class SwitchCase(BrowserCase):
    """What the S4-B classes share: a scene with the switch on or off, the pop-up opened with a real click,
    the page's documents and its posts as the browser saw them (the Network domain's events, which outlive
    a reload), and config.json changed whole, as an editor saves it."""

    def switch_scene(self, on, **kw):
        return self.scene(term_settings={"enabled": bool(on)}, **kw)

    def drawn(self, page):
        self.assertTrue(page.wait(DRAWN, 20), "the page drew nothing")

    def popup(self, page):
        page.click("#sw-gear")
        self.assertTrue(page.wait("document.getElementById('settings').open", 5), "the gear opened nothing")
        time.sleep(0.2)
        return page.js(POPUP)

    def seen(self, page):
        """Every request the page sent so far, in order, as (time in s, type, method, path, body); kept
        on the page object, since take_events hands each event out once."""
        page.pump(0.2)
        log = page.__dict__.setdefault("sent", [])
        for e in page.take_events("Network.requestWillBeSent"):
            r = e["params"]["request"]
            log.append((e["params"]["timestamp"], e["params"].get("type"), r["method"],
                        "/" + r["url"].split("/", 3)[3], r.get("postData", "")))
        return log

    def documents(self, page):
        return [t for t, kind, _m, _p, _b in self.seen(page) if kind == "Document"]

    def settings_posts(self, page):
        return [json.loads(b) for _t, _k, m, p, b in self.seen(page) if m == "POST" and p == "/api/settings"]

    def write_switch(self, sc, on):
        path = sc.inst.data / "config.json"
        tmp = path.with_name("config.json.edit")
        tmp.write_text(json.dumps({"terminal": {"enabled": on, "program": sys.executable}}), encoding="utf-8")
        os.replace(tmp, path)

    def message_says(self, sc, on, timeout=15):
        ok = H.wait_until(lambda: ((H.state(sc.port) or {}).get("service") or {}).get("terminal") is on, timeout)
        self.assertTrue(ok, "the service's message never said terminal %s" % on)

    def alive(self, pid):
        from scdash import winutil
        return any(p == pid for p, _n, _c in winutil.process_table())

    def fetch_page(self, url, patterns, before=(WATCH,)):
        """A page whose requests matching `patterns` the Fetch domain holds from its first load on; the
        navigation is sent and not waited for (its answer can need a document that is held)."""
        r = self.edge.browser.call("Target.createTarget", {"url": "about:blank"})
        page = None
        for _ in range(100):
            t = next((x for x in self.edge._list() if x.get("id") == r["targetId"] and x.get("webSocketDebuggerUrl")), None)
            if t:
                page = T.Target(t["webSocketDebuggerUrl"])
                page.target_id = r["targetId"]
                break
            time.sleep(0.05)
        self.assertIsNotNone(page)
        self.pages.append(page)
        for m in ("Page.enable", "Runtime.enable", "Network.enable"):
            page.call(m)
        page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        page.size(1920, 1080)
        for src in before:
            page.call("Page.addScriptToEvaluateOnNewDocument", {"source": src})
        page.call("Fetch.enable", {"patterns": patterns})
        page.n += 1
        page.ws.send(json.dumps({"id": page.n, "method": "Page.navigate", "params": {"url": url}}))
        return page

    def held(self, page, seconds=10):
        end = time.monotonic() + seconds
        while True:
            page.pump(0.1)
            got = page.take_events("Fetch.requestPaused")
            if got or time.monotonic() >= end:
                return got

    def fulfill(self, page, req, status, body):
        import base64
        page.call("Fetch.fulfillRequest", {"requestId": req["params"]["requestId"], "responseCode": status,
                                           "responseHeaders": [{"name": "Content-Type", "value": "application/json"}],
                                           "body": base64.b64encode(json.dumps(body).encode()).decode()})


class SwitchReload(SwitchCase):
    """15: the reload rule. A page served off that is told on reloads once; a page told what it was served
    never reloads; and a page served the other value at every load (page_vars stale, made here by rewriting
    the document as it arrives) reloads no sooner than 3 s after it began loading, every time."""

    def test_15_a_page_served_off_reloads_once_when_the_message_says_on(self):
        sc = self.switch_scene(False)
        page = self.page(sc.url)
        self.drawn(page)
        time.sleep(3.2)                                  # older than the age rule: the reload is not held
        self.assertEqual(len(self.documents(page)), 1)
        self.write_switch(sc, True)
        self.assertTrue(page.wait("document.documentElement.dataset.terminal === 'on'", 20), "the page did not reload")
        self.drawn(page)
        time.sleep(5)                                    # more messages carry true: nothing more happens
        self.assertEqual(len(self.documents(page)), 2, "loaded once more, and only once")
        self.assertTrue(page.wait("(%s || {}).state === 'locked'" % SUMMARY, 20), "the tab's region says where it runs")
        self.assertEqual(len(sc.reports()), 0, "a tab starts nothing")

    def test_15_a_page_that_keeps_getting_its_served_value_never_reloads(self):
        sc = self.switch_scene(True)
        page = self.page(sc.url)
        self.drawn(page)
        n0 = len(page.js("window.__t.req"))
        end = time.monotonic() + 10
        views = ("reference", "live")
        i = 0
        while time.monotonic() < end:                    # a message every second, each carrying terminal true
            a = page.js("window.scdash.post(%s, %s)" % (json.dumps("/api/view" if views[i % 2] == "reference" else "/api/view/live"),
                                                        json.dumps({"view": "reference"} if views[i % 2] == "reference" else {})))
            self.assertTrue(a.get("ok"), a)
            i += 1
            time.sleep(1)
        self.assertGreater(len(page.js("window.__t.req")), n0, "the same page all along")
        self.assertEqual(len(self.documents(page)), 1, "never reloaded")
        self.assertEqual(page.js("document.documentElement.dataset.terminal"), "on")

    def test_15_a_page_served_stale_reloads_no_more_often_than_every_3_s(self):
        """Fails without the age rule when page_vars is stale: then the page reloads at its first message,
        under a second after it began loading, again and again."""
        import base64
        sc = self.switch_scene(True)
        page = self.fetch_page(sc.url, [{"urlPattern": "*", "resourceType": "Document", "requestStage": "Response"}])
        rewritten = 0
        end = time.monotonic() + 11
        while time.monotonic() < end:
            page.pump(0.1)
            for e in page.take_events("Fetch.requestPaused"):
                p = e["params"]
                got = page.call("Fetch.getResponseBody", {"requestId": p["requestId"]})
                body = base64.b64decode(got["body"]) if got.get("base64Encoded") else got["body"].encode("utf-8")
                stale = body.replace(b'data-terminal="on"', b'data-terminal="off"')
                rewritten += stale != body
                heads = [x for x in p.get("responseHeaders", []) if x["name"].lower() != "content-length"]
                page.call("Fetch.fulfillRequest", {"requestId": p["requestId"], "responseCode": p.get("responseStatusCode", 200),
                                                   "responseHeaders": heads, "body": base64.b64encode(stale).decode()})
            self.seen(page)
        page.call("Fetch.disable")
        docs = self.documents(page)
        self.assertGreaterEqual(rewritten, 2, "every document was served stale")
        self.assertGreaterEqual(len(docs), 3, "the stale page reloads (the rule is a pace, not a stop): %s" % docs)
        gaps = [round(b - a, 2) for a, b in zip(docs, docs[1:])]
        self.assertTrue(all(g >= 2.95 for g in gaps), "a page reloaded sooner than 3 s after it began loading: %s" % gaps)
        self.assertLessEqual(len(docs), 5, "11 s hold at most four reloads at 3 s each: %s" % gaps)

    def test_15_the_held_reload_looks_at_the_newest_message(self):
        """Review T125 A2: the page's first message says the other switch (On, made so by EDIT) and the next,
        still inside the page's first 3 s, the one it was served (Off): when the held reload's time comes the
        newest message decides, so the page stays (one document)."""
        sc = self.switch_scene(False)
        first_on = ("(() => { let n = 0; window.__edit = (p) => { if (n++ === 0 && p.service) p.service.terminal = true;"
                    " window.__edited = n; return p; }; })();")
        page = self.page(sc.url, before=(WATCH, T.EDIT, first_on))
        self.assertTrue(page.wait("window.__edited >= 1", 10), "the first message")
        a = page.js("window.scdash.post('/api/view', {view: 'reference'})")      # a second message, as served
        self.assertTrue(a.get("ok"), a)
        self.assertTrue(page.wait("window.__edited >= 2", 5), "a second message")
        self.assertLess(page.js("performance.now()"), 2900, "both inside the page's first 3 s")
        time.sleep(4)
        self.assertEqual(len(self.documents(page)), 1, "no reload: the newest message says what the page was served")
        self.assertEqual(page.js("document.documentElement.dataset.terminal"), "off")


class SwitchInThePopUp(SwitchCase):
    """17 to 20: the switch with real pointer events in the window, both ways; an arrow key is one change;
    the help line in the window, a tab, off and a replay; Tab stays inside the pop-up and the group is one
    stop."""

    def test_17_on_then_off_with_real_pointer_events_in_the_window(self):
        sc = self.switch_scene(False)
        page = self.page(sc.window_url())
        self.drawn(page)
        time.sleep(3.2)
        s = self.popup(page)
        self.assertEqual(s["radios"], [["off", True, False], ["on", False, False]])
        self.assertEqual(s["help"], SWITCH_HELP["off"])
        page.click('#settings label.seg__b:has(input[name="terminal"][value="on"])')
        self.assertTrue(page.wait("document.documentElement.dataset.terminal === 'on'", 20), "the page did not reload")
        self.assertEqual(self.settings_posts(page), [{"key": "terminal.enabled", "value": "on"}])
        self.wait_state(page, "running")
        self.wait_screen(page, "READY")                  # the stand-in prints into the panel
        self.assertTrue(page.js("document.getElementById('terminal').getClientRects().length > 0"), "the region is there")
        pid = sc.reports()[-1]["pid"]
        self.assertTrue(self.alive(pid))
        # off, with the stand-in running: one post at the click, nothing asked
        time.sleep(3.2)
        s = self.popup(page)
        self.assertEqual(s["help"], SWITCH_HELP["window"])
        page.click('#settings label.seg__b:has(input[name="terminal"][value="off"])')
        self.assertTrue(page.wait("document.documentElement.dataset.terminal === 'off'", 20), "the page did not reload")
        self.assertEqual(self.settings_posts(page), [{"key": "terminal.enabled", "value": "on"},
                                                     {"key": "terminal.enabled", "value": "off"}], "one post for each click")
        self.assertEqual(page.take_events("Page.javascriptDialogOpening"), [], "nothing asked")
        self.drawn(page)
        self.assertTrue(page.js("document.getElementById('terminal').getClientRects().length === 0"), "the region is gone")
        self.assertFalse(page.js("document.getElementById('settings').open"), "the pop-up went with the reload")
        self.assertTrue(H.wait_until(lambda: not self.alive(pid), 6), "the stand-in outlived the switch")
        self.assertEqual([u for _t, _k, _m, u, _b in self.seen(page) if u.startswith("/vendor/")],
                         ["/vendor/xterm/xterm.css", "/vendor/xterm/xterm.js", "/vendor/xterm/addon-fit.js"],
                         "xterm.js loaded once, in the page served on, and in neither page served off")
        self.assertEqual(len(sc.reports()), 1, "nothing started again")

    def test_18_an_arrow_key_is_one_change(self):
        sc = self.switch_scene(True)
        page = self.page(sc.url)
        self.drawn(page)
        time.sleep(3.2)
        self.popup(page)
        page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        page.js("document.querySelector('#settings input[name=terminal]:checked').focus()")
        self.assertEqual(page.js(POPUP)["focus"], "terminal:on")
        press(page, "ArrowLeft")
        held = self.held(page)
        self.assertEqual(len(held), 1, "one post")
        self.assertEqual(json.loads(held[0]["params"]["request"]["postData"]), {"key": "terminal.enabled", "value": "off"})
        s = page.js(POPUP)
        self.assertEqual([r[2] for r in s["radios"]], [True, True], "the group is disabled while it is on its way")
        self.assertEqual(s["busy"], ["Off"])
        self.assertEqual(s["help"], TURNING % "off")
        # a message before the answer (another page's change of the view) leaves the group as it is
        # (review T125 F1: it enabled the cells, checked On again and put the focus back on it)
        a = page.js("window.scdash.post('/api/view', {view: 'reference'})")
        self.assertTrue(a.get("ok"), a)
        self.assertTrue(page.wait("document.getElementById('app').dataset.view === 'reference'", 10), "the message came")
        s = page.js(POPUP)
        self.assertEqual(s["radios"], [["off", True, True], ["on", False, True]], "still on its way after a message")
        self.assertNotEqual(s["focus"], "terminal:on")
        press(page, "ArrowLeft")
        press(page, "ArrowRight")
        self.assertEqual(self.held(page, 1), [], "a second key meanwhile sends nothing")
        page.call("Fetch.continueRequest", {"requestId": held[0]["params"]["requestId"]})
        page.call("Fetch.disable")
        self.message_says(sc, False)
        self.assertTrue(page.wait("document.documentElement.dataset.terminal === 'off'", 20), "the tab reloaded")
        self.assertIs(json.loads((sc.inst.data / "config.json").read_text(encoding="utf-8"))["terminal"]["enabled"], False)

    def test_18_a_refused_change_gives_the_help_line_back(self):
        """Review T125 A4: after a refusal the help line says what is in force again, not "Turning ...". """
        sc = self.switch_scene(False)
        page = self.page(sc.url)
        self.drawn(page)
        self.popup(page)
        page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        page.click(LABEL % "on")
        held = self.held(page)
        self.assertEqual(len(held), 1)
        self.assertEqual(page.js(POPUP)["help"], TURNING % "on")
        self.fulfill(page, held[0], 409, {"error": "no"})
        self.assertTrue(page.wait("!document.getElementById('set-term-err').hidden", 5))
        page.call("Fetch.disable")
        s = page.js(POPUP)
        self.assertEqual((s["help"], s["err"], s["radios"]),
                         (SWITCH_HELP["off"], "Not saved: no.", [["off", True, False], ["on", False, False]]))

    def test_19_a_tab_whose_panel_never_got_in_has_the_tab_s_words(self):
        """Review T125 F2: a plain tab served with the terminal on whose terminal files did not load (`broken`,
        never asking the stream) said "Claude runs in this window's panel" for good."""
        sc = self.switch_scene(True)
        page = self.fetch_page(sc.url, [{"urlPattern": "*/vendor/*"}])
        end = time.monotonic() + 20
        while time.monotonic() < end and (self.summary(page) or {}).get("phase") != "broken":
            for e in self.held(page, 0.3):
                page.call("Fetch.failRequest", {"requestId": e["params"]["requestId"], "errorReason": "Failed"})
        self.assertEqual(self.summary(page).get("phase"), "broken")
        self.drawn(page)
        self.assertEqual(self.popup(page)["help"], SWITCH_HELP["tab"])

    def test_19_the_help_line_follows_the_panel_with_the_pop_up_open(self):
        """Review T125 A10: the window's page with its terminal stream held has the tab's words while it
        waits, and the window's the moment the stream lets it in, the pop-up open all along."""
        sc = self.switch_scene(True)
        page = self.fetch_page(sc.window_url(), [{"urlPattern": "*/api/terminal/out*"}])
        held = self.held(page, 20)
        self.assertEqual(len(held), 1, "the stream was asked for")
        self.drawn(page)
        s = self.popup(page)
        self.assertEqual(((self.summary(page) or {}).get("phase"), s["help"]), ("loading", SWITCH_HELP["tab"]))
        page.call("Fetch.continueRequest", {"requestId": held[0]["params"]["requestId"]})
        page.call("Fetch.disable")
        self.assertTrue(page.wait("document.getElementById('set-term-help').textContent === %s" % json.dumps(SWITCH_HELP["window"]), 15),
                        page.js(POPUP))
        self.assertTrue(page.js("document.getElementById('settings').open"))

    def test_19_the_help_line_in_the_window_a_tab_off_and_a_replay(self):
        sc = self.switch_scene(True)
        # the plain tab first: once the window took its key, a page of the same browser holds it too (test_11)
        tab = self.page(sc.url)
        self.assertTrue(tab.wait("(%s || {}).state === 'locked'" % SUMMARY, 20))
        s = self.popup(tab)
        self.assertEqual((s["help"], s["helpKids"], s["radios"]), (SWITCH_HELP["tab"], 0, [["off", False, False], ["on", True, False]]))
        win = self.page(sc.window_url())
        self.wait_state(win, "running")
        off = self.switch_scene(False)
        offp = self.page(off.url)
        self.drawn(offp)
        for page, want, cells in ((win, "window", [["off", False, False], ["on", True, False]]),
                                  (offp, "off", [["off", True, False], ["on", False, False]])):
            s = self.popup(page)
            self.assertEqual((s["help"], s["helpKids"], s["radios"]), (SWITCH_HELP[want], 0, cells), want)
        for want in ("window", "tab"):
            self.assertIn("Off ends Claude's conversation at once", SWITCH_HELP[want])
            self.assertIn("/resume", SWITCH_HELP[want])
        # a replay: both cells disabled, the line says so
        import subprocess
        port = H.free_port()
        rp = subprocess.Popen([sys.executable, str(H.SCRIPT), "replay", str(H.RUN_A), "--port", str(port),
                               "--data", str(tempfile_dir() / "replay"), "--terminal", "--minutes", "10"],
                              cwd=str(H.REPO), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.addCleanup(H.end_popen, rp)
        def up():
            try:
                return H.state(port) is not None
            except service.NotListening:           # not listening yet
                return rp.poll() is not None
        self.assertTrue(H.wait_until(up, 30) and rp.poll() is None, "the replay came up")
        rpage = self.page("http://127.0.0.1:%d/" % port)
        self.drawn(rpage)
        s = self.popup(rpage)
        self.assertEqual((s["help"], [r[2] for r in s["radios"]]), (SWITCH_HELP["replay"], [True, True]))
        time.sleep(3.5)
        self.assertEqual(len(self.documents(rpage)), 1, "a replay page never reloads for the switch")

    def test_20_twelve_tabs_stay_inside_and_the_group_is_one_stop(self):
        sc = self.switch_scene(True)
        page = self.page(sc.url)
        self.drawn(page)
        s = self.popup(page)
        self.assertEqual(s["focus"], "set-h")
        once = ["set-x", "set-base", "appearance:dark", "orientation:auto", "controls:hide", "terminal:on",   # Hide: the default (ST-11)
                "frames:off", "stats:off", "tradedesk:off"] + ["INPUT"] * 18 + ["set-done"]   # frames: T619 stage F3, the sixth part; stats: T658 S3; tradedesk: plan T943 TD4;
        # the eighteen: Stats colors' amber and red fields, nine rows (T658 S6, T674; the server's three since plan T1009); its reset is disabled (nothing changed)
        seen = []
        for _ in range(2 * len(once)):                    # 14 since plan DX's fifth part (Rig controls, stage DX-P1)
            press(page, "Tab")
            s = page.js(POPUP)
            self.assertTrue(s["inside"], "Tab left the pop-up for %s" % s["focus"])
            seen.append(s["focus"])
        self.assertEqual(seen, once * 2, "the group is one stop, between Rig controls and Done")
        for _ in range(18):                               # back through Stats colors' fields
            press(page, "Tab", shift=True)
            self.assertEqual(page.js(POPUP)["focus"], "INPUT")
        press(page, "Tab", shift=True)
        self.assertEqual(page.js(POPUP)["focus"], "tradedesk:off", "one stop going back from the fields")
        press(page, "Tab", shift=True)
        self.assertEqual(page.js(POPUP)["focus"], "stats:off")
        press(page, "Tab", shift=True)
        self.assertEqual(page.js(POPUP)["focus"], "frames:off")
        press(page, "Tab", shift=True)
        self.assertEqual(page.js(POPUP)["focus"], "terminal:on")
        press(page, "Tab", shift=True)
        self.assertEqual(page.js(POPUP)["focus"], "controls:hide")


class SwitchRoom(SwitchCase):
    """21: the 18 px floor in the pop-up with its fourth part, at 1920 x 1080, 1080 x 1920 and 1280 x 720,
    with the "No connection" notice and without; and at 1920 x 1080 the whole pop-up in sight with the
    notice (fails with the closer spacing at 800 px, S3's line)."""

    BOX = """(() => { const d = document.getElementById('settings'), b = d.querySelector('.set__box'), r = d.getBoundingClientRect();
      return { scrolls: b.scrollHeight > b.clientHeight + 1, top: r.top, bottom: r.bottom, h: Math.round(r.height), ih: innerHeight,
               pad: getComputedStyle(d.querySelector('.set__part')).paddingTop, step: d.dataset.step || null }; })()"""
    # T674 (DECISIONS ST-16): the pop-up is drawn smaller to fit, its spacing in proportion to its step: --s-4
    # (the closer spacing, up to 1200 px high) and --s-5 (above) at each step, from style.css's .set[data-step] rules
    S4 = {None: "16px", "17": "15px", "16": "14px", "15": "13px", "14": "12px", "13": "12px", "12": "11px"}
    S5 = {None: "24px", "17": "23px", "16": "21px", "15": "20px", "14": "19px", "13": "17px", "12": "16px"}

    def floor(self, page, where):
        out = []
        for w, h in ((1920, 1080), (1080, 1920), (1280, 720)):
            page.size(w, h)
            time.sleep(0.3)
            out += ["%s %dx%d: %s" % (where, w, h, x) for x in page.js(T.SMALL_TYPE.replace('"body *"', '"#settings *"'))]
        return out

    def test_21_no_text_under_18_px_and_the_notice_in_sight_at_1080(self):
        self.assertIn('"body *"', T.SMALL_TYPE, "the walk this test narrows to the pop-up")
        sc = self.switch_scene(True)
        page = self.page(sc.url)
        self.drawn(page)
        self.assertTrue(page.wait("(%s || {}).state === 'locked'" % SUMMARY, 20))
        s = self.popup(page)
        self.assertEqual(s["help"], SWITCH_HELP["tab"], "the longest help line")
        problems = self.floor(page, "connected")
        page.size(1920, 1080)
        time.sleep(0.3)
        g = page.js(self.BOX)
        self.assertEqual(g["pad"], self.S4[g["step"]], "the closer spacing at 1080 px high, at its step (S3 drew 24 px there: its line was 800 px)")
        # since plan DX's fifth part (Rig controls, stage DX-P1) its content scrolls inside the box at 1080 px
        # high, as in a short window: the box itself stays in the window
        self.assertTrue(g["top"] >= 0 and g["bottom"] <= g["ih"], g)
        page.size(1920, 1300)
        time.sleep(0.3)
        g = page.js(self.BOX)
        self.assertEqual(g["pad"], self.S5[g["step"]], "S3's spacing above 1200 px, at its step")
        H.end_instance(sc.inst.data, sc.inst.procs)
        self.assertTrue(page.wait("!document.getElementById('set-gone').hidden", 20), "the notice")
        problems += self.floor(page, "the notice")
        self.assertEqual(problems, [])
        page.size(1920, 1080)
        time.sleep(0.3)
        g = page.js(self.BOX)
        # with the notice too its content scrolls inside the box since plan DX's fifth part (stage DX-P1); the box stays in the window
        self.assertTrue(g["top"] >= 0 and g["bottom"] <= g["ih"], g)
        self.assertEqual(page.js(POPUP)["radios"], [["off", False, True], ["on", True, True]], "every control disabled")
        self.assertGreater(page.js("document.querySelectorAll('#settings *').length"), 50, "the walk sees the pop-up")


def wrap_pad(at, cols, length, prefix="SCDASH_T2_WRAP_"):
    """The name of one more environment variable that moves text found at `at` in the stand-in's first
    line (the environment's names are listed before it, each as `"NAME", `) so that the soft wrap splits
    it at every width in `cols`. The shortest such name, at least as long as `prefix`."""
    for n in range(len(prefix), 20000):
        if all((at + n + 4) % c > c - length for c in cols):
            return prefix + "W" * (n - len(prefix))
    raise AssertionError("no name splits the text at %s columns" % (cols,))


def tempfile_dir():
    import shutil
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="scdash-t-"))
    import atexit
    atexit.register(shutil.rmtree, d, True)
    return d


if __name__ == "__main__":
    unittest.main()
