"""The contract and goods catalogs (stage FW3): every contract family and every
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
"Delivery window") and no ship class is named. `rank` is the record's requirement only:
nothing here knows or compares the user's rank.

A brief table that judges nothing (missing, not JSON, or with no `families` object:
`RefData.has_briefs()` false) raises `catalog.TableError`, and the service answers 503 naming it. A
missing price table is no error: the goods answer has no rows, and `prices_from` and `goods_text`
null. The answers'
shapes are in STATE.md ("The endpoints", "The contract catalog", "The goods catalog").

A picked family's card on Combat (stage CB1, ruling U89) is made here too: `family_card(ref, key,
up_to)` words every figure over `RefData.family_span(key, up_to)` with the functions the row uses, so
a card and the table's row never differ in a word; Combat's model adds the card's tones and `up_to`.
`tag_words` (ruling U86), `own_text`, `harm_text` and `offered_text` (U89) are the wording functions
the card, the row and Combat's held contract share.

The blueprint catalog (stage AC1): `build_blueprints(ref)` gives one row per player
blueprint of reference/blueprints.json (`RefData.blueprint_keys`, `blueprint`), in the table's order, with
`from` counting the contract families `RefData.families_awarding` names ("?" while the brief table is
missing). With no blueprint table (`RefData.has_blueprints()` false) it raises `catalog.TableError`, and
the route answers 503 naming it. The answer's shape is in STATE.md ("The blueprint catalog").

A picked good's card on Cargo (stage CG1b, rulings U105, U106) is the goods catalog's row too:
`goods_row(ref, names, key)` is that row alone, `goods_card(ref, names, key, here)` its buy, sell and
margin with each entry's `here` and the raw `days`, and `prices_from(days)` the words of the
catalog's `prices_from`; `goods_doc` makes its rows and words through the same functions.
"""
from .catalog import TEXT_CHARS, TableError, cut, day, encode, place_text
from .pickgroups import TIER_WORDS, TIERS, valid_key
from .refdata import _amount_text, _day_ok
from . import taken as takenlib
from .words import number

SCHEMA = 1
NOT_BUILT = "the catalog is not built yet"
SETTING_WORDS = {"ship": "Ship", "foot": "On foot", "vehicle": "Vehicle"}
LAW_WORDS = {True: "Lawful", False: "Unlawful"}
VIEW_ORDER = ("combat", "cargo", "mission", "mining", "salvage")   # the catalog's filters; any other after, A to Z
VIEW_CHARS = 20                       # a family's view word (the board's view names)
CARD_CHARS = 160                      # a card's long texts (`needs`, `encounter`, `offered`, `harm`, the site
                                      # cell's `own_text`): equal to views.MAX_LINE, by a test of the views
                                      # (ruling U89; this module cannot import views)
TAG_CHARS = 40                        # a group's name or a faction in words (`tag_words`, ruling U86)
CARD_NAMES = 3                        # factions named on a line before ", +N more" (ruling U86)
CLASS_ORDER = TIERS + ("EndGame",)    # an encounter's combat classes in the scale's order
OWN_WORDS = "The site's own people are not hostile by default"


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
GROUP_WARN = ("foot",)   # the records' setting words on which a family's group mark is toned (the user's
                         # choice, Dec 8; T481's K2): a row's `group_tone`, and views.COMBAT_WARN["card.group"]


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
    """all, some or none over `n` members: all when every one has the fact, some
    when one does, none only when every member's fact is known and none has it, "?" otherwise, which
    includes no member at all."""
    if n and has == n:
        return "all"
    if has:
        return "some"
    return "none" if n and not unknown else "?"


def _no_list(site):
    """(how many unknown members, its words) for the family's on-foot contracts whose search found
    no site: its own `site.no_list` (ruling U44), never counted from the rows (a
    contract that is not on foot has a null list too). A whole number from 0 up is that count, worded
    (None for 0); one that is missing or anything else is one unknown member, worded "?"."""
    v = _int(site.get("no_list")) if isinstance(site, dict) else None
    if v is not None and v >= 0:
        return v, number(v) if v else None
    return 1, "?"


def site_cell(fam, ref):
    """The catalog's `site` for a family with on-foot contracts (its `site` not null):
    {"sites", "indoors", "mixed", "open", "own_not_hostile", "no_list", "text", "own_text"}. The members
    of each fact are the different sites its contracts' lists name and the family's unlisted on-foot
    contracts (`_no_list`), each of those an unknown member; each fact worded all, some or none, or "?"
    (`_flag_word`); `mixed` (stage MIX, MX-R4) is the sites whose `where` is "mixed" (open ground and
    an enclosed part of the place's own: "Partly indoors"). `sites` and `text` count the listed sites
    only (`site_text`); with none, `sites` "0" and `text` "Site: ?". None only for a family whose `site`
    is null."""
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
    indoors, mixed, open_ = wheres.count("indoors"), wheres.count("mixed"), wheres.count("open")
    text = site_text(indoors, mixed, open_, n)
    members = n + unlisted
    own = _flag_word(nh.count(True), sum(1 for v in nh if v is None) + unlisted, members)
    return {"sites": number(n), "indoors": _flag_word(indoors, unknown_where + unlisted, members),
            "mixed": _flag_word(mixed, unknown_where + unlisted, members),
            "open": _flag_word(open_, unknown_where + unlisted, members),
            "own_not_hostile": own, "no_list": unlisted_words, "text": cut(text, TEXT_CHARS),
            "own_text": own_text(own, nh.count(True), n)}


def site_text(indoors, mixed, open_, n):
    """The site cell's `text` (stage MIX, MX-R4) over `n` listed sites, `indoors`, `mixed`
    and `open_` of them reading each word: the counts that are not 0, in that order, joined by ", ",
    the first with a capital, then " of N sites", the mixed part "Partly indoors at N" when it comes
    first and "partly at N" after "Indoors at N" ("Indoors at 6, partly at 13, open at 33 of 54 sites");
    with no such count "Site: ? (N sites)", and with no listed site "Site: ?". Figures through
    `words.number`; not cut (the cell cuts it at TEXT_CHARS)."""
    if not n:
        return "Site: ?"
    parts = [p % number(c) for p, c in (("indoors at %s", indoors),
                                         ("partly at %s" if indoors else "partly indoors at %s", mixed),
                                         ("open at %s", open_)) if c]
    if not parts:
        return "Site: ? (%s sites)" % number(n)
    text = ", ".join(parts) + " of %s sites" % number(n)
    return text[0].upper() + text[1:]


def own_text(flag, has, n):
    """Who stands at a family's sites, in words (ruling U89): `flag` the site cell's `own_not_hostile`
    word, `has` the listed sites whose own people are not hostile by default, `n` the listed sites.
    "all": "The site's own people are not hostile by default at all 37 sites" ("at its 1 site" for one);
    "some": "... at 22 of 43 sites"; "?": "The site's own people: ?" (unknown is worded: on a card an
    absent line would read as nobody to worry about); "none" and anything else: None, as are "all" and
    "some" with a count that is not a whole number (`n` from 1 up, `has` from 0 up). The counts are of
    the listed sites only, as the cell's `text` counts them, through `words.number`; within CARD_CHARS."""
    if flag == "?":
        return "The site's own people: ?"
    if flag == "all":
        if _int(n) is None or n < 1:
            return None
        text = "%s at its 1 site" % OWN_WORDS if n == 1 else "%s at all %s sites" % (OWN_WORDS, number(n))
    elif flag == "some":
        if _int(n) is None or _int(has) is None or n < 1 or has < 0:
            return None
        text = "%s at %s of %s sites" % (OWN_WORDS, number(has), number(n))
    else:
        return None
    return cut(text, CARD_CHARS)


def harm_text(fam):
    """The family's do-not-harm flags in words (ruling U89; `do_not_harm`, the whole family's on a
    row, the part's on a card): "Allies: do not harm" for `allies` "all", "Allies: do not harm on some"
    for "some", the same for `civilians` with "Civilians", allies first, joined by "; "; None with
    neither, with "none", and with an object that is null or not an object. Within CARD_CHARS."""
    d = fam.get("do_not_harm") if isinstance(fam, dict) else None
    if not isinstance(d, dict):
        return None
    parts = []
    for flag, word in (("allies", "Allies"), ("civilians", "Civilians")):
        if d.get(flag) == "all":
            parts.append("%s: do not harm" % word)
        elif d.get(flag) == "some":
            parts.append("%s: do not harm on some" % word)
    return cut("; ".join(parts), CARD_CHARS) if parts else None


def offered_text(fam):
    """Where a family is offered (ruling U89, the whole family's `offered`), in whole pieces: each
    piece that is a text, cut as the catalog cuts a text (TEXT_CHARS), in the table's order, joined by
    "; " (a piece has commas of its own). The longest run of the first pieces whose text, with ";
    +N more" when N pieces are left out, is within CARD_CHARS; the first piece is always in. None
    with no piece."""
    offered = fam.get("offered") if isinstance(fam, dict) else None
    if not isinstance(offered, list):
        return None
    pieces = [p for p in (cut(x, TEXT_CHARS) for x in offered if isinstance(x, str)) if p]
    for k in range(len(pieces), 0, -1):
        text = "; ".join(pieces[:k])
        if k < len(pieces):
            text += "; +%s more" % number(len(pieces) - k)
        if len(text) <= CARD_CHARS or k == 1:
            return cut(text, CARD_CHARS)
    return None


def tag_words(text):
    """A record's tag in words, for a group's name and a faction (ruling U86): underscores become
    spaces, a space goes before a capital letter that follows a lower-case letter, spaces at the two
    ends are taken off, and nothing else changes ("PrivateSecurity" -> "Private Security", "UEE_Navy"
    -> "UEE Navy", "Wave1" and "Ninetails" stay, "First Wave " -> "First Wave"); proper names split
    too ("XenoThreat" -> "Xeno Threat"), as ruled. Cut to TAG_CHARS with the catalog's `cut`. None
    for a non-text and a text that is empty once stripped."""
    if not isinstance(text, str):
        return None
    t = text.replace("_", " ")
    out = []
    for i, c in enumerate(t):
        if i and c.isupper() and t[i - 1].islower():
            out.append(" ")
        out.append(c)
    return cut("".join(out).strip(), TAG_CHARS)


# An encounter's faction tag -> the name drawn (the user's choice of CB-D's design, Dec 8; T481's K1,
# CB1 fix 2): the game's own where it has one, its global.ini key beside it [game, build 4.10.201.48085,
# read Dec 8], else the tag's words. By hand: the encounter tags name no Faction record. Every tag of
# the tracked briefs.json is a key (a test says so); a tag a later build adds reads in tag words.
# First Legion and Shattered Blade are new in 5.0 [game, build 5.0.205.33738's briefs.json, Dec 18].
FACTION_NAMES = {
    "Advocacy": "Advocacy",                              # factions_advocacy_displayname
    "AssociatedScienceandDevelopment": "ASD",            # factions_asd_displayname
    "CitizensForProsperity": "Citizens For Prosperity",  # citizensforpyro_repui_name
    "Civilians": "Civilians",                            # vehicle_factioncivilians
    "ContestedZone": "Contested Zone",                   # contestedzone
    "Criminal": "Criminal",                              # vehicle_factioncriminal
    "FirstLegion": "First Legion",                       # factions_firstlegion_displayname
    "FrontierFighters": "Frontier Fighters",             # ff_phase1_a_from
    "HeadHunters": "Headhunters",                        # headhunters_repui_name
    "KaboosEnemy": "Kaboos Enemy",                       # no game text: the tag's words
    "Ninetails": "Nine Tails",                           # factions_ninetail_displayname
    "PeopleAlliance": "People's Alliance",               # peoplesalliance_repui_name (the tag lacks the s) [verify]
    "Pirates": "Pirates",                                # vehicle_factionpirates
    "PrivateSecurity": "Private Security",               # vehicle_factionprivate_security
    "Pyro_Outlaw": "Pyro Outlaw",                        # no game text: the tag's words
    "Salamanders": "Salamanders",                        # no game text of that name: the tag's words
    "ShatteredBlade": "Shattered Blade",                 # shatteredblade_repui_name
    "UEE_Navy": "UEE Navy",                              # factions_navy_displayname
    "Vanduul": "Vanduul",                                # vanduul_repui_name
    "XenoThreat": "XenoThreat",                          # factions_xenothreat_displayname
}


def faction_words(tag):
    """The name a faction tag is drawn by: FACTION_NAMES' where the tag is a key, else `tag_words(tag)`
    (None for a non-text or an empty one). A group's own name keeps `tag_words` (ruling U86)."""
    if isinstance(tag, str) and tag in FACTION_NAMES:
        return FACTION_NAMES[tag]
    return tag_words(tag)


def _names_text(tags):
    """Faction tags in words (`faction_words`, CB1 fix 2), the different ones A to Z, the first
    CARD_NAMES and ", +N more"; None with none."""
    words = sorted({w for w in (faction_words(t) for t in tags) if w}, key=lambda w: (w.casefold(), w))
    if not words:
        return None
    shown = words[:CARD_NAMES]
    more = len(words) - len(shown)
    return ", ".join(shown) + (", +%s more" % number(more) if more else "")


def _classes_text(classes):
    """An encounter's combat classes as a span (ruling U86): the lowest and the highest in the scale's
    order (CLASS_ORDER; a class it lacks after them, A to Z), each in `pickgroups.TIER_WORDS`' word,
    else in tag words: "Very easy to Hard", one word when it is one; None with none. Never a ship
    class: these are the record's difficulty tags."""
    found = sorted({c for c in classes if isinstance(c, str) and tag_words(c)},
                   key=lambda c: (0, CLASS_ORDER.index(c), "") if c in CLASS_ORDER else (1, 0, c.casefold()))
    if not found:
        return None
    lo, hi = (TIER_WORDS.get(c) or tag_words(c) for c in (found[0], found[-1]))
    return lo if lo == hi else "%s to %s" % (lo, hi)


def _tags(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _no_ships(g):
    """True for an encounter group whose `ships` is [0, 0]: the record says it has no ship, so it gives
    a card no "Ships" and Combat's held contract no line (the lead's ruling, CB1 fix 1)."""
    s = g.get("ships")
    return isinstance(s, list) and len(s) == 2 and _int(s[0]) == 0 and _int(s[1]) == 0


def _encounter_text(ref, key, up_to=None):
    """A card's `encounter` (ruling U89): one line over the contracts `RefData.family_contracts(key,
    up_to)` names (each different encounter once), None when none has one. Ships: "Ships: " and,
    joined by ", ", the factions over every kept group (`_names_text`) and the classes' span
    (`_classes_text`); "Ships" alone with neither; a group whose ships are [0, 0] is no group here
    (`_no_ships`). People: "People: up to 18" (the largest `most` over the part), with ", some ?" after
    it when another people count of the part is unknown (a `most` that is not a whole number from 0
    up), "People: ?" when none is known (the lead's ruling, CB1 fix 1: what the record does not know
    shows as unknown), then ", " and the factions the same way. Both: joined by "; ". Never a count of
    ships (whether a contract's groups come together is not in the record) and never a ship class
    (`RefData.brief` drops the encounter's `classes`). Within CARD_CHARS."""
    seen, encs = set(), []
    for internal in ref.family_contracts(key, up_to):
        k = (ref.brief_row(internal) or {}).get("encounter")
        if isinstance(k, str) and k not in seen:
            seen.add(k)
            e = ((ref.brief(internal) or {}).get("contract") or {}).get("encounter")
            if isinstance(e, dict):
                encs.append(e)
    ships = people = unknown = False
    factions, classes, people_factions, most = [], [], [], None
    for e in encs:
        groups = ([g for g in e.get("groups") or () if isinstance(g, dict) and not _no_ships(g)]
                  if isinstance(e.get("groups"), list) else [])
        if groups:
            ships = True
            for g in groups:
                factions += _tags(g.get("faction"))
                classes += _tags(g.get("class"))
        p = e.get("people")
        if isinstance(p, dict):
            people = True
            m = _int(p.get("most"))
            if m is not None and m >= 0:
                most = m if most is None else max(most, m)
            else:
                unknown = True
            people_factions += _tags(p.get("factions"))
    parts = []
    if ships:
        bits = [b for b in (_names_text(factions), _classes_text(classes)) if b]
        parts.append("Ships: " + ", ".join(bits) if bits else "Ships")
    if people:
        named = _names_text(people_factions)
        head = "People: ?" if most is None else "People: up to %s%s" % (number(most), ", some ?" if unknown else "")
        parts.append(head + (", " + named if named else ""))
    return cut("; ".join(parts), CARD_CHARS) if parts else None


def _needs_text(fam, ref):
    """A card's `needs` (ruling U89): "Needs " and the ladder's word for the family's (the part's)
    lowest rank step (`rank_text`'s second answer) when that step is 1 or more; None at step 0, with
    no ladder, no band, or a step the ladder lacks. The record's requirement only: nothing here knows
    the user's rank. Within CARD_CHARS."""
    _band, lo = rank_text(fam, ref)
    if not lo:
        return None
    ranks = (ref.ladder(fam.get("ladder")) or {}).get("ranks") or []
    return cut("Needs " + ranks[lo], CARD_CHARS) if lo < len(ranks) else None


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
    when some do, None when none does or the record does not say. No figure."""
    return {"all": "Delivery window", "some": "Delivery window on some"}.get(fam.get("has_deadline"))


def pay_cell(fam, ref, up_to=None):
    """(text, pay_from) in this order, without the log, per contract of the family: the record's
    figure (`pay`), else SCMDB's estimate (`RefData.pay_estimate`), else nothing. The span over the
    figures: '50,250 aUEC', '33,250 to 711,750 aUEC', 'est. 12,000 to 45,000 aUEC' when any figure in
    it is an estimate (pay_from "estimate"), else pay_from "record"; (None, None) with no figure. With
    `up_to` (a tier's key, a card's part, ruling U83): over `RefData.family_contracts(key, up_to)`,
    exactly the contracts `family_span(key, up_to)` covers."""
    lo = hi = None
    est = False
    key = fam.get("key")
    for internal in ref.family_contracts(key) if up_to is None else ref.family_contracts(key, up_to):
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


def _family_words(fam):
    """The words a row and a card give the same way, over whatever `fam` spans (the whole family on a
    row, `family_span`'s part on a card)."""
    systems = [s for s in fam.get("systems") or [] if isinstance(s, str)]
    lawful = fam.get("lawful")
    rep = _pair(fam.get("rep"))
    return {"giver": cut(fam.get("giver"), TEXT_CHARS), "shape": cut(fam.get("shape_word"), TEXT_CHARS),
            "setting": SETTING_WORDS.get(fam.get("setting")) if isinstance(fam.get("setting"), str) else None,
            "law": LAW_WORDS.get(lawful) if isinstance(lawful, bool) else None,
            "contracts": number(_int(fam.get("contracts"))) if _int(fam.get("contracts")) is not None else None,
            "systems": cut(", ".join(sorted(set(systems), key=str.casefold)), TEXT_CHARS) if systems else None,
            "rep": _between(rep[0], rep[1], _signed) if rep else None,
            "marks": marks_text(fam), "blueprints": blueprints_text(fam)}


def contract_row(fam, ref):
    """One family's row of the contract catalog. `group` and `group_text` (ruling U38) are
    worded from `RefData.family_group` over the whole family; group content is `group` "all". `harm`
    (`harm_text`) and the site cell's `own_text` (`own_text`) since stage CB1 (ruling U89). `taken` (where the
    contracts are taken, null for the mobiGlas), `taken_at` (the filter's words) and `guild` (what the guild
    asks and gives) since T1076 (`taken.py`)."""
    key = fam["key"]
    group = ref.family_group(key) or NO_GROUP
    word = group_word(group["of"], group["at"], group["unrated"])
    rank, rank_min = rank_text(fam, ref)
    pay, pay_from = pay_cell(fam, ref)
    w = _family_words(fam)
    view = fam.get("view")
    row = {"key": key, "pickable": (ref.family(key) or {}).get("key") == key,
           "giver": w["giver"], "shape": w["shape"],
           "view": cut(view, VIEW_CHARS) if isinstance(view, str) else None,
           "setting": w["setting"], "law": w["law"], "contracts": w["contracts"], "systems": w["systems"],
           "rank": rank, "rank_min": rank_min,
           "tiers": tiers_cell(fam, group),
           "solo": scale_cell(fam, ref, "mental", "mental"),
           "group": word,
           "group_text": group_text(group["of"], group["at"], group["unrated"]) if word in ("all", "some") else None,
           "group_tone": "warn" if word in ("all", "some") and fam.get("setting") in GROUP_WARN else None,
           "risk": scale_cell(fam, ref, "risk", "risk"),
           "site": site_cell(fam, ref), "marks": w["marks"], "window": window_text(fam),
           "rep": w["rep"],
           "pay": cut(pay, TEXT_CHARS), "pay_from": pay_from,
           "blueprints": w["blueprints"], "harm": harm_text(fam),
           "taken": takenlib.taken_cell(fam, ref), "taken_at": takenlib.at_words(fam, ref),
           "guild": takenlib.guild_cell(fam, ref)}
    return row


def _contracts_text(fam):
    """A card's `contracts_text` (T481's K4, CB1 fix 2): "41 contracts", "1,234 contracts", "1 contract";
    None where the span's `contracts` is not a whole number from 0 up."""
    n = _int(fam.get("contracts"))
    if n is None or n < 0:
        return None
    return "1 contract" if n == 1 else "%s contracts" % number(n)


def family_card(ref, key, up_to=None):
    """A picked family's card on Combat (ruling U89), or None where `RefData.family_span(key, up_to)`
    is None (a family the table lacks, an `up_to` its tiers lack). `up_to` is a tier's key ("Hard") or
    None. Every figure is over that span and worded by the function `contract_row` uses for the same
    thing: {"key", "giver", "shape", "setting", "law", "unlawful", "contracts", "contracts_text", "needs", "solo",
    "group", "group_text", "risk", "rep", "pay", "pay_from", "blueprints", "systems", "offered",
    "marks", "encounter", "site", "harm", "taken", "guild"}. `unlawful` is True where the family's `lawful` is False,
    False where True, None otherwise; `solo` and `risk` are `scale_cell`'s `text`; `group` and
    `group_text` come from `family_group(key, up_to)`; `pay` from `pay_cell(fam, ref, up_to)`;
    `offered` and `site` are the whole family's. The card sets no tone and has no `up_to`:
    Combat's model adds those (rulings U87, U89)."""
    fam = ref.family_span(key, up_to)
    if fam is None:
        return None
    k = fam["key"]
    w = _family_words(fam)
    group = ref.family_group(k, up_to) or NO_GROUP
    word = group_word(group["of"], group["at"], group["unrated"])
    pay, pay_from = pay_cell(fam, ref, up_to)
    lawful = fam.get("lawful")
    return {"key": k, "giver": w["giver"], "shape": w["shape"], "setting": w["setting"], "law": w["law"],
            "unlawful": (not lawful) if isinstance(lawful, bool) else None,
            "contracts": w["contracts"], "contracts_text": _contracts_text(fam), "needs": _needs_text(fam, ref),
            "solo": (scale_cell(fam, ref, "mental", "mental") or {}).get("text"),
            "group": word,
            "group_text": group_text(group["of"], group["at"], group["unrated"]) if word in ("all", "some") else None,
            "risk": (scale_cell(fam, ref, "risk", "risk") or {}).get("text"),
            "rep": w["rep"], "pay": cut(pay, TEXT_CHARS), "pay_from": pay_from, "blueprints": w["blueprints"],
            "systems": w["systems"], "offered": offered_text(fam), "marks": w["marks"],
            "encounter": _encounter_text(ref, k, up_to), "site": site_cell(fam, ref), "harm": harm_text(fam),
            "taken": takenlib.taken_cell(fam, ref, up_to), "guild": takenlib.guild_cell(fam, ref)}


def _row_order(row):
    giver, shape = row["giver"], row["shape"]
    return (row["group"] == "all", giver is None, (giver or "").casefold(), shape is None, (shape or "").casefold(), row["key"])


def contracts_doc(ref):
    """The contract catalog's answer, `rev` "" (`encode` puts it in). Raises TableError for a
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
    at = [w for w in takenlib.AT if any(w in r["taken_at"] for r in rows)]
    systems.discard(None)
    families = "1 family" if len(rows) == 1 else "%s families" % number(len(rows))
    return {"schema": SCHEMA, "rev": "", "est_from": est_from,
            "families_text": families + " in this build's table",          # T481's K3, CB1 fix 2
            "rows": rows,
            "filters": {"view": views, "setting": settings, "law": laws, "taken": at if len(at) > 1 else [],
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


def _goods_row(ref, names, key):
    """(the goods catalog's row for commodity `key`, the `RefData.goods_prices` answer it was made
    from), or None where the catalog makes no row: a key a page could not send back
    (`pickgroups.valid_key`), or no price that counts. `key` is the price table's own name, compared
    exactly (`goods_prices` takes no alias). The one maker of a row: `goods_doc`, `goods_row` and
    `goods_card` all read it, so a card and the table cannot differ."""
    if valid_key(key) is None:
        return None
    p = ref.goods_prices(key)
    if p is None:
        return None
    buy = _price_entry(p["buy"], names) if p["buy"] else None
    sell = _price_entry(p["sell"], names) if p["sell"] else None
    row = {"key": key, "pickable": ref.commodity_name(key) == key, "legal": None, "buy": buy, "sell": sell}
    if buy and sell:
        m = sell["value"] - buy["value"]
        row["margin"] = {"text": "%s a SCU" % _signed(m), "value": m}
    row["at"] = {place: _at_entry(v) for place, v in sorted(p["at"].items())}
    return row, p


def _at_entry(v):
    """One place's prices in a row's `at`: {"buy", "sell"} in words, each null where the place has
    none, and the day of each figure's own row in words (`buy_date`, `sell_date`: stage CG1b, the
    addendum's DK2; DECISIONS DP-13), each present exactly where its figure is not null."""
    out = {"buy": _money(v["buy"]) if v["buy"] is not None else None,
           "sell": _money(v["sell"]) if v["sell"] is not None else None}
    for side in ("buy", "sell"):
        if v[side] is not None:
            out[side + "_date"] = day(v.get(side + "_date"))
    return out


def _raw_days(p):
    """The raw days ('YYYY-MM-DD') of a `goods_prices` answer's buy and sell entries, buy first."""
    return [e["date"] for e in (p["buy"], p["sell"]) if e]


def _figure_days(p):
    """The raw days of every figure a row of the catalog holds: its buy and sell entries' and each
    `at` figure's (stage CG1b, the addendum's DK2), for the catalog's `prices_from`: the newest day a
    reader of the table can meet. A card's `days` stays `_raw_days`."""
    return _raw_days(p) + [d for v in p["at"].values() for d in (v.get("buy_date"), v.get("sell_date")) if d]


def goods_text(n):
    """The words for how many rows the goods catalog sends (stage CG1b, the addendum's DK3), as the
    contract catalog's `families_text`: "124 goods with a price", "1 good with a price"; None with no
    row."""
    if not n:
        return None
    return "1 good with a price" if n == 1 else "%s goods with a price" % number(n)


def goods_row(ref, names, key):
    """The goods catalog's row for one commodity (stage CG1b, ruling U105): exactly the row
    `goods_doc` makes for it (`key`, `pickable`, `legal`, `buy`, `sell`, `margin` when both sides are
    there, `at`), or None where `goods_doc` makes none. `key` is compared exactly with the price
    table's own names (`RefData.price_commodities`), with no alias."""
    made = _goods_row(ref, names, key)
    return made[0] if made else None


def goods_card(ref, names, key, here=None):
    """A picked good's card for Cargo's model (stage CG1b, ruling U106): {"key", "buy", "sell",
    "margin", "days"}, or None where `goods_row` is None. `buy` and `sell` are the row's entries
    ({"price", "at", "system", "date", "value"}) each with one key more, `here`: true exactly when
    `here` is a text equal to the entry's own place key (`RefData.goods_prices`' `place`), null where
    the row's is. `margin` is the row's {"text", "value"}, null where the row has none. `days` is the
    raw days ('YYYY-MM-DD') of the buy and the sell entry, buy first, a list of 0 to 2: the model
    reads it for its `prices_from` and takes it off the card before sending (each entry's `date` is
    already worded). New dicts: the row is not changed."""
    made = _goods_row(ref, names, key)
    if made is None:
        return None
    row, p = made

    def side(entry, raw):
        return None if entry is None else dict(entry, here=isinstance(here, str) and here == raw["place"])
    return {"key": row["key"], "buy": side(row["buy"], p["buy"]), "sell": side(row["sell"], p["sell"]),
            "margin": dict(row["margin"]) if "margin" in row else None, "days": _raw_days(p)}


def prices_from(days):
    """The words naming where the figures come from and their newest day, as the goods catalog's
    `prices_from` and the ore catalog's (plan T277 §4.4, round 5b): "UEX, newest Dec 3" over a list of
    days 'YYYY-MM-DD'. A day counts as the price table counts one (`refdata._day_ok`); None for an
    empty list, one with no such day, or anything that is not a list of them."""
    try:
        good = [d for d in days if _day_ok(d)]
    except TypeError:
        return None
    return "UEX, newest %s" % day(max(good)) if good else None


def goods_doc(ref, names=None):
    """The goods catalog's answer, `rev` "". One row per commodity of the price table with a
    price that counts (`RefData.goods_prices`: a place, a day and a figure above 0), A to Z, leaving
    out a name a page could not send back (`pickgroups.valid_key`). `buy` is the lowest dated buy
    price anywhere, `sell` the highest dated sell price anywhere, each null when the table has none;
    `margin` is absent when either is; `at` gives each place key its own prices; `legal` is null on
    every row: the price table's builder carries neither stock nor a legal flag. With no
    price table: no rows and `prices_from` null. Each row is `goods_row`'s (made by `_goods_row`, as a
    card's is), and `prices_from` is `prices_from`'s words over the days of every figure the rows
    hold, the `at` entries' with the rest (stage CG1b, the addendum's DK2). `goods_text` words how
    many rows there are (DK3), null with none."""
    rows, days = [], []
    for name in ref.price_commodities():
        made = _goods_row(ref, names, name)
        if made is None:
            continue
        rows.append(made[0])
        days += _figure_days(made[1])
    return {"schema": SCHEMA, "rev": "",
            # "<where the figures come from>, newest <the newest day among the figures shown>", as the
            # ore catalog's `prices_from` (plan T277 §4.4, round 5b)
            "prices_from": prices_from(days),
            "goods_text": goods_text(len(rows)),
            "rows": rows}


def build_goods(ref, names=None):
    """(bytes, rev) of the goods catalog (`goods_doc`)."""
    return encode(goods_doc(ref, names))


# ---------------------------------------------------------------------------- blueprints (stage AC1)

KIND_TEXT = {"armor": "Armor", "personal weapons": "Personal weapon", "ship weapons": "Ship weapon",
             "ship components": "Ship component",
             "gadgets": "Gadget"}                     # the table's kind words (tools/guide_catalog.py KIND_WORDS)
CHOICE_WORDS = " (a choice)"          # after a need the recipe lets the crafter choose (`alt`): never worded as needed whole


def kind_text(kind):
    """One blueprint's kind in words ("ship components" -> "Ship component"); any other stored word as
    it is (cut to TEXT_CHARS); None for a non-text."""
    if not isinstance(kind, str):
        return None
    return KIND_TEXT.get(kind) or cut(kind, TEXT_CHARS)


def slot_text(slot):
    """The made item's stored type in plain words: a dot and an underscore become a space, a space goes
    before a capital that follows a lower-case letter, and every word after the first that is a capital
    and lower-case letters is put in lower case ("QuantumDrive" -> "Quantum drive",
    "Char_Armor_Helmet.Medium" -> "Char armor helmet medium"; "EMP" stays). Cut to TAG_CHARS; None for a
    non-text or nothing left."""
    if not isinstance(slot, str):
        return None
    t = slot.replace(".", " ").replace("_", " ")
    out = []
    for i, c in enumerate(t):
        if i and c.isupper() and t[i - 1].islower():
            out.append(" ")
        out.append(c)
    words = "".join(out).split()
    words = words[:1] + [w.lower() if w[:1].isupper() and w[1:].islower() else w for w in words[1:]]
    return cut(" ".join(words), TAG_CHARS)


def size_text(size):
    """"S3" for a whole size from 0 up; None for anything else."""
    if isinstance(size, float) and size.is_integer():
        size = int(size)
    return "S%d" % size if isinstance(size, int) and not isinstance(size, bool) and size >= 0 else None


def time_text(seconds):
    """A craft time: under an hour whole minutes, rounded down, at least "1 min" ("28 min"); from an
    hour hours and minutes, the minutes in two digits and rounded down ("2 h 05 min": the design the user
    chose, T580 AK1; "2:05" beside a clock icon read as a time of day); None with no time."""
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or seconds != seconds or seconds < 0 \
            or seconds == float("inf"):
        return None
    if seconds < 3600:
        return "%d min" % max(1, int(seconds // 60))
    h, m = divmod(int(seconds // 60), 60)
    return "%d h %02d min" % (h, m)


def _need_piece(n):
    """One need in words: its ore's name (else the resource's) and its amount ("Agricium 4.28", "Example
    Gem 3"), CHOICE_WORDS after it when `alt` is true; the name alone with no amount above 0; None with
    no name."""
    name = cut(n.get("ore") if isinstance(n.get("ore"), str) else n.get("resource"), TEXT_CHARS)
    if name is None:
        return None
    a = n.get("amount")
    if isinstance(a, (int, float)) and not isinstance(a, bool) and 0 < a < float("inf"):
        name = "%s %s" % (name, _amount_text(a, None))
    return name + (CHOICE_WORDS if n.get("alt") is True else "")


def blueprint_needs_text(needs):
    """A blueprint's needs in words: the SCU ones first, the largest amount first, then every other
    (a count, such as a hand-mined gem) in the recipe's order; joined by ", ", in whole pieces: the
    longest run of the first pieces whose text, with ", +N more" when N pieces are left out, is within
    CARD_CHARS (the first piece always in, cut). None with no need."""
    scu = [n for n in needs if n.get("unit") == "SCU"]
    scu.sort(key=lambda n: -n["amount"] if isinstance(n.get("amount"), (int, float)) and
             not isinstance(n.get("amount"), bool) and n["amount"] == n["amount"] else float("inf"))
    pieces = [p for p in (_need_piece(n) for n in scu + [n for n in needs if n.get("unit") != "SCU"]) if p]
    for k in range(len(pieces), 0, -1):
        text = ", ".join(pieces[:k])
        if k < len(pieces):
            text += ", +%s more" % number(len(pieces) - k)
        if len(text) <= CARD_CHARS or k == 1:
            return cut(text, CARD_CHARS)
    return None


def min_quality_text(needs):
    """The highest `min_quality` among the needs, in words ("600", "1,000"); None with none."""
    qs = [q for q in (n.get("min_quality") for n in needs)
          if isinstance(q, (int, float)) and not isinstance(q, bool) and q == q and abs(q) != float("inf")]
    if not qs:
        return None
    q = max(qs)
    return number(q) if float(q).is_integer() else number(q, 2)


def from_text(families):
    """(`from`, `from_n`) of `RefData.families_awarding`'s answer: ("3 contract families", 3), ("1
    contract family", 1), ("No contract family", 0); ("?", None) when it answers None."""
    if families is None:
        return "?", None
    n = len(families)
    if n == 0:
        return "No contract family", 0
    return ("1 contract family" if n == 1 else "%s contract families" % number(n)), n


def blueprint_row(ref, key):
    """One row of the blueprint catalog, or None for a key the table lacks or a page could not send back
    (`pickgroups.valid_key`)."""
    if valid_key(key) is None:
        return None
    bp = ref.blueprint(key)
    if bp is None:
        return None
    needs = [n for n in bp.get("needs") or [] if isinstance(n, dict)]
    stats = [s for s in bp.get("stats") or [] if isinstance(s, str) and s]
    frm, frm_n = from_text(ref.families_awarding(bp["key"]))
    t = time_text(bp.get("time_s"))
    return {"key": bp["key"], "name": cut(bp.get("name"), TEXT_CHARS), "kind": kind_text(bp.get("kind")),
            "slot": slot_text(bp.get("slot")), "size": size_text(bp.get("size")),
            "time": t, "value_time": bp.get("time_s") if t is not None else None,
            "needs": blueprint_needs_text(needs), "min_quality": min_quality_text(needs),
            "stats": cut(", ".join(stats), CARD_CHARS) if stats else None,
            "from": frm, "from_n": frm_n}


def blueprint_count_text(n):
    """The catalog's `blueprints_text`: "1,627 blueprints in this build's table", "1 blueprint in this build's table"."""
    return ("1 blueprint" if n == 1 else "%s blueprints" % number(n)) + " in this build's table"


def blueprints_doc(ref):
    """The blueprint catalog's answer, `rev` "". Raises TableError with no blueprint table
    (`RefData.has_blueprints()` false). One row per row of the table, in its order (`blueprint_row`)."""
    if not ref.has_blueprints():
        raise TableError("blueprints.json: missing, not JSON, or rows not a list")
    rows = [r for r in (blueprint_row(ref, k) for k in ref.blueprint_keys()) if r is not None]
    return {"schema": SCHEMA, "rev": "", "blueprints_text": blueprint_count_text(len(rows)), "rows": rows}


def build_blueprints(ref):
    """(bytes, rev) of the blueprint catalog (`blueprints_doc`; raises TableError as it does)."""
    return encode(blueprints_doc(ref))
