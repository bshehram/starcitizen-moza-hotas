"""The trade desk on the page (plan T943 stage TD4, the user's design A, stacked; rulings G1 to G10, R-G1 to R-G12).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the harness), on
one service on run_a.log whose Cargo and Travel views are fed models made in this file: the base models of
test_page_cargo_trade.base_models, with the plan's keys `desk`, `run` (Cargo, R-M1 to R-M5) and `run_there`
(Travel, R-M6) put in from the plan's examples and the mockup's states (dashboard/data/design/trade-desk/data.js),
every figure invented:

- R-G1, R-G4: every text drawn in the two blocks is a value of the model or one of R-G4's captions; the `for`
  line draws `for.budget` and `for.budget_read` in brackets (ruling G1); an unknown value is "?" in its place, key
  by key (a route's price, age, source, place and start, a market row's figures, a step's figures, a null end);
- R-G2: the button, every pin and Unpin send exactly their body, once, through change() (a spy on fetch answers
  for the service); nothing else is sent; the button is disabled exactly when `can_ask` is false or `busy` is
  set and reads "Asking" while busy; an answer with "started": false shows R-G2's toast; a model string holding
  markup is drawn as those characters;
- R-G3: the blocks' place, against the same model without them (the empty block left out beside them, G5; a
  trade pane alone is no haul, G8);
- R-G5: each look by its key alone (`note_tone`, `note_kind`, `check.tone`, `asked.stale`, `dir`, a step's
  `state`, `finished`, `here`, `over_balance`), never by a sentence's words;
- R-G6: what each state draws; a circuit's two legs;
- R-G7: the levels, to the figure, on the elements that carry them (`data-cut`), with no haul and under one;
- ruling G6: a route's ends one per line exactly where their list is under 1,300 px wide (a container query);
- R-G9: the settings part after "System stats", its post (the scene's service writes `trade.enabled`), its help
  sentence, none for a service that sends no such setting, disabled in a replay;
- R-G10: Travel's line in "Your stops there", alone too;
- R-G12: no color literal in the desk's rules of style.css; text sizes from the page's tokens only, an icon's
  glyph size in px exempt (the lead's ruling on review T962 F4), and the classes it exempts are icons on the page;
- R-G11 and the design's counts: every screen in the four frames, the hand-pick bar off and on, at the regions
  with no seat (BARE) and in a seat (REGION): nothing scrolls or stands past the view, no text under 18 px, no
  price, age, source, net, change, verdict or cost cut (the figures themselves measured, not only their boxes), the
  "never" parts in sight, "+N more" counting what gave way, and under a haul the hero, the stop under way and the
  contract as on the same screen without the desk; in a seat under a haul, where the pinned run's head line gives
  way, the step under way keeps its price, age and source;
- old and new meet: Cargo and Travel without the three keys, and with them null, draw as the page at BASE.

With `DESK_CAPTURES` naming a folder the frames tests write `<screen>_<frame>[_bar].png` there (in a seat
`<screen>_seat_<frame>[_bar].png`), and `main_P-off_light.png` and `main_P-off_red.png`; with `DESK_MEASURED`
naming a file, a line a screen and frame.

Run: `python -m unittest discover -s dashboard/tests -p "test_page_desk.py"`."""
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

import browser_gate
import scdash_testlib as lib  # noqa: F401  (puts dashboard/ on sys.path)
import test_page_browser as T
import test_page_cargo as C
import test_page_cargo_trade as CT

BASE = "d0cbb20"                      # main when stage TD4 began (TD2 and TD3 with their follow-ups on it)
WEB = Path(__file__).resolve().parent.parent / "web"
BARE = CT.BARE                        # no seat: 32 px taller than the mockup's regions
SEAT = C.REGION                       # in a seat: 65 px shorter than the mockup's

# ---------------------------------------------------------------------------------- the model's words
# (plan T943 R-M1 to R-M6 and the mockup's data.js; every figure and key invented)
NEVER = "A press asks UEX, sc-trade.tools and SC CargoDeck for this ship's routes; it goes online."
FAILED = "Could not ask at 7:20 AM: no price data could be read (is the PC online?)"
NOSHIP = "Sit in a ship once: the desk needs to know the hold."
NOCD = "CargoDeck's route finder did not answer (network); this is the reader's own ranking."
NOCD0 = "CargoDeck's route finder did not answer (network), and the reader found no route."
NOROUTE = "No route for this ship and budget."
WARNING = "sc-trade.tools did not answer: its reports are left out of this answer."
MISMATCH = "Asked for Drake Golem OX at Area18; you are now in the Anvil C8R Pisces Rescue at Levski."
NOPASS = "None of these rows passes the check."
OWN_EMPTY = "The reader found no route of its own."
MARKET_EMPTY = "No sell price is 2 % or more off its average."
GONE = "Not in the latest answer (asked 8:10 AM)."
CHANGED = "Sell price now 11,000 (was 12,500)."
THERE = "Pinned run: buy 64 SCU Tin there"
HELP = ("On: Cargo and Trade have a trade desk. Only a press of its button goes online, to UEX, sc-trade.tools and SC CargoDeck; "
        "it sends your ship, its hold, the names of the commodities you carry and the star system you are in, nothing else about you; "
        "your balance stays on this PC.")
TOAST = "Asked a moment ago: this answer stands"
CAPTIONS = ("Trade desk", "old answer", "Asking", "since", "For", "from", "budget", "Best route", "Best by the reader", "no check",
            "More routes", "CargoDeck's order", "More by the reader", "the reader's order", "Market", "Pin this run", "Pin", "Pinned",
            "Unpin", "Pinned run", "Finished", "Now", "Buy", "Sell", "here", "net", "cost", "over balance", "an hour", "start", "jump",
            "ok", TOAST)
CD_HOW, OWN_HOW = "CargoDeck's, after its fees and fuel", "the reader's, minutes assumed"
BUSY = {"since": "2026-12-17T15:20:00Z", "text": "Asking", "when": "7:20 AM"}
L60 = "Area18 / Trade & Development Division, Riker Memorial Spaceport"[:60]
C60 = "Quantum Superconductors, Refined Grade, In Sealed Containers"[:60]
G10 = "1,234,567,890"


def E(place, system, price, age, src, here=False):
    return {"place": place, "system": system, "price": price, "age": age, "src": src, "here": here}


def CK(verdict, notes=(), detail=None):
    return {"verdict": verdict, "tone": None if verdict == "ok" else "warn", "detail": detail, "notes": list(notes)}


def R(rank, what, buy, sell, net, minutes, per_hour, start, check, cost, jump=False, over=False):
    return {"key": "rk%02d%s" % (rank, what[:4].lower().replace(" ", "")), "rank": rank, "commodity": what, "load": "64 SCU", "buy": buy,
            "sell": sell, "cost": cost, "over_balance": over, "net": net, "net_how": CD_HOW, "minutes": minutes, "per_hour": per_hour,
            "start": start, "jump": jump, "check": check, "pinned": False}


def OWN(rank, what, buy, sell, net, minutes, flags, cost, legs=None):
    r = {"key": "ok%02d%s" % (rank, what[:4].lower().replace(" ", "")), "rank": rank, "commodity": what, "load": "64 SCU", "buy": buy,
         "sell": sell, "cost": cost, "over_balance": False, "net": net, "net_how": OWN_HOW, "minutes": minutes, "per_hour": None,
         "start": "+0 min", "jump": False, "check": None, "flags": list(flags), "pinned": False}
    if legs:
        r["legs"] = legs
    return r


BEST = R(1, "Tin", E("Everus Harbor", "Stanton", "10,000", "2d", "UEX"), E("Port Tressler", "Stanton", "12,500", "40m", "scan"),
         "153,660", "8 min", "1,152,450", "+12 min", CK("ok", ["one scan"]), "640,000")
ROWS = [R(2, "Laranite", E("ArcCorp Mining Area 045", "Stanton", "2,710", "5h", "UEX"), E("Area18", "Stanton", "3,140", "1h", "UEX", True),
          "98,400", "11 min", "536,700", "+4 min", CK("ok"), "173,440"),
        R(3, "Agricium", E("Baijini Point", "Stanton", "2,480", "1d", "SCTT"), E("Ruin Station", "Pyro", "3,050", "3h", "scan"),
          "86,950", "24 min", "217,375", "+7 min", CK("differs", ["sources differ"], "sell ours 2,880 UEX 1d"), "158,720", jump=True),
        R(4, "Medical Supplies", E("Lorville", "Stanton", "1,890", "3h", "UEX"), E("Seraphim Station", "Stanton", "2,940", "9h", "UEX"),
          "61,200", "14 min", "262,285", "+15 min", CK("unconfirmed", ["one scan", "auto-load ? (UEX: no)"]), "120,960"),
        R(5, "Titanium", E("Port Tressler", "Stanton", "8,050", "2h", "UEX", True), E("Orison", "Stanton", "8,900", "?", "?"),
          "48,700", "9 min", "324,665", "+0 min", CK("no stock", ["load > demand"]), "515,200"),
        R(6, "Hydrogen Fuel", E("Checkmate", "Pyro", "1,050", "6h", "scan"), E("Area18", "Stanton", "1,610", "1d", "UEX", True),
          "31,900", "31 min", "61,740", "?", CK("unknown", ["stale", "legality ?"]), "67,200", jump=True)]
LEGS = [{"commodity": "Stims", "load": "64 SCU", "buy": E("Area18", "Stanton", "3,180", "3h", "UEX", True), "sell": E("Baijini Point", "Stanton", "3,410", "1d", "UEX")},
        {"commodity": "Agricium", "load": "64 SCU", "buy": E("Baijini Point", "Stanton", "2,480", "1d", "SCTT"), "sell": E("Area18", "Stanton", "2,760", "2h", "UEX", True)}]
OWNR = [OWN(1, "Laranite", E("Area18", "Stanton", "2,690", "1h", "UEX", True), E("Port Tressler", "Stanton", "3,270", "40m", "scan"), "37,120", "10 min", ["one scan"], "172,160"),
        OWN(2, "Tin", E("Area18", "Stanton", "1,020", "5h", "UEX", True), E("Everus Harbor", "Stanton", "1,390", "2d", "UEX"), "23,680", "10 min", ["nearly full"], "65,280"),
        OWN(3, "Circuit: Stims, then Agricium", None, None, "41,300", "22 min", ["manual load"], "203,520", legs=LEGS),
        OWN(4, "Quartz", E("Area18", "Stanton", "1,450", "9h", "UEX", True), E("Port Tressler", "Stanton", "1,640", "?", "UEX"), "12,160", "10 min", ["room ?"], "92,800")]


def MK(what, price, change, d, place, system, age, src, flags=()):
    return {"commodity": what, "price": price, "change": change, "dir": d, "place": place, "system": system, "age": age, "src": src, "flags": list(flags)}


MARKET = [MK("Diamond", "9,200", "+12.5 %", "up", "Area18", "Stanton", "40m", "UEX"),
          MK("Quantainium", "88,100", "+8.1 %", "up", "Port Tressler", "Stanton", "2h", "UEX"),
          MK("Laranite", "3,140", "+6.0 %", "up", "Area18", "Stanton", "1h", "UEX"),
          MK("Borase", "3,520", "-21.3 %", "down", "Ruin Station", "Pyro", "5h", "UEX", ["one scan"]),
          MK("Gold", "6,480", "-9.7 %", "down", "Everus Harbor", "Stanton", "1d", "UEX"),
          MK("Taranite", "8,860", "-4.4 %", "down", "Orison", "Stanton", "3h", "UEX")]
DESK = {"state": "ok", "can_ask": True, "ask_word": "Ask again", "asked": {"text": "Asked 7:01 AM", "age": "3 min ago", "stale": False}, "busy": None,
        "for": {"ship": "Drake Golem OX", "ship_how": None, "hold": "64 SCU", "from": "Area18", "from_how": None, "budget": "3,104,220",
                "budget_read": "balance read 7:00 AM", "rule": "auto-load at both ends"},
        "mismatch": None, "note": None, "note_kind": None, "note_tone": None,
        "source": {"kind": "cd", "text": "CargoDeck's ranking, checked", "sub": "patch 4.10.3 · its data of 6:57 AM"},
        "best": BEST, "best_note": None, "rows": ROWS[:4], "more": 5,
        "own": {"title": "From Area18, by the reader", "sub": "minutes assumed, no fee or fuel counted", "rows": OWNR[:3], "more": 7, "empty": None},
        "market": {"sub": "Sell price against UEX's average", "rows": MARKET, "more": 6, "empty": None}}
RUN = {"title": "Tin, Everus Harbor to Port Tressler", "pinned": "Pinned 7:03 AM", "source": "CargoDeck's row, checked",
       "steps": [{"what": "buy", "state": "now", "text": "Buy 64 SCU Tin", "place": "Everus Harbor", "system": "Stanton", "price": "10,000", "age": "2d",
                  "src": "UEX", "here": True, "done": None},
                 {"what": "sell", "state": "open", "text": "Sell 64 SCU Tin", "place": "Port Tressler", "system": "Stanton", "price": "12,500",
                  "age": "40m", "src": "scan", "here": False, "done": None}],
       "cost": "640,000", "over_balance": False, "net": "153,660", "net_how": CD_HOW, "check": CK("ok", ["one scan"]), "changed": None, "finished": False}
EMPTY_ANSWER = {"asked": None, "source": None, "best": None, "rows": [], "more": 0, "own": None, "market": None}


def note(d, kind, text, tone=None):
    d.update(note=text, note_kind=kind, note_tone=tone)


def desk_state(name):
    """(desk, run) of one state of the design, by the plan's keys."""
    d, r = copy.deepcopy(DESK), copy.deepcopy(RUN)
    run = None
    if name == "main":
        pass
    elif name == "pinned":
        run, d["best"]["pinned"] = r, True
    elif name in ("never", "asking0"):
        d.update(state="never", ask_word="Find routes", **copy.deepcopy(EMPTY_ANSWER))
        note(d, "never", NEVER)
        if name == "asking0":
            d["busy"] = dict(BUSY)
    elif name == "asking":
        d["busy"] = dict(BUSY)
    elif name == "stale":
        d["asked"] = {"text": "Asked 7:01 AM", "age": "34 min ago", "stale": True}
        d["best"]["sell"]["age"] = "1h"
    elif name == "mismatch":
        d["mismatch"] = MISMATCH
    elif name in ("nocd", "nocd-norow"):
        d.update(source={"kind": "own", "text": "The reader's own ranking", "sub": None}, own=None)
        if name == "nocd":
            d.update(best=copy.deepcopy(OWNR[0]), rows=copy.deepcopy(OWNR[1:]), more=6)
            note(d, "no_cd", NOCD, "warn")
        else:
            d.update(best=None, rows=[], more=0)
            note(d, "no_cd", NOCD0, "warn")
    elif name == "failed-in-hand":
        note(d, "failed", FAILED, "warn")
    elif name == "failed":
        d.update(state="failed", ask_word="Find routes", **copy.deepcopy(EMPTY_ANSWER))
        note(d, "failed", FAILED, "warn")
    elif name == "noship":
        d.update(state="never", ask_word="Find routes", can_ask=False, **copy.deepcopy(EMPTY_ANSWER))
        d["for"].update(ship="?", hold="?")
        note(d, "no_ship", NOSHIP)
    elif name == "nostart":
        d["for"].update(**{"from": None, "from_how": "?"})
        for x in [d["best"]] + d["rows"] + d["own"]["rows"]:
            x["start"] = "?"
    elif name == "nobalance":
        d["for"].update(budget="none, balance not known", budget_read=None)
        for x in [d["best"]] + d["rows"]:
            x["over_balance"] = None
    elif name == "nopass":
        d.update(best=dict(copy.deepcopy(ROWS[1]), rank=1), best_note=NOPASS, more=0,
                 rows=[dict(copy.deepcopy(x), rank=i + 2) for i, x in enumerate(ROWS[2:5])])
    elif name == "noroute":
        d.update(best=None, rows=[], more=0)
        d["own"].update(rows=[], more=0, empty=OWN_EMPTY)
        note(d, "no_route", NOROUTE)
    elif name == "own-empty":
        d["own"].update(rows=[], more=0, empty=OWN_EMPTY)
    elif name == "warning":
        note(d, "warning", WARNING, "warn")
    elif name == "verdicts":     # ok (the best), differs (over balance), unconfirmed, no stock, unknown
        d.update(rows=copy.deepcopy(ROWS[1:5]), more=0)
        d["rows"][0].update(over_balance=True, cost="3,300,000")
    elif name == "market-empty":
        d["market"].update(rows=[], more=0, empty=MARKET_EMPTY)
    elif name == "market-failed":
        d["market"] = None
    elif name == "longest":     # 60-character places and commodities, 10-digit figures, three notes, four flags
        d["for"].update(ship="Anvil Carrack Expedition w/ C8X Pisces Expedition", **{"from": L60})
        d["mismatch"] = MISMATCH
        note(d, "warning", WARNING, "warn")
        far = "Pyro Gateway / Commodity Exchange, Second Deck Concourse A"[:60]
        long_row = R(1, C60, E(L60, "Stanton", G10, "12d", "SCTT", True), E(far, "Pyro", G10, "23h", "scan"),
                     G10, "188 min", G10, "+188 min", CK("differs", ["one scan", "stale", "sources differ", "legality ?"], "sell ours 1,111,111,111 UEX 1d"),
                     G10, jump=True, over=True)
        d.update(best=long_row, best_note=NOPASS, rows=[dict(copy.deepcopy(long_row), key="rk02long")] + copy.deepcopy(ROWS[:3]))
        for i, x in enumerate(d["rows"]):
            x["rank"] = i + 2
        d["own"]["rows"][0].update(commodity=C60, net=G10, cost=G10)
        d["market"]["rows"][0] = MK(C60, G10, "+188.8 %", "up", L60, "Stanton", "23h", "SCTT", ["one scan", "stale"])
    elif name.startswith("run-"):
        run = r
        if name == "run-sell":
            d["best"]["pinned"] = True
            r["steps"][0].update(state="done", here=False, done="Bought 7:25 AM, as logged")
            r["steps"][1]["state"] = "now"
        elif name == "run-done":
            d["best"]["pinned"] = True
            r["finished"] = True
            r["steps"][0].update(state="done", here=False, done="Bought 7:25 AM, as logged")
            r["steps"][1].update(state="done", here=True, done="Sold 7:41 AM, as logged")
        elif name == "run-changed":
            d["best"]["pinned"] = True
            r.update(changed=CHANGED, check=CK("differs", ["one scan"], "sell ours 11,000 UEX 1h"))
            r["steps"][1].update(price="11,000", age="4m")
        elif name == "run-gone":
            r["changed"] = GONE
            d["asked"] = {"text": "Asked 8:10 AM", "age": "2 min ago", "stale": False}
        elif name == "run-circuit":
            d["own"]["rows"][2]["pinned"] = True
            r.update(title="Stims, then Agricium: Area18, Baijini Point, Area18", source="the reader's row", check=None, net="41,300",
                     net_how=OWN_HOW, cost="203,520", steps=[
                         {"what": "buy", "state": "done", "text": "Buy 64 SCU Stims", "place": "Area18", "system": "Stanton", "price": "3,180",
                          "age": "3h", "src": "UEX", "here": False, "done": "Bought 7:12 AM, as logged"},
                         {"what": "sell", "state": "now", "text": "Sell 64 SCU Stims", "place": "Baijini Point", "system": "Stanton",
                          "price": "3,410", "age": "1d", "src": "UEX", "here": True, "done": None},
                         {"what": "buy", "state": "open", "text": "Buy 64 SCU Agricium", "place": "Baijini Point", "system": "Stanton",
                          "price": "2,480", "age": "1d", "src": "SCTT", "here": True, "done": None},
                         {"what": "sell", "state": "open", "text": "Sell 64 SCU Agricium", "place": "Area18", "system": "Stanton",
                          "price": "2,760", "age": "2h", "src": "UEX", "here": False, "done": None}])
        else:
            raise KeyError(name)
    elif name == "off":
        d = None
    else:
        raise KeyError(name)
    return d, run


STATES = ("main", "pinned", "never", "asking0", "asking", "stale", "mismatch", "nocd", "nocd-norow", "failed-in-hand", "failed", "noship",
          "nostart", "nobalance", "nopass", "noroute", "own-empty", "warning", "verdicts", "market-empty", "market-failed", "longest",
          "run-sell", "run-done", "run-changed", "run-gone", "run-circuit", "off")
CROWDED = ("haul-pinned", "haul-main", "goods", "goods-pinned", "trades-done", "tradepane")
TRAVEL = ("travel", "travel-alone")
HAULS = {"haul-pinned", "haul-main"}
NO_DESK = ("desk", "run")


def put(m, state):
    m = copy.deepcopy(m)
    m["desk"], m["run"] = desk_state(state)
    return m


def screens(cargo, travel):
    """Every screen of the brief: the desk's states on Cargo with nothing under way (test_page_cargo_trade's g6),
    the crowded ones, and Travel's two."""
    tr = CT.trade_screens(cargo)
    g0 = tr["g6"]
    sc = {sid: put(g0, sid) for sid in STATES}
    sc["haul-main"], sc["haul-pinned"] = put(tr["h6-usual"], "main"), put(tr["h6-usual"], "pinned")
    sc["goods"], sc["goods-pinned"] = put(tr["g1"], "main"), put(tr["g1"], "pinned")
    sc["trades-done"] = put(dict(g0, trades=copy.deepcopy(CT.TRADES)), "run-done")
    sc["tradepane"] = put(tr["g4"], "main")                      # a logged purchase and no contract: no haul (G8)
    assert not sc["tradepane"]["contract"] and not sc["tradepane"]["manifest"] and sc["tradepane"]["trade"]
    tv = C.travel_screens(travel)["v1"]
    sc["travel"] = dict(copy.deepcopy(tv), run_there={"text": THERE}, goods_there=[])
    sc["travel-alone"] = dict(copy.deepcopy(tv), run_there={"text": THERE}, stops_there=[], goods_there=[])
    return sc


def view_of(sid):
    return "travel" if sid in TRAVEL else "cargo"


def haul(m):
    return bool(m.get("contract") or m.get("manifest"))


def values(x, out=None):
    """Every string and number in a model, as text."""
    out = set() if out is None else out
    if isinstance(x, dict):
        for v in x.values():
            values(v, out)
    elif isinstance(x, list):
        for v in x:
            values(v, out)
    elif isinstance(x, str):
        out.add(x)
    elif isinstance(x, (int, float)) and not isinstance(x, bool):
        out.add(str(x))
    return out


def leftover(text, words):
    """What is left of `text` once every word (longest first), "+N more" and the separators are taken out."""
    s = re.sub(r"\+\d+ more", " ", text)
    for w in sorted(words, key=len, reverse=True):
        if w:
            s = s.replace(w, " ")
    return re.sub(r"[\s·,.;:()#+\-/]+", "", s)


def git_blob(path):
    """The file `path` (from the repo root) at BASE, or None when no git or no such commit is at hand."""
    try:
        r = subprocess.run(["git", "show", "%s:%s" % (BASE, path)], cwd=str(Path(__file__).resolve().parent), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


# ---------------------------------------------------------------------------------- the page's probes
SPY = r"""
(() => {
  const f = window.fetch;
  const td = window.__td = { sent: [], answer: { status: 200, body: { ok: true, started: true } } };
  window.fetch = (url, opt) => {
    const u = String(url);
    if (opt && opt.method === "POST" && /^\/api\/trade\//.test(u)) {
      td.sent.push({ path: u, body: JSON.parse(opt.body) });
      return Promise.resolve(new Response(JSON.stringify(td.answer.body), { status: td.answer.status, headers: { "Content-Type": "application/json" } }));
    }
    return f(url, opt);
  };
  // a desk list by its caption
  td.list = (cap) => Array.from(document.querySelectorAll("#view-host .tdlist")).find((l) => {
    const c = l.querySelector(".tdlist__h .cap");
    return c && c.textContent.trim() === cap;
  }) || null;
  td.texts = (root) => {
    const out = [];
    if (!root) return out;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      const n = w.currentNode, p = n.parentElement;
      if (p.closest("svg") || !p.getClientRects().length) continue;
      const s = n.textContent.replace(/\s+/g, " ").trim();
      if (s) out.push(s);
    }
    return out;
  };
  td.icon = (n) => { const u = n && n.querySelector("svg use"); return u ? (u.getAttribute("href") || "") : null; };
})();
"""
KEYS = "Array.from(document.querySelectorAll('#view-host > [data-key]')).map((n) => n.dataset.key)"
LEVELS = r"""
(() => {
  const host = document.getElementById("view-host");
  const lv = (n) => (!n ? "missing" : n.dataset.cut === undefined ? null : Number(n.dataset.cut));
  const blk = host.querySelector('[data-key="desk"]'), run = host.querySelector('[data-key="run"]'), trades = host.querySelector('[data-key="trades"]');
  // the whole desk's level: the builder's node is the block itself (drawBlocks sets data-key on it), so its data-cut
  const lists = {};
  for (const l of host.querySelectorAll(".tdlist")) {
    const c = l.querySelector(".tdlist__h .cap");
    lists[c ? c.textContent.trim() : "?"] = { level: lv(l), rows: Array.from(l.querySelectorAll(".tdl > .tdr, .tdl > .tdm")).map(lv) };
  }
  return {
    desk: lv(blk), head: lv(host.querySelector(".tdh")), btn: lv(host.querySelector('[data-td="ask"]')), for: lv(host.querySelector(".tdh__for")),
    srcSub: lv(host.querySelector(".tdh__src [data-cut]")), best: lv(host.querySelector(".tdb")), how: lv(host.querySelector(".tdb .tdb__how")),
    lists: lists,
    run: lv(run), title: lv(run && run.querySelector(".tdrun__title")), sum: lv(run && run.querySelector(".tdrun__sum")),
    steps: run ? Array.from(run.querySelectorAll(".tdst")).map((s) => [["now", "open", "done"].find((w) => s.classList.contains("tdst--" + w)) || "?", lv(s)]) : [],
    changed: run && run.querySelector(".cln--warn") ? lv(run.querySelector(".cln--warn")) : "missing",
    // T958's drop order: the run's head line, its "Pinned <when> · <source>" and its Unpin; the session's trades
    runHead: lv(run && run.querySelector(".tdrun__k")), runWhen: lv(run && run.querySelector(".tdrun__when")),
    unpin: lv(run && run.querySelector('[data-td="unpin"]')), trades: lv(trades),
    tradeRows: trades ? Array.from(trades.querySelectorAll(".trows2 > li")).map(lv) : [],
    tradeOpen: lv(trades && trades.querySelector(".cg-open")), tradeSums: lv(trades && trades.querySelector(".tsum"))
  };
})()
"""
FLEX_LINE = r"""
(() => {
  const n = document.querySelector(%s), items = [];
  let run = null;
  for (const c of n.childNodes) {
    if (c.nodeType === 3) { run = (run === null ? "" : run) + c.textContent; continue; }
    if (run !== null) { items.push(run); run = null; }
    if (c.nodeType === 1) items.push(c.textContent);
  }
  if (run !== null) items.push(run);
  return items.map((x) => x.replace(/\s+/g, " ").trim()).filter(Boolean).join(" ");
})()
"""
ENDS = r"""
(() => Array.from(document.querySelectorAll("#view-host .tdl")).filter((l) => l.getClientRects().length).flatMap((l) =>
  Array.from(l.querySelectorAll(".tdr")).filter((r) => r.getClientRects().length && !r.querySelector(".tdr__leg")).map((r) => {
    const e = Array.from(r.querySelectorAll(".tde")).slice(0, 2).map((n) => n.getBoundingClientRect());
    return [Math.round(l.getBoundingClientRect().width), e.length === 2 && e[1].top >= e[0].bottom - 1];
  })))()
"""
MEASURE = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const vr = v.getBoundingClientRect(), cs = getComputedStyle(v);
  const inner = { left: vr.left + parseFloat(cs.paddingLeft), right: vr.right - parseFloat(cs.paddingRight) };
  const sight = (n) => { if (!drawn(n)) return false; const b = n.getBoundingClientRect(); return b.height > 0 && b.top >= vr.top - 0.5 && b.bottom <= vr.bottom + 0.5; };
  const past = [];
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > inner.right + 0.5 || b.left < inner.left - 0.5 || b.bottom > vr.bottom + 0.5))
      past.push((el.className && el.className.baseVal === undefined ? el.className : el.tagName) + ": " + el.textContent.trim().slice(0, 30));
  }
  // R-G8: a price, an age, a source, a net, a change, a verdict tag, a cost never shrinks or is cut; the figures
  // themselves are measured too, not only the boxes that hold them (review T962 F3: an age clipped in its own box)
  const cut = [];
  for (const el of host.querySelectorAll(".tde__keep, .tdr__net, .tdb__net, .tdm__p, .tdm__ch, .tdm__keep, .tdck, .tdst__p, "
                                         + ".tde__p, .tde__age, .tde__src, .tdm__keep > *, .tdst__p > *")) {
    if (!drawn(el)) continue;
    let at = el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1;
    const b = el.getBoundingClientRect();
    for (let a = el.parentElement; a && !at && a !== host; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX === "visible" && s.overflowY === "visible") continue;
      const r = a.getBoundingClientRect();
      at = b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5;
    }
    if (at) cut.push(el.className + ": " + el.textContent.trim());
  }
  const lists = [];
  for (const l of host.querySelectorAll(".tdl")) {
    if (!drawn(l)) continue;
    const kids = Array.from(l.querySelectorAll(":scope > .tdr, :scope > .tdm"));
    const sec = l.closest(".tdlist"), c = sec && sec.querySelector(".tdlist__h .cap"), more = l.querySelector(".td-more");
    lists.push({ cap: c ? c.textContent.trim() : "?", n: kids.length, cut: kids.filter((k) => !drawn(k)).length,
                 more: drawn(more) ? more.textContent.replace(/\s+/g, " ").trim() : "" });
  }
  const run = host.querySelector('[data-key="run"]');
  const sel = (q) => Array.from(host.querySelectorAll(q)).filter(sight).length;
  return {
    region: [Math.round(vr.width), Math.round(vr.height)], past: past, cut: cut, lists: lists,
    scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1, over: v.classList.contains("is-over"),
    routes: sel(".tdl .tdr"), market: sel(".tdl .tdm"), best: sight(host.querySelector(".tdb")),
    head: sight(host.querySelector(".tdh__k")), btn: sight(host.querySelector('[data-td="ask"]')),
    now: sight(host.querySelector(".tdst--now")), changed: run && run.querySelector(".cln--warn") ? sight(run.querySelector(".cln--warn")) : null,
    hero: sight(host.querySelector('[data-key="hero"]')), stop: sight(host.querySelector(".cman__stop--now")),
    main: sight(host.querySelector('[data-key="main"] .contract__title')) || sight(host.querySelector('[data-key="main"] .contract')),
    there: sight(host.querySelector(".td-there")),
    drawnCut: Array.from(host.querySelectorAll('[data-key="desk"] [data-cut], [data-key="run"] [data-cut], [data-key="desk"][data-cut]')).filter((n) => !drawn(n)).map((n) => n.className)
  };
})()
"""
# the design's counts at BARE with the bar off, met from below (a route row is a `.tdl .tdr` in sight)
COUNTS = {"main": {"routes": {"P-on": 1, "P-off": 3, "L-on": 1, "L-off": 1}, "market": {"P-on": 2, "P-off": 4, "L-on": 0, "L-off": 0}},
          "pinned": {"routes": {"P-on": 1, "P-off": 1}, "market": {"P-off": 2}}}
COUNT_BEST = {"pinned": ("P-off",)}


class Page:
    """One service on run_a.log with a desk of its own (a stand-in reader that is never run: every ask and pin is
    answered by the spy), one Edge, one page with the harness's hooks and the spy."""

    @classmethod
    def start_page(cls):
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cargo, travel, _ = CT.base_models(holder)
        cls.cargo, cls.travel = cargo, travel
        cls.sc = screens(cargo, travel)
        tmp = Path(tempfile.mkdtemp(prefix="desk-"))
        cls.addClassCleanup(shutil.rmtree, str(tmp), True)
        stub = tmp / "trade_stub.py"
        stub.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN, env={"SCDASH_TEST_TRADE": str(stub)})
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = T.Edge(T.find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(T.GUARD, T.TRK_FEED, SPY))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")

    PICKED = CT.CargoTradeInTheBrowser.PICKED

    def show(self, model, view="cargo", bar=False):
        if bar:
            self.page.js(self.PICKED % (json.dumps(view), json.dumps(model), "null"))
        else:
            self.page.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(model)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        self.page.js("window.__trk.errs = []")
        time.sleep(0.25)

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    def js(self, expr):
        return self.page.js(expr)

    def texts(self, sel):
        return self.js("window.__td.texts(document.querySelector(%s))" % json.dumps("#view-host " + sel))

    def words(self, sel):
        return self.js(C.WORDS % json.dumps("#view-host " + sel))

    def line(self, sel):        # a line's text as it reads: its text nodes in a row, the spaces between them as drawn
        return self.js("document.querySelector(%s).textContent.replace(/\\s+/g, ' ').trim()" % json.dumps("#view-host " + sel))


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class DeskInTheBrowser(Page, unittest.TestCase):
    """The desk's states, its presses and its settings part, in a roomy region (nothing gives way for want of room)."""

    @classmethod
    def setUpClass(cls):
        cls.start_page()

    def setUp(self):
        C.region(self.page, "P-off", 3000)
        self.js("window.__td.sent = []; window.__td.answer = {status: 200, body: {ok: true, started: true}}; window.__trk.reqs = []")

    # --- R-G1, R-G4
    def test_r_g1_r_g4_every_text_is_the_model_s_or_a_caption(self):
        for sid in ("main", "pinned", "never", "nocd", "noroute", "longest", "run-sell", "run-done", "run-changed", "run-circuit", "nostart",
                    "nobalance", "asking", "stale", "market-failed", "verdicts", "noship"):
            with self.subTest(sid):
                m = self.sc[sid]
                self.show(m)
                self.no_errors()
                words = values({"desk": m["desk"], "run": m["run"]}) | set(CAPTIONS)
                drawn = self.texts('[data-key="desk"]') + self.texts('[data-key="run"]')
                self.assertTrue(drawn, "the desk is drawn")
                self.assertEqual([x for x in drawn if leftover(x, words)], [], "words the model did not send")
        self.show(self.sc["main"])
        line = self.line(".tdh__for")
        self.assertIn("budget 3,104,220 (balance read 7:00 AM)", line, "ruling G1")
        self.show(self.sc["nobalance"])
        line = self.line(".tdh__for")
        self.assertIn("budget none, balance not known", line)
        self.assertNotIn("(", line.split("budget none, balance not known", 1)[1].split("·")[0], "no brackets with no budget_read")

    def test_r_g4_an_unknown_is_a_question_mark_in_its_place(self):
        # R-G4: "An unknown value is "?" in its place". Each key that can be unknown is set to null in turn and its
        # element read: the model's value first (so the probe reads the key's own element), then "?". Review T962 F2:
        # with tdQ giving "" for an unknown, every other test of this class passed.
        start = ("(m) => Array.from(m.children).find((s) => s.firstChild && s.firstChild.nodeType === 3 "
                 "&& s.firstChild.textContent === 'start ').querySelector('b')")
        best = "document.querySelector('#view-host .tdb')"
        row = "window.__td.list('More routes').querySelector('.tdl > .tdr')"
        mk = "window.__td.list('Market').querySelector('.tdl > .tdm')"
        now = "document.querySelector('#view-host [data-key=run] .tdst--now .tdst__p')"
        ends = []
        for name, el in (("best", best), ("rows/0", row)):
            ends += [(name + "/buy/price", el + ".querySelectorAll('.tde')[0].querySelector('.tde__p')"),
                     (name + "/sell/age", el + ".querySelectorAll('.tde')[1].querySelector('.tde__age')"),
                     (name + "/sell/src", el + ".querySelectorAll('.tde')[1].querySelector('.tde__src')"),
                     (name + "/buy/place", el + ".querySelectorAll('.tde')[0].querySelector('.tde__at')"),
                     (name + "/start", "(%s)(%s.querySelector('.tdr__meta, .tdb__meta'))" % (start, el))]
        market = [("market/rows/0/price", mk + ".querySelector('.tdm__p')"),
                  ("market/rows/0/age", mk + ".querySelector('.tdm__keep').children[0]"),
                  ("market/rows/0/src", mk + ".querySelector('.tdm__keep').children[1]")]
        steps = [("steps/0/" + k, "%s.children[%d]" % (now, i)) for i, k in enumerate(("price", "age", "src"))]
        for sid, part, cases in (("main", "desk", ends + market), ("pinned", "run", steps)):
            for path, el in cases:
                with self.subTest(sid=sid, key=path):
                    m = copy.deepcopy(self.sc[sid])
                    at, keys = m[part], [int(k) if k.isdigit() else k for k in path.split("/")]
                    for k in keys[:-1]:
                        at = at[k]
                    self.show(m)
                    self.no_errors()
                    self.assertEqual(self.js(el + ".textContent"), at[keys[-1]], "the probe reads the key's own element")
                    at[keys[-1]] = None
                    self.show(m)
                    self.no_errors()
                    self.assertEqual(self.js(el + ".textContent"), "?", path)

    def test_r_g4_a_null_end_is_a_question_mark_in_each_place(self):
        # a route's end null: "?" for its place, price, age and source, each in its place (T962's suggestion)
        m = copy.deepcopy(self.sc["main"])
        m["desk"]["rows"][0]["buy"] = None
        self.show(m)
        self.no_errors()
        end = "window.__td.list('More routes').querySelector('.tdl > .tdr .tde')"
        self.assertEqual(self.js("Array.from(%s.querySelectorAll('.tde__at, .tde__keep > *')).map((n) => [n.className, n.textContent])" % end),
                         [["tde__at", "?"], ["tde__p num", "?"], ["tde__age num", "?"], ["tde__src", "?"]])

    def test_r_g1_the_asked_line_reads_as_words(self):
        # `.tdh__asked` is an inline flex box: its gap stands between its items only, and text nodes side by side
        # are one item, drawn with no space between them ("Asked 7:01 AM·3 min ago"). FLEX_LINE reads a flex box as
        # it is drawn: each element child an item, each run of text nodes one item as written, the items a gap apart.
        for sid, want in (("main", "Asked 7:01 AM · 3 min ago"), ("stale", "Asked 7:01 AM · 34 min ago · old answer"),
                          ("asking", "Asking since 7:20 AM"), ("asking0", "Asking since 7:20 AM")):
            with self.subTest(sid):
                self.show(self.sc[sid])
                self.no_errors()
                self.assertEqual(self.js(FLEX_LINE % json.dumps("#view-host .tdh__asked")), want)

    def test_r_g1_off_draws_no_desk(self):
        m = copy.deepcopy(self.sc["off"])
        for k in NO_DESK:
            m.pop(k)
        for model in (self.sc["off"], m):
            self.show(model)
            self.no_errors()
            self.assertEqual(self.js("document.querySelectorAll('#view-host .td, #view-host .td-run, #view-host [data-key=desk], #view-host [data-key=run]').length"), 0)
            self.assertEqual(len(self.words(".empty")), 1, "the empty block as before")

    # --- R-G2
    def press(self, sel):
        self.js("window.__td.sent = []; window.__trk.reqs = []")
        before = self.js(C.TEXT)
        self.assertTrue(self.js("!!document.querySelector(%s)" % json.dumps(sel)), sel)
        self.js("document.querySelector(%s).click()" % json.dumps(sel))
        time.sleep(0.6)
        sent = self.js("window.__td.sent")
        self.assertEqual(self.js("window.__trk.reqs"), [], "no other request")
        self.assertEqual(self.js(C.TEXT), before, "nothing new is drawn until the next message")
        time.sleep(2.7)                 # change() holds the controls CHANGE_HOLD_MS (2.5 s) for the message that shows it
        return sent

    def test_r_g2_the_presses_send_exactly_their_bodies(self):
        self.show(self.sc["main"])
        self.no_errors()
        self.assertEqual(self.press('#view-host [data-td="ask"]'), [{"path": "/api/trade/ask", "body": {}}])
        self.assertEqual(self.press('#view-host .tdb [data-td="pin"]'), [{"path": "/api/trade/pin", "body": {"key": BEST["key"]}}])
        self.js("window.__td.list('More routes').querySelectorAll('.tdl > .tdr')[1].querySelector('[data-td=\"pin\"]').setAttribute('data-probe', 'x')")
        self.assertEqual(self.press('#view-host [data-probe="x"]'), [{"path": "/api/trade/pin", "body": {"key": ROWS[1]["key"]}}])
        self.js("window.__td.list(%s).querySelectorAll('.tdl > .tdr')[2].querySelector('[data-td=\"pin\"]').setAttribute('data-probe', 'y')"
                % json.dumps(DESK["own"]["title"]))
        self.assertEqual(self.press('#view-host [data-probe="y"]'), [{"path": "/api/trade/pin", "body": {"key": OWNR[2]["key"]}}], "a circuit")
        self.show(self.sc["pinned"])
        self.assertEqual(self.press('#view-host .tdb [data-td="pin"]'), [{"path": "/api/trade/pin", "body": {"key": None}}], "a pinned row's pin")
        self.assertEqual(self.press('#view-host [data-td="unpin"]'), [{"path": "/api/trade/pin", "body": {"key": None}}], "Unpin")
        self.assertEqual(self.js("document.querySelectorAll('#view-host [data-key=run] [data-td=unpin]').length"), 1)

    def test_r_g2_the_button_disabled_exactly_when_it_cannot_ask(self):
        for sid, disabled, word in (("main", False, "Ask again"), ("never", False, "Find routes"), ("asking", True, "Asking"),
                                    ("asking0", True, "Asking"), ("noship", True, "Find routes"), ("failed", False, "Find routes")):
            with self.subTest(sid):
                self.show(self.sc[sid])
                self.no_errors()
                self.assertEqual(self.js("document.querySelectorAll('#view-host [data-td=\"ask\"]').length"), 1)
                self.assertEqual(self.js("document.querySelector('#view-host [data-td=\"ask\"]').disabled"), disabled)
                self.assertEqual(" ".join(self.words('[data-td="ask"]')), word)
        m = copy.deepcopy(self.sc["main"])
        m["desk"]["can_ask"] = False
        self.show(m)
        self.assertTrue(self.js("document.querySelector('#view-host [data-td=\"ask\"]').disabled"), "can_ask false alone")
        self.show(self.sc["asking"])
        self.assertIn("7:20 AM", self.texts(".tdh"), "busy.when")
        self.assertNotIn("2026-12-17", self.js("document.getElementById('view-host').innerText"), "never the ISO time (G7)")

    def test_r_g2_an_answer_not_started_shows_the_toast(self):
        self.show(self.sc["main"])
        self.js("window.__td.answer = {status: 200, body: {ok: true, started: false}}")
        self.js("document.querySelector('#view-host [data-td=\"ask\"]').click()")
        self.assertTrue(self.page.wait("!document.getElementById('toast').hidden && document.getElementById('toast').textContent.includes(%s)"
                                       % json.dumps(TOAST), 5), "the toast")
        self.assertEqual(self.js("window.__td.sent"), [{"path": "/api/trade/ask", "body": {}}])
        time.sleep(2.7)
        self.js("window.__td.answer = {status: 200, body: {ok: true, started: true}}; document.getElementById('toast').hidden = true")
        self.js("document.querySelector('#view-host [data-td=\"ask\"]').click()")
        time.sleep(0.6)
        self.assertNotIn(TOAST, self.js("document.getElementById('toast').hidden ? '' : document.getElementById('toast').textContent"))
        time.sleep(2.7)

    def test_r_g2_a_model_string_is_drawn_as_text(self):
        m = copy.deepcopy(self.sc["failed-in-hand"])
        m["desk"]["best"]["commodity"] = "<b>x</b> &amp; Tin"
        m["desk"]["note"] = "<b>x</b> &amp; <img src=x onerror=alert(1)>"
        m["run"] = copy.deepcopy(RUN)
        m["run"]["title"] = "<i>run</i> &amp;"
        self.show(m)
        self.no_errors()
        self.assertIn("<b>x</b> &amp; Tin", self.texts(".tdb"))
        self.assertIn("<b>x</b> &amp; <img src=x onerror=alert(1)>", self.texts(".tdh"))
        self.assertIn("<i>run</i> &amp;", self.texts('[data-key="run"]'))
        self.assertEqual(self.js("document.querySelectorAll('#view-host .td b b, #view-host .td img, #view-host .td-run i').length"), 0)

    # --- R-G3
    def test_r_g3_where_the_blocks_stand(self):
        for sid in ("main", "pinned", "haul-main", "haul-pinned", "tradepane", "goods-pinned", "trades-done", "never", "run-gone"):
            with self.subTest(sid):
                m = self.sc[sid]
                self.show(dict(copy.deepcopy(m), desk=None, run=None))
                before = self.js(KEYS)
                self.show(m)
                self.no_errors()
                got = self.js(KEYS)
                ours = [k for k in ("run", "desk") if m.get(k)]
                old = [k for k in before if k != "empty"]
                if haul(m):
                    at = old.index("main") + 1
                else:
                    lead = [i for i, k in enumerate(old) if k in ("head", "lead", "hero", "keys")]
                    self.assertEqual(lead, list(range(len(lead))), "the head, lead or hero and keys stand first")
                    at = len(lead)
                self.assertEqual(got, old[:at] + ours + old[at:], "%s: %s" % (sid, before))
        self.show(self.sc["tradepane"])
        keys = self.js(KEYS)
        self.assertLess(keys.index("desk"), keys.index("main"), "before the trade pane (G8)")

    def test_r_g3_the_empty_block_goes_beside_the_desk(self):
        for sid in ("main", "never", "failed", "noship", "run-done"):
            with self.subTest(sid):
                self.show(self.sc[sid])
                self.assertNotIn("empty", self.js(KEYS))
        m = copy.deepcopy(self.sc["off"])
        m["run"] = copy.deepcopy(RUN)
        self.show(m)
        self.assertNotIn("empty", self.js(KEYS), "a run alone")
        self.show(self.sc["off"])
        self.assertIn("empty", self.js(KEYS))

    # --- R-G5
    def note_look(self, d):
        m = copy.deepcopy(self.sc["main"])
        m["desk"].update(d)
        self.show(m)
        self.no_errors()
        return self.js("(() => { const n = Array.from(document.querySelectorAll('#view-host .tdh .cln')).find((x) => x.textContent.includes(%s));"
                       " return n ? [n.classList.contains('cln--warn'), window.__td.icon(n), getComputedStyle(n).color] : null; })()"
                       % json.dumps(d["note"]))

    def test_r_g5_the_note_s_look_is_its_keys(self):
        warn = self.note_look({"note": NOROUTE, "note_kind": "no_route", "note_tone": "warn"})
        plain = self.note_look({"note": NOROUTE, "note_kind": "no_route", "note_tone": None})
        self.assertEqual(warn[:2], [True, "#i-warn"])
        self.assertEqual(plain[:2], [False, "#i-dot"])
        self.assertNotEqual(warn[2], plain[2], "the warning look differs")
        self.assertEqual(self.note_look({"note": FAILED, "note_kind": "failed", "note_tone": None})[:2], [False, "#i-dot"], "'Could not' read by no one")
        self.assertEqual(self.note_look({"note": NOCD, "note_kind": "no_cd", "note_tone": None})[:2], [False, "#i-dot"])
        self.assertEqual(self.note_look({"note": NEVER, "note_kind": "never", "note_tone": None})[:2], [False, "#i-find"])
        self.assertEqual(self.note_look({"note": NOROUTE, "note_kind": "never", "note_tone": None})[:2], [False, "#i-find"], "the kind, not the words")
        self.assertEqual(self.note_look({"note": NEVER, "note_kind": "no_route", "note_tone": None})[:2], [False, "#i-dot"])

    def test_r_g5_always_warn_lines_and_the_old_answer(self):
        for sid, text in (("mismatch", MISMATCH), ("nopass", NOPASS), ("run-changed", CHANGED), ("run-gone", GONE)):
            with self.subTest(sid):
                self.show(self.sc[sid])
                self.no_errors()
                self.assertIn(text, self.words(".cln--warn"))
        self.show(self.sc["stale"])
        self.assertEqual(self.js("document.querySelectorAll('#view-host .tdh__asked--old').length"), 1)
        self.assertIn("old answer", self.texts(".tdh__asked"))
        self.show(self.sc["main"])
        self.assertEqual(self.js("document.querySelectorAll('#view-host .tdh__asked--old').length"), 0)
        self.assertNotIn("old answer", self.texts(".tdh"))
        self.assertEqual(self.words(".cln--warn"), [], "no warning on main")

    def test_r_g5_a_row_s_look_is_its_check_tone(self):
        m = copy.deepcopy(self.sc["verdicts"])
        rows = [m["desk"]["best"]] + m["desk"]["rows"]
        looks = ("[document.querySelector('#view-host .tdb').classList.contains('tdb--warn')].concat("
                 "Array.from(window.__td.list('More routes').querySelectorAll('.tdl > .tdr')).map((r) => r.classList.contains('tdr--warn')))")
        tags = ("[document.querySelector('#view-host .tdb .tdck')].concat(Array.from(window.__td.list('More routes')"
                ".querySelectorAll('.tdl > .tdr')).map((r) => r.querySelector('.tdck'))).map((t) => t ? t.classList.contains('tdck--warn') : null)")
        for flip in (False, True):
            with self.subTest(flip=flip):
                if flip:            # the tone alone, whatever the verdict's word
                    rows[0]["check"]["tone"], rows[1]["check"]["tone"] = "warn", None
                self.show(m)
                self.no_errors()
                self.assertEqual(self.js(looks), [r["check"]["tone"] == "warn" for r in rows])
                self.assertEqual(self.js(tags), [r["check"]["tone"] == "warn" for r in rows])
        self.show(self.sc["verdicts"])
        # the tag is an inline flex box: its items stand apart by the gap, so each child's text is one word group
        words = self.js("Array.from(window.__td.list('More routes').querySelectorAll('.tdl > .tdr .tdck')).map((t) => "
                        "Array.from(t.childNodes).map((n) => n.textContent.replace(/\\s+/g, ' ').trim()).filter(Boolean).join(' '))")
        self.assertEqual(words, ["differs sell ours 2,880 UEX 1d", "unconfirmed", "no stock", "unknown"], "the verdict word and its detail")
        self.assertEqual(self.words(".tdb .tdck"), ["ok"])
        self.assertEqual(self.js("window.__td.icon(document.querySelector('#view-host .tdb .tdck'))"), "#i-check")
        over = self.js("Array.from(window.__td.list('More routes').querySelectorAll('.tdl > .tdr')).map((r) => window.__td.texts(r).includes('over balance'))")
        self.assertEqual(over, [True, False, False, False])
        self.assertNotIn("over balance", self.texts(".tdb"))

    def test_r_g5_own_rows_no_check_here_market_and_steps(self):
        self.show(self.sc["nocd"])
        self.no_errors()
        self.assertIn("no check", self.texts(".tdb"), "an own row leads")
        self.assertIn("Best by the reader", self.texts(".tdb"))
        self.assertEqual(self.js("window.__td.list('More by the reader').querySelectorAll('.tdck').length"), 0, "nothing in a list")
        self.assertIn("the reader's order", self.js("window.__td.texts(window.__td.list('More by the reader'))"))
        self.show(self.sc["main"])
        self.assertIn("CargoDeck's order", self.js("window.__td.texts(window.__td.list('More routes'))"))
        ends = [BEST["buy"], BEST["sell"]] + [e for r in ROWS[:4] for e in (r["buy"], r["sell"])] + \
               [e for r in OWNR[:3] for e in ([g[s] for g in r["legs"] for s in ("buy", "sell")] if r.get("legs") else [r["buy"], r["sell"]])]
        got = self.js("Array.from(document.querySelectorAll('#view-host [data-key=desk] .tde')).map((e) => window.__td.texts(e).includes('here'))")
        self.assertEqual(got, [e["here"] is True for e in ends], "here exactly where here is true")
        dirs = self.js("Array.from(window.__td.list('Market').querySelectorAll('.tdl > .tdm')).map((r) => [r.querySelectorAll('.tdm__ch--up').length, "
                       "r.querySelectorAll('.tdm__ch--down').length])")
        self.assertEqual(dirs, [[1, 0] if x["dir"] == "up" else [0, 1] for x in MARKET])
        for sid in ("pinned", "run-sell", "run-done", "run-circuit"):
            with self.subTest(sid):
                m = self.sc[sid]
                self.show(m)
                got = self.js("Array.from(document.querySelectorAll('#view-host [data-key=run] .tdst')).map((s) => ['now', 'open', 'done']"
                              ".filter((w) => s.classList.contains('tdst--' + w)))")
                self.assertEqual(got, [[s["state"]] for s in m["run"]["steps"]])
                self.assertEqual("Finished" in self.texts('[data-key="run"]'), m["run"]["finished"])
                here = self.js("Array.from(document.querySelectorAll('#view-host [data-key=run] .tdst')).map((s) => window.__td.texts(s).includes('here'))")
                self.assertEqual(here, [s["here"] is True for s in m["run"]["steps"]])

    # --- R-G6
    def test_r_g6_what_each_state_draws(self):
        for sid in ("never", "failed", "noship", "asking0"):
            with self.subTest(sid):
                m = self.sc[sid]
                self.show(m)
                self.no_errors()
                self.assertEqual(self.js("document.querySelectorAll('#view-host .tdb, #view-host .tdlist, #view-host .tdl, #view-host .tdr, "
                                         "#view-host .tdm, #view-host .tdh__src').length"), 0)
                self.assertEqual(len(self.words(".tdh__for")), 1)
                self.assertIn(m["desk"]["note"], self.words(".tdh .cln"))
        self.show(self.sc["noroute"])
        self.assertEqual(self.js("document.querySelectorAll('#view-host .tdb').length"), 0)
        self.assertIsNone(self.js("window.__td.list('More routes')"))
        self.assertIn(NOROUTE, self.words(".tdh .cln"))
        self.assertIn(OWN_EMPTY, self.js("window.__td.texts(window.__td.list(%s))" % json.dumps(DESK["own"]["title"])))
        self.show(self.sc["nocd-norow"])
        self.assertEqual(self.js("document.querySelectorAll('#view-host .tdb').length"), 0)
        self.assertIsNone(self.js("window.__td.list('More by the reader')"))
        self.assertIn(NOCD0, self.words(".tdh .cln"))
        self.show(self.sc["market-failed"])
        self.assertEqual(self.js("window.__td.texts(window.__td.list('Market'))")[-1], "?")
        self.assertEqual(self.js("window.__td.list('Market').querySelectorAll('.tdm').length"), 0)
        self.show(self.sc["market-empty"])
        self.assertIn(MARKET_EMPTY, self.js("window.__td.texts(window.__td.list('Market'))"))
        self.show(self.sc["own-empty"])
        self.assertIn(OWN_EMPTY, self.js("window.__td.texts(window.__td.list(%s))" % json.dumps(DESK["own"]["title"])))
        m = copy.deepcopy(self.sc["main"])
        m["desk"]["own"] = None
        self.show(m)
        self.assertEqual(self.js("document.querySelectorAll('#view-host .tdlist').length"), 2, "own null: nothing")
        self.assertNotIn(OWN_EMPTY, self.texts('[data-key="desk"]'))

    def test_r_g6_a_circuit_draws_both_legs(self):
        self.show(self.sc["run-circuit"])
        self.no_errors()
        steps = self.js("Array.from(document.querySelectorAll('#view-host [data-key=run] .tdst')).map((s) => window.__td.texts(s))")
        self.assertEqual(len(steps), 4)
        for s, want in zip(steps, self.sc["run-circuit"]["run"]["steps"]):
            for k in ("text", "place", "price", "age", "src"):
                self.assertIn(want[k], s)
        self.show(self.sc["main"])
        own = "window.__td.list(%s).querySelectorAll('.tdl > .tdr')[2]" % json.dumps(DESK["own"]["title"])
        row = self.js("window.__td.texts(%s)" % own)
        for g in LEGS:
            self.assertIn(g["commodity"], row)
            for s in ("buy", "sell"):
                self.assertIn(g[s]["place"], row)
                self.assertIn(g[s]["price"], row)
        self.assertEqual(self.js(own + ".querySelectorAll('.tde').length"), 4)

    # --- R-G12 (the browser half of DeskStyleAsText's size test)
    def test_r_g12_the_classes_sized_in_px_are_icons(self):
        # DeskStyleAsText exempts a px font-size on an icon (the lead's ruling on review T962 F4) by its classes,
        # ICON: each of them, drawn on the desk or the run, is an icon's svg, and each is drawn somewhere
        found = set()
        for sid in ("main", "pinned", "stale"):
            with self.subTest(sid):
                self.show(self.sc[sid])
                self.no_errors()
                got = self.js("Array.from(document.querySelectorAll('#view-host [data-key=desk] *, #view-host [data-key=run] *'))"
                              ".filter((n) => %s.some((c) => n.classList.contains(c)))"
                              ".map((n) => [n.namespaceURI === 'http://www.w3.org/2000/svg' && n.tagName === 'svg' && n.classList.contains('i'), "
                              "Array.from(n.classList).join(' ')])" % json.dumps(list(DeskStyleAsText.ICON)))
                self.assertEqual([c for ok, c in got if not ok], [], "an exempt class on something other than an icon")
                found |= {c for _, cls in got for c in cls.split() if c in DeskStyleAsText.ICON}
        self.assertEqual(sorted(found), sorted(DeskStyleAsText.ICON), "every exempt class is drawn on these screens")

    # --- R-G7
    def test_r_g7_the_levels_to_the_figure(self):
        own = DESK["own"]["title"]
        for sid, hauled in (("main", False), ("pinned", False), ("haul-main", True), ("haul-pinned", True)):
            with self.subTest(sid):
                m = self.sc[sid]
                self.show(m)
                self.no_errors()
                L = self.js(LEVELS)
                pinned = bool(m["run"])
                self.assertEqual([L["head"], L["btn"]], [None, None], "never")
                self.assertEqual(L["desk"], 4.25 if hauled else None)
                self.assertEqual(L["best"], 4.3 if hauled else 3.4 if pinned else None)
                self.assertEqual([L["for"], L["srcSub"], L["how"]], [2.7, 2.8, 2.75])
                # T958 (the user's drop order, Dec 17): with no haul the first row gives way at 2.5 and the list whole at 2.45
                self.assertEqual(L["lists"]["More routes"], {"level": None if hauled else 2.45,
                                                             "rows": [None if hauled else 2.5] + [4.75 if hauled else 5.25] * 2 + [7.4]})
                self.assertEqual(L["lists"]["Market"], {"level": 4.8 if hauled else 5.2,
                                                        "rows": [None, None] + [4.85 if hauled else 5.3] * 2 + [7.6] * 2})
                self.assertEqual(L["lists"][own], {"level": 7.8, "rows": [None, None, 7.9]})
                if pinned:
                    self.assertEqual([L["title"], L["sum"]], [2.6, 2.55] if hauled else [None, 2.2])
                    self.assertEqual(L["steps"], [["now", None], ["open", 2.45 if hauled else 1.8]])
                    # T958: under a haul the run's when, source and Unpin give way at 2.42, its head line whole at 2.41
                    self.assertEqual([L["runHead"], L["runWhen"], L["unpin"]], [2.41, 2.42, 2.42] if hauled else [None, None, None])
                else:
                    self.assertEqual([L["runHead"], L["runWhen"], L["unpin"]], ["missing"] * 3)
        self.show(self.sc["run-done"])
        self.assertEqual(self.js(LEVELS)["steps"], [["done", 3.9], ["done", 3.9]])
        self.show(self.sc["run-changed"])
        L = self.js(LEVELS)
        self.assertEqual(L["steps"], [["now", None], ["open", 1.8]])
        self.assertIsNone(L["changed"], "the changed line never gives way")
        self.show(put(CT.trade_screens(self.cargo)["h6-usual"], "run-sell"))
        self.assertEqual(self.js(LEVELS)["steps"], [["done", 4.2], ["now", None]])

    def test_r_g7_the_trades_give_way_only_beside_the_desk_or_a_run(self):
        """T958's drop order (the user's, Dec 17): with no haul and the desk or a pinned run drawn, the trades' rows 1 to 3
        and their open-buys line give way at 2.6 and the block whole at 2.4; under a haul the block stays 4.4; with neither
        the desk nor a run, Cargo's own levels: nothing but the rows past the 3rd (6.0). The sums line never gives way."""
        tr = CT.trade_screens(self.cargo)
        g4 = put(tr["g4"], "off")
        hu = put(tr["h6-usual"], "off")
        run_alone = dict(put(tr["g4"], "pinned"), desk=None)
        hauled_desk = dict(self.sc["haul-pinned"], trades=copy.deepcopy(CT.TRADES))     # the haul's own trades have 3 rows
        hu["trades"] = copy.deepcopy(CT.TRADES)
        for sid, m, beside, hauled in (("desk", self.sc["tradepane"], True, False), ("desk and run", self.sc["trades-done"], True, False),
                                       ("run alone", run_alone, True, False), ("neither", g4, False, False),
                                       ("haul, desk", hauled_desk, False, True), ("haul, neither", hu, False, True)):
            with self.subTest(sid):
                n = len(m["trades"]["rows"])
                self.assertGreater(n, 3, "the model has rows past the 3rd")
                self.assertEqual(bool(m["desk"] or m["run"]), sid not in ("neither", "haul, neither"))
                self.show(m)
                self.no_errors()
                L = self.js(LEVELS)
                self.assertEqual(L["trades"], 4.4 if hauled else 2.4 if beside else None)
                self.assertEqual(L["tradeRows"], [2.6 if beside else None] * 3 + [6.0] * (n - 3))
                self.assertEqual(L["tradeOpen"], 2.6 if beside else None if m["trades"]["open"] else "missing")
                self.assertEqual(L["tradeSums"], None, "R-G8: the sums line never gives way")

    def test_ruling_g6_the_ends_by_the_list_s_width(self):
        seen = {}
        for frame in ("P-off", "L-on", "L-off"):
            with self.subTest(frame):
                C.region(self.page, frame, 3000 if frame == "P-off" else 1400)
                self.show(self.sc["main"])
                ends = self.js(ENDS)
                self.assertTrue(ends)
                self.assertEqual([stacked for _, stacked in ends], [w < 1300 for w, _ in ends], ends)
                seen[frame] = ends
        self.assertTrue(all(w < 1300 for w, _ in seen["L-on"]), "the terminal's band on: the list under 1,300 px in a 1,920 px window")
        self.assertTrue(any(w >= 1300 for w, _ in seen["L-off"]), "a list 1,300 px or wider")

    # --- R-G9
    def open_settings(self):
        self.js("document.getElementById('sw-gear').click()")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5))

    def close_settings(self):
        self.js("(() => { const d = document.getElementById('settings'); if (d.open) d.close(); })()")
        time.sleep(T.SETTLE)

    def conf_until(self, conf, value):
        end = time.monotonic() + 10
        while time.monotonic() < end and (json.loads(conf.read_text(encoding="utf-8")).get("trade") or {}).get("enabled") is not value:
            time.sleep(0.2)
        return (json.loads(conf.read_text(encoding="utf-8")).get("trade") or {}).get("enabled")

    def test_r_g9_the_switch(self):
        conf = self.scene.inst.data / "config.json"
        self.open_settings()
        try:
            part = "document.querySelector('section[aria-labelledby=set-td-h]')"
            self.assertTrue(self.page.wait("!!%s && !%s.hidden" % (part, part), 5))
            self.assertTrue(self.js("document.getElementById('set-st-h').closest('.set__part').nextElementSibling === " + part), "right after System stats")
            self.assertEqual(self.js("document.getElementById('set-td-h').textContent"), "Trade desk")
            self.assertEqual(self.js("Array.from(document.querySelectorAll('input[name=tradedesk]')).map((r) => [r.value, r.parentElement.textContent.trim()])"),
                             [["off", "Off"], ["on", "On"]])
            self.assertEqual(self.js("document.getElementById('set-td-help').textContent"), HELP)
            self.assertTrue(self.js("!!document.getElementById('set-td-err')"))
            # on by default since Dec 17 (the user's choice): the switch starts on, then goes off and back on
            self.assertTrue(self.js("document.querySelector('input[name=tradedesk][value=on]').checked"), "on by default")
            self.js("document.querySelector('input[name=tradedesk]').scrollIntoView({block: 'center'})")
            time.sleep(0.2)
            self.page.click("input[name=tradedesk][value=off] + span")
            self.assertIs(self.conf_until(conf, False), False, "posted as trade.enabled")
            self.assertTrue(self.page.wait("document.querySelector('input[name=tradedesk][value=off]').checked", 15), "the message carries it")
            time.sleep(T.SETTLE)
            self.page.click("input[name=tradedesk][value=on] + span")
            self.assertIs(self.conf_until(conf, True), True)
            self.assertTrue(self.page.wait("document.querySelector('input[name=tradedesk][value=on]').checked", 15))
        finally:
            self.close_settings()

    def test_r_g9_no_part_without_the_setting_and_disabled_in_a_replay(self):
        part = "document.querySelector('section[aria-labelledby=set-td-h]')"
        drawn = "(() => { const s = %s; return !!s && !s.hidden && s.getClientRects().length > 0; })()" % part
        self.open_settings()
        try:
            self.assertTrue(self.page.wait(drawn, 5), "drawn for a service that sends it")
            for how, edit in (("no setting", "delete p.service.trade;"), ("replay", "p.service.mode = 'replay';")):
                with self.subTest(how):
                    self.js("(() => { const g = window.__trk, e = g.edit; window.__tdEdit = e;"
                            " g.edit = (p) => { p = e ? e(p) : p; if (p.service) { %s } return p; };"
                            " g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) }); })()" % edit)
                    time.sleep(0.6)
                    try:
                        if how == "no setting":
                            self.assertFalse(self.js(drawn), "no part for a service that sends no such setting")
                        else:
                            self.assertTrue(self.js(drawn))
                            self.assertEqual(self.js("Array.from(document.querySelectorAll('input[name=tradedesk]')).map((r) => r.disabled)"), [True, True])
                    finally:
                        self.js("(() => { const g = window.__trk; g.edit = window.__tdEdit;"
                                " g.fn({ data: g.edit ? JSON.stringify(g.edit(JSON.parse(g.last))) : g.last }); })()")
                        time.sleep(0.6)
                    self.assertTrue(self.js(drawn))
        finally:
            self.close_settings()

    # --- R-G10
    def test_r_g10_travel_s_line(self):
        for sid, others in (("travel", [x["text"] for x in C.STOPS_THERE]), ("travel-alone", [])):
            with self.subTest(sid):
                self.show(self.sc[sid], view="travel")
                self.no_errors()
                lines = self.js("Array.from(document.querySelectorAll('#view-host .cg-there .hlist > li')).filter((n) => n.getClientRects().length)"
                                ".map((n) => [n.classList.contains('td-there'), n.textContent.replace(/\\s+/g, ' ').trim(), window.__td.icon(n)])")
                self.assertEqual(sorted(x[1] for x in lines), sorted(others + [THERE]))
                self.assertEqual([x for x in lines if x[0]], [[True, THERE, "#i-pin"]])
                self.assertEqual(self.js("document.querySelectorAll('#view-host .cg-there').length"), 1, "the block drawn for this one line")
        self.show(dict(copy.deepcopy(self.sc["travel-alone"]), run_there=None), view="travel")
        self.assertEqual(self.js("document.querySelectorAll('#view-host .td-there').length"), 0)


class DeskStyleAsText(unittest.TestCase):
    """R-G12: the desk's rules use the built tokens, no color literal of their own; ruling G6 by the list's width."""

    DESK_SEL = re.compile(r"\.(td|tdh|tdb|tdr|tde|tdck|tdlist|tdl|tdm|tdst|tdrun)(?![a-z0-9])|\.td-(more|run|there)\b")
    COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(|\b(white|black|red|green|blue|orange|yellow|gray|grey|gold)\b")

    def css(self):
        return re.sub(r"/\*.*?\*/", "", (WEB / "style.css").read_text(encoding="utf-8"), flags=re.S)

    def test_r_g12_no_color_literal_in_the_desk_s_rules(self):
        rules = [(s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css()) if self.DESK_SEL.search(s)]
        self.assertGreaterEqual(len(rules), 20, "the desk's rules are in style.css")
        bad = ["%s { %s }" % (sel, decl.strip()) for sel, body in rules for decl in body.split(";")
               if ":" in decl and self.COLOR.search(decl.split(":", 1)[1])]
        self.assertEqual(bad, [])

    # lead's ruling on review T962 F4 (Dec 17): text sizes take the page's tokens only; an icon's glyph size in px
    # is exempt (the sizes come from the mockup's desk.css). An icon rule is one whose every selector's subject
    # carries one of these classes, the classes the page puts on an icon's svg (DeskInTheBrowser checks that).
    ICON = ("i", "tdr__arrow", "tdst__i")
    SIZE = re.compile(r"\d(px|pt|pc|cm|mm|in|q|rem|em|ex|ch|vw|vh|vmin|vmax|%)(?![\w-])"
                      r"|\b(xx-small|x-small|small|medium|large|x-large|xx-large|xxx-large|smaller|larger)\b", re.I)

    def icon_rule(self, sel):
        return all(any(re.search(r"\.%s(?![\w-])" % re.escape(c), re.split(r"\s*[>+~]\s*|\s+", s.strip())[-1]) for c in self.ICON)
                   for s in sel.split(","))

    def test_r_g12_text_sizes_take_the_page_s_tokens(self):
        rules = [(s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css()) if self.DESK_SEL.search(s)]
        bad, icons = [], []
        for sel, body in rules:
            for decl in body.split(";"):
                if ":" not in decl:
                    continue
                prop, val = (x.strip() for x in decl.split(":", 1))
                if prop.lower() not in ("font-size", "font"):
                    continue
                if prop.lower() == "font-size" and re.fullmatch(r"\d+(\.\d+)?px", val) and self.icon_rule(sel):
                    icons.append(sel)
                elif self.SIZE.search(val) or "var(--t-" not in val:
                    bad.append("%s { %s: %s }" % (sel, prop, val))
        self.assertEqual(bad, [], "a text size not from the page's tokens")
        self.assertGreaterEqual(len(icons), 5, "the icons' px sizes are read as icons")
        self.assertFalse(self.icon_rule(".tdb__load") or self.icon_rule(".tdr__meta .i, .tdr__meta") or self.icon_rule(".tdi"),
                         "a text rule is not an icon rule")

    def test_ruling_g6_the_ends_by_a_container_query(self):
        css = self.css()
        self.assertRegex(css, r"@container[^{]*\(\s*(max-)?width\s*(<|:)\s*1300px\s*\)", "a container query at 1,300 px")
        self.assertNotRegex(css, r"@media[^{]*1300px", "not the window's width")


# ---------------------------------------------------------------------------------- the frames (R-G11)
class Frames(Page):
    REGIONS, NAME = BARE, ""

    @classmethod
    def setUpClass(cls):
        cls.start_page()

    def frames(self, ids):
        caps, rows = os.environ.get("DESK_CAPTURES"), []
        try:
            for sid in ids:
                m, view = self.sc[sid], view_of(sid)
                d = m.get("desk")
                for k, (frame, *_) in enumerate(C.FRAMES):
                    for bar in (False, True):
                        want = self.REGIONS[frame][1] - (C.BAR if bar else 0)
                        what = "%s %s%s%s" % (sid, self.NAME, frame, " bar" if bar else "")
                        base = None
                        self.show(m, view=view, bar=bar)
                        got = C.region(self.page, frame, want)
                        if sid in HAULS:            # the same screen without the desk
                            self.show(dict(copy.deepcopy(m), desk=None, run=None), view=view, bar=bar)
                            time.sleep(0.2)
                            base = self.js(MEASURE)
                        self.show(m, view=view, bar=bar)
                        time.sleep(0.2)
                        f = self.js(MEASURE)
                        rows.append("%-14s %-5s %-6s %-4s routes %d market %d best %s head %s btn %s now %s changed %s there %s lists %s "
                                    "gave way %s past %d cut %d over %s"
                                    % (sid, self.NAME.strip("_") or "bare", frame, "bar" if bar else "", f["routes"], f["market"], f["best"], f["head"],
                                       f["btn"], f["now"], f["changed"], f["there"], [(x["cap"][:12], x["n"] - x["cut"], x["more"]) for x in f["lists"]],
                                       sorted(set(f["drawnCut"])), len(f["past"]), len(f["cut"]), f["scrolls"] or f["over"]))
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s%s.png" % (sid, self.NAME, frame, "_bar" if bar else ""))))
                        with self.subTest(what):
                            self.assertEqual(got, [self.REGIONS[frame][0], want], what)
                            self.no_errors()
                            self.assertEqual(self.js(T.SMALL_TYPE), [], what)
                            self.assertEqual(f["past"], [], what)
                            self.assertEqual(f["cut"], [], what + ": R-G8")
                            self.assertFalse(f["scrolls"] or f["over"], what)
                            self.check(sid, m, d, f, base, frame, bar, what)
        finally:
            out = os.environ.get("DESK_MEASURED")
            if out:
                with open(out, "a", encoding="utf-8") as fh:
                    fh.write("\n".join(rows) + "\n")

    def check(self, sid, m, d, f, base, frame, bar, what):
        r = m.get("run")
        if d and not haul(m):
            self.assertTrue(f["head"] and f["btn"], what + ": the desk's head and its button")
            if d["state"] == "ok" and d["best"] and not r:
                self.assertTrue(f["best"], what + ": the best route while nothing is pinned")
        if r:
            if any(s["state"] == "now" for s in r["steps"]):
                self.assertTrue(f["now"], what + ": the step under way")
            if r["changed"]:
                self.assertTrue(f["changed"], what + ": the changed line")
        if base is not None:
            for k in ("hero", "stop", "main"):
                if base[k]:
                    self.assertTrue(f[k], "%s: %s in sight as without the desk" % (what, k))
        if d:
            more = {"More routes": d["more"], "More by the reader": d["more"], "Market": (d["market"] or {}).get("more", 0),
                    (d["own"] or {}).get("title"): (d["own"] or {}).get("more", 0)}
            for x in f["lists"]:
                n = x["cut"] + more.get(x["cap"], 0)
                self.assertEqual(x["more"], "+%d more" % n if n else "", "%s: %s's +N more" % (what, x["cap"]))
        if self.REGIONS is BARE and not bar:
            for key, want in COUNTS.get(sid, {}).items():
                if frame in want:
                    self.assertGreaterEqual(f[key], want[frame], "%s: the design's %s" % (what, key))
            if frame in COUNT_BEST.get(sid, ()):
                self.assertTrue(f["best"], what + ": the design's best route")


HALF = len(STATES) // 2


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class DeskFramesBareA(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(STATES[:HALF])


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class DeskFramesBareB(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(STATES[HALF:])


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class DeskFramesBareCrowded(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(CROWDED + TRAVEL)

    def test_main_in_the_light_look_and_on_the_red_base(self):
        """Captures only, with DESK_CAPTURES: R-G12's tokens followed (looked at, not measured)."""
        caps = os.environ.get("DESK_CAPTURES")
        if not caps:
            self.skipTest("DESK_CAPTURES not set")
        conf = self.scene.inst.data / "config.json"
        keep = conf.read_text(encoding="utf-8")
        try:
            for name, theme in (("light", {"appearance": "light"}), ("red", {"base": "#b83a3a"})):
                c = json.loads(keep)
                c["theme"] = dict(c.get("theme") or {}, **theme)
                conf.write_text(json.dumps(c), encoding="utf-8")
                time.sleep(3)
                self.show(self.sc["main"])
                C.region(self.page, "P-off", BARE["P-off"][1])
                self.show(self.sc["main"])
                Path(caps).mkdir(parents=True, exist_ok=True)
                self.page.screenshot(str(Path(caps) / ("main_P-off_%s.png" % name)))
        finally:
            conf.write_text(keep, encoding="utf-8")
            time.sleep(3)


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class DeskFramesSeatA(Frames, unittest.TestCase):
    REGIONS, NAME = SEAT, "seat_"

    def test_frames(self):
        self.frames(STATES[:HALF])


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class DeskFramesSeatB(Frames, unittest.TestCase):
    REGIONS, NAME = SEAT, "seat_"

    def test_frames(self):
        self.frames(STATES[HALF:])


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class DeskFramesSeatCrowded(Frames, unittest.TestCase):
    REGIONS, NAME = SEAT, "seat_"

    def test_frames(self):
        self.frames(CROWDED + TRAVEL)

    STEPS = r"""
(() => {
  const v = document.getElementById("view").getBoundingClientRect(), run = document.querySelector('#view-host [data-key="run"]');
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const sight = (n) => { if (!drawn(n)) return false; const b = n.getBoundingClientRect(); return b.top >= v.top - 0.5 && b.bottom <= v.bottom + 0.5; };
  return { head: drawn(run && run.querySelector(".tdrun__k")),
           steps: run ? Array.from(run.querySelectorAll(".tdst")).filter(drawn).map((s) => {
             const p = s.querySelector(".tdst__p");
             return { now: s.classList.contains("tdst--now"), sight: sight(p), figs: p ? Array.from(p.children).map((x) => x.textContent) : [] };
           }) : [] };
})()
"""

    def test_r_g8_a_step_keeps_its_source_where_the_run_s_head_gives_way(self):
        # review T962 F1: under a haul, in a seat, in landscape with the bar on, the pinned run's head line gives way
        # (T958's drop order, runHead 2.41); the step under way still draws its price, age and source ("2d UEX"),
        # and so does every other step drawn (R-G8)
        m = self.sc["haul-pinned"]
        want = [[s["price"], s["age"], s["src"]] for s in m["run"]["steps"]]
        for frame in ("L-on", "L-off"):
            with self.subTest(frame):
                height = self.REGIONS[frame][1] - C.BAR
                self.show(m, bar=True)
                self.assertEqual(C.region(self.page, frame, height), [self.REGIONS[frame][0], height])
                self.show(m, bar=True)
                time.sleep(0.2)
                self.no_errors()
                f = self.js(self.STEPS)
                self.assertFalse(f["head"], "the frame where the run's head line gives way")
                self.assertTrue(f["steps"] and f["steps"][0]["now"], "the step under way drawn first")
                self.assertTrue(f["steps"][0]["sight"], "the step under way's figures in sight")
                self.assertEqual([s["figs"] for s in f["steps"]], want[:len(f["steps"])], "each drawn step's price, age and source")


# ---------------------------------------------------------------------------------- old and new meet
@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class OldAndNewMeetInTheBrowser(C.OldAndNewMeetInTheBrowser):
    """Cargo and Travel without `desk`, `run` and `run_there`, and with all three null, draw exactly as the page at
    BASE draws them (its app.js and style.css read from git and served to a second page through the Fetch
    domain), the empty block included."""

    @classmethod
    def setUpClass(cls):
        cls.old_js, cls.old_css = git_blob("dashboard/web/app.js"), git_blob("dashboard/web/style.css")
        if not cls.old_js or not cls.old_css:
            raise unittest.SkipTest("no git with commit %s at hand: the page at BASE cannot be read" % BASE)
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cargo, travel, _ = CT.base_models(holder)
        tr = CT.trade_screens(cargo)
        cls.models = {}
        for name, m in (("cargo", C.screens(cargo)["h1"]), ("cargo~empty", tr["g6"]), ("cargo~goods", tr["g1"]), ("cargo~pane", tr["g4"])):
            a = copy.deepcopy(m)
            for k in NO_DESK:
                a.pop(k, None)
            cls.models[name] = a
            cls.models[name + "~null"] = dict(copy.deepcopy(a), desk=None, run=None)
        v = copy.deepcopy(C.travel_screens(travel)["v2"])
        v.pop("run_there", None)
        cls.models["travel"] = v
        cls.models["travel~null"] = dict(copy.deepcopy(v), run_there=None)
        cls.scene = T.Scene("run_a.log", until="2026-11-27T00:03:10.000Z", settings=T.CONTROLS_SHOWN)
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

    def drawing(self, p, key, frame):
        p.call("Page.bringToFront")             # a page behind the other one is not painted
        C.region(p, frame, C.REGION[frame][1])
        view = key.split("~")[0]
        p.js("window.__trk.show(%s, %s, null)" % (json.dumps(view), json.dumps(self.models[key])))
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10))
        time.sleep(0.4)
        return p.js(C.DRAWING), p.js(C.TEXT)

    def test_old_models_draw_as_main(self):
        for key in self.models:
            for frame in ("P-on", "P-off", "L-off"):
                with self.subTest(key, frame=frame):
                    new, new_text = self.drawing(self.new, key, frame)
                    old, old_text = self.drawing(self.old, key, frame)
                    self.assertTrue(len(old) > 20, "the page at BASE drew the view")
                    self.assertEqual(new, old)
                    self.assertEqual(new_text, old_text)
        self.assertIn("No haul or trade under way", " ".join(self.drawing(self.new, "cargo~empty~null", "P-off")[1]), "the empty block")


if __name__ == "__main__":
    unittest.main()
