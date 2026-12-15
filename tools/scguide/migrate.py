"""scguide.migrate - the schema-1 state file and the game plan page's journal moved into the schema-2
store (SC Guide plan T854, section 5.1; stage J2).

    python -m scguide.migrate --state gameplan/data/state.json --page gameplan/index.html --out <folder> [--names FILE]

(run from tools/, or through `guide.py user migrate` once the lead wires it). It writes `<out>/user/`,
a store scguide/user.py reads, and `<out>/migrate-report.json`, and prints counts. It never writes
into a folder that already holds anything, so it cannot overwrite a store; the real store is written
by the cutover (J4), never by this module.

What it does, rule by rule:
  - Names become links, matched against the records the Guide's ids index holds (scguide/ids.py over
    the reused tables of --ref, the game tables of --game, and the blueprint catalog --blueprints when
    --game has none): an ore by its name in ores.json (a resource only when no ore has the name), a
    ship by its display name among the classes that are no `variant`, a place by a name locations.json
    gives it, a refining method, ladder, giver, contract or event by its record's name, and a
    blueprint through the catalog's names index as the page's bp-owned block resolves it (the entry's
    `record` when it has one). Names compare with case folded and nothing else. **Nothing is
    guessed:** a name that matches no record, or more than one, goes to the report and stays out of
    the store; a field the store requires leaves its whole entry out (every value of it reported),
    an optional one only itself.
  - The name map (--names FILE, the user's, written by hand and kept out of the repo): {kind: {name as
    the state or page writes it: "kind:id"}}, keys starting with _ comments. It is looked up first, by
    the name exactly as written (outer spaces aside), and is the only way past the exactly-one-match
    rule. Every address must be a record of the tables given and of its section's kind, else the run
    stops naming it, writing nothing. The report lists the entries used and unused.
  - The game tables are read as their builders write them (guide/data/game/live/<table>.json): K8's
    `reputation` (ladders and organizations in `records`, the ladders each organization's page shows
    in `contexts`) and K9's `mission_extras` (givers, events and the older mission system's contracts
    in `records`).
  - A standing (the lead's answer to T875's question 6, T878): `who` names the organization, `org`
    when exactly one organization has the name (or the map's org section gives it); `ladder` is the
    map's ladder section, else, of the ladders that organization's reputation context shows, the one
    with a rank named as the target's ("800, Jr. Contractor") starting at goal_at. Ladders are named by
    activity ("Standing", "Courier") and several organizations share one [game, 4.10.3], so a ladder
    is never found by the `who` name. No ladder: the standing is left out and reported; no org with a
    ladder: the standing keeps its ladder and the org is reported.
  - A blueprint's `from`: the name map first (its contract, giver, event and org sections); then the
    one contract, giver or event of that name; else, for "<giver>, <contract title>" (split at the first
    ", "), the one contract with that title whose giver is the one giver the first part names (the
    contract's giver_link, or its giver's name as that giver record names it); else the one organization
    of that name (T881: some awards name a firm with no giver record). Anything else is reported and the
    field left out.
  - A rejected entry's `giver` (T881): the name map's giver and org sections first; then the one giver
    of that name; else, when no giver has the name, the one organization of it (user.py lets the field
    link to either kind). Two givers of the name are reported, with no look at the organizations.
  - A `when` such as "Dec 3 7:23 PM" becomes the ISO minute "2026-12-03 19:23", the year taken as
    gameplan.done_day takes it (the year of `updated`, or the year before for a later month and day);
    times are the user's local time and no zone is written. An objective's `done` becomes an ISO day
    by the same rule. A {standing:ID} token is replaced by that standing's value (schema 2 has no
    token for it), and each replacement is reported.
  - Prose fields schema 2 does not keep (an objective's aim, steps, next and done line, a ship's
    as_of, a standing's goal, the recipes, the ranks, the pinned ids) are reported whole: the plan
    documents and the journal take them by hand (J3).
  - R-M3: every leaf of the state file (every value that is no object or list, and every empty object
    or list) is either carried into the store or reported, never both and never neither. The run
    stops, writing nothing, when one is neither (`Ledger.unaccounted`).
  - The journal: each li#j-MMDD-n of a details.day#day-MMDD becomes an entry of the day file the
    day's <time datetime> names, with the id j-<yyyymmdd>-<n> (the old-to-new map is in the report).
    The b.hl text is the title; a <time> of one clock or a clock range is start and end, and any other
    <time> words go into `time_note` as they are (plain text of at most 60 characters, user.py; words
    that are not are reported, listed in times_in_words with `carried` false); the rest is the body. <br> and <p> start a paragraph, <ul> is a list
    and <ol> steps, <table> a table, <img> a picture copied into user/img/; <b> becomes **bold**,
    span.k KIND a mark {KIND: words} without the kind's own word ("worked out" for inf), and
    <a href="#anchor"> a link when the anchor has a successor (another journal entry, or --moves) and
    plain words otherwise (reported). Italics and other inline forms keep their words and lose their
    form (counted).
  - The entry kind rule (the lead's answer to T875's question 2): "decision" for a title that starts
    "Decision:"; else "plan" for <time> words holding "planning"; else "session" for a clock range; else
    "note" (entry_kind).
  - R-M1: for every entry the words a reader sees are the same before and after: the old li's text
    without its <time>, against the written store's entry as user.check_store compiles it (title, then
    every block's texts; the <time> words that went into `time_note` counted first on both sides; a mark as the page words it, kind word and detail joined by " · "; pictures
    left out on both sides), whitespace folded. Each entry that differs is printed and the run exits 1.
  - The pictures of the page's gallery (section#gallery) are copied into user/img/ and listed in the
    report with their alt text and caption: the store has no field that hangs a picture on an item;
    hanging them on items waits for stage J3c (the lead's answer to T875's question 4).

The report (`migrate-report.json`): counts; every leaf reported with its reason and value; the
unresolved names; the old-to-new entry ids; the times kept as words; the anchors with no successor;
the forms dropped; the standing tokens filled; the pictures; the name map's entries used and unused
(`names_map`); and R-M1's differing entries. It holds
the user's own words and stays beside the store, out of the repo.

Tests: `python -B -m unittest discover -s tools -p "test_guide_migrate.py"` (fixture: scguide_fixture/migrate/).
"""
import argparse
import datetime
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

if str(Path(__file__).resolve().parents[1]) not in sys.path:      # tools/, for gameplan's page parser
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gameplan as G                                                # noqa: E402

from . import compile as C
from . import ids as I
from . import text as T
from . import user as U

ROOT = U.ROOT
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
KIND_WORD = {"inf": "worked out"}                 # the page's word for a mark kind; else the kind itself
SEP = " · "
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
OLD_ENTRY_RE = re.compile(r"j-([0-9]{4})-([1-9][0-9]{0,2})\Z")
DAY_ID_RE = re.compile(r"day-([0-9]{4})\Z")
TOKEN_RE = re.compile(r"\{standing:([^}]*)\}")
WHEN_DAY_RE = re.compile(r"(%s) ([0-9]{1,2})\Z" % "|".join(MONTHS))
WHEN_MIN_RE = re.compile(r"(%s) ([0-9]{1,2}),? ([0-9]{1,2}):([0-9]{2}) ?(AM|PM)\Z" % "|".join(MONTHS))
CLOCK12 = r"([0-9]{1,2})(?::([0-9]{2}))?"
ONE_TIME_RE = re.compile(CLOCK12 + r" ?(AM|PM)\Z")
RANGE_RE = re.compile(CLOCK12 + r"(?: ?(AM|PM))? ?[–-] ?" + CLOCK12 + r" ?(AM|PM)\Z")
GOAL_RE = re.compile(r"([0-9][0-9,]*), (.+)\Z")
FROM_KINDS = ("contract", "giver", "event", "org")      # a blueprint's `from` (user.py's owned_bp), in the order tried
REJECTED_KINDS = ("giver", "org")                       # a rejected entry's `giver` (user.py's rejected), in that order


class MigrateError(Exception):
    """A run that cannot go on: nothing is written."""


# ------------------------------------------------------------------------------------ days and times
def year_of(mon, day, updated):
    """The year of a month and day the state file or the page names without one, as gameplan.done_day
    takes it: the year of `updated`, or the year before for a month and day after it."""
    up = datetime.datetime.fromisoformat(updated)
    return up.year - 1 if (mon, day) > (up.month, up.day) else up.year


def _h24(h, m, ap):
    h, m = int(h), int(m or 0)
    if not (1 <= h <= 12 and 0 <= m < 60):
        return None
    return (h % 12 + (12 if ap == "PM" else 0)) * 60 + m


def iso_when(v, updated):
    """An ISO day or minute for a schema-1 `when` ("Dec 3", "Dec 3 7:23 PM", or already ISO); None for
    any other shape (the caller reports it)."""
    if not isinstance(v, str):
        return None
    v = v.strip()
    if U.is_when(v):
        return v
    m = WHEN_DAY_RE.match(v) or WHEN_MIN_RE.match(v)
    if not m:
        return None
    mon, d = MONTHS.index(m.group(1)) + 1, int(m.group(2))
    try:
        day = datetime.date(year_of(mon, d, updated), mon, d)
    except ValueError:
        return None
    if m.re is WHEN_DAY_RE:
        return day.isoformat()
    mins = _h24(m.group(3), m.group(4), m.group(5))
    return None if mins is None else "%s %02d:%02d" % (day.isoformat(), mins // 60, mins % 60)


def clock_range(words):
    """(start, end or None) as "HH:MM" for a <time> of one clock or a clock range; None otherwise. A
    range with its AM or PM only at the end gives the start the same; a start after its end is None."""
    w = " ".join(words.split())
    m = ONE_TIME_RE.match(w)
    if m:
        t = _h24(*m.groups())
        return None if t is None else ("%02d:%02d" % divmod(t, 60), None)
    m = RANGE_RE.match(w)
    if not m:
        return None
    h1, m1, ap1, h2, m2, ap2 = m.groups()
    a, b = _h24(h1, m1, ap1 or ap2), _h24(h2, m2, ap2)
    if a is None or b is None or a > b:
        return None
    return "%02d:%02d" % divmod(a, 60), "%02d:%02d" % divmod(b, 60)


# ------------------------------------------------------------------------------------ the names
class Names:
    """The records a name may become: `ids` the ids index ({"kind:id": name}), and per kind
    {folded name: {addresses}}."""

    def __init__(self, ids, by_kind, bp_names=None, bp_records=None, org_ladders=None, ladder_ranks=None, contracts=None):
        self.ids, self.by_kind = ids, by_kind
        self.bp_names = bp_names or {}             # the catalog's names index: {name: {"records": [...]}}
        self.bp_records = bp_records or set()      # the catalog's player blueprints, by record
        self.org_ladders = org_ladders or {}       # {org addr: [the ladders its reputation context shows]}
        self.ladder_ranks = ladder_ranks or {}     # {ladder addr: [(rank name folded, its min)]}
        self.contracts = contracts or {}           # {title folded: [(addr, giver name folded, giver_link)]}
        self.names_map, self.map_used = {}, set()  # --names: {kind: {name as written: addr}}; (kind, name) used

    @classmethod
    def from_tables(cls, ref_dir, game_dir, bp_file):
        """The tables as their builders write them: the reused ones of --ref, and each game table of --game
        (guide/data/game/live/<table>.json); K8's reputation gives the organizations' ladders (`records`
        and `contexts`), K9's mission_extras the givers, events and older contracts (`records`)."""
        tables, files, _missing = C.load_tables(game_dir, ref_dir)
        if "blueprints" not in tables and bp_file and Path(bp_file).is_file():
            tables["blueprints"] = json.loads(Path(bp_file).read_text(encoding="utf-8"))
        nodes = C.make_nodes(tables, files)
        by_kind, org_ladders, ladder_ranks, contracts = {}, {}, {}, {}
        contexts = (tables.get("reputation") or {}).get("contexts") or {}
        for n in nodes.values():
            d = n.data if isinstance(n.data, dict) else {}
            if n.kind == "org":
                c = contexts.get(d.get("context")) if isinstance(d.get("context"), str) else None
                org_ladders[n.addr] = [a for a in ((c or {}).get("ladders") or []) if isinstance(a, str)]
            elif n.kind == "ladder":
                ladder_ranks[n.addr] = [(r["name"].casefold(), r.get("min")) for r in d.get("ranks") or []
                                        if isinstance(r, dict) and isinstance(r.get("name"), str)]
            elif n.kind == "contract" and isinstance(n.name, str):
                g = d.get("giver") if isinstance(d.get("giver"), str) else ""
                gl = d.get("giver_link") if isinstance(d.get("giver_link"), str) else ""
                contracts.setdefault(n.name.strip().casefold(), []).append((n.addr, g.strip().casefold(), gl))
            if n.kind == "ship" and d.get("variant"):
                continue                           # a ship by its name among the classes that are no variant
            by_kind.setdefault(n.kind, {}).setdefault(n.name.casefold(), set()).add(n.addr)
        for code, v in sorted(((files.get("locations") or {}).get("locations") or {}).items()):
            if isinstance(v, dict) and v.get("place") and v.get("name"):     # every name a place's codes give it
                addr = "place:" + I.ident(v["place"])
                if addr in nodes:
                    by_kind.setdefault("place", {}).setdefault(v["name"].casefold(), set()).add(addr)
        cat = tables.get("blueprints") or {}
        return cls(I.index(nodes.values()), by_kind, cat.get("names"), set(cat.get("blueprints") or {}),
                   org_ladders, ladder_ranks, contracts)

    def load_map(self, doc, src="--names"):
        """The name map ({kind: {name as written: "kind:id"}}, keys starting with _ are comments). Every
        address must be a record of the tables given and of its section's kind; else MigrateError naming it."""
        if not isinstance(doc, dict):
            raise MigrateError("%s: should be an object of kinds" % src)
        for kind, m in doc.items():
            if kind.startswith("_"):
                continue
            if not isinstance(m, dict):
                raise MigrateError("%s: %s should be an object of names" % (src, kind))
            for name, addr in m.items():
                if not isinstance(addr, str) or addr.split(":", 1)[0] != kind:
                    raise MigrateError("%s: %s %r -> %r: the address is no %s" % (src, kind, name, addr, kind))
                if addr not in self.ids:
                    raise MigrateError("%s: %s %r -> %s: no record has that address in the tables given" % (src, kind, name, addr))
            self.names_map[kind] = dict(m)

    def mapped(self, kind, name):
        """The address the name map gives the name as written, or None."""
        a = self.names_map.get(kind, {}).get(name.strip()) if isinstance(name, str) else None
        if a:
            self.map_used.add((kind, name.strip()))
        return a

    def resolve(self, kinds, name):
        """("ok", addr) | ("none", []) | ("many", [addrs]) | ("nokind", []): the name map first (the only
        way past the rule), then the first kind (in order) that has the name decides; within it one record
        is a match and two are none."""
        if not isinstance(name, str) or not name.strip():
            return "none", []
        for k in kinds:
            a = self.mapped(k, name)
            if a:
                return "ok", a
        if not any(self.by_kind.get(k) for k in kinds):
            return "nokind", []
        for k in kinds:
            hits = sorted(self.by_kind.get(k, {}).get(name.strip().casefold(), ()))
            if len(hits) == 1:
                return "ok", hits[0]
            if hits:
                return "many", hits
        return "none", []

    def ladder_of(self, org, rank, at):
        """The ladder of an organization's standing: of the ladders its reputation context shows, the one
        that has a rank named `rank` (case folded) starting at `at`. ("ok", addr) | ("norank", []) |
        ("manyrank", [addrs]) | ("nokind", [])."""
        if not self.ladder_ranks:
            return "nokind", []
        want = (rank.strip().casefold(), at)
        hits = sorted({a for a in self.org_ladders.get(org, []) if want in self.ladder_ranks.get(a, [])})
        if len(hits) == 1:
            return "ok", hits[0]
        return ("manyrank", hits) if hits else ("norank", [])

    def awarded_by(self, text):
        """A blueprint's `from` (FROM_KINDS): the name map first, every kind of it; then the one contract,
        giver or event of that name; else, for "<giver>, <contract title>", the one contract with that title
        whose giver is the one giver the first part names (its giver_link, or its giver's name as the giver
        record names it); else the one organization of that name (T881: some awards name a firm that has no
        giver record)."""
        for k in FROM_KINDS:                       # the map is the only way past the rule, so it comes first
            a = self.mapped(k, text)
            if a:
                return "ok", a
        how, hits = self.resolve(["contract", "giver", "event"], text)
        if how not in ("none", "nokind"):
            return how, hits
        if isinstance(text, str) and ", " in text:
            phow, phits = self.giver_and_title(text)
            if phow != "none":
                return phow, phits
        ohow, ohits = self.resolve(["org"], text)
        return (how, hits) if ohow == "nokind" else (ohow, ohits)

    def giver_and_title(self, text):
        """"<giver>, <contract title>": the one contract with that title whose giver is the one giver the
        first part names. ("ok", addr) | ("many", [addrs]) | ("none", [])."""
        giver_words, title = text.split(", ", 1)
        ghow, giver = self.resolve(["giver"], giver_words)
        if ghow != "ok":
            return "none", []
        gname = (self.ids.get(giver) or "").strip().casefold()
        hits = sorted({a for a, g, gl in self.contracts.get(title.strip().casefold(), [])
                       if gl == giver or (g and g == gname)})
        if len(hits) == 1:
            return "ok", hits[0]
        return ("many", hits) if hits else ("none", [])

    def blueprint(self, name, record=None):
        """The catalog's rule (gameplan.owned_records): the name map's bp section first, then the entry's
        record when given (it must be one of the records with that name, or the only one when none has it),
        else the one record the name has."""
        a = self.mapped("bp", name) if not record else None
        if a:
            return "ok", a
        if not self.bp_records:
            return "nokind", []
        recs = [r for r in ((self.bp_names.get(name) or {}).get("records") or []) if isinstance(r, str)]
        if record:
            if record not in self.bp_records or (recs and record not in recs):
                return "none", [record]
            rec = record
        elif len(recs) == 1:
            rec = recs[0]
        elif recs:
            return "many", ["bp:" + I.ident(r) for r in recs]
        else:
            return "none", []
        addr = "bp:" + I.ident(rec)
        return ("ok", addr) if addr in self.ids else ("none", [addr])


# ------------------------------------------------------------------------------------ R-M3's ledger
def leaves(v, path):
    """(path, value) of every value that is no object or list, and of every empty object or list."""
    if isinstance(v, dict) and v:
        for k, x in v.items():
            yield from leaves(x, f"{path}.{k}" if path else k)
    elif isinstance(v, list) and v:
        for i, x in enumerate(v):
            yield from leaves(x, f"{path}[{i}]")
    else:
        yield path, v


class Ledger:
    """Where each leaf of the state file went: carried (to a place in the new state) or reported."""

    def __init__(self):
        self.carried, self.reported = {}, {}

    def carry(self, path, value, dst):
        for p, _v in leaves(value, path):
            self.carried[p] = dst

    def report(self, path, value, reason):
        for p, v in leaves(value, path):
            self.reported[p] = (reason, v)

    def unaccounted(self, state):
        all_paths = {p for p, _v in leaves(state, "")}
        both = set(self.carried) & set(self.reported)
        return sorted(all_paths - set(self.carried) - set(self.reported)), sorted(both)


# ------------------------------------------------------------------------------------ HTML to the store's text
class El:
    __slots__ = ("tag", "attrs", "kids", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.kids, self.parent = tag, attrs, [], parent

    @property
    def classes(self):
        return (self.attrs.get("class") or "").split()

    def walk(self):
        for k in self.kids:
            if isinstance(k, El):
                yield k
                yield from k.walk()

    def flat(self):
        return "".join(k if isinstance(k, str) else k.flat() for k in self.kids)


class Dom(HTMLParser):
    """A fragment of the page as Els and strings (character references decoded)."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = self.cur = El(None, {}, None)
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        el = El(tag, {k: v or "" for k, v in attrs}, self.cur)
        self.cur.kids.append(el)
        if tag not in VOID:
            self.cur = el

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(El(tag, {k: v or "" for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.tag is not None:
            self.cur = n.parent

    def handle_data(self, d):
        self.cur.kids.append(d)


def esc(s):
    """Literal text in the store's syntax: a backslash before each { } [ ] * and backslash."""
    return re.sub(r"([{}\[\]*\\])", r"\\\1", s)


class Convert:
    """HTML of the journal (or a state note) made into store texts and blocks; what it could not keep
    is counted in `dropped` and listed in `anchors`."""

    INLINE_DROP = {"i": "italic", "em": "italic", "small": "small", "span": "span", "time": "time in a text",
                   "strong": None, "b": None, "code": "code", "u": "underline", "sup": "superscript", "sub": "subscript"}
    BLOCKS = {"br", "p", "div", "ul", "ol", "table", "img", "figure", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self, successor, img_root=None, img_out=None):
        self.successor = successor                 # anchor -> address or None
        self.img_root, self.img_out = img_root, img_out
        self.dropped, self.anchors, self.marks_off, self.imgs = {}, [], [], []
        self.where = ""

    def _drop(self, what):
        self.dropped[what] = self.dropped.get(what, 0) + 1

    # inline segments: ("t", text, bold) | ("m", kind, detail) | ("l", addr, words)
    def segs(self, node, bold=False):
        out = []
        for k in node.kids:
            if isinstance(k, str):
                out.append(("t", k, bold))
                continue
            if k.tag == "span" and "k" in k.classes:
                kinds = [c for c in k.classes if c != "k"]
                words = " ".join(k.flat().split())
                if len(kinds) != 1 or kinds[0] not in T.MARK_KINDS:
                    self._drop("a span.k of no mark kind")
                    out.append(("t", k.flat(), bold))
                    continue
                kind = kinds[0]
                word = KIND_WORD.get(kind, kind)
                if words == word:
                    out.append(("m", kind, None))
                elif words.startswith(word + SEP):
                    out.append(("m", kind, words[len(word + SEP):]))
                else:
                    self.marks_off.append((self.where, kind, words))
                    out.append(("m", kind, words))
            elif k.tag == "a":
                href = k.attrs.get("href", "")
                addr = self.successor(href[1:]) if href.startswith("#") else None
                if addr:
                    out.append(("l", addr, " ".join(k.flat().split())))
                else:
                    self.anchors.append((self.where, href))
                    out += self.segs(k, bold)
            elif k.tag in ("b", "strong"):
                out += self.segs(k, True)
            elif k.tag == "br":
                out.append(("t", " ", bold))
            else:
                self._drop(self.INLINE_DROP.get(k.tag) or "<%s>" % k.tag)
                out += self.segs(k, bold)
        return out

    @staticmethod
    def render(segs):
        """One store text from inline segments; a bold of only spaces is plain, and a bold keeps its
        outer spaces outside it."""
        merged = []
        for s in segs:
            if s[0] == "t" and merged and merged[-1][0] == "t" and merged[-1][2] == s[2]:
                merged[-1] = ("t", merged[-1][1] + s[1], s[2])
            else:
                merged.append(s)
        out = []
        for s in merged:
            if s[0] == "t":
                txt = s[1]
                if s[2] and txt.strip():
                    lead, core, trail = re.match(r"(\s*)(.*?)(\s*)\Z", txt, re.S).groups()
                    out.append(esc(lead) + "**" + esc(core) + "**" + esc(trail))
                else:
                    out.append(esc(txt))
            elif s[0] == "m":
                out.append("{%s: %s}" % (s[1], esc(s[2])) if s[2] else "{%s}" % s[1])
            else:
                out.append("[[%s|%s]]" % (s[1], esc(s[2])))
        return re.sub(r"\s+", " ", "".join(out)).strip()

    def text(self, node):
        return self.render(self.segs(node))

    def blocks(self, nodes):
        """Blocks from a run of nodes (an entry's body after its title)."""
        blocks, para = [], []

        def end():
            txt = self.render(para)
            if txt:
                blocks.append({"p": txt})
            para.clear()
        for k in nodes:
            if isinstance(k, str) or k.tag not in self.BLOCKS:
                holder = El(None, {}, None)
                holder.kids = [k]
                para.extend(self.segs(holder))
                continue
            end()
            if k.tag in ("p", "div", "figure"):
                blocks += self.blocks(k.kids)
            elif k.tag.startswith("h") and len(k.tag) == 2:
                h = self.text(k)
                if h:
                    blocks.append({"h": h})
            elif k.tag in ("ul", "ol"):
                items = [self.text(li) for li in k.kids if isinstance(li, El) and li.tag == "li"]
                items = [x for x in items if x]
                if items:
                    blocks.append({"list" if k.tag == "ul" else "steps": items})
            elif k.tag == "table":
                rows = [r for r in k.walk() if r.tag == "tr"]
                head = [self.text(c) or "?" for c in (rows[0].kids if rows else []) if isinstance(c, El) and c.tag == "th"]
                body = [[self.text(c) or "?" for c in r.kids if isinstance(c, El) and c.tag in ("td", "th")]
                        for r in rows[1 if head else 0:]]
                blocks.append({"table": {"head": head, "rows": [r for r in body if r]}})
            elif k.tag == "img":
                b = self.picture(k.attrs.get("src", ""), k.attrs.get("alt", ""))
                if b:
                    blocks.append(b)
        end()
        return blocks

    def picture(self, src, alt):
        """A picture copied into the store's img/ folder (its path's parts joined by '-'); None, reported,
        when the file is not there."""
        rel = src.strip("/")
        rel = rel[4:] if rel.startswith("img/") else rel           # the page's own img/ folder is the store's
        name = re.sub(r"[^A-Za-z0-9_.-]", "-", rel.replace("/", "-")).lstrip("-._")
        path = (Path(self.img_root) / src) if self.img_root else None
        if not src or src.startswith(("http:", "https:", "data:")) or path is None or not path.is_file() \
                or not name.lower().endswith(T.IMG_TYPES):
            self.imgs.append({"where": self.where, "src": src, "copied": False})
            return None
        if self.img_out is not None:
            self.img_out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, self.img_out / name)
        self.imgs.append({"where": self.where, "src": src, "copied": True, "file": "img/" + name})
        return {"img": "img/" + name, "alt": " ".join(alt.split()) or "?"}


# ------------------------------------------------------------------------------------ R-M1's two sides
class _Words(HTMLParser):
    """The words a reader sees in a piece of HTML: its text, a space at every block boundary."""
    BREAKS = {"br", "p", "div", "li", "ul", "ol", "table", "tr", "td", "th", "figure", "figcaption", "img",
              "h1", "h2", "h3", "h4", "h5", "h6", "thead", "tbody"}

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in self.BREAKS:
            self.out.append(" ")

    handle_startendtag = handle_starttag

    def handle_endtag(self, tag):
        if tag in self.BREAKS:
            self.out.append(" ")

    def handle_data(self, d):
        self.out.append(d)


def fold(s):
    return re.sub(r"\s+", " ", s).strip()


def old_words(li_html):
    """An old entry's words: its li's text without the entry's own <time>, and a break after its
    headline (b.hl), which the store keeps as the entry's title, a line of its own: an old headline
    that ran on into the text ("<b class=hl>Title</b>: more") reads "Title : more" on both sides. An
    empty table cell reads "?", as the store must write it (scguide/text.py)."""
    inner = re.sub(r"\A(<li\b[^>]*>)\s*<time\b[^>]*>.*?</time>", r"\1", li_html, count=1, flags=re.S)
    inner = re.sub(r'(<b class="hl">.*?</b>)', r"\1<br>", inner, count=1, flags=re.S)
    inner = re.sub(r"(<t[dh]\b[^>]*>)\s*(</t[dh]>)", r"\1?\2", inner)        # the store writes an empty cell as ?
    return fold("".join(_Words(inner).out))


def seen_words(tokens):
    """A compiled text's words as the page shows them: a mark as its kind's word and detail joined by " · "."""
    out = []
    for t in tokens:
        if isinstance(t, str):
            out.append(t)
        elif t[0] == "b":
            out.append(t[1])
        elif t[0] == "l":
            out.append(t[2] if len(t) > 2 else t[1])
        elif t[0] == "m":
            out.append(SEP.join([KIND_WORD.get(t[1], t[1])] + list(t[2:])))
    return "".join(out)


def entry_words(e):
    """A compiled entry's words: its time in words, its title, then every block's texts (a picture left out)."""
    parts = [e.get("time_note", ""), seen_words(e["title"])]
    for b in e["body"]:
        for k, v in b.items():
            if k in ("p", "h", "ask"):
                parts.append(seen_words(v))
            elif k in ("list", "steps"):
                parts += [seen_words(x) for x in v]
            elif k == "table":
                parts += [seen_words(x) for x in v["head"]] + [seen_words(x) for r in v["rows"] for x in r]
    return fold(" ".join(parts))


def rm1(old, comp):
    """[(new id, old words, new words)] for every entry whose words differ, or that the store lost."""
    new = {e["id"]: entry_words(e) for d in comp.days for e in d["entries"]}
    return [(nid, ow, new.get(nid)) for nid, ow in old.items() if new.get(nid) != ow]


# ------------------------------------------------------------------------------------ the journal
def read_page(page):
    text = Path(page).read_text(encoding="utf-8")
    return text, Dom(text).root


def section(root, sid):
    return next((e for e in root.walk() if e.tag == "section" and e.attrs.get("id") == sid), None)


def time_note_fault(words):
    """None when the <time> words go into the entry's time_note as they are; else why not."""
    try:
        T.check_plain(words)
    except T.TextError as e:
        return "not plain text (%s)" % e.msg
    if len(words) > U.MAX_TIME_NOTE_CHARS:
        return "longer than a time_note's %d characters" % U.MAX_TIME_NOTE_CHARS
    return None


def entry_kind(title, time_words, span):
    """The entry kind rule (the lead's answer to T875's question 2): "decision" for a title that starts
    "Decision:", else "plan" for <time> words holding "planning", else "session" for a clock range, else
    "note"."""
    if re.match(r"\s*Decision:", title):
        return "decision"
    if "planning" in time_words.lower():
        return "plan"
    return "session" if span and span[1] else "note"


def migrate_journal(root, page_text, moves, img_root, img_out, rep):
    """{day: [entries]}, {new id: old words}; fills the report's journal part."""
    sec = section(root, "journal")
    if sec is None:
        raise MigrateError("the page has no section#journal")
    days = [d for d in sec.walk() if d.tag == "details" and "day" in d.classes]
    years = {}
    for d in days:
        m = DAY_ID_RE.match(d.attrs.get("id", ""))
        t = next((x for x in d.walk() if x.tag == "time" and x.attrs.get("datetime")), None)
        iso = t.attrs["datetime"] if t else ""
        if not m or not U.is_day(iso) or iso[5:7] + iso[8:10] != m.group(1):
            raise MigrateError("a journal day %r has no <time datetime> of its own day" % d.attrs.get("id"))
        years[m.group(1)] = iso
    idmap = {}
    for d in days:
        for li in d.walk():
            m = OLD_ENTRY_RE.match(li.attrs.get("id", "")) if li.tag == "li" else None
            if m:
                iso = years.get(m.group(1))
                if iso is None or li.parent is None or "log" not in li.parent.classes:
                    raise MigrateError("entry %s sits outside its day's list" % li.attrs["id"])
                idmap[li.attrs["id"]] = "j-%s-%s" % (iso.replace("-", ""), m.group(2))

    def successor(anchor):
        if anchor in idmap:
            return "entry:" + idmap[anchor]
        return moves.get(anchor) or moves.get("#" + anchor)
    conv = Convert(successor, img_root, img_out)
    # the li's own HTML for R-M1's old side, found by its id in the page text
    tree = G.Tree(page_text)
    jsec = tree.by_id().get("journal")
    li_html = {n.get("id"): page_text[n.start:n.end] for n in jsec.find_all(lambda n: n.tag == "li" and n.get("id"))} if jsec else {}
    out, old, times, runon = {}, {}, [], []
    for d in days:
        day = years[DAY_ID_RE.match(d.attrs["id"]).group(1)]
        for li in [x for x in d.walk() if x.tag == "li" and x.attrs.get("id") in idmap]:
            nid = idmap[li.attrs["id"]]
            conv.where = nid
            kids = [k for k in li.kids if not (isinstance(k, str) and not k.strip())]
            tm = kids[0] if kids and isinstance(kids[0], El) and kids[0].tag == "time" else None
            div = next((k for k in kids if isinstance(k, El) and k.tag == "div"), None)
            body_nodes = div.kids if div else [k for k in kids if k is not tm]
            hl = next((k for k in body_nodes if isinstance(k, El) and k.tag == "b" and "hl" in k.classes), None)
            if hl is None:
                raise MigrateError("entry %s has no headline (b.hl)" % li.attrs["id"])
            rest = body_nodes[body_nodes.index(hl) + 1:]
            first = next((k for k in rest if not (isinstance(k, str) and not k.strip())), None)
            if first is not None and not (isinstance(first, El) and first.tag == "br"):
                runon.append(nid)
            while rest and (isinstance(rest[0], str) and not rest[0].strip() or isinstance(rest[0], El) and rest[0].tag == "br"):
                rest = rest[1:]
            title = conv.text(hl)
            time_words = " ".join(tm.flat().split()) if tm else ""
            span = clock_range(time_words) if time_words else None
            e = {"id": nid, "kind": entry_kind(title, time_words, span)}
            if span:
                e["start"] = span[0]
                if span[1]:
                    e["end"] = span[1]
            elif time_words:
                why = time_note_fault(time_words)
                if why is None:
                    e["time_note"] = time_words
                times.append({"entry": nid, "old": li.attrs["id"], "words": time_words,
                              "carried": why is None, **({"why": why} if why else {})})
            e["title"] = title
            e["body"] = conv.blocks(rest)
            out.setdefault(day, []).append(e)
            old[nid] = fold(e.get("time_note", "") + " " + old_words(li_html.get(li.attrs["id"], "")))
    rep["journal"] = {"days": len(out), "entries": sum(len(v) for v in out.values()), "id_map": idmap,
                      "times_in_words": times, "headline_runs_on": runon, "anchors_without_successor": [{"entry": w, "href": h} for w, h in conv.anchors],
                      "forms_dropped": conv.dropped, "marks_with_other_words": [{"entry": w, "kind": k, "words": x}
                                                                              for w, k, x in conv.marks_off],
                      "pictures": conv.imgs}
    return out, old


def gallery(root, img_root, img_out, rep):
    sec = section(root, "gallery")
    pics = []
    conv = Convert(lambda a: None, img_root, img_out)
    for fig in (sec.walk() if sec else []):
        if fig.tag != "figure":
            continue
        img = next((x for x in fig.walk() if x.tag == "img"), None)
        cap = next((x for x in fig.walk() if x.tag == "figcaption"), None)
        if img is None:
            continue
        conv.where = "gallery"
        b = conv.picture(img.attrs.get("src", ""), img.attrs.get("alt", ""))
        pics.append({"src": img.attrs.get("src", ""), "file": b["img"] if b else None,
                     "alt": " ".join(img.attrs.get("alt", "").split()), "caption": " ".join(cap.flat().split()) if cap else ""})
    rep["gallery"] = pics


# ------------------------------------------------------------------------------------ the state file
class StateMover:
    def __init__(self, s, names, ledger, rep, conv):
        self.s, self.names, self.L, self.rep, self.conv = s, names, ledger, rep, conv
        self.updated = s.get("updated") if isinstance(s.get("updated"), str) else "2000-01-01T00:00:00+00:00"
        self.values = {x.get("id"): x.get("value") for x in s.get("standing") or [] if isinstance(x, dict) and x.get("id")}
        rep.setdefault("unresolved", [])
        rep.setdefault("standing_tokens", [])

    # one value -------------------------------------------------------------------------------------
    def link(self, path, kinds, name, dst):
        how, hits = self.names.resolve(kinds, name)
        return self._linked(path, kinds, name, dst, how, hits)

    def _linked(self, path, kinds, name, dst, how, hits):
        if how == "ok":
            self.L.carry(path, name, dst)
            return hits
        self.unresolved(path, kinds, name, how, hits)
        return None

    def unresolved(self, path, kinds, name, how, hits):
        self.rep["unresolved"].append({"path": path, "kinds": list(kinds), "name": name,
                                       "why": {"none": "no record has the name", "many": "more than one record has the name",
                                               "nokind": "no table on this PC holds a %s" % " or ".join(kinds),
                                               "noorg": "no single organization has the name, and the name map gives no ladder",
                                               "nogoal": "no `target` and `goal_at` to choose the organization's ladder by",
                                               "norank": "none of the organization's ladders has the target's rank at goal_at",
                                               "manyrank": "more than one of the organization's ladders has the target's rank at goal_at",
                                               }[how],
                                       "matches": hits})

    def fill(self, path, v):
        """A text with each {standing:ID} replaced by the standing's value; None when an ID is unknown."""
        if not isinstance(v, str) or "{standing:" not in v:
            return v
        ok = True

        def sub(m):
            nonlocal ok
            if m.group(1) not in self.values:
                ok = False
                return m.group(0)
            self.rep["standing_tokens"].append({"path": path, "id": m.group(1), "value": self.values[m.group(1)]})
            return str(self.values[m.group(1)])
        out = TOKEN_RE.sub(sub, v)
        return out if ok else None

    def plain(self, path, v, dst):
        """A plain text carried as typed (after its tokens are filled); None, and reported, when it is not
        plain text the store takes."""
        x = self.fill(path, v)
        try:
            T.check_plain(x)
        except T.TextError as e:
            self.L.report(path, v, "not plain text the store takes (%s)" % e.msg)
            return None
        self.L.carry(path, v, dst)
        return x

    def note(self, path, v, dst):
        """A note: the HTML made a store text of one paragraph of at most 300 characters, else reported."""
        self.conv.where = path
        blocks = self.conv.blocks(Dom(v).root.kids) if isinstance(v, str) else []
        txt = blocks[0]["p"] if len(blocks) == 1 and "p" in blocks[0] else None
        why = None
        if txt is None:
            why = "not one paragraph of text"
        elif len(txt) > U.MAX_NOTE_CHARS:
            why = "longer than a note's %d characters: check the journal has it" % U.MAX_NOTE_CHARS
        else:
            try:
                T.compile_text(txt)
            except T.TextError as e:
                why = "not a text the store takes (%s)" % e.msg
        if why:
            self.L.report(path, v, why)
            return None
        self.L.carry(path, v, dst)
        return txt

    def known(self, path, k, dst):
        if not isinstance(k, dict) or k.get("kind") not in U.KNOWN_KINDS:
            return None
        out = {"kind": k["kind"]}
        self.L.carry(path + ".kind", k["kind"], dst + ".kind")
        for key, v in k.items():
            p = "%s.%s" % (path, key)
            if key == "what":
                if isinstance(v, str) and v.strip() and len(v.split()) <= U.MAX_WHAT_WORDS and self._plain_ok(v):
                    out["what"] = v
                    self.L.carry(p, v, dst + ".what")
                else:
                    self.L.report(p, v, "a source of more than %d words, or not plain: the store's `what` is a word or two"
                                  % U.MAX_WHAT_WORDS)
            elif key == "when":
                iso = iso_when(v, self.updated)
                if iso:
                    out["when"] = iso
                    self.L.carry(p, v, dst + ".when")
                else:
                    self.L.report(p, v, "a `when` that is no day or day and clock")
            elif key != "kind":
                self.L.report(p, v, "a key schema 1's `known` does not have")
        return out

    @staticmethod
    def _plain_ok(v):
        try:
            T.check_plain(v)
            return True
        except T.TextError:
            return False

    def drop(self, path, v, why):
        self.L.report(path, v, why)

    # one entry of a list: (new dict or None); an entry left out has every leaf reported -----------
    def fact(self, path, x, dst, fields, required):
        """Run `fields` ({key: fn(p, v, d) -> value or None}) over an entry; an unknown key is reported.
        When a required field comes back None (or a known is missing), the entry is left out and every
        leaf of it reported: the carried ones move to the report."""
        out, fails = {}, []
        mark = (dict(self.L.carried), dict(self.L.reported))
        for key, v in x.items():
            p = "%s.%s" % (path, key)
            fn = fields.get(key)
            if fn is None:
                self.L.report(p, v, "a field schema 2 does not keep")
                continue
            if fn == self.keep:                                     # a value carried as it is (null included)
                self.L.carry(p, v, "%s.%s" % (dst, key))
                out[key] = v
                continue
            r = fn(p, v, "%s.%s" % (dst, key))
            if r is None:
                fails.append(key)
            elif r is not DROP:
                out[key if not isinstance(r, Rename) else r.key] = r.value if isinstance(r, Rename) else r
        missing = [k for k in required if k not in out]
        if missing:
            self.L.carried, self.L.reported = mark
            self.L.report(path, x, "left out of the store: its %s did not carry (see the unresolved names)" % ", ".join(missing))
            return None
        return out

    # the state ------------------------------------------------------------------------------------
    def run(self):
        s, L = self.s, self.L
        out = {"schema": U.SCHEMA}
        for key, v in s.items():
            if key == "_about":
                L.report(key, v, "the schema-1 file's own comment")
            elif key == "schema":
                L.carry(key, v, "schema")
            elif key == "updated":
                if U.is_time(v):
                    out["updated"] = v
                    L.carry(key, v, "updated")
                else:
                    raise MigrateError("state.updated is no time with its offset: %r" % (v,))
            elif key == "build":
                b = self.plain(key, v, "build")
                if b is None:
                    raise MigrateError("state.build is no plain text")
                out["build"] = b
            elif key == "patch":
                L.report(key, v, "schema 2 keeps the build only (the patch line comes from it)")
            elif key == "home":
                addr = None
                if isinstance(v, dict):
                    pid = v.get("place")
                    cand = "place:" + I.ident(pid) if isinstance(pid, str) else None
                    if cand and cand in self.names.ids:
                        addr = cand
                    else:
                        addr = self.link("home.name", ["place"], v.get("name"), "home")
                if addr:
                    out["home"] = addr
                    L.carry(key, v, "home")
                else:
                    L.report(key, v, "the home place resolved to no single record")
            elif key == "pinned_ids":
                L.report(key, v, "the routes replace the anchors (plan 4.5)")
            elif key in ("ranks", "recipes"):
                L.report(key, v, {"ranks": "the ladders come from the reputation table (plan 4.5)",
                                  "recipes": "a plan names blueprints; needs come from the catalog (plan 4.5)"}[key])
            elif key in LISTS:
                out[key] = []
                for i, x in enumerate(v or []):
                    p = "%s[%d]" % (key, i)
                    n = getattr(self, LISTS[key])(p, x, "%s[%d]" % (key, len(out[key]))) if isinstance(x, dict) else None
                    if n is None and isinstance(x, dict):
                        continue
                    if n is None:
                        L.report(p, x, "should be an object")
                        continue
                    out[key].append(n)
                if not v:
                    L.carry(key, v, key)
            elif key == "plan":
                out["plan"] = self.plan(v)
            else:
                L.report(key, v, "a key schema 2 does not have")
        for k in ("ships", "lots", "orders", "objectives"):
            out.setdefault(k, [])
        out.setdefault("plan", {})
        return out

    # lists --------------------------------------------------------------------------------------------
    def lot(self, path, x, dst):
        return self.fact(path, x, dst, {
            "ore": lambda p, v, d: self.link(p, ["ore", "resource"], v, d),
            "q": self.keep, "scu": self.keep, "at": lambda p, v, d: self.link(p, ["place"], v, d),
            "known": self.known, "note": self.note_or_drop}, ("ore", "q", "scu", "at", "known"))

    def order(self, path, x, dst):
        def lots(p, v, d):
            res = []
            for i, ol in enumerate(v or []):
                n = self.fact("%s[%d]" % (p, i), ol, "%s[%d]" % (d, len(res)), {
                    "ore": lambda pp, vv, dd: self.link(pp, ["ore", "resource"], vv, dd), "q": self.keep, "scu": self.keep},
                    ("ore", "q", "scu"))
                if n is None:
                    return None
                res.append(n)
            if not v:
                self.L.carry(p, v, d)
            return res
        return self.fact(path, x, dst, {
            "id": self.keep, "station": lambda p, v, d: self.link(p, ["place"], v, d), "state": self.keep,
            "ready_at": self.keep, "label": self.plain, "known": self.known, "note": self.note_or_drop, "lots": lots},
            ("id", "station", "state", "ready_at", "label", "known", "lots"))

    def ship(self, path, x, dst):
        return self.fact(path, x, dst, {
            "ship": lambda p, v, d: self.link(p, ["ship"], v, d), "at": lambda p, v, d: self.link(p, ["place"], v, d),
            "as_of": lambda p, v, d: self.dropped(p, v, "history: check the journal has it (a ship's as_of has grown into prose; its `known` is kept)"),
            "known": self.known}, ("ship", "at", "known"))

    def standing(self, path, x, dst):
        def value(p, v, d):
            t = str(v).replace(",", "").strip() if isinstance(v, (str, int)) and not isinstance(v, bool) else ""
            if re.fullmatch(r"-?[0-9]+", t):
                self.L.carry(p, v, d)
                return int(t)
            self.L.report(p, v, "a standing value that is no whole number")
            return None

        def target(p, v, d):
            m = GOAL_RE.match(v) if isinstance(v, str) else None
            if m and str(x.get("goal_at", "")).replace(",", "") == m.group(1).replace(",", "") and self._plain_ok(m.group(2)):
                self.L.carry(p, v, d[:-len("target")] + "goal_rank")
                return Rename("goal_rank", m.group(2))
            self.L.report(p, v, "a target that is not \"<goal_at>, <rank>\"")
            return DROP

        def goal_at(p, v, d):
            if "goal_rank" in str(self.L.carried.get(p[:-len("goal_at")] + "target", "")):
                self.L.carry(p, v, d[:-len("goal_at")] + "goal_rank")
            else:
                self.L.report(p, v, "the goal's figure: the ladder's rank gives it")
            return DROP
        found = {}

        def who(p, v, d):
            """`who` names the organization (one org of that name, or the map's); the ladder is the map's,
            else the one of the organization's ladders with the target's rank at goal_at."""
            ohow, org = self.names.resolve(["org"], v)
            if ohow != "ok":
                self.unresolved(p, ["org"], v, ohow, org)
                org = None
            lad = self.names.mapped("ladder", v)
            if lad:
                lhow, lad = "ok", lad
            elif org is None:
                lhow, lad = "noorg", []
            else:
                m = GOAL_RE.match(x.get("target")) if isinstance(x.get("target"), str) else None
                at = str(x.get("goal_at", "")).replace(",", "").strip()
                lhow, lad = (self.names.ladder_of(org, m.group(2), int(at)) if m and re.fullmatch(r"[0-9]+", at)
                             else ("nogoal", []))
            if lhow != "ok":
                self.unresolved(p, ["ladder"], v, lhow, lad)
                return None
            self.L.carry(p, v, d[:-3] + "ladder")
            if org:
                found["org"] = org
            return Rename("ladder", lad)
        out = self.fact(path, {k: x[k] for k in sorted(x, key=lambda k: k == "goal_at")}, dst, {
            "who": who,
            "id": lambda p, v, d: self.dropped(p, v, "the ladder link replaces it"),
            "value": value, "target": target, "goal_at": goal_at,
            "goal": lambda p, v, d: self.dropped(p, v, "the goal in words: the plan documents take it (J3)"),
            "known": self.known, "note": self.note_or_drop}, ("ladder", "value", "known"))
        if out is not None and found.get("org"):
            out = dict([("ladder", out.pop("ladder")), ("org", found["org"])] + list(out.items()))
        return out

    def owned_bp(self, path, x, dst):
        def name(p, v, d):
            how, hits = self.names.blueprint(v, x.get("record"))
            addr = self._linked(p, ["bp"], v, d[:-4] + "bp", how, hits)
            if addr and "record" in x:
                self.L.carry(path + ".record", x["record"], d[:-4] + "bp")
            return Rename("bp", addr) if addr else None

        def received(p, v, d):
            if U.is_time(v) or U.is_when(v):
                self.L.carry(p, v, d)
                return v
            iso = iso_when(v, self.updated)
            if iso:
                self.L.carry(p, v, d)
                return iso
            self.L.report(p, v, "a `received` that is no time")
            return DROP
        out = self.fact(path, x, dst, {
            "name": name, "record": lambda p, v, d: DROP,           # carried by `name`, or reported with the entry
            "received": received, "received_note": lambda p, v, d: self.dropped(p, v, "which part of `received` was worked out: schema 2 has no field for it"),
            "from": lambda p, v, d: self.opt_link(p, list(FROM_KINDS), v, d, self.names.awarded_by(v)),
            "what": lambda p, v, d: self.dropped(p, v, "the catalog gives the item's type"),
            "known": self.known, "note": self.note_or_drop}, ("bp", "known"))
        return out

    def rejected(self, path, x, dst):
        return self.fact(path, x, dst, {
            "giver": lambda p, v, d: self.link(p, list(REJECTED_KINDS), v, d), "what": lambda p, v, d: self.plain(p, v, d) or DROP_REPORTED,
            "known": self.known, "note": self.note_or_drop}, ("giver", "known"))

    def objective(self, path, x, dst):
        def n(p, v, d):
            t = str(v).strip()
            if re.fullmatch(r"[0-9]{1,3}", t) and 1 <= int(t) <= 999:
                self.L.carry(p, v, d)
                return int(t)
            self.L.report(p, v, "an objective's number from 1 to 999")
            return None

        def status(p, v, d):
            if v in U.OBJ_STATUSES:
                self.L.carry(p, v, d)
                return v
            self.L.report(p, v, "a status schema 2 does not know")
            return None

        def done(p, v, d):
            m = WHEN_DAY_RE.match(v.strip()) if isinstance(v, str) else None
            iso = iso_when(v, self.updated) if m or U.is_day(v) else None
            if iso:
                self.L.carry(p, v, d)
                return iso
            self.L.report(p, v, "a `done` that names no day")
            return DROP

        def slots(p, v, d):
            res = []
            for i, sl in enumerate(v or []):
                o = self.fact("%s[%d]" % (p, i), sl, "%s[%d]" % (d, len(res)), {
                    "k": self.plain, "v": self.plain, "have": self.keep, "first": self.keep}, ("k", "v"))
                if o is not None:
                    res.append(o)
            if not v:
                self.L.carry(p, v, d)
            return res

        def materials(p, v, d):
            res = []
            for i, m in enumerate(v or []):
                o = self.fact("%s[%d]" % (p, i), m, "%s[%d]" % (d, len(res)), {
                    "ore": lambda pp, vv, dd: self.link(pp, ["ore", "resource"], vv, dd),
                    "sets": lambda pp, vv, dd: self.dropped(pp, vv, "what the material is for: the plan document says it (J3)"),
                    "need_scu": self.keep, "min_quality": self.keep, "floor_open": self.keep}, ("ore", "need_scu"))
                if o is not None:
                    res.append(o)
            if not v:
                self.L.carry(p, v, d)
            return res
        prose = "prose schema 2's objective does not keep: the plan document takes it (J3)"
        return self.fact(path, x, dst, {
            "id": self.keep_id, "n": n, "status": status, "chip": self.plain, "title": self.plain,
            "plan": lambda p, v, d: self.dropped(p, v, "a plan anchor: no plan document exists yet (J3 writes them)"),
            "aim": lambda p, v, d: self.dropped(p, v, prose), "steps_title": lambda p, v, d: self.dropped(p, v, prose),
            "steps": lambda p, v, d: self.dropped(p, v, prose), "next": lambda p, v, d: self.dropped(p, v, prose),
            "done_line": lambda p, v, d: self.dropped(p, v, prose),
            "next_step": lambda p, v, d: self.plain(p, v, d) or DROP_REPORTED, "slots_label": lambda p, v, d: self.plain(p, v, d) or DROP_REPORTED,
            "slots": slots, "materials": materials, "done": done}, ("id", "n", "status", "chip", "title"))

    def plan(self, v):
        L, out = self.L, {}
        if not isinstance(v, dict):
            L.report("plan", v, "should be an object")
            return out
        for key, x in v.items():
            p = "plan." + key
            if key in ("preflight", "notes"):
                out[key] = [y for y in (self.plain("%s[%d]" % (p, i), t, "%s[%d]" % (p, i)) for i, t in enumerate(x or []))
                            if y is not None]
                if not x:
                    L.carry(p, x, p)
            elif key == "refine_method":
                a = self.opt_link(p, ["method"], x, p)
                if a is not DROP:
                    out[key] = a
            elif key in ("runs", "sell"):
                out[key] = []
                for i, r in enumerate(x or []):
                    filled = self._open(r, "%s[%d]" % (p, i))
                    if filled is None:
                        L.report("%s[%d]" % (p, i), r, "a text in it is not plain text the store takes")
                        continue
                    L.carry("%s[%d]" % (p, i), r, "%s[%d]" % (p, len(out[key])))
                    out[key].append(filled)
                if not x:
                    L.carry(p, x, p)
            elif key == "current_run":
                out[key] = x
                L.carry(p, x, p)
            else:
                L.report(p, x, "a key schema 2's plan does not have")
        if out.get("current_run") and out["current_run"] not in {r.get("id") for r in out.get("runs") or []}:
            L.carried.pop("plan.current_run", None)
            L.report("plan.current_run", out.pop("current_run"), "its run was left out")
        return out

    def _open(self, v, path):
        """A run or sell entry with its tokens filled; None when a text in it is not plain."""
        if isinstance(v, str):
            x = self.fill(path, v)
            if x is None or not (T.link_parts(x) or self._plain_ok(x)):
                return None
            return x
        if isinstance(v, list):
            out = [self._open(x, path) for x in v]
            return None if any(o is None and x is not None for o, x in zip(out, v)) else out
        if isinstance(v, dict):
            out = {k: self._open(x, path) for k, x in v.items()}
            return None if any(out[k] is None and v[k] is not None for k in v) else out
        return v

    # small handlers -----------------------------------------------------------------------------------
    def keep(self, p, v, d):
        self.L.carry(p, v, d)
        return v

    def keep_id(self, p, v, d):
        if isinstance(v, str) and U.ID_RE.match(v):
            return self.keep(p, v, d)
        self.L.report(p, v, "not a valid id")
        return None

    def opt_link(self, p, kinds, v, d, res=None):
        """An optional field's link: the address, or DROP with the name reported (the entry stays). `res`, a
        (how, hits) worked out by another rule than resolve()'s."""
        a = self._linked(p, kinds, v, d, *res) if res else self.link(p, kinds, v, d)
        if a:
            return a
        self.L.report(p, v, "a name that resolved to no single record: left out (see the unresolved names)")
        return DROP

    def dropped(self, p, v, why):
        self.L.report(p, v, why)
        return DROP

    def note_or_drop(self, p, v, d):
        r = self.note(p, v, d)
        return DROP if r is None else r


class Rename:
    __slots__ = ("key", "value")

    def __init__(self, key, value):
        self.key, self.value = key, value


DROP = object()             # a field left out (already reported); the entry stays
DROP_REPORTED = DROP
LISTS = {"lots": "lot", "orders": "order", "ships": "ship", "standing": "standing", "blueprints": "owned_bp",
         "rejected": "rejected", "objectives": "objective"}


# ------------------------------------------------------------------------------------ writing and proving
def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def migrate(state_path, page_path, out_dir, names, moves=None, img_root=None, out=print):
    """Write the store and the report into `out_dir` (which must be empty or not exist). Returns
    (exit code, report)."""
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        raise MigrateError("%s already holds files: the migration writes only into an empty folder" % out_dir)
    s = json.loads(Path(state_path).read_text(encoding="utf-8"))
    if not isinstance(s, dict) or s.get("schema") != 1:
        raise MigrateError("%s is no schema-1 state file" % state_path)
    page_text, root = read_page(page_path)
    img_root = Path(img_root) if img_root else Path(page_path).parent
    user_dir = out_dir / "user"
    rep, ledger = {}, Ledger()
    days, old = migrate_journal(root, page_text, moves or {}, img_root, user_dir / "img", rep)
    gallery(root, img_root, user_dir / "img", rep)
    conv = Convert(lambda a: None)
    new_state = StateMover(s, names, ledger, rep, conv).run()
    rep["state_forms_dropped"] = conv.dropped
    missing, both = ledger.unaccounted(s)
    if missing or both:
        raise MigrateError("R-M3: %d value(s) of the state file neither carried nor reported (%s), %d both (%s)"
                           % (len(missing), ", ".join(missing[:5]), len(both), ", ".join(both[:5])))
    write_json(user_dir / "state.json", new_state)
    for day, entries in sorted(days.items()):
        write_json(user_dir / "journal" / day[:4] / ("%s.json" % day), {"day": day, "entries": entries})
    faults, comp = U.check_store(U.read_store(user_dir), names.ids)
    rep["store_faults"] = [str(f) for f in faults]
    rep["reported"] = [{"path": p, "why": w, "value": v} for p, (w, v) in sorted(ledger.reported.items())]
    rep["names_map"] = {"used": [{"kind": k, "name": n, "addr": names.names_map[k][n]} for k, n in sorted(names.map_used)],
                        "unused": [{"kind": k, "name": n, "addr": a} for k, m in sorted(names.names_map.items())
                                   for n, a in sorted(m.items()) if (k, n) not in names.map_used]}
    rep["counts"] = {"state_values": len(ledger.carried) + len(ledger.reported), "carried": len(ledger.carried),
                     "reported": len(ledger.reported), "unresolved_names": len(rep["unresolved"]),
                     "journal_days": rep["journal"]["days"], "journal_entries": rep["journal"]["entries"],
                     "store_faults": len(faults)}
    rep["rm1_differs"] = []
    if not faults:
        comp.days = [dict(d, entries=[dict(e, title=T.fill_names(e["title"], names.ids.get),
                                           body=T.fill_names(e["body"], names.ids.get)) for e in d["entries"]])
                     for d in comp.days]
        rep["rm1_differs"] = [{"entry": i, "old": o, "new": n} for i, o, n in rm1(old, comp)]
    write_json(out_dir / "migrate-report.json", rep)
    c = rep["counts"]
    out("migrate: %d journal entries on %d days; %d state values: %d carried, %d reported; %d names unresolved"
        % (c["journal_entries"], c["journal_days"], c["state_values"], c["carried"], c["reported"], c["unresolved_names"]))
    for f in faults:
        out("STORE  %s" % f)
    for d in rep["rm1_differs"]:
        out("R-M1   %s differs" % d["entry"])
    return (1 if faults or rep["rm1_differs"] else 0), rep


def parse_args(argv):
    ap = argparse.ArgumentParser(description="SC Guide: move the schema-1 state file and the page's journal into a schema-2 store")
    ap.add_argument("--state", default=str(ROOT / "gameplan" / "data" / "state.json"))
    ap.add_argument("--page", default=str(ROOT / "gameplan" / "index.html"))
    ap.add_argument("--out", required=True, help="an empty folder: the store goes to <out>/user, the report beside it")
    ap.add_argument("--ref", default=str(C.REF_DIR), help="the reused tables (default dashboard/reference)")
    ap.add_argument("--game", default=str(ROOT / "guide" / "data" / "game" / "live"), help="the game tables, when built")
    ap.add_argument("--blueprints", default=str(ROOT / "gameplan" / "data" / "ref" / "blueprints.json"),
                    help="the blueprint catalog, used when --game holds no blueprints table")
    ap.add_argument("--moves", help="a JSON map of old page anchors to new addresses (kind:id)")
    ap.add_argument("--names", help='a JSON map {kind: {name as written: "kind:id"}}, used before the exactly-one-match '
                                    "rule; every address must be a record of the tables given")
    ap.add_argument("--img-root", help="the folder the page's picture paths are relative to (default the page's)")
    return ap.parse_args(argv)


def main(argv=None, out=print):
    a = parse_args(argv)
    try:
        names = Names.from_tables(a.ref, a.game, a.blueprints)
        if a.names:
            names.load_map(json.loads(Path(a.names).read_text(encoding="utf-8")), "--names %s" % Path(a.names).name)
        moves = json.loads(Path(a.moves).read_text(encoding="utf-8")) if a.moves else {}
        code, _rep = migrate(a.state, a.page, a.out, names, moves, a.img_root, out)
        return code
    except (MigrateError, C.BuildError, I.IdError, OSError, ValueError) as e:
        out("migrate: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
