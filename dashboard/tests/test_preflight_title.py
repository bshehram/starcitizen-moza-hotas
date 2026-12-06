"""T211: the Preflight view's verdict title is drawn whole. With the default list (`joysticks.expected`,
the MOZA pair) the check has six outcomes: passed, passed in another order, the stick base missing,
the throttle missing, both missing, and waiting for the joystick list; with the list empty, a
seventh, the check off; and a list in config.json that was refused keeps the default's words with a
line of its own under the head (two of those). Each one's title must show every word at the shapes
below, and so must its note lines: no ellipsis, no
line clamped away, no word broken across two lines, the title in sight (or, where the view scrolls by
design, inside what it scrolls over), its whole text kept as its tooltip, and still the view's
largest text.

Found 2026-12-03 (T205's portrait screenshot, T207's captures): in the *tall* arrangement (portrait,
terminal off, 1080x1920) the two long titles, "Stick base and throttle connected" and "Stick base
and throttle not detected", need three lines at 112 px and the title was clamped at two ("STICK BASE
AND THROTTLE..."). The fix is style.css's alone: the title's three-line clamp, a step down in a tall
region under 960 px, and in a tall narrow region "Do this" a step under the verdict (both were 52 px
there before). The models come from the service's own board (`board.build` over invented
logs that list the two MOZA devices and an invented keyboard), and the page is the real page, served
by a real instance: each model goes in through test_page_browser's EDIT hook in place of the scene's
own, with the alerts, the strip's state word and the preflight block of its own state, so the view
region is the size it would be. Skipped without Edge on Windows (SCDASH_EDGE names it)."""
import json
import sys
import time
import unittest
from datetime import timedelta, timezone

import browser_gate
import scdash_testlib as lib
import test_page_browser as PB
from scdash import alerts, board, config, pipeline, timeline

NAMES = timeline.load_names()
PACIFIC = timezone(timedelta(hours=-8), "PST")
HEAD = ('<2026-11-27T20:57:28.386Z> BackupNameAttachment=" Build(13220821) 27 Nov 26 (12 57 20)"  -- used by backup system\n'
        '<2026-11-27T20:57:28.386Z> FileVersion: 4.10.201.48085\n')
MENU = '<2026-11-27T20:57:52.000Z> [CSessionManager::RequestFrontEnd] Started - RequestFrontEndReason="ProcessBootRequest"!\n'
AB6, MTQ = [(w["name"], w["guid_prefix"] + "-0000-0000-0000-504944564944") for w in config.EXPECTED_JOYSTICKS]
KEYBOARD = ("Example Gaming Keyboard", "77778888-0000-0000-0000-504944564944")     # invented: a keyboard that lists as a joystick

# (name, the joystick lines in order or None for none yet, joysticks.expected or None for the default,
#  the verdict the view must give, whether config.json's list was refused). A refused list leaves the
#  default's words with one more line under the head (T207's fix round, review T210 N1): two of them.
VERDICTS = (("passed", [AB6, MTQ, KEYBOARD], None, "pass", False),
            ("passed in another order", [KEYBOARD, MTQ, AB6], None, "pass", False),
            ("the stick base missing", [KEYBOARD, MTQ], None, "fail", False),
            ("the throttle missing", [AB6, KEYBOARD], None, "fail", False),
            ("both missing", [KEYBOARD], None, "fail", False),
            ("waiting", None, None, "waiting", False),
            ("the check off", [AB6, MTQ, KEYBOARD], [], "off", False),
            ("passed, the list refused", [AB6, MTQ, KEYBOARD], None, "pass", True),
            ("both missing, the list refused", [KEYBOARD], None, "fail", True))

# The shapes the brief names (the side monitor either way up, a 720p tab, a small tab), each with the
# terminal's region on and off.
SHAPES = tuple((w, h, term) for w, h in ((1080, 1920), (1920, 1080), (1280, 720), (820, 1000)) for term in ("off", "on"))
# Shapes between them where a sweep of 1,274 page shapes (760 to 2560 px wide, 720 to 2100 high,
# terminal on and off) found a default title cut before T211, one for each rule of the fix: a tall
# region under 960 px wide, where 112 px needs four lines (the step to 72 px), in portrait and in
# landscape beside the terminal; a narrow one (44 px) and a tall narrow one (52 px), where two lines
# were too few. The last is also where "Do this" was as large as the verdict.
BETWEEN = ((940, 1600, "off"), (1000, 1920, "off"), (1600, 1300, "on"), (760, 720, "on"), (1000, 900, "on"))


def log_with(devices):
    """A session's log to the main menu, listing `devices` [(name, guid)] as joystick0, 1, ...; None:
    the log's head alone (no joystick line yet, so the check is still waiting)."""
    if devices is None:
        return HEAD.encode("utf-8")
    lines = [HEAD] + ["<2026-11-27T20:57:37.%03dZ> - Connected joystick%d: %s  {%s}\n" % (700 + i, i, name, guid)
                      for i, (name, guid) in enumerate(devices)]
    return ("".join(lines) + MENU).encode("utf-8")


def outcome(devices, joysticks=None, refused=False):
    """What the page is sent for this log, a second after its last line with the game running: the
    Preflight view's model (picked, so it is built whatever the rules choose), the Live payload's
    alerts and strip (the page takes its state word and tone), and the state's preflight block."""
    with lib.TempDir() as d:
        path = d / "Game.log"
        path.write_bytes(log_with(devices))
        st = pipeline.read_whole(path, NAMES, joysticks=joysticks, joysticks_refused=refused).state
    now = st.session["last_t"] + 1
    live = board.build(st, None, {}, now, game_running=True, tz=PACIFIC)
    picked = board.build(st, None, {"view": board.pick(st, None, "preflight", now=now)}, now, game_running=True, tz=PACIFIC)
    return {"model": picked["model"], "alerts": live["alerts"], "strip": live["strip"],
            "preflight": st.to_dict(private=False)["preflight"]}


# The drawn title, measured: its size, whether any of it is clamped or broken, where it is against
# the view region, and the largest other text in the view.
PROBE = r"""
(() => {
  const el = document.querySelector('#view-host .fail__title');
  if (!el || !el.getClientRects().length) return null;
  const cs = getComputedStyle(el);
  const r = el.getBoundingClientRect();
  const v = document.getElementById('view');
  const vr = v.getBoundingClientRect();
  const over = v.classList.contains('is-over');
  const top0 = vr.top - v.scrollTop;                          // the top of what the view scrolls over
  const tn = Array.from(el.childNodes).find((n) => n.nodeType === 3);
  const rg = document.createRange(), re = /\S+/g, tops = new Set(), broken = [];
  let m;
  while (tn && (m = re.exec(tn.data))) {
    rg.setStart(tn, m.index); rg.setEnd(tn, m.index + m[0].length);
    const rs = Array.from(rg.getClientRects()).filter((x) => x.width > 0);
    if (rs.length !== 1) broken.push(m[0]);
    if (rs.length) tops.add(Math.round(rs[0].top));
  }
  // the note lines under the head (another order; a refused list): whole, and where the title must be
  const notes = Array.from(document.querySelectorAll('#view-host .pfnote span')).filter((s) => s.getClientRects().length).map((s) => {
    const q = s.getBoundingClientRect();
    return { text: s.textContent, clamped: s.scrollHeight - s.clientHeight > parseFloat(getComputedStyle(s).fontSize) / 4,
             out: q.left < vr.left - 0.5 || q.right > vr.right + 0.5 || (over ? (q.top < top0 - 0.5 || q.bottom > top0 + v.scrollHeight + 0.5)
                                                                              : (q.top < vr.top - 0.5 || q.bottom > vr.bottom + 0.5)) };
  });
  let other = 0, otherIn = '';
  for (const e of document.querySelectorAll('#view-host *')) {
    if (e === el || e.closest('svg') || e.closest('.is-cut') || !e.getClientRects().length) continue;
    if (!Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    const fs = parseFloat(getComputedStyle(e).fontSize);
    if (fs > other) { other = fs; otherIn = String(e.className); }
  }
  return { text: el.textContent, tip: el.title, fs: parseFloat(cs.fontSize), lines: tops.size, broken: broken,
           // a line clamped away hides a whole line; a pixel or two is the rounding of a box 329.3 px high
           clamped: el.scrollHeight - el.clientHeight > parseFloat(cs.fontSize) / 4, wider: el.scrollWidth > el.clientWidth + 1,
           sideways: r.left < vr.left - 0.5 || r.right > vr.right + 0.5,
           outOfSight: over ? (r.top < top0 - 0.5 || r.bottom > top0 + v.scrollHeight + 0.5)
                            : (r.top < vr.top - 0.5 || r.bottom > vr.bottom + 0.5),
           over: over, region: [Math.round(vr.width), Math.round(vr.height)], other: other, otherIn: otherIn, notes: notes };
})()
"""


class TheVerdicts(unittest.TestCase):
    """No browser: the seven logs give the seven outcomes, in the default list's own words."""

    def test_each_log_gives_its_verdict(self):
        got = {name: outcome(devs, joys, refused)["model"] for name, devs, joys, _, refused in VERDICTS}
        self.assertEqual({n: m["verdict"] for n, m in got.items()}, {n: verdict for n, _, _, verdict, _ in VERDICTS})
        self.assertIsNone(got["passed"]["note"])
        self.assertTrue(got["passed in another order"]["note"], "another order is a pass with its note")
        fails = {alerts.preflight_alert({"missing": [n for n, _ in miss]})[0] for miss in ([AB6], [MTQ], [AB6, MTQ])}
        self.assertEqual({got[n]["title"] for n in ("the stick base missing", "the throttle missing", "both missing")}, fails,
                         "the failures carry the alert's three titles")
        self.assertEqual(len({m["title"] for m in got.values()}), 6, "passed twice, then five titles of their own")
        self.assertEqual([n for n, m in got.items() if m.get("setting")], ["passed, the list refused", "both missing, the list refused"],
                         "only a refused list adds its line")
        for n in ("passed", "both missing"):
            self.assertEqual(got[n + ", the list refused"]["title"], got[n]["title"], "a refused list keeps the default's words")


@unittest.skipUnless(PB.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class VerdictTitlesInTheBrowser(unittest.TestCase):
    """One instance (samples/preflight_fail.log at the main menu, whose Live view is Preflight) and one
    page; each outcome is put on it in turn through the EDIT hook."""

    maxDiff = None                                          # every problem in the failure, not the first

    @classmethod
    def setUpClass(cls):
        cls.outcomes = [(name, outcome(devs, joys, refused)) for name, devs, joys, _, refused in VERDICTS]
        cls.scene = PB.Scene("preflight_fail.log").start()
        cls.edge = cls.page = None
        try:
            cls.edge = PB.Edge(PB.find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(PB.EDIT,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.page:
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.page.js("window.__edit = null; document.documentElement.dataset.terminal = 'on'")
        self.page.size(1920, 1080)

    def show(self, name, o):
        """The outcome on the page: its model in the Preflight view, with its own alerts, the strip's
        state word and the preflight block; a change through the service sends the message that
        carries it."""
        p = self.page
        p.js("window.__edit = (p) => { const o = %s; p.board.model = o.model; p.board.view.name = 'preflight';"
             " p.board.alerts = o.alerts; p.board.strip = Object.assign({}, p.board.strip, {state: o.strip.state, tone: o.strip.tone}); p.state.preflight = o.preflight; return p; }" % json.dumps(o))
        a = p.js("window.scdash.post('/api/timers/add', {label: 'Redraw', minutes: 30})")
        self.assertTrue(a and a.get("ok"), a)
        p.js("window.scdash.post('/api/timers/remove', {id: %s})" % json.dumps(a["timer"]["id"]))
        # its whole drawing, not the title alone: "passed in another order" has the title of
        # "passed", so a wait on the title returned on the old drawing (review T212)
        m = o["model"]
        want = [m["title"], m.get("why") or None, [x for x in (m.get("note"), m.get("setting")) if x],
                [d["name"] for d in m.get("devices") or []]]
        drawn = ("(() => { const q = (s) => Array.from(document.querySelectorAll('#view-host ' + s)).map((e) => e.textContent);"
                 " const t = document.querySelector('#view-host .fail__title'), w = document.querySelector('#view-host .fail__why');"
                 " return JSON.stringify([t ? t.textContent : null, w ? w.textContent : null, q('.pfnote span'), q('.dev__name b')]); })()")
        self.assertTrue(p.wait("%s === %s" % (drawn, json.dumps(json.dumps(want, separators=(",", ":"), ensure_ascii=False))), 10),
                        "%s: its drawing did not come: %s" % (name, p.js(drawn)))

    def at(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)                                       # the fit runs on the region's ResizeObserver

    def problems_of(self, name, title, r, where):
        if r is None:
            return ["%s, %s: no title drawn" % (name, where)]
        out = []
        say = lambda what: out.append("%s, %s: %s (%.0f px, %d lines)" % (name, where, what, r["fs"], r["lines"]))
        if r["text"] != title or r["tip"] != title:
            say("text %r, tooltip %r" % (r["text"], r["tip"]))
        if r["clamped"]:
            say("clamped (an ellipsis)")
        if r["wider"] or r["sideways"]:
            say("cut at the side")
        if r["broken"]:
            say("a word broken across lines: %s" % r["broken"])
        if r["outOfSight"]:
            say("outside the view region %s%s" % (r["region"], " (it scrolls)" if r["over"] else ""))
        if not r["fs"] > r["other"]:
            say("not the largest text: %s px in %s" % (r["other"], r["otherIn"]))
        for n in r["notes"]:
            if n["clamped"] or n["out"]:
                say("the note %r %s" % (n["text"][:40], "clamped" if n["clamped"] else "outside the view region"))
        return out

    def check(self, shapes):
        problems = []
        for name, o in self.outcomes:
            self.show(name, o)
            for w, h, term in shapes:
                self.at(w, h, term)
                problems += self.problems_of(name, o["model"]["title"], self.page.js(PROBE), "%dx%d terminal %s" % (w, h, term))
        return problems

    def test_every_default_title_is_drawn_whole_at_every_shape(self):
        self.assertEqual(self.check(SHAPES), [])

    def test_and_between_those_shapes(self):
        self.assertEqual(self.check(BETWEEN), [])

    def test_a_short_tall_region_still_holds_the_whole_view(self):
        """1040x1920 with the terminal on: a tall region only 1,155 px high (968 wide). At 112 px the
        three-line verdict, a refused list's line, three devices and "Do this" need 1,189 px, and the
        view scrolled; the verdict steps down there instead, and nothing scrolls."""
        problems = []
        for name, o in self.outcomes:
            self.show(name, o)
            self.at(1040, 1920, "on")
            r = self.page.js(PROBE)
            problems += self.problems_of(name, o["model"]["title"], r, "1040x1920 terminal on")
            if r and r["over"]:
                problems.append("%s, 1040x1920 terminal on: the view scrolls (%.0f px title)" % (name, r["fs"]))
        self.assertEqual(problems, [])


if __name__ == "__main__":
    unittest.main()
