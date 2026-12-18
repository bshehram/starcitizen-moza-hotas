"""The hold (plan T964, H-H1 to H-H7, H-L1, H-L2): what the log says was bought at a commodity kiosk and not
sold yet, worked out again from the state's trade rows each time it is asked (decision D1: one truth, the log).

- **A lot** is made by each counted commodity buy (`kind` "commodity_buy", `result` None or "Success") with a
  resource id and an amount; the commodity is the reference table's name on the row, else "?" (H-H1). Its id
  (`lot_id`) is a digest of the buy's time to the millisecond, the resource id and the logged quantity text: the
  same after a restart, and from a summary's trade row as from the state's (H-H2). Its `paid` and `per_scu` are
  the buy line's logged price, **before the kiosk's loading fee**: auto-loading charges a fee on the buy and on
  the sale that the line does not include (the user's word, Dec 17 [told]; the Beryl buy logged 954,180 and took
  2,595 more from the balance [seen]). Whoever words a "paid" or a gain from it says so; no fee is invented here.
- **A counted sale** takes its amount off the open lots of its resource bought before it: first the lots in the
  ship selected on the kiosk at the sale, oldest first, then the others, oldest first; what is over goes on to
  the next lot; a sale that finds no open lot changes nothing (H-H3). It is sure only when the row's
  `scu_verified` is true or its boxes' total (`boxes_scu`) equals its amount within 0.01; a lot a sale that is
  not sure was taken off has `left_sure` false. **A sale that is not sure never ends a lot** (ruling D22): when
  its number reaches what is left, the lot stays open with `left` 0 and `left_sure` false (its amount reads
  "?") until a sure sale (which ends it as it reaches it, though it finds nothing left to take), "Not
  carrying", a logged loss of its ship or the 7 days end it. A sale whose amount cannot be read takes nothing
  and makes the first lot it would reach `left_sure` false (the plan is silent on it; it is not sure either).
- **A lost ship** ends the lots in it bought before the loss, "lost" (H-H4): this session's lots by vehicle id,
  a carried lot by class. A lot whose id is in the user's `gone` list ends "gone"; such lots take no sale and no
  loss (the ids carry no time: a sale after the press then goes to the lots the user still carries); the `gone`
  list shows each as bought (a carried one as carried), and it comes back, worked out again from the rows,
  when its id is taken out.
- **The kiosk list is a check** (H-H5): for each ship only its list counts (the state keeps the newest), and it
  only sets `seen` and adds a note; it never makes, names, changes or ends a lot. The lots in the ship are
  this session's by vehicle id and the carried ones by the ship's class. A list can lag the log by seconds (plan
  F5), so it is matched (each stack within 0.5 SCU of an amount, the lots summed by resource) against the lots'
  amounts at every moment of the `SETTLE_S` (60 s) before it (ruling D21): at the list's own time, after each
  buy or sale in the window, and at the window's start. (1) It matches at some moment: the lots in the ship that
  were neither bought nor sold from after the latest moment that matches get `seen.ok` true, the others `seen`
  null (the list lags them; at the list's own time that is every lot). (2) It matches at none: the lots
  neither bought nor sold from in the 60 s get `seen.ok` false, the others `seen` null. So a list within 60 s
  of a buy or a sale can confirm that lot and never doubts it. (The Dec 7 log: buys of 20, 40 and 20 SCU at
  +104.4, +139.1 and +174.7 s, and a list at +176.6 s showing 20 and 40, the third buy not in it yet: it matches
  the amounts after the second buy and confirms the first two.) A list with stacks for a ship with no open lot
  gives the note `unnamed`, unless it matches at some moment (a list lagging a whole sale).

Pure: no file, no clock but `now`, nothing of the service. Every function takes any JSON value without raising
(`ledger.py`'s rule), and every walk is bounded: the state's trade list holds at most `MAX_TRADES` rows (only
the newest that many are read), a summary's lists are capped here (H-L1).
"""
import hashlib
import itertools
import math
import re

from .words import clean_text, iso, parse_time

MAX_TRADES = 200            # config.MAX_TRADES (a test keeps the two equal; config is not imported here)
SETTLE_S = 60.0             # a kiosk list can lag a buy or a sale by seconds (plan F5, D7)
MATCH_SCU = 0.5             # a list's stack and an amount are the same within this
SURE_SCU = 0.01             # a sale's boxes and its amount agree within this
EMPTY_SCU = 0.01            # a lot with this much left or less is sold
HOLD_CARRY_S = 7 * 86400    # a carried lot drops out this long after its buy (Q5)
MAX_LOTS = 12               # open lots in the hold, in a summary and in the ledger's hint
MAX_GONE = 6
MAX_LOST = 6
MAX_NOTES = 8
MAX_LISTS = 8               # kiosk lists used (the state keeps 8 ships), the newest
MAX_LISTS_IN = 64           # kiosk list entries looked at
MAX_STACKS = 40
MAX_LOST_IN = 20            # lost ships read (the state keeps 20)
MAX_CARRIED_IN = 30         # carried lots read
MAX_GONE_IN = 30            # gone ids read (the user block keeps 30)
MAX_SALES = 20              # sales kept on one lot, the newest
MAX_SUMMARY_SALES = 40      # the summary's unmatched sales (H-L1), the newest
TEXT = {"commodity": 80, "shop": 120, "at": 120, "place": 120, "class": 80, "quantity": 80}
ID_RE = re.compile(r"h[0-9a-f]{24}")
VID_RE = re.compile(r"[0-9A-Za-z_.:-]{1,40}")
RES_RE = re.compile(r"[0-9a-z_.:-]{1,80}")


# --- values ---------------------------------------------------------------------------------------------------

def _num(x):
    """A finite number (not a bool) as a float, else None."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    try:
        v = float(x)
    except (OverflowError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _nonneg(x):
    v = _num(x)
    return v if v is not None and v >= 0 else None


def _pos(x):
    v = _num(x)
    return v if v is not None and v > 0 else None


def _when(x):
    """Seconds from a number (2015 to 2099, as log times) or an ISO text `words.parse_time` reads, else None."""
    if isinstance(x, str):
        return parse_time(x)
    v = _num(x)
    return v if v is not None and 1420070400 <= v < 4102444800 else None


def _text(x, n):
    if not isinstance(x, str):
        return None
    t = clean_text(x[:4 * n]).strip()[:n].strip()
    return t or None


def resource(x):
    """A resource id as the hold compares it: lower case, 1 to 80 of [0-9a-z_.:-]; else None (never by name)."""
    if not isinstance(x, str) or not 0 < len(x) <= 100:
        return None
    r = x.strip().lower()
    return r if RES_RE.fullmatch(r) else None


def _vid(x):
    """A vehicle id as text (the state's are texts; a number is taken too), else None."""
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        x = str(x)
    return x if isinstance(x, str) and VID_RE.fullmatch(x) else None


def lot_key(x):
    """A lot id ("h" and 24 hex digits), else None."""
    return x if isinstance(x, str) and len(x) == 25 and ID_RE.fullmatch(x) else None


def lot_id(t, res, quantity):
    """H-H2: "h" and 24 hex digits of a digest of the buy's time to the millisecond (seconds, or an ISO text
    such as a summary's), the resource id in lower case and the logged quantity text; None without a time or
    a resource. The same from the state's row and from the summary's trade row of the same buy."""
    secs, r = _when(t), resource(res)
    if secs is None or r is None:
        return None
    q = quantity[:TEXT["quantity"]] if isinstance(quantity, str) else ""
    text = "%d|%s|%s" % (int(round(secs * 1000)), r, q)
    return "h" + hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:24]


def _class_of(vehicles, vid):
    if vid is None or not isinstance(vehicles, dict):
        return None
    try:
        v = vehicles.get(vid)
        if v is None and vid.isdigit() and len(vid) <= 20:
            v = vehicles.get(int(vid))
    except TypeError:
        return None
    return _text(v.get("class"), TEXT["class"]) if isinstance(v, dict) else None


def _list(x, n, tail=False):
    """The first (or, `tail`, the last) `n` items of a list or tuple, else []."""
    if not isinstance(x, (list, tuple)):
        return []
    return list(x[-n:]) if tail else list(x[:n])


# --- the rows -------------------------------------------------------------------------------------------------

def _counted(r, kind):
    return isinstance(r, dict) and r.get("kind") == kind and r.get("result") in (None, "Success")


def _buy(r, vehicles):
    """H-H1: a state's `commodity_buy` row as a lot, or None (not counted, no time, resource or amount)."""
    if not _counted(r, "commodity_buy"):
        return None
    t, res, scu = _when(r.get("t")), resource(r.get("item")), _pos(r.get("scu"))
    if t is None or res is None or scu is None:
        return None
    auto = r.get("auto") if isinstance(r.get("auto"), bool) else None
    vid = _vid(r.get("ship")) if auto is not False else None
    paid, per = _nonneg(r.get("price")), _nonneg(r.get("per_scu"))
    if per is None and paid is not None:
        per = paid / scu
    return {"id": lot_id(t, res, r.get("quantity")), "t": t, "resource": res,
            "commodity": _text(r.get("commodity"), TEXT["commodity"]) or "?",
            "scu": scu, "left": scu, "left_sure": True, "paid": paid, "per_scu": per,
            "shop": _text(r.get("shop"), TEXT["shop"]), "at": _text(r.get("at"), TEXT["at"]), "place": None,
            "auto": auto, "ship": {"id": vid, "class": _class_of(vehicles, vid), "how": "kiosk"} if vid else None,
            "session": "now", "seen": None, "sales": [], "ended": None, "_changed": t}


def _sale(r, vehicles):
    """H-H3: a state's `commodity_sell` row as a sale {"t", "resource", "scu", "sure", "ship"}, or None. `scu`
    None: the amount cannot be read (not a positive number); a sale of 0 or less changes nothing (None)."""
    if not _counted(r, "commodity_sell"):
        return None
    t, res = _when(r.get("t")), resource(r.get("item"))
    if t is None or res is None:
        return None
    v = _num(r.get("scu"))
    if v is not None and v <= 0:
        return None
    sure = v is not None and (r.get("scu_verified") is True or
                              (_num(r.get("boxes_scu")) is not None and abs(_num(r.get("boxes_scu")) - v) <= SURE_SCU))
    vid = _vid(r.get("ship"))
    return {"t": t, "resource": res, "scu": v, "sure": sure,
            "ship": {"id": vid, "class": _class_of(vehicles, vid)} if vid else None}


def _loss(x):
    """A lost ship {"t", "id", "class"} (the state's `lost` row, or a summary's {"class", "t"}), or None."""
    if not isinstance(x, dict):
        return None
    t, vid, cls = _when(x.get("t")), _vid(x.get("vehicle_id")), _text(x.get("class"), TEXT["class"])
    if t is None or (vid is None and cls is None):
        return None
    return {"t": t, "id": vid, "class": cls}


def _in_ship(lot, ship):
    """Is the lot in this ship ({"id", "class"})? This session's lot by vehicle id, a carried one by class."""
    s = lot["ship"]
    if s is None or not isinstance(ship, dict):
        return False
    if s.get("id") is not None:
        return s["id"] == ship.get("id")
    return s.get("class") is not None and s["class"] == ship.get("class")


# --- the two steps the ledger reuses (H-L2) --------------------------------------------------------------------

def _take(pool, sale):
    """H-H3: the sale taken off the pool's open lots of its resource bought before it, the kiosk's ship first.
    Returns what is over: the whole amount (None for an amount that cannot be read) when no lot takes it,
    else the SCU no lot took (0.0 for none)."""
    cands = [lot for lot in pool if lot["ended"] is None and lot["resource"] == sale["resource"]
             and lot["t"] <= sale["t"]]
    if not cands:
        return sale["scu"]
    cands = (sorted((c for c in cands if _in_ship(c, sale["ship"])), key=lambda c: c["t"])
             + sorted((c for c in cands if not _in_ship(c, sale["ship"])), key=lambda c: c["t"]))
    if sale["scu"] is None:
        lot = cands[0]
        lot["left_sure"], lot["_changed"] = False, sale["t"]
        lot["sales"] = (lot["sales"] + [{"t": sale["t"], "scu": None, "sure": False}])[-MAX_SALES:]
        return 0.0
    rest = sale["scu"]
    for lot in cands:
        if rest <= EMPTY_SCU:
            break
        take = min(rest, lot["left"])
        if take > 0:
            lot["left"], rest = round(lot["left"] - take, 2), round(rest - take, 2)
            lot["left_sure"] = lot["left_sure"] and sale["sure"]
            lot["_changed"] = sale["t"]
            lot["sales"] = (lot["sales"] + [{"t": sale["t"], "scu": round(take, 2), "sure": sale["sure"]}])[-MAX_SALES:]
        if lot["left"] <= EMPTY_SCU:
            lot["left"] = 0.0
            if sale["sure"]:                       # ruling D22: only a sure sale ends a lot
                lot["ended"] = {"why": "sold", "t": sale["t"]}
    return rest if rest > EMPTY_SCU else 0.0


def _lose(pool, loss):
    """H-H4: the pool's open lots in the lost ship, bought before the loss, end "lost"."""
    for lot in pool:
        if lot["ended"] is None and lot["t"] <= loss["t"] and _in_ship(lot, loss):
            lot["ended"] = {"why": "lost", "t": loss["t"]}


# --- the kiosk lists (H-H5) -------------------------------------------------------------------------------------

def _lists(kiosk_lists, vehicles):
    """The kiosk lists [{"id", "class", "t", "stacks"}], the newest MAX_LISTS."""
    if not isinstance(kiosk_lists, dict):
        return []
    out = []
    for k, v in itertools.islice(kiosk_lists.items(), MAX_LISTS_IN):
        vid = _vid(k)
        if vid is None or not isinstance(v, dict):
            continue
        t, stacks = _when(v.get("t")), v.get("stacks")
        if t is None or not isinstance(stacks, (list, tuple)):
            continue
        st = [_nonneg(s) for s in stacks[:MAX_STACKS]]
        if None in st:
            continue
        out.append({"id": vid, "class": _class_of(vehicles, vid), "t": t, "stacks": sorted(st)})
    return sorted(out, key=lambda x: -x["t"])[:MAX_LISTS]


def _amounts(lots):
    sums = {}
    for lot in lots:
        if lot["left"] > EMPTY_SCU:
            sums[lot["resource"]] = sums.get(lot["resource"], 0.0) + lot["left"]
    return sorted(round(v, 2) for v in sums.values())


def _same(a, b):
    return len(a) == len(b) and all(abs(x - y) <= MATCH_SCU for x, y in zip(sorted(a), sorted(b)))


def _check(pool, ks, moments, notes):
    """H-H5 (ruling D21) at the list's time. `moments`: [(time, amounts)] of the lots in the ship at the window's
    start and after each buy or sale in the SETTLE_S before the list, oldest first."""
    lots = [lot for lot in pool if lot["ended"] is None and lot["t"] <= ks["t"] and _in_ship(lot, ks)]
    stacks = ks["stacks"]
    match = ks["t"] if _same(stacks, _amounts(lots)) else next(
        (t for t, amounts in reversed(moments) if _same(stacks, amounts)), None)
    if not lots:
        if stacks and match is None:
            notes.append({"kind": "unnamed", "ship": {"id": ks["id"], "class": ks["class"]}, "t": ks["t"],
                          "stacks": list(stacks)})
        return
    if match is not None:
        marks = [(lot, True) for lot in lots if lot["_changed"] <= match]
    else:
        marks = [(lot, False) for lot in lots if lot["_changed"] <= ks["t"] - SETTLE_S]
    for lot, ok in marks:                          # lists come in time order: the newest one counts
        lot["seen"] = {"t": ks["t"], "ok": ok, "stacks": list(stacks)}


# --- the walk -------------------------------------------------------------------------------------------------

def _run(carried, rows, lost, vehicles, lists, skip):
    """Every buy, sale, loss and kiosk list in time order. Returns (the pool of lots, the sales' rests, the
    notes). `skip`: lot ids that take part in nothing (the gone ones)."""
    pool, ids = [], set()
    for lot in carried:
        if lot["id"] not in skip and lot["id"] not in ids:
            ids.add(lot["id"])
            pool.append(lot)
    events = []
    for i, r in enumerate(rows):
        lot = _buy(r, vehicles)
        if lot is not None:
            events.append((lot["t"], 0, i, "buy", lot))
            continue
        sale = _sale(r, vehicles)
        if sale is not None:
            events.append((sale["t"], 1, i, "sale", sale))
    for i, loss in enumerate(lost):
        events.append((loss["t"], 2, i, "lost", loss))
    for i, ks in enumerate(lists):
        events.append((ks["t"] - SETTLE_S, 3, i, "settle", ks))
        events.append((ks["t"], 4, i, "list", ks))
    events.sort(key=lambda e: e[:3])
    rests, notes, moments = [], [], {}

    def snap(k, ks, t):                            # the amounts in the list's ship at this moment (D21)
        moments.setdefault(k, []).append(
            (t, _amounts([lot for lot in pool if lot["ended"] is None and _in_ship(lot, ks)])))

    for t, _, i, what, x in events:
        if what == "buy":
            if x["id"] not in skip and x["id"] not in ids:
                ids.add(x["id"])
                pool.append(x)
        elif what == "sale":
            over = _take(pool, x)
            if over is None or over > EMPTY_SCU:
                rests.append(dict(x, scu=over))
        elif what == "lost":
            _lose(pool, x)
        elif what == "settle":
            snap(i, x, t)
        else:
            _check(pool, x, moments.get(i, []), notes)
        if what in ("buy", "sale"):
            for k, ks in enumerate(lists):
                if k in moments and ks["t"] - SETTLE_S < t <= ks["t"]:
                    snap(k, ks, t)
    return pool, rests, notes


def _out(lot):
    return {k: v for k, v in lot.items() if not k.startswith("_")}


def _newest(lots, key=lambda lot: lot["t"]):
    return sorted(lots, key=lambda lot: -key(lot))


def build(trades, kiosk_lists, lost, vehicles, carried, gone, now):
    """H-H7: the hold. `trades`: the state's trade rows; `kiosk_lists`: {vehicle id: {"t", "stacks"}};
    `lost`: [{"vehicle_id", "class", "t"}]; `vehicles`: the state's dict by vehicle id ("class"); `carried`:
    the ledger hint's `lots` or None; `gone`: lot ids the user took off, or None; `now`: seconds. Returns
    {"lots": the open lots, newest buy first, at most 12; "more": the open lots past 12; "gone": the lots only
    `gone` ended, newest first, at most 6; "lost": the lots ended "lost" this session, newest loss first, at
    most 6; "notes": the `unnamed` notes; "whole": false when the trade list is at its cap}. A lot is H-H2's
    shape, with `place` (a carried lot's place, worded by its summary; None for this session's)."""
    rows = _list(trades, MAX_TRADES, tail=True)
    losses = [x for x in (_loss(y) for y in _list(lost, MAX_LOST_IN, tail=True)) if x is not None]
    lists = _lists(kiosk_lists, vehicles)
    gone_ids = {x for x in (lot_key(y) for y in _list(gone, MAX_GONE_IN, tail=True)) if x is not None}
    cs = [c for c in (carried_lot(y, _num(now)) for y in _list(carried, MAX_CARRIED_IN)) if c is not None]
    taken, seen_ids = [], set()
    for lot in itertools.chain(cs, (_buy(r, vehicles) for r in rows)):
        if lot is not None and lot["id"] in gone_ids and lot["id"] not in seen_ids:
            seen_ids.add(lot["id"])
            taken.append(dict(lot, sales=list(lot["sales"]), ended={"why": "gone", "t": None}))
    pool, _, notes = _run(cs, rows, losses, vehicles, lists, frozenset(gone_ids))
    opened = _newest([lot for lot in pool if lot["ended"] is None])
    lostl = _newest([lot for lot in pool if lot["ended"] is not None and lot["ended"]["why"] == "lost"],
                    key=lambda lot: lot["ended"]["t"])
    return {"lots": [_out(lot) for lot in opened[:MAX_LOTS]], "more": max(0, len(opened) - MAX_LOTS),
            "gone": [_out(lot) for lot in _newest(taken)[:MAX_GONE]],
            "lost": [_out(lot) for lot in lostl[:MAX_LOST]],
            "notes": _newest(notes)[:MAX_NOTES],
            "whole": not (isinstance(trades, (list, tuple)) and len(trades) >= MAX_TRADES)}


# --- the summary's block (H-L1) and the carried lots (H-L2) ---------------------------------------------------

def _block_sales(sales):
    return [{"t": iso(s["t"]), "scu": s["scu"], "sure": s["sure"]} for s in sales][-MAX_SALES:]


def summary_block(trades, lost, vehicles, place_of=None):
    """H-L1: the summary's `hold` block, from the state alone (no carried lot, no `gone`): `lots`, this
    session's lots open at its end, newest first, at most 12, each with `place` worded by `place_of(lot)`
    (the trades block's place name) and the sales taken off it; `sales`, the part of each counted sale no lot of
    this session took, at most 40 (the newest), oldest first; `lost`, the lost ships without their ids. Times
    are ISO texts."""
    rows = _list(trades, MAX_TRADES, tail=True)
    losses = [x for x in (_loss(y) for y in _list(lost, MAX_LOST_IN, tail=True)) if x is not None]
    pool, rests, _ = _run([], rows, losses, vehicles, [], frozenset())
    lots = []
    for lot in _newest([lot for lot in pool if lot["ended"] is None])[:MAX_LOTS]:
        place = None
        if place_of is not None:
            try:
                place = _text(place_of(_out(lot)), TEXT["place"])
            except Exception:                       # noqa: BLE001 - a place is never worth the summary
                place = None
        lots.append({"id": lot["id"], "t": iso(lot["t"]), "resource": lot["resource"], "commodity": lot["commodity"],
                     "scu": lot["scu"], "left": lot["left"], "left_sure": lot["left_sure"], "paid": lot["paid"],
                     "per_scu": lot["per_scu"], "place": place, "auto": lot["auto"],
                     "ship": {"class": lot["ship"]["class"]} if lot["ship"] and lot["ship"]["class"] else None,
                     "sales": _block_sales(lot["sales"])})
    sales = [{"t": iso(s["t"]), "resource": s["resource"], "scu": s["scu"], "sure": s["sure"],
              "ship": {"class": s["ship"]["class"]} if s["ship"] and s["ship"]["class"] else None}
             for s in rests][-MAX_SUMMARY_SALES:]
    return {"lots": lots, "sales": sales, "lost": [{"class": x["class"], "t": iso(x["t"])} for x in losses]}


def _ship_class(x):
    cls = _text(x.get("class"), TEXT["class"]) if isinstance(x, dict) else None
    return {"class": cls} if cls else None


def _clean_lot(x):
    """A summary's (or the hint's) lot, cleaned, in the block's form; None when it cannot be read."""
    if not isinstance(x, dict):
        return None
    lid, t, res, scu = lot_key(x.get("id")), _when(x.get("t")), resource(x.get("resource")), _pos(x.get("scu"))
    left = _nonneg(x.get("left"))
    if None in (lid, t, res, scu, left):
        return None
    sales = []
    for s in _list(x.get("sales"), MAX_SALES):
        st = _when(s.get("t")) if isinstance(s, dict) else None
        if st is not None:
            sales.append({"t": iso(st), "scu": _nonneg(s.get("scu")), "sure": s.get("sure") is True})
    return {"id": lid, "t": iso(t), "resource": res, "commodity": _text(x.get("commodity"), TEXT["commodity"]) or "?",
            "scu": scu, "left": min(left, scu), "left_sure": x.get("left_sure") is True,
            "paid": _nonneg(x.get("paid")), "per_scu": _nonneg(x.get("per_scu")),
            "place": _text(x.get("place"), TEXT["place"]),
            "auto": x.get("auto") if isinstance(x.get("auto"), bool) else None,
            "ship": _ship_class(x.get("ship")), "sales": sales}


def _clean_sale(x):
    if not isinstance(x, dict):
        return None
    t, res = _when(x.get("t")), resource(x.get("resource"))
    if t is None or res is None:
        return None
    v = _num(x.get("scu"))
    if v is not None and v <= 0:
        return None
    return {"t": iso(t), "resource": res, "scu": v, "sure": v is not None and x.get("sure") is True,
            "ship": _ship_class(x.get("ship"))}


def clean_block(h):
    """A summary's `hold` block cleaned and bounded, in its own form (so `clean_block` of its output gives it
    back): what cannot be read is left out, never fatal. None when it is not an object (a summary from before
    SW2 has none)."""
    if not isinstance(h, dict):
        return None
    lots = [x for x in (_clean_lot(y) for y in _list(h.get("lots"), MAX_LOTS)) if x is not None]
    sales = [x for x in (_clean_sale(y) for y in _list(h.get("sales"), MAX_SUMMARY_SALES)) if x is not None]
    lost = []
    for y in _list(h.get("lost"), MAX_LOST_IN):
        x = _loss(y)
        if x is not None and x["class"] is not None:
            lost.append({"class": x["class"], "t": iso(x["t"])})
    return {"lots": lots, "sales": sales, "lost": lost}


def carried_lot(x, now):
    """A carried lot (the ledger hint's) as a pool lot, or None: unreadable, sold (nothing left, and sure: a lot
    an unsure sale emptied stays, ruling D22), or bought more than 7 days before `now` (no `now`: none)."""
    c = _clean_lot(x)
    if c is None or now is None or (c["left"] <= EMPTY_SCU and c["left_sure"]):
        return None
    t = parse_time(c["t"])
    if t is None or now - t > HOLD_CARRY_S:
        return None
    ship = {"id": None, "class": c["ship"]["class"], "how": "kiosk"} if c["ship"] else None
    sales = [{"t": parse_time(s["t"]), "scu": s["scu"], "sure": s["sure"]} for s in c["sales"]]
    return dict(c, t=t, shop=None, at=None, ship=ship, session="earlier", seen=None, sales=sales, ended=None,
                _changed=t)


def carry(blocks, now):
    """H-L2: the ledger hint's `lots`. `blocks`: the cleaned `hold` blocks of the world summaries that ended
    within 7 days before now, oldest first. Each block's lots are added, then its sales and lost ships are
    taken off the lots of the blocks before it (its own lots met them in their session, by vehicle id), by
    class, in time order. What is still open with a buy at most 7 days old, newest first, at most 12, each with
    `session` "earlier" and no ship id."""
    now_t = _num(now)
    if now_t is None:
        return []
    pool = []
    for k, b in enumerate(_list(blocks, 400)):
        if not isinstance(b, dict):
            continue
        for x in _list(b.get("lots"), MAX_LOTS):
            lot = carried_lot(x, now_t)
            if lot is not None and all(p["id"] != lot["id"] for p in pool):
                pool.append(dict(lot, _from=k))
        events = []
        for i, s in enumerate(_list(b.get("sales"), MAX_SUMMARY_SALES)):
            s = _clean_sale(s)
            if s is not None:
                events.append((parse_time(s["t"]), 0, i, "sale", s))
        for i, y in enumerate(_list(b.get("lost"), MAX_LOST_IN)):
            y = _loss(y)
            if y is not None:
                events.append((y["t"], 1, i, "lost", y))
        events.sort(key=lambda e: e[:3])
        before = [p for p in pool if p["_from"] < k]
        for t, _, _, what, x in events:
            if what == "sale":
                _take(before, dict(x, t=t, ship=dict(x["ship"], id=None) if x["ship"] else None))
            else:
                _lose(before, dict(x, id=None))
    out = []
    for lot in _newest([p for p in pool if p["ended"] is None and now_t - p["t"] <= HOLD_CARRY_S])[:MAX_LOTS]:
        out.append({"id": lot["id"], "t": iso(lot["t"]), "resource": lot["resource"], "commodity": lot["commodity"],
                    "scu": lot["scu"], "left": lot["left"], "left_sure": lot["left_sure"], "paid": lot["paid"],
                    "per_scu": lot["per_scu"], "place": lot["place"], "auto": lot["auto"],
                    "ship": {"class": lot["ship"]["class"]} if lot["ship"] else None,
                    "sales": _block_sales(lot["sales"]), "session": "earlier"})
    return out
