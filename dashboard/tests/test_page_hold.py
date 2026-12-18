"""The trade desk's "To sell" block on the page (plan T964 stage SW5, H-G1 to H-G9; the design of T969, built as drawn).

What is checked, in headless Edge over the DevTools protocol (started through tools/headless.py by the harness of
test_page_desk), on that file's service and spy, Cargo fed models made here: test_page_desk's screens with the key
`desk.hold` put in, one scene a state of the design (its models.py, written out here, the design folder is not
tracked) with the plan's values where they moved after the design was drawn (D13, D14, D15, D17, D18), every figure
invented:

- H-G1: every text drawn in `.thold` is a value of the model or one of H-G1's captions, "paid before fees" the bought
  line's; every string of `hold` but its ids, keys, kinds, states, tones and the group's asked text and age is drawn;
  an unknown is "?" in its place; squeezed narrower than SELL AT and `source.text` together, the sell caption line
  keeps SELL AT, the source, "old answer" and the tag at their own widths; a model without `hold`, and with `hold`
  null, draws as the page at BASE (the commit this stage started from);
- H-G2: "Not carrying", Undo and every pin send exactly their body, once, through change(); "Not carrying" disabled
  exactly when `can_dismiss` is not true, a pin with no key disabled; a model string holding markup is drawn as text;
- H-G3: the hold inside the desk after its head and before the best route; "for an empty hold" exactly while
  `hold.lots` has an entry; the best route and "More routes" one unit;
- H-G4: each look by its key alone (`check.tone`, `gain_tone`, `age_tone`, `note_tone`, a group's `check.tone`,
  `earlier`, `here`, `asked.stale`, `state` "ask" for the find icon), never by a word of a value;
- H-G8: the levels (`data-cut`) to the figure, with no haul and under one, with and without a pin;
- H-G9: the lead's total the largest figure of the block, its place the largest text, the gain smaller than the total;
- H-G7: the switch's help sentence (test_page_desk's HELP moved with it; its R-G9 test reads it on the page too);
- R-G12 for the new rules: no color literal, text sizes from the page's tokens (an icon's glyph size in px exempt);
- H-G5, H-G6 and the design's counts: every scene in the four frames, the hand-pick bar off and on, at BARE, and in a
  seat for the eight states the design measured there: nothing scrolls or stands past the view (the contract case
  included), no text under 18 px, no price, age, source, total, gain, `takes`, tag or sell caption clipped; with no
  haul and no pin the parts that never give way in sight; with a pin the step under way in sight and the hold whole or
  not at all; under a haul with nothing pinned the contract as without the desk, the desk whole or not at all;
- with SW4 in the tree: Cargo's model from the real views (test_views_hold.hold_cargo_model()) draws every string of
  `desk.hold` in `.thold`.

With `HOLD_CAPTURES` naming a folder the frames tests write `<state>_<frame>[_seat][_bar].png` there, and
`h-main_P-off_light.png` and `h-main_P-off_red.png`; with `HOLD_MEASURED` naming a file, a JSON line a scene and frame
(its `wrap`, a group's: "old answer" and the tag on a line below the source text; recorded, not asserted).

Run: `python -m unittest discover -s dashboard/tests -p "test_page_hold.py"`."""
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
import test_page_cargo as C
import test_page_cargo_trade as CT
import test_page_desk as D

BASE = "6ed59d2"                      # main when stage SW5 began (SW1, SW2a, SW2b on it)
WEB = D.WEB
BARE, SEAT = D.BARE, D.SEAT

# ---------------------------------------------------------------------------------- the model's words
# (plan T964 5.7 and the design's models.py; every figure and key invented)
SUB = "From the log's kiosk buys and sales; the log cannot see the cargo grid."
SRC_SUB = "minutes assumed, no fuel counted"                                      # D17
SRC = {"kind": "cd", "text": "CargoDeck's prices, checked, before fees", "sub": SRC_SUB}
OWNSRC = {"kind": "own", "text": "The reader's own prices, before fees", "sub": SRC_SUB}
ASKED = {"text": "Asked 7:01 AM", "age": "3 min ago", "stale": False}
ONE = "one source"
EMPTY = "empty then: top price"                                                   # D18
EMPTY_LEAD = "Read 11h ago with the terminal empty: 24,000 is the most it pays, and it pays less as it fills."
NOSHIP_ASK = "No ship known yet: a press asks where your load sells."
NOSHIP_SELL = "No ship known yet: routes need one; this answer is where your load sells."
HELP = ("On: Cargo and Trade have a trade desk. Only a press of its button goes online, to UEX, sc-trade.tools and SC CargoDeck; "
        "it sends your ship, its hold, the names of the commodities you carry and the star system you are in, nothing else about you; "
        "your balance stays on this PC.")
CAPTIONS = ("To sell", "by the log", "Not carrying", "earlier session", "paid before fees", "a SCU", "Sell at", "old answer", "no check",
            "about", "over what you paid", "under what you paid", "Pin this sale", "Pin", "Pinned", "jump", "here", "#", "Undo",
            "for an empty hold", "ok")
NOT_DRAWN = {"id", "key", "kind", "state", "note_kind", "tone", "note_tone", "gain_tone", "age_tone"}     # and asked.text, asked.age


def CK(verdict, notes=(), detail=None, warn=None):
    c = D.CK(verdict, notes, detail)
    if warn is not None:
        c["tone"] = "warn" if warn else None
    return c


def ALONE(origin, notes=()):
    """D13: a row that is `ok` on one origin: amber, "<origin> alone" in its tag, no `one source` note."""
    return CK("ok", notes, origin + " alone", warn=True)


def S(rank, place, system, price, age, src, fetch, gain, trip, check, jump=False, here=False, takes=None, loss=False, old=False, yours=None):
    return {"key": "r%02d%s" % (rank, place[:4].lower().replace(" ", "")), "rank": rank, "place": place, "system": system, "here": here,
            "price": price, "age": age, "age_tone": "warn" if old else None, "src": src, "fetch": fetch, "takes": takes, "gain": gain,
            "gain_tone": "warn" if loss else None, "trip": trip, "jump": jump, "check": check, "yours": yours, "pinned": False}


def G(commodity, amount, bought, paid, per, best, rows, more=0, **kw):
    g = {"id": "h%s7d3e4f6a8b9c0d1e" % commodity[:4].lower().replace(" ", ""), "commodity": commodity, "amount": amount, "of": None,
         "amount_sure": True, "bought": bought, "earlier": False, "sold": None, "paid": paid, "per_scu": per, "ship": "Drake Golem OX",
         "ship_note": None, "check": {"tone": None, "text": "The kiosk listed %s in this ship at %s" % (amount, bought.split(" at ")[0][7:])},
         "can_dismiss": True, "state": "ok", "note": None, "note_kind": None, "note_tone": None, "source": dict(SRC), "asked": dict(ASKED),
         "best": best, "best_note": None, "rows": rows, "more": more}
    g.update(kw)
    return g


def nosell(g, state, note, tone=None):
    g.update(state=state, note=note, note_kind=state, note_tone=tone, source=None, asked=None, best=None, best_note=None, rows=[], more=0)
    return g


BEST = S(1, "Everus Harbor", "Stanton", "18,900", "40m", "scan", "1,209,600", "+569,600", "12 min", CK("ok"))
ROWS = [S(2, "Seraphim Station", "Stanton", "18,400", "2h", "UEX", "1,177,600", "+537,600", "14 min", CK("ok")),
        S(3, "Baijini Point", "Stanton", "18,100", "5h", "UEX", "1,158,400", "+518,400", "9 min", ALONE("UEX")),
        S(4, "Port Tressler", "Stanton", "17,600", "1d", "SCTT", "704,000", "+304,000", "11 min", CK("unconfirmed", ["one scan"]), takes="takes 40 of 64 SCU")]
LONG_NOTE = "A kiosk at 7:02 PM listed 3 loads in the Drake Golem Teach's Special (48 SCU in all) the log cannot name as bought."
D20 = "ours 111,000 UEX 23h"            # a 20-character detail
assert len(D20) == 20


def main_group():
    return G("Beryl", "64 SCU", "Bought 6:52 AM at Area18", "640,000", "10,000", copy.deepcopy(BEST), copy.deepcopy(ROWS), 3)


def hold(*lots, notes=(), gone=None, more=0):
    return {"lots": list(lots), "more": more, "notes": [{"kind": k, "tone": t, "text": x} for k, t, x in notes], "gone": gone, "sub": SUB}


def hold_state(name):
    """(hold, the desk state of test_page_desk, the base screen of test_page_cargo_trade) of one scene."""
    g = main_group()
    base, ds = "g6", "main"
    if name == "h-main":
        h = hold(g)
    elif name == "h-ask":
        nosell(g, "ask", "A press of the desk's button asks where this sells. Cargo's other prices are the UEX snapshot of Dec 9.")
        g["check"] = None
        h, ds = hold(g), "never"
    elif name == "h-asking":
        h, ds = hold(g), "asking"
    elif name == "h-stale":
        g["asked"] = {"text": "Asked 7:01 AM", "age": "34 min ago", "stale": True}
        h, ds = hold(g), "stale"
    elif name == "h-three":
        g2 = G("Laranite", "40 SCU", "Bought 6:58 AM at Area18", "108,400", "2,710",
               S(1, "Baijini Point", "Stanton", "3,140", "1h", "UEX", "125,600", "+17,200", "9 min", CK("ok")),
               [S(2, "Port Tressler", "Stanton", "3,050", "3h", "scan", "122,000", "+13,600", "11 min", ALONE("scan"))], 4)
        g3 = G("Agricium", "20 SCU", "Bought 7:00 AM at Area18", "49,600", "2,480",
               S(1, "Ruin Station", "Pyro", "3,050", "3h", "scan", "61,000", "+11,400", "24 min", CK("ok"), jump=True),
               [S(2, "Everus Harbor", "Stanton", "2,940", "1d", "UEX", "58,800", "+9,200", "12 min", CK("ok"))], 2)
        g["amount"], g["check"]["text"] = "20 SCU", "The kiosk listed 20 SCU in this ship at 6:52 AM"
        for r in [g["best"]] + g["rows"]:
            r["takes"] = None
        g["best"].update(fetch="378,000", gain="+178,000")
        for r, (f, x) in zip(g["rows"], (("368,000", "+168,000"), ("362,000", "+162,000"), ("352,000", "+152,000"))):
            r.update(fetch=f, gain=x)
        g["paid"] = "200,000"
        h = hold(g, g2, g3)
    elif name == "h-six":
        h = hold_state("h-three")[0]
        h["lots"] += [nosell(G("Tin", "8 SCU", "Bought 7:02 AM at Area18", "8,000", "1,000", None, []), "not_asked",
                             "Not asked about: a press asks for the three largest loads."),
                      nosell(G("Quartz", "4 SCU", "Bought 7:03 AM at Area18", "5,800", "1,450", None, []), "not_asked",
                             "Not asked about: a press asks for the three largest loads.")]
        h["more"] = 1
        h["notes"] = [{"kind": "cap", "tone": None, "text": "Trades before 6:12 AM are no longer in the list."}]
    elif name == "h-partsure":
        g.update(amount="?", amount_sure=False, of="of 64", sold="a sale of 30 as logged")
        for r in [g["best"]] + g["rows"]:
            r.update(fetch="?", takes=None, gain="?")
        h = hold(g)
    elif name == "h-partok":
        g.update(amount="34 SCU", of="of 64", sold="30 sold 7:02 AM, as logged")
        g["best"].update(fetch="642,600", gain="+302,600")
        h = hold(g)
    elif name == "h-nocd":
        g.update(source=dict(OWNSRC), note="CargoDeck did not answer (network); these are the reader's own prices.", note_kind="no_cd", note_tone="warn")
        for r in [g["best"]] + g["rows"]:
            r["check"], r["flags"] = None, []
        g["rows"][1]["flags"] = ["one scan", ONE]
        h = hold(g)
    elif name == "h-trust":         # the lead not rank 1; rank 1 on one origin, old; a row differs, on two origins, read empty
        r1 = S(1, "Seraphim Station", "Stanton", "21,000", "11h", "UEX", "1,344,000", "+704,000", "14 min", ALONE("UEX"), old=True)
        b = copy.deepcopy(BEST)
        b["rank"] = 2
        r3 = S(3, "Baijini Point", "Stanton", "18,100", "9h", "UEX + scan", "1,158,400", "+518,400", "9 min",
               CK("differs", ["sources differ", EMPTY], "ours 11,000 UEX 1d"), old=True)
        r4 = copy.deepcopy(ROWS[2])
        g.update(best=b, rows=[r1, r3, r4], best_note="Rank 1, Seraphim Station at 21,000, rests on UEX alone, 11h old; this is the highest price two sources agree on.")
        h = hold(g)
    elif name == "h-onesource":     # no row backed by two: the lead with its warning; the kiosk paid you here
        b = S(1, "Everus Harbor", "Stanton", "20,000", "11h", "UEX", "1,280,000", "+640,000", "12 min", ALONE("UEX"), old=True,
              yours="The kiosk paid you 17,286 a SCU here at 6:35 AM, as logged.")
        g.update(best=b, best_note="No price is backed by a second source: this one is UEX's alone, 11h old.")
        for r in g["rows"]:
            r["check"] = ALONE(r["src"])
        h = hold(g)
    elif name == "h-emptylead":     # D18: a confirmed lead, old, read at an empty terminal: the lead's sentence
        b = S(1, "Rod's Fuel 'N Supplies", "Pyro", "24,000", "11h", "UEX + scan", "1,536,000", "+896,000", "18 min", CK("ok", [EMPTY]),
              jump=True, old=True)
        g.update(best=b, best_note=EMPTY_LEAD)
        h = hold(g)
    elif name == "h-loss":
        g.update(paid="1,280,000", per_scu="20,000")
        g["best"].update(gain="-70,400", gain_tone="warn")
        for r, x in zip(g["rows"], ("-102,400", "-121,600", "-96,000")):
            r.update(gain=x, gain_tone="warn")
        h = hold(g)
    elif name == "h-earlier":       # an earlier session's load (D14: the day, no "an earlier session"), in another ship
        g.update(earlier=True, bought="Bought Dec 16 at Levski",
                 ship_note="in the Drake Golem OX; you are in the Anvil C8R Pisces Rescue",
                 check={"tone": "warn", "text": "A kiosk at 7:02 AM listed other cargo in this ship (40 SCU); the log says 64."})
        h = hold(g)
    elif name == "h-longest":       # the longest values at once
        g.update(commodity="Recycled Material Composite", amount="6,144 SCU", of="of 6,200", sold="30 sold 7:02 PM, as logged",
                 bought="Bought Dec 16 at People's Service Station Alpha", earlier=True, paid="183,120,000",
                 per_scu="29,800", ship="Drake Golem Teach's Special", ship_note="in the Drake Golem OX; you are in the Anvil C8R Pisces Rescue",
                 best_note="Rank 1, People's Service Station Alpha at 31,000, rests on UEX alone, 11h old; this is the highest price two sources agree on.")
        g["asked"]["stale"] = True
        g["best"].update(place="HUR-L4 Melodic Fields Station", src="UEX + SCTT + scan", fetch="183,120,000", gain="-1,250,000", gain_tone="warn",
                         takes="takes 40 of 62 SCU", check=CK("differs", ["one scan", ONE], D20))
        g["rows"][0].update(place="People's Service Station Alpha", system="Stanton", src="UEX + SCTT + scan", fetch="183,120,000",
                            gain="-1,250,000", gain_tone="warn", check=CK("differs", ["one scan", "stale", "sources differ", EMPTY], "ours 11,000 UEX 1d"),
                            takes="takes 40 of 62 SCU", age="23h", age_tone="warn")
        h = hold(g, notes=[("unnamed", "warn", LONG_NOTE)])
    elif name == "h-misc":          # none, failed, unnamed; the hold's three notes
        g1 = nosell(main_group(), "none", "No auto-loading station or city is known to buy this.")
        g2 = nosell(G("Laranite", "40 SCU", "Bought 6:58 AM at Area18", "108,400", "2,710", None, []), "failed",
                    "Could not ask where this sells at 7:01 AM: CargoDeck and UEX did not answer (is the PC online?)", "warn")
        g3 = nosell(G("?", "12 SCU", "Bought 7:00 AM at ?", "9,600", "800", None, []), "unnamed", "The reference table does not name this commodity.")
        g3.update(ship="?", ship_note="bought with manual loading: the log does not say where the boxes are", check=None)
        h = hold(g1, g2, g3, notes=[("unnamed", "warn", "A kiosk at 7:02 AM listed 1 load in the Drake Golem OX (8 SCU) the log cannot name."),
                                    ("lost", "warn", "20 SCU Tin was in the Drake Golem OX, destroyed 6:41 AM (as logged)."),
                                    ("cap", None, "Trades before 6:12 AM are no longer in the list.")])
    elif name == "h-undo":
        h = hold(gone={"id": g["id"], "text": "Taken off the desk: 64 SCU Beryl, bought 6:52 AM"})
    elif name == "h-pinned":
        g["best"]["pinned"] = True
        h, ds = hold(g), "pinned"
    elif name == "h-noship":        # H-M11: an answer in hand whose routes are null and whose sell part is not
        h, ds = hold(g), "noship-hold"
    elif name == "h-noship-ask":    # H-M11: no ship, before an answer: no sell rows
        nosell(g, "ask", "A press of the desk's button asks where this sells.")
        h, ds = hold(g), "noship-ask"
    elif name == "h-haul":
        h, base = hold(g), "h6-usual"
    elif name == "h-haul-pinned":
        g["best"]["pinned"] = True
        h, base, ds = hold(g), "h6-usual", "pinned"
    elif name == "h-cargo":         # Cargo's older trade lines with the hold: no other sell place for Beryl (H-M8)
        h, base = hold(g), "g4"
    else:
        raise KeyError(name)
    return h, ds, base


SELL_RUN = {"title": "Sell 64 SCU Beryl at Everus Harbor", "pinned": "Pinned 7:04 AM", "source": "The log's buy; CargoDeck's price, checked",
            "steps": [{"what": "buy", "state": "done", "text": "Buy 64 SCU Beryl", "place": "Area18", "system": "Stanton", "price": "10,000",
                       "age": "27m", "src": "log", "here": False, "done": "Bought 6:52 AM, as logged"},          # D15
                      {"what": "sell", "state": "now", "text": "Sell 64 SCU Beryl", "place": "Everus Harbor", "system": "Stanton",
                       "price": "18,900", "age": "40m", "src": "scan", "here": False, "done": None}],
            "cost": "640,000", "over_balance": False, "net": "+569,600", "net_how": "by the listed price, less the log's buy, before fees",
            "check": CK("ok"), "changed": None, "finished": False}

STATES = ("h-main", "h-ask", "h-asking", "h-stale", "h-three", "h-six", "h-partsure", "h-partok", "h-nocd", "h-trust", "h-onesource",
          "h-emptylead", "h-loss", "h-earlier", "h-longest", "h-misc", "h-undo", "h-pinned", "h-noship", "h-noship-ask", "h-haul",
          "h-haul-pinned", "h-cargo")
IN_A_SEAT = ("h-main", "h-three", "h-trust", "h-longest", "h-pinned", "h-haul", "h-haul-pinned", "h-cargo")     # measured.jsonl's
HAULS = {"h-haul", "h-haul-pinned"}


def screens(trade_sc):
    """{scene: Cargo's model} with the hold in its desk."""
    out = {}
    for name in STATES:
        hd, ds, base = hold_state(name)
        m = copy.deepcopy(trade_sc[base])
        if ds in ("noship-hold", "noship-ask"):
            d, run = D.desk_state("main")
            d.update(state="never", ask_word="Find routes", can_ask=True, **copy.deepcopy(D.EMPTY_ANSWER))
            d["for"].update(ship="?", hold="?")
            D.note(d, "no_ship", NOSHIP_SELL if ds == "noship-hold" else NOSHIP_ASK)
        else:
            d, run = D.desk_state(ds)
        d["hold"] = hd
        if name in ("h-pinned", "h-haul-pinned"):
            run = copy.deepcopy(SELL_RUN)
            d["best"]["pinned"] = False
        m["desk"], m["run"] = d, run
        if name == "h-cargo":
            m["trade"] = dict(m["trade"], best=[])    # H-M8: the older best lines for the carried commodity are not there
        out[name] = m
    return out


def drawn_strings(x, path=(), out=None):
    """Every string of a hold the page draws: all but the ids, keys, kinds, states, tones, and the group's asked text and age."""
    out = [] if out is None else out
    if isinstance(x, dict):
        for k, v in x.items():
            if k in NOT_DRAWN or (path and path[-1] == "asked" and k in ("text", "age")):
                continue
            drawn_strings(v, path + (k,), out)
    elif isinstance(x, list):
        for v in x:
            drawn_strings(v, path, out)
    elif isinstance(x, str):
        out.append((x, "/".join(path)))
    return out


def git_blob(path):
    """The file `path` (from the repo root) at BASE, or None when no git or no such commit is at hand."""
    try:
        r = subprocess.run(["git", "show", "%s:%s" % (BASE, path)], cwd=str(Path(__file__).resolve().parent), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


# ---------------------------------------------------------------------------------- the page's probes
# the levels of the hold's parts (data-cut), group by group; "missing" for a part not drawn at all
LEVELS = r"""
(() => {
  const host = document.getElementById("view-host");
  const lv = (n) => (!n ? "missing" : n.dataset.cut === undefined ? null : Number(n.dataset.cut));
  const tx = (n) => n.textContent.replace(/\s+/g, " ").trim();
  const hold = host.querySelector(".thold");
  return {
    desk: lv(host.querySelector('[data-key="desk"]')), hold: lv(hold), route: lv(host.querySelector(".tdroute")),
    hsub: lv(hold && hold.querySelector(".thold__h .tdlist__sub")), gone: lv(hold && hold.querySelector(".thold__gone")),
    notes: hold ? Array.from(hold.querySelectorAll(":scope > .cln")).map((p) => [tx(p), lv(p)]) : [],
    groups: hold ? Array.from(hold.querySelectorAll(".thl")).map((g) => ({
      lot: lv(g), by: lv(g.querySelector(".thl__by")), dismiss: lv(g.querySelector('[data-td="gone"]')),
      lines: Array.from(g.querySelectorAll(":scope > .cln")).map((p) => [tx(p), lv(p)]),
      sell: lv(g.querySelector(".thsell")), ssub: lv(g.querySelector(".thsell__sub")), lead: lv(g.querySelector(".thb")),
      pin: lv(g.querySelector('.thb [data-td="pin"]')),
      leadLines: Array.from(g.querySelectorAll(".thb > .thb__line")).map((p) => [tx(p), lv(p)]),
      rows: Array.from(g.querySelectorAll(".ths")).map(lv) })) : []
  };
})()
"""
# what the frames test reads of the hold: in sight, clipped, the counts, the sell caption's lines
HOLD = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const vr = v.getBoundingClientRect();
  const drawn = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const sight = (n) => { if (!drawn(n)) return false; const b = n.getBoundingClientRect(); return b.height > 0 && b.top >= vr.top - 0.5 && b.bottom <= vr.bottom + 0.5; };
  const q = (root, s) => (root ? root.querySelector(s) : null);
  const opt = (root, s) => (q(root, s) ? sight(q(root, s)) : null);
  const tx = (n) => (drawn(n) ? n.textContent.replace(/\s+/g, " ").trim() : "");
  // H-G5: a price, an age, a source, a total, a gain, `takes`, a tag, the sell caption's source text and "old answer"
  // never shrink or are cut: the figures themselves measured, against their own box and every clipping ancestor
  const clipped = [];
  for (const el of host.querySelectorAll(".th__keep, .th__keep > *, .thb__fetch, .thb__fetch > b, .th__gain, .th__gain > b, .thb__takes, "
                                         + ".thold .tdck, .tdroute .tdck, .thsell__k > b, .thsell__old")) {
    if (!drawn(el)) continue;
    let at = el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1;
    const b = el.getBoundingClientRect();
    for (let a = el.parentElement; a && !at && a !== host; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX === "visible" && s.overflowY === "visible") continue;
      const r = a.getBoundingClientRect();
      at = b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5;
    }
    if (at) clipped.push(el.className + ": " + el.textContent.trim());
  }
  const hold = host.querySelector(".thold"), desk = host.querySelector('[data-key="desk"]');
  const groups = hold ? Array.from(hold.querySelectorAll(".thl")).map((g) => {
    const b = q(g, ".thb"), k = q(g, ".thsell__k");
    let wrap = null;
    if (drawn(k)) {
      // a wrap is "old answer" and the tag on a line below the source text (H-G1): the end starts under the text's
      // bottom. Tops alone differ by up to 5 px on one line, a caption and a framed tag on one baseline (T976)
      const src = q(k, ":scope > b"), end = q(k, ":scope > .thsell__end");
      wrap = drawn(src) && drawn(end) ? end.getBoundingClientRect().top >= src.getBoundingClientRect().bottom - 1 : false;
    }
    const rows = Array.from(g.querySelectorAll(".ths"));
    return {
      first: g.classList.contains("thl--first"), line: g.classList.contains("thl--line"), drawn: drawn(g),
      lot: sight(q(g, ".thl__k")), c: sight(q(g, ".thl__c")), n: sight(q(g, ".thl__n")), of: opt(g, ".thl__of"), early: opt(g, ".thl__early"),
      sellk: k ? sight(k) : null, sellb: opt(g, ".thsell__k > b"), tag: opt(g, ".thsell__k .tdck"), old: opt(g, ".thsell__old"), wrap: wrap,
      lead: b ? { all: sight(b), place: sight(q(b, ".thb__p")), price: sight(q(b, ".thb__keep b")), age: sight(q(b, ".thb__keep .th__age")),
                  src: sight(q(b, ".thb__keep .th__src")), total: sight(q(b, ".thb__fetch b")), gain: sight(q(b, ".th__gain")) } : null,
      warn: Array.from(g.querySelectorAll(".cln--warn")).filter(drawn).map(sight),
      rows: rows.filter(sight).length, rowsCut: rows.filter((r) => !drawn(r)).length, sellDrawn: drawn(q(g, ".thsell")),
      more: tx(q(g, ".thsell .td-more"))
    };
  }) : [];
  const lines = hold ? Array.from(hold.querySelectorAll(".thl--line")) : [];
  return {
    hold: !!hold, holdDrawn: drawn(hold), holdSight: sight(hold), cap: sight(q(hold, ".thold__h")),
    gone: opt(hold, ".thold__gone"), undo: opt(hold, '[data-td="undo"]'),
    notesWarn: hold ? Array.from(hold.querySelectorAll(":scope > .cln--warn")).filter(drawn).map(sight) : [],
    groups: groups, linesCut: lines.filter((n) => !drawn(n)).length, holdMore: tx(q(hold, ".thlots > .td-more")),
    clipped: clipped, deskDrawn: drawn(desk), route: sight(host.querySelector(".tdroute .tdb"))
  };
})()
"""
# H-G9: computed type sizes on the lead (a figure: an element of the class `num`)
SIZES = r"""
(() => {
  const hold = document.querySelector("#view-host .thold");
  const fs = (n) => parseFloat(getComputedStyle(n).fontSize);
  const own = (n) => Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.textContent.trim());
  const els = Array.from(hold.querySelectorAll("*")).filter((n) => !n.closest("svg") && n.getClientRects().length && own(n));
  const total = hold.querySelector(".thl--first .thb__fetch b"), place = hold.querySelector(".thl--first .thb__p");
  const gain = hold.querySelector(".thl--first .thb .th__gain b");
  const figs = els.filter((n) => n.classList.contains("num") && n !== total), words = els.filter((n) => !n.classList.contains("num") && n !== place);
  return { total: fs(total), totalFig: total.classList.contains("num"), place: fs(place), gain: fs(gain),
           fig: Math.max(...figs.map(fs)), figAt: figs.map((n) => fs(n) + " " + n.className).sort().pop(),
           word: Math.max(...words.map(fs)) };
})()
"""
ORDER = r"""
(() => {
  const d = document.querySelector('#view-host [data-key="desk"]');
  const a = d && d.querySelector(".tdh"), h = d && d.querySelector(".thold"), b = d && d.querySelector(".tdb");
  const before = (x, y) => !!(x && y && (x.compareDocumentPosition(y) & Node.DOCUMENT_POSITION_FOLLOWING));
  const unit = d && d.querySelector(".tdroute");
  return { headFirst: before(a, h), bestAfter: before(h, b), inDesk: !!h,
           unit: !!unit && unit.contains(b) && unit.contains(window.__td.list("More routes")) };
})()
"""


# the widths of the first group's SELL AT, source text, "old answer" and tag, before and with its caption line `%d` px wide
SQUEEZE = r"""
((w) => {
  const k = document.querySelector("#view-host .thl--first .thsell__k");
  const sel = [":scope > .cap", ":scope > b", ".thsell__old", ".thsell__end .tdck"];
  const widths = () => sel.map((s) => { const n = k ? k.querySelector(s) : null; return n ? Math.round(n.getBoundingClientRect().width * 10) / 10 : null; });
  const before = widths();
  if (k) k.style.width = w + "px";
  const after = widths();
  if (k) k.style.width = "";
  return { before: before, after: after };
})(%d)
"""


class HoldPage(D.Page):
    """test_page_desk's page (its service, Edge, the spy), with the scenes of this file."""

    @classmethod
    def start_page(cls):
        super(HoldPage, cls).start_page()
        cls.trade = CT.trade_screens(cls.cargo)
        cls.hs = screens(cls.trade)

    def press(self, sel):           # as test_page_desk's: exactly what is sent, once, and nothing drawn before the next message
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

    def count(self, sel):
        return self.js("document.querySelectorAll(%s).length" % json.dumps(", ".join("#view-host " + s.strip() for s in sel.split(","))))


@unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class HoldInTheBrowser(HoldPage, unittest.TestCase):
    """The hold's states, its presses, its looks and its levels, in a roomy region (nothing gives way for want of room)."""

    @classmethod
    def setUpClass(cls):
        cls.start_page()

    def setUp(self):
        C.region(self.page, "P-off", 3000)
        self.js("window.__td.sent = []; window.__td.answer = {status: 200, body: {ok: true, started: true}}; window.__trk.reqs = []")

    def shown(self, sid, edit=None):
        m = copy.deepcopy(self.hs[sid])
        if edit:
            edit(m["desk"]["hold"])
        self.show(m)
        self.no_errors()
        return m

    # --- H-G1
    def test_h_g1_every_text_is_the_model_s_or_a_caption(self):
        for sid in ("h-main", "h-trust", "h-longest", "h-misc", "h-onesource", "h-emptylead", "h-earlier", "h-nocd", "h-six", "h-undo",
                    "h-partsure", "h-stale", "h-pinned", "h-loss", "h-ask"):
            with self.subTest(sid):
                m = self.shown(sid)
                hd = m["desk"]["hold"]
                words = D.values(hd) | set(CAPTIONS)
                drawn = self.texts(".thold")
                self.assertTrue(drawn, "the hold is drawn")
                self.assertEqual([x for x in drawn if D.leftover(x, words)], [], "words the model did not send")
                if sid in ("h-main", "h-trust", "h-longest", "h-misc"):
                    text = " ".join(drawn)
                    self.assertEqual([p for s, p in drawn_strings(hd) if s not in text], [], "every string of the hold is drawn")
                    self.assertNotIn("3 min ago", text, "the group's asked.age is not drawn (D-H2)")

    def test_h_g1_paid_before_fees(self):
        self.shown("h-main")
        self.assertIn("paid before fees 640,000", self.line(".thl--first .thl__by"), "the bought line's caption (D17)")
        self.assertIn("10,000 a SCU", self.line(".thl--first .thl__by"))

    def test_h_g1_sell_at_and_the_source_never_shrink(self):
        """H-G1: squeezed below "SELL AT" and `source.text` together, the caption line keeps SELL AT, the source, "old
        answer" and the tag at their own widths (only `source.sub` gives way). The frames never squeeze it that far, so
        a source that may shrink passed them (T976's mutation 11)."""
        self.shown("h-longest")
        w = self.js(SQUEEZE % 200)
        self.assertTrue(all(x for x in w["before"]), "SELL AT, the source, old answer and the tag are drawn: %s" % w["before"])
        self.assertLess(200, w["before"][0] + w["before"][1], "the squeeze is real: SELL AT and the source need more than 200 px")
        self.assertEqual(w["after"], w["before"], "SELL AT, the source, old answer, the tag: widths before and squeezed")

    def test_h_g1_an_unknown_is_a_question_mark_in_its_place(self):
        for path, sel in (("best/price", ".thl--first .thb__keep b"), ("best/age", ".thl--first .thb__keep .th__age"),
                          ("best/src", ".thl--first .thb__keep .th__src"), ("best/fetch", ".thl--first .thb__fetch b"),
                          ("best/gain", ".thl--first .thb .th__gain b"), ("best/place", ".thl--first .thb__p"),
                          ("best/system", ".thl--first .thb__s"), ("commodity", ".thl--first .thl__c"),
                          ("amount", ".thl--first .thl__n"), ("source/text", ".thl--first .thsell__k > b")):
            with self.subTest(path):
                keys = path.split("/")

                def put(hd, keys=keys):
                    at = hd["lots"][0]
                    for k in keys[:-1]:
                        at = at[k]
                    at[keys[-1]] = None
                m = self.shown("h-main")
                at = m["desk"]["hold"]["lots"][0]
                for k in keys:
                    at = at[k]
                self.assertEqual(self.line(sel), at, "the probe reads the key's own element")
                self.shown("h-main", put)
                self.assertEqual(self.line(sel), "?", path)

    # --- H-G2
    def test_h_g2_the_presses_send_exactly_their_bodies(self):
        m = self.shown("h-main")
        g = m["desk"]["hold"]["lots"][0]
        self.assertEqual(self.press('#view-host .thl--first [data-td="gone"]'), [{"path": "/api/trade/gone", "body": {"lot": g["id"], "gone": True}}])
        self.assertEqual(self.press('#view-host .thl--first .thb [data-td="pin"]'), [{"path": "/api/trade/pin", "body": {"key": g["best"]["key"]}}])
        self.js("document.querySelectorAll('#view-host .thl--first .ths')[1].querySelector('[data-td=\"pin\"]').setAttribute('data-probe', 'x')")
        self.assertEqual(self.press('#view-host [data-probe="x"]'), [{"path": "/api/trade/pin", "body": {"key": g["rows"][1]["key"]}}])
        m = self.shown("h-three")
        g2 = m["desk"]["hold"]["lots"][1]
        self.js("document.querySelectorAll('#view-host .thl')[1].querySelector('[data-td=\"gone\"]').setAttribute('data-probe', 'y')")
        self.assertEqual(self.press('#view-host [data-probe="y"]'), [{"path": "/api/trade/gone", "body": {"lot": g2["id"], "gone": True}}],
                         "the 2nd load's own id")
        m = self.shown("h-undo")
        self.assertEqual(self.press('#view-host .thold [data-td="undo"]'),
                         [{"path": "/api/trade/gone", "body": {"lot": m["desk"]["hold"]["gone"]["id"], "gone": False}}])
        self.shown("h-pinned")
        self.assertEqual(self.press('#view-host .thl--first .thb [data-td="pin"]'), [{"path": "/api/trade/pin", "body": {"key": None}}],
                         "a pinned row's pin")
        self.assertEqual(self.line('.thl--first .thb [data-td="pin"]'), "Pinned")

    def test_h_g2_disabled_exactly_when_it_cannot_be_pressed(self):
        for can, disabled in ((True, False), (False, True), (None, True), ("true", True)):
            with self.subTest(can_dismiss=can):
                def edit(hd, can=can):
                    hd["lots"][0]["can_dismiss"] = can
                self.shown("h-main", edit)
                self.assertEqual(self.count('.thl--first [data-td="gone"]'), 1)
                self.assertEqual(self.js("document.querySelector('#view-host .thl--first [data-td=\"gone\"]').disabled"), disabled)

        def nokey(hd):
            hd["lots"][0]["best"]["key"] = None
            hd["lots"][0]["rows"][0]["key"] = None
        self.shown("h-main", nokey)
        self.assertTrue(self.js("document.querySelector('#view-host .thl--first .thb [data-td=\"pin\"]').disabled"), "a pin with no key")
        self.assertTrue(self.js("document.querySelector('#view-host .thl--first .ths [data-td=\"pin\"]').disabled"))
        self.assertFalse(self.js("document.querySelectorAll('#view-host .thl--first .ths [data-td=\"pin\"]')[1].disabled"), "a key: enabled")

    def test_h_g2_a_model_string_is_drawn_as_text(self):
        def edit(hd):
            hd["lots"][0]["commodity"] = "<b>x</b> &amp; Beryl"
            hd["lots"][0]["best"]["place"] = "<i>y</i> &amp; Everus"
            hd["notes"] = [{"kind": "cap", "tone": None, "text": "<img src=x onerror=alert(1)> &amp; note"}]
        self.shown("h-main", edit)
        texts = self.texts(".thold")
        for s in ("<b>x</b> &amp; Beryl", "<i>y</i> &amp; Everus", "<img src=x onerror=alert(1)> &amp; note"):
            self.assertIn(s, texts)
        self.assertEqual(self.count(".thold b b, .thold img, .thold i"), 0)
        self.assertEqual(self.js("window.__guard.markup"), [])

    # --- H-G3
    def test_h_g3_where_the_hold_stands(self):
        for sid in ("h-main", "h-pinned", "h-haul", "h-three", "h-noship", "h-trust"):
            with self.subTest(sid):
                m = self.shown(sid)
                o = self.js(ORDER)
                self.assertTrue(o["inDesk"], "inside the desk")
                self.assertTrue(o["headFirst"], "after the desk's head")
                if m["desk"]["best"]:
                    self.assertTrue(o["bestAfter"], "before the best route")
                    self.assertTrue(o["unit"], "the best route and More routes one unit")
                if m["run"]:
                    keys = self.js(D.KEYS)
                    self.assertLess(keys.index("run"), keys.index("desk"), "a pinned run above the desk")

    def test_h_g3_for_an_empty_hold_exactly_while_a_load_is_listed(self):
        self.shown("h-main")
        self.assertEqual(self.texts(".tdb .tdb__empty"), ["for an empty hold"])
        self.shown("h-undo")
        self.assertEqual(self.count(".tdb__empty"), 0, "no load: no caption")
        self.assertNotIn("for an empty hold", self.js("document.getElementById('view-host').innerText"))
        for sid, m in self.sc.items():
            if D.view_of(sid) != "cargo":
                continue
            with self.subTest(sid):
                self.show(m)
                self.assertEqual(self.count(".tdb__empty"), 0)
                self.assertNotIn("for an empty hold", self.js("document.getElementById('view-host').innerText"))

    # --- H-G4
    def look(self, sel, cls):
        return self.js("(() => { const n = document.querySelector(%s); return n ? n.classList.contains(%s) : 'missing'; })()"
                       % (json.dumps("#view-host " + sel), json.dumps(cls)))

    def test_h_g4_a_row_s_bar_and_tag_by_check_tone_alone(self):
        for verdict, notes, tone in (("ok", [], "warn"), ("ok", [], None), ("differs", ["sources differ"], None), ("ok", [ONE], None),
                                     ("unconfirmed", ["one scan"], "warn")):
            with self.subTest(verdict=verdict, notes=notes, tone=tone):
                def edit(hd, verdict=verdict, notes=notes, tone=tone):
                    for r in (hd["lots"][0]["best"], hd["lots"][0]["rows"][0]):
                        r["check"] = {"verdict": verdict, "tone": tone, "detail": "x 1" if tone else None, "notes": list(notes)}
                self.shown("h-main", edit)
                warn = tone == "warn"
                self.assertEqual(self.look(".thl--first .thb", "thb--warn"), warn, "the lead's bar")
                self.assertEqual(self.look(".thl--first .ths", "ths--warn"), warn, "a row's bar")
                self.assertEqual(self.count(".thl--first .thsell__k .tdck--warn"), int(warn), "the lead's tag in the caption line")
                self.assertEqual(self.js("document.querySelector('#view-host .thl--first .ths').querySelectorAll('.tdck--warn').length"),
                                 int(warn), "the row's own tag")
                if warn:
                    self.assertIn("x 1", self.texts(".thl--first .thsell__k .tdck--warn"), "the tag reads `detail`")
                for n in notes:
                    self.assertIn(n, self.texts(".thl--first .ths .tdr__notes"), "a row's notes as the desk draws them")

    def test_h_g4_gain_age_note_check_by_their_tones(self):
        for tone in ("warn", None):
            with self.subTest(tone=tone):
                def edit(hd, tone=tone):
                    g = hd["lots"][0]
                    g["best"]["gain_tone"] = g["rows"][0]["gain_tone"] = tone
                    g["best"]["age_tone"] = g["rows"][0]["age_tone"] = tone
                    g["check"]["tone"] = tone
                    g.update(note="CargoDeck did not answer (network); these are the reader's own prices.", note_tone=tone, note_kind="no_cd")
                self.shown("h-main", edit)
                warn = tone == "warn"
                self.assertEqual(self.look(".thl--first .thb .th__gain", "th__gain--warn"), warn)
                self.assertEqual(self.look(".thl--first .ths .th__gain", "th__gain--warn"), warn)
                gain = " ".join(self.texts(".thl--first .thb .th__gain"))
                self.assertIn("under what you paid" if warn else "over what you paid", gain)
                self.assertNotIn("over what you paid" if warn else "under what you paid", gain)
                self.assertEqual(self.look(".thl--first .thb .th__age", "th__age--old"), warn)
                self.assertEqual(self.look(".thl--first .ths .th__age", "th__age--old"), warn)
                lines = self.js("Array.from(document.querySelectorAll('#view-host .thl--first > .cln')).map((p) => [p.textContent.trim(), "
                                "p.classList.contains('cln--warn')])")
                self.assertEqual(sorted(lines), sorted([[x, warn] for x in (
                    "The kiosk listed 64 SCU in this ship at 6:52 AM", "CargoDeck did not answer (network); these are the reader's own prices.")]))

    def test_h_g4_the_warning_lines_by_their_keys(self):
        m = self.shown("h-earlier")
        g = m["desk"]["hold"]["lots"][0]
        warn = self.js("Array.from(document.querySelectorAll('#view-host .thl--first .cln--warn')).map((p) => p.textContent.trim())")
        self.assertEqual(sorted(warn), sorted([g["ship_note"], g["check"]["text"]]), "ship_note and the warn check, nothing else")
        m = self.shown("h-trust")
        self.assertEqual(self.js("Array.from(document.querySelectorAll('#view-host .thl--first .thb__line .cln--warn')).map((p) => p.textContent.trim())"),
                         [m["desk"]["hold"]["lots"][0]["best_note"]], "best_note in the warning look")
        m = self.shown("h-onesource")
        self.assertEqual(self.count(".thl--first .thb__line .cln--warn"), 1, "yours is not in the warning look")
        self.assertIn(m["desk"]["hold"]["lots"][0]["best"]["yours"], self.texts(".thl--first .thb"))
        self.shown("h-misc")
        self.assertEqual(self.js("Array.from(document.querySelectorAll('#view-host .thold > .cln')).map((p) => p.classList.contains('cln--warn'))"),
                         [True, True, False], "the hold's notes by their tone")

    def test_h_g4_here_earlier_stale_no_check(self):
        for v in (True, False):
            with self.subTest(v=v):
                def edit(hd, v=v):
                    g = hd["lots"][0]
                    g["best"]["here"] = g["rows"][0]["here"] = v
                    g["earlier"] = v
                    g["asked"]["stale"] = v
                self.shown("h-main", edit)
                self.assertEqual(self.count(".thl--first .thb .gc__here"), int(v))
                self.assertEqual(self.count(".thl--first .ths .gc__here"), int(v))
                self.assertEqual(self.texts(".thl--first .thl__early"), ["earlier session"] if v else [])
                self.assertEqual(self.count(".thl--first .thsell__old"), int(v), "old answer by asked.stale")
        for word in ("here", "Here at Area18"):          # a word of a value never makes the look
            with self.subTest(place=word):
                def edit(hd, word=word):
                    hd["lots"][0]["best"]["place"] = word
                    hd["lots"][0]["bought"] = "Bought Dec 16 at Levski, an earlier session, old answer"
                self.shown("h-main", edit)
                self.assertEqual(self.count(".thl--first .gc__here, .thl--first .thl__early, .thl--first .thsell__old"), 0)
        self.shown("h-nocd")
        self.assertEqual(self.texts(".thl--first .thsell__k .tdck"), ["no check"], "no check on a lead with none")

    def test_h_g4_the_find_icon_exactly_with_state_ask(self):
        note = "A press of the desk's button asks where this sells."
        for state, want in (("ask", True), ("none", False), ("failed", False), ("not_asked", False)):
            with self.subTest(state):
                def edit(hd, state=state):
                    nosell(hd["lots"][0], state, note)
                self.shown("h-main", edit)
                icons = self.js("Array.from(document.querySelectorAll('#view-host .thl--first > .cln')).filter((p) => p.textContent.trim() === %s)"
                                ".map((p) => window.__td.icon(p))" % json.dumps(note))
                self.assertEqual(len(icons), 1, icons)
                self.assertEqual("find" in icons[0], want, icons)

    # --- H-G8
    def levels(self, m):
        self.show(m)
        self.no_errors()
        return self.js(LEVELS), self.js(D.LEVELS)

    def test_h_g8_the_levels_to_the_figure(self):
        for sid, hauled, pinned in (("h-main", False, False), ("h-haul", True, False), ("h-pinned", False, True), ("h-haul-pinned", True, True)):
            with self.subTest(sid):
                H, L = self.levels(self.hs[sid])
                g = H["groups"][0]
                self.assertEqual(H["desk"], 4.25 if hauled else None, "the desk whole: under a haul only")
                self.assertEqual(H["hold"], (4.26 if hauled else 3.35) if pinned else None, "the hold whole: with a pin only")
                self.assertEqual(H["route"], 4.335 if hauled else 5.1, "the route unit")
                self.assertEqual(L["lists"]["More routes"], {"level": 4.34 if hauled else 5.15,
                                                             "rows": [4.345, 4.75, 4.75, 7.4] if hauled else [5.18, 5.25, 5.25, 7.4]})
                self.assertEqual(L["best"], None, "the best route gives way with its unit")
                self.assertEqual([L["head"], L["btn"]], [None, None])
                self.assertEqual([g["lot"], g["lead"], g["sell"]], [None, None, None], "the first load's lot line, best and sell part never")
                self.assertEqual(g["rows"], [4.32, 4.325, 4.325] if hauled else [4.9, 4.95, 4.95])
                self.assertEqual([H["hsub"], g["ssub"]], [4.3, 4.3] if hauled else [2.78, 2.8])
                if not pinned:
                    self.assertEqual([g["by"], g["dismiss"], g["pin"]], [4.29, 4.27, 4.27] if hauled else [2.65, 2.35, 2.3])
                    self.assertEqual(g["lines"], [["The kiosk listed 64 SCU in this ship at 6:52 AM", 4.29 if hauled else 2.62]])

    def test_h_g8_the_other_loads_and_the_notes(self):
        for hauled in (False, True):
            with self.subTest(hauled=hauled):
                m = copy.deepcopy(self.hs["h-three"])
                if hauled:
                    m = dict(copy.deepcopy(self.trade["h6-usual"]), desk=m["desk"], run=None)
                H, _ = self.levels(m)
                self.assertEqual(H["groups"][0]["rows"], [4.32, 4.325, 4.325] if hauled else [4.9, 4.95, 4.95])
                for g in H["groups"][1:]:
                    self.assertEqual([g["lot"], g["lead"]], [None, None])
                    self.assertEqual([g["sell"], g["by"], g["rows"]], [4.315, 4.31, [4.33]] if hauled else [2.95, 4.8, [5.0]])
                    self.assertEqual([x[1] for x in g["lines"]], [4.31 if hauled else 4.8], "a plain check line")
                    self.assertEqual(g["pin"], 4.27 if hauled else 2.3)
        H, _ = self.levels(self.hs["h-six"])
        self.assertEqual([g["lot"] for g in H["groups"][3:]], [7.3, 7.3], "the 4th to 6th loads' lines")
        H, _ = self.levels(self.hs["h-misc"])
        self.assertEqual([x[1] for x in H["notes"]], [None, None, 2.33], "a note in the warning look never gives way")
        self.assertEqual([x[1] for x in H["groups"][2]["lines"]], [None, None], "ship_note and an unnamed note")
        one = self.hs["h-onesource"]["desk"]["hold"]["lots"][0]
        H, _ = self.levels(self.hs["h-onesource"])
        self.assertEqual(H["groups"][0]["leadLines"], [[one["best_note"], None], [one["best"]["yours"], 2.32]])
        H, _ = self.levels(self.hs["h-earlier"])
        self.assertEqual([x[1] for x in H["groups"][0]["lines"]], [None, None], "ship_note and a warning check never give way")
        H, _ = self.levels(self.hs["h-undo"])
        self.assertEqual(H["gone"], None, "gone with Undo never gives way")

    # --- H-G9
    def test_h_g9_the_total_is_the_biggest_figure(self):
        for sid in ("h-main", "h-trust", "h-longest"):
            with self.subTest(sid):
                self.shown(sid)
                s = self.js(SIZES)
                self.assertTrue(s["totalFig"], "the total is a figure")
                self.assertGreater(s["total"], s["fig"], "the largest figure of the block (next: %s)" % s["figAt"])
                self.assertGreater(s["place"], s["word"], "the place the largest text that is not a figure")
                self.assertLess(s["gain"], s["total"], "the gain smaller than the total")
                self.assertEqual(self.texts(".thl--first .thb__fetch .cap"), ["about"])

    # --- H-G7
    def test_h_g7_the_help_sentence(self):
        self.assertEqual(D.HELP, HELP, "test_page_desk's HELP moved with it")
        self.js("document.getElementById('sw-gear').click()")
        try:
            self.assertTrue(self.page.wait("!!document.getElementById('set-td-help')", 5))
            self.assertEqual(self.js("document.getElementById('set-td-help').textContent"), HELP)
        finally:
            DeskSettings = D.DeskInTheBrowser
            DeskSettings.close_settings(self)


class HoldStyleAsText(unittest.TestCase):
    """R-G12 for the hold's rules: the built tokens, no color literal of their own; an icon's glyph size in px exempt."""

    SEL = re.compile(r"\.(thold|thlots|thl|thsell|thb|ths|th|tdroute)(?![a-z0-9])|\.tdb__empty\b")
    COLOR, SIZE, ICON = D.DeskStyleAsText.COLOR, D.DeskStyleAsText.SIZE, ("i",)
    icon_rule = D.DeskStyleAsText.icon_rule
    css = D.DeskStyleAsText.css

    def rules(self):
        return [(s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css()) if self.SEL.search(s)]

    def test_no_color_literal_in_the_hold_s_rules(self):
        rules = self.rules()
        self.assertGreaterEqual(len(rules), 40, "the hold's rules are in style.css")
        bad = ["%s { %s }" % (sel, decl.strip()) for sel, body in rules for decl in body.split(";")
               if ":" in decl and self.COLOR.search(decl.split(":", 1)[1])]
        self.assertEqual(bad, [])

    def test_text_sizes_take_the_page_s_tokens(self):
        bad = []
        for sel, body in self.rules():
            for decl in body.split(";"):
                if ":" not in decl:
                    continue
                prop, val = (x.strip() for x in decl.split(":", 1))
                if prop.lower() not in ("font-size", "font"):
                    continue
                if prop.lower() == "font-size" and re.fullmatch(r"\d+(\.\d+)?px", val) and self.icon_rule(sel):
                    continue
                if self.SIZE.search(val) or "var(--t-" not in val:
                    bad.append("%s { %s: %s }" % (sel, prop, val))
        self.assertEqual(bad, [], "a text size not from the page's tokens")


# ---------------------------------------------------------------------------------- the frames (H-G5, H-G6)
class Frames(HoldPage):
    REGIONS, NAME = BARE, ""

    @classmethod
    def setUpClass(cls):
        cls.start_page()

    def frames(self, ids):
        caps, out = os.environ.get("HOLD_CAPTURES"), []
        try:
            for sid in ids:
                m = self.hs[sid]
                for frame, *_ in C.FRAMES:
                    for bar in (False, True):
                        want = self.REGIONS[frame][1] - (C.BAR if bar else 0)
                        what = "%s %s%s%s" % (sid, self.NAME, frame, " bar" if bar else "")
                        base = None
                        self.show(m, bar=bar)
                        got = C.region(self.page, frame, want)
                        if sid in HAULS:            # the same screen without the desk
                            self.show(dict(copy.deepcopy(m), desk=None, run=None), bar=bar)
                            time.sleep(0.2)
                            base = self.js(D.MEASURE)
                        self.show(m, bar=bar)
                        time.sleep(0.2)
                        f, hd = self.js(D.MEASURE), self.js(HOLD)
                        out.append(json.dumps(self.row(sid, frame, bar, f, hd)))
                        if caps:
                            Path(caps).mkdir(parents=True, exist_ok=True)
                            self.page.screenshot(str(Path(caps) / ("%s_%s%s%s.png" % (sid, frame, "_seat" if self.NAME else "", "_bar" if bar else ""))))
                        with self.subTest(what):
                            self.assertEqual(got, [self.REGIONS[frame][0], want], what)
                            self.no_errors()
                            self.assertEqual(self.js(T.SMALL_TYPE), [], what + ": no text under 18 px")
                            self.assertEqual(f["past"], [], what + ": nothing past the view")
                            self.assertFalse(f["scrolls"] or f["over"], what + ": the view does not scroll")
                            self.assertEqual(f["cut"], [], what + ": R-G8")
                            self.assertEqual(hd["clipped"], [], what + ": H-G5, never clipped or shrunk")
                            self.check(sid, m, f, hd, base, frame, bar, what)
        finally:
            path = os.environ.get("HOLD_MEASURED")
            if path:
                with open(path, "a", encoding="utf-8") as fh:
                    fh.write("".join(x + "\n" for x in out))

    def row(self, sid, frame, bar, f, hd):
        g = hd["groups"]
        g0 = g[0] if g else {}
        return {"scene": sid, "seat": bool(self.NAME), "frame": frame, "bar": bar, "region": f["region"], "desk": hd["deskDrawn"],
                "hold": hd["holdDrawn"], "lead": bool(g0.get("lead") and g0["lead"]["all"]), "rows": g0.get("rows"),
                "leads": [bool(x["lead"] and x["lead"]["all"]) for x in g], "lots": [x["lot"] for x in g], "route": hd["route"],
                "wrap": [x["wrap"] for x in g], "more": [x["more"] for x in g], "holdMore": hd["holdMore"], "now": f["now"],
                "gaveWay": sorted(set(f["drawnCut"]))}

    def check(self, sid, m, f, hd, base, frame, bar, what):
        d, r = m["desk"], m["run"]
        hold = d["hold"]
        lots = hold["lots"]
        hauled = D.haul(m)
        for x in hd["groups"]:              # every warning line that is drawn is in sight (nothing past the view)
            self.assertTrue(all(x["warn"]), what + ": a warning line in sight")
        for x, g in zip(hd["groups"], lots):     # "+N more": what the model left out and what gave way, on each list
            if x["sellDrawn"]:
                n = x["rowsCut"] + (g.get("more") or 0)
                self.assertEqual(x["more"], "+%d more" % n if n else "", what + ": a load's +N more")
        if hd["holdDrawn"] and lots:
            n = hd["linesCut"] + (hold.get("more") or 0)
            self.assertEqual(hd["holdMore"], "+%d more" % n if n else "", what + ": the hold's +N more")
        if not hauled and not r:            # H-G5: what never gives way
            self.assertTrue(f["head"] and f["btn"], what + ": the desk's head and its button")
            self.assertTrue(hd["holdSight"], what + ": the hold")
            if hold.get("gone"):
                self.assertTrue(hd["gone"] and hd["undo"], what + ": gone with Undo")
            self.assertTrue(all(hd["notesWarn"]), what + ": the hold's warning notes")
            if lots:
                g, x = lots[0], hd["groups"][0]
                self.assertTrue(x["first"] and x["lot"] and x["c"] and x["n"], what + ": the first load's lot line")
                if g.get("of"):
                    self.assertTrue(x["of"], what + ": of")
                if g.get("earlier"):
                    self.assertTrue(x["early"], what + ": earlier session")
                if g["state"] == "ok":
                    self.assertTrue(x["sellk"] and x["sellb"] and x["tag"], what + ": the sell part's caption line")
                    if g["asked"]["stale"]:
                        self.assertTrue(x["old"], what + ": old answer")
                    self.assertTrue(x["lead"] and all(x["lead"].values()), what + ": the lead's place, price, age, source, total, gain")
                if g.get("best_note") or g.get("ship_note") or (g.get("check") or {}).get("tone") == "warn" or g.get("note_tone") == "warn":
                    self.assertTrue(x["warn"], what + ": its warning lines")
        if r:                               # with a pin: the step under way; the hold whole or not at all
            self.assertTrue(f["now"], what + ": the step under way")
            if lots and hd["holdDrawn"]:
                x = hd["groups"][0]
                self.assertTrue(hd["holdSight"] and x["lot"] and x["lead"] and x["lead"]["all"], what + ": the hold whole or not at all")
        if base is not None:                # under a haul: the contract as without the desk; the desk whole or not at all
            for k in ("hero", "stop", "main"):
                if base[k]:
                    self.assertTrue(f[k], "%s: %s in sight as without the desk" % (what, k))
            if hd["deskDrawn"] and not r:
                x = hd["groups"][0]
                self.assertTrue(f["head"] and f["btn"] and x["lot"] and x["lead"] and x["lead"]["all"], what + ": the desk whole or not at all")
        if self.REGIONS is BARE and not bar:     # the design's counts, met from below
            x = hd["groups"][0] if hd["groups"] else None
            if sid == "h-main":
                self.assertTrue(x["lead"]["all"], what + ": the lead")
                self.assertGreaterEqual(x["rows"], 3 if frame == "P-off" else 1, what + ": the design's other rows")
                if frame == "P-off":
                    self.assertTrue(hd["route"], what + ": the best route below")
            if sid == "h-three" and frame == "P-off":
                self.assertEqual([(y["lot"], bool(y["lead"] and y["lead"]["all"])) for y in hd["groups"]], [(True, True)] * 3,
                                 what + ": each load its lot line and its lead")


HOLD_BROWSER = unittest.skipUnless(T.find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
THIRD = (len(STATES) + 2) // 3


@HOLD_BROWSER
@browser_gate.real_browser
class HoldFramesBareA(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(STATES[:THIRD])


@HOLD_BROWSER
@browser_gate.real_browser
class HoldFramesBareB(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(STATES[THIRD:2 * THIRD])


@HOLD_BROWSER
@browser_gate.real_browser
class HoldFramesBareC(Frames, unittest.TestCase):
    def test_frames(self):
        self.frames(STATES[2 * THIRD:])

    def test_main_in_the_light_look_and_on_the_red_base(self):
        """Captures only, with HOLD_CAPTURES: the built tokens followed (looked at, not measured)."""
        caps = os.environ.get("HOLD_CAPTURES")
        if not caps:
            self.skipTest("HOLD_CAPTURES not set")
        conf = self.scene.inst.data / "config.json"
        keep = conf.read_text(encoding="utf-8")
        try:
            for name, theme in (("light", {"appearance": "light"}), ("red", {"base": "#b83a3a"})):
                c = json.loads(keep)
                c["theme"] = dict(c.get("theme") or {}, **theme)
                conf.write_text(json.dumps(c), encoding="utf-8")
                time.sleep(3)
                self.show(self.hs["h-main"])
                C.region(self.page, "P-off", BARE["P-off"][1])
                self.show(self.hs["h-main"])
                Path(caps).mkdir(parents=True, exist_ok=True)
                self.page.screenshot(str(Path(caps) / ("h-main_P-off_%s.png" % name)))
        finally:
            conf.write_text(keep, encoding="utf-8")
            time.sleep(3)


@HOLD_BROWSER
@browser_gate.real_browser
class HoldFramesSeat(Frames, unittest.TestCase):
    REGIONS, NAME = SEAT, "seat_"

    def test_frames(self):
        self.frames(IN_A_SEAT)


# ---------------------------------------------------------------------------------- old and new meet (H-G1, H-M6)
@HOLD_BROWSER
@browser_gate.real_browser
class OldAndNewMeetInTheBrowser(D.OldAndNewMeetInTheBrowser):
    """Cargo with the desk and no `hold`, and with `hold` null, draws exactly as the page at BASE draws it (its app.js and
    style.css read from git and served to a second page through the Fetch domain)."""

    @classmethod
    def setUpClass(cls):
        cls.old_js, cls.old_css = git_blob("dashboard/web/app.js"), git_blob("dashboard/web/style.css")
        if not cls.old_js or not cls.old_css:
            raise unittest.SkipTest("no git with commit %s at hand: the page at BASE cannot be read" % BASE)
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        cargo, travel, _ = CT.base_models(holder)
        sc = D.screens(cargo, travel)
        cls.models = {}
        for name in ("main", "pinned", "haul-main", "noship", "stale"):
            a = copy.deepcopy(sc[name])
            a["desk"].pop("hold", None)
            cls.models["cargo~" + name] = a
            b = copy.deepcopy(a)
            b["desk"]["hold"] = None
            cls.models["cargo~" + name + "~null"] = b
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

    def test_old_models_draw_as_main(self):
        for key in self.models:
            for frame in ("P-on", "P-off", "L-off"):
                with self.subTest(key, frame=frame):
                    new, new_text = self.drawing(self.new, key, frame)
                    old, old_text = self.drawing(self.old, key, frame)
                    self.assertTrue(len(old) > 20, "the page at BASE drew the view")
                    self.assertEqual(new, old)
                    self.assertEqual(new_text, old_text)


# ---------------------------------------------------------------------------------- the real model (SW4)
def sw4_in_the_tree():
    views = Path(__file__).resolve().parent.parent / "scdash" / "views.py"
    return views.is_file() and "_desk_hold" in views.read_text(encoding="utf-8")


@HOLD_BROWSER
@unittest.skipUnless(sw4_in_the_tree(), "waits on SW4 (scdash/views.py has no _desk_hold): the lead runs it once SW4 is in the tree")
@browser_gate.real_browser
class HoldFromTheRealModel(HoldPage, unittest.TestCase):
    """Cargo's model from the real views (SW4's test_views_hold.hold_cargo_model()) draws every string of `desk.hold`
    (but the keys H-G1's test leaves out) in `.thold`: it fails when a key was renamed on either side."""

    @classmethod
    def setUpClass(cls):
        import test_views_hold
        cls.model = test_views_hold.hold_cargo_model()
        cls.start_page()

    def test_every_string_of_the_hold_is_drawn(self):
        C.region(self.page, "P-off", 3000)
        hd = self.model["desk"]["hold"]
        self.assertTrue(hd and hd["lots"] and hd["lots"][0]["state"] == "ok" and hd["lots"][0]["rows"], "one load with sell rows in hand")
        self.show(self.model)
        self.no_errors()
        drawn = self.texts(".thold")
        text = " ".join(drawn)
        self.assertEqual([p for s, p in drawn_strings(hd) if s not in text], [], "every string of desk.hold is drawn")
        words = D.values(hd) | set(CAPTIONS)
        self.assertEqual([x for x in drawn if D.leftover(x, words)], [], "words the model did not send")


if __name__ == "__main__":
    unittest.main()
