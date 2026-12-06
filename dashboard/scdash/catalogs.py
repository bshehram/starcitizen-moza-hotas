"""The contract and goods catalogs (UPDATES §5.4, stage FW3): every contract family and every
commodity with a price, worded for the page's two pick tables, each built once per service run and
served whole on `GET /api/catalog/contracts` and `GET /api/catalog/goods`, the way plan T277's ore
catalog (`scdash/catalog.py`) is built and served.

`build_contracts(ref)` and `build_goods(ref, names)` give the answer's bytes and its `rev` (a short
hash of the bytes, `catalog.encode`). They open no file of their own: every figure comes through
the views' `RefData`, from the tables it reads once per run (briefs.json, pay.json and prices.json),
so a card and a catalog cannot show two figures for one thing. Places are named by the service's
`LocationNames`.

Every figure is worded here; the page formats nothing. The numbers left as numbers are the ones the
plan names as values, for sorting and filtering: `rank_min`, `solo.worst`, `risk.worst`, and each
`value`. A null stays a null (the page draws nothing or "?"), a three-word flag stays "all", "some",
"none" or "?", and an estimate is always worded "est." with its source and day named once for the table
(`est_from`); a figure of the record never is. No time figure is worded (a delivery window is
"Delivery window", §5.6) and no ship class is named. `rank` is the record's requirement only:
nothing here knows or compares the user's rank.

A brief table that judges nothing (missing, not JSON, or with no `families` object:
`RefData.has_briefs()` false) raises `catalog.TableError`, and the service answers 503 naming it. A
missing price table is no error: the goods answer has no rows and `prices_from` null. The answers'
shapes are in STATE.md ("The endpoints", "The contract catalog", "The goods catalog").
"""
from .catalog import TEXT_CHARS, TableError, cut, day, encode, place_text
from .pickgroups import TIER_WORDS, TIERS, valid_key
from .words import number

SCHEMA = 1
NOT_BUILT = "the catalog is not built yet"
NO_TABLE = "no table"                 # the blueprint route's type until stage AC1 builds its catalog
SETTING_WORDS = {"ship": "Ship", "foot": "On foot", "vehicle": "Vehicle"}
LAW_WORDS = {True: "Lawful", False: "Unlawful"}
VIEW_ORDER = ("combat", "cargo", "mission", "mining", "salvage")   # §5.4's filters; any other after, A to Z
VIEW_CHARS = 20                       # a family's view word (the board's view names)


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) != float("inf") else None


def _int(x):
    return x if isinstance(x, int) and not isinstance(x, bool) else None


def _pair(v):
    """A span [low, high] of two numbers (either may be None), or None."""
    if isinstance(v, list) and len(v) == 2:
        lo, hi = _num(v[0]), _num(v[1])
        if lo is not None or hi is not None:
            return lo, hi
    return None


def _between(lo, hi, fmt):
    """'A to B', or 'A' when the two are one figure; None with neither."""
    a = fmt(lo) if lo is not None else None
    b = fmt(hi) if hi is not None else None
    if a is None or b is None or a == b:
        return a or b
    return "%s to %s" % (a, b)


def _money(x):
    return number(round(x))


def _signed(x):
    return "{:+,.0f}".format(round(x))


def _percent(x):
    return "%d%%" % round(x * 100)


# ---------------------------------------------------------------------------- contracts

def rank_text(fam, ref):
    """(the band of ranks in the ladder's words, its lowest step): ('Applicant to Hunter', 1), or
    (None, None) with no ladder, no rank band, or a step the ladder lacks."""
    span = _pair(fam.get("rank"))
    lad = ref.ladder(fam.get("ladder")) if isinstance(fam.get("ladder"), str) else None
    ranks = (lad or {}).get("ranks") or []
    if span is None or span[0] is None or span[1] is None:
        return None, None
    lo, hi = _int(span[0]), _int(span[1])
    if lo is None or hi is None or not 0 <= lo <= hi < len(ranks):
        return None, None
    return cut(ranks[lo] if lo == hi else "%s to %s" % (ranks[lo], ranks[hi]), TEXT_CHARS), lo


def scale_cell(fam, ref, field, scale):
    """{"text": the scale's word for the family's highest step, "worst": that step}, or None."""
    span = _pair(fam.get(field))
    worst = _int(span[1]) if span else None
    text = cut(ref.scale_word(scale, worst), TEXT_CHARS) if worst is not None else None
    return {"text": text, "worst": worst} if text else None


def group_word(of, at, unrated):
    """The flag word over `of` rows, `at` of them not soloable and `unrated` of them unrated (ruling
    U38, `RefData.family_group`'s counts over the mental, risk and skill scales): "all" (every row at
    step 7 on one of the three), "some" (some but not all at 7: one unrated row makes "all" "some"),
    "none" (none at 7 and every row rated on all three), "?" (none at 7 and a row unrated, or no row).
    The catalog's one rule for a three-word flag over rows the record may not rate."""
    if of > 0 and at == of:
        return "all"
    if 0 < at < of:
        return "some"
    if at == 0 and of > 0 and unrated == 0:
        return "none"
    return "?"


def group_text(of, at, unrated):
    """'5 of 41 not soloable' ('12 of 12 not soloable' for all), and with unrated rows among them
    '1 of 12 not soloable, 3 not rated', so the share never reads as "the rest can be done alone"
    (ruling U38 point 4); the figures through `words.number`; None when `at` is 0."""
    if not at:
        return None
    text = "%s of %s not soloable" % (number(at), number(of))
    return text + ", %s not rated" % number(unrated) if unrated else text


NO_GROUP = {"of": 0, "at": 0, "unrated": 0, "tiers": {}}


def tiers_cell(fam, group):
    """The tier words the family's contracts carry, in TIERS' order, each with its count and the flag
    word over that tier's own rows (`group`: `RefData.family_group`'s answer)."""
    tiers = fam.get("tiers") if isinstance(fam.get("tiers"), dict) else {}
    out = []
    for t in TIERS:
        if _int(tiers.get(t)) and tiers[t] > 0:
            g = group["tiers"].get(t) or NO_GROUP
            out.append({"tier": t, "word": TIER_WORDS[t], "contracts": number(tiers[t]),
                        "group": group_word(g["of"], g["at"], g["unrated"])})
    return out


def _flag_word(has, unknown, n):
    """all, some or none over `n` members (§5.4's flag rule): all when every one has the fact, some
    when one does, none only when every member's fact is known and none has it, "?" otherwise, which
    includes no member at all."""
    if n and has == n:
        return "all"
    if has:
        return "some"
    return "none" if n and not unknown else "?"


def _no_list(site):
    """(how many unknown members, its words) for the family's on-foot contracts whose search found
    no site: its own `site.no_list` (UPDATES §5.3.7, ruling U44), never counted from the rows (a
    contract that is not on foot has a null list too). A whole number from 0 up is that count, worded
    (None for 0); one that is missing or anything else is one unknown member, worded "?"."""
    v = _int(site.get("no_list")) if isinstance(site, dict) else None
    if v is not None and v >= 0:
        return v, number(v) if v else None
    return 1, "?"


def site_cell(fam, ref):
    """§5.4's `site` for a family with on-foot contracts (its `site` not null), UP-R62:
    {"sites", "indoors", "open", "own_not_hostile", "no_list", "text"}. The members of each fact are
    the different sites its contracts' lists name and the family's unlisted on-foot contracts
    (`_no_list`), each of those an unknown member; each fact worded all, some or none, or "?"
    (`_flag_word`). `sites` and `text` count the listed sites only; with none, `sites` "0" and `text`
    "Site: ?". None only for a family whose `site` is null."""
    if fam.get("site") is None:
        return None
    unlisted, unlisted_words = _no_list(fam.get("site"))
    keys = []
    for internal in ref.family_contracts(fam.get("key")):
        row = ref.brief_row(internal) or {}
        for k in row.get("sites") if isinstance(row.get("sites"), list) else ():
            if isinstance(k, str) and k not in keys:
                keys.append(k)
    facts = [ref.site_facts(k) or {} for k in keys]
    wheres = [f.get("where") for f in facts]
    nh = [f.get("own_not_hostile") for f in facts]
    n, unknown_where = len(keys), sum(1 for w in wheres if w is None)
    indoors, open_ = wheres.count("indoors"), wheres.count("open")
    if not n:
        text = "Site: ?"
    elif indoors and open_:
        text = "Indoors at %s, open at %s of %s sites" % (number(indoors), number(open_), number(n))
    elif indoors:
        text = "Indoors at %s of %s sites" % (number(indoors), number(n))
    elif open_:
        text = "Open at %s of %s sites" % (number(open_), number(n))
    else:
        text = "Site: ? (%s sites)" % number(n)
    members = n + unlisted
    return {"sites": number(n), "indoors": _flag_word(indoors, unknown_where + unlisted, members),
            "open": _flag_word(open_, unknown_where + unlisted, members),
            "own_not_hostile": _flag_word(nh.count(True), sum(1 for v in nh if v is None) + unlisted, members),
            "no_list": unlisted_words, "text": cut(text, TEXT_CHARS)}


def marks_text(fam):
    """When the family's targets are marked: 'From the start', 'From the start on some', 'Not from
    the start', and 'at 34% left' / 'at 34 to 50% left' where the record gives it; None when the
    record gives neither."""
    marks = fam.get("marks") if isinstance(fam.get("marks"), dict) else {}
    parts = []
    start = {"all": "From the start", "some": "From the start on some", "none": "Not from the start"}
    if marks.get("from_start") in start:
        parts.append(start[marks["from_start"]])
    left = _pair(marks.get("at_percent_left"))
    if left:
        words = _between(left[0], left[1], lambda x: number(round(x)))
        parts.append(("at %s%% left" if parts else "At %s%% left") % words)
    return "; ".join(parts) or None


def window_text(fam):
    """'Delivery window' when every contract of the family has a deadline, 'Delivery window on some'
    when some do, None when none does or the record does not say. No figure (§5.6)."""
    return {"all": "Delivery window", "some": "Delivery window on some"}.get(fam.get("has_deadline"))


def pay_cell(fam, ref):
    """(text, pay_from) by §5.3.9's order without the log, per contract of the family: the record's
    figure (`pay`), else SCMDB's estimate (`RefData.pay_estimate`), else nothing. The span over the
    figures: '50,250 aUEC', '33,250 to 711,750 aUEC', 'est. 12,000 to 45,000 aUEC' when any figure in
    it is an estimate (pay_from "estimate"), else pay_from "record"; (None, None) with no figure."""
    lo = hi = None
    est = False
    for internal in ref.family_contracts(fam.get("key")):
        row = ref.brief_row(internal) or {}
        x = _num(row.get("pay"))
        if x is None or x <= 0:
            x = _num(ref.pay_estimate(internal))
            if x is None or x <= 0:
                continue
            est = True
        lo = x if lo is None else min(lo, x)
        hi = x if hi is None else max(hi, x)
    if lo is None:
        return None, None
    text = "%s aUEC" % _between(lo, hi, _money)
    return ("est. " + text, "estimate") if est else (text, "record")


def blueprints_text(fam):
    """'2 pools, 25 to 100%', '1 pool, 100%'; None with no pool."""
    bp = fam.get("blueprints") if isinstance(fam.get("blueprints"), dict) else None
    pools = _int((bp or {}).get("pools"))
    if not pools:
        return None
    text = "%s pool%s" % (number(pools), "" if pools == 1 else "s")
    chance = _pair(bp.get("chance"))
    if chance:
        text += ", " + _between(chance[0], chance[1], lambda x: str(round(x * 100))) + "%"
    return text


def contract_row(fam, ref):
    """One family's row of the contract catalog (§5.4). `group` and `group_text` (ruling U38) are
    worded from `RefData.family_group` over the whole family; group content is `group` "all"."""
    key = fam["key"]
    group = ref.family_group(key) or NO_GROUP
    word = group_word(group["of"], group["at"], group["unrated"])
    rank, rank_min = rank_text(fam, ref)
    pay, pay_from = pay_cell(fam, ref)
    systems = [s for s in fam.get("systems") or [] if isinstance(s, str)]
    lawful = fam.get("lawful")
    rep = _pair(fam.get("rep"))
    view = fam.get("view")
    row = {"key": key, "pickable": (ref.family(key) or {}).get("key") == key,
           "giver": cut(fam.get("giver"), TEXT_CHARS), "shape": cut(fam.get("shape_word"), TEXT_CHARS),
           "view": cut(view, VIEW_CHARS) if isinstance(view, str) else None,
           "setting": SETTING_WORDS.get(fam.get("setting")) if isinstance(fam.get("setting"), str) else None,
           "law": LAW_WORDS.get(lawful) if isinstance(lawful, bool) else None,
           "contracts": number(_int(fam.get("contracts"))) if _int(fam.get("contracts")) is not None else None,
           "systems": cut(", ".join(sorted(set(systems), key=str.casefold)), TEXT_CHARS) if systems else None,
           "rank": rank, "rank_min": rank_min,
           "tiers": tiers_cell(fam, group),
           "solo": scale_cell(fam, ref, "mental", "mental"),
           "group": word,
           "group_text": group_text(group["of"], group["at"], group["unrated"]) if word in ("all", "some") else None,
           "risk": scale_cell(fam, ref, "risk", "risk"),
           "site": site_cell(fam, ref), "marks": marks_text(fam), "window": window_text(fam),
           "rep": _between(rep[0], rep[1], _signed) if rep else None,
           "pay": cut(pay, TEXT_CHARS), "pay_from": pay_from,
           "blueprints": blueprints_text(fam)}
    return row


def _row_order(row):
    giver, shape = row["giver"], row["shape"]
    return (row["group"] == "all", giver is None, (giver or "").casefold(), shape is None, (shape or "").casefold(), row["key"])


def contracts_doc(ref):
    """The contract catalog's answer (§5.4), `rev` "" (`encode` puts it in). Raises TableError for a
    brief table that judges nothing (`RefData.has_briefs()` false). One row per family whose key a
    page can send back (`pickgroups.valid_key`); group content (`group` "all": every contract at step 7
    of its mental, risk or skill scale, ruling U38) is listed last, the others A to Z by giver (none last),
    then shape word."""
    if not ref.has_briefs():
        raise TableError("briefs.json: missing, not JSON, or families not an object")
    entries, systems = [], set()
    for key in ref.family_keys():
        fam = ref.family(key) if valid_key(key) is not None else None
        if fam is not None:
            entries.append(contract_row(fam, ref))
            systems.update(cut(s, TEXT_CHARS) for s in fam.get("systems") or [] if isinstance(s, str))
    entries.sort(key=_row_order)
    rows = entries
    est_from = None
    if any(r["pay_from"] == "estimate" for r in rows):
        src = ref.pay_source() or {}
        source, fetched = cut(src.get("source"), TEXT_CHARS), day(src.get("fetched"))
        est_from = "%s, %s" % (source, fetched) if source and fetched else None
    views = sorted({r["view"] for r in rows if r["view"]},
                   key=lambda v: (v not in VIEW_ORDER, VIEW_ORDER.index(v) if v in VIEW_ORDER else 0, v))
    settings = [w for w in ("Ship", "On foot", "Vehicle") if any(r["setting"] == w for r in rows)]
    laws = [w for w in ("Lawful", "Unlawful") if any(r["law"] == w for r in rows)]
    systems.discard(None)
    return {"schema": SCHEMA, "rev": "", "est_from": est_from, "rows": rows,
            "filters": {"view": views, "setting": settings, "law": laws,
                        "system": sorted(systems, key=lambda s: (s.casefold(), s))}}


def build_contracts(ref):
    """(bytes, rev) of the contract catalog (`contracts_doc`; raises TableError as it does)."""
    return encode(contracts_doc(ref))


# ---------------------------------------------------------------------------- goods

def _place(names, place):
    """A price's place for the goods catalog: `catalog.place_text`, the rule of the ore catalog and of
    every card (review T379 N4, T387), so a place is named alike everywhere: its short name, else its
    name, else the key, each cleaned and within 60 characters; None when all of them clean to nothing."""
    return place_text(names, place)


def _price_entry(e, names):
    return {"price": _money(e["price"]), "at": _place(names, e["place"]),
            "system": cut(e.get("system"), TEXT_CHARS), "date": day(e["date"]), "value": e["price"]}


def goods_doc(ref, names=None):
    """The goods catalog's answer (§5.4), `rev` "". One row per commodity of the price table with a
    price that counts (`RefData.goods_prices`: a place, a day and a figure above 0), A to Z, leaving
    out a name a page could not send back (`pickgroups.valid_key`). `buy` is the lowest dated buy
    price anywhere, `sell` the highest dated sell price anywhere, each null when the table has none;
    `margin` is absent when either is; `at` gives each place key its own prices; `legal` is null on
    every row: the price table's builder carries neither stock nor a legal flag (§14 T7). With no
    price table: no rows and `prices_from` null."""
    rows, days = [], []
    for name in ref.price_commodities():
        if valid_key(name) is None:
            continue
        p = ref.goods_prices(name)
        if p is None:
            continue
        buy = _price_entry(p["buy"], names) if p["buy"] else None
        sell = _price_entry(p["sell"], names) if p["sell"] else None
        days += [e["date"] for e in (p["buy"], p["sell"]) if e]
        row = {"key": name, "pickable": ref.commodity_name(name) == name, "legal": None, "buy": buy, "sell": sell}
        if buy and sell:
            m = sell["value"] - buy["value"]
            row["margin"] = {"text": "%s a SCU" % _signed(m), "value": m}
        row["at"] = {place: {"buy": _money(v["buy"]) if v["buy"] is not None else None,
                             "sell": _money(v["sell"]) if v["sell"] is not None else None}
                     for place, v in sorted(p["at"].items())}
        rows.append(row)
    return {"schema": SCHEMA, "rev": "",
            # "<where the figures come from>, newest <the newest day among the figures shown>", as the
            # ore catalog's `prices_from` (plan T277 §4.4, round 5b)
            "prices_from": "UEX, newest %s" % day(max(days)) if days else None,
            "rows": rows}


def build_goods(ref, names=None):
    """(bytes, rev) of the goods catalog (`goods_doc`)."""
    return encode(goods_doc(ref, names))
