"""The stats panel's server numbers and their three limits (plan T1009 stage B6b, its key K7; the design is
dashboard/data/design/sdk-fields/DESIGN.md D4, option A, the user's choice of Dec 18).

In headless Edge (through tools/headless.py, as every test browser here): a real service instance on the sample log,
with a hook installed before the page's own script that sets `service.stats.on`, hands the page's own `stats` listener
the events the test writes (`window.__stats`), can rewrite each state message (`window.__over`) and, when told to
(`window.__answer`), records each POST to /api/settings and answers it itself, so a server limit can be edited and the
instance's file stays as it is. Every value is invented; the panel shows no game text.

- `OwnIsTodays`: without a `server` key the panel's node, in its three forms, and the pop-up's six rows on a message with
  six (a replay's: `Service._st_rows`) are the ones of the page before this stage: SHA-256 hashes taken on the unedited
  page (PINS), never changed afterwards.
- `States`: one test a state of the brief's table (texts, classes, units), the last event's age included.
- `GivesWay`: what the server line takes the place of, and where it is left out.
- `LineForm`: SRV and PING among the line form's items, by severity, "+N".
- `Limits`: the pop-up's nine rows, an edit, a refusal, the reset, six rows on a message with six.
- `Frames`: every state in the four frames and the line form, and the pop-up with nine rows: no text under 18 px (12 in
  the pop-up, DECISIONS PG-2 and ST-14), nothing past its box.

Skips without Edge. With `B6B_CAPTURES` naming a folder the frames test writes each capture there, named as the design
names its own (`stats-busy-A_P-off.png`, `stats-busy-line_L-off.png`, `stats-limits_P-off.png`), and with
`B6B_MEASURED` naming a file the measured figures.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_stats_server.py"`.
"""
import hashlib
import json
import os
import sys
import time
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as B
import test_page_stats as TS
import test_page_stats_limits as TL

from scdash import config, sysstats

# The unedited page's panel and pop-up (main at bf27f8e, before this stage's first edit). Never change one of these.
PINS = {
    "L-off look event": "a4227094785d31a87646196647d05588712daa34e24bc79c678fb544f61ddf8c",
    "L-off look line event": "48fd3fbc7d553f922aed14282d25e5e61900418cc824bfbe4f50f8f21a34d8ae",
    "L-off look line longest": "f86c00674ea5256387ce13dbc8dd909dc594e7e805c441ba52e76fe35e7ed094",
    "L-off look line off": "deca3be2da51e6a9cf14c9220d59cf0973f0528e4a3bf727d76677c90b786e54",
    "L-off look longest": "73a32951849cd054e783457a3f00b1e0b5fb1f514c1ba611123b580f0934edf5",
    "L-off look off": "a7b0c4ff6dc0f02c753f2108a5b5ab45b78aec30467c03e2d289047f7070e2b5",
    "L-on look event": "892acf14eec44e03350e861f580dd74308c81104f89e599614e2ad87726178e3",
    "L-on look line event": "4f482bb706334fb0d1b97c4790610224a7bc0646381543f260b09b4503910f12",
    "L-on look line longest": "11cf1484f79143784bf4426368268fcdda514ea0d9001e9dfa8fd507e6fd8c3b",
    "L-on look line off": "4ae6c0bf7e075713935f4f1c8509b3372bd38046026d746ce3b8b4cf7c77a655",
    "L-on look longest": "e959f23e24ecbb4aad453cb2255c3fa54de94cf7b87126293e786c08a71d55cd",
    "L-on look off": "85e34e53135137d62a84fc71c62a1e0cbb505fc96e935d556b31b3295569e869",
    "P-off look event": "3a3e207a55f2faedd5e762db1a7d3a3889770206979d1df063fe395f0a0ed93e",
    "P-off look line event": "2881fcd34bc5bd6878fbce46a6a38620b446b0ce9816a06333ea5ffda7f5d872",
    "P-off look line longest": "a9e410e1b6ac7b84920f5539e31d66542d440137ad06fc477ec429842a9f8023",
    "P-off look line off": "85769d7ea5ffb6bfae81b9a4cc0b0248de7523150db55d665120611c0163efa4",
    "P-off look longest": "9011bb576dd661aff5ac4a23efa506fbd15071745dce50bbee014873b1a6e9e4",
    "P-off look off": "a5a426fe7a7536a187321c4ceae5b69d0e88a390fb311e1b0262d8d5c601a607",
    "event": "431f0e9e375a7a7511744c5a4ba16e329f59a3c5026b11049b3e51e7231f2c13",
    "limits": "7484be6d997f669152a324b127f07d6e69ee9b071e822e49880d49986c95bbf5",
    "line event": "431f0e9e375a7a7511744c5a4ba16e329f59a3c5026b11049b3e51e7231f2c13",
    "line longest": "8de13daf7f15a92d3ecd77d046968959d85913d7d6b4c5ca52cd874d7fa92865",
    "line off": "ffebe7ec2b429aef2d4d821ec209e2bf626a68099a74f2e48becda340f4f4a4b",
    "longest": "5e6b07ba9c5c28ff3d887dbf793ebea4a27925aa42126e7eca12aa851b41bb9a",
    "off": "ffebe7ec2b429aef2d4d821ec209e2bf626a68099a74f2e48becda340f4f4a4b",
    "start": "901dc3deb1634ff76b97157329a2efc574a5493c296d5369a251a93ac7911840",
}

HOOK = r"""
(() => {
  const Real = window.EventSource;
  window.__statsOn = null;            // null: as the service says; true / false: set in each state message
  window.__over = null;               // a function given each state message, parsed, to change in place
  window.__answer = null;             // a function given a settings change's body: the answer, [status, object], or null
  window.__posts = [];
  window.__statsFns = [];
  window.__lastState = null;
  window.__errs = [];
  addEventListener("error", (e) => window.__errs.push(String(e.message)));
  addEventListener("unhandledrejection", (e) => window.__errs.push(String(e.reason)));
  let stateFn = null;
  const realFetch = window.fetch;
  window.fetch = function (url, opts) {
    if (opts && opts.method === "POST" && String(url).indexOf("/api/settings") >= 0) {
      const body = JSON.parse(opts.body);
      window.__posts.push(body);
      const a = window.__answer ? window.__answer(body) : null;
      if (a) return Promise.resolve(new Response(JSON.stringify(a[1]), { status: a[0], headers: { "Content-Type": "application/json" } }));
    }
    return realFetch.apply(this, arguments);
  };
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    window.__statsFns = [];
    es.addEventListener = (type, fn, opt) => {
      if (type === "stats") window.__statsFns.push(fn);
      if (type !== "state") return add(type, fn, opt);
      stateFn = (e) => {
        window.__lastState = e.data;
        const p = JSON.parse(e.data);
        p.service = p.service || {};
        if (window.__statsOn !== null) p.service.stats = Object.assign({}, p.service.stats || {}, { on: window.__statsOn });
        if (window.__over) window.__over(p);
        return fn({ data: JSON.stringify(p) });
      };
      return add(type, stateFn, opt);
    };
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
  window.__stats = (d) => { for (const f of window.__statsFns) f({ data: JSON.stringify(d) }); };
  window.__restate = () => { if (stateFn && window.__lastState) stateFn({ data: window.__lastState }); };
})();
"""

FRAMES = (("P-off", 1080, 1920, "off"), ("P-on", 1080, 1920, "on"), ("L-off", 1920, 1080, "off"), ("L-on", 1920, 1080, "on"))

# ---------------------------------------------------------------- the events (invented)


def one(text, level="ok", word=None):
    return {"text": text, "level": level, "word": word}


def server(fps, ping, loss, state="ok"):
    return {"state": state, "fps": fps, "ping": ping, "loss": loss}


MAIN = server(one("28"), one("64"), one("0.4"))
BUSY = server(one("6", "bad", "VERY LOW"), one("1,240", "bad", "VERY HIGH"), one("100", "bad", "VERY HIGH"))
ONE = server(one("?", None), one("64"), one("0.4"))
MENU = server(one("–", None), one("–", None), one("–", None), "none")
STALE = server(one("?", None), one("?", None), one("?", None), "stale")
WARN = server(one("18", "warn", "LOW"), one("210", "warn", "HIGH"), one("3.1", "warn", "HIGH"))


def event(srv=None, full=False, **over):
    """A stats event of test_page_stats (its ordinary one, or its longest with `full`), with `srv` as its `server`
    key, last; without one the key is missing, as on today's path. The game's own memory row with it (`from`)."""
    d = TS.longest() if full else TS.event()
    if srv is not None:
        d["gpu"]["vram"]["from"] = "game"
    d.update(over)
    if srv is not None:
        d["server"] = srv
    return d


def off_event(**over):
    return event(game={"state": "off", "word": "Game not running"}, fps=None, graph=None, **over)


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@unittest.skipUnless(B.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Page(unittest.TestCase):
    """The page and the helpers; its subclasses hold the tests."""

    @classmethod
    def setUpClass(cls):
        cls.scene = B.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=B.RUN_A_PLAN, terminal=True)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = B.Edge(B.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(B.GUARD, HOOK))
        cls.addClassCleanup(cls.page.close)
        cls.ready()

    @classmethod
    def ready(cls):
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__lastState", 20):
            raise AssertionError("the page drew nothing")

    def setUp(self):
        self.page.call("Page.reload")
        time.sleep(0.2)
        self.ready()
        self.shape("P-off")
        self.page.js("window.__statsOn = true; window.__restate()")
        self.assertTrue(self.page.wait("!document.getElementById('stats').hidden", 5))

    def tearDown(self):
        self.page.js("(() => { const d = document.getElementById('settings'); if (d.open) d.close(); })()")
        if self.page.js("document.getElementById('app').dataset.view") == "reference":
            self.page.js("window.scdash.post('/api/view/live', {})")
            self.assertTrue(self.page.wait("document.getElementById('app').dataset.view !== 'reference'", 10))
        self.assertEqual(self.page.js("window.__errs"), [], "no error on the page")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    # helpers
    def shape(self, frame):
        _, w, h, term = next(f for f in FRAMES if f[0] == frame)
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.35)

    def send(self, d):
        self.page.js("window.__stats(%s)" % json.dumps(d))
        time.sleep(0.1)

    def reference(self):
        """The rig reference, under which the panel is its line form."""
        a = self.page.js("window.scdash.post('/api/view', {view: 'reference'})")
        self.assertTrue(a.get("ok"), a)
        self.assertTrue(self.page.wait("document.getElementById('app').dataset.view === 'reference' && "
                                       "document.getElementById('app').dataset.rigFeed === '1'", 10))
        time.sleep(0.3)

    def settings(self, rows):
        """The settings pop-up, open, with that many limit rows."""
        self.page.click("#sw-gear")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5))
        self.assertTrue(self.page.wait("document.querySelectorAll('#set-lim .lim__r').length === %d" % rows, 5), "%d rows" % rows)
        time.sleep(0.3)


# ---------------------------------------------------------------- today unchanged (PG-1)

class OwnIsTodays(Page):
    PANEL = "document.getElementById('stats').outerHTML"
    # the pop-up's rows: the grid's markup, and each field's value and whether it can be typed in
    LIMITS = r"""(() => { const g = document.getElementById('set-lim');
      return g.outerHTML + JSON.stringify(Array.from(g.querySelectorAll('input')).map((i) => [i.value, i.disabled, i.readOnly])); })()"""
    # what the stylesheet makes of it: every drawn node's class, its place in the panel, its type size and color
    LOOK = r"""(() => { const st = document.getElementById('stats'), o = st.getBoundingClientRect();
      return JSON.stringify(Array.from(st.querySelectorAll('*')).filter((e) => e.getClientRects().length).map((e) => {
        const r = e.getBoundingClientRect(), c = getComputedStyle(e);
        return [String(e.className.baseVal === undefined ? e.className : e.className.baseVal), Math.round(r.left - o.left),
                Math.round(r.top - o.top), Math.round(r.width), Math.round(r.height), c.fontSize, c.color]; })); })()"""
    EVENTS = (("event", TS.event), ("longest", TS.longest), ("off", lambda: off_event()))

    def check(self, name, text):
        self.assertNotIn("st__srv", text)
        self.assertEqual(sha(text), PINS.get(name), name)

    def panel(self, frame, name, ev, pin=None):
        with self.subTest(frame=frame, event=name):
            self.send(ev())
            self.check(pin or name, self.page.js(self.PANEL))
            look = frame.replace("P-on", "P-off")               # the terminal band does not change the panel in portrait
            self.check("%s look %s" % (look, pin or name), self.page.js(self.LOOK))

    def test_the_full_form_and_the_row_form(self):
        self.check("start", self.page.js(self.PANEL))            # on, before the first event
        for frame, _, _, _ in FRAMES:
            self.shape(frame)
            for name, ev in self.EVENTS:
                self.panel(frame, name, ev)

    def test_the_line_form(self):
        self.reference()
        for frame, _, _, _ in FRAMES:
            self.shape(frame)
            for name, ev in self.EVENTS:
                self.panel(frame, name, ev, "line " + name)

    def test_the_pop_up_s_six_rows(self):
        self.page.js("window.__over = (p) => { Object.assign(p.service.stats, %s); }; window.__restate()"
                     % json.dumps({"limits": limit_rows(nine=False), "custom": False}))
        self.settings(6)
        self.check("limits", self.page.js(self.LIMITS))


# ---------------------------------------------------------------- the server line

# the server line as it is: null when it is not in the panel; `drawn` whether it shows
SRV = r"""(() => { const l = document.querySelector('#stats .st__srv'); if (!l) return null;
  return { drawn: l.getClientRects().length > 0, head: l.querySelector('.st__src').textContent, n: document.querySelectorAll('#stats .st__srv').length,
           items: Array.from(l.querySelectorAll('.st__i')).map((i) => [i.querySelector('.st__k').textContent, i.className,
             i.querySelector('.st__num').children[0].textContent, i.querySelector('.st__u').textContent, i.querySelector('.st__w').textContent]) }; })()"""
# the line form's items, in the order drawn; `on`: on the one line that shows
LINE = r"""(() => { const all = Array.from(document.querySelectorAll('#stats .st__line > .st__i')), top = all[0].offsetTop;
  return { more: document.querySelector('#stats .st__more').textContent,
           items: all.map((i) => ({ key: i.querySelector('.st__k').textContent, cls: i.className, on: i.offsetTop === top,
             text: i.querySelector('.st__num').children[0].textContent, unit: i.querySelector('.st__u').textContent,
             word: i.querySelector('.st__w').textContent })) }; })()"""


def drawn(sel):
    return "Array.from(document.querySelectorAll(%s)).filter((e) => e.getClientRects().length > 0).length" % json.dumps("#stats " + sel)


class States(Page):
    """A test a row of the brief's table, in the full form (the line form's are LineForm's)."""

    def srv(self):
        s = self.page.js(SRV)
        self.assertEqual((s["drawn"], s["head"], s["n"]), (True, "Server", 1))
        return [tuple(i) for i in s["items"]]

    def test_main(self):
        self.send(event(MAIN))
        self.assertEqual(self.srv(), [("FPS", "st__i lv-ok", "28", "", ""), ("Ping", "st__i lv-ok", "64", "ms", ""),
                                      ("Loss", "st__i lv-ok", "0.4", "%", "")])

    def test_busy(self):
        self.send(busy_event())
        self.assertEqual(self.srv(), [("FPS", "st__i lv-bad", "6", "", ""), ("Ping", "st__i lv-bad", "1,240", "ms", ""),
                                      ("Loss", "st__i lv-bad", "100", "%", "")])
        row = self.page.js("(() => { const r = document.querySelectorAll('#stats .st__r')[1]; return [r.className, r.textContent]; })()")
        self.assertEqual(row, ["st__r lv-bad", "GPU memory24.0of24.0GB"], "the game's own memory is the GPU memory row, and no more")

    def test_one_not_sent(self):
        self.send(event(ONE))
        self.assertEqual(self.srv(), [("FPS", "st__i is-unk", "?", "", ""), ("Ping", "st__i lv-ok", "64", "ms", ""),
                                      ("Loss", "st__i lv-ok", "0.4", "%", "")])
        self.send(event(server(None, one("?", None), one(None, None))))      # a part left out reads as not sent
        self.assertEqual([i[1:4] for i in self.srv()], [("st__i is-unk", "?", "")] * 3)

    def test_menu(self):
        self.send(event(MENU))
        self.assertEqual([i[1:4] for i in self.srv()], [("st__i is-none", "–", "")] * 3)

    def test_the_stream_is_stale(self):
        self.send(event(STALE))
        self.assertEqual([i[1:4] for i in self.srv()], [("st__i is-unk", "?", "")] * 3)
        self.assertFalse(self.page.js("document.getElementById('stats').classList.contains('is-stale')"))
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#stats .st__fps .st__num, #stats .st__t .st__num'))"
                                      ".map((e) => e.children[0].textContent)"), ["57", "71", "92", "31"], "the PC's numbers stay live")

    def test_no_event_for_three_and_a_half_seconds(self):
        self.send(event(MAIN))
        self.assertTrue(self.page.wait("document.getElementById('stats').classList.contains('is-stale')", 6))
        self.assertEqual([i[1:4] for i in self.srv()], [("st__i is-unk", "?", "")] * 3)
        self.assertEqual(self.page.js("document.querySelectorAll('#stats .lv-ok, #stats .lv-warn, #stats .lv-bad').length"), 0)
        self.send(event(MAIN))
        self.assertEqual([i[2] for i in self.srv()], ["28", "64", "0.4"], "the next event has them back")

    def test_off(self):
        self.send(event(MAIN))
        self.send(event())
        self.assertIsNone(self.page.js(SRV), "no server line")
        self.assertEqual(self.page.js(drawn(".st__set")), 1, "the settings line is back")
        self.assertEqual(sha(self.page.js(OwnIsTodays.PANEL)), PINS["event"], "today's panel again, to the byte")
        self.assertEqual(sha(self.page.js(OwnIsTodays.LOOK)), PINS["P-off look event"])

    def test_a_level_is_its_class_alone(self):
        self.send(event(WARN, fps={"text": "38", "level": "warn", "word": "LOW", "low": "27", "ms": "26.3", "limit": "GPU-bound"}))
        self.assertEqual(self.srv(), [("FPS", "st__i lv-warn", "18", "", ""), ("Ping", "st__i lv-warn", "210", "ms", ""),
                                      ("Loss", "st__i lv-warn", "3.1", "%", "")])
        self.assertEqual(self.page.js("document.querySelector('#stats .st__fps .st__w').textContent"), "", "as today's frame rate at LOW")

    def test_an_event_writes_only_what_changed(self):
        self.send(event(MAIN))
        self.page.js("window.__muts = []; window.__mo = new MutationObserver((ms) => { for (const m of ms) window.__muts.push("
                     "(document.getElementById('stats').contains(m.target) ? 'in ' : 'out ') + m.type + ' ' + m.target.nodeName); });"
                     "window.__mo.observe(document.getElementById('app'), { subtree: true, childList: true, attributes: true, characterData: true })")
        self.send(event(MAIN))
        self.assertEqual([m for m in self.page.js("window.__muts.splice(0)") if m.startswith("in")], [], "the same event again writes nothing")
        self.send(event(server(one("28"), one("65"), one("0.4"))))
        got = [m for m in self.page.js("window.__muts.splice(0)") if m.startswith("in")]
        self.assertEqual(sorted(set(got)), ["in childList SPAN"], "the one text, in the line and in the hidden line form")
        self.page.js("window.__mo.disconnect()")


class TheServicesOwn(unittest.TestCase):
    """The events above are what the service makes of a reading (no browser): `sysstats._server` on an invented model."""

    def made(self, state="in_game", stale=False, **debug):
        d = {"server_fps": 28.0, "ping_ms": 64.0, "loss_pct": 0.4}
        d.update(debug)
        return sysstats._server({"game": {"state": state}, "stale": stale, "debug": d}, None, {}, {})

    def test_each_state_s_block(self):
        self.assertEqual(self.made(), MAIN)
        self.assertEqual(self.made(server_fps=6.0, ping_ms=1240.0, loss_pct=100.0), BUSY)
        self.assertEqual(self.made(server_fps=None), ONE)
        self.assertEqual(self.made(state="front_end"), MENU)
        self.assertEqual(self.made(stale=True), STALE)
        self.assertEqual(self.made(server_fps=18.0, ping_ms=210.0, loss_pct=3.1), WARN)


# ---------------------------------------------------------------- what gives way

class GivesWay(Page):
    # each drawn item of the second-priority wrap: its class or its text, left, top and bottom
    WRAP = r"""Array.from(document.querySelectorAll('#stats .st__srv, #stats .st__sub > span, #stats .st__r')).filter((e) => e.getClientRects().length)
      .map((e) => { const r = e.getBoundingClientRect(); return [e.className || e.textContent, Math.round(r.left), Math.round(r.top), Math.round(r.bottom)]; })"""

    def test_the_full_form_s_settings_line(self):
        for frame in ("P-off", "P-on"):
            with self.subTest(frame=frame):
                self.shape(frame)
                self.send(event())
                top = self.page.js("document.querySelector('#stats .st__set').getBoundingClientRect().top")
                self.send(event(MAIN))
                self.assertEqual((self.page.js(drawn(".st__srv")), self.page.js(drawn(".st__set"))), (1, 0))
                self.assertEqual(self.page.js("document.querySelector('#stats .st__srv').getBoundingClientRect().top"), top, "in its row")
                self.assertEqual(self.page.js(drawn(".st__r > .st__num")), 4, "the table stays")
                self.send(event())
                self.assertEqual((self.page.js(drawn(".st__srv")), self.page.js(drawn(".st__set"))), (0, 1))

    def test_the_row_form_at_960_px_leads_the_wrapping_items(self):
        self.shape("L-off")
        self.send(event(MAIN))
        self.assertAlmostEqual(self.page.js("document.getElementById('stats').getBoundingClientRect().width"), 960, delta=1)
        wrap = self.page.js(self.WRAP)
        self.assertEqual(wrap[0][0], "st__srv")
        self.assertEqual((wrap[0][1], wrap[0][2]), (min(i[1] for i in wrap), min(i[2] for i in wrap)), "the first place of the wrap")
        self.assertEqual(self.page.js(drawn(".st__set")), 0)

    def test_the_row_form_at_570_px_and_in_a_short_portrait_frame_leaves_it_out(self):
        self.shape("L-on")
        self.send(event(MAIN))
        self.assertAlmostEqual(self.page.js("document.getElementById('stats').getBoundingClientRect().width"), 570, delta=1)
        self.assertEqual((self.page.js(drawn(".st__srv")), self.page.js(drawn(".st__r"))), (0, 0), "with the table, as today")
        self.page.size(1080, 1300)
        time.sleep(0.35)
        self.assertEqual((self.page.js(drawn(".st__srv")), self.page.js(drawn(".st__r")), self.page.js(drawn(".st__t"))), (0, 0, 3))


# ---------------------------------------------------------------- the line form

class LineForm(Page):
    def line(self):
        got = self.page.js(LINE)
        return [i["key"] for i in got["items"]], got

    def test_the_two_join_the_items_and_the_worst_comes_first(self):
        self.reference()
        self.shape("L-off")
        self.send(event())
        self.assertEqual(self.line()[0], ["FPS", "GPU", "GPU", "CPU"], "today's")
        self.send(event(MAIN))
        keys, got = self.line()
        self.assertEqual(keys, ["FPS", "SRV", "PING", "GPU", "GPU", "CPU"])
        self.assertEqual([(i["text"], i["unit"], i["cls"]) for i in got["items"][1:3]], [("28", "fps", "st__i lv-ok"), ("64", "ms", "st__i lv-ok")])
        self.assertEqual((got["more"], all(i["on"] for i in got["items"])), ("", True), "960 px holds the six")
        self.send(event(server(one("28"), one("1,240", "bad", "VERY HIGH"), one("0.4")),
                        gpu=dict(TS.event()["gpu"], temp={"text": "85", "level": "warn", "word": "WARM"})))
        keys, got = self.line()
        self.assertEqual(keys, ["PING", "GPU", "FPS", "SRV", "GPU", "CPU"], "bad, then warn, then the rest in their order")
        self.assertEqual([i["word"] for i in got["items"]], [""] * 6, "no word, as today's items")
        self.send(event(BUSY))
        self.assertEqual(self.line()[0], ["SRV", "PING", "FPS", "GPU", "GPU", "CPU"])
        self.send(event(ONE))
        self.assertEqual([(i["key"], i["text"], i["unit"], i["cls"]) for i in self.line()[1]["items"][1:3]],
                         [("SRV", "?", "", "st__i is-unk"), ("PING", "64", "ms", "st__i lv-ok")])
        self.send(event(MENU))
        self.assertEqual([(i["text"], i["unit"], i["cls"]) for i in self.line()[1]["items"][1:3]], [("–", "", "st__i is-none")] * 2)

    def test_the_ones_out_of_sight_are_counted(self):
        self.reference()
        for frame in ("P-off", "P-on", "L-on"):
            self.shape(frame)
            for name, d in (("main", event(MAIN)), ("busy", event(BUSY)), ("longest", event(BUSY, full=True))):
                with self.subTest(frame=frame, state=name):
                    self.send(d)
                    got = self.line()[1]
                    on = [i for i in got["items"] if i["on"]]
                    self.assertEqual(len(got["items"]), 6)
                    self.assertLess(len(on), 6, "not all six fit 570 px or less")
                    self.assertEqual(got["more"], "+%d" % (6 - len(on)))
                    self.assertEqual(on, got["items"][:len(on)], "the first ones stay")

    def test_gone_again_the_line_is_today_s(self):
        self.reference()
        self.shape("P-off")
        self.send(event(BUSY))
        self.send(event())
        self.assertEqual(self.line()[0], ["FPS", "GPU", "GPU", "CPU"])
        self.assertEqual(sha(self.page.js(OwnIsTodays.PANEL)), PINS["line event"])
        self.assertEqual(sha(self.page.js(OwnIsTodays.LOOK)), PINS["P-off look line event"])

    def test_a_line_begun_while_the_numbers_come(self):
        self.send(event(BUSY))                                   # in the full form: the two items wait
        self.reference()
        self.shape("L-off")
        self.send(event(BUSY))
        self.assertEqual(self.line()[0], ["SRV", "PING", "FPS", "GPU", "GPU", "CPU"])
        self.assertEqual(self.page.js(drawn(".st__srv")), 0, "one row of items, nothing else")


# ---------------------------------------------------------------- the pop-up's limits

def limit_rows(nine=True, **pairs):
    """The message's rows as the service words them (config's tables and recommended pairs), `pairs` in force."""
    rows = []
    for key, label, unit, lo, hi in config.STATS_LIMIT_ROWS + (config.STATS_SERVER_ROWS if nine else ()):
        rec = config.DEFAULTS["stats"]["limits"][key] or {"warn": 83, "bad": 93}
        warn, bad = pairs.get(key, (rec["warn"], rec["bad"]))
        rows.append({"key": key, "label": label, "unit": unit, "low": key in config.STATS_LOW_IS_BAD, "warn": warn, "bad": bad,
                     "rec": dict(rec), "min": lo, "max": hi})
    return rows


class Limits(Page):
    def carry(self, rows):
        """The next messages carry these rows."""
        custom = any((r["warn"], r["bad"]) != (r["rec"]["warn"], r["rec"]["bad"]) for r in rows)
        self.page.js("window.__over = (p) => { Object.assign(p.service.stats, %s); }; window.__restate()"
                     % json.dumps({"limits": rows, "custom": custom}))
        time.sleep(0.2)

    def answer(self, status, body):
        self.page.js("window.__posts = []; window.__answer = () => [%d, %s]" % (status, json.dumps(body)))

    def rows(self):
        return self.page.js(TL.ROWS)

    def row(self, key):
        return next(r for r in self.rows() if r["key"] == key)

    def type_in(self, key, which, text):
        sel = ".lim__r[data-key=%s] input[data-lim=%s]" % (key, which)
        self.page.js("document.querySelector(%s).scrollIntoView({block: 'center'})" % json.dumps(sel))
        time.sleep(0.15)
        self.page.click(sel)
        self.page.js("document.querySelector(%s).select()" % json.dumps(sel))
        self.page.type_text(text)

    def enter(self):
        for kind in ("rawKeyDown", "keyUp"):
            self.page.call("Input.dispatchKeyEvent", {"type": kind, "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
            if kind == "rawKeyDown":
                self.page.call("Input.dispatchKeyEvent", {"type": "char", "text": "\r", "key": "Enter"})

    def edit(self, key, which, text, rows):
        """A field typed in and sent, the service answering yes and its next message carrying `rows`; the one POST."""
        self.answer(200, {"ok": True, "applied": True})
        self.type_in(key, which, text)
        self.enter()
        self.assertTrue(self.page.wait("window.__posts.length > 0", 5), key)
        self.carry(rows)
        self.assertTrue(self.page.wait("!document.querySelector('.lim__r[data-key=%s] .lim__in[aria-busy]')" % key, 5), "free again")
        time.sleep(B.SETTLE)
        posts = self.page.js("window.__posts")
        self.assertEqual(len(posts), 1)
        return posts[0]

    def test_the_nine_rows_are_the_message_s(self):
        self.carry(limit_rows())
        self.settings(9)
        rows = self.rows()
        self.assertEqual([(r["key"], r["name"], r["sub"], r["unit"], r["warn"], r["bad"]) for r in rows[6:]],
                         [("server_fps", "Server frame rate", "fps, below", "fps", "20", "10"),
                          ("ping", "Ping", "ms, above", "ms", "150", "300"),
                          ("loss", "Packet loss", "%, above", "%", "2", "10")])
        self.assertEqual([r["key"] for r in rows[:6]], [r[0] for r in config.STATS_LIMIT_ROWS], "today's six before them")
        self.assertTrue(self.page.js("document.getElementById('set-lim-reset').disabled"))

    def test_an_edit_is_sent_as_one_of_today_s_is(self):
        self.carry(limit_rows())
        self.settings(9)
        mine = self.edit("ping", "warn", "120", limit_rows(ping=(120, 300)))
        self.assertEqual(mine, {"key": "stats.limits", "value": {"ping": {"warn": 120, "bad": 300}}})
        r = self.row("ping")
        self.assertEqual((r["warn"], r["bad"], r["changed"], r["sub"]), ("120", "300", ["1", ""], "ms, above · recommended 150 / 300"))
        self.assertFalse(self.page.js("document.getElementById('set-lim-reset').disabled"))
        todays = self.edit("cpu_load", "warn", "80", limit_rows(ping=(120, 300), cpu_load=(80, 95)))
        self.assertEqual(todays, {"key": "stats.limits", "value": {"cpu_load": {"warn": 80, "bad": 95}}}, "the same form")
        for key, which, text, pair in (("server_fps", "bad", "15", (20, 15)), ("loss", "warn", "5", (5, 10))):
            got = self.edit(key, which, text, limit_rows(**{key: pair}))
            self.assertEqual(got, {"key": "stats.limits", "value": {key: {"warn": pair[0], "bad": pair[1]}}})

    def test_a_refusal_is_drawn_as_one_of_today_s_is(self):
        self.carry(limit_rows())
        self.settings(9)
        self.answer(400, {"ok": False, "error": "Ping: amber must be below red"})
        self.type_in("ping", "warn", "900")
        self.enter()
        self.assertTrue(self.page.wait("!document.querySelector('.lim__r[data-key=ping] .set__msg').hidden", 5))
        r = self.row("ping")
        self.assertEqual((r["msg"], r["warn"], r["bad"], r["invalid"]),
                         ("Not taken: Ping: amber must be below red. Nothing was changed.", "150", "300", ["true", ""]))

    def test_the_reset(self):
        self.carry(limit_rows(ping=(120, 300), loss=(5, 10)))
        self.settings(9)
        self.answer(200, {"ok": True, "applied": True})
        self.page.js("document.getElementById('set-lim-reset').scrollIntoView({block: 'center'})")
        time.sleep(0.15)
        self.page.click("#set-lim-reset")
        self.assertTrue(self.page.wait("window.__posts.length > 0", 5))
        self.assertEqual(self.page.js("window.__posts"), [{"key": "stats.limits", "value": "recommended"}])
        self.carry(limit_rows())
        self.assertEqual([(r["warn"], r["bad"]) for r in self.rows()[6:]], [("20", "10"), ("150", "300"), ("2", "10")])
        self.assertTrue(self.page.wait("document.getElementById('set-lim-reset').disabled", 5))

    def test_a_limit_crossed_is_the_item_s_class_at_the_next_event(self):
        def at(**pairs):                                         # the service's own judgment of one reading by the rows in force
            limits = {r["key"]: {"warn": r["warn"], "bad": r["bad"]} for r in limit_rows(**pairs)}
            return event(sysstats._server({"game": {"state": "in_game"}, "debug": {"server_fps": 28.0, "ping_ms": 64.0, "loss_pct": 0.4}},
                                          limits, {}, {}))
        cls = "document.querySelectorAll('#stats .st__srv .st__i')[1].className"
        self.carry(limit_rows())
        self.send(at())
        self.assertEqual(self.page.js(cls), "st__i lv-ok")
        self.settings(9)
        for which, text, pair, want in (("warn", "50", (50, 300), "st__i lv-warn"), ("bad", "60", (50, 60), "st__i lv-bad")):
            self.edit("ping", which, text, limit_rows(ping=pair))
            self.send(at(ping=pair))
            self.assertEqual(self.page.js(cls), want)

    def test_a_message_with_six_rows_has_six(self):
        self.carry(limit_rows())
        self.settings(9)
        self.carry(limit_rows(nine=False))
        self.assertEqual([r["key"] for r in self.rows()], [r[0] for r in config.STATS_LIMIT_ROWS])
        self.assertEqual(sha(self.page.js(OwnIsTodays.LIMITS)), PINS["limits"], "today's pop-up again")


# ---------------------------------------------------------------- the frames (PG-6)

def busy_event():
    d = event(BUSY)
    d["gpu"]["vram"] = {"text": "24.0", "of": "24.0", "fill": 1.0, "level": "bad", "word": "FULL", "from": "game"}
    return d


STATES = (("main", lambda: event(MAIN)), ("busy", busy_event), ("one", lambda: event(ONE)), ("menu", lambda: event(MENU)),
          ("stale", lambda: event(STALE)), ("warn", lambda: event(WARN)), ("longest", lambda: event(BUSY, full=True)),
          ("off", event))

# what is drawn of the panel past its box (the design's `stOver`); the server line's own nodes past it; the room left at its
# right, inside the panel's padding; whether the view or the page scrolls
OVER = r"""(() => { const st = document.getElementById('stats'), s = st.getBoundingClientRect(), v = document.getElementById('view');
  const past = (e) => { const r = e.getBoundingClientRect(); return r.bottom > s.bottom + 1 || r.right > s.right + 1 || r.left < s.left - 1 || r.top < s.top - 1; };
  const vis = (e) => e.getClientRects().length > 0, l = st.querySelector('.st__srv');
  return { over: Array.from(st.querySelectorAll('*')).filter((e) => vis(e) && past(e)).map((e) => e.textContent),
           srv: Array.from(st.querySelectorAll('.st__srv, .st__srv *')).filter((e) => vis(e) && past(e)).map((e) => e.textContent),
           room: !l || !vis(l) ? null : Math.round(s.right - parseFloat(getComputedStyle(st).paddingRight)
             - Math.max(...Array.from(l.children).map((c) => c.getBoundingClientRect().right))),
           scrolls: v.scrollHeight > v.clientHeight + 1 || document.documentElement.scrollHeight > innerHeight + 1 }; })()"""

# the pop-up scrolled to the end of its rows: each row's texts and fields whole, inside the box and not over each other
POPUP = r"""(() => { const d = document.getElementById('settings'), b = d.querySelector('.set__box'), g = document.getElementById('set-lim');
  const rows = Array.from(g.querySelectorAll('.lim__r')), bad = [];
  g.scrollIntoView({ block: 'end' });
  const q = b.getBoundingClientRect();
  for (const r of rows) {
    const name = r.querySelector('.lim__name').getBoundingClientRect(), f = Array.from(r.querySelectorAll('.lim__in')).map((e) => e.getBoundingClientRect());
    for (const e of r.querySelectorAll('.lim__name > *, .lim__in, .lim__in > span')) {
      const c = e.getBoundingClientRect();
      if (c.left < q.left - 1 || c.right > q.right + 1 || c.top < q.top - 1 || c.bottom > q.bottom + 1) bad.push(r.dataset.key + ' out of sight: ' + e.textContent);
      if (e.clientWidth && e.scrollWidth > e.clientWidth + 1) bad.push(r.dataset.key + ' past its box: ' + e.textContent);
    }
    for (const i of r.querySelectorAll('input')) if (i.scrollWidth > i.clientWidth + 1) bad.push(r.dataset.key + ' cut: ' + i.value);
    if (name.right > f[0].left + 1 || f[0].right > f[1].left + 1) bad.push(r.dataset.key + ' over');
  }
  return { bad: bad, rows: rows.length, grid: Math.round(g.getBoundingClientRect().height), box: b.clientHeight,
           over: b.scrollHeight - b.clientHeight, wide: b.scrollWidth - b.clientWidth }; })()"""


class Frames(Page):
    def capture(self, name):
        folder = os.environ.get("B6B_CAPTURES")
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            self.page.screenshot(str(Path(folder) / ("stats-%s.png" % name)))

    def note(self, text):                                        # with B6B_MEASURED naming a file, the measured figures
        path = os.environ.get("B6B_MEASURED")
        if path:
            with open(path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(text + "\n")

    def drawn_well(self, name, form):
        r, o = self.page.js(TS.READ), self.page.js(OVER)
        self.capture(name)
        self.note("%s: room %s, past the panel %d" % (name, o["room"], len(o["over"])))
        self.assertEqual(r["small"], [], "nothing under 18 px")
        self.assertEqual((r["cut"], r["overlap"]), ([], []), "nothing cut, nothing over another")
        self.assertEqual(r["fonts"][0], max(r["fonts"]), "the PC's frame rate is the largest type")
        self.assertEqual(o["srv"], [], "the server line whole")
        self.assertFalse(o["scrolls"], "neither the view nor the page scrolls")
        if form == "full" and o["room"] is not None:              # today's settings line keeps its dropped parts out of sight
            self.assertEqual(o["over"], [], "nothing past the panel")
        if o["room"] is not None:
            self.assertGreaterEqual(o["room"], 0, "the server line inside the panel's own padding")
        return r

    def test_the_panel(self):
        for frame, _, _, _ in FRAMES:
            self.shape(frame)
            for name, ev in STATES:
                with self.subTest(frame=frame, state=name):
                    self.send(ev())
                    r = self.drawn_well("%s-A_%s" % (name, frame), "full" if frame.startswith("P") else "row")
                    self.assertEqual(self.page.js(drawn(".st__srv")), 0 if name == "off" or frame == "L-on" else 1)
                    self.assertAlmostEqual(r["row"][3], 304 if frame.startswith("P") else r["feed"][3], delta=1, msg="the row's height is today's")

    def test_the_panel_s_own_stale_state(self):
        for frame, _, _, _ in FRAMES:
            with self.subTest(frame=frame):
                self.shape(frame)
                self.send(event(BUSY))
                self.page.js("window.__statsOn = false; window.__restate(); window.__statsOn = true; window.__restate()")   # on again: no event yet
                self.assertTrue(self.page.js("document.getElementById('stats').classList.contains('is-stale')"))
                self.drawn_well("stale-panel-A_%s" % frame, "full" if frame.startswith("P") else "row")
                self.assertEqual([i[2] for i in self.page.js(SRV)["items"]], ["?"] * 3)

    def test_the_line_form(self):
        self.reference()
        for frame, _, _, _ in FRAMES:
            self.shape(frame)
            for name, ev in STATES:
                with self.subTest(frame=frame, state=name):
                    self.send(ev())
                    self.drawn_well("%s-line_%s" % (name, frame), "line")
                    got = self.page.js(LINE)
                    on = sum(1 for i in got["items"] if i["on"])
                    self.assertEqual(got["more"], "+%d" % (len(got["items"]) - on) if on < len(got["items"]) else "")

    def test_the_pop_up_with_nine_rows(self):
        wide = limit_rows(ping=(9998, 9999), server_fps=(1000, 999), loss=(99, 100))       # the widest a field takes
        for name, rows in (("limits", limit_rows()), ("limits-wide", wide)):
            self.page.js("window.__over = (p) => { Object.assign(p.service.stats, { limits: %s, custom: %s }); }; window.__restate()"
                         % (json.dumps(rows), json.dumps(rows is wide)))
            if not self.page.js("document.getElementById('settings').open"):
                self.settings(9)
            for frame, _, _, _ in FRAMES:
                with self.subTest(frame=frame, rows=name):
                    self.shape(frame)
                    fit, p = self.page.js(TL.FIT), self.page.js(POPUP)
                    self.capture("%s_%s" % (name, frame))
                    self.note("%s_%s: step %s, past the box %d px, the rows %d of its %d px" % (name, frame, fit["step"], p["over"], p["grid"], p["box"]))
                    self.assertEqual((p["rows"], p["bad"], p["wide"]), (9, [], 0), "each of the nine rows whole, all nine in sight together")
                    self.assertGreaterEqual(fit["min"], 12)
                    self.assertTrue(fit["fits"] or fit["step"] == "12", "it scrolls inside itself only at 12 px, as with six rows (ST-14)")
                    if frame.startswith("P"):
                        self.assertTrue(fit["fits"], "in portrait the whole pop-up is in sight")


if __name__ == "__main__":
    unittest.main()
