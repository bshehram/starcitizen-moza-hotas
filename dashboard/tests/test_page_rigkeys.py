"""Stage P3 of plan T781 (§4.11 surface 5; DECISIONS RG-9): the rig reference's "Off the rig" pages and
Find's Keys line, in a real browser, on an invented actions.json put into a test instance.

  KY-V23  one "Off the rig" button on the head's second row, at its left (the user's choice of Dec 14,
          DECISIONS RG-9), that opens the four as the page's own tabs, their counts before and after the
          list is read; the head's boxes in four shapes and four filters, and the head no taller for the
          button (the diagram pages keep their room)
  KY-V24  each page complete against the file, at 18 px, the states in words, scrolling inside the section
  KY-V25  one rule from a list input to a press: tag, changed, was, cleared, shared
  KY-V26  Find's Keys line, the Stick default line, the hint; actKey and its table gone
  KY-V2, KY-V22, KY-V27, KY-V28 on these parts: the device order, three columns in a wide region, no
  text under 12 px and nothing cut, every string a text node, a malformed part left out

Run: python -m unittest discover -s dashboard/tests -p "test_page_rigkeys.py" (every browser through
tools/headless.py, by test_page_browser.Edge). The last class reads the real builder's file, made by
`tools/gamedata.py actions` from the installed game into a temporary folder; it skips with the reason
when the game's files are absent or the file has no `lists`.
"""
import contextlib
import copy
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

import browser_gate
import scdash_testlib as lib
import test_page_browser as T
import test_page_rig as R

APP = (lib.DASHBOARD / "web" / "app.js").read_text(encoding="utf-8")
WORDS40 = ["W%d" % i for i in range(40)]
THREE = ("spaceship_movement", "v_ifcs_vector_decoupling_toggle")     # unbound in the page tests' list
CLEARED = ("player", "melee_block")                                   # unbound, its mouse slot emptied here


def kb(raw, parts, **o):
    return dict({"dev": "kb", "raw": raw, "parts": parts, "src": "stock"}, **o)


def item(map_, id_, label, act, inputs):
    return {"map": map_, "id": id_, "label": label, "act": act, "inputs": inputs}


def foot_items(n):
    out = []
    for i in range(n):
        ins = [kb("f%d" % i, ["K%d" % i])]
        if i % 3 == 0:
            ins.append({"dev": "pad", "raw": "p%d" % i, "parts": ["P%d" % i], "src": "stock"})
        out.append(item("player", "foot_%02d" % i, "Foot action %02d" % i, "press", ins))
    return out


def mouse1():
    return [{"dev": "mouse", "raw": "mouse1", "parts": ["Left mouse button"], "src": "stock"}]


def kx_list():
    """The page tests' actions list (test_page_rig's) with keys the user changed and a `lists` block."""
    L = R.act_list()
    L["_meta"]["saved"] = {"read": True, "why": None, "rebinds": {"kb": 1, "mouse": 0, "pad": 0}, "cleared": 1}
    acts = {(g["id"], a["id"]): a for g in L["groups"] for a in g["actions"]}
    # three devices, a changed key, a binding with its own mode (delayed_press: "hold")
    acts[THREE].update(act="tap", inputs=[
        kb("rctrl+c", ["Right Ctrl", "C"], src="user", was=[{"raw": "c", "parts": ["C"]}]),
        {"dev": "mouse", "raw": "mouse3", "parts": ["Middle mouse button"], "src": "stock"},
        {"dev": "pad", "raw": "b", "parts": ["B"], "mode": "delayed_press", "src": "stock"}])
    acts[CLEARED]["inputs"] = [{"dev": "mouse", "src": "user", "cleared": True,
                                "was": [{"raw": "mouse1_2", "parts": ["Left + right mouse buttons"]}]}]
    travel = [
        item("spaceship_movement", "v_a", "Decoupled <b>mode</b>", "tap", [kb("c", ["C"])]),              # shared with v_b
        item("spaceship_general", "v_b", "Self destruct", "tap", [kb("c", ["C"]), kb("backspace", ["Backspace"], mode="delayed_press")]),
        item("spaceship_view", "v_c", "Look around", "press",
             [{"dev": "mouse", "raw": "maxis_x", "parts": ["Mouse left / right"], "axis": True, "src": "stock"},
              {"dev": "pad", "raw": "thumbrx", "parts": ["Right stick left / right"], "axis": True, "src": "stock"}]),
        item("spaceship_hud", "v_d", "Changed key", "press", [kb("rctrl+m", ["Right Ctrl", "M"], src="user", was=[{"raw": "m", "parts": ["M"]}])]),
        item("spaceship_hud", "v_e", "Removed key", "press",
             [kb("f1", ["F1"]), {"dev": "mouse", "src": "user", "cleared": True, "was": [{"raw": "mouse4", "parts": ["Mouse button 4"]}]}]),
    ]
    L["lists"] = {
        "activities": {
            "travel": {"total": len(travel), "items": travel},
            "mining": {"total": 0, "items": []},
            "salvage": {"total": 1, "items": [item("spaceship_salvage", "v_s", "Forty words", "press", [kb("x", WORDS40)])]},
            "combat": {"total": 2, "items": [item("spaceship_targeting", "v_t", "Unlock", "press", [kb("lalt+t", ["Left Alt", "T"])]),
                                             item("spaceship_power", "v_u", "Power", "press", [kb("u", ["U"])])]},
            "cargo": {"total": 1, "items": [item("tractor_beam", "tractor_beam_rotate", "Rotate the held object", "hold", [kb("r", ["R"])])]},
        },
        "contexts": {
            "ground": {"title": "Ground vehicle", "total": 4, "items": [
                item("vehicle_driver", "g1", "Horn", "press", [kb("h", ["H"])]),
                item("vehicle_driver", "g2", "Drive", "press",
                     [{"dev": "pad", "raw": "thumbly", "parts": ["Left stick up / down"], "axis": True, "src": "stock"}, kb("w", ["W"])]),
                item("vehicle_general", "g3", "Map", "press", [kb("f2", ["F2"])]),
                item("vehicle_general", "g4", "Boost", "press", [{"dev": "pad", "raw": "a", "parts": ["A"], "src": "stock"}])]},
            "foot": {"title": "On foot", "total": 60, "items": foot_items(60)},
            "tool.tractor": {"title": "Tractor beam", "total": 2, "items": [
                item("tractor_beam", "td", "Let go of the object", "press", [kb("b", ["B"])]),
                item("player", "attack1", "Firearm - Attack", "press", mouse1())]},
            "tool.mining": {"title": "Mining attachment", "total": 0, "items": []},
            "tool.salvage_repair": {"title": "Salvage and repair", "total": 1, "items": [item("player", "attack1", "Firearm - Attack", "press", mouse1())]},
            "tool.other": {"title": "Multi-tool", "total": 1, "items": [item("player", "attack1", "Firearm - Attack", "press", mouse1())]},
        },
        "tools": [{"class": "grin_tractor_01", "family": "tractor", "name": "MaxLift Tractor Beam"},
                  {"class": "grin_multitool_01", "family": "other", "name": "Pyro RYT Multi-Tool", "heads": [
                      {"class": "grin_multitool_01_tractorbeam", "family": "tractor", "name": "TruHold Tractor Beam Attachment"},
                      {"class": "grin_multitool_01_salvage_repair", "family": "salvage_repair", "name": "<i>Cambio</i>-Lite"}]}],
    }
    return L


# a page as drawn: each pane, its groups, each row's label and presses
KX_DRAWN = r"""
(() => Array.from(document.querySelectorAll('.rig .kx-page > .kx-body > .kx-pane')).map((p) => ({
  title: p.querySelector('.ctl__title').textContent,
  groups: Array.from(p.querySelectorAll('.kx-g')).map((g) => ({
    sub: g.querySelector('.ctl__sub') ? g.querySelector('.ctl__sub').textContent : null,
    none: g.querySelector('.kx-none') ? g.querySelector('.kx-none').textContent : null,
    rows: Array.from(g.querySelectorAll('.ctl__item')).map((r) => [r.querySelector('dt').textContent,
      Array.from(r.querySelectorAll('dd .kp')).map((k) => ({
        dev: k.querySelector('.kp__dev use') ? k.querySelector('.kp__dev use').getAttribute('href') : '',
        caps: Array.from(k.querySelectorAll(':scope > .kc')).map((c) => c.textContent),
        old: Array.from(k.querySelectorAll('.kc--old')).map((c) => c.textContent),
        tag: k.querySelector('.kp__tag') ? k.querySelector('.kp__tag').textContent : '',
        shared: !!k.querySelector('.kp__tag--shared'), yours: k.classList.contains('kp--yours'),
        cleared: k.classList.contains('kp--cleared'), text: k.textContent}))]),
  })),
})))()
"""

# every text-bearing element of the page: under 12 px, cut, or outside the page's box; a sideways scroll
KX_TEXT = r"""
(() => {
  const page = document.querySelector('.rig .kx-page'), pb = page.getBoundingClientRect(), out = [];
  for (const n of page.querySelectorAll('*')) {
    if (!n.getClientRects().length || !Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.textContent.trim())) continue;
    const r = n.getBoundingClientRect(), cs = getComputedStyle(n), fs = parseFloat(cs.fontSize);
    if (fs < 12) out.push('small ' + fs + ': ' + n.textContent.slice(0, 40));
    if (cs.overflowX !== 'visible' && n.scrollWidth > n.clientWidth + 1) out.push('cut: ' + n.textContent.slice(0, 40));
    if (r.left < pb.left - 1 || r.right > pb.right + 1) out.push('outside: ' + n.textContent.slice(0, 40));
  }
  if (document.scrollingElement.scrollWidth > innerWidth + 1) out.push('the page scrolls sideways');
  return out;
})()
"""


class Rig:
    """The page steps the tests share (test_page_rig.ActionsInTheBrowser's, on a page given each time)."""

    def settle(self):
        time.sleep(T.SETTLE)

    def state(self, p):
        return p.js("window.scdash.rig().state")

    def entry(self, p, eid):
        R.ActionsInTheBrowser.entry(self, eid, p)

    def open(self, p, gid, aid):
        R.ActionsInTheBrowser.open(self, gid, aid, p)
        return R.ActionsInTheBrowser.lines(self, gid, aid, p)

    def close_open(self, p):
        R.ActionsInTheBrowser.close_open(self, p)

    def go(self, p, pid, ready=True):
        """A page as the user reaches it: an "Off the rig" page by the head's tab, then the page's own tab."""
        if pid.startswith("kx:"):
            if not p.js("window.scdash.rig().state.page.startsWith('kx:')"):
                p.click('.rig .rig__head .kx-open')
                self.assertTrue(p.wait("window.scdash.rig().state.page.startsWith('kx:')", 5))
            if p.js("window.scdash.rig().state.page") != pid:
                p.click('.rig .kx-tabs .tab[data-page="%s"]' % pid)
        else:
            p.click('.rig .rig__head .tab[data-page="%s"]' % pid)
        self.assertTrue(p.wait("window.scdash.rig().state.page === %s" % json.dumps(pid), 5))
        if ready:
            self.assertTrue(p.wait("!!document.querySelector('.rig .kx-page .kx-pane')", 15),
                            p.js("document.querySelector('.rig .rig__main').textContent.slice(0, 300)"))
        self.settle()

    def actions(self, p):
        self.go(p, "find", ready=False)
        p.click('.rig .seg__b[data-list="actions"]')
        self.assertTrue(p.wait("!!document.querySelector('.rig .act__list')", 15))
        self.settle()

    def counts(self, p):
        """The page's own four tabs: page, name, count line, the count line's height."""
        return p.js("Array.from(document.querySelectorAll('.rig .kx-tabs .tab')).map((b) => [b.dataset.page,"
                    " b.querySelector('.tab__name').textContent, b.querySelector('.tab__n').textContent.trim(),"
                    " b.querySelector('.tab__n').getBoundingClientRect().height])")

    @contextlib.contextmanager
    def page(self, scene, edge, listing=None, size=(1080, 1920, "on"), before=(), raw=None, gone=False):
        """A page on the rig reference whose service list is `listing` (or the bytes `raw`, or no file),
        put back after."""
        target = scene.inst.data / "rig" / "actions.json"
        saved = target.read_bytes()
        if gone:
            target.unlink()
        elif raw is not None or listing is not None:
            target.write_bytes(raw if raw is not None else json.dumps(listing).encode("utf-8"))
        p = None
        try:
            p = edge.new_page(scene.url, before=before)
            p.size(size[0], size[1])
            self.assertTrue(p.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(size[2]))
            p.click("#sw-rig")
            self.assertTrue(p.wait("window.scdash.rig() !== null", 20))
            self.settle()
            yield p
        finally:
            target.write_bytes(saved)
            if p:
                p.close()
                edge.browser.call("Target.closeTarget", {"targetId": p.target_id})


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class OffTheRigInTheBrowser(Rig, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.listing = kx_list()
        cls.scene = R.ActScene(cls.listing).start()
        cls.edge = None
        try:
            cls.edge = T.Edge(T.find_edge())
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def at(self, **kw):
        return self.page(self.scene, self.edge, **kw)

    # KY-V23 (DECISIONS RG-9: one head tab, the four as the page's own tabs)
    def test_v23_one_button_on_the_second_row_opens_the_four_with_their_counts_after_the_list_is_read(self):
        with self.at() as p:
            groups = p.js("Array.from(document.querySelectorAll('.rig .tabs > .tabs__g')).map((g) => [g.querySelector('.tabs__k') ?"
                          " g.querySelector('.tabs__k').textContent : '', Array.from(g.querySelectorAll('.tab')).map((b) => b.dataset.page)])")
            self.assertEqual(groups[-1], ["", ["find"]])                                             # the row of tabs as before
            self.assertTrue(all(not pid.startswith("kx") for g in groups for pid in g[1]), groups)
            self.assertFalse(any(g[0] == "Off the rig" for g in groups))
            kx = "document.querySelector('.rig .rig__head .kx-open')"
            self.assertEqual(p.js("document.querySelectorAll('.rig .rig__head .kx-open').length"), 1)
            self.assertEqual(p.js("[%s.textContent, %s.getAttribute('aria-pressed'), %s.dataset.page]" % (kx, kx, kx)),
                             ["Off the rig", "false", "kx"])
            # on the second row, at its left: under the tabs, before the marks' key, one line tall like the filter's buttons
            where = p.js("(() => { const b = %s.getBoundingClientRect(), t = document.querySelector('.rig .tabs').getBoundingClientRect(),"
                         " k = document.querySelector('.rig .legend').getBoundingClientRect(),"
                         " m = document.querySelector('.rig .mode').getBoundingClientRect(); return [b.top - t.bottom, k.left - b.right,"
                         " b.height - m.height, Math.abs((b.top + b.bottom) / 2 - (m.top + m.bottom) / 2)]; })()" % kx)
            self.assertGreaterEqual(where[0], 0, where)
            self.assertGreaterEqual(where[1], 0, where)
            self.assertLess(abs(where[2]), 0.5, where)
            self.assertLess(where[3], 1, where)
            self.assertEqual(p.js("document.querySelectorAll('.rig .kx-tabs').length"), 0)
            fetched = "performance.getEntriesByType('resource').some((e) => e.name.endsWith('/rig/actions.json'))"
            self.assertFalse(p.js(fetched), "the list was fetched before a page asked for it")
            p.click('.rig .rig__head .kx-open')                                                     # opens the first page
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'kx:kb'", 5))
            self.assertTrue(p.wait("!!document.querySelector('.rig .kx-page .kx-pane')", 15))
            self.assertTrue(p.js(fetched))
            self.assertEqual(p.js("%s.getAttribute('aria-pressed')" % kx), "true")
            self.assertEqual([c[:3] for c in self.counts(p)], [["kx:kb", "Keyboard only", "4 lists"], ["kx:ground", "Ground vehicle", "4"],
                                                              ["kx:tools", "Hand tools", "3 tools"], ["kx:foot", "On foot", "60"]])
            self.assertEqual(p.js("Array.from(document.querySelectorAll('.rig .kx-tabs .tab')).map((b) => b.getAttribute('aria-selected'))"),
                             ["true", "false", "false", "false"])
            self.go(p, "kx:ground")
            self.go(p, "find", ready=False)
            self.assertEqual(p.js("%s.getAttribute('aria-pressed')" % kx), "false")
            self.assertEqual(p.js("document.querySelectorAll('.rig .kx-tabs').length"), 0)
            p.click('.rig .rig__head .kx-open')                                                     # the page shown last
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'kx:ground'", 5))
            self.assertEqual(p.js("document.querySelector('.rig .kx-tabs .tab[aria-selected=\"true\"]').dataset.page"), "kx:ground")

    def test_v23_the_four_tabs_keep_their_count_line_before_the_list_is_read(self):
        hang = ("(() => { const f = window.fetch; window.fetch = function (u, o) {"
                " return String(u).endsWith('/rig/actions.json') ? new Promise(() => {}) : f.apply(this, arguments); }; })();")
        with self.at(before=[hang]) as p:
            self.go(p, "kx:tools", ready=False)
            self.assertTrue(p.wait("(document.querySelector('.rig .kx-body') || {}).textContent === \"Reading the game's actions…\"", 10))
            before = self.counts(p)
            self.assertEqual([c[1:3] for c in before], [["Keyboard only", ""], ["Ground vehicle", ""], ["Hand tools", ""], ["On foot", ""]])
            find_h = p.js("document.querySelector('.rig .rig__head .tab[data-page=\"find\"] .tab__n').getBoundingClientRect().height")
            self.assertTrue(all(abs(c[3] - find_h) < 0.5 for c in before), (before, find_h))     # the line's box kept
            heights = p.js("Array.from(document.querySelectorAll('.rig .kx-tabs .tab')).map((b) => b.getBoundingClientRect().height)")
            self.assertEqual(len(set(round(x, 1) for x in heights)), 1, heights)

    def test_v23_the_head_boxes_overlap_in_no_shape_or_filter_and_the_button_takes_no_room_from_the_diagram_pages(self):
        WRAPS = (1920, 1080, "off", "flight")      # the one shape and filter where the one-row head has no room
        # the head's height with the "Off the rig" button, and with it taken out: the same in every shape and
        # filter (the user's choice of Dec 14: the diagram pages keep exactly the room they had); on an "Off
        # the rig" page and on a diagram page, no two head boxes overlap, none leaves the section (the
        # filters All and Flight fill the row of tabs on the side monitor), and nothing scrolls sideways
        room = ("(() => { const t = document.querySelector('.rig .rig__head .kx-open'), up = t.parentNode, nx = t.nextSibling;"
                " const head = document.querySelector('.rig .rig__head'), a = head.getBoundingClientRect().height,"
                " tops = Array.from(document.querySelectorAll('.rig .tabs .tab')).map((b) => Math.round(b.getBoundingClientRect().top));"
                " t.remove(); const b = head.getBoundingClientRect().height; up.insertBefore(t, nx); return [a, b, new Set(tops).size]; })()")
        problems = []
        with self.at() as p:
            for pid in ("kx:kb", R.RIG["views"][0]["id"]):
                self.go(p, pid, ready=pid.startswith("kx:"))
                for (w, hh, term), f in [(s, f) for s in R.SHAPES for f in R.FILTERS]:
                    p.size(w, hh)
                    p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                    p.js("document.querySelector('.rig .mode[data-mode=%s]').click()" % json.dumps(f))
                    time.sleep(0.3)
                    at = "%s %dx%d %s %s" % (pid, w, hh, term, f)
                    boxes = p.js("Array.from(document.querySelectorAll('.rig .tabs__g, .rig .kx-open, .rig .legend, .rig .modes')).map((n) => {"
                                 " const r = n.getBoundingClientRect(); return [n.className, r.left, r.top, r.right, r.bottom]; })")
                    for i, a in enumerate(boxes):
                        for b in boxes[i + 1:]:
                            if a[1] < b[3] - 1 and b[1] < a[3] - 1 and a[2] < b[4] - 1 and b[2] < a[4] - 1:
                                problems.append("%s: %s over %s" % (at, a[0], b[0]))
                    problems += ["%s: %s" % (at, x) for x in p.js(R.HEAD_OVERLAPS)]
                    kb = p.js("(() => { const s = document.querySelector('.rig').getBoundingClientRect(), b = document.querySelector('.rig .kx-open')"
                              ".getBoundingClientRect(); return [b.left - s.left, s.right - b.right, b.top - s.top]; })()")
                    if min(kb) < -1:
                        problems.append("%s: the button leaves the section %s" % (at, kb))
                    with_tab, without, rows = p.js(room)
                    if (w, hh, term, f) == WRAPS:
                        # the one case with no room (RG-9, the lead's call of Dec 14): the key, the filter and
                        # the button drop to a row of their own, together, under the tabs and at the right
                        tools = p.js("(() => { const c = (s) => { const r = document.querySelector(s).getBoundingClientRect();"
                                     " return [r.top, r.bottom, (r.top + r.bottom) / 2, r.right]; }; return [c('.rig .tabs'),"
                                     " c('.rig .kx-open'), c('.rig .legend'), c('.rig .modes'), c('.rig .rig__head')]; })()")
                        tabs_, kx_, legend_, modes_, head_ = tools
                        if not with_tab - without > 30:
                            problems.append("%s: the button did not take the head's full-row rule (%.1f px)" % (at, with_tab - without))
                        if not (kx_[0] >= tabs_[1] - 1 and abs(kx_[2] - legend_[2]) < 1 and abs(kx_[2] - modes_[2]) < 1
                                and abs(modes_[3] - head_[3]) < 1.5):
                            problems.append("%s: the key, the filter and the button are not one row under the tabs: %s" % (at, tools))
                    elif abs(with_tab - without) > 0.5:
                        problems.append("%s: the head is %.1f px taller with the button" % (at, with_tab - without))
                    if rows != 1:
                        problems.append("%s: the head's tabs stand on %d rows" % (at, rows))
                    if p.js("document.scrollingElement.scrollWidth > innerWidth + 1"):
                        problems.append("%s: scrolls sideways" % at)
        self.assertEqual(problems, [])

    # KY-V24, KY-V25, KY-V2, KY-V27, KY-V28
    def test_v24_v25_keyboard_only_is_complete_in_order_with_its_marks(self):
        with self.at() as p:
            self.go(p, "kx:kb")
            panes = p.js(KX_DRAWN)
            self.assertEqual([x["title"] for x in panes], ["Travel · keyboard and mouse only", "Mining", "Salvage", "Combat", "Cargo"])
            acts = self.listing["lists"]["activities"]
            for pane, name in zip(panes, ("travel", "mining", "salvage", "combat", "cargo")):
                self.assertEqual([r[0] for r in pane["groups"][0]["rows"]], [x["label"] for x in acts[name]["items"]], name)
            self.assertEqual(panes[1]["groups"][0]["none"], "None")
            rows = dict(panes[0]["groups"][0]["rows"])
            # a key two actions hold: its tag boxed on both rows; v_b's other key carries its own mode's tag
            self.assertEqual([(k["caps"], k["tag"], k["shared"]) for k in rows["Decoupled <b>mode</b>"]], [(["C"], "tap", True)])
            self.assertEqual([(k["caps"], k["tag"], k["shared"]) for k in rows["Self destruct"]],
                             [(["C"], "tap", True), (["Backspace"], "hold", False)])
            self.assertEqual(p.js("document.querySelectorAll('.rig .kx-page b').length"), 0)         # the label as characters
            self.assertEqual([(k["dev"], k["caps"]) for k in rows["Look around"]],                     # the controller first; an axis as given
                             [("#i-pad", ["Right stick left / right"]), ("#i-mouse", ["Mouse left / right"])])
            changed = rows["Changed key"][0]
            self.assertTrue(changed["yours"])
            self.assertEqual((changed["caps"], changed["old"]), (["Right Ctrl", "M"], ["M"]))
            self.assertIn("was", changed["text"])
            cleared = rows["Removed key"]
            self.assertEqual([(k["cleared"], k["old"]) for k in cleared], [(False, []), (True, ["Mouse button 4"])])
            self.assertTrue(cleared[1]["text"].endswith("removed"))
            self.assertEqual(panes[2]["groups"][0]["rows"][0][1][0]["caps"], WORDS40[:4])            # P1's bound inside a press
            self.assertEqual(p.js(KX_TEXT), [])
            sizes = p.js("Array.from(document.querySelectorAll('.rig .kx-page dt, .rig .kx-page dd .kc')).map((n) => getComputedStyle(n).fontSize)")
            self.assertEqual(set(sizes), {"18px"})                                                    # 18 px, never stepped

    def test_v24_the_context_pages_put_the_controller_first_and_on_foot_scrolls_inside_the_section(self):
        with self.at() as p:
            self.go(p, "kx:ground")
            pane = p.js(KX_DRAWN)
            self.assertEqual([x["title"] for x in pane], ["Ground vehicle · 4 actions"])
            self.assertEqual([r[0] for r in pane[0]["groups"][0]["rows"]], ["Drive", "Boost", "Horn", "Map"])
            self.go(p, "kx:foot")
            pane = p.js(KX_DRAWN)
            self.assertEqual(pane[0]["title"], "On foot · 60 actions")
            items = self.listing["lists"]["contexts"]["foot"]["items"]
            pad = lambda x: any(i["dev"] == "pad" for i in x["inputs"])
            self.assertEqual([r[0] for r in pane[0]["groups"][0]["rows"]],
                             [x["label"] for x in items if pad(x)] + [x["label"] for x in items if not pad(x)])
            p.size(1920, 1080)                     # a region shorter than the 60 rows (in portrait they fit)
            time.sleep(0.4)
            sc = p.js("(() => { const n = document.querySelector('.rig .kx-body'); return [n.scrollHeight, n.clientHeight,"
                      " getComputedStyle(n).overflowY]; })()")
            self.assertGreater(sc[0], sc[1] + 50)
            self.assertEqual(sc[2], "auto")
            self.assertFalse(p.js("document.scrollingElement.scrollHeight > innerHeight + 1"), "the view scrolls")
            tabs = "document.querySelector('.rig .kx-tabs').getBoundingClientRect().top"
            top = p.js(tabs)
            p.js("document.querySelector('.rig .kx-body').scrollTop = 400")
            self.assertGreater(p.js("document.querySelector('.rig .kx-body').scrollTop"), 0)
            self.assertEqual(p.js("document.querySelector('.rig').scrollTop"), 0)
            self.assertEqual(p.js(tabs), top)                                                         # the page's tabs stay
            # drawn again (the service's word) on the same page: the body keeps its place
            m = p.js("document.querySelector('.rig .rig__head .mode[aria-pressed=\"false\"]').dataset.mode")
            p.click('.rig .rig__head .mode[data-mode="%s"]' % m)
            self.assertTrue(p.wait("window.scdash.rig().state.mode === %s" % json.dumps(m), 5))
            self.assertGreater(p.js("document.querySelector('.rig .kx-body').scrollTop"), 0)
            self.assertEqual(p.js(KX_TEXT), [])

    def test_v24_hand_tools_one_group_per_family_named_by_the_game(self):
        with self.at() as p:
            self.go(p, "kx:tools")
            pane = p.js(KX_DRAWN)
            self.assertEqual([x["title"] for x in pane], ["Hand tools"])
            self.assertEqual([g["sub"] for g in pane[0]["groups"]],
                             ["Tractor beam · MaxLift Tractor Beam, TruHold Tractor Beam Attachment", "Mining attachment",
                              "Salvage and repair · <i>Cambio</i>-Lite", "Multi-tool · Pyro RYT Multi-Tool"])
            self.assertEqual([g["none"] for g in pane[0]["groups"]], [None, "None", None, None])
            self.assertEqual([r[0] for r in pane[0]["groups"][0]["rows"]], ["Let go of the object", "Firearm - Attack"])
            self.assertEqual(p.js("document.querySelectorAll('.rig .kx-page i').length"), 0)
            # one action in two groups is one action: its key is not "shared"
            self.assertFalse(any(k["shared"] for g in pane[0]["groups"] for r in g["rows"] for k in r[1]))
            self.assertEqual(p.js(KX_TEXT), [])

    def test_v22_three_columns_in_a_wide_region_two_under(self):
        with self.at(size=(1920, 1080, "off")) as p:
            self.go(p, "kx:foot")
            cols = "getComputedStyle(document.querySelector('.rig .kx-pane .ctl__list')).gridTemplateColumns.split(' ').length"
            self.assertEqual(p.js(cols), 3)
            p.size(1080, 1920)
            p.js("document.documentElement.dataset.terminal = 'on'")
            time.sleep(0.4)
            self.assertEqual(p.js(cols), 2)

    # KY-V26
    def test_v26_find_the_keys_line_the_stick_default_and_the_hint(self):
        groups = self.listing["groups"]
        ship = [(g["id"], a) for g in groups if g["scope"] == "ship" for a in g["actions"]]
        none_g, none = next((gid, a) for gid, a in ship if not a.get("inputs") and not (a.get("keys") or {}).get("js"))
        stick_g, stick = next((gid, a) for gid, a in ship if (a.get("keys") or {}).get("js"))
        with self.at(size=(1920, 1080, "on")) as p:
            self.actions(p)
            sel = R.act_sel(*THREE)
            self.assertEqual(p.js("document.querySelector(%s).textContent" % json.dumps(sel + " .rr__h")), "Keyboard Right Ctrl + C")
            lines = self.open(p, *THREE)
            self.assertNotIn("Game default", lines)
            presses = p.js("Array.from(document.querySelectorAll(%s)).map((k) => [k.querySelector('.kp__dev use').getAttribute('href'),"
                           " k.classList.contains('kp--yours'), k.textContent])" % json.dumps(sel + " .ar__v .kp"))
            self.assertEqual(presses, [["#i-pad", False, "Bhold"], ["#i-kb", True, "Right Ctrl+CtapwasC"], ["#i-mouse", False, "Middle mouse buttontap"]])
            self.close_open(p)
            self.entry(p, "g:" + none_g)
            lines = self.open(p, none_g, none["id"])
            self.assertEqual(lines["Keys"], "none on keyboard, mouse or controller")
            self.assertNotIn("Stick default", lines)
            self.close_open(p)
            self.entry(p, "g:" + stick_g)
            self.assertEqual(self.open(p, stick_g, stick["id"])["Stick default"], "joystick " + ", ".join(stick["keys"]["js"]))
            self.close_open(p)
            self.entry(p, "off")
            msel = R.act_sel(*CLEARED)
            self.assertEqual(p.js("(document.querySelector(%s) || {textContent: ''}).textContent" % json.dumps(msel + " .rr__h")), "")
            self.assertEqual(self.open(p, *CLEARED)["Keys"], "Left + right mouse buttonsremoved")
            self.assertEqual(p.js("document.querySelectorAll(%s).length" % json.dumps(msel + " .kp--cleared .kc--old")), 1)

    def test_v26_actkey_and_its_table_are_gone(self):
        for name in ("actKey", "actMouse", "ACT_KEY_WORDS"):
            self.assertNotRegex(APP, r"\b%s\b" % name)

    # the states (KY-V24, KY-V26)
    def test_states_no_lists_and_a_list_made_before_the_keys(self):
        none = copy.deepcopy(self.listing)
        none["lists"] = None
        with self.at(listing=none) as p:
            for pid in ("kx:kb", "kx:ground", "kx:tools", "kx:foot"):
                self.go(p, pid, ready=False)
                self.assertTrue(p.wait("(document.querySelector('.rig .kx-body') || {}).textContent === 'No lists in this actions list'", 10), pid)
            self.assertEqual([c[2] for c in self.counts(p)], ["", "", "", ""])
        old = copy.deepcopy(self.listing)
        del old["_meta"]["saved"]
        with self.at(listing=old) as p:
            self.go(p, "kx:foot", ready=False)
            self.assertTrue(p.wait("(document.querySelector('.rig .kx-body') || {}).textContent === '?This list was made before the keys were read'", 10))
            self.actions(p)
            sel = R.act_sel(*THREE)
            self.assertEqual(p.js("(document.querySelector(%s) || {textContent: ''}).textContent" % json.dumps(sel + " .rr__h")), "")
            self.assertEqual(self.open(p, *THREE)["Keys"], "?")

    def test_states_being_read_no_file_and_a_damaged_one(self):
        hang = ("(() => { const f = window.fetch; window.fetch = function (u, o) {"
                " return String(u).endsWith('/rig/actions.json') ? new Promise(() => {}) : f.apply(this, arguments); }; })();")
        with self.at(before=[hang]) as p:
            self.go(p, "kx:kb", ready=False)
            self.assertTrue(p.wait("(document.querySelector('.rig .kx-body') || {}).textContent === \"Reading the game's actions…\"", 10))
        for kw in ({"gone": True}, {"raw": b"{ not json"}):
            with self.at(**kw) as p:
                self.go(p, "kx:ground", ready=False)
                self.assertTrue(p.wait("!!document.querySelector('.rig .kx-page .rig__fail')", 20), kw)
                self.assertIn("The game's actions could not be read", p.js("document.querySelector('.rig .kx-body').textContent"))
                self.assertEqual(len(self.counts(p)), 4)                                              # the page's tabs stand
                self.assertTrue(p.js("!!document.querySelector('.rig .rig__head .tabs')"))

    def test_v28_a_malformed_list_is_left_out_and_the_section_stands(self):
        bad = copy.deepcopy(self.listing)
        L = bad["lists"]
        L["activities"]["travel"]["items"][0]["inputs"] = "kb c"                 # an `inputs` that is a string
        L["activities"]["combat"] = "not a list"
        L["contexts"]["foot"] = ["neither"]
        L["contexts"]["ground"]["items"].append({"label": 7})                   # no label: left out
        L["tools"] = "x"
        with self.at(listing=bad) as p:
            self.go(p, "kx:kb")
            panes = p.js(KX_DRAWN)
            self.assertEqual(panes[0]["groups"][0]["rows"][0], ["Decoupled <b>mode</b>", []])
            self.assertEqual(panes[3]["groups"][0]["none"], "None")
            self.go(p, "kx:foot")
            self.assertEqual(p.js(KX_DRAWN)[0]["groups"][0]["none"], "None")
            self.go(p, "kx:ground")
            self.assertEqual(len(p.js(KX_DRAWN)[0]["groups"][0]["rows"]), 4)
            self.go(p, "kx:tools")
            self.assertEqual(p.js(KX_DRAWN)[0]["groups"][0]["sub"], "Tractor beam")
            self.assertTrue(p.js("!!document.querySelector('.rig .rig__head .tabs')"))


def real_list():
    """`tools/gamedata.py actions` run on the installed game into a temporary folder: (doc, None), or
    (None, the reason there is none)."""
    tools = lib.DASHBOARD.parent / "tools"
    live = os.environ.get("SCDASH_LIVE", "")
    if not live:
        sys.path.insert(0, str(tools))
        import gamedata
        live = str(gamedata.LIVE) if gamedata.LIVE else ""
    p4k = pathlib.Path(live) / "Data.p4k" if live else None
    if not p4k or not p4k.is_file():
        return None, "the game's files are absent (set SCDASH_LIVE to the game's LIVE folder)"
    with tempfile.TemporaryDirectory() as tmp:
        out = pathlib.Path(tmp) / "actions.json"
        run = subprocess.run([sys.executable, str(tools / "gamedata.py"), "actions", "--p4k", str(p4k), "--out", str(out)],
                             capture_output=True, text=True, timeout=300)
        if not out.is_file():
            return None, "the builder wrote no file (exit %s): %s" % (run.returncode, run.stderr[-300:])
        doc = json.loads(out.read_text(encoding="utf-8"))
    if not isinstance(doc.get("lists"), dict):
        return None, "the builder's file has no `lists` (stage K1b's)"
    return doc, None


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TheRealBuildersFile(Rig, unittest.TestCase):
    def test_every_item_of_every_list_is_drawn(self):
        doc, why = real_list()
        if doc is None:
            self.skipTest(why)
        doc["_meta"]["build"]["version"] = R.LOG_BUILD          # the scenes' game: no "another build" notice
        scene = R.ActScene(doc).start()
        edge = None
        try:
            edge = T.Edge(T.find_edge())
            L = doc["lists"]
            n = lambda group, k: len((L[group].get(k) or {}).get("items") or [])
            want = {"kx:kb": [n("activities", a) for a in ("travel", "mining", "salvage", "combat", "cargo")],
                    "kx:ground": [n("contexts", "ground")], "kx:foot": [n("contexts", "foot")],
                    "kx:tools": [n("contexts", "tool." + f) for f in ("tractor", "mining", "salvage_repair", "other")]}
            with self.page(scene, edge) as p:
                for pid, counts in want.items():
                    self.go(p, pid)
                    got = p.js("Array.from(document.querySelectorAll('.rig .kx-page .kx-g')).map((g) => g.querySelectorAll('.ctl__item').length)")
                    self.assertEqual(got, counts, pid)
                    self.assertEqual(p.js(KX_TEXT), [], pid)
        finally:
            if edge:
                edge.close()
            scene.stop()


if __name__ == "__main__":
    unittest.main()
