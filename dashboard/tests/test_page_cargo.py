"""Cargo with contracts on the page (stage CG2 part A1; DECISIONS VW-41, PG-19; rulings
U98 to U104, U115).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the
harness), on one service on run_a.log whose Cargo and Travel views are fed models made in-process by
`views` (test_views_cargo's invented session and tables, the tracker's pattern: test_page_browser's
`TRK_FEED` and `window.__trk.show`), with the design's invented words put into the models' keys:

- the hero: Still to deliver from `manifest.left` ("at least" exactly by `left.at_least`, `left.text`
  alone where `left.scu` is null, absent with `left` null), "In all" with `total.text`, and the
  manifest's own grid in the place of the top-level one (U98), toned exactly when its `tone` is "warn";
  `contract_total` drawn nowhere while a manifest is; the top-level grid and "Contract" with none;
- the manifest: places in the model's order, "?" for a null place, the stops' figures as sent, the
  contract tag exactly from two contracts, the stop marked as under way the one whose `state` is "now",
  the notes as sent but the `no_pickup` line while `pickup` stands and one contract is held;
- the record: its line and one line per order, `orders_line` nowhere;
- the fit: "+N more" is the stops not drawn and `manifest.more` together; the card's title gives way
  last, on Cargo only (PG-19), and keeps no level on Combat's and Mission's card;
- the frames: every A1 screen in the four frames, the hand-pick bar off and on, at the design's
  regions: nothing scrolls, nothing past the view, no text under 18 px, no figure, "at least" or "?"
  cut, the current objective, the stop under way and the grid's line in sight, a toned line drawn in
  every frame, and the design's counts (`st`, `th`) met from below; `rec` and `nt` written to the log;
- Travel's "Your stops there" (`stops_there`) in the four frames;
- old and new meet: a model with the new keys taken out draws Cargo and Travel as main did, compared
  with main's own page (its app.js and style.css read from git at BASE, served through the DevTools
  protocol's Fetch domain), and its drawn text with a literal pinned from main's page.

With `CG2_CAPTURES` naming a folder, the frames tests write every screen's capture there under the
design's names (`<id>_<frame>[_bar].png`); with `CG2_MEASURED` naming a file, the measured counts.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_cargo.py"`."""
import base64
import copy
import json
import os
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
BASE = "2ef88de"                      # main when stage CG2 part A1 began (CG1a's and CG1b's models on it)
FRAMES = (("P-on", 1080, 1920, "on"), ("P-off", 1080, 1920, "off"), ("L-on", 1920, 1080, "on"), ("L-off", 1920, 1080, "off"))
REGION = {"P-on": (1080, 1006), "P-off": (1080, 1486), "L-on": (1140, 838), "L-off": (1920, 838)}   # in a seat
BAR = 86                              # px the hand-pick bar takes from the region
NEW = ("manifest", "brief", "pickup")
CG1B = ("goods", "goods_from", "goods_line", "buy_here", "trades")

# ---------------------------------------------------------------------------------- the design's words
# (the design's H1 to H8; every name and figure invented)
RMC = "Recycled Material Composite"
PL40 = "Example Deep Space Mining Outpost Seven A"
CAPT = "From the game's records"


def S(kind, what, done, scu, contract, state, text=None):
    """A manifest stop in CG1a's shape (`views._manifest`)."""
    if text is None and scu is not None:
        text = "%s %s of %s SCU" % (what, done, scu) if what else "%s of %s SCU" % (done, scu)
    return {"kind": kind, "what": what, "scu": scu, "done": done if scu is not None else None, "text": text,
            "contract": contract, "state": state}


def PL(place, stops, here=False):
    return {"place": place, "here": here, "stops": stops}


def tot(n, al=False):
    return {"scu": n, "at_least": al, "text": ("at least %s SCU" % n) if al else ("%s SCU" % n)} if n else {"scu": None, "at_least": True, "text": "?"}


def lft(n, al=False):
    return ({"scu": n, "at_least": al, "text": ("at least " if al else "") + "%s SCU still to deliver" % n} if n
            else {"scu": None, "at_least": True, "text": "?"})


def GR(sub, tone=None, title="Drake Golem OX grid", big="64"):
    fits = None if sub in ("?", "cargo grid") else tone is None
    return {"title": title, "big": big, "unit": "SCU", "sub": sub, "fits": fits, "tone": tone}


def N(kind, text):
    return {"kind": kind, "text": text}


def M(places, contracts=1, total=None, left=None, grid=None, notes=(), more=0, **counts):
    m = {"contracts": contracts, "places": places, "total": total, "left": left, "grid": grid, "no_stops": 0, "short": 0,
         "unsized": 0, "no_pickup": 0, "notes": list(notes), "more": more}
    m.update(counts)
    return m


def BR(line, orders, more=0):
    return {"caption": CAPT, "lines": [{"kind": "route", "text": line.split(" · ")[0], "tone": None}], "line": line,
            "orders": [{"what": w, "text": t, "box": b} for w, t, b in orders], "orders_more": more,
            "orders_line": "ORDERS LINE NOT DRAWN"}


O300 = ("Deliver 2,816 SCU of Recycled Material Composite from Example Deep Space Mining Outpost Seven A to Example Station "
        "in boxes of up to 32 SCU, then report to the hauler's office at Example City before the window closes")
BR1 = BR("Planetary · Small · boxes up to 4 SCU · 2 drops · partial pay from 26%", [("Quartz", "24 SCU", None)])
BR2 = BR("Interstellar · Bulk · boxes up to 16 SCU · 3 drops · partial pay from 26%", [("Titanium", "34 SCU", "boxes up to 16 SCU")])
BR6 = BR("Interstellar · Extra small · boxes up to 32 SCU · 5 drops · 4 pickups · partial pay from 26%",
         [(RMC, "2,816 to 4,608 SCU", "boxes up to 32 SCU"), ("Titanium", "96 SCU", "boxes up to 16 SCU"),
          ("Hydrogen", "8 to 24 SCU", "boxes up to 2 SCU"), ("Quartz", "48 SCU or more", "boxes up to 8 SCU"),
          ("Agricium", "24 SCU", None), ("Gold", "8 SCU", None), ("Laranite", "64 SCU", "boxes up to 32 SCU"),
          ("Quantanium", "32 SCU", "boxes up to 4 SCU")], 2)
NP = lambda n: N("no_pickup", "%d contract%s no pickup in the log" % (n, " has" if n == 1 else "s have"))   # noqa: E731
H1M = M([PL("Example City", [S("dropoff", "Quartz", "0", "8", 1, "now")]), PL("Example Station", [S("dropoff", "Quartz", "0", "16", 1, "open")])],
        total=tot("24"), left=lft("24"), grid=GR("room to spare"), notes=[NP(1)], no_pickup=1)
H2M = M([PL("Example Station", [S("dropoff", "Titanium", "0", "12", 1, "now"), S("dropoff", "Hydrogen", "6", "6", 2, "done")], here=True),
         PL("Example City", [S("dropoff", "Titanium", "0", "16", 1, "open")]),
         PL(PL40, [S("dropoff", "Hydrogen", "0", "12", 2, "open")]),
         PL("Example Outpost Delta", [S("dropoff", "Titanium", "2", "6", 1, "failed"), S("dropoff", "Hydrogen", "0", "6", 2, "open")]),
         PL("Example Mining Outpost", [S("pickup", "Hydrogen", "18", "18", 2, "done"), S("pickup", "Hydrogen", "6", "6", 2, "done")])],
        3, tot("58", True), lft("46", True), GR("?"), [N("no_stops", "1 contract has no stop in the log yet"), NP(2)], no_stops=1, no_pickup=2)
H3P = [PL("Example City", [S("dropoff", "Quartz", "0", "24", 1, "now")]), PL("Example Station", [S("dropoff", "Titanium", "0", "32", 2, "open")]),
       PL("Example Outpost Delta", [S("dropoff", "Hydrogen", "0", "16", 3, "open")])]
H3A = M(H3P, 3, tot("72"), lft("72"), GR("8 SCU more than the grid", "warn"), [NP(3)], no_pickup=3)
H3B = M([PL("Example Station", [S("dropoff", "Titanium", "0", "32", 2, "now")], here=True),
         PL("Example Outpost Delta", [S("dropoff", "Hydrogen", "0", "16", 3, "open")]),
         PL("Example City", [S("dropoff", "Quartz", "24", "24", 1, "done")])], 3, tot("72"), lft("48"), GR("room to spare"), [NP(3)], no_pickup=3)
H3C = M(H3P[:2] + [PL("Example Outpost Delta", [S("dropoff", "Hydrogen", "0", "14", 3, "open")])], 4, tot("70", True), lft("70", True),
        GR("at least 6 SCU more than the grid", "warn"), [N("no_stops", "1 contract has no stop in the log yet"), NP(4)], no_stops=1, no_pickup=4)
H4M = M([PL("Example Station", [S("dropoff", "Data Probe", None, None, 1, "now", "Data Probe")]),
         PL("Example Mining Outpost", [S("pickup", "Data Probe", None, None, 1, "done", "Data Probe")])], grid=GR("cargo grid"))
H6M = M([PL(PL40, [S("pickup", RMC, "2,816", "2,816", 12, "done"), S("dropoff", RMC, "1,024", "2,816", 12, "now"),
                   S("dropoff", "Titanium", "0", "96", 3, "open")], here=True),
         PL("Example Station", [S("dropoff", RMC, "0", "128", 1, "open"), S("dropoff", "Hydrogen", "0", "64", 4, "open")]),
         PL("Example City", [S("dropoff", "Quartz", "0", "48", 2, "open"), S("dropoff", "Titanium", "0", "32", 3, "open")]),
         PL("Example Outpost Delta", [S("dropoff", "Hydrogen", "0", "32", 4, "open"), S("dropoff", "Quartz", "0", "16", 2, "open")]),
         PL("Example Mining Outpost", [S("dropoff", "Agricium", "0", "24", 5, "open"), S("dropoff", "Gold", "0", "8", 6, "open")]),
         PL("Example Moon Outpost Gamma", [S("dropoff", "Laranite", "0", "64", 7, "open")]),
         PL("Example Refinery Station", [S("dropoff", "Quantanium", "0", "32", 8, "open"), S("dropoff", "Gold", "0", "8", 6, "failed")]),
         PL("Example Trade Hub", [S("pickup", "Titanium", "96", "96", 3, "done"), S("pickup", "Quartz", "64", "64", 2, "done")])],
        30, tot("3,488", True), lft("2,456", True), GR("at least 2,056 SCU more than the grid", "warn", "Anvil Liberator grid", "400"),
        [N("no_stops", "17 contracts have no stop in the log yet"), NP(27)], more=4, no_stops=17, no_pickup=27)
H7M = M([], 1, tot(None), lft(None), GR("?"), [N("no_stops", "1 contract has no stop in the log yet"), NP(1)], no_stops=1, no_pickup=1)
H8M = M([PL("Example City", [S("dropoff", "Titanium", "0", "16", 1, "now"), S("dropoff", "Quartz", "0", "128", 14, "open")]),
         PL(None, [S("pickup", None, None, None, 2, "open", None), S("dropoff", "Hydrogen", "0", "96", 2, "open")]),
         PL("Example Station", [S("dropoff", None, None, None, 3, "open", "0 of 12 boxes"), S("dropoff", "Hydrogen", "0", "160", 4, "open")]),
         PL(PL40, [S("dropoff", "Laranite", "0", "64", 5, "open"), S("dropoff", "Titanium", "0", "32", 5, "open")]),
         PL("Example Outpost Delta", [S("dropoff", "Agricium", "0", "192", 6, "open"), S("dropoff", "Gold", "0", "32", 7, "open")]),
         PL("Example Mining Outpost", [S("dropoff", "Quantanium", "0", "256", 8, "open"), S("dropoff", "Beryl", "0", "48", 9, "open")]),
         PL("Example Refinery Station", [S("dropoff", "Copper", "0", "144", 10, "open"), S("dropoff", "Iron", "0", "112", 11, "open")]),
         PL("Example Trade Hub", [S("dropoff", RMC, "0", "80", 12, "open"), S("dropoff", "Quartz", "0", "80", 13, "open")])],
        14, tot("1,440", True), lft("1,440", True), GR("at least 1,376 SCU more than the grid", "warn"),
        [N("short", "12 contracts show fewer drops in the log than their records give"),
         N("unsized", "1 contract has a drop-off whose SCU is not known"), NP(13)], short=12, unsized=1, no_pickup=13)
PICKUP = {"text": "Pickup: ?"}
CTL = {"title": "Pilot seat · Landing and loading", "items": [
    {"where": w, "what": x, "status": None} for w, x in (
        ("Toggle A up / down", "Open up the ship · Seal the ship"), ("Gear lever up / down", "Landing gear up · down"),
        ("Right Module switch", "VTOL on · off · Spacebrake"), ("ALT key", "Request landing"), ("AP key", "Autoland"),
        ("NAV key", "Cycle master mode"), ("SPD key", "Engage quantum drive"), ("HDG key", "Map"))]}

# the design's counts drawn, [P-on, P-on bar, P-off, P-off bar, L-on, L-on bar, L-off, L-off bar] (THE DESIGN's table)
DESIGN_ST = {"h1": [2] * 8, "h2": [4, 4, 8, 6, 3, 3, 3, 2], "h3-before": [3] * 8, "h3-after": [3, 3, 3, 3, 2, 2, 2, 2],
             "h3-atleast": [3] * 8, "h4": [2] * 8, "h5": [2] * 8, "h6": [6, 6, 10, 9, 4, 4, 5, 4], "h7": [0] * 8,
             "h8": [7, 6, 10, 10, 4, 4, 4, 4]}
DESIGN_REC = {"h1": [2, 2, 2, 2, 1, 1, 1, 0], "h2": [0] * 8, "h3-before": [1, 0, 2, 2, 0, 0, 0, 0], "h3-after": [1, 0, 2, 2, 0, 0, 0, 0],
              "h3-atleast": [0, 0, 2, 2, 0, 0, 0, 0], "h4": [2, 2, 2, 2, 2, 2, 2, 0], "h5": [0] * 8, "h6": [0] * 8, "h7": [2] * 8, "h8": [0] * 8}
DESIGN_NT = {"h2": [0, 1, 2, 2, 2, 0, 1, 2], "h3-before": [1, 1, 1, 1, 0, 0, 0, 0], "h3-after": [1, 1, 1, 1, 1, 1, 1, 1],
             "h3-atleast": [2, 1, 2, 2, 2, 0, 0, 0], "h6": [2, 0, 1, 0, 2, 0, 0, 0], "h7": [1] * 8, "h8": [0, 0, 1, 0, 1, 0, 2, 0]}
DESIGN_TH = {"v1": [2] * 8, "v2": [2, 0, 2, 2, 0, 0, 0, 0]}
STOPS_THERE = [{"kind": "dropoffs", "text": "2 drop-offs here: 20 SCU"}, {"kind": "pickups", "text": "1 pickup here: Data Probe"}]

# ---------------------------------------------------------------------------------- the page's probes
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const inner = { left: vr.left + parseFloat(cs.paddingLeft), right: vr.right - parseFloat(cs.paddingRight) };
  const inView = (n) => { if (!drawn(n)) return false; const b = n.getBoundingClientRect(); return b.top >= vr.top - 0.5 && b.bottom <= vr.bottom + 0.5; };
  const past = [];
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5))
      past.push((el.className && el.className.baseVal === undefined ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30));
  }
  // a figure, a day, "at least" or a "?" is never cut: drawn whole in its own box
  const cutFigs = [];
  for (const el of host.querySelectorAll(".stop__scu, .fig__num, .fig__unit, .fig__al, .cman__name--q, .cman__k > *")) {
    if (!drawn(el)) continue;
    // its own text wider than its box, or its box past an ancestor that clips (an ellipsis, a clamp, a hidden overflow)
    let cutAt = el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1;
    const b = el.getBoundingClientRect();
    for (let a = el.parentElement; a && !cutAt && a !== host; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX === "visible" && s.overflowY === "visible") continue;
      const r = a.getBoundingClientRect();
      cutAt = b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5;
    }
    if (cutAt) cutFigs.push(el.className + ": " + el.textContent);
  }
  const texts = (sel) => Array.from(host.querySelectorAll(sel)).filter(drawn).map((n) => n.textContent.trim());
  const obj = host.querySelector(".obj--now .obj__t"), now = host.querySelector(".cman__stop--now");
  const grid = host.querySelector(".fig--grid .fig__sub"), title = host.querySelector(".contract__title");
  const more = host.querySelector(".cman__more");
  return {
    region: [Math.round(vr.width), Math.round(vr.height)], past: past, cutFigs: cutFigs,
    scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1, over: v.classList.contains("is-over"),
    obj: obj ? inView(obj) : null, objWhole: drawn(obj) ? obj.dataset.cutText === undefined : null,
    now: now ? inView(now) : null, grid: grid ? inView(grid) : null, title: title ? drawn(title) : null,
    st: host.querySelectorAll(".cman__stop").length, stDrawn: texts(".cman__stop").length,
    rec: texts(".cg-rec .cbr__list > .cln").length, nt: texts(".cman__notes > .cln").length,
    th: texts(".cg-there .hlist > li").length, toned: texts(".cln--warn"),
    more: drawn(more) && !more.hidden ? more.textContent : null
  };
})()
"""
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
WORDS = r"""
Array.from(document.querySelectorAll(%s)).filter((n) => n.getClientRects().length && !n.closest('.is-cut')).map((n) => {
  const w = document.createTreeWalker(n, NodeFilter.SHOW_TEXT), s = [];
  while (w.nextNode()) if (!w.currentNode.parentElement.closest('.is-cut')) s.push(w.currentNode.textContent);
  return s.join(' ').replace(/\s+/g, ' ').trim();
})
"""
TEXT = "Array.from(document.querySelectorAll('#view-host .blk')).filter((n) => n.getClientRects().length).map((n) => n.innerText.replace(/\\s+/g, ' ').trim())"


def git_blob(path):
    """The file `path` (from the repo root) at BASE, or None when no git or no such commit is at hand."""
    try:
        r = subprocess.run(["git", "show", "%s:%s" % (BASE, path)], cwd=str(HERE), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def base_models(holder):
    """Cargo's and Travel's models of test_views_cargo's one haul, made by `views` over invented tables."""
    import test_catalogs as TC
    import test_views_cargo as TVC
    from scdash import views
    t = TC.Tables(briefs=TC.briefs_doc())
    holder.addCleanup(t.cleanup)
    p = TVC.one_haul(t.ref())
    ctx = TVC.ctx_of(p.st)
    cargo, travel = views.cargo_view(ctx), views.travel_view(TVC.ctx_of(p.st))
    assert cargo["contract"] and cargo["manifest"], "the base model"
    cargo["controls"] = copy.deepcopy(CTL)               # the design's controls block (no seat in the invented session)
    travel["controls"] = copy.deepcopy(CTL)
    return cargo, travel


def card(m, title, objs, giver="Covalex Shipping", kind="Hauling", pay="18,250 aUEC", line=None, count="Objective 1 of 2"):
    c = m["contract"]
    c.update(title=title, giver=giver, kind_name=kind, line=line, count=count, progress=None, before=0, after=0,
             objectives=[{"text": x, "state": s, "optional": False, "stop": None} for s, x in objs])
    c["current"] = next((x for s, x in objs if s == "now"), None)
    c["payout"] = dict(c.get("payout") or {}, pay=pay)


def screens(base):
    def cargo(title, objs, stop, man, brief, pickup=PICKUP, **kw):
        m = copy.deepcopy(base)
        card(m, title, objs, **kw)
        m.update(this_stop=stop, manifest=copy.deepcopy(man), brief=copy.deepcopy(brief), pickup=pickup, head="Hauling · " + title,
                 goods=[], trades=None, buy_here=None, trade=None, earned=None, keys=None)
        return m

    def st(big, sub, here=False, unit="SCU off"):
        return {"big": big, "unit": unit, "kind": "dropoff", "here": here, "sub": sub, "verified": False}
    c1 = ("Haul 24 SCU of Quartz to two stops", [("now", "Deliver 8 SCU of Quartz to Example City"), ("later", "Deliver 16 SCU of Quartz to Example Station")])
    h1 = cargo(*c1, st("8", "Quartz, at Example City"), H1M, BR1)
    c3 = ("Haul Quartz to Example City", [("now", "Deliver 24 SCU of Quartz to Example City")])
    s3 = st("24", "Quartz, at Example City")
    return {
        "h1": h1,
        "h2": cargo("Haul Titanium to three stops", [("failed", "Deliver 6 SCU of Titanium to Example Outpost Delta"),
                                                     ("now", "Deliver 12 SCU of Titanium to Example Station"),
                                                     ("later", "Deliver 16 SCU of Titanium to Example City")],
                    st("12", "Titanium, at Example Station", True), H2M, BR2, line="Contract 1 of 3 · pinned", pay="est. 41,500 aUEC",
                    count="Objective 2 of 3"),
        "h3-before": cargo(*c3, s3, H3A, BR1, line="Contract 1 of 3", count="Objective 1 of 1"),
        "h3-after": cargo("Haul Titanium to Example Station", [("now", "Deliver 32 SCU of Titanium to Example Station")],
                          st("32", "Titanium, at Example Station", True), H3B, BR2, line="Contract 2 of 3", count="Objective 1 of 1"),
        "h3-atleast": cargo(*c3, s3, H3C, BR1, line="Contract 1 of 4", count="Objective 1 of 1"),
        "h4": cargo("Deliver a Data Probe to Example Station", [("done", "Pick up the Data Probe at Example Mining Outpost"),
                                                                ("now", "Deliver the Data Probe to Example Station")],
                    st("Data Probe", "at Example Station", unit="to drop off"), H4M,
                    {"caption": CAPT, "lines": [], "line": "Extra small · 1 drop", "orders": [{"what": None, "text": "3 items", "box": None}],
                     "orders_more": 0, "orders_line": "3 items"}, pickup=None, giver="FTL Courier", kind="Delivery", pay="9,750 aUEC",
                    count="Objective 2 of 2"),
        "h5": dict(copy.deepcopy(h1), brief=None),
        "h6": cargo("Haul Recycled Material Composite across Stanton, Pyro and Nyx for the Example Freight Consortium",
                    [("done", "Pick up Recycled Material Composite at Example Deep Space Mining Outpost Seven A"), ("now", O300),
                     ("later", "Report to the hauler's office")], st("1,792", RMC + ", at " + PL40, True), H6M, BR6, pickup=None,
                    giver="Highpoint Wilderness Specialists", pay="est. 1,234,500 aUEC", line="Contract 12 of 30 · pinned",
                    count="Objective 2 of 14"),
        "h7": cargo("Haul Titanium to Example City", [], None, H7M, BR1, count=""),
        "h8": cargo("Haul Titanium to Example City", [("now", "Deliver 16 SCU of Titanium to Example City")], st("16", "Titanium, at Example City"),
                    H8M, BR2, line="Contract 1 of 14", count="Objective 1 of 1"),
    }


def travel_screens(base):
    v1 = copy.deepcopy(base)
    v1.update(dest={"short": "Example Station", "name": "Example Station", "code": "EX_STATION", "sub": "Example Moon · Stanton"},
              since_ms=None, legs=[], run=None, arrive=["Titanium: 10% of rocks here", "Refinery: Laranite +3%, Titanium -2% (Oct 24)"],
              arrive_parts=None, arrive_from="place", stops_there=copy.deepcopy(STOPS_THERE), goods_there=[])
    v2 = copy.deepcopy(v1)
    v2.update(run="Run C, leg 2 of 3", arrive_from="plan",
              legs=[{"place": "Example City", "gm": None, "why": "Pick up the Titanium", "state": "done"},
                    {"place": "Example Station", "gm": "18", "why": "Drop off the Titanium", "state": "now"},
                    {"place": "Example Outpost Delta", "gm": "22", "why": "Sell the rest", "state": "later"}],
              arrive=["Land at the pad ATC assigns", "Hand over the Titanium at the cargo deck", "Sell the Quartz at the trade terminal",
                      "Refuel and restock", "Check the refinery order", "Take off for Example Outpost Delta"])
    return {"v1": v1, "v2": v2}


def region(page, frame, want):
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


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CargoContractsInTheBrowser(unittest.TestCase):
    """Cargo's contract blocks (stage CG2 part A1): the design's H and V screens from models made in-process."""

    @classmethod
    def setUpClass(cls):
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cls.cargo, cls.travel = base_models(holder)
        cls.sc = screens(cls.cargo)
        cls.tv = travel_screens(cls.travel)
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN)   # the controls drawn (T673)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    PICKED = r"""
    (async (view, m) => { const g = window.__trk; await g.show(view, m, null); const e = g.edit;
      g.edit = (p) => { p = e(p); if (p.board) p.board.view = Object.assign({}, p.board.view, { picked: true, auto: "now" }); return p; };
      g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
      await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); })(%s, %s)
    """

    def show(self, model, view="cargo", bar=False):
        if bar:
            self.page.js(self.PICKED % (json.dumps(view), json.dumps(model)))
        else:
            self.page.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(model)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        self.page.js("window.__trk.errs = []")
        time.sleep(0.25)

    def text(self, sel):
        """The drawn elements' words, each text node apart (as the eye reads them), in the model's case."""
        return self.page.js(WORDS % json.dumps("#view-host " + sel))

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def setUp(self):
        region(self.page, "P-off", 3000)        # roomy: nothing gives way for want of room in the state checks

    # --- the hero
    def test_the_grid_is_the_manifest_s_and_toned_by_its_key(self):
        for sid in ("h1", "h2", "h3-before", "h3-after", "h3-atleast", "h6", "h8"):
            m = self.sc[sid]
            g = m["manifest"]["grid"]
            for tone in (g["tone"], None):
                with self.subTest(sid, tone=tone):
                    mm = copy.deepcopy(m)
                    mm["manifest"]["grid"]["tone"] = tone
                    mm["grid"] = {"title": "TOP GRID", "big": "999", "unit": "SCU", "sub": "TOP SUB"}
                    mm["contract_total"] = {"big": "777", "unit": "SCU", "sub": "in 9 stops"}
                    self.show(mm)
                    self.no_errors()
                    self.assertEqual(self.text(".fig--grid > .cap"), [g["title"]])
                    self.assertEqual(self.text(".fig--grid .fig__sub"), [g["sub"]])
                    self.assertEqual(self.text(".cln--warn"), [g["sub"]] if tone == "warn" else [])
                    page = " ".join(self.page.js(TEXT))
                    for word in ("TOP GRID", "999", "TOP SUB", "777", "in 9 stops"):
                        self.assertNotIn(word, page, "the top-level grid and contract_total are not drawn with a manifest")
                    self.assertNotIn("Contract", self.text(".act__hero .fig > .cap"))
        # with no manifest the hero is main's: the top-level grid and "Contract"
        m = copy.deepcopy(self.sc["h1"])
        m["manifest"] = None
        self.show(m)
        self.assertEqual(self.text(".fig > .cap")[1:], ["Contract", self.cargo["grid"]["title"]])
        self.assertEqual(self.text(".cln--warn"), [])

    def test_still_to_deliver(self):
        m = copy.deepcopy(self.sc["h2"])
        self.show(m)
        self.assertEqual(self.text(".fig--left"), ["Still to deliver at least 46 SCU In all at least 58 SCU"])
        m["manifest"]["left"]["at_least"] = False                 # the texts unchanged: "at least" only by the flag
        self.show(m)
        self.assertEqual(self.text(".fig--left .fig__line"), ["46 SCU"])
        self.assertEqual(self.text(".fig__al"), [])
        m["manifest"]["left"] = {"scu": None, "at_least": True, "text": "?"}
        self.show(m)
        self.assertEqual(self.text(".fig--left .fig__line"), ["?"])
        self.assertEqual(self.text(".fig--left .fig__unit"), [])
        m["manifest"]["left"] = None
        self.show(m)
        self.assertEqual(self.text(".fig--left"), [])
        self.assertEqual(len(self.text(".act__hero .fig")), 2)

    # --- the manifest
    def test_the_manifest_draws_the_model_s_words(self):
        self.show(self.sc["h2"])
        self.no_errors()
        self.assertEqual(self.text(".cman > .cap"), ["Stops by place"])
        self.assertEqual(self.text(".cman__pickup"), ["Pickup: ?"])
        self.assertEqual(self.text(".cman__p"), ["Example Station you are here", "Example City", PL40, "Example Outpost Delta", "Example Mining Outpost"])
        self.assertEqual(self.text(".cman__stop")[:2], ["Titanium Drop off Contract 1 0/12 SCU", "Hydrogen Drop off Contract 2 6/6 SCU"])
        self.assertEqual(self.text(".cman__stop .stop__scu")[-2:], ["18 SCU", "6 SCU"])          # a pickup's `scu` alone
        self.assertEqual(self.text(".cman__stop--now"), ["Titanium Drop off Contract 1 0/12 SCU"])
        self.assertEqual([self.page.js("document.querySelectorAll('#view-host .cman__stop--%s').length" % s) for s in ("now", "open", "done", "failed")],
                         [1, 3, 3, 1])
        self.assertEqual(self.text(".cman__notes > .cln"), [x["text"] for x in H2M["notes"]])
        # the stop under way is the one whose state is "now", wherever it stands
        m = copy.deepcopy(self.sc["h2"])
        m["manifest"]["places"][0]["stops"][0]["state"] = "open"
        m["manifest"]["places"][2]["stops"][0]["state"] = "now"
        self.show(m)
        self.assertEqual(self.text(".cman__stop--now"), ["Hydrogen Drop off Contract 2 0/12 SCU"])
        # h6: the big figure whole; h8: a null place, a stop with `scu` null, a stop with no text
        self.show(self.sc["h6"])
        self.assertIn("1,024/2,816 SCU", self.text(".cman__stop .stop__scu"))
        self.show(self.sc["h8"])
        self.assertEqual(self.text(".cman__name--q"), ["?"])
        self.assertIn("0 of 12 boxes Drop off Contract 3", self.text(".cman__stop"))
        self.assertIn("Pick up Contract 2", self.text(".cman__stop"))

    def test_the_contract_tag_from_two_contracts(self):
        for n in (1, 2):
            m = copy.deepcopy(self.sc["h1"])
            m["manifest"]["contracts"] = n
            self.show(m)
            self.assertEqual(len(self.text(".cman__c")), 0 if n == 1 else 2, n)

    def test_the_no_pickup_note(self):
        cases = ((1, PICKUP, False), (2, PICKUP, True), (1, None, True))
        for contracts, pickup, drawn in cases:
            with self.subTest(contracts=contracts, pickup=pickup):
                m = copy.deepcopy(self.sc["h1"])
                m["manifest"]["contracts"], m["pickup"] = contracts, pickup
                self.show(m)
                self.assertEqual(self.text(".cman__notes > .cln"), ["1 contract has no pickup in the log"] if drawn else [])
                self.assertEqual(self.text(".cman__pickup"), ["Pickup: ?"] if pickup else [])

    def test_the_record(self):
        self.show(self.sc["h6"])
        self.assertEqual(self.text(".cg-rec > .cap"), [CAPT])
        lines = self.text(".cg-rec .cbr__list > .cln")
        self.assertEqual(lines[0], BR6["line"])
        self.assertEqual(lines[1:3], [RMC + " 2,816 to 4,608 SCU · boxes up to 32 SCU", "Titanium 96 SCU · boxes up to 16 SCU"])
        self.assertEqual(lines[5], "Agricium 24 SCU")
        self.assertEqual(len(lines), 1 + len(BR6["orders"]))
        self.assertEqual(self.text(".cg-rec .cbr__more"), ["+2 more"])
        page = self.page.js("document.getElementById('view-host').innerText")
        self.assertNotIn("ORDERS LINE NOT DRAWN", page)
        self.show(self.sc["h4"])
        self.assertEqual(self.text(".cg-rec .cbr__list > .cln"), ["Extra small · 1 drop", "3 items"])
        self.show(self.sc["h5"])
        self.assertEqual(self.text(".cg-rec"), [])

    def test_the_card_draws_its_objectives_not_the_stops(self):
        self.show(self.sc["h2"])
        self.assertEqual(self.text(".contract .stops"), [])
        self.assertEqual(self.text(".contract .obj--now .obj__t"), ["Deliver 12 SCU of Titanium to Example Station"])
        self.assertEqual(self.page.js("document.querySelector('#view-host .contract__title').dataset.cut"), "1.9")

    def test_more_counts_the_model_s_and_the_fit_s(self):
        m = self.sc["h6"]
        for frame in ("P-on", "L-on"):
            with self.subTest(frame=frame):
                self.show(m, bar=True)
                region(self.page, frame, REGION[frame][1] - BAR)
                self.show(m, bar=True)
                f = self.page.js(MEASURE)
                hidden = f["st"] - f["stDrawn"]
                self.assertGreater(hidden, 0)
                self.assertEqual(f["more"], "+%d more" % (hidden + 4))

    def test_the_title_gives_way_on_cargo_only(self):
        m = self.sc["h6"]
        self.show(m, bar=True)
        region(self.page, "L-on", REGION["L-on"][1] - BAR)
        self.show(m, bar=True)
        f = self.page.js(MEASURE)
        self.assertFalse(f["scrolls"] or f["over"])
        self.assertFalse(f["title"], "the card's title gave way")
        self.assertTrue(f["obj"] and f["now"] and f["grid"], f)
        self.assertEqual(f["toned"], [m["manifest"]["grid"]["sub"]])
        # (guard) the same contract on Combat's and Mission's card: no level on its title
        c = m["contract"]
        for view, model in (("combat", {"view": "combat", "contract": c}), ("mission", {"view": "mission", "contract": c, "go_next": None, "others": None})):
            self.show(model, view=view)
            self.assertIsNone(self.page.js("document.querySelector('#view-host .contract__title').dataset.cut"), view)

    # --- the frames
    def frames(self, ids, models, view, check):
        caps = os.environ.get("CG2_CAPTURES")
        rows = []
        try:
            for sid in ids:
                m = models[sid]
                for k, (frame, *_) in enumerate(FRAMES):
                    for bar in (False, True):
                        want = REGION[frame][1] - (BAR if bar else 0)
                        self.show(m, view=view, bar=bar)
                        got = region(self.page, frame, want)
                        self.show(m, view=view, bar=bar)
                        time.sleep(0.2)
                        f = self.page.js(MEASURE)
                        i = 2 * k + bar
                        what = "%s %s%s" % (sid, frame, " bar" if bar else "")
                        rows.append("%-11s %-6s %-4s st %d/%d  rec %d  nt %d  th %d  title %s  more %s  over %s  past %d"
                                    % (sid, frame, "bar" if bar else "", f["stDrawn"], f["st"], f["rec"], f["nt"], f["th"], f["title"],
                                       f["more"], f["scrolls"] or f["over"], len(f["past"])))
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s.png" % (sid, frame, "_bar" if bar else ""))))
                        with self.subTest(what):
                            self.assertEqual(got, [REGION[frame][0], want], what)
                            self.no_errors()
                            self.assertEqual(self.page.js(T.SMALL_TYPE), [], what)
                            self.assertEqual(f["past"], [], what)
                            self.assertEqual(f["cutFigs"], [], what + ": no figure, 'at least' or '?' cut")
                            self.assertFalse(f["scrolls"] or f["over"], what)
                            check(sid, m, f, i, what)
        finally:
            out = os.environ.get("CG2_MEASURED")
            if out:
                with open(out, "a", encoding="utf-8") as fh:
                    fh.write("\n".join(rows) + "\n")

    def test_the_cargo_frames(self):
        def check(sid, m, f, i, what):
            man = m["manifest"]
            self.assertGreaterEqual(f["stDrawn"], DESIGN_ST[sid][i], what + ": the design's stops")
            g = man["grid"]
            self.assertEqual(f["toned"], [g["sub"]] if g and g["tone"] == "warn" else [], what + ": the toned line drawn")
            if m["this_stop"]:
                self.assertTrue(f["now"], what + ": the stop under way in sight")
            if g:
                self.assertTrue(f["grid"], what + ": the grid's line in sight")
            if m["contract"]["current"]:
                self.assertTrue(f["obj"], what + ": the objective in sight")
                if m["contract"]["current"] != O300 or "L-off" in what:
                    self.assertTrue(f["objWhole"], what)
            if not (sid == "h6" and what.endswith("L-on bar")):
                self.assertTrue(f["title"], what + ": the card's title stands")
            hidden = f["st"] - f["stDrawn"] + (man["more"] or 0)
            self.assertEqual(f["more"], "+%d more" % hidden if hidden else None, what + ": +N more")
        self.frames(("h1", "h2", "h3-before", "h3-after", "h3-atleast", "h4", "h5", "h6", "h7", "h8"), self.sc, "cargo", check)

    def test_the_travel_frames(self):
        def check(sid, m, f, i, what):
            self.assertGreaterEqual(f["th"], DESIGN_TH[sid][i], what + ": Your stops there")
        self.frames(("v1", "v2"), self.tv, "travel", check)

    def test_travel_s_stops_there(self):
        self.show(self.tv["v1"], view="travel")
        self.no_errors()
        self.assertEqual(self.text(".cg-there .hblk__h"), ["Your stops there Example Station"])
        self.assertEqual(self.text(".cg-there .hlist > li"), [x["text"] for x in STOPS_THERE])
        m = copy.deepcopy(self.tv["v1"])
        m["stops_there"] = []
        self.show(m, view="travel")
        self.assertEqual(self.text(".cg-there"), [])


# the drawn text of main's page (BASE) for OLD_CARGO and OLD_TRAVEL in P-off, pinned from main's own page
# (`CG2_PIN=<file>` writes it there from the second page, which runs main's app.js and style.css)
MAIN_TEXT = json.loads(r'''
{
 "cargo": [
  "CARGO Hauling · Haul 24 SCU of Quartz to two stops",
  "THIS STOP 8 SCU off Quartz, at Example City CONTRACT 32 SCU in 2 stops DRAKE GOLEM OX GRID 64 SCU room to spare",
  "FROM Covalex Shipping HAULING 18,250 aUEC Haul 24 SCU of Quartz to two stops 01 DROP OFF Example Station Titanium 0/12 SCU 02 DROP OFF Example Depot Titanium 0/20 SCU OBJECTIVE 1 OF 2 TRADE Bought 64 SCU of Titanium for 454,400 aUEC at Example Mining Outpost EARNED THIS SESSION +46,250 aUEC",
  "PILOT SEAT · LANDING AND LOADING Toggle A up / down OPEN UP THE SHIP · SEAL THE SHIP Gear lever up / down LANDING GEAR UP · DOWN Right Module switch VTOL ON · OFF · SPACEBRAKE ALT key REQUEST LANDING AP key AUTOLAND NAV key CYCLE MASTER MODE SPD key ENGAGE QUANTUM DRIVE HDG key MAP"
 ],
 "travel": [
  "HEADING TO Example Station Example Moon · Stanton",
  "RUN C, LEG 2 OF 3 Example City Pick up the Titanium Example Station · 18 Gm Drop off the Titanium Example Outpost Delta · 22 Gm Sell the rest ON ARRIVAL Land at the pad ATC assigns Hand over the Titanium at the cargo deck Sell the Quartz at the trade terminal Refuel and restock Check the refinery order Take off for Example Outpost Delta",
  "PILOT SEAT · LANDING AND LOADING Toggle A up / down OPEN UP THE SHIP · SEAL THE SHIP Gear lever up / down LANDING GEAR UP · DOWN Right Module switch VTOL ON · OFF · SPACEBRAKE ALT key REQUEST LANDING AP key AUTOLAND NAV key CYCLE MASTER MODE SPD key ENGAGE QUANTUM DRIVE HDG key MAP"
 ]
}
''')


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class OldAndNewMeetInTheBrowser(unittest.TestCase):
    """Against an older service (no `manifest`, `brief`, `pickup`, `stops_there`), Cargo and Travel draw
    exactly as main's page draws them (main's app.js and style.css at BASE, read from git and served to a
    second page through the Fetch domain), and their text is main's pinned literal."""

    @classmethod
    def setUpClass(cls):
        cls.old_js, cls.old_css = git_blob("dashboard/web/app.js"), git_blob("dashboard/web/style.css")
        if not cls.old_js or not cls.old_css:
            raise unittest.SkipTest("no git with commit %s at hand: main's page cannot be read" % BASE)
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cargo, travel = base_models(holder)
        h1 = screens(cargo)["h1"]
        for k in NEW + CG1B:
            h1.pop(k, None)
        h1["trade"] = {"bought": "Bought 64 SCU of Titanium for 454,400 aUEC at Example Mining Outpost", "sell": None}
        h1["earned"] = {"big": "+46,250", "unit": "aUEC"}
        v2 = travel_screens(travel)["v2"]
        for k in ("stops_there", "goods_there"):
            v2.pop(k)
        cls.models = {"cargo": h1, "travel": v2}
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
                u = ev["params"]["request"]["url"]
                body, kind = (cls.old_js, "text/javascript") if "/app.js" in u else (cls.old_css, "text/css")
                p.call("Fetch.fulfillRequest", {"requestId": ev["params"]["requestId"], "responseCode": 200,
                                                "body": base64.b64encode(body).decode(),
                                                "responseHeaders": [{"name": "Content-Type", "value": kind + "; charset=utf-8"}]})
                served.add("js" if "/app.js" in u else "css")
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

    def drawing(self, p, view, frame):
        p.call("Page.bringToFront")             # a page behind the other one is not painted
        region(p, frame, REGION[frame][1])
        p.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(self.models[view])))
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10))
        time.sleep(0.4)
        return p.js(DRAWING), p.js(TEXT)

    def test_old_models_draw_as_main(self):
        texts = {}
        for view in ("cargo", "travel"):
            for frame in ("P-on", "P-off", "L-off"):
                with self.subTest(view, frame=frame):
                    new, new_text = self.drawing(self.new, view, frame)
                    old, old_text = self.drawing(self.old, view, frame)
                    self.assertTrue(len(old) > 20, "main drew the view")
                    self.assertEqual(new, old)
                    if frame == "P-off":
                        texts[view] = old_text
                        if MAIN_TEXT is not None:
                            self.assertEqual(new_text, MAIN_TEXT[view], "the literal pinned from main's page")
        if os.environ.get("CG2_PIN"):           # a file to write main's text to, for MAIN_TEXT
            Path(os.environ["CG2_PIN"]).write_text(json.dumps(texts, indent=1, ensure_ascii=False), encoding="utf-8")
        self.assertIsNotNone(MAIN_TEXT, "the literal is pinned")


if __name__ == "__main__":
    unittest.main()
