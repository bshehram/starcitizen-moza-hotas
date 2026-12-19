"""The band's two rows of 5.0's readings (plan T1049 stage EP2, 5.3, requirement R-E18): DOORS under Lights' word,
from `readouts.ship.doors`, and IFCS, up to two lamps under Pwr's, from `readouts.ship.ifcs`.

- `WithoutTheKeys`: the band on a payload without the two keys, and with both null, in the design's six states at 1080
  and at 1920: every drawn cell's class, text and box and the band's height, pinned on the page as it was before this
  stage (commit d322b90), and the same again after a payload that had both rows. The pins are never changed for this
  stage's sake.
- `Doors`, `Ifcs`: each form of the two rows, with Lights' own word and Pwr's four lamps beside them, and values that
  are not what the service sends. The words and labels are the payload's: the page has none of its own.
- `Stale`: both rows dimmed with the other readings, the force feedback row and the key's words not.
- `Lines`: how many lines the band takes in each state with each form of DOORS, with one lamp and with two (plan 5.3's
  table; DECISIONS PG-6).
- `SameNodes`: 60 messages through every form of both rows add no element to the band and remove none.
- `Frames`: the design's captures from the built page: no text under 18 px, nothing past its cell, nothing scrolling.
  With `EP2_CAPTURES` naming a folder the test writes each capture there, named as the design's are
  (`band-real-openw-a_P-off.png`), and `measured.jsonl`.

Every value is invented. The scene, the page and the feed are `test_page_band_fields`'s; skips without Edge.
Run: `python -m unittest discover -s dashboard/tests -p "test_page_band_rows.py"` (about 2 minutes).
"""
import copy
import itertools
import json
import os
import time
import unittest
from pathlib import Path

import browser_gate
import test_page_band_fields as BF
import test_page_browser as T

# the drawn band as the pins have it: its height, and of each drawn cell the class, the drawn text and the box from
# the band's corner (a hidden part has no text here)
PINNED = r"""
(() => {
  const B = document.getElementById("band"), br = B.getBoundingClientRect(), r2 = (x) => Math.round(x * 100) / 100;
  const box = (n) => n.getClientRects().length > 0;
  const text = (c) => {
    const w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT), out = [];
    for (let n = w.nextNode(); n; n = w.nextNode()) if (n.nodeValue.trim() && box(n.parentElement)) out.push(n.nodeValue);
    return out.join(" ");
  };
  return { height: r2(br.height), cells: Array.from(B.children).filter(box).map((c) => { const r = c.getBoundingClientRect();
    return [c.className, text(c), r2(r.left - br.left), r2(r.top - br.top), r2(r.width), r2(r.height)]; }) };
})
"""

# what the two rows show, with the cells they are in: texts, classes, colors, the lamps' squares, where each part
# starts in its cell, and `past`, the parts of the two cells drawn past their cell or over a text's own box
READ = r"""
(() => {
  const B = document.getElementById("band"), q = (s, r) => (r || B).querySelector(s);
  const box = (n) => !!n && n.getClientRects().length > 0;
  const color = (n) => getComputedStyle(n).color;
  const x = (n, c) => Math.round((n.getBoundingClientRect().left - c.getBoundingClientRect().left) * 10) / 10;
  const word = (e, c) => { const k = q(":scope > .rd__k", e), v = q(":scope > .rd__v", e), s = Array.from(v.querySelectorAll("svg")).filter(box);
    return { cls: e.className, k: k.textContent, text: v.textContent, none: v.classList.contains("rd__v--none"), color: color(v),
             icon: s.length ? s[0].querySelector("use").getAttribute("href") : null, kx: x(k, c), x: x(q(".rd__t", v).previousElementSibling && s.length ? s[0] : q(".rd__t", v), c),
             w: Math.round(v.getBoundingClientRect().width) }; };
  const lamp = (l) => { const b = getComputedStyle(l, "::before");
    return { text: l.textContent, cls: l.className, color: color(l), square: b.display === "none" ? null : b.backgroundColor }; };
  const lamps = (row) => Array.from(q(":scope > .lamps", row).querySelectorAll(":scope > .lamp")).filter(box);
  const L = q(":scope > .rd--lights"), P = q(":scope > .rd--pwr"), D = q(":scope > .rd--doors", L), I = q(":scope > .rd--ifcs", P);
  const on = (r) => !!r && box(q(":scope > .rd__k", r));
  const out = { lights: word(L, L), doors: on(D) ? word(D, L) : null, rows_in: [!!D, !!I],
                pwr: { cls: P.className, lamps: lamps(P).map(lamp), dash: box(q(":scope > .rd__v", P)), x: box(q(":scope > .lamps", P)) ? x(lamps(P)[0], P) : null },
                ifcs: on(I) ? { k: q(":scope > .rd__k", I).textContent, lamps: lamps(I).map(lamp), x: x(lamps(I)[0], P) } : null };
  const cells = Array.from(B.children).filter(box);
  out.lines = new Set(cells.map((c) => Math.round(c.getBoundingClientRect().top))).size;
  out.height = Math.round(B.getBoundingClientRect().height * 100) / 100;
  out.widths = [L, P].map((c) => Math.round(c.getBoundingClientRect().width * 10) / 10);
  out.past = [];
  for (const c of [L, P]) {
    const r = c.getBoundingClientRect();
    for (const el of c.querySelectorAll("*")) {
      if ((el.closest("svg") && el.tagName !== "svg") || !box(el)) continue;
      const b = el.getBoundingClientRect();
      if (b.right > r.right + 0.5 || b.left < r.left - 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5 || el.scrollWidth > el.clientWidth + 1)
        out.past.push(el.className + ": " + el.textContent.slice(0, 30));
    }
  }
  const probe = document.createElement("i");
  document.body.appendChild(probe);
  const tok = (n) => { probe.style.color = "var(" + n + ")"; return getComputedStyle(probe).color; };
  out.tokens = { warn: tok("--c-warn"), bad: tok("--c-bad"), text: tok("--c-text"), dim: tok("--c-text-3"), accent: tok("--c-accent") };
  probe.remove();
  return out;
})
"""

LIVE = dict(BF.FFB, kind="live", word="On", text="An invented word")
STATES = {name: BF.STATES[name] for name in ("rest", "stale", "f4", "law", "busy")}
STATES["real"] = (BF.sdk(vtol={"text": "Up", "tone": None}), LIVE)            # one face, a VTOL ship, the FFB row
ORDER = ("rest", "stale", "real", "f4", "law", "busy")
TWO_FRAMES = ("P-off", "L-off")                                               # 1080 and 1920 wide

# pinned on the page of commit d322b90, before this stage's first edit: of each state the cells (class, text), then in
# each frame the band's height and the cells' boxes (left, top, width, height from the band's corner, px)
PIN_CELLS = {
    "rest": [("rd rd--mode", "Mode SCM/GUN Flight Coupled"), ("rd rd--fight", "Shld 82% Hull 97%"),
        ("rd rd--h2", "H2 82% QT 76%"), ("rd rd--speed", "Speed 187 m/s"), ("rd rd--gear", "Gear Up"),
        ("rd rd--lights", "Lights On"), ("rd rd--lamp", "LAMP Off"), ("rd rd--pwr", "Pwr Main WPN THR SHD"),
        ("rd rd--cm", "Decoy 24 Noise 6")],
    "stale": [("rd rd--mode", "Mode SCM/GUN Flight Coupled"), ("rd rd--fight", "Shld 82% Hull 97%"),
        ("rd rd--h2", "H2 82% QT 76%"), ("rd rd--speed", "Speed 187 m/s"), ("rd rd--gear", "Gear Up"),
        ("rd rd--lights", "Lights On"), ("rd rd--lamp", "LAMP Off"), ("rd rd--pwr", "Pwr Main WPN THR SHD"),
        ("rd rd--cm", "Decoy 24 Noise 6"), ("rd rd--key", "No new readings")],
    "real": [("rd rd--mode", "Mode SCM/GUN Flight Coupled"), ("rd rd--fight", "Shld 82% Hull 97%"),
        ("rd rd--h2", "H2 82% QT 76%"), ("rd rd--speed", "Speed 187 m/s"), ("rd rd--gear", "Gear Up VTOL Up"),
        ("rd rd--lights", "Lights On"), ("rd rd--lamp rd--two", "LAMP Off FFB On"),
        ("rd rd--pwr", "Pwr Main WPN THR SHD"), ("rd rd--cm", "Decoy 24 Noise 6")],
    "f4": [("rd rd--mode", "Mode SCM/GUN Flight Coupled"), ("rd rd--fight", "Shld 80% B 40% Hull 97%"),
        ("rd rd--h2", "H2 82% QT 76%"), ("rd rd--speed", "Speed 187 m/s"), ("rd rd--gear", "Gear Up"),
        ("rd rd--lights", "Lights On"), ("rd rd--lamp", "LAMP Off"), ("rd rd--pwr", "Pwr Main WPN THR SHD"),
        ("rd rd--cm", "Decoy 24 Noise 6")],
    "law": [("rd rd--mode", "Mode SCM/GUN Flight Coupled"), ("rd rd--fight", "Shld 82% Hull 97%"),
        ("rd rd--h2", "H2 82% QT 76%"), ("rd rd--speed rd--two", "Speed 187 m/s Law Armistice CS 2"),
        ("rd rd--gear", "Gear Up"), ("rd rd--lights", "Lights On"), ("rd rd--lamp", "LAMP Off"),
        ("rd rd--pwr", "Pwr Main WPN THR SHD"), ("rd rd--cm", "Decoy 24 Noise 6")],
    "busy": [("rd rd--mode", "Mode STEALTH /TURRET Flight Coupled"), ("rd rd--fight", "Shld 63% B 18% Hull 20%"),
        ("rd rd--h2", "H2 82% QT 76%"), ("rd rd--speed rd--two", "Speed 187 m/s Law Armistice CS 5"),
        ("rd rd--gear", "Gear Up VTOL Moving"), ("rd rd--lights", "Lights On"),
        ("rd rd--lamp rd--two", "LAMP Off FFB Off"), ("rd rd--pwr", "Pwr Main WPN THR SHD"),
        ("rd rd--cm", "Decoy 24 Noise 6")],
}
PIN_BOXES = {
    ("rest", "P-off"): (97, (12, 0, 209.95, 48), (221.95, 0, 275.59, 48), (497.55, 0, 226.58, 48), (724.13, 0, 190.94, 48),
        (915.06, 0, 134.47, 48), (12, 48, 153.08, 48), (165.08, 48, 146.05, 48), (311.13, 48, 367.22, 48),
        (678.34, 48, 140.34, 48)),
    ("stale", "P-off"): (97, (12, 0, 209.95, 48), (221.95, 0, 275.59, 48), (497.55, 0, 226.58, 48), (724.13, 0, 190.94, 48),
        (915.06, 0, 134.47, 48), (12, 48, 153.08, 48), (165.08, 48, 146.05, 48), (311.13, 48, 367.22, 48),
        (678.34, 48, 140.34, 48), (818.69, 48, 249.31, 48)),
    ("real", "P-off"): (97, (12, 0, 209.95, 48), (221.95, 0, 275.59, 48), (497.55, 0, 226.58, 48), (724.13, 0, 190.94, 48),
        (915.06, 0, 134.47, 48), (12, 48, 153.08, 48), (165.08, 48, 155.56, 48), (320.64, 48, 367.22, 48),
        (687.86, 48, 140.34, 48)),
    ("f4", "P-off"): (110, (12, 0, 209.95, 61), (221.95, 0, 353.69, 61), (575.64, 0, 226.58, 61), (802.22, 0, 190.94, 61),
        (12, 61, 134.47, 48), (146.47, 61, 153.08, 48), (299.55, 61, 146.05, 48), (445.59, 61, 367.22, 48),
        (812.81, 61, 140.34, 48)),
    ("law", "P-off"): (97, (12, 0, 209.95, 48), (221.95, 0, 275.59, 48), (497.55, 0, 226.58, 48), (724.13, 0, 315.44, 48),
        (12, 48, 134.47, 48), (146.47, 48, 153.08, 48), (299.55, 48, 146.05, 48), (445.59, 48, 367.22, 48),
        (812.81, 48, 140.34, 48)),
    ("busy", "P-off"): (158, (12, 0, 304.59, 61), (316.59, 0, 353.69, 61), (670.28, 0, 226.58, 61), (12, 61, 315.81, 48),
        (327.81, 61, 179.92, 48), (507.73, 61, 153.08, 48), (660.81, 61, 174.05, 48), (12, 109, 367.22, 48),
        (379.22, 109, 140.34, 48)),
    ("rest", "L-off"): (53, (20, 0, 201.95, 52), (221.95, 0, 267.59, 52), (489.55, 0, 218.58, 52), (708.13, 0, 182.94, 52),
        (891.06, 0, 126.47, 52), (1017.53, 0, 145.08, 52), (1162.61, 0, 138.05, 52), (1300.66, 0, 359.22, 52),
        (1659.88, 0, 132.34, 52)),
    ("stale", "L-off"): (53, (20, 0, 201.95, 52), (221.95, 0, 267.59, 52), (489.55, 0, 218.58, 52), (708.13, 0, 182.94, 52),
        (891.06, 0, 126.47, 52), (1017.53, 0, 145.08, 52), (1162.61, 0, 138.05, 52), (1300.66, 0, 359.22, 52),
        (1659.88, 0, 132.34, 52), (1792.22, 0, 107.78, 52)),
    ("real", "L-off"): (53, (20, 0, 201.95, 52), (221.95, 0, 267.59, 52), (489.55, 0, 218.58, 52), (708.13, 0, 182.94, 52),
        (891.06, 0, 126.47, 52), (1017.53, 0, 145.08, 52), (1162.61, 0, 147.56, 52), (1310.17, 0, 359.22, 52),
        (1669.39, 0, 132.34, 52)),
    ("f4", "L-off"): (62, (20, 0, 201.95, 61), (221.95, 0, 345.69, 61), (567.64, 0, 218.58, 61), (786.22, 0, 182.94, 61),
        (969.16, 0, 126.47, 61), (1095.63, 0, 145.08, 61), (1240.7, 0, 138.05, 61), (1378.75, 0, 359.22, 61),
        (1737.97, 0, 132.34, 61)),
    ("law", "L-off"): (105, (20, 0, 201.95, 52), (221.95, 0, 267.59, 52), (489.55, 0, 218.58, 52), (708.13, 0, 307.44, 52),
        (1015.56, 0, 126.47, 52), (1142.03, 0, 145.08, 52), (1287.11, 0, 138.05, 52), (1425.16, 0, 359.22, 52),
        (20, 52, 132.34, 52)),
    ("busy", "L-off"): (114, (20, 0, 296.59, 61), (316.59, 0, 345.69, 61), (662.28, 0, 218.58, 61), (880.86, 0, 307.81, 61),
        (1188.67, 0, 171.92, 61), (1360.59, 0, 145.08, 61), (1505.67, 0, 166.05, 61), (20, 61, 359.22, 52),
        (379.22, 61, 132.34, 52)),
}

OPEN, UNLOCKED, UNKNOWN = ({"text": t, "tone": None} for t in ("OPEN", "UNLOCKED", None))
OPEN_WARN, UNLOCKED_WARN = {"text": "OPEN", "tone": "warn"}, {"text": "UNLOCKED", "tone": "warn"}


def assists(*states):
    """The `ifcs` list: the first state G-SAFE's, the second LIMIT's."""
    return [{"k": k, "label": label, "state": s} for (k, label), s in zip((("g_safe", "G-SAFE"), ("limit", "LIMIT")), states)]


def rows(state="rest", doors=None, ifcs=None, **ship):
    """A state of the design with the two keys in its block: `(readouts, service.ffb)`."""
    ro, ffb = copy.deepcopy(STATES[state])
    ro["ship"].update(doors=doors, ifcs=ifcs, **ship)
    return ro, ffb


@browser_gate.real_browser
class _Rows(BF._Page):

    def draw(self, payloads, read=READ, model="plain"):
        """Each payload drawn in its turn on the page as it stands, and what `read` gives of each."""
        payloads = list(payloads)
        self.show(payloads[0][0], payloads[0][1], model)                      # the view and the band there before the first read
        return self.page.js("(async () => { const read = %s, out = []; for (const [ro, ffb] of %s) {"
                            " await window.__bf.show(ro, %s, ffb); out.push(read()); } return out; })()"
                            % (read.strip(), json.dumps(payloads), json.dumps(self.models[model])), timeout=120)

    def one(self, *args, **kw):
        return self.draw([rows(*args, **kw)])[0]


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class WithoutTheKeys(_Rows):

    def check(self, got, state, frame, what):
        height, *boxes = PIN_BOXES[state, frame]
        cells = [list(c) for c in PIN_CELLS[state]]
        if (state, frame) == ("stale", "L-off"):
            cells[-1][1] = ""                                                 # the key's words have no room there: the triangle alone
        self.assertEqual([c[:2] for c in got["cells"]], cells, "%s: %s %s" % (what, state, frame))
        self.assertAlmostEqual(got["height"], height, delta=0.5, msg="%s: the band's height, %s %s" % (what, state, frame))
        for cell, box in zip(got["cells"], boxes, strict=True):
            for a, b in zip(cell[2:], box, strict=True):
                self.assertAlmostEqual(a, b, delta=0.5, msg="%s: %s %s %s is not %s" % (what, state, frame, cell, box))

    def test_the_pinned_band(self):
        for frame in TWO_FRAMES:
            for state in ORDER:
                with self.subTest(frame=frame, state=state):
                    self.load()
                    self.frame(frame)
                    bare = self.draw([STATES[state]], PINNED)[0]
                    self.check(bare, state, frame, "no key")
                    self.assertEqual(self.draw([STATES[state]])[0]["rows_in"], [False, False], "no node of the two rows without their keys")
                    null, empty = self.draw([rows(state), rows(state, None, [])], PINNED)
                    self.assertEqual(null, bare, "both keys null: the band without them, to the hundredth of a pixel")
                    self.assertEqual(empty, bare, "and with an empty list")

    def test_the_same_again_after_both_rows(self):
        for frame in TWO_FRAMES:
            self.frame(frame)
            for state in ORDER:
                with self.subTest(frame=frame, state=state):
                    full, bare = self.draw([rows(state, UNLOCKED_WARN, assists("on", "off")), STATES[state]], PINNED)
                    self.assertNotEqual(full["cells"], bare["cells"], "both rows were drawn")
                    self.check(bare, state, frame, "after both rows")


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Doors(_Rows):

    def lights_alone(self, r, two):
        """Lights' own word, color and icon as without the row, whatever the row says."""
        x = r["lights"]
        self.assertEqual((x["k"], x["text"], x["none"], x["icon"], x["color"]), ("Lights", "On", False, None, r["tokens"]["text"]))
        self.assertEqual(x["cls"], "rd rd--lights rd--two" if two else "rd rd--lights", "the two-row form only with the row")
        self.assertEqual(r["past"], [])

    def word(self, r, text, color, icon=None, none=False, cls="rd__row rd--doors"):
        x = r["doors"]
        self.assertIsNotNone(x, "a row")
        self.assertEqual((x["k"], x["text"], x["cls"], x["none"], x["icon"], x["color"]), ("Doors", text, cls, none, icon, r["tokens"][color]))
        self.assertEqual((x["kx"], x["x"]), (r["lights"]["kx"], r["lights"]["x"]), "in Lights' two columns")
        self.lights_alone(r, True)

    def test_no_row_for_absent_and_null(self):
        bare = STATES["rest"]
        got = self.draw([bare, rows(), rows(doors=OPEN), rows(), bare])
        self.assertEqual([x["doors"] is None for x in got], [True, True, False, True, True])
        for r in (got[0], got[1], got[3], got[4]):
            self.lights_alone(r, False)

    def test_open_plain(self):
        self.word(self.one(doors=OPEN), "OPEN", "text")

    def test_open_amber_with_the_triangle(self):
        self.word(self.one(doors=OPEN_WARN), "OPEN", "warn", "#i-warn", cls="rd__row rd--doors rd--warn")

    def test_unlocked(self):
        plain, warn, again = self.draw([rows(doors=UNLOCKED), rows(doors=UNLOCKED_WARN), rows(doors=UNLOCKED)])
        self.word(plain, "UNLOCKED", "text")
        self.word(warn, "UNLOCKED", "warn", "#i-warn", cls="rd__row rd--doors rd--warn")
        self.word(again, "UNLOCKED", "text")

    def test_unknown_is_a_dimmed_question_mark(self):
        _, r, odd = self.draw([rows(doors=OPEN_WARN), rows(doors=UNKNOWN), rows(doors={"text": None, "tone": "warn"})])
        self.word(r, "?", "dim", none=True)
        self.word(odd, "?", "dim", none=True)                                 # a tone with no word is no tone

    def test_lights_tone_is_not_the_rows(self):
        r = self.one(doors=OPEN, lights={"text": "Off", "tone": "warn"})
        self.assertEqual((r["lights"]["cls"], r["lights"]["text"], r["lights"]["color"]), ("rd rd--lights rd--two rd--warn", "Off", r["tokens"]["warn"]))
        self.assertEqual((r["doors"]["cls"], r["doors"]["color"]), ("rd__row rd--doors", r["tokens"]["text"]))
        none = self.one(doors=OPEN_WARN, lights=None)
        self.assertEqual((none["lights"]["text"], none["lights"]["none"], none["doors"]["text"]), ("\u2013", True, "OPEN"), "Lights not sent: its dash")

    def test_the_word_is_the_payloads(self):
        self.word(self.one(doors={"text": "AJAR", "tone": None}), "AJAR", "text")

    def test_a_hostile_doors(self):
        none = ["OPEN", 7, True, [], ["OPEN"], [OPEN], "x" * 300]
        odd = [{}, {"text": 5}, {"text": ""}, {"text": ["OPEN"]}, {"text": "x" * 300, "tone": "warn"}, {"text": {"text": "OPEN"}, "tone": "warn"}]
        for frame in TWO_FRAMES:
            self.frame(frame)
            got = self.draw([rows(doors=d) for d in none + odd])
            for d, r in zip(none, got):
                with self.subTest(frame=frame, doors=str(d)[:30]):
                    self.assertIsNone(r["doors"])
                    self.lights_alone(r, False)
            for d, r in zip(odd, got[len(none):]):
                with self.subTest(frame=frame, doors=str(d)[:30]):
                    self.word(r, "?", "dim", none=True)
        for tone in ("bad", 3, {"tone": "warn"}, ["warn"], "warn "):
            self.word(self.one(doors={"text": "OPEN", "tone": tone}), "OPEN", "text")      # `warn` is the one tone it has
        self.word(self.one(doors={"text": "<b>OPEN</b>", "tone": None}), "<b>OPEN</b>", "text")
        self.assertEqual(self.page.js("document.querySelectorAll('#band b b').length"), 0, "markup is text")


# a lamp's form by its state: what follows the label, its class, its text's color, its square's fill
CLEAR = "rgba(0, 0, 0, 0)"
FORM = {"on": ("", "lamp", "text", "accent"), "off": ("", "lamp lamp--off", "dim", CLEAR), "unknown": (" ?", "lamp lamp--q", "dim", None)}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Ifcs(_Rows):

    def pwr_alone(self, r, two):
        self.assertEqual([(x["text"], x["cls"]) for x in r["pwr"]["lamps"]], [(n, "lamp") for n in ("Main", "WPN", "THR", "SHD")])
        self.assertEqual((r["pwr"]["cls"], r["pwr"]["dash"]), ("rd rd--pwr rd--two" if two else "rd rd--pwr", False))
        self.assertEqual(r["past"], [])

    def row(self, r, *want):
        """`want`: each lamp's label and state."""
        self.assertIsNotNone(r["ifcs"], "a row")
        self.assertEqual(r["ifcs"]["k"], "IFCS")
        self.assertEqual(len(r["ifcs"]["lamps"]), len(want), r["ifcs"])
        for got, (label, state) in zip(r["ifcs"]["lamps"], want):
            more, cls, color, square = FORM[state]
            self.assertEqual((got["text"], got["cls"], got["color"]), (label + more, cls, r["tokens"][color]), (label, state))
            self.assertEqual(got["square"], r["tokens"].get(square, square), "lit, an empty square, or none")
        self.assertEqual(r["ifcs"]["x"], r["pwr"]["x"], "the two lamp rows start at one x")
        self.pwr_alone(r, True)

    def test_one_lamp(self):
        for state, r in zip(FORM, self.draw([rows(ifcs=assists(s)) for s in FORM])):
            with self.subTest(state=state):
                self.row(r, ("G-SAFE", state))

    def test_two_lamps(self):
        pairs = list(itertools.product(FORM, FORM))
        for (a, b), r in zip(pairs, self.draw([rows(ifcs=assists(a, b)) for a, b in pairs]), strict=True):
            with self.subTest(g_safe=a, limit=b):
                self.row(r, ("G-SAFE", a), ("LIMIT", b))

    def test_two_then_one_then_none(self):
        two, one, none, bare, two_again = self.draw([rows(ifcs=assists("on", "unknown")), rows(ifcs=assists("off")), rows(), STATES["rest"],
                                                     rows(ifcs=assists("off", "on"))])
        self.row(two, ("G-SAFE", "on"), ("LIMIT", "unknown"))
        self.row(one, ("G-SAFE", "off"))
        for r in (none, bare):
            self.assertIsNone(r["ifcs"])
            self.pwr_alone(r, False)
        self.row(two_again, ("G-SAFE", "off"), ("LIMIT", "on"))

    def test_no_row(self):
        cases = [None, [], [None, 5], ["G-SAFE", "LIMIT"], [{"k": "g_safe", "state": "on"}], [{"label": ""}, {"label": 4, "state": "on"}],
                 [[], {}], [{"label": "x" * 300, "state": "on"}], "on", 5, True, {"label": "G-SAFE", "state": "on"}]
        got = self.draw([STATES["rest"]] + [rows(ifcs=c) for c in cases])
        for case, r in zip(["absent"] + cases, got, strict=True):
            with self.subTest(ifcs=str(case)[:40]):
                self.assertIsNone(r["ifcs"])
                self.pwr_alone(r, False)

    def test_a_third_entry_is_not_drawn(self):
        third = {"k": "esp", "label": "ESP", "state": "on"}
        self.row(self.one(ifcs=assists("on", "off") + [third]), ("G-SAFE", "on"), ("LIMIT", "off"))
        self.row(self.one(ifcs=[assists("on")[0], "LIMIT", third]), ("G-SAFE", "on"))      # nor does it take the place of a bad second

    def test_an_entry_that_is_no_lamp_beside_one_that_is(self):
        self.row(self.one(ifcs=[None, assists("on", "on")[1]]), ("LIMIT", "on"))

    def test_any_other_state_is_unknown(self):
        for state in (None, True, 1, "ON", "", ["on"]):
            with self.subTest(state=state):
                self.row(self.one(ifcs=[dict(assists("on")[0], state=state)]), ("G-SAFE", "unknown"))

    def test_never_toned_and_the_label_is_the_payloads(self):
        x = [{"k": "a", "label": "<b>ESP</b>", "state": "off", "tone": "bad"}, {"k": "b", "label": "CRUISE", "state": "on", "tone": "warn"}]
        self.row(self.one(ifcs=x), ("<b>ESP</b>", "off"), ("CRUISE", "on"))

    def test_the_power_lamps_not_sent(self):
        r = self.one(ifcs=assists("on"), power=None)
        self.assertEqual((r["pwr"]["dash"], r["pwr"]["lamps"], r["past"]), (True, [], []), "today's dash")
        self.assertEqual([x["text"] for x in r["ifcs"]["lamps"]], ["G-SAFE"])


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Stale(_Rows):

    def test_both_rows_are_dimmed_with_the_band(self):
        """Every drawn part at .45 once, whatever its box; the force feedback row, no reading of the stream, and the
        key's words not at all."""
        shade = """(() => { const seen = (n) => n.getClientRects().length > 0, out = {};
            for (const [name, sel] of Object.entries({ doors: ".rd--doors > *, #band .rd--doors .rd__t", lights: ".rd--lights > .rd__k, #band .rd--lights > .rd__v",
                                                       ifcs: ".rd--ifcs > *, #band .rd--ifcs .lamp", pwr: ".rd--pwr > .rd__k, #band .rd--pwr > .lamps .lamp",
                                                       speed: ".rd--speed .rd__n", ffb: ".rd--ffbrow > *", key: ".rd--key .rd__k" }))
              out[name] = Array.from(new Set(Array.from(document.querySelectorAll("#band " + sel)).filter(seen).map((n) => {
                let v = 1;
                for (; n && n.id !== "band"; n = n.parentElement) if (getComputedStyle(n).display !== "contents") v *= Number(getComputedStyle(n).opacity);
                return Math.round(v * 100) / 100; })));
            return out; })()"""
        for doors, ifcs in ((OPEN_WARN, assists("on", "off")), (UNKNOWN, assists("unknown"))):
            for stale in (True, False, True):
                ro, _ = rows("real", doors, ifcs)
                ro["stale"] = stale
                self.draw([(ro, LIVE)])
                time.sleep(0.4)                                                # the band's own transition
                dim = [0.45] if stale else [1]
                self.assertEqual(self.page.js(shade), {"doors": dim, "lights": dim, "ifcs": dim, "pwr": dim, "speed": dim, "ffb": [1],
                                                       "key": [1] if stale else []}, (doors, stale))

    def test_one_row_alone(self):
        """The cell without a row keeps today's rule: dimmed as a whole, not twice."""
        ro, ffb = rows("stale", OPEN)
        self.draw([(ro, ffb)])
        time.sleep(0.4)
        self.assertEqual(self.page.js("""[".rd--lights", ".rd--pwr", ".rd--pwr > .lamps", ".rd--doors > .rd__v"].map((s) =>
            Number(getComputedStyle(document.querySelector("#band " + s)).opacity))"""), [1, 0.45, 1, 0.45])


# lines at 1080 / 1920 with no DOORS row, a plain word or "?" and with one amber word, the same with one lamp and with
# two: the plan's table (5.3), but for a plain UNLOCKED on a four-face ship at 1920, 2 where the table has 1. The design
# measured the plain word as OPEN alone there; UNLOCKED needs 1,921 px of the line's 1,880 (T1056)
PLAIN = {"rest": (2, 1), "stale": (2, 1), "real": (2, 1), "f4": (2, 1), "law": (2, 2), "busy": (3, 2)}
AMBER = {"rest": (2, 1), "stale": (2, 1), "real": (2, 1), "f4": (2, 2), "law": (2, 2), "busy": (3, 2)}
FORMS = {"none": (None, PLAIN), "open": (OPEN, PLAIN), "unlocked": (UNLOCKED, dict(PLAIN, f4=(2, 2))), "?": (UNKNOWN, PLAIN),
         "OPEN amber": (OPEN_WARN, AMBER), "UNLOCKED amber": (UNLOCKED_WARN, dict(AMBER, real=(2, 2)))}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Lines(_Rows):

    def test_the_lines_of_every_state(self):
        cases = [(s, f, n) for s in ORDER for f in FORMS for n in (1, 2)]
        got = {c: () for c in cases}
        for frame in TWO_FRAMES:
            self.frame(frame)
            out = self.draw(rows(s, FORMS[f][0], assists(*("on", "off")[:n])) for s, f, n in cases)
            for c, r in zip(cases, out, strict=True):
                got[c] += (r["lines"],)
                self.assertEqual((r["doors"] is None, len(r["ifcs"]["lamps"])), (c[1] == "none", c[2]), c)
        self.assertEqual(got, {(s, f, n): FORMS[f][1][s] for s, f, n in cases})

    def test_the_lamps_cost_no_width(self):
        """Pwr's four lamps are wider than the row under them in its widest form ("G-SAFE ?" "LIMIT ?"), so the cell
        grows by what the label IFCS is wider than PWR, under 2 px, and by nothing more."""
        for frame in TWO_FRAMES:
            self.frame(frame)
            none, *got = self.draw([rows()] + [rows(ifcs=assists(*s)) for s in (("on",), ("unknown",), ("on", "on"), ("unknown", "unknown"))])
            self.assertEqual(len({r["widths"][1] for r in got}), 1, (frame, [r["widths"] for r in got]))
            self.assertAlmostEqual(got[0]["widths"][1], none["widths"][1], delta=2, msg=frame)

    def test_the_rows_cost_no_height(self):
        """Two rows of a cell fit the band's line, as MODE's and H2's do: with both rows the band is as high as without."""
        for frame in TWO_FRAMES:
            self.frame(frame)
            for state in ("rest", "busy"):
                none, both = self.draw([STATES[state], rows(state, OPEN_WARN, assists("on", "unknown"))])
                self.assertEqual((both["lines"], both["height"]), (none["lines"], none["height"]), (frame, state))


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class SameNodes(_Rows):

    def test_sixty_messages_move_no_node(self):
        doors = [None, OPEN, OPEN_WARN, UNLOCKED, UNLOCKED_WARN, UNKNOWN]
        ifcs = [None, [], assists("on"), assists("off"), assists("unknown"), assists("on", "on"), assists("off", "on"), assists("on", "off"),
                assists("unknown", "unknown"), ["no lamp"]]
        walk = [rows(doors=doors[i % 6], ifcs=ifcs[(i + i // 30) % 10]) for i in range(60)]      # every pair once
        self.assertEqual(len({json.dumps([r["ship"]["doors"], r["ship"]["ifcs"]]) for r, _ in walk}), 60)
        self.draw([rows()])
        self.page.js("""(() => { const B = document.getElementById("band"), w = window.__nodes = { changed: [], all: Array.from(B.querySelectorAll("*")) };
            w.obs = new MutationObserver((list) => { for (const m of list) for (const n of [...m.addedNodes, ...m.removedNodes])
              if (n.nodeType !== 3) w.changed.push(m.target.className + ": " + (n.className || n.nodeName)); });
            w.obs.observe(B, { childList: true, subtree: true }); })()""")
        got = self.draw(walk)
        self.assertEqual((sum(r["doors"] is not None for r in got), sum(r["ifcs"] is not None for r in got)), (50, 42), "the walk drew both rows")
        self.assertEqual(self.page.js("window.__nodes.changed"), [], "no element added to the band or removed from it")
        self.assertTrue(self.page.js("""(() => { const now = Array.from(document.getElementById("band").querySelectorAll("*")), was = window.__nodes.all;
            window.__nodes.obs.disconnect(); return now.length === was.length && now.every((n, i) => n === was[i]); })()"""), "the very same elements")


# the design's captures by their names: DOORS and the two lamps of each (`na`: one assist installed)
SHOTS = {"none": (None, ("on", "on")), "open": (OPEN, ("on", "on")), "openw": (OPEN_WARN, ("on", "on")), "unlw": (UNLOCKED_WARN, ("on", "on")),
         "q": (UNKNOWN, ("unknown", "unknown")), "na": (None, ("on",))}


@unittest.skipUnless(T.find_edge() and os.name == "nt", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class Frames(_Rows):

    def test_the_frames(self):
        caps, measured = os.environ.get("EP2_CAPTURES"), []
        runs = [(s, d, "plain", f) for f in TWO_FRAMES for s in ORDER for d in SHOTS] + [("busy", "unlw", "full", f) for f in BF.FRAMES]
        for state, shot, model, frame in runs:
            with self.subTest(state=state, doors=shot, frame=frame, combat=model):
                self.frame(frame)
                doors, lamps = SHOTS[shot]
                self.show(*rows(state, doors, assists(*lamps)), model)
                m = self.page.js(BF.MEASURE)
                measured.append(dict(m, state=state, doors=shot, frame=frame, combat=model))
                if caps:
                    Path(caps).mkdir(parents=True, exist_ok=True)
                    time.sleep(0.2)
                    self.page.screenshot(str(Path(caps) / ("band-%s-%s-a%s_%s.png" % (state, shot, "" if model == "plain" else "-full", frame))))
                self.assertEqual(m["small"], [], "nothing under 18 px")
                self.assertEqual(m["past"], [], "nothing past its cell")
                self.assertFalse(m["scrolls"], "neither the page nor the view scrolls")
        if caps:
            (Path(caps) / "measured.jsonl").write_text("".join(json.dumps(m) + "\n" for m in measured), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    unittest.main()
