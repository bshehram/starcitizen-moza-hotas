"""The keys beside the rig's controls and the keyboard-only list on the page (plan T781 §4.11, stage P1;
DECISIONS PG-29 to PG-31; requirements KY-V1 to KY-V15, KY-V22, KY-V27, KY-V28).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the
harness), on the band scene (run_a with a played stream, seated) whose views are fed models made in-process
(test_page_browser's `TRK_FEED`, `window.__trk.show`): the five activity views' models are read from real
scenes (Mining, Salvage and Travel picked in the band; Combat from built_bounty, Cargo from built_hauling),
then given the design's invented keys (`dashboard/data/design/keys/data.js`, T788: every key and name
invented, nothing the user's):

- the fifteen row states of the design, each drawn and read back from the DOM (KY-V1 to KY-V7), with the
  colors of every press taken only from the text and line tokens (KY-V3), and the block's "old" note (KY-V8);
- a keyed row with its key line hidden against the same row with it, and against the row with the keys
  unit dropped (KY-V7);
- the list: 1 item, 16 of 23, null and empty; three columns at 1,500 px and more, two under (KY-V9, KY-V22);
- crowded scenes on each of the five views in the four shapes at the design's regions (its
  `fit-table.txt`), Travel with "Your stops there" and "On arrival" and Salvage with "Sell": nothing outside
  the block given up that `keys` none keeps (KY-V11), the list surplus to the block with `extra` null
  (KY-V12), one unit (KY-V10, KY-V13), the levels read from the document (KY-V14) and a dropped keys unit
  only where the block at 12 px with its rows past the sixth dropped would not hold its keys (KY-V14);
  Combat in portrait with the terminal on, eleven rows with keys: keys drawn, 12 px, rows dropped (KY-V14);
- a strip with no key line keeps today's levels (KY-V15);
- the keys unit dropped by hand in a block drawn whole: the list box, every key line and the "old" note have
  no box, "keys hidden" has one: the stylesheet's own rule, which no fit reaches (KY-V10; review T803 F3);
- an action's inputs put in device order before they are cut to six, so a controller press tenth in the
  payload is drawn (and a 70th, past the 64 looked at, is not), and a list whose `total` is 1e300 says a
  plain capped "+9998 more" (KY-V2, KY-V9; review T803 F4);
- hostile shapes and a label with markup: the part is left out, the view drawn, nothing as markup (KY-V28);
  `page.controls` "hide": nothing of it in the document;
- no text of a new part under 12 px at the 12 px step, nothing clipped, no sideways scroll (KY-V27);
- `keys` "none" and absent against main's page (its app.js and style.css read from git at BASE and served
  to a second page through the Fetch domain): every box of the five views in the four shapes (KY-V8). A copy
  with no git (a frozen review copy) skips it with a reason that says KY-V8 was NOT checked; `KEYS_MAIN_GIT`
  naming a git directory that holds BASE (the main checkout's `.git`) lets it run there. Only this test
  reads the variable, as `git --git-dir`: never set GIT_DIR for the suite (review T803 F2).

A last test runs a real service (stage K4) on the band's log with the game's stream, its data folder given an
invented actions list (test_keys.a_list) where the service reads the keys: Mining is picked through the
service from a page of its own (TRK_FEED would answer the POST in the page), the stream seated once the page
has drawn, and every key line and list row the page draws is what the payload's `controls` says.

With `KEYS_CAPTURES` naming a folder, the crowded scenes and the states write their captures there under the
design's names (`e12_<view>_<shape>.png`, `e1-states_P-on.png`, `e1-states12_P-on.png`,
`e2-16of23_travel_P-off.png`, `e1-old_travel_P-off.png`); with `KEYS_MEASURED` naming a file, what each
measured (rows, step, keys).

Run: `python -m unittest discover -s dashboard/tests -p "test_page_keys.py"`."""
import base64
import copy
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_keys as TK
import test_page_browser as T
from scdash import actions as actionslib

HERE = Path(__file__).resolve().parent
BASE = "a647275"                      # main when stage P1 began
MAIN_GIT_ENV = "KEYS_MAIN_GIT"         # a git directory holding BASE, read by KeysNoneDrawAsMain alone (review T803 F2)
FRAMES = {"P-on": (1080, 1920, "on"), "P-off": (1080, 1920, "off"), "L-on": (1920, 1080, "on"), "L-off": (1920, 1080, "off")}
VIEWS = ("travel", "mining", "salvage", "combat", "cargo")
# the design's view regions (fit-table.txt, T788): height by view and shape
REGION = {"travel": {"P-on": 948, "P-off": 1428, "L-on": 783, "L-off": 783},
          "mining": {"P-on": 1103, "P-off": 1583, "L-on": 891, "L-off": 891},
          "salvage": {"P-on": 1122, "P-off": 1602, "L-on": 831, "L-off": 831},
          "combat": {"P-on": 893, "P-off": 1373, "L-on": 692, "L-off": 729},
          "cargo": {"P-on": 1071, "P-off": 1551, "L-on": 859, "L-off": 859}}


# ---------------------------------------------------------------------------------- the design's keys
def K(dev, parts, **o):
    d = {"dev": dev, "parts": parts, "tag": "", "changed": False, "shared": False}
    d.update(o)
    return d


def kb(p, **o):
    return K("kb", p, **o)


def mo(p, **o):
    return K("mouse", p, **o)


def pad(p, **o):
    return K("pad", p, **o)


def A(label, inputs):
    return {"label": label, "tag": "", "inputs": inputs}


def P(what, acts):
    return {"what": what, "actions": acts}


def I(where, what, parts):
    return {"where": where, "what": what, "status": None, "parts": parts}


def X(what, inputs):
    return {"what": what, "tag": "", "inputs": inputs}


EXTRA16 = [
    X("Enable / Disable decoupled mode", [kb(["C"], tag="tap")]),
    X("Lock Pitch / Yaw Movement (Toggle / Hold)", [kb(["Right Shift"], tag="hold")]),
    X("Toggle Laser Beam (High / low)", [kb(["Left Alt", "4"])]),
    X("Mining laser power (fine)", [kb(["Left Alt", "Mouse wheel"], axis=True)]),
    X("Cycle Mining Gadget", [kb(["Left Alt", "G"])]),
    X("Rotate the held object (hold, and move the mouse)", [kb(["R"], tag="hold")]),
    X("Look behind", [kb(["Left Alt", "Q"]), pad(["LB", "Right stick press"], tag="hold")]),
    X("Precision targeting", [mo(["Right mouse button"], tag="tap")]),
    X("Self destruct", [kb(["Backspace"], tag="hold 0.5 s")]),
    X("Emergency exit seat", [kb(["U"], tag="hold 1.5 s")]),
    X("Wipe helmet visor", [kb(["Left Alt", "X"])]),
    X("Inner thought menu", [kb(["F"], tag="hold")]),
    X("Open contracts manager", [kb(["F2"])]),
    X("Cruise control", [kb(["Left Alt", "C"])]),
    X("Ship status in the visor", [kb(["Left Alt", "I"])]),
    X("Increase cooler rate", [kb(["Left Alt", "Num +"])]),
]

STATES = [
    I("1 · Left wing 1", "Power to weapons", [P("Power to weapons", [A("Weapons - Increase (Tap)", [])])]),
    I("2 · NAV key", "Master mode", [P("Master mode", [A("Cycle Master Mode", [kb(["B"], tag="tap")])])]),
    I("3 · ALT key", "Request landing", [P("Request landing", [A("Request Landing", [kb(["Left Alt", "N"])])])]),
    I("4 · Lower hat press", "Precision targeting", [P("Precision targeting", [A("Precision Targeting", [
        kb(["Left Alt", "T"]), mo(["Right mouse button"], tag="tap"), pad(["LT"], tag="hold")])])]),
    I("5 · Keypad A2", "Confirm", [P("Confirm", [A("Confirm", [kb(["Enter"]), kb(["Num Enter"])])])]),
    I("6 · Keypad A3", "The longest press", [P("The longest press", [A("Long", [
        kb(["Left Alt", "Num Enter"]), pad(["LB", "Left stick left / right"], axis=True)])])]),
    I("7 · Keypad A4", "Self destruct", [P("Self destruct", [A("Self Destruct", [kb(["Backspace"], tag="hold 0.5 s")])])]),
    I("8 · COM hat press", "Decoupled mode", [P("Decoupled mode", [A("Enable / Disable decoupled mode", [
        kb(["Right Ctrl", "C"], changed=True, was=[["C"]])])])]),
    I("9 · COM hat up", "Cruise control", [P("Cruise control", [A("Cruise control", [
        {"dev": "kb", "cleared": True, "changed": True, "was": [["C"]]}])])]),
    I("10 · Keypad HDG", "mobiGlas · Map", [P("mobiGlas", [A("mobiGlas", [pad(["LB", "View"], tag="tap", shared=True)])]),
                                            P("Map", [A("Map", [pad(["LB", "View"], tag="hold", shared=True)])])]),
    I("11 · Mini-stick", "Look left / right · up / down", [
        P("Look left / right", [A("Look left / right", [mo(["Mouse left / right"], axis=True)])]),
        P("Look up / down", [A("Look up / down", [pad(["Left stick up / down"], axis=True)])])]),
    I("12 · Keypad A1", "A key with no word", [P("x", [A("x", [kb(["ZZKEY"])])])]),
    I("13 · Left wing 1 / 2 / 3", "weapons + · engines + · shields +", [P("weapons +", [A("w", [kb(["F5"])])]),
                                                                          P("engines +", [A("e", [])]),
                                                                          P("shields +", [A("s", [kb(["F7"])])])]),
    I("14 · Toggle A up", "Open up the ship", [P("Open up the ship", [A("Unlock All Doors", []), A("Open All Doors", []),
                                                                       A("Port Unlock All", [kb(["Right Alt", "K"])])])]),
    I("15 · Left hat up", "Decoy - Launch Burst (tap), Set and Launch Burst (hold)", [P("Decoy", [A("Decoy", [
        kb(["H"], tag="tap"), pad(["D-pad left"], tag="hold")])])]),
]

# invented presses given in turn to a real model's rows (a crowded scene)
TURN = [[kb(["Left Alt", "N"])], [kb(["B"], tag="tap"), pad(["LB", "View"], tag="hold")], [mo(["Mouse wheel up"])],
        [kb(["F2"])], [kb(["Right Alt", "K"]), pad(["D-pad up"])], [kb(["Left Alt", "J"], tag="hold")]]
STOPS_THERE = [{"kind": "dropoffs", "text": "2 drop-offs here: 20 SCU"}, {"kind": "pickups", "text": "1 pickup here: Data Probe"}]
FILL = [("Lower hat left", "Radar ping"), ("Lower hat right", "Scan"), ("Left hat up", "Decoy"), ("Left hat down", "Noise"),
        ("Keypad A4", "Light amplification"), ("Right wing 4", "Shields to max"), ("Toggle B up", "Headlights on"),
        ("Toggle B down", "Headlights off"), ("Mini-stick press", "Cycle camera view"), ("Throttle dial", "Zoom in · out"),
        ("Upper dial press", "Speed limiter on / off")]


def keyed(controls, keys="ok", extra=True, rows=None):
    """`controls` (a model's) with the design's keys: each row an action of its job with presses in turn."""
    c = copy.deepcopy(controls)
    items = c["items"]
    if rows:
        items = items + [{"where": w, "what": x, "status": None} for w, x in FILL][:max(0, rows - len(items))]
        items = items[:rows]
    c["items"] = [dict(x, parts=[P(x["what"], [A(x["what"], copy.deepcopy(TURN[i % len(TURN)]))])]) for i, x in enumerate(items)]
    c["keys"] = keys
    c["extra"] = {"title": "Keyboard and mouse only", "total": 23, "items": copy.deepcopy(EXTRA16)} if extra else None
    return c


# ---------------------------------------------------------------------------------- the page's probes
PRESS = r"""(p) => ({ dev: (p.querySelector(':scope > svg use') || {getAttribute: () => null}).getAttribute('href'),
  svg: (p.querySelector(':scope > svg') || {getAttribute: () => ''}).getAttribute('class'), cls: p.className,
  caps: Array.from(p.querySelectorAll(':scope > .kc')).map((c) => c.textContent),
  plus: p.querySelectorAll(':scope > .kp__plus').length,
  tag: (p.querySelector(':scope > .kp__tag') || {}).textContent || null,
  shared: !!p.querySelector(':scope > .kp__tag--shared'),
  was: Array.from(p.querySelectorAll(':scope > .kp__was > .kp__old')).map((o) => Array.from(o.querySelectorAll('.kc.kc--old')).map((c) => c.textContent)),
  words: Array.from(p.querySelectorAll(':scope > .kp__was')).map((w) => Array.from(w.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join('|')).join('') })"""
ROWS = r"""(() => { const press = %s;
  return Array.from(document.querySelectorAll('#view-host .ctl > .ctl__list > .ctl__item')).map((r) => ({
    kids: Array.from(r.children).map((k) => k.tagName + (k.className ? '.' + k.className : '')), cls: r.className,
    groups: Array.from(r.querySelectorAll(':scope > .kl > .kg')).map((g) => ({
      lbl: (g.querySelector(':scope > .kg__lbl') || {}).textContent || null,
      presses: Array.from(g.querySelectorAll(':scope > .kp')).map(press) })) })); })()""" % PRESS
LIST = r"""(() => { const press = %s, box = document.querySelector('#view-host .ctl > .ctl__extra');
  if (!box) return null;
  const gt = getComputedStyle(box.querySelector('.ctl__list')).gridTemplateColumns, rp = /^repeat\((\d+),/.exec(gt);
  const cols = rp ? +rp[1] : gt.split(' ').length;   // a list not laid out gives the rule's own repeat()
  return { sub: box.querySelector(':scope > .ctl__sub > span').textContent, more: box.querySelector('.ctl__more').textContent,
           moreShown: box.querySelector('.ctl__more').getClientRects().length > 0, cols: cols,
           width: [Math.round(document.getElementById('view').getBoundingClientRect().width), document.getElementById('view').clientWidth, getComputedStyle(box.querySelector('.ctl__list')).gridTemplateColumns, document.documentElement.dataset.terminal],
           rows: Array.from(box.querySelectorAll('.ctl__item')).map((r) => ({ what: r.querySelector('dt').textContent,
             cls: r.className, cut: r.dataset.cut, presses: Array.from(r.querySelectorAll('dd > .kl > .kg > .kp')).map(press) })) }; })()""" % PRESS
FIT = r"""
(() => {
  const host = document.getElementById('view-host'), v = document.getElementById('view');
  const shown = (n) => !!n && n.getClientRects().length > 0 && !n.closest('.is-cut');
  const ctl = host.querySelector(':scope > .blk.ctl');
  const out = { over: v.scrollHeight > v.clientHeight + 1, sideways: v.scrollWidth > v.clientWidth + 1, ctl: !!ctl && shown(ctl) };
  const o = {};
  for (const b of host.children) {
    if (b === ctl) continue;
    [b, ...b.querySelectorAll('*')].forEach((e, i) => {
      if (e.closest('svg')) return;
      if (!Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) return;
      o[(b.dataset.key || b.className) + '#' + i] = shown(e) ? getComputedStyle(e).fontSize : null;
    });
  }
  out.outside = o;
  out.outsideLevels = Array.from(host.querySelectorAll('[data-cut]')).filter((n) => !ctl || !ctl.contains(n)).map((n) => +n.dataset.cut);
  if (!ctl) return out;
  const rows = Array.from(ctl.querySelectorAll(':scope > .ctl__list > .ctl__item'));
  const xs = Array.from(ctl.querySelectorAll(':scope > .ctl__extra .ctl__item'));
  const kls = Array.from(ctl.querySelectorAll(':scope > .ctl__list > .ctl__item > .kl'));
  const unit = ctl.querySelector(':scope > .ctl__keysunit');
  Object.assign(out, { step: ctl.dataset.step || 'full', rows: [rows.filter(shown).length, rows.length],
    extra: [xs.filter(shown).length, xs.length], keys: !unit ? 'none' : unit.classList.contains('is-cut') ? 'dropped' : 'shown',
    klShown: kls.filter(shown).length, kl: kls.filter((k) => !k.parentNode.classList.contains('is-cut')).length, subShown: shown(ctl.querySelector('.ctl__sub')),
    nokeys: shown(ctl.querySelector('.ctl__nokeys')), old: shown(ctl.querySelector('.ctl__old')),
    more: shown(ctl.querySelector('.ctl__extra .ctl__more')) ? ctl.querySelector('.ctl__extra .ctl__more').textContent : '',
    list: { levels: Array.from(new Set(xs.map((n) => +n.dataset.cut))), rows: Array.from(new Set(rows.filter((n) => n.dataset.cut).map((n) => +n.dataset.cut))),
            shrink: +ctl.dataset.shrink, unit: unit ? +unit.dataset.cut : null } });
  return out;
})()
"""
# The block as the fit would leave it with its text at 12 px, its rows past the sixth and the list dropped
# and its keys drawn: does the view overflow? (the classes and the step are put back as they were)
KEEPS = r"""
(() => {
  const v = document.getElementById('view'), ctl = document.querySelector('#view-host > .blk.ctl');
  const unit = ctl.querySelector(':scope > .ctl__keysunit');
  const rows = Array.from(ctl.querySelectorAll(':scope > .ctl__list > .ctl__item[data-cut], .ctl__extra .ctl__item'));
  const was = { step: ctl.dataset.step, unit: unit.classList.contains('is-cut'), rows: rows.map((r) => r.classList.contains('is-cut')) };
  ctl.dataset.step = '12'; unit.classList.remove('is-cut'); rows.forEach((r) => r.classList.add('is-cut'));
  const over = v.scrollHeight > v.clientHeight + 1;
  if (was.step) ctl.dataset.step = was.step; else delete ctl.dataset.step;
  unit.classList.toggle('is-cut', was.unit); rows.forEach((r, i) => r.classList.toggle('is-cut', was.rows[i]));
  return over;
})()
"""
# KY-V10 (review T803 F3): what has a box of the list, the key lines, the "old" note and "keys hidden", with the
# keys unit drawn and then dropped by hand (its class put back as it was); `was` whether the fit had dropped it
UNIT_CUT = r"""
(() => {
  const ctl = document.querySelector('#view-host > .blk.ctl'), unit = ctl.querySelector(':scope > .ctl__keysunit');
  const n = (sel) => Array.from(ctl.querySelectorAll(sel)).filter((e) => e.getClientRects().length > 0).length;
  const read = () => ({ extra: n(':scope > .ctl__extra'), rows: n(':scope > .ctl__extra .ctl__item'),
                        kl: n(':scope > .ctl__list > .ctl__item > .kl'), old: n('.ctl__old'), nokeys: n('.ctl__nokeys') });
  const was = unit.classList.contains('is-cut');
  unit.classList.remove('is-cut');
  const drawn = read();
  unit.classList.add('is-cut');
  const cut = read();
  unit.classList.toggle('is-cut', was);
  return { was: was, drawn: drawn, cut: cut };
})()
"""
# the colors of every press, and the text and line tokens' own colors (KY-V3: no other color)
COLORS = r"""
(() => {
  const probe = document.createElement('span'); document.body.appendChild(probe);
  const tok = ['--c-text', '--c-text-2', '--c-text-3', '--c-line-2'].map((t) => { probe.style.color = 'var(' + t + ')'; return getComputedStyle(probe).color; });
  probe.remove();
  const used = new Set();
  for (const e of document.querySelectorAll('#view-host .kp, #view-host .kp *')) {
    if (e.closest('svg') && e.tagName !== 'svg') continue;
    const s = getComputedStyle(e);
    used.add(s.color);
    if (s.backgroundColor !== 'rgba(0, 0, 0, 0)') used.add(s.backgroundColor);
    for (const side of ['Top', 'Right', 'Bottom', 'Left']) if (parseFloat(s['border' + side + 'Width']) > 0) used.add(s['border' + side + 'Color']);
  }
  return { tokens: tok, used: Array.from(used) };
})()
"""
# KY-V27: the new parts' text sizes, anything of them outside its block or clipped, the view's sideways scroll
SMALL = r"""
(() => {
  const v = document.getElementById('view'), ctl = document.querySelector('#view-host > .blk.ctl');
  const box = ctl.getBoundingClientRect(), out = { sizes: [], outside: [], clipped: [], sideways: v.scrollWidth > v.clientWidth + 1 };
  const parts = ctl.querySelectorAll('.kl, .kl *, .ctl__extra, .ctl__extra *, .ctl__old, .ctl__nokeys');
  for (const e of parts) {
    if (e.closest('svg') || !e.getClientRects().length) continue;
    const own = Array.from(e.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    if (own) out.sizes.push(parseFloat(getComputedStyle(e).fontSize));
    const r = e.getBoundingClientRect();
    if (r.left < box.left - 0.5 || r.right > box.right + 0.5 || r.bottom > box.bottom + 0.5) out.outside.push(e.className + ' ' + e.textContent.slice(0, 30));
    if (own && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow !== 'visible') out.clipped.push(e.className);
  }
  return out;
})()
"""
DRAWING = r"""
(() => {
  const out = [];
  for (const el of document.querySelectorAll("#view-host *")) {
    if (el.closest("svg") && el.tagName !== "svg") continue;
    const b = el.getBoundingClientRect();
    const attrs = Array.from(el.attributes).map((a) => a.name + "=" + a.value).sort().join(" ");
    // a running clock's figures (a count-up, a countdown) differ between the two pages' moments: masked
    const own = Array.from(el.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join("").replace(/\d+:\d\d(:\d\d)?/g, "#");
    out.push([el.tagName, attrs.replace(/\d+:\d\d(:\d\d)?/g, "#"), own, Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height),
              getComputedStyle(el).fontSize].join("|"));
  }
  return out;
})()
"""
HIDE = r"""(() => { const g = window.__trk, e = g.edit;
  g.edit = (p) => { p = e(p); p.service = Object.assign({}, p.service, { page: Object.assign({}, (p.service || {}).page, { controls: 'hide' }) }); return p; };
  g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) }); })()"""


def git_blob(path):
    """`path` at BASE: from the git directory KEYS_MAIN_GIT names (`git --git-dir`, never GIT_DIR in the
    environment), else from the repo this file is in. None when neither has it."""
    gd = os.environ.get(MAIN_GIT_ENV)
    cmd = ["git"] + (["--git-dir", gd] if gd else []) + ["show", "%s:%s" % (BASE, path)]
    try:
        r = subprocess.run(cmd, cwd=str(HERE), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def main_page():
    """Main's app.js and style.css at BASE, or a skip that says plainly what was not checked."""
    js, css = git_blob("dashboard/web/app.js"), git_blob("dashboard/web/style.css")
    if not js or not css:
        raise unittest.SkipTest("KY-V8 was NOT checked: commit %s is not at hand (a copy with no .git), so main's page "
                                "cannot be read; set %s to a git directory that holds it (the main checkout's .git)"
                                % (BASE, MAIN_GIT_ENV))
    return js, css


def region(page, frame, want):
    """The window of `frame` as tall as gives a view region `want` px high; the region."""
    w, h, term = FRAMES[frame]
    page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
    got = None
    for _ in range(8):
        page.size(w, h)
        time.sleep(0.3)
        got = page.js("(() => { const r = document.getElementById('view').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })()")
        if got[1] == want:
            return got
        h += want - got[1]
    return got


def band_page(cls, edge, before):
    """The band scene (run_a with a played stream), seated; its page."""
    if getattr(cls, "band", None) is None:
        cls.band = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=T.RUN_A_PLAN, stream=True, terminal=True,
                           settings=dict(T.CONTROLS_SHOWN, keepalive_seconds=2))
        cls.addClassCleanup(cls.band.stop)
        cls.band.start()
    page = edge.new_page(cls.band.url, before=before)
    cls.addClassCleanup(page.close)
    if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
        raise AssertionError("the page drew nothing")
    cls.band.stream.seat(speed=611.0, fuel=0.9964, gear="RETRACTED", power=T._power_all())
    if not page.wait("(() => { const n = document.querySelector('#band .rd__n'); return !!n && n.textContent === '611'; })()", 20):
        raise AssertionError("not seated")
    return page


def base_models(cls, page):
    """The five views' models from real scenes: Mining, Salvage and Travel picked in the band, Combat and
    Cargo from their own logs (each scene stopped once read)."""
    models = {}
    # a page of its own picks the views (TRK_FEED answers a page's POST /api/view itself)
    pick = cls.edge.new_page(cls.band.url, before=(T.GUARD, T.EDIT, "window.__edit = (p) => { window.__seen = p; return p; };"))
    try:
        if not pick.wait("!!window.__seen", 20):
            raise AssertionError("the picking page drew nothing")
        for name in ("mining", "salvage", "travel"):
            a = pick.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
            assert a.get("ok"), a
            if not pick.wait("(() => { const b = window.__seen.board; return b.view.name === %s && !!b.model && !!b.model.controls; })()"
                             % json.dumps(name), 20):
                raise AssertionError("no %s model with controls" % name)
            models[name] = pick.js("window.__seen.board.model")
        pick.js("window.scdash.post('/api/view/live', {})")
    finally:
        pick.close()
    for name, sample, until in (("combat", "built_bounty.log", "2026-11-28T03:10:00.000Z"), ("cargo", "built_hauling.log", "2026-11-28T02:20:00.000Z")):
        sc = T.Scene(sample, until=until, terminal=True, settings=dict(T.CONTROLS_SHOWN))
        sc.start()
        try:
            p = cls.edge.new_page(sc.url, before=(T.GUARD, T.TRK_FEED))
            try:
                if not p.wait("(() => { const l = window.__trk.last; if (!l) return false; const b = JSON.parse(l).board;"
                              " return b.view.name === %s && !!b.model && !!b.model.controls; })()" % json.dumps(name), 20):
                    raise AssertionError("no %s model with controls" % name)
                models[name] = p.js("JSON.parse(window.__trk.last).board.model")
            finally:
                p.close()
        finally:
            sc.stop()
    # the view's own blocks that sit nearest the block's levels (Travel's two, Salvage's "Sell")
    models["travel"].update(stops_there=copy.deepcopy(STOPS_THERE), arrive_from="place",
                            arrive=["Titanium: 10% of rocks here", "Refinery: Laranite +3%, Titanium -2% (Oct 24)"], arrive_parts=None)
    models["salvage"]["sell"] = {"title": "Sell", "asof": "Dec 14", "lines": ["RMC: 12,100 aUEC at Example Station",
                                                                              "Construction Materials: 2,980 aUEC at Example City"]}
    return models


def with_controls(model, controls):
    m = copy.deepcopy(model)
    m["controls"] = controls
    return m


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class KeysInTheBrowser(unittest.TestCase):
    """The key press, the strip's key lines, the list and the fit (stage P1) on fed models."""

    measured = {}

    @classmethod
    def setUpClass(cls):
        cls.band = None
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = band_page(cls, cls.edge, (T.GUARD, T.TRK_FEED))
        cls.models = base_models(cls, cls.page)
        cls.addClassCleanup(cls.write_measured)
        cls.page.call("Page.bringToFront")

    @classmethod
    def write_measured(cls):
        if os.environ.get("KEYS_MEASURED") and cls.measured:
            Path(os.environ["KEYS_MEASURED"]).write_text(json.dumps(cls.measured, indent=1, sort_keys=True), encoding="utf-8")

    def show(self, view, model):
        self.page.js("window.__trk.errs = []")
        self.page.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(model)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        time.sleep(0.35)

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def capture(self, name):
        if os.environ.get("KEYS_CAPTURES"):
            d = Path(os.environ["KEYS_CAPTURES"])
            d.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(d / name)

    def states(self, keys="ok", frame="P-off", tall=3000):
        region(self.page, frame, tall)
        c = {"mode": "combat", "title": "Every row state", "keys": keys, "items": copy.deepcopy(STATES), "extra": None}
        self.show("travel", with_controls(self.models["travel"], c))

    # --- KY-V1 to KY-V6: the fifteen row states, read back
    def test_the_fifteen_row_states(self):
        self.states()
        self.no_errors()
        rows = self.page.js(ROWS)
        self.assertEqual(len(rows), 15)
        kb_, mo_, pad_ = "#i-kb", "#i-mouse", "#i-pad"

        def one(r):
            self.assertEqual(len(r["groups"]), 1, r)
            return r["groups"][0]

        # 1: no input: today's row (dt, dd, nothing else, no new class) (KY-V5)
        self.assertEqual((rows[0]["kids"], rows[0]["cls"]), (["DT", "DD"], "ctl__item"))
        for r in rows[1:]:
            self.assertEqual(r["kids"][:2] + r["kids"][2:].count("SPAN.kl") * ["kl"], ["DT", "DD", "kl"], r)   # one key line, after the job (KY-V6)
            self.assertEqual(len(r["kids"]), 3, r)
        g = one(rows[1])
        self.assertIsNone(g["lbl"])
        p = g["presses"][0]
        self.assertEqual((p["dev"], p["svg"], p["cls"], p["caps"], p["plus"], p["tag"], p["shared"], p["was"]),
                         (kb_, "i kp__dev", "kp", ["B"], 0, "tap", False, []))
        p = one(rows[2])["presses"][0]
        self.assertEqual((p["caps"], p["plus"], p["tag"]), (["Left Alt", "N"], 1, None))
        ps = one(rows[3])["presses"]                                        # KY-V2: controller, keyboard, mouse
        self.assertEqual([(x["dev"], x["tag"]) for x in ps], [(pad_, "hold"), (kb_, None), (mo_, "tap")])
        self.assertEqual([x["caps"] for x in one(rows[4])["presses"]], [["Enter"], ["Num Enter"]])   # in the payload's order
        ps = one(rows[5])["presses"]
        self.assertEqual([(x["dev"], x["caps"], x["tag"]) for x in ps], [(pad_, ["LB", "Left stick left / right"], None),
                                                                         (kb_, ["Left Alt", "Num Enter"], None)])
        self.assertEqual(one(rows[6])["presses"][0]["tag"], "hold 0.5 s")
        p = one(rows[7])["presses"][0]                                      # KY-V3: changed
        self.assertEqual((p["cls"], p["caps"], p["was"], p["words"]), ("kp kp--yours", ["Right Ctrl", "C"], [["C"]], "was"))
        p = one(rows[8])["presses"][0]                                      # KY-V3: cleared
        self.assertEqual((p["dev"], p["cls"], p["caps"], p["was"], p["words"], p["tag"]), (kb_, "kp kp--cleared", [], [["C"]], "removed", None))
        gs = rows[9]["groups"]                                              # KY-V4 and the part's label (KY-V6)
        self.assertEqual([(x["lbl"], x["presses"][0]["tag"], x["presses"][0]["shared"]) for x in gs],
                         [("mobiGlas", "tap", True), ("Map", "hold", True)])
        gs = rows[10]["groups"]                                             # an axis: no mark
        self.assertEqual([(x["lbl"], [p["dev"] for p in x["presses"]], x["presses"][0]["tag"]) for x in gs],
                         [("Look left / right", [mo_], None), ("Look up / down", [pad_], None)])
        self.assertEqual(one(rows[11])["presses"][0]["caps"], ["ZZKEY"])  # a word the tables lack: as given
        self.assertEqual([(x["lbl"], x["presses"][0]["caps"]) for x in rows[12]["groups"]], [("weapons +", ["F5"]), ("shields +", ["F7"])])
        g = one(rows[13])                                                   # the action's label: its part has three
        self.assertEqual((g["lbl"], g["presses"][0]["caps"]), ("Port Unlock All", ["Right Alt", "K"]))
        g = one(rows[14])
        self.assertEqual((g["lbl"], [(x["dev"], x["tag"]) for x in g["presses"]]), (None, [(pad_, "hold"), (kb_, "tap")]))
        c = self.page.js(COLORS)                                            # KY-V3: no color but the text and line tokens'
        self.assertEqual(set(c["used"]) - set(c["tokens"]), set(), c)
        self.capture("e1-states_P-off.png")

    # --- KY-V8: "old", and the block's head
    def test_old_adds_one_note_to_ok(self):
        self.states("ok")
        ok = self.page.js("Array.from(document.querySelectorAll('#view-host .ctl *')).map((n) => n.tagName + '.' + n.getAttribute('class'))")
        self.states("old")
        old = self.page.js("Array.from(document.querySelectorAll('#view-host .ctl *')).map((n) => n.tagName + '.' + n.getAttribute('class'))")
        extra = list(old)
        extra.remove("SPAN.ctl__old")
        self.assertEqual(extra, ok)
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#view-host .ctl__old')).map((n) => n.textContent)"),
                         ["keys may be out of date"])
        region(self.page, "P-off", REGION["travel"]["P-off"])
        self.show("travel", with_controls(self.models["travel"], keyed(self.models["travel"]["controls"], "old")))
        f = self.page.js(FIT)
        self.assertEqual(f["old"], f["keys"] == "shown", f)                 # the note goes with the keys
        self.capture("e1-old_travel_P-off.png")

    # --- KY-V7: the line only adds height under the place and the job
    def test_a_key_line_moves_nothing_of_its_row(self):
        for frame in ("P-on", "L-off"):
            self.states(frame=frame)
            boxes = r"""Array.from(document.querySelectorAll('#view-host .ctl > .ctl__list > .ctl__item')).map((r) =>
              Array.from(r.querySelectorAll(':scope > dt, :scope > dd')).map((n) => { const b = n.getBoundingClientRect(), o = r.getBoundingClientRect();
                return [Math.round(b.x - o.x), Math.round(b.y - o.y), Math.round(b.width), Math.round(b.height)].join(','); }).join(' '))"""
            shown = self.page.js(boxes)
            inside = self.page.js(r"""Array.from(document.querySelectorAll('#view-host .ctl__item > .kl')).every((k) => {
              const r = k.getBoundingClientRect(), p = k.parentNode.getBoundingClientRect();
              return r.left >= p.left - 0.5 && r.right <= p.right + 0.5 && r.top >= p.top && k.scrollWidth <= k.clientWidth + 1; })""")
            self.assertTrue(inside, frame)
            if frame == "P-on":
                tops = self.page.js("Array.from(document.querySelectorAll('#view-host .ctl__item > .kl')).map((k) => k.getBoundingClientRect().height)")
                self.assertTrue(any(h > 40 for h in tops), "row 6's line wraps onto a second line (%s): %s" % (frame, tops))
            self.page.js("document.querySelectorAll('#view-host .ctl__item > .kl').forEach((k) => { k.style.display = 'none'; })")
            hidden = self.page.js(boxes)
            self.page.js("document.querySelectorAll('#view-host .ctl__item > .kl').forEach((k) => { k.style.display = ''; });"
                         "document.querySelector('#view-host .ctl > .ctl__keysunit').classList.add('is-cut')")
            dropped = self.page.js(boxes)
            self.page.js("document.querySelector('#view-host .ctl > .ctl__keysunit').classList.remove('is-cut')")
            self.assertEqual(shown, hidden, frame)
            self.assertEqual(shown, dropped, frame)

    # --- KY-V9, KY-V22: the list
    def test_the_list(self):
        tv = self.models["travel"]
        region(self.page, "P-off", 3000)
        c = keyed(tv["controls"], extra=False)
        self.show("travel", with_controls(tv, c))
        tall_none = self.page.js("document.querySelector('#view-host .ctl').getBoundingClientRect().height")
        self.assertIsNone(self.page.js(LIST))
        for empty in ({"title": "Keyboard and mouse only", "total": 0, "items": []}, {"title": "Keyboard and mouse only", "total": 5, "items": []}):
            self.show("travel", with_controls(tv, dict(c, extra=empty)))
            self.assertIsNone(self.page.js(LIST))
            self.assertEqual(self.page.js("document.querySelector('#view-host .ctl').getBoundingClientRect().height"), tall_none)
        self.show("travel", with_controls(tv, dict(c, extra={"title": "Keyboard and mouse only", "total": 1, "items": [copy.deepcopy(EXTRA16[0])]})))
        li = self.page.js(LIST)
        self.assertEqual((li["sub"], li["moreShown"], len(li["rows"])), ("Keyboard and mouse only", False, 1))
        self.assertEqual((li["rows"][0]["what"], li["rows"][0]["cls"], li["rows"][0]["cut"]), ("Enable / Disable decoupled mode", "ctl__item ctl__item--x", "8.5"))
        self.assertEqual(li["rows"][0]["presses"][0]["caps"], ["C"])
        self.capture("e2-one_travel_P-off.png")
        self.show("travel", with_controls(tv, keyed(tv["controls"])))
        li = self.page.js(LIST)
        self.assertEqual((len(li["rows"]), li["more"], li["moreShown"]), (16, "+7 more in the rig reference", True))
        self.assertEqual([r["what"] for r in li["rows"]], [x["what"] for x in EXTRA16])
        self.assertEqual(li["rows"][6]["presses"][0]["dev"], "#i-pad")      # the controller first
        self.assertEqual(self.page.js("document.querySelector('#view-host .ctl__title .ctl__more').hidden"), True, "the head counts the strip alone")
        self.assertEqual(li["cols"], 2)
        self.capture("e2-16of23_travel_P-off.png")
        # the fit's cuts are counted: rows dropped add to N
        region(self.page, "P-off", REGION["travel"]["P-off"])
        f = self.page.js(FIT)
        self.assertEqual(f["more"], ("+%d more in the rig reference" % (7 + f["extra"][1] - f["extra"][0])) if f["extra"][0] else "", f)
        # KY-V22: three columns in a region 1,500 px wide or more, two under
        for frame, want in (("L-off", 3), ("L-on", 2), ("P-on", 2)):
            region(self.page, frame, 3000 if frame[0] == "P" else 1000)
            self.show("travel", with_controls(tv, keyed(tv["controls"])))
            li = self.page.js(LIST)
            self.assertEqual(li["cols"], want, (frame, li["width"]))

    # --- KY-V11 to KY-V14: the crowded scenes
    def test_the_crowded_views(self):
        for view in VIEWS:
            base = self.models[view]
            rows = 11 if view == "combat" else None
            ctl = base["controls"]
            none = with_controls(base, dict(keyed(ctl, "none", rows=rows), parts=None))
            ok = with_controls(base, keyed(ctl, rows=rows))
            bare = with_controls(base, keyed(ctl, extra=False, rows=rows))
            for frame in FRAMES:
                with self.subTest(view=view, frame=frame):
                    region(self.page, frame, REGION[view][frame])
                    self.show(view, none)
                    a = self.page.js(FIT)
                    self.show(view, bare)
                    c = self.page.js(FIT)
                    self.show(view, ok)
                    b = self.page.js(FIT)
                    self.no_errors()
                    what = "%s %s: none %s / ok %s" % (view, frame, {k: a.get(k) for k in ("step", "rows")},
                                                      {k: b.get(k) for k in ("step", "rows", "keys", "extra")})
                    self.assertFalse(b["sideways"], what)
                    # KY-V11: nothing outside the block that `keys` none draws is given up, nor drawn smaller
                    lost = {k: (v, b["outside"].get(k)) for k, v in a["outside"].items() if v is not None and b["outside"].get(k) != v}
                    self.assertEqual(lost, {}, what)
                    lost = {k: (v, c["outside"].get(k)) for k, v in a["outside"].items() if v is not None and c["outside"].get(k) != v}
                    self.assertEqual(lost, {}, what)
                    # KY-V12: the list is surplus
                    self.assertEqual((b["step"], b["rows"][0], b["keys"], b["outside"]), (c["step"], c["rows"][0], c["keys"], c["outside"]), what)
                    # KY-V10, KY-V13: one unit, no sub-head over no row, no list under dropped keys
                    self.assertIn(b["keys"], ("shown", "dropped"), what)
                    if b["keys"] == "dropped":
                        self.assertEqual((b["klShown"], b["extra"][0], b["subShown"], b["nokeys"]), (0, 0, False, True), what)
                    else:
                        self.assertEqual((b["klShown"], b["nokeys"]), (b["kl"], False), what)
                    self.assertEqual(b["subShown"], b["extra"][0] > 0, what)
                    # KY-V14: the levels, highest first, and the keys go last of the block's parts
                    lv = b["list"]
                    self.assertEqual(lv["levels"], [8.5], what)
                    self.assertEqual(lv["shrink"], 8, what)
                    self.assertEqual(lv["rows"], [2.45] if view == "mining" else [7.95] if b["rows"][1] > 6 else [], what)
                    self.assertEqual(lv["unit"], 7.9, what)
                    self.assertGreater(7.9, max(b["outsideLevels"] or [0]), what)
                    if b["keys"] == "dropped" and view != "mining":
                        self.assertTrue(self.page.js(KEEPS), "%s: the block at 12 px with its rows dropped would have held its keys" % what)
                    self.measured["e12_%s_%s" % (view, frame)] = {"region": REGION[view][frame], "step": b["step"], "rows": b["rows"],
                                                                 "extra": b["extra"], "keys": b["keys"], "none": [a["step"], a["rows"]]}
                    self.capture("e12_%s_%s.png" % (view, frame))

    def test_combat_in_portrait_keeps_its_keys_at_12_px(self):
        """The design's e12_combat_P-on: eleven rows with keys, the terminal on: keys, 12 px, rows dropped."""
        base = self.models["combat"]
        m = with_controls(base, keyed(base["controls"], rows=11))
        region(self.page, "P-on", REGION["combat"]["P-on"])
        self.show("combat", m)
        f = self.page.js(FIT)
        self.assertEqual((f["keys"], f["step"], f["rows"][1]), ("shown", "12", 11), f)
        # the region walked down until a row gives way (the real model is less crowded than the design's
        # snapshot): the first height that drops a row still draws the keys, at 12 px
        for k in range(1, 40):
            region(self.page, "P-on", REGION["combat"]["P-on"] - 10 * k)
            f = self.page.js(FIT)
            if f["rows"][0] < 11:
                break
        self.assertEqual((f["keys"], f["step"]), ("shown", "12"), f)
        self.assertLess(f["rows"][0], 11, f)
        self.assertGreaterEqual(f["rows"][0], 6, f)
        self.assertEqual(f["extra"][0], 0, f)

    # --- KY-V15: no key line, today's levels
    def test_a_strip_with_no_key_line_keeps_today_s_levels(self):
        for view, at in (("travel", 7), ("mining", 2.45)):
            base = self.models[view]
            c = keyed(base["controls"], rows=8)
            for x in c["items"]:
                x["parts"] = [P(x["what"], [A(x["what"], [])])]
            region(self.page, "P-off", 3000)
            self.show(view, with_controls(base, dict(c, extra=None)))
            f = self.page.js(FIT)
            self.assertEqual((f["keys"], f["kl"], f["list"]["rows"], f["list"]["unit"]), ("none", 0, [at], None), view)
            self.assertEqual(self.page.js("document.querySelectorAll('#view-host .ctl .ctl__nokeys, #view-host .ctl .ctl__old').length"), 0)

    # --- KY-V28: hostile shapes, markup, "hide"
    def test_hostile_shapes_are_left_out(self):
        bad = [
            I("a", "parts a string", "zz"),
            I("b", "inputs an object", [P("b", [A("b", {"dev": "kb", "parts": ["B"]})])]),
            I("c", "dev zz", [P("c", [A("c", [K("zz", ["C"]), kb(["C"])])])]),
            I("d", "forty words", [P("d", [A("d", [kb(["W%d" % i for i in range(40)])])])]),
            I("e", "was a number", [P("e", [A("e", [kb(["E"], changed=True, was=7), {"dev": "kb", "cleared": True, "was": 7}])])]),
            I("f", "a label with markup", [P("<b>f</b>", [A("<b>one</b>", [kb(["<i>F</i>"])]), A("<b>two</b>", [kb(["G"])])])]),
            I("g", "shared with no tag", [P("g", [A("g", [pad(["A"], shared=True)])])]),
            I("h", "parts with a number", [P("h", [A("h", [kb(["H", 4]), kb([]), mo(["Mouse"])])])]),
            I("i", "a null part", [None, P("i", None), P("i", [None, A("i", [None, kb(["I"])])])]),
        ]
        tv = self.models["travel"]
        region(self.page, "P-off", 3000)
        for extra in (None, {"title": "Keyboard and mouse only", "total": -1, "items": copy.deepcopy(EXTRA16)},
                      {"title": None, "total": 3, "items": copy.deepcopy(EXTRA16)}, {"title": "T", "total": 3, "items": "zz"},
                      {"title": "T", "total": 3, "items": [None, X("<b>x</b>", "zz"), X("ok", [kb(["O"])])]}):
            self.show("travel", with_controls(tv, {"mode": "combat", "title": "Hostile", "keys": "ok", "items": copy.deepcopy(bad), "extra": extra}))
            self.no_errors()
            rows = self.page.js(ROWS)
            self.assertEqual(len(rows), len(bad))
            self.assertEqual([r["groups"] for r in rows[:2]], [[], []])
            self.assertEqual([p["caps"] for p in rows[2]["groups"][0]["presses"]], [["C"]])
            self.assertEqual(rows[3]["groups"][0]["presses"][0]["caps"], ["W0", "W1", "W2", "W3"])
            p = rows[4]["groups"][0]["presses"]
            self.assertEqual((len(p), p[0]["cls"], p[0]["was"], p[0]["words"]), (1, "kp kp--yours", [], ""))
            self.assertEqual([(g["lbl"], g["presses"][0]["caps"]) for g in rows[5]["groups"]], [("<b>one</b>", ["<i>F</i>"]), ("<b>two</b>", ["G"])])
            self.assertEqual((rows[6]["groups"][0]["presses"][0]["tag"], rows[6]["groups"][0]["presses"][0]["shared"]), (None, False))
            self.assertEqual([p["dev"] for p in rows[7]["groups"][0]["presses"]], ["#i-mouse"])
            self.assertEqual(rows[8]["groups"][0]["presses"][0]["caps"], ["I"])
            li = self.page.js(LIST)
            if extra and extra["title"] == "T" and isinstance(extra["items"], list):
                self.assertEqual([(r["what"], r["presses"][0]["caps"]) for r in li["rows"]], [("ok", ["O"])])
            else:
                self.assertIsNone(li, extra)
        self.page.js(HIDE)
        time.sleep(0.4)
        self.assertEqual(self.page.js("document.querySelectorAll('#view-host .ctl, .kl, .kp, .ctl__extra, .ctl__keysunit').length"), 0)
        self.page.js("window.__trk.show('travel', %s, null)" % json.dumps(tv))      # the setting as the service sends it again
        time.sleep(0.4)

    # --- KY-V10: the list goes with the keys unit, by the stylesheet alone (review T803 F3: the fit never shows
    # it, as it re-adds the list's rows at no cost once the unit is dropped; this drops the unit by hand)
    def test_the_list_goes_with_the_keys_unit(self):
        tv = self.models["travel"]
        region(self.page, "P-off", 3000)
        self.show("travel", with_controls(tv, keyed(tv["controls"], "old")))
        self.no_errors()
        r = self.page.js(UNIT_CUT)
        self.assertEqual(r["was"], False, "the block is drawn whole in a 3,000 px region")
        self.assertEqual((r["drawn"]["extra"], r["drawn"]["rows"], r["drawn"]["old"], r["drawn"]["nokeys"]), (1, 16, 1, 0), r)
        self.assertGreater(r["drawn"]["kl"], 0, r)
        self.assertEqual(r["cut"], {"extra": 0, "rows": 0, "kl": 0, "old": 0, "nokeys": 1}, r)

    # --- KY-V2, KY-V9: ordered, then cut; a plain capped "+N more" (review T803 F4)
    def test_the_controller_s_press_comes_before_the_cut(self):
        tv = self.models["travel"]
        region(self.page, "P-off", 3000)
        ten = [kb(["K%d" % i]) for i in range(9)] + [pad(["RB"])]
        far = [kb(["F%d" % i]) for i in range(69)] + [pad(["LB"])]          # the pad 70th: past the 64 looked at
        c = {"mode": "combat", "title": "Many inputs", "keys": "ok",
             "items": [I("Trigger", "Ten inputs", [P("Ten inputs", [A("Ten inputs", copy.deepcopy(ten))])]),
                       I("Rocker", "Seventy inputs", [P("Seventy inputs", [A("Seventy inputs", copy.deepcopy(far))])])],
             "extra": {"title": "Keyboard and mouse only", "total": 1e300, "items": [X("Ten inputs", copy.deepcopy(ten))]}}
        self.show("travel", with_controls(tv, c))
        self.no_errors()
        want = [("#i-pad", ["RB"])] + [("#i-kb", ["K%d" % i]) for i in range(5)]
        rows = self.page.js(ROWS)
        self.assertEqual([(p["dev"], p["caps"]) for p in rows[0]["groups"][0]["presses"]], want)
        self.assertEqual([(p["dev"], p["caps"]) for p in rows[1]["groups"][0]["presses"]], [("#i-kb", ["F%d" % i]) for i in range(6)])
        li = self.page.js(LIST)
        self.assertEqual([(p["dev"], p["caps"]) for p in li["rows"][0]["presses"]], want)
        self.assertEqual((li["more"], li["moreShown"]), ("+9998 more in the rig reference", True))

    # --- KY-V27
    def test_nothing_under_12_px_nothing_clipped(self):
        for frame in FRAMES:
            self.states(frame=frame)
            c = dict(self.page.js("JSON.parse(JSON.stringify(window.__trk.edit({board: {}}).board.model.controls))"),
                     extra={"title": "Keyboard and mouse only", "total": 23, "items": copy.deepcopy(EXTRA16)})
            self.show("travel", with_controls(self.models["travel"], c))
            self.page.js("document.querySelector('#view-host .ctl').dataset.step = '12'")
            time.sleep(0.2)
            s = self.page.js(SMALL)
            self.assertTrue(s["sizes"], frame)
            self.assertGreaterEqual(min(s["sizes"]), 12, (frame, s))
            self.assertEqual((s["outside"], s["clipped"], s["sideways"]), ([], [], False), frame)
            if frame == "P-on":
                self.capture("e1-states12_P-on.png")
            self.page.js("delete document.querySelector('#view-host .ctl').dataset.step")
        self.states(frame="P-on", tall=REGION["travel"]["P-on"] + 900)
        self.capture("e1-states_P-on.png")


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class KeysNoneDrawAsMain(unittest.TestCase):
    """KY-V8: with `keys` "none", and with no `keys` at all (a service from before stage K4), the five views
    in the four shapes draw every box as main's page (its app.js and style.css at BASE) draws them."""

    @classmethod
    def setUpClass(cls):
        cls.old_js, cls.old_css = main_page()
        cls.band = None
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.new = band_page(cls, cls.edge, (T.GUARD, T.TRK_FEED))
        cls.models = base_models(cls, cls.new)
        cls.old = cls.edge.new_page("about:blank", before=(T.GUARD, T.TRK_FEED))
        cls.addClassCleanup(cls.old.close)
        cls.old.wait("document.readyState === 'complete'", 10)
        cls.old.call("Fetch.enable", {"patterns": [{"urlPattern": "*/app.js*"}, {"urlPattern": "*/style.css*"}]})
        cls.old.call("Page.navigate", {"url": cls.band.url})
        served, end = set(), time.monotonic() + 20
        while len(served) < 2 and time.monotonic() < end:
            cls.old.pump(0.1)
            for ev in cls.old.take_events("Fetch.requestPaused"):
                u = ev["params"]["request"]["url"]
                body, kind = (cls.old_js, "text/javascript") if "/app.js" in u else (cls.old_css, "text/css")
                cls.old.call("Fetch.fulfillRequest", {"requestId": ev["params"]["requestId"], "responseCode": 200,
                                                      "body": base64.b64encode(body).decode(),
                                                      "responseHeaders": [{"name": "Content-Type", "value": kind + "; charset=utf-8"}]})
                served.add("js" if "/app.js" in u else "css")
        cls.old.call("Fetch.disable")
        if served != {"js", "css"}:
            raise AssertionError("main's files were not served: %s" % sorted(served))
        if not cls.old.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("main's page drew nothing")

    def drawing(self, p, view, frame, model):
        p.call("Page.bringToFront")             # a page behind the other one is not painted
        region(p, frame, REGION[view][frame])
        p.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(model)))
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10))
        time.sleep(0.4)
        return p.js(DRAWING)

    def test_keys_none_and_absent_draw_as_main(self):
        for view in VIEWS:
            base = dict(self.models[view], timer=None) if view == "travel" else self.models[view]   # no countdown: its words move with the moment
            # no `free` (plan T1049 stage EP3), which BASE's page does not know: `test_page_free.py` tests it (T1075)
            base = {k: v for k, v in base.items() if k != "free"}
            absent = with_controls(base, base["controls"])
            none = with_controls(base, keyed(base["controls"], "none"))
            unknown = with_controls(base, keyed(base["controls"], "zz"))
            for frame in FRAMES:
                with self.subTest(view=view, frame=frame):
                    old = self.drawing(self.old, view, frame, absent)
                    self.assertTrue(len(old) > 20, "main drew the view")
                    for m in (absent, none, unknown):
                        self.assertEqual(self.drawing(self.new, view, frame, m), old)


class MainPageFromGit(unittest.TestCase):
    """Review T803 F2: KY-V8 reads main's page from git; a copy with no .git skips it saying KY-V8 was not
    checked, and KEYS_MAIN_GIT (this test's alone, as `git --git-dir`) lets such a copy read it."""

    def setUp(self):
        self.copy = Path(tempfile.mkdtemp(prefix="scdash-keys-"))      # a folder in no repo, as a frozen copy is
        self.addCleanup(lambda: __import__("shutil").rmtree(self.copy, ignore_errors=True))

    def test_a_copy_with_no_git_says_ky_v8_was_not_checked(self):
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch(__name__ + ".HERE", self.copy):
            os.environ.pop(MAIN_GIT_ENV, None)
            with self.assertRaises(unittest.SkipTest) as cm:
                main_page()
        self.assertIn("KY-V8 was NOT checked", str(cm.exception))
        self.assertIn(MAIN_GIT_ENV, str(cm.exception))

    def test_keys_main_git_names_the_git_directory(self):
        r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=str(HERE),
                           capture_output=True, text=True, timeout=30)
        git = os.environ.get(MAIN_GIT_ENV) or (r.stdout.strip() if r.returncode == 0 else "")
        if not git:
            self.skipTest("no git directory at hand to read %s from (set %s)" % (BASE, MAIN_GIT_ENV))
        with mock.patch.dict(os.environ, {MAIN_GIT_ENV: git}), mock.patch(__name__ + ".HERE", self.copy):
            try:
                js, css = main_page()
            except unittest.SkipTest as e:
                self.fail("%s was not used: %s" % (MAIN_GIT_ENV, e))
        self.assertIn(b"function drawBlocks", js)
        self.assertNotIn(b"ctl__keysunit", css)               # main's page before stage P1
        with mock.patch.dict(os.environ, {MAIN_GIT_ENV: str(self.copy)}):
            self.assertIsNone(git_blob("dashboard/web/app.js"), "the variable wins over the repo this file is in")
        self.assertNotIn("GIT_DIR", os.environ)


def service_scene():
    """The band's log on a real service with the game's stream (not started), its data folder given an invented
    actions list (test_keys.a_list: every key and name invented) where the service reads the keys."""
    sc = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=T.RUN_A_PLAN, stream=True, settings=dict(T.CONTROLS_SHOWN))
    path = actionslib.list_path(sc.inst.data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(TK.a_list(extra_n=3))
    return sc


SEEN = "window.__edit = (p) => { window.__seen = p; return p; };"


def service_page(test, sc, edge):
    """A page on `sc` that keeps the last message (EDIT, `window.__seen`) and leaves its POSTs to the service."""
    page = edge.new_page(sc.url, before=(T.GUARD, T.EDIT, SEEN))
    test.addCleanup(page.close)
    if not page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__seen", 20):
        raise AssertionError("the page drew nothing")
    return page


def pick(test, page, view, ready):
    """`view` picked through the service, and the page's message once `ready` (JS over `b`, the board, and `m`, the
    message) holds."""
    a = page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": view}))
    test.assertTrue(a.get("ok"), a)
    if not page.wait("(() => { const m = window.__seen, b = m.board; return b.view.name === %s && (%s); })()" % (json.dumps(view), ready), 20):
        raise AssertionError("no %s view as asked: %s" % (view, page.js("JSON.stringify({view: window.__seen.board.view, hands: window.__seen.hands})")))
    time.sleep(0.4)
    return page.js("window.__seen")


def drawn_presses(inputs):
    """What the page draws of an action's inputs (KY-V2): controller, keyboard, mouse, each device's in the
    payload's order, then six; a removed binding draws no cap, and none when nothing was replaced."""
    out = []
    for d in ("pad", "kb", "mouse"):
        for x in inputs or []:
            if x.get("dev") != d:
                continue
            if x.get("cleared"):
                if x.get("was"):
                    out.append(("#i-" + d, []))
            elif x.get("parts"):
                out.append(("#i-" + d, list(x["parts"])[:4]))
    return out[:6]


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class KeysFromTheService(unittest.TestCase):
    """The service's `controls.keys` reaches the page as the payload says (stage K4): Mining picked through the
    service, the stream seated once the page has drawn, and every key line and list row drawn as the payload's
    `controls` says (the list's inputs for the strip's own actions)."""

    def test_the_service_s_keys_are_drawn(self):
        sc = service_scene()
        sc.start()
        self.addCleanup(sc.stop)
        edge = T.Edge(T.find_edge())
        self.addCleanup(edge.close)
        page = service_page(self, sc, edge)
        region(page, "P-off", 3000)
        sc.stream.seat(speed=611.0, fuel=0.9964, gear="RETRACTED", power=T._power_all())
        m = pick(self, page, "mining", "!!b.model && !!b.model.controls && !!m.hands && m.hands.context === 'rig'")
        c = m["board"]["model"]["controls"]
        self.assertIn(c.get("keys"), ("ok", "old"), c)
        want = [[drawn_presses(a.get("inputs")) for p in (x.get("parts") or [])[:3] for a in p["actions"][:3] if drawn_presses(a.get("inputs"))]
                for x in c["items"]]
        self.assertTrue(any(want), "the invented list gives the strip's actions their inputs: %s" % c["items"])
        self.assertFalse(page.js("!!document.querySelector('#view-host .ctl__keysunit.is-cut')"), "the keys drawn in a 3,000 px region")
        rows = page.js(ROWS)
        self.assertEqual([[[(p["dev"], p["caps"]) for p in g["presses"]] for g in r["groups"]] for r in rows], want)
        li = page.js(LIST)
        self.assertTrue(c.get("extra") and c["extra"]["items"], c.get("extra"))
        self.assertEqual([(r["what"], [(p["dev"], p["caps"]) for p in r["presses"]]) for r in li["rows"]],
                         [(x["what"], drawn_presses(x["inputs"])) for x in c["extra"]["items"][:16] if drawn_presses(x["inputs"])])
        self.assertEqual(page.js("window.__seen.board.model.controls.keys === 'old'"), page.js("!!document.querySelector('#view-host .ctl__old')"))


if __name__ == "__main__":
    unittest.main()
