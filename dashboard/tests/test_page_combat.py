"""Combat's blocks on the page (stage CB2 part A; DECISIONS VW-36; rulings
U85 to U90).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the
harness), on one service on run_a.log whose Combat view is fed models made in-process by `views`
(test_views_combat's helpers over invented tables, the tracker's pattern: test_page_browser's
`TRK_FEED` and `window.__trk.show`), with the design's invented words put into the models' keys:

- the states: each of the design's S and F screens Part A builds draws the model's own words, and no
  text of a null key;
- U87: a line is toned, and stands in the caution band, exactly when its `tone` key is set, for the
  contract's `group`, the site's two tones, `marks`, a `harm` line and a card's four tones; untoned it
  stands in the records pane (a site line there held, never cut); no band without a toned line;
- U86: the records pane's "+N more" is `expect_more` and the lines not drawn together, the lines not
  drawn are the last of the model's order, and a toned line is never among them;
- `after_est_from` once with a card's estimate in sight, else nowhere; a card's facts ("?" for the five
  always drawn, nothing for the five others, the fixed "?:" line exactly when all eight are null);
- the cards as the region shrinks: a kind of fact or of untoned line leaves every drawn card at once
  (PG-16), "+N more picked" is `after_more` and the cards not drawn together, the cards not drawn are
  the last, and the estimates' source is in sight exactly while a drawn card's PAY estimate is;
- the law pane: a crime with no jurisdiction and no marks stands in it alone (in a ship, on foot, with
  and without a contract); picked cards on foot with a `law` that draws nothing make no empty block;
- the frames: the fullest ship and on-foot models in the four frames, at the governing and the
  tightest region (a seat's, with and without the hand-pick bar's 86 px): no computed text under
  18 px, no box past the view, nothing scrolls, the objective whole and no other text as large (PG-15);
  the design's measured figures beside the built page's (written to the test's log), its records pane
  counts asserted (none below the design's), the pane's "+N more" in every frame, and no empty side
  column drawn;
- old and new meet: a model with the seven new keys taken out draws Combat as main did, compared with
  main's own page (its app.js and style.css read from git at the commit part A started from, served
  through the DevTools protocol's Fetch domain).

With `CB2_CAPTURES` naming a folder, the frames test also writes every screen's capture there under
the design's names (`<id>_<frame>[_bar].png`). Static checks (no browser) hold the rule that the page
marks by a key, never by a word."""
import base64
import copy
import json
import os
import re
import subprocess
import sys
import time
import types
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
BASE = "72beb83"                      # main when stage CB2 part A began (Combat's model, stage CB1, on it)
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
REGION = {"P-on": (1080, 1006), "P-off": (1080, 1486), "L-on": (1140, 838), "L-off": (1920, 838)}   # in a seat
BARE = {"P-on": (1080, 1103), "P-off": (1080, 1583), "L-on": (1140, 891), "L-off": (1920, 891)}     # out of a seat
BAR = 86                              # px the hand-pick bar takes from the region

# ---------------------------------------------------------------------------------- the design's words
CAP = "From the game's records"


def G(name, text, kind="group", tone=None):
    return {"kind": kind, "name": name, "text": text, "tone": tone}


O300 = ("Neutralize Example Target With A Long Name and every escort ship that answers its call near Example Mining "
        "Facility Tertiary Yard, then return to the contract's drop point")
while len(O300) < 300:
    O300 += " " + O300
O300 = O300[:300].rstrip()
B1 = {"caption": CAP, "group": None, "expect_more": 0, "site": None, "marks": None, "harm": [],
      "expect": [G(None, "3 waves", "waves"), G(None, "The target can escape", "escape"),
                 G("Target", "1 ship, Criminal, Very easy to Easy, pilot 40 to 60"), G(None, "2 to 4 ships"),
                 G(None, "Partial pay for partial work", "partial")]}
B2 = {"caption": CAP, "group": {"text": "Not soloable", "tone": None}, "expect_more": 12, "site": None,
      "marks": {"text": "Targets are not marked from the start", "tone": None},
      "harm": [{"text": "Allies at the site: do not harm", "tone": None}],
      "expect": [G(None, "3 waves", "waves"), G(None, "The target can escape", "escape"),
                 G("Defend Location Wrapper Enemy Ships", "12 to 18 ships, Citizens For Prosperity, Private Security, "
                   "XenoThreat, +2 more, Very easy to Very hard, pilot 40 to 100"),
                 G("Wave1", "2 to 4 ships, Pirates, Very easy to Medium, pilot 40 to 60"),
                 G("Escort Reinforcements Wave01", "2 ships, UEE Navy, Medium"),
                 G("Ace Pilot Ship", "1 ship, Nine Tails, Hard, pilot 80"), G("Hijacked890J", "1 ship, Kaboos Enemy"),
                 G("Reinforcments", "3 to 6 ships, Headhunters, Salamanders, Vanduul, Medium to Hard"),
                 G("Freelancer - Target", "1 ship, Criminal, Easy"), G(None, "Partial pay for partial work", "partial")]}
SITE_W = {"where": "Indoors", "where_tone": "warn", "own": "The site's own people are not hostile by default",
          "own_tone": "warn", "candidates": "12 sites"}
BF1 = {"caption": CAP, "group": {"text": "Not soloable", "tone": "warn"}, "expect_more": 0, "site": SITE_W,
       "marks": {"text": "Enemies are marked when 34% are left", "tone": "warn"},
       "harm": [{"text": "Allies at the site: do not harm", "tone": "warn"},
                {"text": "Civilians at the site: do not harm", "tone": "warn"}],
       "expect": [G(None, "Up to 18 people: Example Gang", "people")]}
BF2 = {"caption": CAP, "group": None, "expect_more": 0, "marks": None, "harm": [],
       "site": {"where": "?", "where_tone": "warn", "own": "?", "own_tone": None, "candidates": "37 sites"},
       "expect": [G(None, "? people: Example Gang", "people")]}
BF3 = {"caption": CAP, "group": None, "expect_more": 0, "harm": [],
       "marks": {"text": "Targets are marked from the start; enemies when 34% are left", "tone": None},
       "site": {"where": "?", "where_tone": "warn", "own": "The site's own people are hostile by default", "own_tone": None,
                "candidates": "1 site"},
       "expect": [G(None, "Up to 18 people: Example Gang", "people")]}
BF3B = dict(BF3, marks=None, site={"where": "In the open", "where_tone": None, "own": "The site's own people, if any, are hostile by default",
                                   "own_tone": None, "candidates": "1 site"})
BF5 = dict(BF1, expect=[G(None, "? people, 12 at once: Citizens For Prosperity, Frontier Fighters, People's Alliance, +2 more", "people")])
FIT_M80 = {"guns": "2x S5, 2x S4", "missiles": "4 racks", "shields": "2x S2", "from": "stock, from the game's records"}
FIT_S2 = dict(FIT_M80, guns="2x S5, 2x S4, 4x S3")
REC = [{"what": "Lost", "ship": "Origin M80", "text": "4:52 PM", "tone": "bad"},
       {"what": "Crippled", "ship": "Drake Golem Teach's Special", "text": "12:41 PM", "tone": None},
       {"what": "Destroyed", "ship": "Anvil Arrow", "text": "4:41 PM", "tone": None}]
CTL = {"title": "Guns mode · Knob detent 1", "items": [
    {"where": w, "what": x, "status": None} for w, x in (
        ("Trigger", "Fire guns group 1"), ("Trigger stage 2", "Fire guns group 2"), ("Left hat up / down", "Decoy · Noise"),
        ("Left hat press", "Lock selected target"), ("Right hat up / down", "Sub-target forward · back"),
        ("Upper thumb button", "Missile mode"), ("Rocker up / down", "Weapon preset next · previous"),
        ("Lower hat left", "Radar ping"))]}
LAW_MARKS = [{"on": True, "icon": "eye", "text": "Monitored: crimes are reported"}, {"on": False, "icon": "noshield", "text": "No armistice here"}]


def card_of(d):
    """A card in the model's shape (ruling U89) with the design's words."""
    c = {"key": "x/" + d["giver"], "giver": d["giver"], "shape": d["shape"], "setting": d["setting"], "law": d["law"],
         "unlawful": d["law"] == "Unlawful", "up_to": d.get("up_to"), "contracts": d["n"],
         "contracts_text": d["n"] + (" contract" if d["n"] == "1" else " contracts")}
    for k in ("needs", "solo", "group_text", "risk", "rep", "pay", "blueprints", "systems", "offered", "marks", "encounter", "harm"):
        c[k] = d.get(k)
    c["group"] = d.get("group", "some" if d.get("group_text") else "none")
    c["pay_from"] = d.get("pay_from")
    c["site"] = d.get("site")
    for k in ("group_tone", "site_tone", "site_own_tone", "harm_tone"):
        c[k] = d.get(k)
    return c


F_LONG = card_of({"giver": "Highpoint Wilderness Specialists", "shape": "Courier with a ship fight", "setting": "Ship", "law": "Unlawful",
                  "n": "1,234", "up_to": "up to Very hard", "needs": "Needs Senior Contractor", "solo": "Extremely hard to manage alone",
                  "group_text": "1,000 of 1,234 not soloable, 234 not rated", "risk": "Without help Player and Ship die",
                  "rep": "+1,250 to +12,500", "pay": "est. 1,234,500 to 12,345,000 aUEC", "pay_from": "estimate",
                  "blueprints": "12 pools, 25 to 100%", "systems": "Nyx, Pyro, Stanton",
                  "offered": "Nyx; Pyro A: Pyro 1, Pyro 2, their L-points and Pyro 3's L3 to L5; Pyro B: Pyro 3 and its L1, L2 and L4; "
                             "Pyro C: Pyro 4, Pyro 5 and its moons; +3 more",
                  "marks": "From the start", "encounter": "Ships: Citizens For Prosperity, Private Security, XenoThreat, +2 more, "
                                                          "Very easy to Very hard; People: up to 118, Example Gang"})
F_SHIP = card_of({"giver": "Bounty Hunters Guild", "shape": "Ship bounty", "setting": "Ship", "law": "Lawful", "n": "76", "up_to": "up to Hard",
                  "needs": "Needs Tracker", "solo": "Manageable alone", "group_text": "5 of 41 not soloable", "risk": "Ship could be lost",
                  "rep": "+25 to +250", "pay": "est. 12,000 to 45,000 aUEC", "pay_from": "estimate", "blueprints": "2 pools, 25 to 100%",
                  "systems": "Pyro, Stanton", "offered": "Stanton 1 (Hurston)", "marks": "From the start",
                  "encounter": "Ships: Criminal, Pirates, Very easy to Hard"})
F_Q = card_of({"giver": "Example Security", "shape": "Patrol", "setting": "Ship", "law": "Lawful", "n": "4", "systems": "Nyx", "offered": "Nyx"})
FOOT1 = card_of({"giver": "Example Security", "shape": "Eliminate all", "setting": "On foot", "law": "Lawful", "n": "41", "up_to": "up to Hard",
                 "needs": "Needs Trainee", "solo": "Manageable alone", "group_text": "5 of 41 not soloable", "group_tone": "warn",
                 "risk": "Player could die", "rep": "+25 to +250", "pay": "est. 12,000 to 45,000 aUEC", "pay_from": "estimate",
                 "blueprints": "2 pools, 25 to 100%", "systems": "Nyx, Stanton", "offered": "Nyx; Stanton 1 (Hurston)",
                 "marks": "At 34% left", "encounter": "People: up to 18, Example Gang",
                 "site": {"text": "Indoors at 5 of 37 sites", "own_text": "The site's own people are not hostile by default at 22 of 37 sites"},
                 "site_tone": "warn", "site_own_tone": "warn", "harm": "Allies: do not harm on some", "harm_tone": "warn"})
FOOT2 = card_of({"giver": "Northrock Service Group", "shape": "Clear the bunker", "setting": "On foot", "law": "Lawful", "n": "3",
                 "solo": "Manageable alone", "risk": "Player could die", "rep": "+50 to +100", "pay": "8,000 to 12,000 aUEC",
                 "pay_from": "pay", "systems": "Stanton", "offered": "Stanton 2 (Crusader)", "encounter": "People: up to 12, Example Gang",
                 "site": {"text": "Indoors at 3 of 3 sites", "own_text": "The site's own people: ?"}, "site_tone": "warn"})
FOOT3 = card_of({"giver": "Example Hunters", "shape": "Hunt", "setting": "On foot", "law": "Unlawful", "n": "18",
                 "pay": "est. 4,000 to 9,000 aUEC", "pay_from": "estimate", "systems": "Pyro", "offered": "Pyro", "encounter": "People",
                 "site": {"text": "Site: ? (18 sites)", "own_text": None}})
# The design's objective sizes, px, per frame (P-on, P-off, L-on, L-off; the bar's the same): THE DESIGN's
# measured table. The 300-character objective (s2, f5) is cut by the built fit, as in the design's own
# captures, in every frame but L-off, where it is whole.
OBJ_PX = {"s1": (44, 72, 44, 60), "s2": (32, 38, 32, 32), "f1": (60, 112, 60, 60), "f2": (60, 112, 60, 60), "f3": (60, 112, 60, 60),
          "f3-open": (60, 112, 60, 60), "f5": (32, 38, 32, 32)}
# The records pane's lines drawn per frame (P-on, P-on bar, P-off, P-off bar, L-on, L-on bar, L-off, L-off
# bar): THE DESIGN's measured table (the CB2 brief). The frames
# test fails on a figure below the design's (review T489's mutant M06, fix round T499).
DESIGN_RECORDS = {"s1": (5, 5, 5, 3, 5, 5, 5, 5), "s2": (6, 6, 8, 6, 7, 6, 9, 6), "f1": (2, 2, 2, 2, 0, 0, 2, 2),
                  "f2": (3, 3, 3, 3, 1, 1, 3, 1), "f3": (4, 4, 4, 4, 1, 1, 4, 1), "f3-open": (4, 4, 4, 4, 4, 2, 4, 2),
                  "f5": (0, 0, 2, 2, 0, 0, 2, 2)}


def toned_sent(br):
    """How many lines of the brief the model sends toned."""
    if not br:
        return 0
    s = br.get("site") or {}
    return (bool(br.get("group") and br["group"]["tone"]) + bool(br.get("marks") and br["marks"]["tone"])
            + bool(s.get("where_tone")) + bool(s.get("own_tone")) + sum(1 for x in br["harm"] if x["tone"])
            + sum(1 for x in br["expect"] if x.get("tone")))


def pane_sent(br):
    """How many lines of the brief the model sends to the records pane (every untoned line, the site's
    candidates too)."""
    if not br:
        return 0
    s = br.get("site") or {}
    n = bool(br.get("group") and not br["group"]["tone"]) + bool(br.get("marks") and not br["marks"]["tone"])
    if s:
        n += bool(s.get("where") and not s.get("where_tone")) + bool(s.get("own") and not s.get("own_tone")) + bool(s.get("candidates"))
    return n + sum(1 for x in br["harm"] if not x["tone"]) + sum(1 for x in br["expect"] if not x.get("tone"))


EIGHT = ("needs", "solo", "risk", "rep", "pay", "blueprints", "marks", "encounter")

# ---------------------------------------------------------------------------------- the page's probes
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), hostEl = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const inner = { left: vr.left + parseFloat(cs.paddingLeft), right: vr.right - parseFloat(cs.paddingRight) };
  const past = [];
  for (const el of hostEl.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5))
      past.push((el.className && el.className.baseVal === undefined ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30));
  }
  const obj = hostEl.querySelector(".obj--now .obj__t");
  const objFs = drawn(obj) ? parseFloat(getComputedStyle(obj).fontSize) : null;
  const large = [];
  if (objFs) for (const el of hostEl.querySelectorAll("*")) {
    if (el === obj || el.closest("svg") || !drawn(el)) continue;
    if (!Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    if (parseFloat(getComputedStyle(el).fontSize) >= objFs - 0.01) large.push(el.className + ": " + el.textContent.trim().slice(0, 30));
  }
  const texts = (sel) => Array.from(hostEl.querySelectorAll(sel)).filter(drawn).map((n) => n.textContent.trim());
  const more = hostEl.querySelector(".cbr__more");
  return {
    region: [Math.round(vr.width), Math.round(vr.height)], past: past,
    scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1, over: v.classList.contains("is-over"),
    obj: objFs, objWhole: drawn(obj) ? obj.dataset.cutText === undefined : null, objLines: drawn(obj) ? +obj.dataset.lines : null,
    large: large, band: texts(".cwarn > .cln"), toned: texts(".cln--warn"), records: texts(".cbr__list > .cln"),
    cards: texts(".fams__cards > .fam .ore__name"), more: more && !more.hidden ? more.textContent : null,
    capped: Array.from(hostEl.querySelectorAll("[data-capped]")).map((n) => n.className),
    emptyRef: Array.from(hostEl.querySelectorAll(".act__main > .act__ref")).filter((n) => drawn(n)
      && !Array.from(n.children).some((c) => c.classList.contains("ref") && drawn(c))).length
  };
})()
"""
# the cards block: each card drawn or not, its facts [label, drawn, an estimate] and lines [text, drawn],
# "+N more picked", and whether the estimates' source is in sight
CARDS = r"""
(() => {
  const host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const mo = host.querySelector(".fams__more"), est = host.querySelector(".fams__top .asof");
  return {
    cards: Array.from(host.querySelectorAll(".fams__cards > .fam")).map((c) => ({ drawn: drawn(c),
      facts: Array.from(c.querySelectorAll(".ofact")).map((n) => [n.querySelector("dt").textContent, drawn(n), n.dataset.est !== undefined]),
      lines: Array.from(c.querySelectorAll(".fam__lines > .cln")).map((n) => [n.textContent, drawn(n)]) })),
    more: drawn(mo) && !mo.hidden ? mo.textContent : null,
    src: drawn(est) && getComputedStyle(est).visibility !== "hidden",
    over: document.getElementById("view").classList.contains("is-over")
  };
})()
"""
# the view host's drawing, for the comparison with main: every element's tag, classes, attributes but
# `style`'s none, its own text and its box (whole px)
DRAWING = r"""
(() => {
  const out = [];
  for (const el of document.querySelectorAll("#view-host *")) {
    if (el.closest("svg") && el.tagName !== "svg") continue;
    const b = el.getBoundingClientRect();
    const attrs = Array.from(el.attributes).map((a) => a.name + "=" + a.value).sort().join(" ");
    const own = Array.from(el.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join("");
    out.push([el.tagName, attrs, own, Math.round(b.x), Math.round(b.y), Math.round(b.width), Math.round(b.height),
              getComputedStyle(el).fontSize].join("|"));
  }
  return out;
})()
"""


def git_blob(path):
    """The file `path` (from the repo root) at BASE, or None when no git or no such commit is at hand."""
    try:
        r = subprocess.run(["git", "show", "%s:%s" % (BASE, path)], cwd=str(HERE), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def section(src):
    """The code part A added: Combat's records (its marked section), crimeLine and capBelow. vCombat itself is the
    built renderer with the new blocks placed in it: its built words ("Lost", "Destroyed", the health test) are
    main's, not this stage's."""
    a = src.index("// ---- Combat's records (stage CB2 part A)")
    z = src.index("// ---- end of Combat's records")
    c = src.index("  function crimeLine(c) {")
    d = src.index("  function overflows() {")
    e = src.index("  const CAP_BELOW =")
    return src[a:z] + src[c:src.index("\n  }\n", c) + 4] + src[e:d]


# ---------------------------------------------------------------------------------- static: by a key
class MarksByAKeyTest(unittest.TestCase):
    """U87, U80: the new code compares no word the model sends to be drawn, and builds no class from a
    model value (the brief's "Rules that are easy to break")."""

    @classmethod
    def setUpClass(cls):
        src = section((WEB / "app.js").read_text(encoding="utf-8").replace("\r\n", "\n"))
        # the code without its comments (a comment may name a caption or a word)
        cls.src = re.sub(r"(^|\s)//[^\n]*", r"\1", re.sub(r"/\*.*?\*/", "", src, flags=re.S))

    def test_no_model_word_as_a_string_of_its_own(self):
        words = ["Indoors", "In the open", "Partly indoors", "Lost", "Destroyed", "Crippled", "Unlawful", "Lawful", "On foot",
                 "Not soloable", "Felony", "Misdemeanor", "est.", "From the game's records", "Targets are", "Enemies are",
                 "do not harm", "people:", "sites", "Homicide", "up to", "Needs ", "turrets only", "none"]   # "Needs" alone is the design's fact caption
        lits = re.findall(r'"((?:[^"\\]|\\.)*)"', self.src)
        # the design's fixed captions and glyphs: "est.: " (the source's caption), "?" for a null fact, the "?:" line
        allowed = {"est.: ", "est.:", "?", "?: solo, risk, rep, pay, marked"}   # "est.:" as a comment names the caption
        for w in words:
            hits = [x for x in lits if w in x and x not in allowed]
            self.assertEqual(hits, [], w)

    def test_no_comparison_with_a_word(self):
        # a key's own values (U87), and "pay", "rep" and "guild", keys of the page's own table of facts (FAM_FACTS), never a model word
        keys = {"warn", "bad", "partial", "estimate", "waves", "escape", "group", "people", "combat", "number", "string", "object",
                "pay", "rep", "guild"}
        for m in re.finditer(r'(===|!==|==|!=)\s*"([^"]*)"|"([^"]*)"\s*(===|!==)', self.src):
            word = m.group(2) if m.group(2) is not None else m.group(3)
            self.assertIn(word, keys, m.group(0))
        for pat in (r"\.test\(", r"\.includes\(", r"\.startsWith\(", r"\.endsWith\(", r"\.indexOf\(", r"\.match\("):
            self.assertIsNone(re.search(pat, self.src), pat)

    def test_no_class_from_a_model_value(self):
        self.assertIsNone(re.search(r'"[\w-]*--"\s*\+', self.src), "a modifier class made by joining")
        self.assertNotIn("className", self.src)
        self.assertNotIn("classList.add(", self.src)
        # every class a node gets is a literal, a ternary of literals, the cbLine's `cls` (made of literals and
        # its `extra`) or the ofacts column's literal pair
        for m in re.finditer(r'\bh\("(\w+)",\s*([^,()]*(?:\([^()]*\)[^,()]*)*),', self.src):
            arg = m.group(2).strip()
            ok = (re.fullmatch(r'"[^"]*"', arg) or arg == "cls"
                  or re.fullmatch(r'"[\w-]+"\s*\+\s*\((\w+ === "\w+"|\w+ === \d+|\w+\.tone === "bad")\s*\?\s*"[ \w-]*"\s*:\s*""\)', arg))
            self.assertTrue(ok, arg)
        self.assertEqual(re.findall(r'cbLine\([^;]*?,\s*"(cln--[\w-]+)"\)', self.src), ["cln--site"] * 3,
                         "the extra class is the literal neutral one, given only by the page")

    def test_model_text_goes_in_as_text(self):
        for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "DOMParser"):
            self.assertNotIn(bad, self.src)


# ---------------------------------------------------------------------------------- the browser
@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CombatRecordsInTheBrowser(unittest.TestCase):
    """Combat (stage CB2 part A): the design's S and F screens from models made in-process."""

    @classmethod
    def setUpClass(cls):
        import test_catalogs as TC
        import test_views_combat as TVC
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        ref = TVC.tables(holder, pay=TC.PAY)
        work = TVT.WORK
        cls.ship = TVC.combat(TVC.aboard(TVC.held(ref).objective(TVC.B, work)).st, on_foot=False)
        cls.foot = TVC.combat(TVC.held(ref, "Gang_Eliminate_Agree", "foot").objective(TVC.B, work).st, on_foot=True)
        picks = [{"key": TVC.FAM}, {"key": TVC.FAM_FOOT}, {"key": TVC.FAM_GROUP}, {"key": TVC.FAM_ZULU}]
        cls.cards = TVC.combat(TVT.Play(ref).st, picks=picks, on_foot=False)
        cls.cards_foot = TVC.combat(TVT.Play(ref).st, picks=picks, on_foot=True)
        for m, what in ((cls.ship, "a ship contract"), (cls.foot, "an on-foot contract")):
            assert m["contract"] and m["brief"] and any(o["state"] == "now" for o in m["contract"]["objectives"]), what
        assert len(cls.cards["after"]) == 3 and cls.cards["after_more"] == 1, cls.cards["after"]
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN)   # the controls drawn (T673)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        cls.region(cls.page, "P-on", REGION["P-on"][1])

    # --- the screens (the design's ids), each a model of `views` with the design's words in its keys
    @staticmethod
    def now_obj(m, text, later="Report back to the contract's giver"):
        """The design's three objective rows (done, now, later) and its count line."""
        m["contract"]["objectives"] = [{"text": "Accept the contract", "state": "done", "optional": False, "stop": None},
                                       {"text": text, "state": "now", "optional": False, "stop": None},
                                       {"text": later, "state": "later", "optional": False, "stop": None}]
        m["contract"]["current"] = text
        m["contract"]["count"] = "Objective 2 of 3"
        m["contract"]["progress"] = None

    @staticmethod
    def head(m, line, giver, kind_name, pay):
        m["contract"].update(line=line, giver=giver, kind_name=kind_name)
        m["contract"]["payout"] = dict(m["contract"]["payout"], pay=pay)

    def ship_screen(self, brief, title=None, obj=None, fit=FIT_M80, recent=REC[1:], crime=None, note=None, downed=False,
                    name="Origin M80"):
        m = copy.deepcopy(self.ship)
        m["brief"] = copy.deepcopy(brief)
        m["contract"]["title"] = title or "Verified Bounty: Example Target"
        self.now_obj(m, obj or "Neutralize Example Target near Example Outpost Delta")
        if title:                               # s2, the fullest
            self.head(m, "Contract 1 of 30 · pinned", "Highpoint Wilderness Specialists", "Bounty", "est. 1,234,500 aUEC")
        else:
            self.head(m, "Contract 1 of 2", "Bounty Hunters Guild", "Bounty", "24,500 aUEC")
        m["controls"] = None if downed else copy.deepcopy(CTL)
        m["ship"] = {"name": name, "note": note, "fit": copy.deepcopy(fit)}
        m["tally"] = dict(m["tally"], destroyed=2, lost=1, downed=1 if downed else 0, recent=copy.deepcopy(recent))
        m["law"] = {"jurisdiction": "UEE jurisdiction", "marks": LAW_MARKS, "crime": crime}
        m["downed"] = downed
        m["where"] = "Pilot seat · " + name
        return m

    def foot_screen(self, brief, obj=None, health=None, ship_left=None, crime=None):
        m = copy.deepcopy(self.foot)
        m["brief"] = copy.deepcopy(brief)
        m["contract"]["title"] = "Eliminate All: Example Gang at Example Outpost Delta"
        self.now_obj(m, obj or "Eliminate all hostiles at Example Outpost Delta",
                     later="Report back to the contract's giver" if obj else "Leave the site")
        self.head(m, "Contract 1 of 2", "Northrock Service Group", "Eliminate", "18,000 aUEC")
        m["law"] = {"jurisdiction": "UEE jurisdiction", "marks": LAW_MARKS, "crime": crime}
        m["health"], m["ship_left"] = health, ship_left
        m["where"] = "On foot · Example Outpost Delta"
        return m

    def cards_screen(self, cards, more, foot=False, est="SCMDB, Dec 5"):
        m = copy.deepcopy(self.cards_foot if foot else self.cards)
        m["after"], m["after_more"], m["after_est_from"] = copy.deepcopy(cards), more, est
        if foot:
            m["law"] = {"jurisdiction": "UEE jurisdiction", "marks": LAW_MARKS, "crime": None}
        else:                                   # the design's s3: the ship, its tally and its controls
            m["controls"] = copy.deepcopy(CTL)
            m["ship"] = {"name": "Origin M80", "note": None, "fit": copy.deepcopy(FIT_M80)}
            m["tally"] = dict(m["tally"], destroyed=2, lost=1, downed=0, recent=copy.deepcopy(REC[1:]))
            m["where"] = "Pilot seat · Origin M80"
        return m

    def screens(self):
        s2 = dict(title="Verified Bounty: Example Target With A Long Name at Example Mining Facility Tertiary Yard", obj=O300,
                  fit=FIT_S2, recent=REC, crime={"name": "Homicide", "text": "Felony", "felony": True, "when": "4:44 PM"},
                  note="Plan: Run C, the bounty leg")
        f5 = dict(obj=O300, health="Injured: bleeding, left arm",
                  ship_left={"name": "Origin M80", "where": "Left at Example Outpost Delta", "when": "4:31 PM"},
                  crime={"name": "Trespassing (Second Degree)", "text": "Misdemeanor", "felony": False, "when": "4:44 PM"})
        s5 = self.ship_screen(B1)

        def bare(m):
            m["contract"], m["brief"], m["after"], m["after_more"], m["after_est_from"] = None, None, [], 0, None
            m["law"]["crime"] = None
            return m
        s5["brief"] = None
        return {
            "s1": self.ship_screen(B1), "s2": self.ship_screen(B2, **s2), "s3": self.cards_screen([F_LONG, F_SHIP, F_Q], 3),
            "s5": s5, "s7": self.ship_screen(B1, downed=True),
            "s8-liberator": bare(self.ship_screen(B1, fit={"guns": "turrets only", "missiles": "4 racks", "shields": "2x S3",
                                                      "from": "stock, from the game's records"}, name="Anvil Liberator")),
            "s8-nofit": bare(self.ship_screen(B1, fit=None, name="Example Vehicle With No Fit")),
            "s8-ground": bare(self.ship_screen(B1, fit={"guns": "none", "missiles": "none", "shields": "1x S0",
                                                   "from": "stock, from the game's records"}, name="RSI Ursa Medivac")),
            "f1": self.foot_screen(BF1), "f2": self.foot_screen(BF2), "f3": self.foot_screen(BF3), "f3-open": self.foot_screen(BF3B),
            "f4": self.cards_screen([FOOT1, FOOT2, FOOT3], 1, foot=True), "f5": self.foot_screen(BF5, **f5),
        }

    # --- helpers
    @staticmethod
    def region(page, frame, want, width=None):
        """The window of `frame` as tall as gives a view region `want` px high; the region."""
        _, w, h, term = next(f for f in FRAMES if f[0] == frame)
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

    # the view picked by hand: the page draws its hand-pick bar ("Live would show Now") over the view
    PICKED = r"""
    (async (view, m) => { const g = window.__trk; await g.show(view, m, null); const e = g.edit;
      g.edit = (p) => { p = e(p); if (p.board) p.board.view = Object.assign({}, p.board.view, { picked: true, auto: "now" }); return p; };
      g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); })(%s, %s)
    """

    def show(self, model, view="combat", bar=False):
        if bar:
            self.page.js(self.PICKED % (json.dumps(view), json.dumps(model)))
        else:
            self.page.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(model)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        self.page.js("window.__trk.errs = []")
        time.sleep(0.25)

    def measure(self):
        return self.page.js(MEASURE)

    def text(self, sel, all=True):
        return self.page.js("Array.from(document.querySelectorAll(%s)).map((n) => n.textContent.trim())" % json.dumps("#view-host " + sel))

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def roomy(self):
        """P-off without the bar, so that nothing gives way for want of room in the state checks."""
        self.region(self.page, "P-off", 3000)

    def setUp(self):
        self.roomy()

    # --- the states
    def test_the_ship_screens_draw_the_model_s_words(self):
        sc = self.screens()
        for sid in ("s1", "s2", "s7", "s8-liberator", "s8-nofit", "s8-ground"):
            with self.subTest(sid):
                m = sc[sid]
                self.show(m)
                self.no_errors()
                br = m["brief"]
                self.assertEqual(self.text(".cwarn"), [], "in a ship nothing is toned: no band")
                self.assertEqual(self.text(".cbr > .cap"), [br["caption"]] if br else [])
                want = [] if not br else ([br["group"]["text"]] if br["group"] else []) + ([br["marks"]["text"]] if br["marks"] else []) \
                    + [x["text"] for x in br["harm"]] + [(e["name"] + ": " if e["name"] else "") + e["text"] for e in br["expect"]]
                self.assertEqual(self.text(".cbr__list > .cln"), want, "every line, in the model's order")
                fit = m["ship"]["fit"]
                if fit and not m["downed"]:
                    self.assertEqual(self.text(".tally__x .ofact:first-child dd span"),
                                     [" · ".join((fit["guns"], fit["missiles"], fit["shields"])), fit["from"]])
                else:
                    self.assertEqual(self.text(".tally__x dt", True).count("Fit"), 0, "no FIT row")
                rec = m["tally"]["recent"]
                self.assertEqual(self.text(".trec__w"), [r["what"] for r in rec])
                self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#view-host .trec')).map((n) => n.classList.contains('trec--bad'))"),
                                 [r["tone"] == "bad" for r in rec])
                cr = m["law"]["crime"]
                self.assertEqual(self.text(".law__crime"), ["Crime" + cr["name"] + cr["text"] + cr["when"]] if cr else [])
                self.assertEqual(self.text(".fams"), [])
                if m["downed"]:
                    self.assertEqual(self.text(".fig--ship"), [], "downed: no ship column")

    def test_s5_a_brief_null_draws_no_records(self):
        m = self.screens()["s5"]
        self.show(m)
        self.no_errors()
        self.assertEqual(self.page.js("document.querySelectorAll('#view-host .cbr, #view-host .cwarn, #view-host .combat__col').length"), 0)
        self.assertEqual(self.text(".contract__title"), [m["contract"]["title"]])

    def test_the_foot_screens_draw_the_model_s_words(self):
        sc = self.screens()
        for sid in ("f1", "f2", "f3", "f3-open", "f5"):
            with self.subTest(sid):
                m = sc[sid]
                self.show(m)
                self.no_errors()
                br, s = m["brief"], m["brief"]["site"]
                band = ([br["group"]["text"]] if br["group"] and br["group"]["tone"] else []) \
                    + (["Site" + s["where"]] if s["where_tone"] else []) + ([s["own"]] if s["own_tone"] else []) \
                    + ([br["marks"]["text"]] if br["marks"] and br["marks"]["tone"] else []) + [x["text"] for x in br["harm"] if x["tone"]]
                self.assertEqual(self.text(".cwarn > .cln"), band, "the toned lines in the model's order")
                self.assertEqual(self.text(".cwarn > .cln--warn"), band, "each toned")
                recs = (["Site" + s["where"]] if not s["where_tone"] else []) + (["Site's people" + s["own"]] if not s["own_tone"] else []) \
                    + ["Can be at" + s["candidates"]] + ([br["marks"]["text"]] if br["marks"] and not br["marks"]["tone"] else []) \
                    + [e["text"] for e in br["expect"]]
                self.assertEqual(self.text(".cbr__list > .cln"), recs)
                self.assertEqual(self.page.js("document.querySelector('#view-host .combat__col > .contract + .cwarn') !== null"), bool(band),
                                 "the band directly under the card")
                if m["health"]:
                    self.assertEqual(self.text(".ref--health .ref__big"), [m["health"]])
                cr = m["law"]["crime"]
                self.assertEqual(self.text(".law__crime"), ["Crime" + cr["name"] + cr["text"] + cr["when"]] if cr else [])

    def test_the_cards_draw_the_model_s_words(self):
        sc = self.screens()
        for sid, cards in (("s3", [F_LONG, F_SHIP, F_Q]), ("f4", [FOOT1, FOOT2, FOOT3])):
            with self.subTest(sid):
                m = sc[sid]
                self.show(m)
                self.no_errors()
                self.assertEqual(self.text(".fam .ore__name"), [c["giver"] for c in cards])
                self.assertEqual(self.text(".fam .fam__up"), [c["up_to"] for c in cards if c["up_to"]])
                self.assertEqual(self.text(".fam .ore__tier"),
                                 [" · ".join((c["shape"], c["setting"], c["law"], c["contracts_text"])) for c in cards])
                self.assertEqual(self.text(".fams__more"), ["+%d more picked" % m["after_more"]])
                self.assertEqual(self.text(".cbr"), [])
                for i, c in enumerate(cards):
                    facts = self.page.js("Array.from(document.querySelectorAll('#view-host .fam')[%d].querySelectorAll('.ofact'))"
                                         ".map((n) => [n.querySelector('dt').textContent, n.querySelector('dd').textContent])" % i)
                    for label, key in (("Needs", "needs"), ("Solo", "solo"), ("Risk", "risk"), ("Pay", "pay"), ("Rep", "rep"),
                                       ("Blueprints", "blueprints"), ("Marked", "marks"), ("Faces", "encounter"), ("Systems", "systems"),
                                       ("Offered", "offered")):
                        if c[key]:
                            self.assertIn([label, c[key]], facts, (sid, i, key))
                    lines = self.page.js("Array.from(document.querySelectorAll('#view-host .fam')[%d].querySelectorAll('.fam__lines > .cln'))"
                                         ".map((n) => [n.textContent, n.classList.contains('cln--warn')])" % i)
                    st = c["site"] or {}
                    want = [[x, bool(tone)] for x, tone in ((c["group_text"], c["group_tone"]), (st.get("text"), c["site_tone"]),
                                                            (st.get("own_text"), c["site_own_tone"]), (c["harm"], c["harm_tone"])) if x]
                    if all(c[k] is None for k in EIGHT):
                        want.append(["?: solo, risk, rep, pay, marked", False])
                    self.assertEqual(lines, want, (sid, i))

    def test_no_text_of_a_null_key(self):
        sc = self.screens()
        m = sc["s1"]
        self.show(m)
        drawn = self.page.js("document.getElementById('view-host').textContent")
        self.assertNotIn("Crime", drawn, "crime null: no crime line")
        self.assertEqual(self.text(".law__crime"), [])
        m = sc["s8-nofit"]
        self.show(m)
        self.assertNotIn("stock, from the game's records", self.page.js("document.getElementById('view-host').textContent"))
        # a card's null keys: F_Q's needs, blueprints, encounter (no caption), a null up_to (no tag), a null est
        m = sc["s3"]
        m["after_est_from"] = None
        self.show(m)
        third = self.page.js("document.querySelectorAll('#view-host .fam')[2].textContent")
        for label in ("Needs", "Blueprints", "Faces"):
            self.assertNotIn(label, third)
        self.assertEqual(self.text(".fams__top .asof"), [])

    # --- U87
    def test_a_tone_and_only_a_tone_moves_a_line(self):
        base = self.screens()["f3-open"]
        cases = (("group", lambda b, t: b.__setitem__("group", {"text": "Not soloable", "tone": t}), "Not soloable"),
                 ("site.where", lambda b, t: b["site"].__setitem__("where_tone", t), "SiteIn the open"),
                 ("site.own", lambda b, t: b["site"].__setitem__("own_tone", t), None),
                 ("marks", lambda b, t: b.__setitem__("marks", {"text": "Targets are not marked from the start", "tone": t}),
                  "Targets are not marked from the start"),
                 ("harm", lambda b, t: b.__setitem__("harm", [{"text": "Allies at the site: do not harm", "tone": t}]),
                  "Allies at the site: do not harm"))
        for name, set_tone, words in cases:
            own = base["brief"]["site"]["own"]
            for tone in ("warn", None):
                with self.subTest(name, tone=tone):
                    m = copy.deepcopy(base)
                    set_tone(m["brief"], tone)
                    self.show(m)
                    self.no_errors()
                    w = words or (own if tone else "Site's people" + own)
                    band, recs = self.text(".cwarn > .cln--warn"), self.text(".cbr__list > .cln:not(.cln--warn)")
                    if tone:
                        self.assertIn(w, band)
                        self.assertNotIn(w, recs)
                    else:
                        self.assertNotIn(w, band)
                        self.assertIn(w, recs)
                        self.assertEqual(self.text(".cwarn"), [], "no toned line: no band")

    def test_a_ship_contract_s_plain_lines(self):
        m = self.screens()["s2"]
        self.show(m)
        self.no_errors()
        first = self.page.js("(() => { const n = document.querySelector('#view-host .cbr__list > .cln'); return [n.textContent, n.className]; })()")
        self.assertEqual(first, ["Not soloable", "cln"], "the plain group line is the records pane's first line")
        self.assertIn("Targets are not marked from the start", self.text(".cbr__list > .cln:not(.cln--warn)"))
        self.assertEqual(self.text(".cwarn"), [])
        self.assertEqual(self.text(".cln--warn"), [])

    def test_the_site_question_mark_by_its_tone(self):
        m = self.screens()["f2"]
        self.show(m)
        self.assertEqual(self.text(".cwarn > .cln--warn"), ["Site?"], "where_tone warn: in the band")
        held = self.page.js("Array.from(document.querySelectorAll('#view-host .cbr__list > .cln--site')).map((n) => [n.textContent, n.dataset.cut || null])")
        self.assertEqual(held, [["Site's people?", None]], "the own line's '?' untoned: held in the records pane")
        self.assertIsNone(self.page.js("document.querySelector('#view-host .cbr').dataset.cut || null"), "a pane holding a site line is held")
        m["brief"]["site"]["where_tone"] = None
        self.show(m)
        held = self.page.js("Array.from(document.querySelectorAll('#view-host .cbr__list > .cln--site')).map((n) => [n.textContent, n.dataset.cut || null])")
        self.assertEqual(held, [["Site?", None], ["Site's people?", None]], "untoned: in the records pane, held")
        self.assertEqual(self.text(".cwarn"), [])

    def test_a_card_s_four_tones(self):
        base = self.screens()["f4"]
        for key, words in (("group_tone", FOOT1["group_text"]), ("site_tone", FOOT1["site"]["text"]),
                           ("site_own_tone", FOOT1["site"]["own_text"]), ("harm_tone", FOOT1["harm"])):
            for tone in ("warn", None):
                with self.subTest(key, tone=tone):
                    m = copy.deepcopy(base)
                    m["after"][0][key] = tone
                    self.show(m)
                    line = self.page.js("Array.from(document.querySelectorAll('#view-host .fam')[0].querySelectorAll('.fam__lines > .cln'))"
                                        ".filter((n) => n.textContent === %s).map((n) => [n.classList.contains('cln--warn'), n.dataset.cut || null])"
                                        % json.dumps(words))
                    self.assertEqual(len(line), 1)
                    self.assertEqual(line[0][0], tone == "warn")
                    self.assertEqual(line[0][1] is None, tone == "warn", "a toned card line never gives way")

    # --- U86
    def test_more_counts_the_model_s_and_the_fit_s(self):
        m = self.screens()["s2"]
        self.region(self.page, "P-on", REGION["P-on"][1] - BAR)          # the tightest portrait region
        self.show(m)
        self.no_errors()
        f = self.measure()
        self.assertFalse(f["scrolls"] or f["over"], f)
        br = m["brief"]
        sent = ["Not soloable", br["marks"]["text"]] + [x["text"] for x in br["harm"]] \
            + [(e["name"] + ": " if e["name"] else "") + e["text"] for e in br["expect"]]
        drawn = f["records"]
        self.assertLess(len(drawn), len(sent), "the tightest region draws fewer than 13")
        self.assertEqual(sent[:len(drawn)], drawn, "the lines not drawn are the last of the model's order")
        self.assertEqual(f["more"], "+%d more" % (br["expect_more"] + len(sent) - len(drawn)))
        # a toned line is never among them: the same with every harm line toned stands in the band, whole
        m["brief"]["expect"][-2]["tone"] = "warn"
        self.show(m)
        f = self.measure()
        self.assertIn(m["brief"]["expect"][-2]["name"] + ": " + m["brief"]["expect"][-2]["text"], f["band"])
        self.assertEqual(f["more"], "+%d more" % (br["expect_more"] + len(sent) - 1 - len(f["records"])))

    # --- after_est_from
    def test_the_estimates_source_once(self):
        m = self.screens()["s3"]
        self.show(m)
        vis = "Array.from(document.querySelectorAll('#view-host .fams__top .asof')).filter((n) => getComputedStyle(n).visibility !== 'hidden' && n.getClientRects().length).map((n) => n.textContent)"
        self.assertEqual(self.page.js(vis), ["est.: " + m["after_est_from"]])
        self.assertEqual(self.page.js("document.getElementById('view-host').textContent.split(%s).length - 1" % json.dumps(m["after_est_from"])), 1)
        m["after_est_from"] = None
        self.show(m)
        self.assertEqual(self.page.js(vis), [])
        self.assertNotIn("SCMDB", self.page.js("document.getElementById('view-host').textContent"))
        m = self.screens()["s3"]
        for c in m["after"]:
            c["pay_from"] = "pay"
        self.show(m)
        self.assertEqual(self.page.js(vis), [], "no card's PAY an estimate: nowhere")

    # --- a card's facts
    def test_a_card_s_facts(self):
        m = self.screens()["s3"]
        m["after"] = [copy.deepcopy(F_SHIP)]
        m["after_more"] = 0
        for k in ("solo", "risk", "rep", "pay", "marks"):
            m["after"][0][k] = None
        for k in ("needs", "blueprints", "encounter", "systems", "offered"):
            m["after"][0][k] = None
        self.show(m)
        facts = self.page.js("Array.from(document.querySelectorAll('#view-host .fam .ofact')).map((n) => [n.querySelector('dt').textContent, n.querySelector('dd').textContent])")
        self.assertEqual(sorted(facts), sorted([["Solo", "?"], ["Risk", "?"], ["Rep", "?"], ["Pay", "?"], ["Marked", "?"]]))
        self.assertEqual(self.text(".fam__lines > .cln--site"), ["?: solo, risk, rep, pay, marked"], "all eight null: the held line")
        self.assertIsNone(self.page.js("document.querySelector('#view-host .fam__lines > .cln--site').dataset.cut || null"))
        m["after"][0]["needs"] = "Needs Tracker"
        self.show(m)
        self.assertEqual(self.text(".fam__lines > .cln--site"), [], "one of the eight set: no '?:' line")

    # --- the law pane (the lead's ruling on review T489, fix round T499)
    def test_a_crime_alone_draws_the_law_pane(self):
        """`law` with no jurisdiction and no marks but a crime: the pane holds the crime line alone (it drew
        nothing before), in a ship and on foot, with a contract and without one (the cards on foot too)."""
        sc = self.screens()
        crime = {"name": "Trespassing (Second Degree)", "text": "Misdemeanor", "felony": False, "when": "4:44 PM"}
        for sid in ("s1", "f1", "s8-nofit", "f4"):
            with self.subTest(sid):
                m = copy.deepcopy(sc[sid])
                m["law"] = {"jurisdiction": None, "marks": [], "crime": copy.deepcopy(crime)}
                self.show(m)
                self.no_errors()
                self.assertEqual(self.text(".law__crime"), ["Crime" + crime["name"] + crime["text"] + crime["when"]])
                pane = self.page.js("Array.from(document.querySelectorAll('#view-host .ref.law')).map((n) => [n.getClientRects().length > 0, "
                                    "n.querySelectorAll('.law__j, .mark').length, n.querySelector('.cap').textContent])")
                self.assertEqual(pane, [[True, 0, "Law here"]], "the law pane drawn, holding the crime alone")
        # nothing at all: no pane, as before
        m = copy.deepcopy(sc["s8-nofit"])
        m["law"] = {"jurisdiction": None, "marks": [], "crime": None}
        self.show(m)
        self.no_errors()
        self.assertEqual(self.page.js("document.querySelectorAll('#view-host .ref.law, #view-host .act__main').length"), 0)

    def test_picked_cards_on_foot_make_no_empty_block(self):
        """(review T489's suggestion, fix round T499) the cards on foot with a `law` that draws nothing, no
        health and no ship left: no `.act__main--foot` block (it was drawn empty, 0 px high, and took a gap);
        without the cards main's "No contract" block stays."""
        m = copy.deepcopy(self.screens()["f4"])
        m["law"], m["health"], m["ship_left"] = {"jurisdiction": None, "marks": [], "crime": None}, None, None
        self.show(m)
        self.no_errors()
        self.assertEqual(self.page.js("document.querySelectorAll('#view-host .act__main').length"), 0)
        self.assertEqual(self.text(".fam .ore__name"), [c["giver"] for c in (FOOT1, FOOT2, FOOT3)])
        m["after"], m["after_more"] = [], 0
        self.show(m)
        self.no_errors()
        self.assertEqual(self.text(".act__main .empty__t"), ["No contract"])

    # --- the cards as the region shrinks (PG-16, U86, after_est_from; review T489's mutants M09, M10, M29
    # and finding 2, fix round T499)
    def test_the_cards_give_way_together_and_counted(self):
        sc = self.screens()
        est = sc["s3"]                          # the only estimate on the last card: in sight only with it
        est["after"] = [copy.deepcopy(F_Q), dict(copy.deepcopy(F_SHIP), pay="12,000 to 45,000 aUEC", pay_from="pay"),
                        copy.deepcopy(F_LONG)]
        # each from the frame's region (s3-est from just above where its cards go) down to 382 px, in 24 px
        # steps: in P-on a window that short lays the view out beside the terminal (637 px wide)
        cases = (("s3", sc["s3"], "P-on", REGION["P-on"][1]), ("f4", sc["f4"], "L-on", REGION["L-on"][1]), ("s3-est", est, "L-on", 482))
        cut_seen = set()
        for sid, m, frame, top in cases:
            kinds = []                          # per card, the untoned line's text -> its kind
            for c in m["after"]:
                st = c["site"] or {}
                kinds.append({x: k for x, tone, k in ((c["group_text"], c["group_tone"], "group"), (st.get("text"), c["site_tone"], "site"),
                                                      (st.get("own_text"), c["site_own_tone"], "own"), (c["harm"], c["harm_tone"], "harm"))
                              if x and not tone})
            for want in range(top, 379, -24):
                got = self.region(self.page, frame, want)
                self.show(m)
                r = self.page.js(CARDS)
                what = "%s %s region %s" % (sid, frame, got)
                drawn = [c["drawn"] for c in r["cards"]]
                self.assertTrue(drawn[0], what + ": the first card is never cut")
                self.assertEqual(drawn, sorted(drawn, reverse=True), what + ": the cards not drawn are the last")
                k = m["after_more"] + drawn.count(False)
                self.assertEqual(r["more"], "+%d more picked" % k if k else None, what)
                if not all(drawn):
                    cut_seen.add(sid)
                shown = [c for c in r["cards"] if c["drawn"]]
                by = {}
                for i, c in enumerate(shown):
                    for label, on, _ in c["facts"]:
                        by.setdefault("fact " + label, set()).add(on)
                    for text, on in c["lines"]:
                        if text in kinds[i]:
                            by.setdefault("line " + kinds[i][text], set()).add(on)
                self.assertEqual({g: v for g, v in by.items() if len(v) > 1}, {}, what + ": a kind on some drawn cards only")
                self.assertEqual(r["src"], any(on and e for c in shown for _, on, e in c["facts"]),
                                 what + ": the source exactly while a drawn card's estimate is drawn")
        self.assertEqual(cut_seen, {"s3", "f4", "s3-est"}, "every case reached a region that cuts a card")

    # --- the frames
    # --- the lead's ruling (Dec 8, option a): the contract card's counted lines give way in Combat only
    COUNTED = r"""
    (() => Array.from(document.querySelectorAll("#view-host .objs > .obj--cut")).map((n) => ({
      cut: n.dataset.cut === undefined ? null : n.dataset.cut, drawn: n.getClientRects().length > 0 && !n.closest(".is-cut"),
      text: n.textContent.trim() })))()
    """
    ROWS_CUT = "document.querySelectorAll('#view-host .objs > .obj.is-cut:not(.obj--cut)').length"
    OVER = "(() => { const v = document.getElementById('view'); return v.classList.contains('is-over') || v.scrollHeight > v.clientHeight + 1; })()"

    @staticmethod
    def long_list(c, done=14, later=15):
        c["objectives"] = ([{"text": "Example step %d" % i, "state": "done", "optional": False, "stop": None} for i in range(done)]
                           + [{"text": "Neutralize Example Target near Example Outpost Delta", "state": "now", "optional": False, "stop": None}]
                           + [{"text": "Example step %d" % (done + 1 + i), "state": "later", "optional": False, "stop": None}
                              for i in range(later)])
        c["count"] = "Objective %d of %d" % (done + 1, done + 1 + later)

    def test_the_counted_lines_give_way_after_their_rows_in_combat(self):
        sc = self.screens()
        # f5 in L-on with the bar: the band and Health and Your ship never give way; the rows go at 2,
        # then their counted lines at 1.9, and the view holds (it overflowed by 51 px with them)
        self.region(self.page, "L-on", REGION["L-on"][1] - BAR)
        self.show(sc["f5"])
        self.no_errors()
        counted = self.page.js(self.COUNTED)
        self.assertEqual([x["cut"] for x in counted], ["1.9", "1.9"])
        self.assertEqual([x["drawn"] for x in counted], [False, False])
        self.assertEqual(self.page.js(self.ROWS_CUT), 2)
        self.assertFalse(self.page.js(self.OVER))
        # where the room holds them, they stay and count: a long list in a ship, portrait with the bar
        m = copy.deepcopy(sc["s1"])
        self.long_list(m["contract"])
        self.region(self.page, "P-on", REGION["P-on"][1] - BAR)
        self.show(m)
        self.no_errors()
        counted = self.page.js(self.COUNTED)
        self.assertGreater(self.page.js(self.ROWS_CUT), 0, "rows dropped")
        self.assertTrue(all(x["cut"] == "1.9" for x in counted))
        self.assertTrue(any(x["drawn"] and x["text"] for x in counted), counted)
        self.assertFalse(self.page.js(self.OVER))

    def test_every_other_view_keeps_its_counted_lines(self):
        """(guard) the same card in the Mission view: no level on its counted lines, and drawn with rows cut."""
        c = copy.deepcopy(self.screens()["s1"]["contract"])
        self.long_list(c)
        self.region(self.page, "L-on", REGION["L-on"][1] - BAR)
        self.show({"view": "mission", "contract": c, "go_next": None, "others": {"count": 0, "items": []}}, view="mission")
        self.no_errors()
        counted = self.page.js(self.COUNTED)
        self.assertEqual(len(counted), 2)
        self.assertEqual([x["cut"] for x in counted], [None, None])
        self.assertGreater(self.page.js(self.ROWS_CUT), 0, "rows dropped")
        self.assertTrue(all(x["drawn"] and x["text"] for x in counted), counted)

    def test_the_frames(self):
        sc = self.screens()
        caps = os.environ.get("CB2_CAPTURES")
        rows = []
        try:
            for sid in ("s1", "s2", "s3", "s5", "s7", "s8-liberator", "s8-nofit", "s8-ground", "f1", "f2", "f3", "f3-open", "f4", "f5",
                        "f1-bare", "f2-bare"):
                m = sc[sid.replace("-bare", "")]
                regions = BARE if sid.endswith("-bare") else REGION
                for frame, *_ in FRAMES:
                    for bar in (False, True):
                        # the tightest region with the page's own hand-pick bar drawn (in portrait it takes
                        # the 86 px; in landscape the window is made shorter until the view is as high)
                        want = regions[frame][1] - (BAR if bar else 0)
                        self.show(m, bar=bar)
                        got = self.region(self.page, frame, want)
                        self.show(m, bar=bar)
                        time.sleep(0.2)
                        f = self.measure()
                        what = "%s %s%s" % (sid, frame, " bar" if bar else "")
                        rows.append("%-14s %-6s %-4s region %s  toned %d  records %d  more %s  cards %d  objective %s px %s lines  capped %s  whole %s  over %s  past %d"
                                    % (sid, frame, "bar" if bar else "", f["region"], len(f["toned"]), len(f["records"]), f["more"],
                                       len(f["cards"]), f["obj"], f["objLines"], ",".join(f["capped"]) or "-",
                                       f["objWhole"], f["scrolls"] or f["over"], len(f["past"])))
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                        with self.subTest(what):
                            self.assertEqual(got, [regions[frame][0], want], what)
                            self.no_errors()
                            self.assertEqual(self.page.js(T.SMALL_TYPE), [], what)
                            self.assertEqual(f["past"], [], what)
                            self.assertFalse(f["scrolls"] or f["over"], what)
                            if m.get("contract"):
                                if m["contract"]["current"] != O300 or frame == "L-off":
                                    self.assertTrue(f["objWhole"], what)
                                px = OBJ_PX.get(sid.replace("-bare", ""))
                                if px:
                                    self.assertGreaterEqual(f["obj"], px[[x[0] for x in FRAMES].index(frame)], what + ": the design's size")
                                self.assertEqual(f["large"], [], what + ": no text as large as the objective")
                                rec = DESIGN_RECORDS.get(sid)
                                if rec:
                                    self.assertGreaterEqual(len(f["records"]), rec[2 * [x[0] for x in FRAMES].index(frame) + bar],
                                                            what + ": the design's records pane lines")
                                n = pane_sent(m.get("brief")) - len(f["records"]) + ((m.get("brief") or {}).get("expect_more") or 0)
                                if f["records"]:
                                    self.assertEqual(f["more"], "+%d more" % n if n else None, what + ": the pane's +N more")
                            self.assertEqual(f["emptyRef"], 0, what + ": no empty side column drawn")
                            if m.get("contract"):
                                self.assertEqual(len(f["toned"]), toned_sent(m.get("brief")), what + ": every toned line drawn")
                                self.assertEqual(len(f["band"]), toned_sent(m.get("brief")), what + ": all in the band")
                            else:                   # a card's toned lines never give way (f4: 5 of 5)
                                self.assertEqual(len(f["toned"]), sum(bool(c[k]) for c in m["after"] for k in
                                                                      ("group_tone", "site_tone", "site_own_tone", "harm_tone")), what)
                            if sid in ("s3", "f4"):
                                self.assertEqual(len(f["cards"]), 3, what + ": 3 of 3 cards")
        finally:
            out = os.environ.get("CB2_MEASURED")
            if out:
                Path(out).write_text("\n".join(rows) + "\n", encoding="utf-8")


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class OldAndNewMeetInTheBrowser(unittest.TestCase):
    """Old and new meet (stage CB2 part A, item 6): a model with CB1's seven keys taken out draws Combat
    exactly as main's page draws it (main's app.js and style.css at BASE, read from git and served to a
    second page through the Fetch domain), on a screen whose objective is its largest text there too, so
    that PG-15's cap moves nothing."""

    @classmethod
    def setUpClass(cls):
        cls.old_js, cls.old_css = git_blob("dashboard/web/app.js"), git_blob("dashboard/web/style.css")
        if not cls.old_js or not cls.old_css:
            raise unittest.SkipTest("no git with commit %s at hand: main's page cannot be read" % BASE)
        import test_views_combat as TVC
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        ref = TVC.tables(holder)
        m = TVC.combat(TVC.aboard(TVC.held(ref).objective(TVC.B, TVT.WORK)).st, on_foot=False)
        m["law"] = {"jurisdiction": "UEE jurisdiction", "marks": LAW_MARKS}
        m["tally"] = dict(m["tally"], destroyed=2, lost=1)
        for k in ("brief", "after", "after_more", "after_est_from"):
            del m[k]
        del m["tally"]["recent"]
        del m["ship"]["fit"]
        cls.ship_old = m
        f = TVC.combat(TVC.held(ref, "Gang_Eliminate_Agree", "foot").objective(TVC.B, TVT.WORK).st, on_foot=True)
        f["health"], f["ship_left"] = "Injured: bleeding, left arm", {"name": "Origin M80", "where": None, "when": "4:31 PM"}
        f["law"] = {"jurisdiction": "UEE jurisdiction", "marks": LAW_MARKS}
        for k in ("brief", "after", "after_more", "after_est_from"):
            del f[k]
        cls.foot_old = f
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN)   # the controls drawn (T673)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.new = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED))
        cls.addClassCleanup(cls.new.close)
        cls.old = cls.edge.new_page("about:blank", before=(T.GUARD, T.TRK_FEED))
        cls.addClassCleanup(cls.old.close)
        cls.serve_main(cls.old, cls.scene.url)
        for p in (cls.new, cls.old):
            if not p.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
                raise AssertionError("the page drew nothing")

    @classmethod
    def serve_main(cls, p, url):
        """Open `url` in `p` with main's app.js and style.css in place of the tree's."""
        p.wait("document.readyState === 'complete'", 10)
        p.call("Fetch.enable", {"patterns": [{"urlPattern": "*/app.js*"}, {"urlPattern": "*/style.css*"}]})
        p.call("Page.navigate", {"url": url})
        served, end = set(), time.monotonic() + 20
        while len(served) < 2 and time.monotonic() < end:
            p.pump(0.1)
            for ev in p.take_events("Fetch.requestPaused"):
                url = ev["params"]["request"]["url"]
                body, kind = (cls.old_js, "text/javascript") if "/app.js" in url else (cls.old_css, "text/css")
                p.call("Fetch.fulfillRequest", {"requestId": ev["params"]["requestId"], "responseCode": 200,
                                                "body": base64.b64encode(body).decode(),
                                                "responseHeaders": [{"name": "Content-Type", "value": kind + "; charset=utf-8"}]})
                served.add("js" if "/app.js" in url else "css")
        p.call("Fetch.disable")
        if served != {"js", "css"}:
            raise AssertionError("main's files were not served: %s" % sorted(served))
        # T673: since T658 stage S3 (3054f9f) the tree's index.html wraps #feed in the bottom row (#botrow,
        # `display: contents` by the tree's style.css, with #stats in it). BASE's style.css does not know the
        # row, so it would be a grid item of its own and move the view: the feed goes back where BASE's
        # index.html had it.
        p.wait("document.readyState === 'complete'", 10)
        if not p.js(T.OLD_PAGE_ROW):
            raise AssertionError("the old page has no #feed")

    def drawing(self, p, model, frame):
        p.call("Page.bringToFront")             # a page behind the other one is not painted
        CombatRecordsInTheBrowser.region(p, frame, REGION[frame][1])
        p.js("window.__trk.show('combat', %s, null)" % json.dumps(model))
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--combat'", 10))
        time.sleep(0.4)
        drawn = p.js(DRAWING)
        # the lead's ruling (Dec 8, option a): Combat's counted objective lines carry a level of their own
        # (1.9); in these frames no row is cut, so the level is all that differs
        return [x.replace(" data-cut=1.9", "") if "obj--cut" in x else x for x in drawn], p.js(T.LARGEST)

    def test_old_models_draw_as_main(self):
        # the second page runs main's sheet (no rule of the band), the first the tree's
        has_band = ("Array.from(document.styleSheets).some((s) => Array.from(s.cssRules)"
                    ".some((r) => (r.cssText || '').includes('.cwarn')))")
        self.assertTrue(self.new.js(has_band))
        self.assertFalse(self.old.js(has_band))
        for name, model in (("ship", self.ship_old), ("foot", self.foot_old)):
            for frame in ("P-on", "P-off", "L-off"):
                with self.subTest(name, frame=frame):
                    new, big_new = self.drawing(self.new, model, frame)
                    old, big_old = self.drawing(self.old, model, frame)
                    self.assertTrue(any("obj--now" in x for x in old), "main drew the objective")
                    self.assertIn("obj", big_old["in"], "main's largest text is the objective's")
                    self.assertEqual(new, old)
                    self.assertEqual(self.new.js("document.querySelectorAll('#view-host [data-capped]').length"), 0)


if __name__ == "__main__":
    unittest.main()
