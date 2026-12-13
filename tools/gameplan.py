"""The game plan page's tool: `build`, `check` and `shots` for one static HTML page.

The page (by default `gameplan/index.html`, which git ignores) is prose written by hand, with a few
blocks this tool writes:

    <!-- gp:begin NAME [ARG] -->
    ...written by the tool; never edit between the two markers...
    <!-- gp:end NAME [ARG] -->

The blocks come from one state file (`gameplan/data/state.json`: objectives, lots held, refinery
orders, where the ships are) and from the dashboard's reference tables (`dashboard/reference/`,
`dashboard/web/rig/rig.json`). The same state file writes the dashboard's plan
(`dashboard/data/plan.json`), so the page and the dashboard show the same figures. The dashboard keeps at
most 12 objectives, so plan.json gets every one not done, then the newest done ones (by the day each was
done); the page keeps them all.

    python tools/gameplan.py build   rewrite every block, write plan.json, keep copies in history/, check
    python tools/gameplan.py check   change nothing; exit 1 when anything is wrong
    python tools/gameplan.py shots   headless screenshots of every section, light and dark
    python tools/gameplan.py cards   write the ore catalog's shells: the index, a group per way of mining, every
                                     ore card the page lacks (then run build to fill them)
    python tools/gameplan.py refresh after a game patch: tools/gameplan_catalog.py build, then build, then check, then
                                     each game table's build against the game's build_manifest.id (the dashboard's
                                     tables have their own routine, dashboard/reference/build_reference.py)

Every path can be given (`--page`, `--state`, `--plan-out`, `--history`, `--ref`, `--rig`,
`--dashboard`, `--prices`, `--blueprints`); `python tools/gameplan.py -h` lists them. The price snapshot and the
blueprint table are optional: without one, the blocks that read it say so in one line and the check warns. `tools/CLAUDE.md` describes the blocks, the
state file's shape and the conventions the page keeps (journal entries, marks, calls and checks).

A build makes everything in memory and checks it first: when anything would fail, it writes nothing.

Standard library only. Python 3.8 or later in its syntax (only 3.12 has run it); Windows, macOS and Linux.
"""
import argparse
import datetime
import hashlib
import html
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from decimal import Decimal, ROUND_HALF_UP
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

KINDS = {"game": "game", "seen": "seen", "ref": "ref", "you": "you", "inf": "worked out"}
SRC_KIND = {"game": "game", "ref": "ref", "seen": "seen", "user": "you"}   # the reference tables' `src` words
STATUSES = ("planned", "in_progress", "done", "blocked")
CHIP_CLASS = {"in_progress": "go", "blocked": "warn", "planned": "", "done": "ok"}
ORDER_STATES = ("running", "ready")
UNREAD = "not read"
MAX_TEXT = 300           # dashboard/scdash/plan.py: MAX_TEXT and MAX_LABEL
MAX_LABEL = 80
MAX_OBJECTIVES = 12      # dashboard/scdash/plan.py: MAX_LIST, the most objectives its normalize() keeps
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

BEGIN_RE = re.compile(r"<!-- gp:begin ([a-z][a-z0-9-]*)(?: ([A-Za-z0-9_.-]+))? -->")
END_RE = re.compile(r"<!-- gp:end ([a-z][a-z0-9-]*)(?: ([A-Za-z0-9_.-]+))? -->")
ANY_MARKER_RE = re.compile(r"<!--\s*gp:")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,40}\Z")              # used with match(): \Z, so no newline slips through
AMOUNT_RE = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,4})?\Z")         # an amount as read: "0.80", "4.25", at most 999999.9999
# a standing: a whole number of zero or more, as text, with or without commas between the thousands ("120", "1,200")
STANDING_RE = re.compile(r"(?:0|[1-9][0-9]{0,8}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2})\Z")
ENTRY_ID_RE = re.compile(r"j-([0-9]{4})-([1-9][0-9]{0,2})\Z")       # [0-9]: \d takes any script's digits
DAY_ID_RE = re.compile(r"day-([0-9]{4})\Z")
TOKEN_RE = re.compile(r"\{standing:([^}]*)\}")             # {standing:ID} in a text: the standing's value
YEARS = (2000, 2999)                                       # a time outside these years is a typing slip
MAX_N = 999                                                # an objective's number
MAX_STATE_BYTES = 1024 * 1024
MAX_PAGE_BYTES = 32 * 1024 * 1024
MAX_WHAT_WORDS = 2                                         # DESIGN §5: the source in at most two words


# ====================================================================== small helpers
def esc(s):
    return html.escape(str(s), quote=True)


def fold(s):
    return re.sub(r"\s+", " ", s).strip()


def strip_tags(s):
    return fold(html.unescape(re.sub(r"<[^>]+>", " ", s)))


def mark(kind, what="", when=""):
    """One of the five marks: `<span class="k seen">seen · log · Nov 28</span>`."""
    text = " · ".join(x for x in (KINDS[kind], what, when) if x)
    return f'<span class="k {kind}">{esc(text)}</span>'


def mark_titled(kind, title, what="", when=""):
    """A mark whose `title` gives its reason (a spot's note): `<span class="k inf" title="...">worked out · by name</span>`."""
    m = mark(kind, what, when)
    return m.replace(f'<span class="k {kind}">', f'<span class="k {kind}" title="{esc(title)}">', 1) if title else m


def known_mark(known):
    return mark(known["kind"], known.get("what", ""), known.get("when", ""))


def dec(text):
    """An amount typed as text ("0.80") as a Decimal, or None when it was not read."""
    return None if text in (None, UNREAD) else Decimal(text)


def two(d):
    """A sum, shown to two decimals."""
    return str(Decimal(d).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def clock(t):
    return f"{t.hour % 12 or 12}:{t:%M} {'AM' if t.hour < 12 else 'PM'}"


def md(t):
    return f"{t:%b} {t.day}"


def _second_sunday_march(year):
    d = datetime.date(year, 3, 8)                 # the second Sunday falls on the 8th to the 14th
    return d + datetime.timedelta(days=(6 - d.weekday()) % 7)


def _first_sunday_november(year):
    d = datetime.date(year, 11, 1)
    return d + datetime.timedelta(days=(6 - d.weekday()) % 7)


def pacific(t):
    """An aware time as US Pacific wall-clock time (naive). The tool's own rule, the US one in force since 2007: daylight
    time (UTC−7) from the second Sunday of March at 2:00 AM standard time (10:00 UTC) to the first Sunday of November at
    2:00 AM daylight time (9:00 UTC), standard time (UTC−8) the rest of the year. Written out here because Python's zoneinfo
    has no time zone data on Windows without the tzdata package, and the tool is standard library only; it gives the same
    page on every PC. A time before 2007 gets the same rule, which the US did not use then."""
    u = t.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    start = datetime.datetime.combine(_second_sunday_march(u.year), datetime.time(10))
    end = datetime.datetime.combine(_first_sunday_november(u.year), datetime.time(9))
    return u - datetime.timedelta(hours=7 if start <= u < end else 8)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def cut_words(text, n, cuts=None, where=""):
    """`text` cut at a word to at most `n` characters, ending in an ellipsis when cut. A cut is
    recorded in `cuts` (a list), so the build can say what it shortened."""
    if len(text) <= n:
        return text
    if cuts is not None:
        cuts.append(f"{where}: {len(text)} characters, cut to at most {n} at a word")
    t = text[: n - 1]
    sp = t.rfind(" ")
    if sp > n // 2:
        t = t[:sp]
    return t.rstrip(" ,;:.") + "…"


# ====================================================================== a small HTML tree with offsets
class Node:
    __slots__ = ("tag", "attrs", "start", "inner", "inner_end", "end", "children", "parent")

    def __init__(self, tag, attrs, start, inner, parent):
        self.tag, self.attrs, self.start, self.inner, self.parent = tag, attrs, start, inner, parent
        self.inner_end = self.end = inner
        self.children = []

    def get(self, name, default=None):
        return self.attrs.get(name, default)

    @property
    def classes(self):
        return (self.attrs.get("class") or "").split()

    def walk(self):
        """Every node below this one, in page order (a loop, not a recursion: the catalog makes the page 2.6 MB deep in
        nodes, and nested generators were most of the check's time, C3)."""
        stack = self.children[::-1]
        while stack:
            n = stack.pop()
            yield n
            if n.children:
                stack.extend(n.children[::-1])

    def find_all(self, pred):
        return [n for n in self.walk() if pred(n)]

    def first(self, pred):
        return next((n for n in self.walk() if pred(n)), None)

    def ancestors(self):
        p = self.parent
        while p is not None and p.tag is not None:
            yield p
            p = p.parent


class Tree(HTMLParser):
    """Parse a page into Nodes that know where they sit in the text; `errors` lists tags that do not balance."""

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.text = text
        self.lines = [0]
        for m in re.finditer("\n", text):
            self.lines.append(m.end())
        self.root = Node(None, {}, 0, 0, None)
        self.root.inner_end = self.root.end = len(text)
        self._by_id = None
        self.cur = self.root
        self.errors = []
        self.feed(text)
        self.close()
        while self.cur is not self.root:
            self.errors.append(f"<{self.cur.tag}> at line {self.line_of(self.cur.start)} is never closed")
            self.cur = self.cur.parent

    def off(self):
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def line_of(self, off):
        lo, hi = 0, len(self.lines) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.lines[mid] <= off:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    def handle_starttag(self, tag, attrs):
        start = self.off()
        raw = self.get_starttag_text() or ""
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, start, start + len(raw), self.cur)
        self.cur.children.append(node)
        if tag in VOID:
            return
        self.cur = node

    def handle_startendtag(self, tag, attrs):
        start = self.off()
        raw = self.get_starttag_text() or ""
        node = Node(tag, {k: (v if v is not None else "") for k, v in attrs}, start, start + len(raw), self.cur)
        self.cur.children.append(node)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        pos = self.off()
        end = self.text.find(">", pos) + 1
        if self.cur is not self.root and self.cur.tag == tag:
            self.cur.inner_end, self.cur.end = pos, end
            self.cur = self.cur.parent
            return
        open_tags = [n.tag for n in [self.cur, *self.cur.ancestors()] if n.tag]
        where = f"line {self.line_of(pos)}"
        if tag in open_tags:
            while self.cur.tag != tag:                      # report each element closed by this end tag
                self.errors.append(f"<{self.cur.tag}> at line {self.line_of(self.cur.start)} is closed by </{tag}> at {where}")
                self.cur.inner_end = self.cur.end = pos
                self.cur = self.cur.parent
            self.cur.inner_end, self.cur.end = pos, end
            self.cur = self.cur.parent
        else:
            self.errors.append(f"</{tag}> at {where} closes nothing")

    def inner_html(self, node):
        return self.text[node.inner:node.inner_end]

    def text_of(self, node):
        return strip_tags(self.inner_html(node))

    def by_id(self):
        """{id: the first node with it}, made once: the tree never changes after the parse (callers only read it)."""
        if self._by_id is None:
            out = {}
            for n in self.root.walk():
                if "id" in n.attrs:
                    out.setdefault(n.attrs["id"], n)
            self._by_id = out
        return self._by_id


# ====================================================================== the state file
def _err(errs, where, msg):
    errs.append(f"{where}: {msg}")


INLINE_TAGS = {"b", "i", "em", "strong", "a", "span", "br", "small", "time"}


class _Inline(HTMLParser):
    """The rules for an `html` field of the state file: a few inline tags, each closed in order, no comment or
    declaration, links only into the page, marks of the five kinds. Whatever passes here can still break the
    page in its place (a link to an id that is not there), so the build also checks the page it made."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bad = []
        self.open = []

    def feed_all(self, text):
        for bit in ("<!--", "-->", "<!", "<?", "]]>"):
            if bit in text:
                self.bad.append(f"{bit!r}: no comment, declaration or processing instruction in a text")
                break
        self.feed(text)
        self.close()
        for tag in reversed(self.open):
            self.bad.append(f"<{tag}> is never closed")
        return self.bad

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in INLINE_TAGS:
            self.bad.append(f"<{tag}> is not allowed")
        for k, v in a.items():
            if k not in ("class", "href", "title", "datetime"):
                self.bad.append(f"attribute {k} is not allowed")
        if tag == "a" and not (a.get("href") or "").startswith("#"):
            self.bad.append("a link must point into the page (#id)")
        if tag == "span" and "k" in (a.get("class") or "").split():
            kinds = [c for c in a["class"].split() if c != "k"]
            if len(kinds) != 1 or kinds[0] not in KINDS:
                self.bad.append(f"a mark of an unknown kind ({a['class']!r})")
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag not in VOID:
            self.bad.append(f"<{tag}/> must be written <{tag}></{tag}>")
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.open and self.open[-1] == tag:
            self.open.pop()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.open and self.open[-1] == tag:
            self.open.pop()
        elif tag in self.open:
            self.bad.append(f"</{tag}> closes <{self.open[-1]}> first")
            while self.open[-1] != tag:
                self.open.pop()
            self.open.pop()
        else:
            self.bad.append(f"</{tag}> closes nothing")
    # No handler for comments, declarations or processing instructions: feed_all refuses "<!" and "<?" before
    # the parser sees them (a comment left open, "Text <!-- oops", is no comment to the parser at all).


def _check_type(v, typ, where, errs):
    if typ == "skip":
        return
    if isinstance(typ, list):
        if not isinstance(v, list):
            return _err(errs, where, "should be a list")
        for i, x in enumerate(v):
            _check_type(x, typ[0], f"{where}[{i}]", errs)
        return
    if isinstance(typ, tuple) and typ[0] == "map":
        if not isinstance(v, dict):
            return _err(errs, where, "should be an object")
        for k, x in v.items():
            if not k.startswith("_"):
                if not ID_RE.match(k):
                    _err(errs, f"{where}.{k}", "not a valid id")
                _check_type(x, typ[1], f"{where}.{k}", errs)
        return
    if typ in SHAPES:
        return _check_shape(v, typ, where, errs)
    is_num = isinstance(v, (int, float)) and not isinstance(v, bool)
    if typ in ("text", "html", "amount", "amount_or_unread", "standing_value", "time", "id", "anchor", "kind", "status",
               "order_state", "what"):
        if is_num:
            hint = f' (write "{v}")' if typ.startswith("amount") or typ == "standing_value" else ""
            return _err(errs, where, f"a number where text belongs{hint}")
        if not isinstance(v, str) or not v.strip():
            return _err(errs, where, "should be a text")
    if typ == "html":
        for b in _Inline().feed_all(v):
            _err(errs, where, b)
    elif typ == "amount":
        if not AMOUNT_RE.match(v):
            _err(errs, where, f"an amount is typed as read: up to 6 digits, then a point and up to 4 (\"0.80\"), not {v[:20]!r}")
    elif typ == "amount_or_unread":
        if v != UNREAD and not AMOUNT_RE.match(v):
            _err(errs, where, f"an amount as read (up to 6 digits, a point and up to 4: \"0.80\") or \"{UNREAD}\", not {v[:20]!r}")
    elif typ == "standing_value":
        if not STANDING_RE.match(v):
            _err(errs, where, "a standing is a whole number of zero or more, typed as text with or without commas between "
                              f"the thousands (\"120\", \"1,200\"; at most 9 digits), not {v[:20]!r}")
    elif typ == "time":
        try:
            t = datetime.datetime.fromisoformat(v)
        except ValueError:
            return _err(errs, where, f"not a time: {v[:40]!r}")
        if t.utcoffset() is None:
            _err(errs, where, "a time needs its offset (2026-11-29T05:23:00-08:00)")
        elif not YEARS[0] <= t.year <= YEARS[1]:
            _err(errs, where, f"a time in the year {t.year}: the tool takes the years {YEARS[0]} to {YEARS[1]}")
    elif typ == "what":
        if len(v.split()) > MAX_WHAT_WORDS:
            _err(errs, where, f"the source in a mark is at most {MAX_WHAT_WORDS} words (DESIGN §5), not {v[:40]!r}; "
                              "put the rest in the note")
    elif typ == "id":
        if not ID_RE.match(v):
            _err(errs, where, f"not a valid id: {v!r}")
    elif typ == "anchor":
        if not (v.startswith("#") and ID_RE.match(v[1:])):
            _err(errs, where, f"should be a link into the page (#id), not {v!r}")
    elif typ == "kind":
        if v not in KINDS:
            _err(errs, where, f"a mark of an unknown kind: {v!r} (one of {', '.join(KINDS)})")
    elif typ == "status":
        if v not in STATUSES:
            _err(errs, where, f"not a status: {v!r} (one of {', '.join(STATUSES)})")
    elif typ == "order_state":
        if v not in ORDER_STATES:
            _err(errs, where, f"not an order state: {v!r}")
    elif typ == "int":
        if not isinstance(v, int) or isinstance(v, bool):
            _err(errs, where, "should be a whole number")
    elif typ == "n":
        if not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= MAX_N:
            _err(errs, where, f"an objective's number is a whole number from 1 to {MAX_N}")
    elif typ in ("quality", "quality_or_null"):
        if v is None and typ == "quality_or_null":
            return
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 1000:
            _err(errs, where, "a quality is a whole number from 0 to 1000" + (" or null when not read" if typ == "quality_or_null" else ""))
    elif typ == "bool":
        if not isinstance(v, bool):
            _err(errs, where, "should be true or false")
    elif typ == "any_list":
        if not isinstance(v, list):
            _err(errs, where, "should be a list")
    elif typ not in ("text",):
        raise AssertionError(typ)


def _check_shape(obj, shape, where, errs):
    if shape == "target" and isinstance(obj, str):          # a run's target may be just the ore's name
        if not obj.strip():
            _err(errs, where, "should be a text")
        return
    if not isinstance(obj, dict):
        return _err(errs, where, "should be an object")
    spec = SHAPES[shape]
    open_ = spec.get("_open", False)
    for k, v in obj.items():
        if isinstance(k, str) and k.startswith("_"):
            continue
        if k not in spec:
            if not open_:
                _err(errs, f"{where}.{k}", "unknown key")
            continue
        _check_type(v, spec[k][0], f"{where}.{k}", errs)
    for k, rule in spec.items():
        if k == "_open":
            continue
        if rule[1] and k not in obj:
            _err(errs, f"{where}.{k}", "missing")


SHAPES = {
    "state": {"schema": ("int", True), "updated": ("time", True), "patch": ("text", True), "build": ("text", True),
              "home": ("home", False), "pinned_ids": (["id"], True), "objectives": (["objective"], True),
              "lots": (["lot"], True), "orders": (["order"], True), "ships": (["ship"], True),
              "standing": (["standing"], False), "ranks": (("map", ["rank"]), False), "recipes": (("map", "recipe"), False),
              "blueprints": (["owned_bp"], False), "rejected": (["rejected"], False), "plan": ("plan", True)},
    "home": {"name": ("text", True), "place": ("id", True)},
    "known": {"kind": ("kind", True), "what": ("what", False), "when": ("text", False)},
    "objective": {"id": ("id", True), "n": ("n", True), "status": ("status", True), "chip": ("text", True),
                  "title": ("text", True), "plan": ("anchor", False), "aim": ("html", False),
                  "slots_label": ("text", False), "slots": (["slot"], False), "steps_title": ("text", False),
                  "steps": (["step"], False), "next": ("html", False), "next_step": ("text", False),
                  "materials": (["material"], False), "done": ("text", False), "done_line": ("html", False)},
    "slot": {"k": ("text", True), "v": ("text", True), "have": ("bool", False), "first": ("bool", False)},
    "step": {"what": ("text", True), "detail": ("html", False)},
    "material": {"ore": ("text", True), "sets": ("text", False), "need_scu": ("amount", True),
                 "min_quality": ("quality", False), "floor_open": ("bool", False)},
    "lot": {"ore": ("text", True), "q": ("quality_or_null", True), "scu": ("amount_or_unread", True),
            "at": ("text", True), "known": ("known", True), "note": ("html", False)},
    "order": {"id": ("id", True), "station": ("text", True), "state": ("order_state", True),
              "ready_at": ("time", True), "label": ("text", True), "known": ("known", True),
              "note": ("text", False), "lots": (["order_lot"], True)},
    "order_lot": {"ore": ("text", True), "q": ("quality_or_null", True), "scu": ("amount_or_unread", True)},
    "ship": {"ship": ("text", True), "at": ("text", True), "as_of": ("text", True), "known": ("known", True)},
    "standing": {"id": ("id", False), "who": ("text", True), "value": ("standing_value", True), "target": ("text", False),
                 "known": ("known", True), "note": ("text", False), "goal_at": ("int", False), "goal": ("text", False)},
    "rank": {"name": ("text", True), "at": ("int", True)},
    # A blueprint you own (C3): its display name as the log's "Received Blueprint" line gives it; `record` only when two records
    # share the name (the check names them); `what` the hand-typed "What it is" (else the game's item type is shown).
    # `received` is UTC as the log stamps it (the page prints it in Pacific time); `received_note` says which part of it was
    # worked out rather than read (Citadel's year), and prints as a worked-out mark beside it.
    "owned_bp": {"name": ("text", True), "record": ("text", False), "received": ("time", False), "received_note": ("text", False),
                 "from": ("text", False), "what": ("text", False), "known": ("known", True), "note": ("html", False)},
    # A recipe's needs are typed (`materials` with `need_scu`, or an objective's materials), or read from the blueprint table
    # (C4): `blueprints` names the records, one entry per item to craft (a record named three times is three crafts). Beside
    # `blueprints`, `materials` or the objective give only quality floors (`min_quality`), never a typed need; `note` prints
    # under the recipe's table.
    "recipe": {"title": ("text", True), "objective": ("id", False), "materials": (["recipe_material"], False),
               "blueprints": (["text"], False), "note": ("html", False)},
    "recipe_material": {"ore": ("text", True), "need_scu": ("amount", False), "min_quality": ("quality", False)},
    # A giver you turned down (C4): its contracts carry a "Rejected by you" chip and stay listed. `giver` as the blueprint
    # table spells it; `known` is your word, with the day.
    "rejected": {"giver": ("text", True), "what": ("text", False), "known": ("known", True), "note": ("text", False)},
    "plan": {"preflight": (["text"], False), "notes": (["text"], False), "refine_method": ("text", False),
             "current_run": ("id", False), "runs": (["run"], False), "sell": (["sell"], False)},
    # A run and a sell entry go to plan.json as they are, and the dashboard's plan.normalize() is their judge
    # (`check` fails when it would leave anything out). These are the keys the page itself reads.
    "run": {"id": ("id", True), "status": ("status", False), "targets": (["target"], False), "_open": True},
    "target": {"ore": ("text", True), "min_quality": ("quality", False), "skip_below": ("quality", False)},
    "sell": {"_open": True},
}


def validate_state(state):
    """The shape problems of a state file, as readable lines ([] when it fits)."""
    errs = []
    _check_shape(state, "state", "state", errs)
    if errs:
        return errs
    if state["schema"] != 1:
        errs.append("state.schema: this tool knows schema 1")
    ids = [o["id"] for o in state["objectives"]]
    for i in sorted({x for x in ids if ids.count(x) > 1}):
        errs.append(f"state.objectives: id {i!r} is used twice")
    ns = [o["n"] for o in state["objectives"]]
    for n in sorted({x for x in ns if ns.count(x) > 1}):
        errs.append(f"state.objectives: number {n} is used twice")
    going = [o["id"] for o in state["objectives"] if o["status"] == "in_progress"]
    if len(going) > 1:
        errs.append(f"state.objectives: {', '.join(going)} are all in progress; Now's next steps show one, so one is")
    objs = {o["id"]: o for o in state["objectives"]}
    for rid, r in (state.get("recipes") or {}).items():
        if r.get("objective") and r["objective"] not in ids:
            errs.append(f"state.recipes.{rid}.objective: no objective {r['objective']!r}")
        elif r.get("objective") and not objs[r["objective"]].get("materials"):
            errs.append(f"state.recipes.{rid}.objective: objective {r['objective']!r} lists no materials")
        if not r.get("objective") and not r.get("materials") and not r.get("blueprints"):
            errs.append(f"state.recipes.{rid}: needs an objective, materials or blueprints")
        if "blueprints" in r:
            # a need is read from the table, never typed beside it (DESIGN-CATALOG Q5); the floors come from one place
            if not r["blueprints"]:
                errs.append(f"state.recipes.{rid}.blueprints: names no blueprint (give the records, or leave the key out)")
            for i, m in enumerate(r.get("materials") or []):
                if "need_scu" in m:
                    errs.append(f"state.recipes.{rid}.materials[{i}].need_scu: a recipe that names blueprints reads its needs "
                                "from the blueprint table; drop the typed need (keep min_quality for a floor)")
            if r.get("objective") and r.get("materials"):
                errs.append(f"state.recipes.{rid}: names blueprints, an objective and materials; its quality floors come from "
                            "the objective's materials or from its own, not both")
    oids = [o["id"] for o in state["orders"]]
    for i in sorted({x for x in oids if oids.count(x) > 1}):
        errs.append(f"state.orders: id {i!r} is used twice")
    sids = [s["id"] for s in state.get("standing") or [] if "id" in s]
    for i in sorted({x for x in sids if sids.count(x) > 1}):
        errs.append(f"state.standing: id {i!r} is used twice")
    # Each contractor has its own ladder, state.ranks.<its standing's id>: two of them may share the same figures in
    # the game today, and one that does not would otherwise be drawn on the other's ladder.
    ladders = {k: v for k, v in (state.get("ranks") or {}).items() if not k.startswith("_")}
    for k in sorted(set(ladders) - set(sids)):
        errs.append(f"state.ranks.{k}: names no standing (the ids: {', '.join(sids) or 'none'})")
    for sid, lad in ladders.items():
        ats = [r["at"] for r in lad]
        if not ats:
            errs.append(f"state.ranks.{sid}: a ladder needs at least one rank")
        elif ats != sorted(set(ats)):
            errs.append(f"state.ranks.{sid}: the ranks go up, each from a higher standing than the one before, not {ats}")
    for i, s in enumerate(state.get("standing") or []):
        if "id" not in s:
            if "goal_at" in s:
                errs.append(f"state.standing[{i}].goal_at: a goal needs the standing's id, which names its ladder in state.ranks")
            continue
        if s["id"] not in ladders:
            errs.append(f"state.standing[{i}]: the standing {s['id']!r} has no ladder; give it one, state.ranks.{s['id']}")
        elif "goal_at" in s and s["goal_at"] not in [r["at"] for r in ladders[s["id"]]]:
            errs.append(f"state.standing[{i}].goal_at: {s['goal_at']} is no rank in state.ranks.{s['id']}")
    keys = [(b["name"], b.get("record")) for b in state.get("blueprints") or []]
    for k in sorted({k for k in keys if keys.count(k) > 1}, key=str):
        errs.append(f"state.blueprints: {k[0]!r}" + (f" ({k[1]})" if k[1] else "") + " is listed twice")
    # A mark read from the log carries the log line's day, which is the day `received` falls on in Pacific time (review T126
    # F4): a mark from another source (your word on a later day) may carry its own day.
    for i, b in enumerate(state.get("blueprints") or []):
        k = b["known"]
        if b.get("received") and k.get("what") == "log" and k.get("when"):
            day = md(pacific(datetime.datetime.fromisoformat(b["received"])))
            if k["when"] != day:
                errs.append(f"state.blueprints[{i}].known.when: {k['when']!r}, but the log line was received on {day} in Pacific time "
                            f"({b['received']}); the mark carries that day")
    givers = [r["giver"].strip().casefold() for r in state.get("rejected") or []]
    for i, r in enumerate(state.get("rejected") or []):
        if givers.count(givers[i]) > 1 and givers.index(givers[i]) < i:
            errs.append(f"state.rejected[{i}]: the giver {r['giver']!r} is listed twice")
        if r["known"]["kind"] != "you":
            errs.append(f"state.rejected[{i}].known.kind: a rejection is your word, so its mark is you, not {r['known']['kind']!r}")
    run_ids = [r["id"] for r in state["plan"].get("runs") or []]
    for i in sorted({x for x in run_ids if run_ids.count(x) > 1}):
        errs.append(f"state.plan.runs: id {i!r} is used twice")
    cur = state["plan"].get("current_run")
    if cur and cur not in run_ids:
        errs.append(f"state.plan.current_run: no run {cur!r}")
    for where, text in _strings(state, "state"):
        for m in TOKEN_RE.finditer(text):
            if m.group(1) not in sids:
                errs.append(f"{where}: {m.group(0)} names no standing (the ids: {', '.join(sids) or 'none'})")
    return errs


def _strings(x, where):
    """(where, text) for every text inside `x`, keys included in `where`."""
    if isinstance(x, str):
        yield where, x
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _strings(v, f"{where}[{i}]")
    elif isinstance(x, dict):
        for k, v in x.items():
            if not str(k).startswith("_"):
                yield from _strings(v, f"{where}.{k}")


def fill_tokens(state):
    """The state with each {standing:ID} in the objectives and the plan replaced by that standing's value: the
    figure is typed once, in `standing`, and every place that shows it reads it from there."""
    values = {s["id"]: s["value"] for s in state.get("standing") or [] if "id" in s}

    def fill(x):
        if isinstance(x, str):
            return TOKEN_RE.sub(lambda m: values[m.group(1)], x)
        if isinstance(x, list):
            return [fill(v) for v in x]
        if isinstance(x, dict):
            return {k: fill(v) for k, v in x.items()}
        return x
    out = dict(state)
    out["objectives"] = fill(state["objectives"])
    out["plan"] = fill(state["plan"])
    return out


def load_state(path):
    """(the state with its tokens filled, the shape problems). The state is None when it cannot be read."""
    try:
        raw = Path(path).read_bytes()
        if len(raw) > MAX_STATE_BYTES:
            return None, [f"{path}: {len(raw):,} bytes; the tool reads a state file of at most {MAX_STATE_BYTES:,}"]
        state = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as e:
        return None, [f"{path}: cannot read it ({e})"]
    errs = validate_state(state)
    return (state if errs else fill_tokens(state)), errs


# ====================================================================== the build context
class Paths:
    def __init__(self, page=None, state=None, plan_out=None, history=None, ref=None, rig=None, dashboard=None,
                 prices=None, blueprints=None):
        self.page = Path(page or ROOT / "gameplan" / "index.html")
        self.state = Path(state or ROOT / "gameplan" / "data" / "state.json")
        self.plan_out = Path(plan_out or ROOT / "dashboard" / "data" / "plan.json")
        self.history = Path(history or ROOT / "gameplan" / "history")
        self.ref = Path(ref or ROOT / "dashboard" / "reference")
        self.rig = Path(rig or ROOT / "dashboard" / "web" / "rig" / "rig.json")
        self.dashboard = Path(dashboard or ROOT / "dashboard")
        # Two optional tables: a missing file means "not on this PC", and the blocks that read it say so in one line.
        self.prices = Path(prices or ROOT / "dashboard" / "data" / "reference" / "prices.json")      # UEX snapshot, git-ignored
        self.blueprints = Path(blueprints or ROOT / "gameplan" / "data" / "ref" / "blueprints.json")  # gameplan_catalog.py

    def optional(self, name):
        return {"prices": self.prices, "blueprints": self.blueprints}[name]


class BlockError(Exception):
    pass


OPTIONAL_KEY = {"prices": "commodities", "blueprints": "resources"}     # the map each optional table must hold


def load_optional(paths, name):
    """An optional table, or None when its file does not exist. A file that is there but cannot be read, or holds
    the wrong shape, is a BlockError: only a missing file gives the "not on this PC" line."""
    path = paths.optional(name)
    if not path.exists():
        return None
    try:
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if _OPTIONAL_CACHE.get(name, (None,))[0] == digest:      # a build and its checks read the 7 MB table three times
            data = _OPTIONAL_CACHE[name][1]
        else:
            data = json.loads(raw.decode("utf-8"))
            _OPTIONAL_CACHE[name] = (digest, data)
    except (OSError, ValueError) as e:
        raise BlockError(f"cannot read {path} ({e})")
    if not isinstance(data, dict) or not isinstance(data.get(OPTIONAL_KEY[name]), dict):
        raise BlockError(f"{path} holds no {OPTIONAL_KEY[name]!r} map")
    return data


_OPTIONAL_CACHE = {}      # table name -> (sha256 of its bytes, the table as parsed); never changed by a block


class Ctx:
    def __init__(self, state, paths, page, tree=None):
        self.state, self.paths = state, paths
        self._page = page
        self._tree = tree if tree is not None and tree.text == page else None
        self._refs = {}

    @property
    def page(self):
        return self._page

    @page.setter
    def page(self, text):
        self._page = text            # the tree stays as parsed: see refresh_tree()

    @property
    def tree(self):
        """The page as parsed when the build started (or at the last refresh_tree()). The blocks read only what is
        written by hand, which no block changes, so one parse serves them all; the jump list, which also lists the
        headings the other blocks write, refreshes it first."""
        if self._tree is None:
            self._tree = Tree(self._page)
        return self._tree

    def refresh_tree(self):
        self._tree = None

    def ref(self, name):
        if name not in self._refs:
            path = self.paths.rig if name == "rig" else self.paths.ref / f"{name}.json"
            try:
                self._refs[name] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise BlockError(f"cannot read {path} ({e})")
        return self._refs[name]

    def optional(self, name):
        """An optional table (`prices`, `blueprints`): None when its file does not exist; a file that exists and
        cannot be read is a BlockError, never the "missing" state."""
        key = "opt:" + name
        if key not in self._refs:
            self._refs[key] = load_optional(self.paths, name)
        return self._refs[key]

    def ore(self, arg):
        ores = self.ref("ores")["ores"]
        want = slug(arg)
        for name, o in ores.items():
            if slug(name) == want:
                return name, o
        raise BlockError(f"no ore {arg!r} in {self.paths.ref / 'ores.json'}")

    def lots(self, ore):
        return [l for l in self.state["lots"] if l["ore"] == ore]

    def objective(self, oid):
        return next(o for o in self.state["objectives"] if o["id"] == oid)

    def year_of(self, mmdd):
        """The year of a journal day given as MMDD: the year of `updated`, or the one before for a day after it."""
        up = datetime.datetime.fromisoformat(self.state["updated"])
        m, d = int(mmdd[:2]), int(mmdd[2:])
        return up.year - 1 if (m, d) > (up.month, up.day) else up.year

    def day(self, mmdd):
        """The date of a journal day given as MMDD, or a BlockError naming it."""
        try:
            return datetime.date(self.year_of(mmdd), int(mmdd[:2]), int(mmdd[2:]))
        except ValueError:
            raise BlockError(f"{mmdd} is not a day of {self.year_of(mmdd)} (a journal day is MMDD)")

    def local(self, text):
        """A time from the state file, in the offset of `updated` (the page's own time): a ready time typed in
        UTC prints as the same wall time the dashboard shows."""
        zone = datetime.datetime.fromisoformat(self.state["updated"]).tzinfo
        return datetime.datetime.fromisoformat(text).astimezone(zone)

    @property
    def spans(self):
        if getattr(self, "_spans", None) is None or self._spans[0] is not self.tree:
            self._spans = (self.tree, block_spans(self.tree.text))
        return self._spans[1]

    def by_hand(self, node):
        """True when `node` is written by hand: not inside a gp block. Blocks read only these, so what they write
        never depends on what another block wrote, and a second build changes nothing."""
        return not any(a <= node.start < b for a, b in self.spans)

    def own_heading(self, box):
        """The hand-written heading that opens `box` (a heading inside it, wrapped only in a header, a .bh or a
        .row), or None."""
        for h in box.walk():
            if h.tag not in ("h2", "h3", "h4", "h5") or not self.by_hand(h):
                continue
            p, ok = h.parent, True
            while p is not box:
                if not (p.tag in ("header", "summary", "a", "span", "b") or set(p.classes) & {"bh", "row", "sec-head"}):
                    ok = False
                    break
                p = p.parent
            if ok:
                return h
        return None

    def label_for(self, node):
        """"Section › box › inner box" for a node, from the hand-written headings of the boxes around it, for the
        links Now gives back to it. A node right in its section takes the hand heading before it."""
        t = self.tree
        chain = [a for a in node.ancestors()]
        sec = next((a for a in chain if a.tag == "section"), None)
        if sec is None:
            return ""
        h2 = self.own_heading(sec)
        sec_name = heading_text(t, h2) if h2 is not None else sec.get("id", "")
        heads = []
        for box in reversed(chain[:chain.index(sec)]):           # outermost first
            h = self.own_heading(box)
            if h is not None and h.start < node.start:
                name = heading_text(t, h)
                if name and name != sec_name and name not in heads:
                    heads.append(name)
        if not heads:
            before = [h for h in sec.find_all(lambda n: n.tag in ("h3", "h4")) if h.start < node.start and self.by_hand(h)]
            if before and heading_text(t, before[-1]) != sec_name:
                heads.append(heading_text(t, before[-1]))
        if len(heads) > 2:
            heads = [heads[0], heads[-1]]
        return " › ".join([sec_name] + heads)


def heading_text(tree, node):
    raw = tree.inner_html(node)
    raw = re.sub(r'<a class="anc".*?</a>|<span class="(?:k|chip|asof)\b[^"]*"[^>]*>.*?</span>', "", raw, flags=re.S)
    return strip_tags(raw)


# ====================================================================== the blocks: Now
def b_stamp(ctx, arg):
    st = ctx.state
    t = datetime.datetime.fromisoformat(st["updated"])
    return (f'<div class="stamp">\n  <span class="eyebrow">{esc(st["patch"])} · build {esc(st["build"])}</span>\n'
            f'  <span class="eyebrow">Updated {md(t)}, {t.year} · {clock(t)}</span>\n</div>')


def _slots(slots, label):
    if not slots:
        return ""
    cells = "".join(
        f'\n    <div class="slot{" have" if s.get("have") else ""}{" first" if s.get("first") else ""}">'
        f'<span class="kk">{esc(s["k"])}</span><span class="v">{esc(s["v"])}</span></div>' for s in slots)
    return f'\n  <div class="slots" aria-label="{esc(label or "Progress")}">{cells}\n  </div>'


def counted(lot, floor):
    """How a lot counts for a material with this quality floor: "unread" (no amount), "counted", "unknown" (a floor
    is set and the lot's quality was not read) or "below". With no floor every lot that was read counts. The
    meters, the recipe tables and plan.json all count with this one rule."""
    if dec(lot["scu"]) is None:
        return "unread"
    if not floor:
        return "counted"
    if lot["q"] is None:
        return "unknown"
    return "counted" if lot["q"] >= floor else "below"


def amount_of(lots):
    """The amount of these lots: one lot as it was typed ("10.0"), several summed to two decimals."""
    vals = [l["scu"] for l in lots]
    return vals[0] if len(vals) == 1 else two(sum((Decimal(v) for v in vals), Decimal(0)))


def _material_figures(ctx, m):
    floor = m.get("min_quality", 0)
    lots = ctx.lots(m["ore"])
    have, below, unknown, unread, at, used = Decimal(0), Decimal(0), Decimal(0), 0, {}, []
    for l in lots:
        how = counted(l, floor)
        if how == "unread":
            unread += 1
        elif how == "counted":
            have += dec(l["scu"])
            at.setdefault(l["at"], []).append(l)
            used.append(l)
        elif how == "unknown":
            unknown += dec(l["scu"])
        else:
            below += dec(l["scu"])
    due, due_at, due_lots = Decimal(0), [], []
    for o in ctx.state["orders"]:
        for l in o["lots"]:
            if l["ore"] == m["ore"] and counted(l, floor) == "counted":
                due += dec(l["scu"])
                due_lots.append(l)
                if o["station"] not in due_at:
                    due_at.append(o["station"])
    return {"need": Decimal(m["need_scu"]), "floor": floor, "have": have, "below": below, "unknown": unknown,
            "unread": unread, "at": at, "due": due, "due_at": due_at, "lots": lots, "used": used, "due_lots": due_lots}


def _meters(ctx, obj):
    rows, marks = [], []
    for m in obj["materials"]:
        f = _material_figures(ctx, m)
        need, have, due = f["need"], f["have"], f["due"]
        is_open = bool(m.get("floor_open"))             # the floor is still your call: neither short nor covered
        covered = have >= need and not is_open
        w_have = 100.0 if need == 0 else min(100.0, float(100 * have / need))
        w_due = 0.0 if need == 0 else min(100.0 - w_have, float(100 * due / need))
        short = max(Decimal(0), need - have - due)
        held_txt = amount_of(f["used"]) if f["used"] else two(0)
        if is_open:
            qs = [f"q{q}" for q in sorted({l["q"] for l in f["used"] if l["q"] is not None})]
            if any(l["q"] is None for l in f["used"]):
                qs.append("quality not read")
            bits = [f"{held_txt} held" + (" · " + ", ".join(qs) if qs else "") if f["used"] else "none held"]
        else:
            bits = [", ".join(f"{amount_of(ls)} at {a}" for a, ls in f["at"].items()) or "none held"]
            if f["floor"]:
                bits[0] += f", q{f['floor']} or better"
        if due:
            bits.append(f"{amount_of(f['due_lots'])} due at {', '.join(f['due_at'])}")
        if f["below"]:
            bits.append(f"{two(f['below'])} more below q{f['floor']}, not counted")
        if f["unknown"]:
            bits.append(f"{two(f['unknown'])} more of a quality not read, not counted")
        if f["unread"]:
            bits.append(f"{f['unread']} lot{'s' if f['unread'] > 1 else ''} not read")
        if not is_open:
            bits.append("covered" if covered else (f"{two(short)} short" if short else "covered once the order is home"))
        label = f"{m['ore']}: {held_txt} SCU held" + (f" and {amount_of(f['due_lots'])} due" if due else "") + f" of {m['need_scu']} needed"
        segs = f'<span class="seg" style="width:{w_have:.1f}%"></span>' + (
            f'<span class="seg due" style="width:{w_due:.1f}%"></span>' if due else "")
        fig = amount_of(f["used"] + f["due_lots"]) if f["used"] or f["due_lots"] else two(0)
        rows.append(
            f'    <div class="meter{" ok" if covered else ""}" role="listitem">\n'
            f'      <div class="m-name">{esc(m["ore"])}' + (f'<span class="m-for">{esc(m["sets"])}</span>' if m.get("sets") else "") + '</div>\n'
            f'      <div class="m-bar" role="img" aria-label="{esc(label)}" title="{esc(label)}">{segs}</div>\n'
            f'      <div class="m-fig"><b>{fig}</b> of {esc(m["need_scu"])} SCU</div>\n'
            f'      <div class="m-note">{esc(" · ".join(bits))}</div>\n'
            f'    </div>')
        for l in f["lots"]:
            mk = known_mark(l["known"])
            if mk not in marks:
                marks.append(mk)
    return ('\n  <div class="meters" role="list" aria-label="Materials">\n' + "\n".join(rows) + "\n  </div>\n"
            '  <p class="legendline"><span><i class="l-have"></i>held and counted</span><span><i class="l-due"></i>in a refinery order</span>'
            f'<span><i class="l-short"></i>still to mine</span><span>{" ".join(marks)}</span></p>')


def _plan_link(ctx, anchor, title):
    node = ctx.tree.by_id().get(anchor[1:])
    label = title
    if node is not None:
        # the first hand-written heading of the target: a heading a block writes would change with the state
        h = node if node.tag in ("h2", "h3", "h4") else node.first(lambda n: n.tag in ("h2", "h3", "h4") and ctx.by_hand(n))
        if h is not None and ctx.by_hand(h):
            label = heading_text(ctx.tree, h) or title
    return f'<p class="more"><a href="{esc(anchor)}">Plans › {esc(label)}</a></p>'


def b_now_next(ctx, arg):
    cur = next((o for o in ctx.state["objectives"] if o["status"] == "in_progress"), None)
    if cur is None:
        return '<div class="next" id="next">\n  <span class="eyebrow">Next up</span>\n  <p>Nothing is in progress.</p>\n</div>'
    steps = []
    for i, s in enumerate(cur.get("steps") or []):
        detail = f'\n      <span>{s["detail"]}</span>' if s.get("detail") else ""
        first = ' class="first"' if i == 0 else ""          # outside the f-string: Python before 3.12 refuses \" in one
        steps.append(f'    <li{first}><div><span class="what">{esc(s["what"])}</span>{detail}</div></li>')
    body = ('\n  <ol class="steps">\n' + "\n".join(steps) + "\n  </ol>") if steps else (
        f'\n  <p>{cur["next"]}</p>' if cur.get("next") else "")
    more = ("\n  " + _plan_link(ctx, cur["plan"], cur["title"])) if cur.get("plan") else ""
    return (f'<div class="next" id="next">\n  <span class="eyebrow">Next up · Objective {cur["n"]}</span>\n'
            f'  <h3>{esc(cur.get("steps_title") or cur["title"])}</h3>{body}{more}\n</div>')


def b_now_objectives(ctx, arg):
    objs = ctx.state["objectives"]
    open_ = sorted((o for o in objs if o["status"] != "done"), key=lambda o: o["n"])
    done = sorted((o for o in objs if o["status"] == "done"), key=lambda o: o["n"])
    cards = []
    for o in open_:
        wide = o["status"] == "in_progress" or bool(o.get("materials"))
        chip_cls = CHIP_CLASS[o["status"]]
        parts = [f'<article class="obj{" wide" if wide else ""}" id="obj-{esc(o["id"])}">',
                 f'  <div class="row"><span class="idx">OBJECTIVE {o["n"]}</span><span class="chip{" " + chip_cls if chip_cls else ""}">{esc(o["chip"])}</span></div>',
                 f'  <h3>{esc(o["title"])}</h3>']
        if o.get("aim"):
            parts.append(f'  <p>{o["aim"]}</p>')
        s = _slots(o.get("slots"), o.get("slots_label"))
        if s:
            parts.append(s.lstrip("\n"))
        if o.get("materials"):
            parts.append(_meters(ctx, o).lstrip("\n"))
        if o.get("next"):
            parts.append(f'  <p><b>Next:</b> {o["next"]}</p>')
        if o.get("plan"):
            parts.append("  " + _plan_link(ctx, o["plan"], o["title"]))
        parts.append("</article>")
        cards.append("\n".join("  " + p if not p.startswith("  ") else "  " + p for p in parts))
    head = (f'<div class="bh"><h3>Objectives, in order <a class="anc" href="#objectives">#</a></h3>'
            f'<span class="asof">{len(open_)} open · {len(done)} done</span></div>')
    out = [head, '<div class="objs">', "\n".join(cards), "</div>"]
    if done:
        lines = []
        for o in done:
            lines.append(f'      <li><span class="i">{o["n"]}</span><span class="t">{esc(o["title"])}</span>'
                         f'<span class="d">{o.get("done_line", "")}</span><span class="chip ok">{esc(o.get("done", "Done"))}</span></li>')
        span = f'{done[0].get("done", "")}'
        dates = [o.get("done") for o in done if o.get("done")]
        if dates:
            span = f"{min(dates, key=_md_key)} to {max(dates, key=_md_key)}" if len(set(dates)) > 1 else dates[0]
        out.append(f'<details class="fold">\n  <summary><b>Done</b><span>{len(done)} objective{"s" if len(done) != 1 else ""}'
                   f'{" · " + esc(span) if span else ""}</span></summary>\n  <div class="in">\n    <ul class="donelist">\n'
                   + "\n".join(lines) + "\n    </ul>\n  </div>\n</details>")
    return "\n".join(out)


def _md_key(s):
    m = re.match(r"([A-Z][a-z]{2}) (\d{1,2})$", s or "")
    if not m:
        return (99, 99)
    return ("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split().index(m.group(1)), int(m.group(2)))


def b_now_orders(ctx, arg):
    orders = ctx.state["orders"]
    running = sum(1 for o in orders if o["state"] == "running")
    ready = sum(1 for o in orders if o["state"] == "ready")
    head = (f'<div class="bh"><h3>Refinery orders <a class="anc" href="#orders">#</a></h3>'
            f'<span class="asof">{running or "none"} running · {ready or "none"} waiting</span></div>')
    if not orders:
        return head + '\n<p class="note">No refinery order is open.</p>'
    cards = []
    for o in orders:
        t = ctx.local(o["ready_at"])
        totals = {}
        for l in o["lots"]:
            v = dec(l["scu"])
            totals.setdefault(l["ore"], [Decimal(0), 0])
            if v is None:
                totals[l["ore"]][1] += 1
            else:
                totals[l["ore"]][0] += v
        holds = " · ".join(f"{ore} {two(v)} SCU" + (f" and {n} lot{'s' if n > 1 else ''} not read" if n else "")
                           for ore, (v, n) in totals.items())
        lots = "; ".join(f"{ore}: " + ", ".join(f"{l['scu']} at q{l['q']}" if l["q"] is not None else f"{l['scu']} (quality not read)"
                                              for l in o["lots"] if l["ore"] == ore) for ore in totals)
        chip = '<span class="chip go">Running</span>' if o["state"] == "running" else '<span class="chip ok">Ready to collect</span>'
        note = f' {esc(o["note"])}' if o.get("note") else ""
        cards.append(f'<div class="order" id="order-{esc(o["id"])}">\n'
                     f'  <div class="o-head"><span class="cname">{esc(o["station"])}</span>{chip}</div>\n'
                     f'  <div class="o-when">Ready <b>{md(t)}, about {clock(t)}</b> <span class="sub">{esc(o["label"])}</span></div>\n'
                     f'  <div>{esc(holds)}<span class="sub">{esc(lots)}.{note}</span></div>\n'
                     f'  <div>{known_mark(o["known"])}</div>\n</div>')
    return head + "\n" + "\n".join(cards)


def b_now_where(ctx, arg):
    head = '<div class="bh"><h3>Where things are <a class="anc" href="#where">#</a></h3></div>'
    ships = ctx.state["ships"]
    if not ships:
        return head + '\n<p class="note">No ship position is recorded.</p>'
    rows = [f'  <dt>{esc(s["ship"])}</dt><dd><b>{esc(s["at"])}</b> <span class="sub">{esc(s["as_of"])} {known_mark(s["known"])}</span></dd>'
            for s in ships]
    return head + '\n<dl class="kv where">\n' + "\n".join(rows) + "\n</dl>"


def _copy_inner(tree, node):
    """A child's inner HTML for a copy elsewhere on the page: ids and data- attributes taken out."""
    raw = tree.inner_html(node)
    return re.sub(r'\s(?:id|data-[\w-]+)="[^"]*"', "", raw).strip()


def _marked(ctx, attr):
    """Elements with `attr` outside the tool's blocks, in page order."""
    spans = block_spans(ctx.tree.text)
    out = []
    for n in ctx.tree.root.walk():
        if attr in n.attrs and not any(a <= n.start < b for a, b in spans):
            out.append(n)
    return out


def _child(node, cls):
    return node.first(lambda n: cls in n.classes)


def b_now_calls(ctx, arg):
    items = []
    for n in _marked(ctx, "data-call"):
        q, rec, alt = _child(n, "q"), _child(n, "rec"), _child(n, "alt")
        if not n.get("id") or q is None or rec is None:
            raise BlockError(f"a data-call at line {ctx.tree.line_of(n.start)} needs an id, a .q and a .rec")
        rec_html = re.sub(r"^\s*<b>\s*Suggested\s*</b>\s*", "", _copy_inner(ctx.tree, rec))
        alt_html = (_copy_inner(ctx.tree, alt) + " ") if alt is not None else ""
        items.append(f'  <li class="call"><span class="q">{_copy_inner(ctx.tree, q)}</span>\n'
                     f'    <span class="rec"><b>Suggested</b>{rec_html}</span>\n'
                     f'    <span class="sub">{alt_html}<a href="#{esc(n.get("id"))}">{esc(ctx.label_for(n))}</a></span></li>')
    if not items:
        return '<p class="note">No open call is marked on the page.</p>'
    return '<ul class="asklist">\n' + "\n".join(items) + "\n</ul>"


def b_now_checks(ctx, arg):
    items = []
    for n in _marked(ctx, "data-check"):
        q, how = _child(n, "q"), _child(n, "how")
        if not n.get("id") or q is None:
            raise BlockError(f"a data-check at line {ctx.tree.line_of(n.start)} needs an id and a .q")
        how_html = (_copy_inner(ctx.tree, how) + " ") if how is not None else ""
        items.append(f'  <li><span class="q">{_copy_inner(ctx.tree, q)}</span>'
                     f'<span class="sub">{how_html}<a href="#{esc(n.get("id"))}">{esc(ctx.label_for(n))}</a></span></li>')
    if not items:
        return '<p class="note">Nothing to check in game is marked on the page.</p>'
    return '<ul class="asklist">\n' + "\n".join(items) + "\n</ul>"


# ====================================================================== the blocks: the journal
def journal_entries(ctx):
    """(day node, entry node, MMDD, n, time text, headline) for every journal entry, in page order."""
    t = ctx.tree
    sec = t.by_id().get("journal")
    out = []
    if sec is None:
        return out
    for day in sec.find_all(lambda n: n.tag == "details" and "day" in n.classes):
        for li in day.find_all(lambda n: n.tag == "li" and n.parent is not None and "log" in n.parent.classes):
            m = ENTRY_ID_RE.match(li.get("id", ""))
            tm = li.first(lambda n: n.tag == "time")
            hl = li.first(lambda n: n.tag == "b" and "hl" in n.classes)
            out.append((day, li, m.group(1) if m else "", int(m.group(2)) if m else 0,
                        t.text_of(tm) if tm else "", t.text_of(hl) if hl else ""))
    return out


def b_journal_day(ctx, arg):
    if not re.match(r"[0-9]{4}\Z", arg or ""):
        raise BlockError("journal-day needs a day as MMDD")
    es = [e for e in journal_entries(ctx) if e[0].get("id") == f"day-{arg}"]
    d = ctx.day(arg)
    heads = [e[5] for e in es if e[5]]
    gist = "; ".join(heads[:4]) + ("; …" if len(heads) > 4 else "")
    return (f'<summary><time datetime="{d.isoformat()}">{d:%a}, {md(d)}</time><span class="gist">{esc(gist)}</span>'
            f'<span class="cnt">{len(es)} {"entry" if len(es) == 1 else "entries"}</span></summary>')


def b_now_latest(ctx, arg, n=3):
    es = journal_entries(ctx)
    head = (f'<div class="bh"><h3>Latest sessions <a class="anc" href="#latest">#</a></h3>'
            f'<a href="#journal">The whole journal, {len(es)} entr{"y" if len(es) == 1 else "ies"}</a></div>')
    rows = []
    for day, li, mmdd, _n, when, headline in es[:n]:
        d = ctx.day(mmdd) if mmdd else None
        label = (md(d) if d else "") + (f" · {when}" if when.strip() else "")
        rows.append(f'  <li><time>{esc(label)}</time><span><a href="#{esc(li.get("id", ""))}">{esc(headline)}</a></span></li>')
    if not rows:
        return head + '\n<p class="note">The journal has no entries yet.</p>'
    return head + '\n<ul class="latest">\n' + "\n".join(rows) + "\n</ul>"


# ====================================================================== the blocks: ores, refineries
def _targets(ctx, ore):
    """(take from, skip below) for an ore, from the runs in the state file that are not done."""
    take = skip = None
    for r in (ctx.state["plan"].get("runs") or []):
        if r.get("status") == "done":
            continue
        for t in r.get("targets") or []:
            if isinstance(t, dict) and t.get("ore") == ore:
                take = t.get("min_quality", take)
                skip = t.get("skip_below", skip)
    return take, skip


def _main_rock(o, mode=None):
    rocks = list(o["rocks"].items())
    if mode:
        rocks = [r for r in rocks if r[1]["mode"] == mode]
    rocks.sort(key=lambda r: (not r[1].get("clusters"), "Surface" in r[0]))
    return rocks[0] if rocks else (None, None)


def _override_text(ov, d):
    """'; in Pyro the spread is 159' or '; at QV Breaker Station it is kept to 651–1000': what one quality override
    changes against the default draw (spread, center, range); '; in X it is the same' when it changes nothing."""
    where = esc(str(ov.get("where", "")).replace(" System", ""))
    diffs = []
    if ov.get("sd") != d.get("sd"):
        diffs.append(f"the spread is {ov.get('sd')}")
    if ov.get("mean") != d.get("mean"):
        diffs.append(f"the draw centers on {ov.get('mean')}")
    if (ov.get("min"), ov.get("max")) != (d.get("min"), d.get("max")):
        diffs.append(f"it is kept to {ov.get('min')}–{ov.get('max')}")
    said = (", ".join(diffs[:-1]) + " and " + diffs[-1]) if len(diffs) > 1 else diffs[0] if diffs else "it is the same"
    return f"; in {where} {said}"


def b_ore_facts(ctx, arg):
    ore, o = ctx.ore(arg)
    src = SRC_KIND.get(o.get("src", "game"), "ref")
    ship_name, ship = _main_rock(o, "ship")
    any_name, any_rock = ship_name and (ship_name, ship) or _main_rock(o)
    parts = []
    if ship:
        sizes = ship["clusters"][0]["sizes"] if ship.get("clusters") else []
        tiles = "".join(f'<div><b>{s["scan"]:,}</b><small>{s["rocks"]} rocks · {round(s["chance"] * 100)}% of clusters</small></div>' for s in sizes)
        look = sizes[0]["lookalikes"] if sizes else []
        look_txt = ", ".join(f'{esc(l["ore"])} <span class="sig">{l["scan"]:,}</span>' for l in look) or "none within 1%"
        parts.append(f'<div class="part">\n  <h4>Scan readings {mark("ref", "rock × count")}</h4>\n  <div class="scan">{tiles}</div>\n'
                     f'  <p class="note">One rock reads <span class="sig">{ship["signature"]:,}</span> {mark(src)}. A cluster reads that '
                     f'times the number of rocks. Look-alikes for a cluster of {sizes[0]["rocks"] if sizes else 3}: {look_txt}.</p>\n</div>')
    elif any_rock:
        hows = {"vehicle": "with a ROC or another ground vehicle", "hand": "by hand"}
        by_mode = [(m, _main_rock(o, m)[1]) for m in MODE_ORDER if m != "ship" and _main_rock(o, m)[1]]
        if len(by_mode) > 1:                                 # mined two ways (Carinite): one reading per way (M5)
            lines = [f'Mined {esc(hows.get(m, m))}: ' + (f'one rock reads <span class="sig">{r["signature"]:,}</span>.'
                                                        if r.get("signature") is not None else "the game gives this rock no scan figure.")
                     for m, r in by_mode]
            parts.append(f'<div class="part">\n  <h4>Scan readings {mark(src)}</h4>\n  <p>{" ".join(lines)} '
                         f'The scan of a cluster is not one rock’s figure times the rocks.</p>\n</div>')
        elif any_rock.get("signature") is None:              # the game gives some rocks no scan figure
            how = hows.get(any_rock["mode"], any_rock["mode"])
            parts.append(f'<div class="part">\n  <h4>Scan reading {mark(src)}</h4>\n  <p>The game gives this rock no scan figure. '
                         f'Mined {esc(how)}.</p>\n</div>')
        else:
            how = hows.get(any_rock["mode"], any_rock["mode"])
            parts.append(f'<div class="part">\n  <h4>Scan reading {mark(src)}</h4>\n  <p>One rock reads <span class="sig">{any_rock["signature"]:,}</span>. '
                         f'Mined {esc(how)}; the scan of a cluster is not this figure times the rocks.</p>\n</div>')
    q = o.get("quality")
    if q and q.get("bands"):
        take, skip = _targets(ctx, ore)
        held = {}
        for l in ctx.lots(ore):
            if dec(l["scu"]) is not None and l["q"] is not None:
                held.setdefault(l["q"], []).append(l)
        held = {q: amount_of(ls) for q, ls in held.items()}          # one lot as typed, several summed
        # A rock with a part of this ore below full quality scale has a big part that always snaps to the lowest figure;
        # a hand or ground-vehicle rock has one part, drawn at full scale, which can read any figure (H2).
        two_part = any(isinstance(c, dict) and c.get("ore") == ore and _number(c.get("quality_scale")) and c["quality_scale"] < 1
                       for r in (o.get("rocks") or {}).values() for c in (r.get("composition") or []))
        bands = []
        for i, b in enumerate(q["bands"]):
            if i == 0 and two_part:
                cls, word = "bulk", "big part"
            elif take is not None and b["value"] >= take:
                cls, word = "take", "take"
            elif skip is not None and b["value"] < skip:
                cls, word = "skip", "skip"
            else:
                cls, word = "", "&nbsp;"
            h = held.get(b["value"])
            bands.append(f'<div class="band{" " + cls if cls else ""}{" held" if h else ""}" title="A draw of {b["from"]} to {b["to"]} reads {b["value"]}">'
                         f'<small>{word}</small><b>{b["value"]}</b><em>{h + " SCU" if h else "–"}</em></div>')
        tnote = ""
        if take is not None or skip is not None:
            tnote = " Take and skip are the targets of a run in the plan that is not done."
        n = len(q["bands"])
        if two_part:
            head, say = "Quality of the small part", (f'The big part of a rock always reads {q["bands"][0]["value"]}. The small part '
                                                      f'reads one of the other {n - 1}; under each is what you hold at that figure.')
        else:
            head, say = "Quality", f"Each rock reads one of these {n} figures; under each is what you hold at that figure."
        parts.append(f'<div class="part">\n  <h4>{head} {mark(SRC_KIND.get(q.get("src", "game"), "ref"))}</h4>\n'
                     f'  <div class="bands" role="img" aria-label="The fixed quality figures of {esc(ore)}, with what you hold at each">{"".join(bands)}</div>\n'
                     f'  <p class="note">{say}{tnote}</p>\n</div>')
    el = o.get("element") or {}
    dl = []
    if el:
        res = f"{el['resistance']:+g}".replace("-", "−")
        boom = ""
        if isinstance(el.get("explosion_multiplier"), (int, float)) and not isinstance(el["explosion_multiplier"], bool):
            boom = f' · explosion multiplier {el["explosion_multiplier"]:g}'.replace("-", "−")     # as stored; absent: left out
        dl.append(f'<dt>Cracking</dt><dd>Resistance {res} · instability {el["instability"]:g}{boom}</dd>')
    comp = (any_rock or {}).get("composition") or []
    if comp:
        mine = [c for c in comp if c["ore"] == ore]
        other = [c for c in comp if c["ore"] != ore]
        txt = ", ".join(f'{c["min"]:g}–{c["max"]:g}% {esc(ore)}' + (" at high quality" if c.get("quality_scale") == 1 else " at low quality" if c.get("quality_scale") is not None else "")
                        for c in mine)
        txt += "".join(f", {c['min']:g}–{c['max']:g}% {esc(c['ore'])}" for c in other)
        dl.append(f"<dt>Make-up</dt><dd>{txt}</dd>")
    # Where the ore is found has one home, the ore-places block (DESIGN-CATALOG §3 Q2), not a line here.
    d = (q or {}).get("distribution")
    if d:
        tier = f'{esc(q["tier"])} tier: a' if q.get("tier") else "A"
        extra = "".join(_override_text(ov, d) for ov in q.get("overrides") or [] if isinstance(ov, dict))   # every one (M1)
        dl.append(f'<dt>The draw</dt><dd>{tier} normal draw around {d["mean"]} with a spread of {d["sd"]}, kept to {d["min"]}–{d["max"]}{extra}</dd>')
    if dl:
        parts.append(f'<div class="part">\n  <h4>The rock {mark(src)}</h4>\n  <dl class="kv">\n    ' + "\n    ".join(dl) + "\n  </dl>\n</div>")
    return "\n".join(parts)


def _yields(ctx, ore):
    """{station name: (bonus, date, source, kind)}, the newest report per station."""
    rows = {}
    for st in ctx.ref("refineries")["stations"].values():
        for y in (st.get("yields") or {}).get(ore, []):
            if st["name"] not in rows or y["date"] > rows[st["name"]][1]:
                rows[st["name"]] = (y["bonus"], y["date"], y.get("source", ""), SRC_KIND.get(y.get("src", "ref"), "ref"))
    return rows


def _signed(n):
    return f"{n:+d}".replace("-", "−")


SOURCE_WORD = {"uex": "UEX", "terminal": "terminal"}     # a report's `source` as its mark says it: ref · UEX, seen · terminal


def source_word(source):
    return SOURCE_WORD.get(source, source.upper())


def b_ore_refine(ctx, arg):
    """Where to refine: up to five stations with a gain, best first (ties by name), each with its system and its mark;
    then one line for every station not shown, zero and losses included; with no gain at all, one line naming the
    smallest loss (M2). The whole table is in Places."""
    ore, _o = ctx.ore(arg)
    rows = _yields(ctx, ore)
    if not rows:
        return f'<p class="note">No refinery lists a yield bonus for {esc(ore)}.</p>'
    system = {st["name"]: st.get("system") or "" for st in ctx.ref("refineries")["stations"].values()}
    ordered = sorted(rows.items(), key=lambda kv: (-kv[1][0], kv[0]))
    show = [r for r in ordered if r[1][0] > 0][:5]
    rest = [r[1][0] for r in ordered[len(show):]]
    places = '<a href="#refineries">Places</a>'
    if not show:
        name, (bonus, date, source, kind) = ordered[0]
        word = "the smallest loss is" if bonus < 0 else "the best is"
        return (f'<p class="note">No refinery lists a gain for {esc(ore)}; {word} {esc(name.replace(" Station", ""))} '
                f'{_signed(bonus)} {mark(kind, source_word(source), md(datetime.date.fromisoformat(date)))}. '
                f'The whole table is in {places}.</p>')
    trs = []
    for name, (bonus, date, source, kind) in show:
        d = datetime.date.fromisoformat(date)
        trs.append(f'    <tr><td>{esc(name.replace(" Station", ""))}</td><td{NOWRAP}>{esc(system.get(name) or "–")}</td>'
                   f'<td class="n"><span class="plus">{_signed(bonus)}</span></td><td>{mark(kind, source_word(source), md(d))}</td></tr>')
    note = ""
    if rest:
        span = _signed(max(rest)) if max(rest) == min(rest) else f"{_signed(max(rest))} to {_signed(min(rest))}"
        note = f'\n<p class="note">{len(rest)} more list{"s" if len(rest) == 1 else ""} {span}; the whole table is in {places}.</p>'
    return (f'<table class="mini">\n  <thead><tr><th>Refinery</th><th{NOWRAP}>System</th><th class="n">Bonus</th><th>Reported</th></tr></thead>\n'
            '  <tbody>\n' + "\n".join(trs) + "\n  </tbody>\n</table>" + note)


def b_ore_held(ctx, arg):
    ore, _o = ctx.ore(arg)
    lots = ctx.lots(ore)
    if not lots:
        return '<p class="note">None held.</p>'
    take, skip = _targets(ctx, ore)
    floor = skip if skip is not None else take
    lots = sorted(lots, key=lambda l: (l["q"] is None, -(l["q"] or 0)))
    nums = [dec(l["scu"]) for l in lots if dec(l["scu"]) is not None]
    top = max(nums) if nums else Decimal(1)
    total, unread = (sum(nums) if nums else Decimal(0)), sum(1 for l in lots if dec(l["scu"]) is None)
    rows = []
    for l in lots:
        v = dec(l["scu"])
        width = f"{max(2, float(100 * v / top)):.0f}" if v is not None and top else "0"
        low = floor is not None and l["q"] is not None and l["q"] < floor
        bar = f'<span class="bar{" low" if low else ""}" style="width:{width}%"></span>' if v is not None else ""
        qtxt = f'q{l["q"]}' if l["q"] is not None else UNREAD
        note = f' <span class="sub">{l["note"]}</span>' if l.get("note") else ""
        rows.append(f'    <tr><td class="n">{qtxt}</td><td class="n">{esc(l["scu"])}</td><td>{bar}</td>'
                    f'<td>{esc(l["at"])}{note} {known_mark(l["known"])}</td></tr>')
    all_txt = two(total) + (f" and {unread} not read" if unread else "")
    return ('<table class="mini">\n  <thead><tr><th class="n">Quality</th><th class="n">SCU</th><th style="width:30%"></th><th>Where, and how it is known</th></tr></thead>\n  <tbody>\n'
            + "\n".join(rows)
            + f'\n    <tr class="total"><td class="n">All</td><td class="n">{all_txt}</td><td></td><td></td></tr>\n  </tbody>\n</table>')


# ====================================================================== the blocks: the ore catalog
# Every ore of ores.json has a card (DESIGN-CATALOG.md §3 Q2): an index on top, then three groups by how it is mined.
MODE_ORDER = ("ship", "vehicle", "hand")
MODE_WORD = {"ship": "Mined by ship", "vehicle": "Mined by ground vehicle", "hand": "Mined by hand"}
SYSTEM_ORDER = {"Stanton": 0, "Pyro": 1, "Nyx": 2}
# A place's setting comes from the spot's kind in ores.json, never from the rock's class (DESIGN-CATALOG §5 rule 6):
# the Pyro Lagrange fields spawn Agricium from a MineableRock_Surface... class [game], which would call a field "surface".
SETTING = {"field": "Asteroid field", "belt": "Belt", "asteroid bases": "Near asteroid bases", "station": "Near a station",
           "moon": "Moon surface", "planet": "Planet surface"}
INSIDE_WORD = {"cave": "In a cave", "station": "Inside the station", "location": "Inside"}   # ores.json found `inside`
HIDDEN_NOTE = ("Hidden on the star map and in the world (its star-map record) [game]; such a place is reached "
               "through a contract's marker [inferred].")
PLACES_SHOWN, USES_SHOWN, SELLS_SHOWN, BUYS_SHOWN = 12, 10, 5, 3
# An item's finishes fold into one row (DESIGN-CATALOG §5 rule 3): armor <set>_<piece>_<model>_<finish>, a personal weapon
# <maker>_<kind>_<type>_<NN> (its magazine apart); anything else is its own item. Besides the design's six piece words, a
# suit (cds_combat_superheavy_suit_01_01_01, the BUL-H4 Armor), a flight suit (mrai_flightsuit_01_07_02) and a jacket with
# its pants (gys_jacket_01_01_01 and gys_pants_01_01_01, the Carnifex Armor Core and Legs) are pieces too (review T126, F3);
# a jacket or pants folds only on armor, since clothing has the same words (hdtc_jacket_01_01_01, the Bellator Jacket).
PIECE_RE = re.compile(r"(?P<set>.+?)_(?P<piece>helmet|core|arms|legs|backpack|undersuit|suit|flightsuit|jacket|pants)"
                      r"_(?P<model>[0-9]{2})_(?P<fin>.+)\Z")
ARMOR_ONLY_PIECES = ("jacket", "pants")
WEAPON_RE = re.compile(r"(?P<base>[a-z]+_[a-z]+_[a-z]+_[0-9]{2})(?P<rest>.*)\Z")


def armor_match(item):
    """{set, piece, model, fin} of an armor item's entity by PIECE_RE, or None (a jacket or pants that is not armor is no
    piece). A flight suit's set keeps the word: mrai_flightsuit_01_07_02 is the suit of the set mrai_flightsuit, whose
    helmet is mrai_flightsuit_helmet_01_07_02."""
    m = PIECE_RE.match((item or {}).get("entity") or "")
    if m is None or (m["piece"] in ARMOR_ONLY_PIECES and not ((item or {}).get("type") or "").startswith("Char_Armor")):
        return None
    d = m.groupdict()
    if d["piece"] == "flightsuit":
        d["set"] += "_flightsuit"
    return d


def game_text(s):
    """A name as the game's text gives it, with a literal backslash-n (the game's own line break, "Flight Suit Mirai\\n")
    turned into a space and the spaces folded."""
    return fold(s.replace("\\n", " ")) if isinstance(s, str) else s
OBTAIN = {"default": (0, "Default", "ok"), "pool": (1, "In a pool", "go"), "none": (2, "No source", "")}   # blueprints.json `obtain`
ARG_BAD_RE = re.compile(r"[^A-Za-z0-9_.-]+")
# The page's stylesheet lets a narrow column break inside a word ("Stant/on", "Uncomm/on"); the catalog's cells that must
# not break say so themselves, so the page's hand-kept stylesheet needs no new rule.
NOWRAP = ' style="white-space:nowrap"'
KEEP_WORDS = ' style="overflow-wrap:normal"'     # the page breaks words anywhere (main); a narrow column of ranks keeps them whole


def mode_of(o):
    """How an ore is mined, for its group: by ship when a ship can mine it, else by ground vehicle, else by hand."""
    ms = o.get("modes") or []
    return "ship" if "ship" in ms else "vehicle" if "vehicle" in ms else "hand"


def block_arg(name):
    """An ore's name as a block argument, which holds no space or parenthesis: "Carinite (Pure)" -> "Carinite-Pure".
    Its slug is the ore's slug, which is how ctx.ore() finds it."""
    return ARG_BAD_RE.sub("-", name).strip("-")


def pct(share):
    return f"{round(share * 100, 1):g}%"


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _positive(v):
    return _number(v) and v > 0


def _money(v):
    return f"{int(v):,}" if float(v).is_integer() else f"{v:,.2f}"


def _day(iso):
    """'Nov 26' for a date as the tables store it; '' when there is none, so a mark never carries a made-up day."""
    try:
        return md(datetime.date.fromisoformat(str(iso)[:10]))
    except (TypeError, ValueError):
        return ""


def shown_path(path):
    """A path as the page may print it: from the repo root, or the file's name alone (never a path of this PC)."""
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return Path(path).name


def place_rows(ctx, ore, o):
    """The places where the ore has its own rock (ores.json `found`), ranked by share, then Stanton, Pyro, Nyx, then
    name (ties after that keep the order of `found`). A row is one rock mix of a spot: where a spot holds more than one
    mix for the row's way of mining (Yela: a surface mix and a belt mix), the row is the mix that holds its rock, named
    by it ("Yela (belt)"), with that mix's setting and that mix's other rocks. Places that differ only by the Lagrange
    number (PYR1 L1 .. L5) merge when system, setting, share and the other rocks there are the same."""
    spots = ctx.ref("ores").get("spots") or {}
    found = [f for f in o.get("found") or [] if isinstance(f, dict)]
    modes = {f.get("mode") or mode_of(o) for f in found}
    rows = []
    for f in found:
        sp = spots.get(f.get("spot")) or {}
        mode = f.get("mode") or mode_of(o)
        slots = bool(f.get("slots"))
        # a place's own slots and its spawn table are told apart: each row reads only the mixes of its own kind (T655)
        mix_rows = [x for x in (sp.get("rocks") or {}).get(mode) or [] if isinstance(x, dict) and bool(x.get("slots")) == slots]
        mixes = sorted({x.get("mix") for x in mix_rows if x.get("mix")})
        mine = next((x.get("mix") for x in mix_rows if f.get("rock") and x.get("rock") == f.get("rock")), None)
        if len(mixes) > 1 and mine:
            mix_rows = [x for x in mix_rows if x.get("mix") == mine]
        also, seen = [], set()
        for x in sorted(mix_rows, key=lambda x: (-(x.get("share") or 0), str(x.get("ore")))):
            if not x.get("ore") or x["ore"] == ore or x["ore"] in seen:
                continue
            seen.add(x["ore"])
            also.append(f'{x["ore"]} {pct(x.get("share") or 0)}')
            if len(also) == 3:
                break
        kind = sp.get("kind")
        setting = SETTING.get(kind) or (kind[:1].upper() + kind[1:] if isinstance(kind, str) else "")
        name = f.get("name") or sp.get("name") or f.get("spot") or "?"
        hidden = slots and f.get("on_starmap") is False
        if slots:
            # a place whose own slots hold the rock (T655): inside a cave, a station or another location, and for a
            # place listed for its slots, public (on the star map) or by contract (hidden on it)
            inside = [w for w in f.get("inside") or [] if isinstance(w, str)]
            setting = " / ".join(INSIDE_WORD.get(w, "Inside") for w in inside) or "Inside"
            if sp.get("placed") == "slots":
                setting += " · contract only" if hidden else " · public"
        elif len(mixes) > 1 and mine:
            # rule 6, amended: the setting of a row is its mix's when the spot holds two (a *_Belt mix is a belt)
            belt = mine.endswith("_Belt")
            setting = "Belt" if belt else setting
            name += " (belt)" if belt else " (surface)" if kind in ("moon", "planet") else f" ({mine})"
        if len(modes) > 1:
            setting = f"{setting} ({MODE_WORD.get(mode, mode).lower()})".strip()
        src = SRC_KIND.get(f.get("src", "game"), "ref")
        note = sp.get("note") if isinstance(sp.get("note"), str) else ""
        # a place the game files link only by name is an inference: worked out, the spot's own note says why (M6)
        mk = "" if src == "game" else (mark_titled("inf", note, "by name") if src == "ref" and "[inference]" in note
                                       else mark_titled(src, note))
        if hidden and sp.get("placed") == "slots" and not mk:
            mk = mark_titled("inf", HIDDEN_NOTE, "contract only")
        rows.append({"name": name, "system": sp.get("system") or "", "setting": setting,
                     "share": f.get("share") if _number(f.get("share")) else 0, "also": tuple(also), "src": src, "mark": mk,
                     "slots": slots})
    merged = {}
    for r in rows:
        m = re.match(r"(.*\S)\s?L([0-9])\Z", r["name"])
        key = (bool(m), m.group(1) if m else r["name"], r["system"], r["setting"], r["share"], r["also"], r["mark"])
        if key in merged:
            merged[key]["ls"].append(m.group(2) if m else "")
            merged[key]["count"] += 1
        else:
            merged[key] = dict(r, ls=[m.group(2) if m else ""], base=m.group(1) if m else r["name"], count=1)
    out = []
    for r in merged.values():
        ls = sorted({int(x) for x in r["ls"] if x})
        if len(ls) > 1:
            name = (f'{r["base"]} L{ls[0]}–L{ls[-1]}' if ls == list(range(ls[0], ls[-1] + 1))
                    else f'{r["base"]} ' + ", ".join(f"L{x}" for x in ls))
        else:
            name = r["name"]
        out.append(dict(r, name=name))
    out.sort(key=lambda r: (-r["share"], SYSTEM_ORDER.get(r["system"], 9), r["name"]))
    return out


def b_ore_places(ctx, arg):
    """Where to find it: every place with a rock of the ore's own, ranked; the three biggest other rocks there."""
    ore, o = ctx.ore(arg)
    rows = place_rows(ctx, ore, o)
    head = f'<div class="part">\n  <h4>Where to find it {mark("game")}</h4>\n'
    if not rows:
        traces = sorted({t["rock_ore"] for t in o.get("traces") or [] if isinstance(t, dict) and t.get("rock_ore") and t["rock_ore"] != ore})
        tr = f' Rocks of {", ".join(esc(t) for t in traces)} carry it as a trace.' if traces else ""
        return head + f'  <p class="note">No place in the spawn tables of this build has a rock of {esc(ore)}.{tr}</p>\n</div>'
    trs = []
    for r in rows[:PLACES_SHOWN]:
        mk = f' {r["mark"]}' if r["mark"] else ""
        trs.append(f'    <tr><td class="cname">{esc(r["name"])}{mk}</td><td{NOWRAP}>{esc(r["system"] or "–")}</td><td>{esc(r["setting"] or "–")}</td>'
                   f'<td class="n">{pct(r["share"])}</td><td>{esc(", ".join(r["also"]) or "–")}</td></tr>')
    notes = ["Share: its rock’s share of the rock spawns at that place."]
    if any(r["slots"] for r in rows):
        notes.append("Inside: the place’s own slots hold it, and the share is of the slots that can hold it; how many "
                     "slots a place has is not in the records read.")
    if any(r["count"] > 1 for r in rows):
        notes.append("Places that differ only by the Lagrange number are merged.")
    rest = rows[PLACES_SHOWN:]
    if rest:
        lo, hi = min(r["share"] for r in rest), max(r["share"] for r in rest)
        notes.append(f'{len(rest)} more place{"s" if len(rest) != 1 else ""}, with a share of '
                     + (pct(hi) if lo == hi else f"{pct(lo)} to {pct(hi)}") + ".")
    return (head + f'  <table class="mini">\n    <thead><tr><th>Place</th><th{NOWRAP}>System</th><th>Setting</th><th class="n"{NOWRAP}>Share</th>'
            '<th>Also there</th></tr></thead>\n    <tbody>\n' + "\n".join(trs) + '\n    </tbody>\n  </table>\n'
            f'  <p class="note">{" ".join(notes)}</p>\n</div>')


# ====================================================================== the recommended loadout (plan T657 5.4)
# Every name the block prints comes from dashboard/reference/mining.json (its `tools`, `rule`, each ore's sets); this
# list is the one exception, since no table says where a module is sold [ref: UEX rows of Sep to Nov 2026, plan T544 3.1].
CRAFTED = ("Overrun", "Deluge", "Clearcut")
QA_MARK = ("ref", "CIG Q&A", "Mar 2025")       # starcitizen.tools/Comm-Link:Q&A_-_Argo_ATLS_GEO, read Dec 12 (plan T657 3.5)
INSIDE_PLACE = {"cave": "a cave", "station": "a station"}     # ores.json found `inside`; anything else: "a place"


def _names(v):
    return isinstance(v, list) and bool(v) and all(isinstance(x, str) and x.strip() for x in v)


def _text(v):
    return isinstance(v, str) and bool(v.strip())


def _pair(mods):
    return " + ".join(mods)


def _loadout_entry_fault(mining, ore, e):
    """What keeps a ship ore's entry of mining.json from being read whole, or None."""
    if not isinstance(e, dict):
        return "it is not an object"
    if e.get("mode") != "ship":
        return f'its mode is {e.get("mode")!r}, not "ship"'
    for k in ("resistance", "instability"):
        if not _number(e.get(k)):
            return f"{k} is not a number"
    setup = e.get("setup")
    if not isinstance(setup, dict) or not _names(setup.get("modules")) or not _number(setup.get("window_pct")):
        return "setup holds no modules or no window"
    if not isinstance(e.get("harder"), list):
        return "harder is not a list"
    for r in e["harder"]:
        if not isinstance(r, dict) or not _names(r.get("modules")) or not _positive(r.get("ratio")) \
                or not (r.get("fire") is None or _names(r.get("fire"))):
            return "a set of harder lacks its modules, its ratio or its fire list"
    g = e.get("gadget")
    if g is not None and (not isinstance(g, dict) or not _text(g.get("name")) or not _positive(g.get("ratio")) or not _names(g.get("with"))):
        return "gadget lacks its name, its ratio or its set"
    if e.get("trip", False) not in (True, False):
        return "trip is not true or false"
    if e.get("trip") and not _names((mining.get("rule") or {}).get("default") if isinstance(mining.get("rule"), dict) else None):
        return "the rule names no default set"
    if not _number((mining.get("laser") or {}).get("resistance") if isinstance(mining.get("laser"), dict) else None):
        return "the laser has no resistance figure"
    f = (mining.get("flown") or {}).get(ore) if isinstance(mining.get("flown"), dict) else None
    if f is not None and (not isinstance(f, dict) or not _text(f.get("text")) or not _day(f.get("when"))):
        return "the report in flown lacks its text or its date"
    return None


def _tool(tools, cls, keys):
    """tools[cls] when it holds every key of `keys` (a name: text; anything else: a number), else None."""
    t = tools.get(cls) if isinstance(tools, dict) else None
    if not isinstance(t, dict):
        return None
    for k in keys:
        if not (_text(t.get(k)) if k in ("name", "laser_name") else _number(t.get(k))):
            return None
    return t


def _rung(r):
    """'A + A, fired', 'B + B (always on, crafted)': a set of the rule's ladder, in words."""
    mods, fire = r["modules"], r.get("fire") or []
    crafted = all(m in CRAFTED for m in mods)
    if not fire:
        return _pair(mods) + (" (always on, crafted)" if crafted else " (always on)")
    said = ", fired" if sorted(fire) == sorted(mods) else f", {_pair(fire)} fired"
    return _pair(mods) + said + (" (crafted)" if crafted else "")


def _keeps(resistance, laser_pct):
    """The share of its power the laser keeps on the rock, as a whole percent: 1 - R x (1 + laser %), clamped."""
    v = Decimal(str(100 * (1 - resistance * (1 + laser_pct / 100))))
    return int(min(Decimal(100), max(Decimal(0), v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _beam(v):
    return f"{round(v, 4):g}"


def b_ore_loadout(ctx, arg):
    """Recommended loadout (plan T657 5.4): which of the player's tools mines the ore and, for a ship ore, the fitted
    module set, the sets to change to when a rock reads impossible and the gadget last, all from mining.json; "?" and
    the reason where the table does not answer (S8), never the default set in its place."""
    ore, o = ctx.ore(arg)
    mining = ctx.ref("mining")
    modes = [m for m in MODE_ORDER if m in (o.get("modes") or [])]
    tools = mining.get("tools") if isinstance(mining, dict) else None
    rows, notes = [], []

    def row(label, value):
        rows.append(f'    <tr><th scope="row">{esc(label)}</th><td>{value}</td></tr>')

    mb = ((mining.get("_meta") or {}).get("build") if isinstance(mining, dict) else None) or None
    ob = (ctx.ref("ores").get("_meta") or {}).get("build") or None
    unknown = None
    if mb != ob:
        unknown = f"the module table is from build {mb or 'not stated'}, the ore table from build {ob or 'not stated'}"
    ship_t = _tool(tools, "ship", ("name", "laser_name"))
    if "ship" in modes:
        e = (mining.get("ores") or {}).get(ore) if isinstance(mining.get("ores"), dict) else None
        if unknown is None and e is None:
            unknown = "the module table has no entry for this ore"
        elif unknown is None:
            why = _loadout_entry_fault(mining, ore, e)
            unknown = f"the module table’s entry for this ore cannot be read whole ({why})" if why else None
        if unknown is None and ship_t is None:
            unknown = "the module table’s ship tool cannot be read whole"
        if ship_t is not None:
            row("Mine it with", f'{esc(ship_t["name"])}, {esc(ship_t["laser_name"])} {mark("you")}')
        if unknown is not None:
            row("Modules", "?")
            notes.append(f"Not worked out: {unknown}.")
        else:
            flown = (mining.get("flown") or {}).get(ore) if isinstance(mining.get("flown"), dict) else None
            when = _day(flown["when"]) if flown else ""
            fitted = e["setup"]["modules"]
            crafted = " (crafted)" if all(m in CRAFTED for m in fitted) else ""
            if e.get("trip"):
                row("Modules", f'<b>{esc(_pair(fitted))}</b>{crafted}, fitted for a trip to this ore; your default is '
                               f'{esc(_pair(mining["rule"]["default"]))} {mark("you", "", when)}')
            else:
                row("Modules", f'<b>{esc(_pair(fitted))}</b>{crafted} {mark("you", "", when)}')
            lines = [f'{esc(_rung(r))}: a rock {r["ratio"]:.1f} times as heavy {mark("inf")}' for r in e["harder"]]
            row("If a rock reads impossible", "<br>".join(lines) if lines else
                f'no set of the rule reaches further than this one {mark("inf")}')
            g = e.get("gadget")
            if g:
                last = e["harder"][-1] if e["harder"] else None
                fire = last.get("fire") if last is not None and last["modules"] == g["with"] else None
                with_ = _pair(g["with"]) + ("" if not fire else " fired" if sorted(fire) == sorted(g["with"]) else f", {_pair(fire)} fired")
                row("Last resort", f'a {esc(g["name"])} on the rock, with {esc(with_)}: a rock {g["ratio"]:.1f} times as heavy {mark("inf")}')
            if flown:
                row("Your report", f'{esc(flown["text"])} {mark("you", "", when)}')
            keeps = _keeps(e["resistance"], mining["laser"]["resistance"])
            trip = (f" Under {round(mining['rule']['trip']['under'] * 100):g} % of its power, the rule fits the pair for a trip."
                    if e.get("trip") and isinstance((mining["rule"].get("trip") or {}).get("under"), (int, float)) else "")
            notes.append(f'Why: this ore’s rock has a resistance of {e["resistance"]:.2f}, so the laser keeps {keeps} % of its '
                         f'power on it; instability {e["instability"]:g}; the green window is {e["setup"]["window_pct"]:.1f} % '
                         f'of the bar with this pair {mark("game")} {mark("inf")}.{trip} Times as heavy compares two sets on one rock'
                         + ("; the mass a set breaks is not confirmed in play." if mining.get("mass_proven") is not True else "."))
    others = [m for m in modes if m != "ship"]
    if others:
        veh = _tool(tools, "vehicle", ("name", "laser_name", "power", "window", "instability"))
        hand = _tool(tools, "hand", ("name", "power"))
        first = tools.get("hand_first") if isinstance(tools, dict) else None
        low = (veh or {}).get("low_power")
        factor = low.get("factor") if isinstance(low, dict) and _number(low.get("factor")) else None
        if unknown is None and (("vehicle" in others and veh is None) or ("hand" in others and (hand is None or veh is None
                                or factor is None or first not in ("hand", "vehicle")))):
            unknown = "the module table’s tools cannot be read whole"
        if unknown is not None:
            if "ship" not in modes:
                row("Mine it with", "?")
                row("Modules", "?")
                notes.append(f"Not worked out: {unknown}.")
        else:
            found = [r for r in o.get("found") or [] if isinstance(r, dict)]
            open_ground = any(r.get("mode") == "hand" and not r.get("inside") for r in found)
            inside = {i for r in found if r.get("mode") in others for i in (r.get("inside") or [])}
            places = " or ".join(sorted({INSIDE_PLACE.get(i, "a place") for i in inside}))
            two = len(others) > 1
            qa = mark(*QA_MARK)
            notes.append("Not tried in play yet.")
            slots_ok = True
            if "vehicle" in others:
                row("Larger rocks" if two else "Mine it with",
                    f'{esc(veh["name"])}, {esc(veh["laser_name"])} at full power {mark("game")} {qa}')
                slots_ok = veh.get("slots") == 0
                notes.append(f'The records hold no mass for {"the larger rocks" if two else "this rock"}, so whether the laser '
                             'breaks every one is not worked out.')
            if "hand" in others:
                multi = f'{esc(hand["name"])} (beam {_beam(hand["power"])}) {mark("game")}'
                if open_ground:
                    suit = f'{esc(veh["name"])} with its power reduced (beam {_beam(veh["power"] * factor)}) {mark("game")} {mark("inf")} {qa}'
                    pair = (multi, suit) if first == "hand" else (suit, multi)
                    row("Hand rocks" if two else "Mine it with", pair[0])
                    row("Or", pair[1])
                    w, i = veh["window"], veh["instability"]
                    if w > 0 and i > 0:
                        notes.append(f"The suit’s laser has a wider window (+{w:g} %) and more instability (+{i:g} %) than the hand tool "
                                     f"{mark('game')}.")
                    else:
                        notes.append(f"The suit’s laser changes the window by {w:+g} % and the instability by {i:+g} % {mark('game')}.")
                    notes.append("Which control reduces the suit’s power was not read.")
                else:
                    row("Hand rocks" if two else "Mine it with", multi)
                    notes.append(f'The {esc(veh["name"])} mines hand rocks too {qa}'
                                 + (f"; whether the suit reaches a rock inside {places} is not known." if places else "."))
                    places = ""
            if places:                       # a vehicle rock inside, said nowhere above
                notes.append(f"Whether the suit reaches a rock inside {places} is not known.")
            if not slots_ok:
                row("Modules", "?")
                notes.append(f"Not worked out: the module table gives the {esc(veh['laser_name'])} module ports a player can use, "
                             "and no rule for them.")
            elif "ship" not in modes:
                row("Modules", f'{"none fits this laser" if others == ["vehicle"] else "none"} {mark("game")}')
    if not rows:
        row("Mine it with", "?")
        notes.append("Not worked out: the ore table gives no way to mine this ore.")
    return (f'<div class="part">\n  <h4>Recommended loadout</h4>\n  <table class="mini">\n    <tbody>\n' + "\n".join(rows)
            + '\n    </tbody>\n  </table>\n' + f'  <p class="note">{" ".join(notes)}</p>\n</div>')


def _commodity(prices, ore, o):
    """(name, rows, how) of the ore in the price snapshot: the refined ore, or the ore as it is mined; "<ore> (Ore)"
    when only the raw ore is listed. ("", [], "") when no terminal trades it."""
    cs = prices["commodities"]
    for name, how in ((o.get("refined") or ore, "refined" if o.get("refined") else ""), (f"{ore} (Ore)", "as ore")):
        rows = [r for r in ((cs.get(name) or {}).get("rows") or []) if isinstance(r, dict)]
        if rows:
            return name, rows, how
    return "", [], ""


def b_ore_prices(ctx, arg):
    """Prices: the best places to sell the ore and the cheapest to buy it, from the dashboard's UEX snapshot (optional)."""
    ore, o = ctx.ore(arg)
    prices = ctx.optional("prices")
    if prices is None:
        return (f'<div class="part">\n  <h4>Prices</h4>\n  <p class="note">No price snapshot on this PC '
                f'({esc(shown_path(ctx.paths.prices))}, which the dashboard writes).</p>\n</div>')
    name, rows, how = _commodity(prices, ore, o)
    if not rows:
        return f'<div class="part">\n  <h4>Prices</h4>\n  <p class="note">No terminal in the price snapshot trades {esc(ore)}.</p>\n</div>'
    terms = prices.get("terminals") or {}

    def where(r):
        t = terms.get(str(r.get("terminal"))) or {}
        return t.get("where") or t.get("terminal") or r.get("place") or "?", t.get("system") or ""

    def tr(r, k):
        place, system = where(r)
        return (f'      <tr><td>{esc(place)}</td><td>{esc(system or "–")}</td><td class="n">{_money(r[k])}</td>'
                f'<td>{mark("ref", "UEX", _day(r.get("date")))}</td></tr>')
    # Ties go by place name, then terminal number, so the cut is stable; the rows past the cut at the cut's price are counted.
    all_sells = sorted((r for r in rows if _positive(r.get("sell"))), key=lambda r: (-r["sell"], where(r)[0], str(r.get("terminal"))))
    all_buys = sorted((r for r in rows if _positive(r.get("buy"))), key=lambda r: (r["buy"], where(r)[0], str(r.get("terminal"))))
    out = [f'<div class="part">\n  <h4>Prices <span class="asof">aUEC per SCU{", " + how if how else ""}</span></h4>']
    for every, cap, k, head, word, none, verb in (
            (all_sells, SELLS_SHOWN, "sell", "Sells best at", "Pays", "No terminal in the snapshot buys it.", "pay"),
            (all_buys, BUYS_SHOWN, "buy", "Cheapest to buy", "Charges", "No terminal in the snapshot sells it.", "charge")):
        got = every[:cap]
        if got:
            same = sum(1 for r in every[cap:] if r[k] == got[-1][k])
            tie = (f'\n  <p class="note">Ties are listed by place name; {same} more {verb}{"s" if same == 1 else ""} the same '
                   f'{_money(got[-1][k])}.</p>') if same else ""
            out.append(f'  <table class="mini">\n    <thead><tr><th>{head}</th><th>System</th><th class="n">{word}</th><th>Reported</th></tr></thead>\n'
                       '    <tbody>\n' + "\n".join(tr(r, k) for r in got) + "\n    </tbody>\n  </table>" + tie)
        else:
            out.append(f'  <p class="note">{none}</p>')
    fetched = _day((prices.get("_meta") or {}).get("fetched"))
    listed = f" Listed as {esc(name)}." if name not in (ore, o.get("refined")) else ""
    out.append(f'  <p class="note">{"UEX snapshot fetched " + fetched + "; each" if fetched else "Each"} row carries the day UEX last '
               f'updated it.{listed}</p>\n</div>')
    return "\n".join(out)


def bp_family(rec, bp):
    """(the item a blueprint record makes, whether the record is that item's base finish). Finishes fold by
    DESIGN-CATALOG §5 rule 3; the base is the armor finish 01_01, the weapon (or magazine) with no suffix."""
    item = bp.get("item") or {}
    ent = item.get("entity") or ""
    if bp.get("category") == "FPSArmours":
        m = armor_match(item)
        if m:
            return ("armor", m["set"], m["piece"], m["model"]), m["fin"] == "01_01"
    if bp.get("category") == "FPSWeapons":
        m = WEAPON_RE.match(ent)
        if m:
            return ("weapon", m["base"], "_mag" in m["rest"]), m["rest"] in ("", "_mag")
    return ("item", rec), True


def _amount_text(amounts):
    """{unit: Decimal} -> '0.85 SCU', '3 pcs' (a count of items, such as hand-mined gems)."""
    parts = []
    for unit in sorted(amounts, key=lambda u: (u != "SCU", u)):
        n = format(amounts[unit].normalize(), "f")
        parts.append(f"{n} SCU" if unit == "SCU" else f"{n} piece{'' if n == '1' else 's'}" if unit == "count" else f"{n} {unit}".strip())
    return " + ".join(parts)


def ore_uses(ctx, ore):
    """The items whose player blueprints take the ore, finishes folded, sorted (owned, default, in a pool, no source; then
    the SCU taken, most first; then name); None when the blueprint table is missing."""
    table = ctx.optional("blueprints")
    if table is None:
        return None
    bps = table.get("blueprints") or {}
    per = {}
    for res in table["resources"].values():
        if not isinstance(res, dict) or res.get("ore") != ore:
            continue
        for u in res.get("uses") or []:
            if not isinstance(u, dict) or u.get("class") != "player" or not u.get("blueprint"):
                continue
            if not _number(u.get("amount")):
                raise BlockError(f"{shown_path(ctx.paths.blueprints)}: a use of {u.get('blueprint')} has no amount")
            d = per.setdefault(u["blueprint"], {"amounts": {}, "stats": [], "no_effect": [], "item": u.get("item") or ""})
            unit = u.get("unit") or ""
            d["amounts"][unit] = d["amounts"].get(unit, Decimal(0)) + Decimal(str(u["amount"]))   # one ore in two slots: summed
            for k in ("stats", "no_effect"):
                for s in u.get(k) or []:
                    if s not in d[k]:
                        d[k].append(s)
    fams = {}
    cat = bp_catalog(ctx)
    for rec in sorted(per):
        bp = bps.get(rec) or {}
        key, is_base = bp_family(rec, bp)
        e = cat["by_rec"].get(rec) if cat is not None and key[0] == "item" else None
        if e is not None and e.get("fam"):          # a weapon finish its record's name does not show (Atzkav "Deadeye")
            key, is_base = ("weapon", e["fam"], False), False
        name = game_text((bp.get("item") or {}).get("name") or per[rec]["item"] or rec)
        fams.setdefault(key, []).append({"rec": rec, "bp": bp, "use": per[rec], "base": is_base, "name": name})
    items = []
    owned, _probs = owned_records(ctx)               # a name that resolves to no record is the bp-owned block's to report
    for key, members in fams.items():
        base = next((m for m in members if m["base"]), None) if key[0] != "item" else members[0]
        base = base or min(members, key=lambda m: (len(m["name"]), m["name"], m["rec"]))
        rank, word, cls = min((OBTAIN.get(m["bp"].get("obtain"), (3, "Source not known", "warn")) for m in members))
        if any(m["rec"] in owned for m in members):
            rank, word, cls = -1, "Owned", "ok"
        item = base["bp"].get("item") or {}
        what = (item.get("header") or {}).get("Item Type") or ""
        if what and item.get("size") and key[0] == "item":
            what += f" · size {item['size']}"
        items.append({"name": base["name"], "what": what, "n": len(members), "amount": _amount_text(base["use"]["amounts"]),
                      "scu": base["use"]["amounts"].get("SCU", Decimal(0)), "stats": base["use"]["stats"],
                      "no_effect": base["use"]["no_effect"], "rank": rank, "word": word, "cls": cls, "key": key, "rec": base["rec"]})
    items.sort(key=lambda it: (it["rank"], -it["scu"], it["name"].casefold(), str(it["key"])))
    return items


def b_ore_uses(ctx, arg):
    """Used in: every item a player blueprint makes from the ore, finishes folded (blueprints.json, optional)."""
    ore, _o = ctx.ore(arg)
    items = ore_uses(ctx, ore)
    if items is None:
        return (f'<div class="part">\n  <h4>Used in</h4>\n  <p class="note">No blueprint table on this PC '
                f'({esc(shown_path(ctx.paths.blueprints))}; <code>python tools/gameplan_catalog.py build</code> writes it).</p>\n</div>')
    if not items:
        return f'<div class="part">\n  <h4>Used in {mark("game")}</h4>\n  <p class="note">No player blueprint in this build takes {esc(ore)}.</p>\n</div>'
    recs = sum(it["n"] for it in items)
    cat = bp_catalog(ctx)
    trs = []
    for it in items[:USES_SHOWN]:
        sub = [x for x in (it["what"], f'and {it["n"] - 1} finish{"es" if it["n"] > 2 else ""}' if it["n"] > 1 else "") if x]
        sub_html = '<span class="sub">' + esc(" · ".join(sub)) + "</span>" if sub else ""
        stats = esc(", ".join(it["stats"])) if it["stats"] else "<i>no effect</i>" if it["no_effect"] else "Nothing listed"
        chip = "chip " + it["cls"] if it["cls"] else "chip"
        e = cat["by_rec"].get(it["rec"]) if cat is not None else None
        name = esc(it["name"])
        if e is not None and ctx_has_block(ctx, "bp-group", e["group"]):     # the row links to the catalog's entry (C3)
            name = f'<a href="#{bp_anchor(it["rec"], cat["bps"][it["rec"]])}">{name}</a>'
        trs.append(f'    <tr><td><span class="cname">{name}</span>{sub_html}</td>'
                   f'<td class="n">{esc(it["amount"])}</td><td>{stats}</td><td><span class="{chip}">{it["word"]}</span></td></tr>')
    rest = len(items) - USES_SHOWN
    more = f'\n  <p class="note">{rest} more item{"s" if rest != 1 else ""} take{"" if rest != 1 else "s"} it.</p>' if rest > 0 else ""
    return (f'<div class="part">\n  <h4>Used in <span class="asof">{len(items)} item{"s" if len(items) != 1 else ""} · '
            f'{recs} blueprint{"s" if recs != 1 else ""} with finishes</span> {mark("game")}</h4>\n'
            '  <table class="mini">\n    <thead><tr><th>Blueprint</th><th class="n">Takes</th><th>Its quality moves</th><th>Source</th></tr></thead>\n'
            '    <tbody>\n' + "\n".join(trs) + "\n    </tbody>\n  </table>" + more + "\n</div>")


def b_ore_chips(ctx, arg):
    """The chips of a card's header (the lead's call, 2026-11-30): how the ore is mined, its tier, how many player
    blueprints take it. A hand chip in the header stays beside them, outside the block."""
    ore, o = ctx.ore(arg)
    chips = [f'<span class="chip acc">{MODE_WORD[mode_of(o)]}</span>']
    tier = o.get("tier") or (o.get("quality") or {}).get("tier")
    if tier:
        chips.append(f'<span class="chip">{esc(tier)}</span>')
    uses = ore_uses(ctx, ore)
    if uses is not None:
        n = sum(it["n"] for it in uses)
        chips.append(f'<span class="chip">{n} blueprint{"" if n == 1 else "s"}</span>')
    return "".join(chips)


def b_ore_index(ctx, arg):
    """One row per ore of ores.json, in the three groups by how it is mined: tier, best place, places by system, best
    refinery bonus, best sell price, how many blueprints take it, what is held."""
    ores = ctx.ref("ores")["ores"]
    cards, ids = _card_ids(ctx), ctx.tree.by_id()
    prices, table = ctx.optional("prices"), ctx.optional("blueprints")
    groups = {m: [] for m in MODE_ORDER}
    for name in sorted(ores, key=lambda n: (n.casefold(), n)):
        groups[mode_of(ores[name])].append(name)
    bodies = []
    for mode in MODE_ORDER:
        names = groups[mode]
        if not names:
            continue
        gid = f"ores-{mode}"
        label = f"{MODE_WORD[mode]} · {len(names)}"
        if gid in ids and ctx.by_hand(ids[gid]):
            label = f'<a href="#{gid}">{esc(MODE_WORD[mode])}</a> · {len(names)}'
        trs = [f'    <tr class="total"><td colspan="8">{label}</td></tr>']
        for name in names:
            o = ores[name]
            places = place_rows(ctx, name, o)
            if places:
                mk = f' {places[0]["mark"]}' if places[0]["mark"] else ""      # a place linked by name only says so here too
                best = f'{esc(places[0]["name"])}{mk}<span class="sub">{pct(places[0]["share"])} · {esc(places[0]["system"] or "–")}</span>'
            else:
                best = '<span class="sub">not in the spawn tables</span>'
            per_sys = {}
            for r in places:
                per_sys[r["system"] or "–"] = per_sys.get(r["system"] or "–", 0) + r["count"]
            systems = " · ".join(f"{s} {n}" for s, n in sorted(per_sys.items(), key=lambda kv: (SYSTEM_ORDER.get(kv[0], 9), kv[0]))) or "–"
            ys = sorted(_yields(ctx, name).items(), key=lambda kv: (-kv[1][0], kv[0]))
            if ys:
                st, (bonus, _d, _s, _k) = ys[0]
                cls = "plus" if bonus > 0 else "minus" if bonus < 0 else ""
                refinery = f'{esc(st.replace(" Station", ""))} <span class="{cls}">{_signed(bonus)}</span>'
            else:
                refinery = '<span class="sub">none listed</span>'
            sell = "–"
            if prices is not None:
                _n, rows, how = _commodity(prices, name, o)
                best_sell = max((r["sell"] for r in rows if _positive(r.get("sell"))), default=None)
                sell = _money(best_sell) if best_sell is not None else "–"
                if best_sell is not None and how == "as ore":          # the raw ore's price, labeled as the card labels it
                    sell += '<span class="sub">as ore</span>'
            bps = "–"
            if table is not None:
                uses = ore_uses(ctx, name)
                bps = str(sum(it["n"] for it in uses)) if uses else "–"
            lots = ctx.lots(name)
            read = [dec(l["scu"]) for l in lots if dec(l["scu"]) is not None]
            unread = len(lots) - len(read)
            held = "–" if not lots else (two(sum(read)) + (f" + {unread} not read" if unread else "")) if read else UNREAD
            tier = o.get("tier") or (o.get("quality") or {}).get("tier") or "–"
            link = f'<a href="#ore-{slug(name)}">{esc(name)}</a>' if slug(name) in cards else esc(name)
            trs.append(f'    <tr><td class="cname"{NOWRAP}>{link}</td><td{NOWRAP}>{esc(tier)}</td>'
                       f'<td>{best}</td><td>{esc(systems)}</td>'
                       f'<td>{refinery}</td><td class="n">{sell}</td><td class="n">{bps}</td><td class="n">{held}</td></tr>')
        bodies.append("  <tbody>\n" + "\n".join(trs) + "\n  </tbody>")
    note = [f'Places and tiers {mark("game")} unless a place is marked; refinery bonuses {mark("ref", "UEX")} or '
            f'{mark("seen", "terminal")} and prices {mark("ref", "UEX")}, each dated on the ore’s card. Sells up to: aUEC per SCU, '
            f'refined where the ore refines, else as mined. Blueprints counts every player blueprint that takes the ore, '
            f'finishes included {mark("game")}.']
    if prices is None:
        note.append(f"No price snapshot on this PC ({esc(shown_path(ctx.paths.prices))}), so no prices.")
    if table is None:
        note.append(f"No blueprint table on this PC ({esc(shown_path(ctx.paths.blueprints))}), so no blueprint counts.")
    return ('<div class="tbl"><table>\n  <thead><tr><th>Ore</th><th>Tier</th><th>Best place</th><th>Places by system</th>'
            '<th>Best refinery</th><th class="n">Sells up to</th><th class="n">Blueprints</th><th class="n">You hold, SCU</th></tr></thead>\n'
            + "\n".join(bodies) + f'\n</table></div>\n<p class="note">{" ".join(note)}</p>')


def need_text(amounts, unit, mult=None):
    """A need as the page prints it: one amount as the table stores it ("0.04 SCU", "3 pieces"), a sum of SCU to two
    decimals ("16.91 SCU"), a sum of pieces whole."""
    total = sum(amounts, Decimal(0))
    n = format(amounts[0].normalize(), "f") if len(amounts) == 1 else two(total) if unit == "SCU" else format(total.normalize(), "f")
    txt = f"{n} SCU" if unit == "SCU" else f"{n} piece{'' if n == '1' else 's'}" if unit == "count" else f"{n} {unit or ''}".strip()
    return txt + (f" ×{_fig(mult)}" if _number(mult) else "")


def recipe_needs(cat, recs, where):
    """What crafting these records takes, once per entry (a record named three times is three crafts), read from the
    blueprint table: ([{"key": the ores.json name (an item's own name when it is no ore), "unit", "amounts": [Decimal],
    "mult"}] in the order the recipes name them, [notes]). A record that is no player blueprint or lists no recipe, or a part
    with a choice of materials, stops the block, named; a recipe of several tiers is read from its first, and a note says so."""
    needs, notes = {}, []
    for i, rec in enumerate(recs):
        if rec not in cat["by_rec"]:
            raise BlockError(f"{where}[{i}]: {rec} is no player blueprint of the blueprint table")
        bp = cat["bps"][rec]
        name = game_text((bp.get("item") or {}).get("name")) or rec
        tiers = [t for t in bp.get("tiers") or [] if isinstance(t, dict)]
        if not tiers:
            raise BlockError(f"{where}[{i}]: {rec} lists no recipe")
        if len(tiers) > 1:                                  # none in 4.10.3; the catalog prints every tier
            note = f"{name} has {len(tiers)} recipe tiers; the needs are tier 1's."
            if note not in notes:
                notes.append(note)
        slots = _slots_of(tiers[0])
        choose = tiers[0].get("choose")
        if _number(choose) and choose < len(slots):         # the table's trap 1: "fill N of these M"
            note = f"{name} fills any {_fig(choose)} of its {len(slots)} parts; the needs list every part."
            if note not in notes:
                notes.append(note)
        for s in slots:
            opts = _options_of(s)
            if len(opts) != 1:
                raise BlockError(f"{where}[{i}]: the part {s.get('name') or s.get('slot') or '?'} of {rec} offers {len(opts)} "
                                 "materials; a need is read from a part with one")
            o = opts[0]
            if not _number(o.get("amount")):
                raise BlockError(f"{where}[{i}]: {rec} gives no amount for {o.get('name') or o.get('resource') or '?'}")
            key = (o.get("ore") or o.get("name") or o.get("resource") or "?", o.get("unit") or "")
            d = needs.setdefault(key, {"key": key[0], "unit": key[1], "amounts": [], "mult": None})
            d["amounts"].append(Decimal(str(o["amount"])))
            if _number(o.get("multiplier")):
                d["mult"] = o["multiplier"]
    return list(needs.values()), notes


def _recipe_materials(ctx, arg, r):
    """([{"ore", "need" (text or None), "min_quality"?}], [note html]) of one recipe of the state file: typed, or, when it
    names blueprints, read from the blueprint table, with the floors of its objective or its own materials. An objective
    whose typed need differs from the table stops the block (the table wins)."""
    typed = ctx.objective(r["objective"])["materials"] if r.get("objective") else r.get("materials") or []
    if not r.get("blueprints"):
        return [dict(m, need=(m["need_scu"] + " SCU") if "need_scu" in m else None) for m in typed], []
    cat = bp_catalog(ctx)
    if cat is None:                     # no table on this PC: the typed figures, and a line saying where the needs come from
        return ([dict(m, need=(m["need_scu"] + " SCU") if "need_scu" in m else None) for m in typed],
                [f"Its needs come from the blueprint table, which is not on this PC ({esc(shown_path(ctx.paths.blueprints))}; "
                 "<code>python tools/gameplan_catalog.py build</code> writes it)."])
    needs, notes = recipe_needs(cat, r["blueprints"], f"state.recipes.{arg}.blueprints")
    keys = [d["key"] for d in needs]
    if r.get("objective"):
        oid = r["objective"]
        scu = {d["key"]: sum(d["amounts"], Decimal(0)) for d in needs if d["unit"] == "SCU"}
        for m in typed:
            if m["ore"] not in scu:
                raise BlockError(f"state.objectives {oid}: {m['ore']} is typed with a need of {m['need_scu']} SCU, and no blueprint of "
                                 f"the recipe {arg} takes it in SCU")
            if Decimal(m["need_scu"]) != scu[m["ore"]]:
                raise BlockError(f"state.objectives {oid}: {m['ore']} is typed with a need of {m['need_scu']} SCU; the blueprints of "
                                 f"the recipe {arg} take {two(scu[m['ore']])} SCU (the table wins: change the objective's need_scu)")
        for k in scu:
            if k not in [m["ore"] for m in typed]:
                raise BlockError(f"state.objectives {oid}: the blueprints of the recipe {arg} take {k} ({two(scu[k])} SCU), "
                                 "which the objective's materials do not list")
    else:
        for i, m in enumerate(typed):
            if m["ore"] not in keys:
                raise BlockError(f"state.recipes.{arg}.materials[{i}]: {m['ore']} is no material of its blueprints ({', '.join(keys)})")
    floors = {m["ore"]: m["min_quality"] for m in typed if "min_quality" in m}
    mats = [dict({"ore": d["key"], "need": need_text(d["amounts"], d["unit"], d["mult"]), "unit": d["unit"]},
                 **({"min_quality": floors[d["key"]]} if d["key"] in floors else {})) for d in needs]
    counts = {}
    for rec in r["blueprints"]:
        counts[rec] = counts.get(rec, 0) + 1
    names = [(f"{n} × " if n > 1 else "") + esc(game_text((cat["bps"][rec].get("item") or {}).get("name")) or rec) for rec, n in counts.items()]
    said = ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]
    return mats, [f"Needs from the recipe{'s' if len(names) > 1 or len(r['blueprints']) > 1 else ''} of {said} {mark('game')}."
                  + ("" if not notes else " " + " ".join(esc(n) for n in notes))]


def b_recipe_held(ctx, arg):
    recipes = ctx.state.get("recipes") or {}
    if arg not in recipes:
        raise BlockError(f"no recipe {arg!r} in the state file")
    r = recipes[arg]
    mats, notes = _recipe_materials(ctx, arg, r)
    trs = []
    for m in mats:
        need_given = m["need"] is not None
        f = _material_figures(ctx, {"ore": m["ore"], "need_scu": "0", **({"min_quality": m["min_quality"]} if "min_quality" in m else {})})
        floor = f["floor"]
        held = (amount_of(f["used"]) if f["used"] else two(0)) + (f" at q{floor} or better" if floor else "")
        if f["below"]:
            held += f", {two(f['below'])} below"
        if f["unknown"]:
            held += f", {two(f['unknown'])} of a quality not read"
        if f["unread"]:
            held += f", {f['unread']} lot{'s' if f['unread'] > 1 else ''} not read"
        best = max((l["q"] for l in f["lots"] if l["q"] is not None), default=None)
        if f["lots"] and m.get("unit") not in (None, "SCU"):       # pieces against lots read in SCU, as Craft now says (T126 L2)
            held = f'<span class="chip warn" title="{PIECES_VS_SCU}">Check in game</span>'
        trs.append(f'    <tr><td class="cname">{esc(m["ore"])}</td><td class="n">{esc(m["need"]) if need_given else "–"}</td>'
                   f'<td class="n">{held if f["lots"] else "none"}</td><td class="n">{"q" + str(best) if best is not None else "–"}</td></tr>')
    marks = []
    for m in mats:
        for l in ctx.lots(m["ore"]):
            mk = known_mark(l["known"])
            if mk not in marks:
                marks.append(mk)
    lines = notes + ([r["note"]] if r.get("note") else []) + ([" ".join(marks)] if marks else [])
    return (f'<table class="mini">\n  <caption>{esc(r["title"])}: what you hold</caption>\n'
            '  <thead><tr><th>Material</th><th class="n">Need</th><th class="n">You hold, SCU</th><th class="n">Best lot</th></tr></thead>\n  <tbody>\n'
            + "\n".join(trs) + "\n  </tbody>\n</table>" + "".join(f'\n<p class="note">{x}</p>' for x in lines))


def _card_ids(ctx):
    """The ore names (as slugs) that have a card on the page: article.ore with id ore-<name>."""
    return {n.get("id")[4:] for n in ctx.tree.root.walk()
            if n.tag == "article" and "ore" in n.classes and n.get("id", "").startswith("ore-") and ctx.by_hand(n)}


def b_held_other(ctx, arg):
    """Every lot of an ore that has no card on the page, so that no lot is held without a place that shows it."""
    ids = _card_ids(ctx)
    lots = sorted((l for l in ctx.state["lots"] if slug(l["ore"]) not in ids),
                  key=lambda l: (l["ore"], l["q"] is None, -(l["q"] or 0)))
    if not lots:
        return '<p class="note">Every ore held has its card on this page.</p>'
    rows = []
    for l in lots:
        qtxt = f'q{l["q"]}' if l["q"] is not None else UNREAD
        note = f' <span class="sub">{l["note"]}</span>' if l.get("note") else ""
        rows.append(f'    <tr><td class="cname">{esc(l["ore"])}</td><td class="n">{qtxt}</td><td class="n">{esc(l["scu"])}</td>'
                    f'<td>{esc(l["at"])}{note} {known_mark(l["known"])}</td></tr>')
    return ('<table class="mini">\n  <thead><tr><th>Ore</th><th class="n">Quality</th><th class="n">SCU</th>'
            '<th>Where, and how it is known</th></tr></thead>\n  <tbody>\n' + "\n".join(rows) + "\n  </tbody>\n</table>")


def b_standing(ctx, arg):
    """The standing ladder of one contractor: its own ranks (state.ranks.<id>), the rung the standing sits on, the goal."""
    st = next((s for s in ctx.state.get("standing") or [] if s.get("id") == arg), None)
    if st is None:
        raise BlockError(f"no standing {arg!r} in the state file")
    ranks = (ctx.state.get("ranks") or {}).get(arg)
    if not ranks:
        raise BlockError(f"the state file has no ladder for the standing {arg!r} (state.ranks.{arg})")
    value = int(st["value"].replace(",", ""))           # a whole number: validate_state has checked it
    here = max((i for i, r in enumerate(ranks) if r["at"] <= value), default=None)
    approx = "≈" if st["known"]["kind"] == "inf" else ""
    rungs = []
    for i, r in enumerate(ranks):
        bits = [f'{r["at"]:,}']
        if i == here:
            bits.append(f"now {approx}{st['value']}")
        goal = st.get("goal_at") == r["at"]
        if goal and st.get("goal"):
            bits.append(st["goal"])
        cls = "rung" + (" here" if i == here else "") + (" goal" if goal else "")
        rungs.append(f'  <div class="{cls}" role="listitem"><b>{esc(r["name"])}</b><span class="num">{esc(" · ".join(bits))}</span></div>')
    target = f' of {esc(st["target"])}' if st.get("target") else ""
    note = f' {esc(st["note"])}' if st.get("note") else ""
    return (f'<div class="ladder" role="list" aria-label="{esc(st["who"])}: standing">\n' + "\n".join(rungs) + "\n</div>\n"
            f'<p class="note"><b>{esc(st["who"])}:</b> {approx}{esc(st["value"])}{target}.{note} {known_mark(st["known"])}</p>')


def b_methods(ctx, arg):
    ref = ctx.ref("refineries")
    yours = ctx.state["plan"].get("refine_method")
    cols = [("Careful", "High yield"), ("Normal", "Moderate yield"), ("Wasteful", "Low yield")]
    trs = []
    for speed in ("Fast", "Normal", "Slow"):
        tds = []
        for key, _ in cols:
            m = ref["methods"].get(speed + key)
            if m is None:
                tds.append("<td>–</td>")
                continue
            chip = ' <span class="chip acc">Yours</span>' if yours and m["name"] == yours else ""
            tds.append(f'<td><span class="cname">{esc(m["name"])}</span>{chip}<span class="sub">{esc(m["detail"].replace(" // ", " · "))}</span></td>')
        trs.append(f'    <tr><td class="cname">{speed}</td>{"".join(tds)}</tr>')
    return ('<div class="tbl"><table>\n  <thead><tr><th>Speed</th>' + "".join(f"<th>{t}</th>" for _, t in cols)
            + '</tr></thead>\n  <tbody>\n' + "\n".join(trs) + f'\n  </tbody>\n</table></div>\n<p class="note">{mark("game")} The nine methods and their descriptions, as the game names them.</p>')


def _card_ores(ctx):
    """The ores that have a card on the page (article.ore with id ore-<name>), in page order."""
    names = []
    ores = ctx.ref("ores")["ores"]
    by_slug = {slug(n): n for n in ores}
    for n in ctx.tree.root.walk():
        if n.tag == "article" and "ore" in n.classes and n.get("id", "").startswith("ore-"):
            name = by_slug.get(n.get("id")[4:])
            if name and name not in names:
                names.append(name)
    return names


def _distance_gm(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5 / 1e9


def plan_ores(ctx):
    """The ores the plan uses, in the order the state file names them: every objective's materials, then every
    recipe's (a recipe tied to an objective uses that objective's). A recipe that names blueprints takes its ores from the
    blueprint table, in the table's order (review T126 of T129, M1); without the table, or when a record does not read
    (its recipe-held block says why), its typed materials."""
    state, out = ctx.state, []
    for ob in state.get("objectives") or []:
        for m in ob.get("materials") or []:
            if m.get("ore") and m["ore"] not in out:
                out.append(m["ore"])
    for rid, r in (state.get("recipes") or {}).items():
        names = [m.get("ore") for m in r.get("materials") or []]
        cat = bp_catalog(ctx) if r.get("blueprints") else None
        if cat is not None:
            try:
                names = [d["key"] for d in recipe_needs(cat, r["blueprints"], f"state.recipes.{rid}.blueprints")[0]]
            except BlockError:
                pass
        for o in names:
            if o and o not in out:
                out.append(o)
    return out


def b_refineries(ctx, arg):
    """The stations with their yield bonus per ore: a column for each ore the plan uses (M7), then the whole table, an
    ore per column, folded below it."""
    ref = ctx.ref("refineries")
    every = [o for o in _card_ores(ctx) if _yields(ctx, o)]
    planned = [o for o in plan_ores(ctx) if _yields(ctx, o)]
    home = ctx.state.get("home")
    pos = {}
    if home:
        for code, loc in ctx.ref("locations")["locations"].items():
            if loc.get("place") and loc.get("pos") and loc["place"] not in pos:
                pos[loc["place"]] = (loc["pos"], loc.get("system"))
    hp = pos.get(home["place"]) if home else None
    rows = []
    for key, st in ref["stations"].items():
        gm = None
        if hp and st.get("place") in pos and pos[st["place"]][1] == hp[1]:
            gm = _distance_gm(pos[st["place"]][0], hp[0])
        rows.append((st.get("system") or "", gm if gm is not None else 1e9, st))
    rows.sort(key=lambda r: (r[0] != (hp[1] if hp else ""), r[0], r[1], r[2]["name"]))
    dates = sorted({y["date"] for st in ref["stations"].values() for ys in (st.get("yields") or {}).values() for y in ys})
    hname = esc(home["name"]) if home else ""

    def table(ores):
        trs = []
        for system, gm, st in rows:
            cells = []
            for o in ores:
                ys = (st.get("yields") or {}).get(o) or []
                y = max(ys, key=lambda y: y["date"]) if ys else None
                if y is None:
                    cells.append('<td class="n"></td>')
                else:
                    cls = "plus" if y["bonus"] > 0 else "minus" if y["bonus"] < 0 else ""
                    cells.append(f'<td class="n"><span class="{cls}" title="{esc(source_word(y.get("source", "")))} · {esc(y["date"])}">{_signed(y["bonus"])}</span></td>')
            dist = f'<td class="n">{gm:.1f}</td>' if gm is not None and gm < 1e8 else '<td class="n">–</td>'
            trs.append(f'    <tr><td class="cname"{NOWRAP}>{esc(st["name"].replace(" Station", ""))}</td><td>{esc(system)}</td>{dist}{"".join(cells)}</tr>')
        head = (f'<th>Station</th><th>System</th><th class="n">{"Gm from " + hname if home else "Gm"}</th>'
                + "".join(f'<th class="n">{esc(o)}</th>' for o in ores))
        return '<div class="tbl"><table>\n  <thead><tr>' + head + '</tr></thead>\n  <tbody>\n' + "\n".join(trs) + "\n  </tbody>\n</table></div>"
    span = ""
    if dates:
        d0, d1 = datetime.date.fromisoformat(dates[0]), datetime.date.fromisoformat(dates[-1])
        span = f"{md(d0)}" + (f" to {md(d1)}" if d1 != d0 else "")
    note = (f'<p class="note">Yield bonus in percent, the newest report per station {mark("ref", "UEX", span)}. '
            f'Distances in a straight line between the positions in the game files {mark("game")} {mark("inf", "straight line")}; '
            f'a dash is another system.</p>')
    lead = (f'<p class="note">The ores of the plan ({esc(", ".join(planned))}); every ore with a reported bonus is in the table '
            f'folded below.</p>\n' if planned else '<p class="note">The plan names no ore with a reported bonus; every ore is in the table folded below.</p>\n')
    fold = (f'<details class="fold">\n<summary><b>Every ore</b> <span class="asof">{len(every)} ores with a reported bonus</span></summary>\n'
            + table(every) + "\n</details>")
    return (lead + (table(planned) + "\n" if planned else "") + note + "\n" + fold)


def b_lookalikes(ctx, arg):
    ores = ctx.ref("ores")["ores"]
    trs = []
    for name in _card_ores(ctx):
        _rn, rock = _main_rock(ores[name], "ship")
        if not rock or not rock.get("clusters"):
            continue
        s = rock["clusters"][0]["sizes"][0]
        look = ", ".join(f'{esc(l["ore"])} <span class="sig">{l["scan"]:,}</span>' for l in s["lookalikes"]) or "none"
        trs.append(f'    <tr><td class="cname">{esc(name)}</td><td class="n">{rock["signature"]:,}</td>'
                   f'<td class="n">{s["scan"]:,}</td><td>{look}</td></tr>')
    if not trs:
        return '<p class="note">No ore with a card on this page has a ship rock.</p>'
    return ('<div class="tbl"><table>\n  <thead><tr><th>Ore</th><th class="n">One rock</th><th class="n">Smallest cluster</th>'
            '<th>Reads within 1% of it</th></tr></thead>\n  <tbody>\n' + "\n".join(trs) + "\n  </tbody>\n</table></div>\n"
            f'<p class="note">One rock {mark("game")}; a cluster as one rock times the count {mark("ref", "scan rule")}. '
            'The smallest cluster is the one the game spawns most often.</p>')


def b_controls_open(ctx, arg):
    rig = ctx.ref("rig")
    want = {"unverified": "not confirmed", "trial": "trial"}
    trs, controls = [], 0
    for r in rig.get("rows") or []:
        where = esc(r.get("where", "")) + (f' <span class="sub">{esc(r["device"])} {esc(r["label"])}</span>' if r.get("device") else "")
        items = []
        if r.get("status") in want and not r.get("jobs"):
            items.append((r.get("text", ""), r["status"], r.get("status_ref", "")))
        for j in r.get("jobs") or []:
            if j.get("status") in want:
                items.append((f'{j.get("press", "")}: {j.get("text", "")}', j["status"], j.get("status_ref", "")))
        for v in r.get("variants") or []:
            if v.get("status") in want:
                items.append((f'{v.get("mode", "").capitalize()}: {v.get("text", "")}', v["status"], v.get("status_ref", "")))
        controls += bool(items)
        for text, status, sref in items:
            trs.append(f'    <tr><td>{where}</td><td>{esc(text)}</td><td><span class="chip{" warn" if status == "trial" else ""}">{want[status]}</span></td>'
                       f'<td class="mono">{esc(sref)}</td></tr>')
    if not trs:
        return '<p class="note">Every bound control is confirmed in a ship.</p>'
    return ('<div class="tbl"><table>\n  <thead><tr><th>Control</th><th>What it does</th><th>Status</th><th>In the docs</th></tr></thead>\n  <tbody>\n'
            + "\n".join(trs) + f'\n  </tbody>\n</table></div>\n<p class="note">{len(trs)} function{"s" if len(trs) != 1 else ""} on '
            f'{controls} control{"s" if controls != 1 else ""} not yet confirmed in a ship, '
            'from the dashboard\'s rig reference (made from MOZA.xml, the project\'s CLAUDE.md and reference/ISSUES.md).</p>')


# ====================================================================== the blocks: the blueprint catalog
# Every player blueprint of gameplan/data/ref/blueprints.json (DESIGN-CATALOG.md §3 Q3, §5): four groups by kind of item, a
# subgroup each, one entry per item with its finishes listed under it (an armor set is one entry). The table's traps (its
# SCHEMA.md): a tier fills `choose` of its slots; a display name two records share never resolves to the first of them; an
# award whose contract or template is not for release or work in progress, or that generates no instance, counts as not
# released (a reading, marked worked out).
BP_GROUPS = (("armor", "Armor"), ("personal-weapons", "Personal weapons"), ("ship-components", "Ship components"),
             ("ship-weapons", "Ship weapons"))
BP_GROUP_WORD = dict(BP_GROUPS)
PIECES = ("helmet", "core", "jacket", "arms", "legs", "pants", "backpack", "undersuit", "suit", "flightsuit")
PIECE_SHOWN = {"jacket": "Core", "pants": "Legs", "flightsuit": "Flight suit"}    # the game names the Carnifex pieces Core, Legs
WEIGHTS = ("Light", "Medium", "Heavy")
ARMOR_SUB_ORDER = ("Light armor", "Medium armor", "Heavy armor")
SUB_SINGULAR = {"Light armor": "Light armor", "Medium armor": "Medium armor", "Heavy armor": "Heavy armor", "Backpacks": "Backpack",
                "Undersuits and flight suits": "Suit", "Helmets": "Helmet", "Clothing": "Clothing", "Other armor": "Armor"}
COMP_WORD = {"PowerPlant": "Power plants", "Cooler": "Coolers", "Shield": "Shields", "Radar": "Radars", "QuantumDrive": "Quantum drives",
             "WeaponMining": "Mining lasers", "TractorBeam": "Tractor beams", "DockingCollar": "Fuel nozzles", "Container": "Containers",
             "MiningModifier": "Mining modules", "SalvageModifier": "Salvage modules", "SalvageHead": "Salvage heads"}
WEAPON_KIND = {"sniper": "Sniper Rifle", "rifle": "Rifle", "smg": "SMG", "pistol": "Pistol", "shotgun": "Shotgun", "lmg": "LMG",
               "hmg": "HMG", "crossbow": "Crossbow"}
SOURCE_RANK = ("default", "contract", "event", "temporary", "gated", "pool-only", "none")     # blueprints.json `source`, best first
SOURCE_CHIP = {"default": ("Default", "ok"), "contract": ("In a pool", "go"), "event": ("Event", "go"), "temporary": ("Mission reward", "go"),
               "gated": ("Gated", "warn"), "pool-only": ("Not released", ""), "none": ("No source", "")}
SETTING_WORD = {"foot": "On foot", "ship": "In a ship", "vehicle": "In a vehicle"}
TITLE_TOKEN = {"Location": "place", "DefendLocationWrapperLocation": "place", "Location|Address": "address", "TargetName": "target",
               "TargetName|Last": "target", "Objects": "objects", "Ship": "ship", "ReputationRank": "rank", "CargoGradeToken": "cargo grade",
               "Danger": "danger"}
LADDER_SCOPE = "FactionReputationScope"       # the contractors' standard ladder: the one a standing of the state file is on
NOT_RELEASED_SHORT = "The release reading: not for release, work in progress, or no instance generated (the Pools note says more)."
NOT_RELEASED_WHY = ("A contract, handler or template marked not for release or work in progress, a contract that generates no "
                    "instance, or a temporary blueprint whose modifier is off (the table's SCHEMA.md, trap 3).")


def bp_anchor(rec, bp=None):
    """A blueprint's anchor (DESIGN-CATALOG §5 rule 2): the record without BP_CRAFT_, lower case, - for _ (the table's `id`)."""
    ident = (bp or {}).get("id")
    if not isinstance(ident, str) or not re.match(r"[a-z0-9_]+\Z", ident):
        ident = re.sub(r"[^a-z0-9_]", "", rec.lower())
        ident = ident[len("bp_craft_"):] if ident.startswith("bp_craft_") else ident
    return "bp-" + ident.replace("_", "-")


def pool_anchor(rec):
    return "pool-" + slug(rec)


def bp_group(bp):
    c = bp.get("category") or ""
    if c == "FPSArmours":
        return "armor"
    if c == "FPSWeapons":
        return "personal-weapons"
    if c.startswith("VehicleComponent"):
        return "ship-components"
    if c.startswith("VehicleWeapons"):
        return "ship-weapons"
    return None


def _first_tier(bp):
    tiers = [t for t in bp.get("tiers") or [] if isinstance(t, dict)]
    return tiers[0] if tiers else {}


def _slots_of(tier):
    return [s for s in tier.get("slots") or [] if isinstance(s, dict)]


def _options_of(slot):
    return [o for o in slot.get("options") or [] if isinstance(o, dict)]


def recipe_sig(bp):
    """Everything a recipe says, to tell whether a finish shares its item's recipe (DESIGN-CATALOG §2: they all do but two)."""
    return json.dumps([t for t in bp.get("tiers") or []], sort_keys=True)


def slot_shape(bp):
    """A recipe without its amounts and craft time: armor pieces with one shape read as one table, a piece per column."""
    t = _first_tier(bp)
    return json.dumps([len(bp.get("tiers") or []), t.get("choose"), len(_slots_of(t))]
                      + [[[(o.get("resource"), o.get("unit"), o.get("min_quality"), o.get("multiplier"), o.get("effects")) for o in _options_of(s)],
                          s.get("effects"), s.get("choose")] for s in _slots_of(t)], sort_keys=True)


def _plural(kind):
    words = kind.split()
    if not words:
        return "Others"
    if words[-1].isupper():
        return kind + "s"
    return " ".join([words[0]] + [w.lower() for w in words[1:]]) + "s"


def _words_common(names):
    """The words every name starts with and ends with: "Aril", "Aril" -> "Aril" (a name never cut inside a word)."""
    lists = [n.split() for n in names]
    pre = []
    for ws in zip(*lists):
        if len(set(ws)) != 1:
            break
        pre.append(ws[0])
    suf = []
    for ws in zip(*[list(reversed(x[len(pre):])) for x in lists]):
        if len(set(ws)) != 1:
            break
        suf.insert(0, ws[0])
    return " ".join(pre + suf)


PIECE_WORD_RE = re.compile(r"\b(?:Helmet|Core|Arms|Legs|Backpack|Undersuit)\b")


def finish_word(fin, base):
    """What a finish's name adds to its item's: "Brava Helmet Night" of "Brava Helmet" -> "Night"; "Aztalan Galena Arms" of
    "Aztalan Arms" -> "Galena" (the words both names start and end with are dropped, review T126 F6); the whole name when
    nothing is left."""
    if fin == base:
        return fin
    if base and base in fin:
        return fold(fin.replace(base, " ")) or fin
    a, b = fin.split(), base.split()
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    j = 0
    while j < min(len(a), len(b)) - i and a[-1 - j] == b[-1 - j]:
        j += 1
    return " ".join(a[i:len(a) - j]) or fin


def _set_name(names):
    if len(names) == 1:
        return names[0]
    bare = [fold(PIECE_WORD_RE.sub(" ", n)) for n in names]
    return _words_common(bare) or bare[0] or names[0]


def _armor_sub(items):
    """An armor entry's subgroup: its pieces' weight (the most pieces; a tie goes to the heavier), else backpacks, suits, helmets."""
    weights = [i.get("subtype") for i in items if i.get("subtype") in WEIGHTS and (i.get("type") or "") != "Char_Armor_Backpack"]
    if weights:
        w = max(WEIGHTS, key=lambda x: (weights.count(x), WEIGHTS.index(x)))
        return f"{w} armor"
    types = {(i.get("type") or "") for i in items}
    if types == {"Char_Armor_Backpack"}:
        return "Backpacks"
    if "Char_Armor_Undersuit" in types:
        return "Undersuits and flight suits"
    if types == {"Char_Armor_Helmet"}:
        return "Helmets"
    if any(t.startswith("Char_Clothing") for t in types):
        return "Clothing"
    return "Other armor"


def _maker(item):
    m = item.get("manufacturer") or {}
    return (m.get("name") or m.get("code") or "") if isinstance(m, dict) else ""


def _item_type(item):
    return (item.get("header") or {}).get("Item Type") or ""


def _best_source(bps, recs):
    words = [bps[r].get("source") or {"default": "default", "pool": "pool-only", "none": "none"}.get(bps[r].get("obtain"), "none") for r in recs]
    return min(words, key=lambda w: SOURCE_RANK.index(w) if w in SOURCE_RANK else len(SOURCE_RANK))


def make_catalog(table):
    """The catalog's entries from the blueprint table: {"groups": {group: [(subgroup, [entry])]}, "by_rec": {record: entry},
    "hidden": {class: count}, ...}. An entry: kind (set, weapon, item), id (its anchor), name, group, sub, what, keys (the
    records whose recipes it prints: a set's pieces, a weapon and its magazine), members (every record, finishes included),
    finishes [(record, base record, word)], own (finishes whose recipe differs from their item's), pieces {record: piece word}."""
    bps = table.get("blueprints")
    if not isinstance(bps, dict):
        raise BlockError("the blueprint table holds no 'blueprints' map")
    hidden, player = {}, {}
    for rec in sorted(bps):
        bp = bps[rec]
        if not isinstance(bp, dict):
            raise BlockError(f"the blueprint table: {rec} is not an object")
        g = bp_group(bp)
        if bp.get("class") != "player" or g is None or not isinstance(bp.get("item"), dict):
            key = bp.get("class") if bp.get("class") != "player" else "player with no group"
            hidden[key or "no class"] = hidden.get(key or "no class", 0) + 1
            continue
        player[rec] = g
    name = {rec: (game_text(bps[rec]["item"].get("name")) or rec) for rec in player}
    sets, weapons, singles = {}, {}, []
    for rec, g in player.items():
        ent = bps[rec]["item"].get("entity") or ""
        m = armor_match(bps[rec]["item"]) if g == "armor" else WEAPON_RE.match(ent) if g == "personal-weapons" else None
        if m and g == "armor":
            sets.setdefault((m["set"], m["model"]), {}).setdefault(m["piece"], []).append((rec, m["fin"] == "01_01"))
        elif m:
            weapons.setdefault(m["base"], []).append((rec, m["rest"]))
        else:
            singles.append(rec)
    # A personal weapon whose record has no _NN ("lbco_sniper_energy_imp01", the Atzkav "Deadeye") is a finish of the one
    # weapon whose record has its stem and whose base shares its recipe (review T126, F3); else it stays its own entry.
    for rec in [r for r in singles if player[r] == "personal-weapons"]:
        stem = (bps[rec]["item"].get("entity") or "").rsplit("_", 1)[0]
        hits = [f for f, recs in weapons.items() if re.fullmatch(re.escape(stem) + r"_[0-9]{2}", f)
                and any(rest == "" and recipe_sig(bps[r]) == recipe_sig(bps[rec]) for r, rest in recs)]
        if len(hits) == 1:
            weapons[hits[0]].append((rec, "_" + (bps[rec]["item"].get("entity") or "").rsplit("_", 1)[-1]))
            singles.remove(rec)

    def base_of(cands):            # (record, is the base finish) -> the base: the finish 01_01, else the shortest name
        bases = [r for r, b in cands if b]
        return bases[0] if bases else min((r for r, _b in cands), key=lambda r: (len(name[r]), name[r], r))

    def fins(cands, base):
        out, own = [], []
        for r, _b in sorted(cands, key=lambda x: (name[x[0]].casefold(), x[0])):
            if r == base:
                continue
            out.append((r, base, finish_word(name[r], name[base])))
            if recipe_sig(bps[r]) != recipe_sig(bps[base]):
                own.append(r)
        return out, own

    entries = []
    for (set_key, model), pieces in sets.items():
        order = sorted(pieces, key=lambda p: (PIECES.index(p) if p in PIECES else len(PIECES), p))
        keys, finishes, own, piece_of = [], [], [], {}
        for p in order:
            base = base_of(pieces[p])
            keys.append(base)
            f, o = fins(pieces[p], base)
            finishes += f
            own += o
            for r, _b in pieces[p]:
                piece_of[r] = PIECE_SHOWN.get(p, p.capitalize())
        items = [bps[r]["item"] for r in keys]
        sub = _armor_sub(items)
        n = len(keys)
        what = [f"{SUB_SINGULAR.get(sub, 'Armor')} set" if n > 1 else SUB_SINGULAR.get(sub, "Armor"), f"{n} piece{'' if n == 1 else 's'}", _maker(items[0])]
        entries.append({"kind": "set", "id": f"bp-set-{slug(set_key)}-{model}", "name": _set_name([name[r] for r in keys]), "group": "armor",
                        "sub": sub, "what": " · ".join(x for x in what if x), "keys": keys, "finishes": finishes, "own": own,
                        "members": [r for p in order for r, _b in pieces[p]], "pieces": piece_of})
    for fam, recs in weapons.items():
        guns = [(r, rest == "") for r, rest in recs if "_mag" not in rest]
        mags = [(r, rest == "_mag") for r, rest in recs if "_mag" in rest]
        keys, finishes, own = [], [], []
        for cands in (guns, mags):
            if cands:
                base = base_of(cands)
                keys.append(base)
                f, o = fins(cands, base)
                finishes += f
                own += o
        item = bps[keys[0]]["item"]
        kind = _item_type(item) if guns else ""
        sub = _plural(kind or WEAPON_KIND.get(fam.split("_")[1], "")) if guns else "Magazines and batteries"
        size = item.get("size")
        what = [kind, f"size {size}" if _number(size) else "", _maker(item)]
        entries.append({"kind": "weapon", "id": f"bp-{slug(fam)}-e", "name": name[keys[0]], "group": "personal-weapons", "sub": sub,
                        "what": " · ".join(x for x in what if x), "keys": keys, "finishes": finishes, "own": own,
                        "members": [r for r, _x in guns + mags], "pieces": {}, "fam": fam})
    for rec in singles:
        g, item = player[rec], bps[rec]["item"]
        size, kind = item.get("size"), _item_type(item)
        if g == "ship-components":
            sub = COMP_WORD.get(item.get("type")) or (_plural(kind) if kind else "Other components")
            what = [f"size {size}" if _number(size) else "", f"grade {item['header']['Grade']}" if (item.get("header") or {}).get("Grade") else "",
                    (item.get("header") or {}).get("Class") or "", _maker(item)]
        elif g == "ship-weapons":
            sub = f"Size {size}" if _number(size) else "Size not read"
            what = [kind, _maker(item)]
        elif g == "armor":
            sub = _armor_sub([item])
            what = [kind, _maker(item)]
        else:
            sub = _plural(kind) if kind else "Other weapons"
            what = [kind, f"size {size}" if _number(size) else "", _maker(item)]
        entries.append({"kind": "item", "id": bp_anchor(rec, bps[rec]) + "-e", "name": name[rec], "group": g, "sub": sub,
                        "what": " · ".join(str(x) for x in what if x), "keys": [rec], "finishes": [], "own": [], "members": [rec], "pieces": {}})
    groups = {g: {} for g, _w in BP_GROUPS}
    by_rec = {}
    for e in sorted(entries, key=lambda e: (e["name"].casefold(), e["name"], e["id"])):
        groups[e["group"]].setdefault(e["sub"], []).append(e)
        for r in e["members"]:
            by_rec[r] = e

    def sub_key(g, s):
        if g == "armor":
            return (ARMOR_SUB_ORDER.index(s) if s in ARMOR_SUB_ORDER else len(ARMOR_SUB_ORDER), s)
        if g == "ship-weapons":
            m = re.match(r"Size ([0-9]+)\Z", s)
            return (int(m.group(1)) if m else 99, s)
        return (0, s.casefold())
    return {"table": table, "bps": bps, "groups": {g: [(s, groups[g][s]) for s in sorted(groups[g], key=lambda s: sub_key(g, s))] for g in groups},
            "by_rec": by_rec, "hidden": hidden, "player": len(player)}


def bp_catalog(ctx):
    """The catalog, worked out once per build; None when the blueprint table is not on this PC."""
    if "catalog" not in ctx._refs:
        table = ctx.optional("blueprints")
        ctx._refs["catalog"] = None if table is None else make_catalog(table)
    return ctx._refs["catalog"]


def owned_records(ctx):
    """({record: state entry} for the owned list of the state file, [problems]). A name resolves through the table's names
    index; one that two records share resolves only through the entry's `record` (the table's trap 2), never to the first."""
    if "owned" in ctx._refs:
        return ctx._refs["owned"]
    cat = bp_catalog(ctx)
    owned, probs = {}, []
    if cat is not None:
        names = cat["table"].get("names") or {}
        for i, b in enumerate(ctx.state.get("blueprints") or []):
            where = f"state.blueprints[{i}] ({b['name']!r})"
            recs = [r for r in ((names.get(b["name"]) or {}).get("records") or []) if isinstance(r, str)]
            if b.get("record"):
                rec = b["record"]
                if rec not in cat["by_rec"]:
                    probs.append(f"{where}: its record {rec} is no player blueprint of the table")
                    continue
                if recs and rec not in recs:
                    probs.append(f"{where}: its record {rec} is not one of the records with that name ({', '.join(recs)})")
                    continue
                if not recs and (cat["bps"][rec].get("item") or {}).get("name") != b["name"]:
                    probs.append(f"{where}: its record {rec} makes {(cat['bps'][rec].get('item') or {}).get('name')!r}")
                    continue
            elif len(recs) == 1:
                rec = recs[0]
            elif recs:
                probs.append(f"{where}: the name matches {len(recs)} records ({', '.join(recs)}); the game's text cannot tell them apart, "
                             "so name the one you own in its `record`")
                continue
            else:
                probs.append(f"{where}: no blueprint of the table has that name (a name made from a record, or a typing slip: give its `record`)")
                continue
            if rec not in cat["by_rec"]:
                probs.append(f"{where}: {rec} is not a player blueprint of the catalog")
                continue
            if rec in owned:
                probs.append(f"{where}: {rec} is owned twice in the state file")
                continue
            owned[rec] = b
    ctx._refs["owned"] = (owned, probs)
    return owned, probs


def _received(b):
    """'Nov 24 5:34 PM' (US Pacific time, the user's, review T126 F4) for an owned blueprint, or "not read". The state file
    keeps the time as the log stamps it (UTC)."""
    if not b.get("received"):
        return UNREAD
    t = pacific(datetime.datetime.fromisoformat(b["received"]))
    return f"{md(t)} {clock(t)}"


def _year_mark(b):
    """A worked-out mark for an owned blueprint whose `received` holds a part not read (its `received_note` says which)."""
    return " " + mark_titled("inf", b["received_note"], "year") if b.get("received_note") else ""


def _fig(v):
    """A figure as the table stores it, without float noise: 0.8, 1, 1.15; "not read" when it is no number."""
    if not _number(v):
        return UNREAD
    return f"{round(float(v), 6):g}".replace("-", "−")


def _step(v):
    if not _number(v):
        return UNREAD
    r = round(float(v), 6)
    return (f"{r:+g}" if r else "0").replace("-", "−")


def effect_text(e):
    """'Integrity ×0.8 at q0 → ×1 at q500 → ×1.2 at q1000', 'Power Pips −1 at q0–399, 0 at q400–899, +1 at q900–1000'; None
    for a modifier listed with a null range, which has no effect (the table's Effect)."""
    rs = e.get("ranges")
    if not isinstance(rs, list) or not rs:
        return None
    parts, chain, last = [], [], None
    for r in rs:
        r = r if isinstance(r, dict) else {}
        kind, q0, q1 = r.get("kind"), r.get("q0"), r.get("q1")
        if kind == "linear":
            m0, m1 = r.get("m0"), r.get("m1")
            joined = last is not None and _number(q0) and _number(last[0]) and 0 <= q0 - last[0] <= 1 and last[1] == m0
            if not joined:
                chain.append(f"×{_fig(m0)} at q{_fig(q0)}")
            chain.append(f"×{_fig(m1)} at q{_fig(q1)}")
            last = (q1, m1)
            continue
        if chain:
            parts.append(" → ".join(chain))
            chain = []
        last = None
        if kind == "additive":
            a0, a1 = r.get("a0"), r.get("a1")
            parts.append(f"{_step(a0)} at q{_fig(q0)}–{_fig(q1)}" if a0 == a1 else f"{_step(a0)} at q{_fig(q0)} → {_step(a1)} at q{_fig(q1)}")
        else:
            parts.append(f"a range of a kind the page does not read ({kind})")
    if chain:
        parts.append(" → ".join(chain))
    return f"{e.get('label') or e.get('stat') or '?'} " + ", ".join(parts)


def effects_html(effects):
    said, none = [], []
    for e in effects:
        if isinstance(e, dict):
            t = effect_text(e)
            if t:
                said.append(esc(t))
            else:
                none.append(e.get("label") or e.get("stat") or "?")
    if not said and not none:
        return "<i>Nothing listed</i>"
    return "; ".join(said + ([f"<i>{esc(', '.join(none))}: no effect</i>"] if none else []))


def craft_time(s):
    if not _number(s):
        return UNREAD
    h, rest = divmod(int(round(s)), 3600)
    m, sec = divmod(rest, 60)
    return " ".join(x for x in (f"{h} h" if h else "", f"{m} min" if m else "", f"{sec} s" if sec else "") if x) or "0 s"


def option_amount(o):
    a = o.get("amount")
    if not _number(a):
        return UNREAD
    n = format(Decimal(str(a)).normalize(), "f")
    unit = o.get("unit")
    txt = f"{n} SCU" if unit == "SCU" else f"{n} piece{'' if n == '1' else 's'}" if unit == "count" else f"{n} {unit or ''}".strip()
    if _number(o.get("multiplier")):
        txt += f" ×{_fig(o['multiplier'])}"
    return txt


def material_html(o, cards):
    name = o.get("name") or o.get("resource") or "?"
    ore = o.get("ore")
    out = f'<a href="#ore-{slug(ore)}">{esc(name)}</a>' if isinstance(ore, str) and slug(ore) in cards else esc(name)
    if _number(o.get("min_quality")) and o["min_quality"] > 1:
        out += f' <span class="sub">q{_fig(o["min_quality"])} or better</span>'
    return out


def recipe_rows(bp, cards):
    """[(tier index, choose note, [row html])] of one recipe: a row per option of every slot."""
    out = []
    for ti, t in enumerate(x for x in bp.get("tiers") or [] if isinstance(x, dict)):
        slots, rows = _slots_of(t), []
        for s in slots:
            opts = _options_of(s)
            for o in opts or [{}]:
                part = esc(s.get("name") or s.get("slot") or "?") + (f' <span class="sub">one of {len(opts)}</span>' if len(opts) > 1 else "")
                rows.append((part, material_html(o, cards) if o else UNREAD, option_amount(o) if o else UNREAD,
                             effects_html((s.get("effects") or []) + (o.get("effects") or []))))
        choose = t.get("choose")
        note = f"Any {choose} of these {len(slots)} parts." if _number(choose) and choose < len(slots) else ""
        out.append((ti, t, note, rows))
    return out


RECIPE_HEAD = '<thead><tr><th>Part</th><th>Material</th><th class="n">Amount</th><th>What its quality changes</th></tr></thead>'


def piece_html(rec, bp, cards, extra=""):
    tiers = recipe_rows(bp, cards)
    out = [f'<div class="piece" id="{bp_anchor(rec, bp)}">']
    name = game_text((bp.get("item") or {}).get("name")) or rec
    first = tiers[0][1] if tiers else {}
    out.append(f'<h5>{esc(name)} <small>{craft_time(first.get("craft_s"))}{extra}</small></h5>')
    if not tiers:
        out.append(f'<p class="note">The record lists no recipe. {mark("game")}</p>')
    for ti, t, note, rows in tiers:
        if len(tiers) > 1:
            out.append(f'<p class="note">Tier {ti + 1}, {craft_time(t.get("craft_s"))}</p>')
        if note:
            out.append(f'<p class="note">{note}</p>')
        out.append(f'<table class="mini recipe">{RECIPE_HEAD}<tbody>'
                   + "".join(f'<tr><td>{p}</td><td>{m}</td><td class="n">{a}</td><td>{fx}</td></tr>' for p, m, a, fx in rows)
                   + "</tbody></table>")
    out.append("</div>")
    return "\n".join(out)


def set_table_html(cat, e, cards):
    """An armor set whose pieces share their slots (by material and effect, not by name): one table, a piece per column."""
    bps = cat["bps"]
    keys = e["keys"]
    tiers = [recipe_rows(bps[r], cards)[0] for r in keys]
    heads = "".join(f'<th class="n" id="{bp_anchor(r, bps[r])}">{esc(e["pieces"].get(r, ""))}</th>' for r in keys)
    rows = []
    for i, (part, mat, _a, fx) in enumerate(tiers[0][3]):
        cells = "".join(f'<td class="n">{t[3][i][2]}</td>' for t in tiers)
        rows.append(f'<tr><td>{part}</td><td>{mat}</td>{cells}<td>{fx}</td></tr>')
    times = "".join(f'<td class="n">{craft_time(t[1].get("craft_s"))}</td>' for t in tiers)
    rows.append(f'<tr class="total"><td colspan="2">Craft time</td>{times}<td></td></tr>')
    note = f'<p class="note">{tiers[0][2]}</p>\n' if tiers[0][2] else ""
    return (note + f'<table class="mini recipe"><thead><tr><th>Part</th><th>Material</th>{heads}<th>What its quality changes</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>')


def contract_title(t):
    """A board title with its ~mission() tokens as words: "Defend ~mission(Location)" -> "Defend [place]"."""
    def tok(m):
        key = m.group(1)
        if key in TITLE_TOKEN:
            return f"[{TITLE_TOKEN[key]}]"
        return "[" + re.sub(r"(?<=[a-z])(?=[A-Z])", " ", key.split("|")[-1]).lower() + "]"
    return game_text(re.sub(r"~mission\(([^)]*)\)", tok, t))          # "Need Resource for Research\n": the game's line break


def award_released(a):
    """The release reading (the table's SCHEMA.md, trap 3): not a game fact; an SCMDB award counts as released."""
    if a.get("src") == "ref":
        return True
    if a.get("kind") == "event_tier":
        return bool((a.get("fed_by") or {}).get("released"))
    if any(a.get(f) for f in ("not_for_release", "work_in_progress", "template_not_for_release", "template_work_in_progress")):
        return False
    if a.get("max_instances") == 0:
        return False
    return not (a.get("kind") == "temporary" and a.get("enabled") is False)


def award_closed(a):
    """The scenarios an award waits on that are closed in the files ([] when none)."""
    if a.get("kind") == "event_tier":
        fb = a.get("fed_by") or {}
        return [s.get("name") or s.get("scenario") or "?" for s in fb.get("scenarios") or [] if isinstance(s, dict) and s.get("enabled") is False] \
            if not fb.get("ungated") else []
    return [s.get("name") or s.get("scenario") or "?" for s in a.get("scenarios") or [] if isinstance(s, dict) and s.get("enabled") is False]


def _ref_day(ref):
    """The day an SCMDB award was fetched, from its `ref` ("SCMDB 4.10.3-live.1, fetched 2026-11-30"); '' when not given."""
    m = re.search(r"fetched ([0-9]{4}-[0-9]{2}-[0-9]{2})", ref or "")
    return _day(m.group(1)) if m else ""


def scope_ladders(ctx):
    """{scope: the rank values the table names on it, sorted}: from every award's standing band and every reputation
    requirement (worked out: a ladder's ranks are those the table names; on the contractors' ladder that is all seven)."""
    if "ladders" not in ctx._refs:
        cat, got = bp_catalog(ctx), {}

        def add(scope, *ends):
            for r in ends:
                if isinstance(r, dict) and _number(r.get("value")):
                    got.setdefault(scope, set()).add(int(r["value"]))
        for pool in ((cat or {}).get("table") or {}).get("pools", {}).values():
            for a in (pool.get("awards") or []) if isinstance(pool, dict) else []:
                if not isinstance(a, dict):
                    continue
                st = a.get("standing") if isinstance(a.get("standing"), dict) else {}
                add(a.get("scope"), st.get("min"), st.get("max"))
                reqs = list(a.get("requires") or []) + [q for v in a.get("variants") or [] if isinstance(v, dict) for q in v.get("requires") or []]
                for q in reqs:
                    if isinstance(q, dict) and q.get("kind") == "reputation":
                        add(q.get("scope"), q.get("min"), q.get("max"))
        ctx._refs["ladders"] = {k: sorted(v) for k, v in got.items()}
    return ctx._refs["ladders"]


BAND_WHY = ("A band such as Neutral to Jr. Contractor is read as reaching to the end of its top rank: you are past it once you "
            "reach the next rank (a band of one rank, as many are, would otherwise be a single point). The ranks of a ladder "
            "are the ones the table names on it.")


def award_distance(ctx, a):
    """(rank text, chip word, chip class): the rank band the contract needs from the table (its `standing` min and max), and
    how far the standing of the state file is from it (worked out). Only the standard contractor ladder is compared with a
    standing of the state file. A band reaches to the end of its top rank (BAND_WHY); one whose top is its ladder's top, or
    that names none, is open above (review T126, F2)."""
    st = a.get("standing") if isinstance(a.get("standing"), dict) else {}
    mn = st.get("min") if isinstance(st.get("min"), dict) else None
    if mn is None or not _number(mn.get("value")):
        return "no rank named", "", ""
    need = int(mn["value"])
    mx = st.get("max") if isinstance(st.get("max"), dict) and _number(st["max"].get("value")) else None
    ladder = scope_ladders(ctx).get(a.get("scope") or LADDER_SCOPE, [])
    top = int(mx["value"]) if mx is not None else None
    past_at = next((v for v in ladder if v > top), None) if top is not None else None    # None: the band is open above

    def named(r):
        return f'{r.get("name") or r.get("rank") or "a rank"} ({int(r["value"]):,})'
    rank = named(mn) if past_at is None else f"{named(mn)}, that rank only" if top == need else f"{named(mn)} to {named(mx)}"
    you = None
    if a.get("scope") in (LADDER_SCOPE, None):
        you = next((s for s in ctx.state.get("standing") or [] if s.get("who") == a.get("giver")), None)
    if you is not None:
        v = int(you["value"].replace(",", ""))
        if v < need:
            return rank, f"Needs {need - v:,} more", ""
        return (rank, "Past this band", "warn") if past_at is not None and v >= past_at else (rank, "Reached", "ok")
    if need == 0 and past_at is None:
        return rank, "Neutral: open to anyone", "ok"
    return rank, "Standing not tracked", "warn"


def pool_rows(ctx, pool_rec, pool):
    """(list items, released count, left out count, (whether a row says how far you are, the standings it was compared
    with)) for one pool's awards: contracts
    grouped by giver, legal before illegal,
    easiest rank first; records of one board title, rank and setting counted as variants; awards not released counted."""
    cache = ctx._refs.setdefault("pool-rows", {})
    if pool_rec in cache:
        return cache[pool_rec]
    contracts = ctx.ref("contracts").get("contracts") or {}
    groups, left, released, used = {}, 0, 0, set()
    for a in pool.get("awards") or []:
        if not isinstance(a, dict):
            continue
        if not award_released(a):
            left += 1
            continue
        released += 1
        kind, closed = a.get("kind"), award_closed(a)
        word = cls = setting = mk = ""
        giver = award_giver(a)
        if kind == "event_tier":
            pts = a.get("min_points")
            title = f"Event points, tier {a.get('tier', '?')}"
            need_txt = f"from {pts:,} points" if _number(pts) else "the points not read"
        else:
            raw = a.get("title")
            title = contract_title(raw) if isinstance(raw, str) and raw.strip() else ""
            rank, word, cls = award_distance(ctx, a)
            if word in ("Reached", "Past this band") or word.startswith("Needs "):
                used.update(s["id"] for s in ctx.state.get("standing") or [] if s.get("who") == giver and s.get("id"))
            need_txt = "no rank named" if rank == "no rank named" else f"needs {rank}"
            if a.get("src") == "ref":
                sn = a.get("standing") or {}
                need_txt = f'needs {sn.get("name")} ({sn["value"]:,})' if isinstance(sn, dict) and _number(sn.get("value")) else "the rank not read"
                mk = mark("ref", "SCMDB", _ref_day(a.get("ref")))
            # the setting where the contract table settles it, else the contract's kind there (hauling, delivery...), else
            # nothing (the lead's call on review T126 F6: no "Setting not settled" chip)
            c = contracts.get(a.get("contract")) or {}
            kind_word = c.get("kind") if isinstance(c.get("kind"), str) and c.get("kind") not in ("", "unknown") else ""
            setting = SETTING_WORD.get(c.get("setting")) or kind_word.capitalize()
            if kind == "temporary":
                need_txt = ("" if rank == "no rank named" else need_txt + ", ") + "a blueprint for that mission only"
        g = groups.setdefault((a.get("illegal") is True, giver), {})
        shape = "event" if kind == "event_tier" else "title" if title else "code"
        key = (title or a.get("contract") or "?", need_txt, word, cls, setting, tuple(closed), mk, shape)
        row = g.setdefault(key, {"n": 0, "systems": set(), "need": 0})
        row["n"] += 1
        row["systems"].update(s for s in a.get("systems") or [] if isinstance(s, str))
        mn = ((a.get("standing") or {}).get("min") or {}) if isinstance(a.get("standing"), dict) else {}
        row["need"] = mn.get("value") if _number(mn.get("value")) else 0        # an event's points are no rank: sorted as open
    items, ranked = [], False
    order = sorted(groups.items(), key=lambda kv: (kv[0][0], min(r["need"] for r in kv[1].values()), kv[0][1].casefold()))
    givers = list(dict.fromkeys(g for (_illegal, g), _rows in order))
    for (illegal, giver), rows in order:
        items.append(f'<li class="giver"><b>{esc(giver)}</b>' + (' <span class="chip bad">Illegal</span>' if illegal else "")
                     + rejected_chip(ctx, giver) + "</li>")
        for key, r in sorted(rows.items(), key=lambda kv: (kv[1]["need"], kv[0][0].casefold(), kv[0][4])):
            title, need_txt, word, cls, setting, closed, mk, shape = key
            name = {"title": f"“{esc(title)}”", "code": f"<code>{esc(title)}</code>", "event": esc(title)}[shape]
            systems = sorted(r["systems"], key=lambda s: (SYSTEM_ORDER.get(s, 9), s))
            bits = [name, esc(need_txt)]
            if systems:
                bits.append(esc(", ".join(systems)))
            if shape != "event":
                bits.append(f'{r["n"]} variant{"" if r["n"] == 1 else "s"}')
            ranked = ranked or bool(word)
            chips = []
            if word:
                chips.append(f'<span class="chip{" " + cls if cls else ""}">{esc(word)}</span>')
            if setting:
                chips.append(f'<span class="chip">{esc(setting)}</span>')
            if illegal:
                chips.append('<span class="chip bad">Illegal</span>')
            if closed:
                chips.append(f'<span class="chip warn" title="{esc(", ".join(closed))}">Waits on a closed scenario</span>')
            items.append(f'<li>{" · ".join(bits)} {" ".join(chips)}{" " + mk if mk else ""}</li>')
    if not pool.get("awards"):
        items.append(f'<li>No contract, event or mission in this build awards this pool {mark("game")}</li>')
    elif not released:
        items.append(f'<li>Nothing released in this build awards this pool {mark_titled("inf", NOT_RELEASED_SHORT)}</li>')
    if left:
        items.append(f'<li class="leftout">{left} more award{"" if left == 1 else "s"} in the files count{"s" if left == 1 else ""} as not released '
                     f'and {"is" if left == 1 else "are"} left out {mark_titled("inf", NOT_RELEASED_SHORT)}</li>')
    cache[pool_rec] = (items, released, left, (ranked, tuple(sorted(used))), givers)
    return cache[pool_rec]


def _is_default(bp):
    return bool(bp.get("default") or bp.get("obtain") == "default")


def _finish_parts(cat, e, recs, span=None):
    """The finishes `recs` of an entry as words: an armor set's grouped by finish, each piece named ("Night (Helmet, Core)");
    a one-piece set's by its finish word ("WhiteHot"); a weapon's or an item's by name. `span(record, text)` writes one."""
    bps, span = cat["bps"], span or (lambda _r, text: esc(text))
    word = {r: w for r, _b, w in e["finishes"]}
    if e["kind"] == "set" and len(e["keys"]) > 1:
        words = {}
        for r in recs:
            words.setdefault(word[r], []).append(r)
        return [f'{esc(w)} (' + ", ".join(span(r, e["pieces"].get(r, "")) for r in rs) + ")"
                for w, rs in sorted(words.items(), key=lambda kv: kv[0].casefold())]
    if e["kind"] == "set":
        return [span(r, word[r]) for r in recs]
    return [span(r, game_text(bps[r]["item"].get("name")) or r) for r in recs]


def _key_name(cat, e, rec):
    """How one of an entry's own records is named in a line: an armor piece by its piece, else by its name."""
    return (e["pieces"].get(rec) if len(e["keys"]) > 1 else "") or game_text(cat["bps"][rec]["item"].get("name")) or rec


def how_to_get(ctx, cat, e):
    """How to get it, from every record of the entry, its finishes included (review T126, F1): a line per pool that holds
    the item or a finish, saying which it gives, then the item's records no pool holds, then one line for the finishes no
    pool holds."""
    bps, pools = cat["bps"], cat["table"].get("pools") or {}
    fins = [r for r, _b, _w in e["finishes"]]
    order, holds = [], {}
    for rec in e["keys"] + fins:
        for p in bps[rec].get("pools") or []:
            pr = p.get("pool") if isinstance(p, dict) else None
            if pr is None:
                continue
            if pr not in holds:
                order.append(pr)
                holds[pr] = []
            if rec not in holds[pr]:
                holds[pr].append(rec)
    out, tracked, used = [], False, set()
    have_pools = ctx_has_block(ctx, "bp-pools")
    for pr in order:
        pool = pools.get(pr) if isinstance(pools.get(pr), dict) else {}
        size = pool.get("pool_size") if _number(pool.get("pool_size")) else len(pool.get("blueprints") or [])
        kb = [r for r in e["keys"] if r in holds[pr]]
        fb = [r for r in fins if r in holds[pr]]
        parts = []
        if kb and (len(kb) != len(e["keys"]) or fb):
            parts.append(", ".join(esc(_key_name(cat, e, r)) for r in kb))
        if fb:
            parts.append(f'the finish{"es" if len(fb) > 1 else ""} ' + ", ".join(_finish_parts(cat, e, fb)))
        which = " (" + "; ".join(parts) + ")" if parts else ""
        code = f"<code>{esc(pr)}</code>"
        link = f'<a href="#{pool_anchor(pr)}">{code}</a>' if have_pools and pr in pools else code
        items, _released, _left, (ranked, ids), _givers = pool_rows(ctx, pr, pool)
        tracked = tracked or ranked
        used.update(ids)
        one = f"The only blueprint in the pool {link}" if size == 1 else f"One of {size} in the pool {link}"
        out.append(f'<p>{one}{which}, which these award {mark("game")}:</p>\n<ul>\n' + "\n".join(items) + "\n</ul>")
    loose = [r for r in e["keys"] if not bps[r].get("pools")]
    alike = len({_is_default(bps[r]) for r in loose}) == 1
    for rec in (loose[:1] if not order and alike else loose):      # one line when the item is in no pool and no finish is either
        who = esc(_key_name(cat, e, rec)) + ": " if order else ""
        if _is_default(bps[rec]):
            out.append(f'<p>{who}A default blueprint: every player has it. {mark("game")}</p>')
        else:
            out.append(f'<p>{who}<span class="chip">No source</span> No pool in this build holds it, and it is not a default blueprint. {mark("game")}</p>')
    for dflt in (True, False):
        lf = [r for r in fins if not bps[r].get("pools") and _is_default(bps[r]) == dflt]
        if lf:
            s = "s" if len(lf) > 1 else ""
            what = (f"Default blueprint{s}, which every player has: the finish{'es' if s else ''} " if dflt else
                    f'<span class="chip">No source</span> No pool in this build holds the finish{"es" if s else ""} ')
            tail = "" if dflt else (", and none is a default blueprint" if s else ", and it is not a default blueprint")
            sep = "; " if e["kind"] == "set" and len(e["keys"]) > 1 else ", "      # a set's groups hold commas of their own
            out.append(f'<p>{what}{sep.join(_finish_parts(cat, e, lf))}{tail}. {mark("game")}</p>')
    if tracked:
        you = [s for s in ctx.state.get("standing") or [] if s.get("id") in used]
        marks = " ".join(dict.fromkeys(f'{esc(s["who"])} {esc(s["value"])} {known_mark(s["known"])}' for s in you))
        out.append(f'<p class="note">Ranks and variants {mark("game")}; how far you are from a rank {mark_titled("inf", BAND_WHY)}'
                   + (f", from your standing in the state file: {marks}" if marks else "") + ".</p>")
    return '<h5>How to get it</h5>\n<div class="howget">\n' + "\n".join(out) + "\n</div>"


def ctx_has_block(ctx, name, arg=None):
    """Whether the page holds a block (its markers are written by hand, so a block may read them)."""
    key = "block-names"
    if key not in ctx._refs:
        ctx._refs[key] = {(b[0], b[1]) for b in find_blocks(ctx.tree.text)[0]}
    return (name, arg) in ctx._refs[key]


def _owned_line(cat, e, owned):
    bits = []
    for rec in e["members"]:
        b = owned.get(rec)
        if b is None:
            continue
        frm = f", {esc(b['from'])}" if b.get("from") else ""
        bits.append(f'{esc(game_text(cat["bps"][rec]["item"].get("name")) or rec)} (received {_received(b)}{frm}) {known_mark(b["known"])}'
                    + _year_mark(b))
    return f'<p class="note">You own: {"; ".join(bits)}.</p>' if bits else ""


def _finishes_line(cat, e):
    if not e["finishes"]:
        return ""
    bps = cat["bps"]

    def span(r, text):                        # a finish with a recipe of its own has its anchor on its own table, above
        return esc(text) if r in e["own"] else f'<span id="{bp_anchor(r, bps[r])}">{esc(text)}</span>'
    # a set's finishes a word each, each piece that has it named, so every record keeps its anchor
    parts = _finish_parts(cat, e, [r for r, _b, _w in e["finishes"]], span)
    own = (f" except {len(e['own'])}, whose own recipe is shown above" if e["own"] else "")
    multi = e["kind"] == "set" and len(e["keys"]) > 1
    return (f'<p class="finishes">Finishes: {"; ".join(parts) if multi else ", ".join(parts)}. Each finish is its own blueprint '
            f'in the game, with the recipe of its item{own}. {mark("game")}</p>')


def entry_html(ctx, cat, e, owned, cards):
    bps = cat["bps"]
    keys = e["keys"]
    have = [r for r in keys if r in owned]
    chips = []
    if have:
        chips.append('<span class="chip ok">Owned</span>' if len(have) == len(keys) else f'<span class="chip ok">Owned {len(have)} of {len(keys)}</span>')
    elif any(r in owned for r in e["members"]):
        chips.append('<span class="chip ok">A finish owned</span>')
    if len(have) != len(keys):                # the best source of any record of the entry, its finishes included (T126 F1)
        word, cls = SOURCE_CHIP.get(_best_source(bps, e["members"]), ("Source not known", "warn"))
        chips.append(f'<span class="chip{" " + cls if cls else ""}">{word}</span>')
    mats = []
    for r in keys:
        for s in _slots_of(_first_tier(bps[r])):
            for o in _options_of(s):
                n = o.get("name") or o.get("resource")
                if n and n not in mats:
                    mats.append(n)
    rec_name = any((bps[r]["item"].get("name_src") == "record") for r in keys)
    nm = esc(e["name"]) + (" " + mark_titled("inf", "The game has no English name for this item; the page makes one from its record.", "record name")
                           if rec_name else "")
    body = []
    shared = (e["kind"] == "set" and len(keys) > 1 and len({slot_shape(bps[r]) for r in keys}) == 1
              and len(bps[keys[0]].get("tiers") or []) == 1)
    if shared:
        body.append(set_table_html(cat, e, cards))
    else:
        body += [piece_html(r, bps[r], cards) for r in keys]
    body += [piece_html(r, bps[r], cards, " · a finish with its own recipe") for r in e["own"]]
    body += [x for x in (_owned_line(cat, e, owned), _finishes_line(cat, e)) if x]
    body.append(how_to_get(ctx, cat, e))
    return (f'<details class="bp" id="{e["id"]}">\n<summary><span class="nm">{nm}</span><span class="wh">{esc(e["what"])}</span>'
            f'<span class="st">{"".join(chips)}</span><span class="mats">{esc(" · ".join(mats)) or "–"}</span></summary>\n'
            '<div class="in">\n' + "\n".join(body) + "\n</div>\n</details>")


def _no_table(ctx):
    return (f'<p class="note">No blueprint table on this PC ({esc(shown_path(ctx.paths.blueprints))}; '
            '<code>python tools/gameplan_catalog.py build</code> writes it).</p>')


def b_bp_group(ctx, arg):
    """One group of the catalog: a fold per subgroup, open; an entry per item, closed (DESIGN-CATALOG §3 Q3)."""
    if arg not in BP_GROUP_WORD:
        raise BlockError(f"no blueprint group {arg!r} (the groups: {', '.join(g for g, _w in BP_GROUPS)})")
    cat = bp_catalog(ctx)
    if cat is None:
        return _no_table(ctx)
    owned, _probs = owned_records(ctx)
    cards = _card_ids(ctx)
    subs = cat["groups"][arg]
    n = sum(len(es) for _s, es in subs)
    recs = sum(len(e["members"]) for _s, es in subs for e in es)
    out = [f'<p class="note">{n} entr{"y" if n == 1 else "ies"} for {recs} blueprint{"" if recs == 1 else "s"}, finishes included. '
           f'Recipes, what quality changes and the pools {mark("game")}; how far you are from a rank {mark("inf")}.</p>']
    for sub, es in subs:
        out.append(f'<details class="fold bpsub" open>\n<summary><b>{esc(sub)}</b><span>{len(es)} entr{"y" if len(es) == 1 else "ies"}</span></summary>\n'
                   '<div class="in">\n' + "\n".join(entry_html(ctx, cat, e, owned, cards) for e in es) + "\n</div>\n</details>")
    if not subs:
        out.append(f'<p class="note">No player blueprint of this build is in this group. {mark("game")}</p>')
    return "\n".join(out)


def b_bp_catalog(ctx, arg):
    """The catalog's line: each group with its count, the pools, and what is left out (DESIGN-CATALOG §3 Q3)."""
    cat = bp_catalog(ctx)
    if cat is None:
        return _no_table(ctx)
    ids = ctx.tree.by_id()
    links = []
    for g, word in BP_GROUPS:
        gid = f"bpg-{g}"
        label = f'<a href="#{gid}">{esc(word)}</a>' if gid in ids and ctx.by_hand(ids[gid]) else esc(word)
        links.append(f'{label} <b>{sum(len(es) for _s, es in cat["groups"][g])}</b>')
    pools = cat["table"].get("pools") or {}
    pl = '<a href="#bp-pools">Pools</a>' if "bp-pools" in ids and ctx.by_hand(ids["bp-pools"]) else "Pools"
    links.append(f"{pl} <b>{len(pools)}</b>")
    n = sum(len(es) for g in cat["groups"].values() for _s, es in g)
    hidden = ", ".join(f"{k} {v}" for k, v in sorted(cat["hidden"].items()))
    return (f'<p class="bpnav">{" · ".join(links)}</p>\n'
            f'<p class="note">{n} entries for {cat["player"]:,} player blueprints: one entry per item, its finishes listed under it; an armor '
            f'set is one entry. Every entry folds open to its recipe and how to get it; Ctrl+F finds text inside folded entries. '
            f'{mark("game")}' + (f' Left out, as no player blueprint: {esc(hidden)} (records by class).' if hidden else "") + "</p>")


def b_bp_pools(ctx, arg):
    """Every pool once: its members (each linked to its entry) and every award, as an entry lists them."""
    cat = bp_catalog(ctx)
    if cat is None:
        return _no_table(ctx)
    pools, bps = cat["table"].get("pools") or {}, cat["bps"]
    out = []
    for pr in sorted(pools, key=lambda p: (p.casefold(), p)):
        pool = pools[pr] if isinstance(pools[pr], dict) else {}
        members = [m.get("blueprint") for m in pool.get("blueprints") or [] if isinstance(m, dict) and m.get("blueprint")]
        names, links = [], []
        for r in members:
            n = game_text(((bps.get(r) or {}).get("item") or {}).get("name")) or r
            names.append(n)
            links.append(f'<a href="#{bp_anchor(r, bps[r])}">{esc(n)}</a>' if r in cat["by_rec"] else
                         f'{esc(n)} <span class="sub">({esc((bps.get(r) or {}).get("class") or "no record")}, not in the catalog)</span>')
        items, released, _left, _ranked, givers = pool_rows(ctx, pr, pool)
        chip = ("" if released else '<span class="chip">No award</span>' if not pool.get("awards")
                else '<span class="chip">Not released</span>')
        nulls = f' {pool["null_entries"]} entr{"y" if pool["null_entries"] == 1 else "ies"} of the pool name{"s" if pool["null_entries"] == 1 else ""} no blueprint.' if _number(pool.get("null_entries")) and pool["null_entries"] else ""
        size = len(members)
        # named by who awards it (review T126 F6): a link into a closed pool cannot open it with scripts off, so the closed
        # pool says what it is: its givers (legal first, easiest rank first), its record, its size and its members
        who = (esc(givers[0]) if len(givers) == 1 else f"{esc(givers[0])} and {esc(givers[1])}" if len(givers) == 2
               else f"{esc(givers[0])}, {esc(givers[1])} and {len(givers) - 2} more" if givers else f"<code>{esc(pr)}</code>")
        code = f"<code>{esc(pr)}</code> · " if givers else ""
        out.append(f'<details class="bp" id="{pool_anchor(pr)}">\n<summary><span class="nm">{who}</span>'
                   f'<span class="wh">{code}{size} blueprint{"" if size == 1 else "s"} · {released} released award{"" if released == 1 else "s"}</span>'
                   f'<span class="st">{chip}</span><span class="mats">{esc(", ".join(names)) or "–"}</span></summary>\n<div class="in">\n'
                   f'<p>Members, one drawn per award: {", ".join(links) or "none"}.{nulls} {mark("game")}</p>\n'
                   '<ul class="howget">\n' + "\n".join(items) + "\n</ul>\n</div>\n</details>")
    return (f'<p class="note">{len(pools)} pools in the files {mark("game")}. Each lists its members and its awards, contracts grouped by '
            f'giver and board title; awards not released are counted and left out {mark_titled("inf", NOT_RELEASED_WHY)}.</p>\n' + "\n".join(out))


def b_bp_owned(ctx, arg):
    """The blueprints you own, from the state file's `blueprints` (it replaced the page's hand table, C3). Each name links
    to its entry; a name that matches no record, or several and names none of them, stops the build."""
    cat = bp_catalog(ctx)
    owned, probs = owned_records(ctx)
    if probs:
        raise BlockError("; ".join(probs))
    rec_of = {id(b): r for r, b in owned.items()}
    linked = cat is not None and any(ctx_has_block(ctx, "bp-group", g) for g, _w in BP_GROUPS)
    rows = []
    entries = sorted(ctx.state.get("blueprints") or [], key=lambda b: (b.get("received") is None, _neg_time(b), b["name"].casefold()))
    for b in entries:
        rec = rec_of.get(id(b))
        e = cat["by_rec"].get(rec) if cat is not None and rec else None
        name = esc(b["name"])
        if linked and e is not None and ctx_has_block(ctx, "bp-group", e["group"]):
            name = f'<a href="#{bp_anchor(rec, cat["bps"][rec])}">{name}</a>'
        what = b.get("what")
        if not what and rec:
            item = cat["bps"][rec].get("item") or {}
            extra = e["pieces"].get(rec) if e["group"] == "armor" else f"size {item['size']}" if _number(item.get("size")) else ""
            what = " · ".join(x for x in (_item_type(item), extra) if x)
        note = b.get("note") or ""
        rows.append(f'    <tr><td class="cname">{name}</td><td>{esc(what or "–")}</td><td>{esc(b.get("from") or "Unknown")}</td>'
                    f'<td class="mono">{_received(b)} {known_mark(b["known"])}{_year_mark(b)}</td><td>{note}</td></tr>')
    if not rows:
        return '<p class="note">The state file lists no blueprint you own.</p>'
    tail = "" if cat is not None else f'\n{_no_table(ctx)}'
    return ('<div class="tbl">\n  <table>\n    <thead><tr><th>Blueprint</th><th>What it is</th><th>From</th><th>Received (Pacific)</th>'
            '<th>Note</th></tr></thead>\n    <tbody>\n' + "\n".join(rows) + "\n    </tbody>\n  </table>\n</div>" + tail)


def _neg_time(b):
    """A sort key that puts the newest `received` first."""
    if not b.get("received"):
        return 0
    return -datetime.datetime.fromisoformat(b["received"]).timestamp()


# ====================================================================== the blocks: within reach and craft now (C4)
def award_giver(a):
    """Who an award is from, as an entry's How to get it names it."""
    if a.get("kind") == "event_tier":
        return (a.get("faction") or {}).get("name") or "An event"
    return a.get("giver") or (a.get("faction") or {}).get("name") or "Giver not named"


def rejection(ctx, giver):
    """The state file's rejection of this giver (its name matched without regard to case), or None."""
    want = (giver or "").strip().casefold()
    return next((r for r in ctx.state.get("rejected") or [] if r["giver"].strip().casefold() == want), None)


def rejected_chip(ctx, giver):
    """' Rejected by you' and its mark for a giver you turned down (DESIGN-CATALOG Q3: never hidden), else ''."""
    r = rejection(ctx, giver)
    if r is None:
        return ""
    title = f' title="{esc(r["what"])}"' if r.get("what") else ""
    return f' <span class="chip warn"{title}>Rejected by you</span> {known_mark(r["known"])}'


def _standing_value(ctx, giver):
    you = next((s for s in ctx.state.get("standing") or [] if s.get("who") == giver), None)
    return None if you is None else int(you["value"].replace(",", ""))


def award_reach(ctx, a):
    """How one released award stands for you (worked out), for Within reach: {"tier": 0 reached, 1 needs more standing,
    2 past its band, 3 not compared (a giver whose standing the state file does not track, no rank named, event points, an
    SCMDB award), 4 waits on a scenario closed in the files; "need": the rank's figure; "short": the standing missing (tier
    1); "top": the figure of the band's top rank; "text": the rank as an entry prints it; "word", "cls": the chip}. The band and the comparison are award_distance's."""
    giver = award_giver(a)
    need, short, top = 0, 0, 0
    if a.get("kind") == "event_tier":
        pts = a.get("min_points")
        text = f"from {pts:,} event points" if _number(pts) else "event points, the figure not read"
        tier, word, cls = 3, "Event points", ""
    elif a.get("src") == "ref":
        sn = a.get("standing") if isinstance(a.get("standing"), dict) else {}
        need = int(sn["value"]) if _number(sn.get("value")) else 0
        text = f'needs {sn.get("name")} ({int(sn["value"]):,})' if _number(sn.get("value")) else "the rank not read"
        tier, word, cls = 3, "Standing not tracked", "warn"
    else:
        rank, w, c = award_distance(ctx, a)
        st = a.get("standing") if isinstance(a.get("standing"), dict) else {}
        mn = st.get("min") if isinstance(st.get("min"), dict) else {}
        mx = st.get("max") if isinstance(st.get("max"), dict) else {}
        need = int(mn["value"]) if _number(mn.get("value")) else 0
        top = int(mx["value"]) if _number(mx.get("value")) else need
        text = "no rank named" if rank == "no rank named" else f"needs {rank}"
        tracked = _standing_value(ctx, giver) is not None
        if w == "Reached":
            tier, word, cls = 0, w, c
        elif w.startswith("Needs "):
            short = need - _standing_value(ctx, giver)
            tier, word, cls = 1, w, c
        elif w == "Past this band":
            tier, word, cls = 2, w, c
        elif tracked and rank == "no rank named":
            tier, word, cls = 3, "No rank named", ""
        else:                                    # the brief: a giver with no standing in the state file says so
            tier, word, cls = 3, "Standing not tracked", "warn"
    closed = award_closed(a)
    if closed:
        tier, word, cls = 4, "Waits on a closed scenario", "warn"
    return {"tier": tier, "need": need, "short": short, "top": top, "text": text, "word": word, "cls": cls, "closed": closed}


def _award_title(a):
    if a.get("kind") == "event_tier":
        return f"Event points, tier {a.get('tier', '?')}", "event"
    raw = a.get("title")
    if isinstance(raw, str) and raw.strip():
        return contract_title(raw), "title"
    return a.get("contract") or "?", "code"


def _setting_of(ctx, a):
    """The setting where the contract table settles it, else the contract's kind there, else '' (as pool_rows)."""
    c = (ctx.ref("contracts").get("contracts") or {}).get(a.get("contract")) or {}
    kind_word = c.get("kind") if isinstance(c.get("kind"), str) and c.get("kind") not in ("", "unknown") else ""
    return SETTING_WORD.get(c.get("setting")) or kind_word.capitalize()


def reach_rows(ctx, cat):
    """(rows, pools left out): one row per pool with a released award, its award easiest for you, the blueprints of the pool
    you lack (DESIGN-CATALOG Q4). The easiest award: open before waiting on a closed scenario, a giver you have not turned
    down before one you have, then reached, needs more (least first), past its band (the nearest), not compared; legal
    before illegal; the lowest rank. Rows: pools you lack nothing from last; then by tier, legal before illegal within one,
    the rank needed, the standing missing (reach_order)."""
    pools = cat["table"].get("pools") or {}
    owned, _probs = owned_records(ctx)
    rows, left = [], 0
    for pr in sorted(pools, key=lambda p: (p.casefold(), p)):
        pool = pools[pr] if isinstance(pools[pr], dict) else {}
        released = [a for a in pool.get("awards") or [] if isinstance(a, dict) and award_released(a)]
        if not released:
            left += 1
            continue
        cands = []
        for a in released:
            r = award_reach(ctx, a)
            giver = award_giver(a)
            title, shape = _award_title(a)
            illegal = a.get("illegal") is True
            near = r["short"] if r["tier"] == 1 else -r["top"] if r["tier"] == 2 else 0       # past: the highest band is nearest
            key = (r["tier"] == 4, rejection(ctx, giver) is not None, r["tier"], near, illegal, r["need"], giver.casefold(),
                   title.casefold(), a.get("contract") or "")
            cands.append({"key": key, "a": a, "r": r, "giver": giver, "title": title, "shape": shape, "illegal": illegal})
        cands.sort(key=lambda c: c["key"])
        best = cands[0]
        alt = next((c for c in cands if not c["illegal"]), None) if best["illegal"] else None
        members = [m.get("blueprint") for m in pool.get("blueprints") or [] if isinstance(m, dict) and m.get("blueprint")]
        lack = [m for m in members if m not in owned]
        rows.append({"pool": pr, "best": best, "alt": alt, "n": len(released), "members": members, "lack": lack,
                     "complete": bool(members) and not lack})
    rows.sort(key=reach_order)
    return rows, left


REACH_TAIL = {"Standing not tracked": 0, "No rank named": 1, "Event points": 2}    # the order of the chips not compared


def reach_order(x):
    """A row's place: pools you own whole last; then by tier; in the tail (not compared, waiting on a closed scenario) by
    chip, then by giver (review T126 of T129, L3); legal before illegal; then the rank needed, the standing missing."""
    b, r = x["best"], x["best"]["r"]
    tail = r["tier"] >= 3
    return (x["complete"], r["tier"], REACH_TAIL.get(r["word"], 9) if tail else 0, b["illegal"],
            b["giver"].casefold() if tail else "", r["need"], r["short"], b["giver"].casefold(), x["pool"])


def _contract_name(c):
    t = esc(c["title"])
    return {"title": f"“{t}”", "code": f"<code>{t}</code>", "event": t}[c["shape"]]


def b_bp_reach(ctx, arg):
    """Within reach (C4): one row per pool with a released award, with its contract easiest for you, the rank it needs
    against your standing, the setting, and the pool's blueprints you lack; pools you complete last (worked out)."""
    cat = bp_catalog(ctx)
    if cat is None:
        return _no_table(ctx)
    pools = cat["table"].get("pools") or {}
    givers = {award_giver(a).strip().casefold() for p in pools.values() if isinstance(p, dict)
              for a in p.get("awards") or [] if isinstance(a, dict)}
    for i, rj in enumerate(ctx.state.get("rejected") or []):
        if rj["giver"].strip().casefold() not in givers:
            raise BlockError(f"state.rejected[{i}]: no award of the blueprint table is from {rj['giver']!r} (a giver is "
                             "named as the table names it)")
    rows, left = reach_rows(ctx, cat)
    bps = cat["bps"]
    linked = {g for g, _w in BP_GROUPS if ctx_has_block(ctx, "bp-group", g)}
    have_pools = ctx_has_block(ctx, "bp-pools")

    def bp_link(r):
        n = esc(game_text(((bps.get(r) or {}).get("item") or {}).get("name")) or r)
        e = cat["by_rec"].get(r)
        if e is None:
            return f'{n} <span class="sub">(not in the catalog)</span>'
        return f'<a href="#{bp_anchor(r, bps[r])}">{n}</a>' if e["group"] in linked else n
    trs = []
    for x in rows:
        b, r = x["best"], x["best"]["r"]
        a = b["a"]
        chips = (' <span class="chip bad">Illegal</span>' if b["illegal"] else "") + rejected_chip(ctx, b["giver"])
        systems = sorted({s for s in a.get("systems") or [] if isinstance(s, str)}, key=lambda s: (SYSTEM_ORDER.get(s, 9), s))
        sub = [_contract_name(b)] + ([esc(", ".join(systems))] if systems else []) + (
            [f'{x["n"] - 1} more award{"" if x["n"] == 2 else "s"}'] if x["n"] > 1 else [])
        alt = ""
        if x["alt"] is not None:
            c = x["alt"]
            alt = (f'<span class="sub">Legal: {_contract_name(c)} from {esc(c["giver"])}, {esc(c["r"]["text"])} '
                   f'<span class="chip{" " + c["r"]["cls"] if c["r"]["cls"] else ""}">{esc(c["r"]["word"])}</span></span>')
        pool = f'<a href="#{pool_anchor(x["pool"])}">the pool</a>' if have_pools else "the pool"
        if x["complete"]:
            lack = f"You own all {len(x['members'])} in {pool}." if len(x["members"]) > 1 else f"You own the one blueprint in {pool}."
            state = '<span class="chip ok">Complete</span>'
        else:
            lack = f'{len(x["lack"])} of {len(x["members"])} in {pool}: ' + (", ".join(bp_link(m) for m in x["lack"]) or "none named")
            state = f'<span class="chip{" " + r["cls"] if r["cls"] else ""}">{esc(r["word"])}</span>'
        setting = _setting_of(ctx, a) if a.get("kind") != "event_tier" else ""
        trs.append(f'    <tr><td><b>{esc(b["giver"])}</b>{chips}<span class="sub">{" · ".join(sub)}</span>{alt}</td>'
                   f'<td{KEEP_WORDS}>{esc(r["text"])}</td><td{NOWRAP}>{esc(setting) or "–"}</td><td>{lack}</td><td{NOWRAP}>{state}</td></tr>')
    yours = []
    ladders = ctx.state.get("ranks") or {}
    for s in ctx.state.get("standing") or []:
        v = int(s["value"].replace(",", ""))
        rung = [rk["name"] for rk in ladders.get(s.get("id"), []) if rk["at"] <= v]
        yours.append(f'{esc(s["who"])} {esc(s["value"])}' + (f", {esc(rung[-1])}" if rung else "") + f' {known_mark(s["known"])}')
    rej = [f'{esc(rj["giver"])}' + (f' ({esc(rj["what"])})' if rj.get("what") else "") + f' {known_mark(rj["known"])}'
           for rj in ctx.state.get("rejected") or []]
    rest = (f"the other {left} {'is' if left == 1 else 'are'} listed under Pools" if left else "every pool has one")
    note = (f'One row per pool with a released award: {len(rows)} of {len(pools)} pools; {rest}. '
            'Each row shows the contract easiest for you: what you can take now first, then by the rank it needs, legal before '
            'illegal; givers whose standing the state file does not track come after those it does, by chip, then by giver; '
            f'pools you own whole come last. Pools, ranks and contracts {mark("game")}; how far you are from a rank {mark_titled("inf", BAND_WHY)}'
            + (f', from your standing in the state file: {"; ".join(yours)}' if yours else "") + '. '
            + (f'Rejected by you, listed with a chip, never hidden: {"; ".join(rej)}. ' if rej else "")
            + 'The data has no flag for solo or indoor play; the setting is the contract table’s where it knows it.')
    if not trs:
        return f'<p class="note">No pool of this build has a released award. {mark("game")}</p>'
    return ('<div class="tbl"><table>\n  <thead><tr><th>Who awards the pool, the contract easiest for you</th><th>Needs</th>'
            '<th>Setting</th><th>Blueprints you lack</th><th></th></tr></thead>\n  <tbody>\n' + "\n".join(trs)
            + f'\n  </tbody>\n</table></div>\n<p class="note">{note}</p>')


PIECES_VS_SCU = "The recipe counts pieces, and the lots are read in SCU."
CRAFT_WORD = {"covered": ("Covered", "ok"), "check": ("Check in game", "warn"), "short": ("Short", "")}
CRAFT_RANK = ("covered", "check", "short")


def _craft_material(ctx, m):
    """(status, html, shortfall) of one material of a recipe against the lots of the state file (worked out). `parts` are
    (amount, quality floor) pairs, floor 0 for any quality. Covered only when the lots read cover every floor: for each floor
    F, what the parts at F or above take is at most what the lots read at F or better hold (the lots good enough for a high
    floor are among those for a lower one, so that is enough). A lot or a quality not read, pieces against lots read in SCU,
    an item, or a scaled amount give "check"; otherwise short, by the largest gap."""
    by_floor = {}
    for a, fl in m["parts"]:
        by_floor.setdefault(fl, []).append(a)
    floors = sorted(by_floor)
    total = sum((a for a, _f in m["parts"]), Decimal(0))
    head = f'<b>{esc(m["name"])}</b> ' + (" + ".join(esc(need_text(by_floor[fl], m["unit"], m["mult"])) + (f" at q{fl} or better" if fl else "")
                                                    for fl in floors) if m["parts"] else UNREAD)
    if m["bad"]:
        return "check", head + ": the table gives no amount", Decimal(0)
    if m["mult"] is not None:
        return "check", head + ": the recipe scales this amount, by a rule the page does not work out", Decimal(0)
    if m["ore"] is None:
        return "check", head + ": an item, which the state file does not track", Decimal(0)
    figs = {fl: _material_figures(ctx, {"ore": m["ore"], "need_scu": "0", **({"min_quality": fl} if fl else {})}) for fl in set(floors) | {0}}
    lots = figs[0]["lots"]
    best = max((l["q"] for l in lots if l["q"] is not None), default=None)
    read = figs[0]["used"]                                   # with no floor every lot read counts
    held = ", ".join(x for x in (f"hold {amount_of(read)}" if read else "none held" if not lots else "",
                                 f"best q{best}" if best is not None else "") if x)        # lots none of them read: the count says it
    extra = []
    for fl in floors:
        if fl:
            f = figs[fl]
            extra.append(f"{amount_of(f['used']) if f['used'] else two(0)} at q{fl} or better")
            if f["unknown"]:
                extra.append(f"{two(f['unknown'])} of a quality not read")
    if figs[0]["unread"]:
        extra.append(f"{figs[0]['unread']} lot{'s' if figs[0]['unread'] > 1 else ''} not read")
    said = ", ".join(x for x in [held] + extra if x)
    if m["unit"] != "SCU":
        if lots:
            return "check", head + f": the recipe counts pieces, and the lots are read in SCU ({said})", Decimal(0)
        return "short", head + ": none held", total
    gaps = [sum((a for a, f2 in m["parts"] if f2 >= fl), Decimal(0)) - figs[fl]["have"] for fl in floors]
    gap = max(gaps)
    if gap <= 0:
        return "covered", head + ": " + said, Decimal(0)
    if any(figs[fl]["unread"] or figs[fl]["unknown"] for fl in floors):
        return "check", head + ": " + said, Decimal(0)
    return "short", head + f": {two(gap)} short ({said})", gap


def craft_eval(ctx, bp):
    """(status, [material html], [notes]) of one blueprint against what you hold (worked out). A recipe that fills N of
    its M parts (the table's trap 1) is judged on its best N; two parts of one material add up."""
    tiers = [t for t in bp.get("tiers") or [] if isinstance(t, dict)]
    slots = _slots_of(tiers[0]) if tiers else []
    if not slots:
        return "check", [], ["The record lists no recipe."]
    t = tiers[0]
    choose = int(t["choose"]) if _number(t.get("choose")) and 1 <= t["choose"] <= len(slots) else len(slots)
    best = None
    for combo in itertools.combinations(range(len(slots)), choose):
        for opts in itertools.product(*[_options_of(slots[i]) or [{}] for i in combo]):
            mats = {}
            for o in opts:
                key = (o.get("ore") or o.get("name") or o.get("resource") or "?", o.get("unit") or "")
                d = mats.setdefault(key, {"name": key[0], "ore": o.get("ore"), "unit": key[1], "parts": [], "mult": None, "bad": False})
                floor = int(o["min_quality"]) if _number(o.get("min_quality")) and o["min_quality"] > 1 else 0   # 0 and 1: any quality
                if _number(o.get("amount")):
                    d["parts"].append((Decimal(str(o["amount"])), floor))
                else:
                    d["bad"] = True
                if _number(o.get("multiplier")):
                    d["mult"] = o["multiplier"]
            judged = [_craft_material(ctx, d) for d in mats.values()]
            worst = max(CRAFT_RANK.index(j[0]) for j in judged)
            score = (worst, sum((j[2] for j in judged), Decimal(0)), sum(1 for j in judged if j[0] == "check"))
            if best is None or score < best[0]:
                best = (score, judged)
    notes = [f"Any {choose} of its {len(slots)} parts; the best {choose} are shown."] if choose < len(slots) else []
    if len(tiers) > 1:
        notes.append(f"Tier 1 of {len(tiers)}.")
    return CRAFT_RANK[best[0][0]], [j[1] for j in best[1]], notes


def b_bp_craftable(ctx, arg):
    """Craft now from what you hold (C4): every blueprint you own against the lots of the state file, covered first, then
    those to check in the game, then those short of a material, saying which and how much (worked out)."""
    cat = bp_catalog(ctx)
    if cat is None:
        return _no_table(ctx)
    owned, _probs = owned_records(ctx)             # a name that resolves to no record is the bp-owned block's to report
    linked = {g for g, _w in BP_GROUPS if ctx_has_block(ctx, "bp-group", g)}
    rows, ores = [], []
    for rec in owned:
        bp, e = cat["bps"][rec], cat["by_rec"][rec]
        status, mats, notes = craft_eval(ctx, bp)
        for s in _slots_of(_first_tier(bp)):
            for o in _options_of(s):
                if o.get("ore") and o["ore"] not in ores:
                    ores.append(o["ore"])
        name = esc(game_text((bp.get("item") or {}).get("name")) or owned[rec]["name"])
        if e["group"] in linked:
            name = f'<a href="#{bp_anchor(rec, bp)}">{name}</a>'
        word, cls = CRAFT_WORD[status]
        body = "; ".join(mats) + ("".join(f' <span class="sub">{esc(n)}</span>' for n in notes))
        rows.append(((CRAFT_RANK.index(status), strip_tags(name).casefold(), rec),
                     f'    <tr><td class="cname">{name}</td><td{NOWRAP}><span class="chip{" " + cls if cls else ""}">{word}</span></td><td>{body}</td></tr>'))
    if not rows:
        return '<p class="note">The state file lists no blueprint you own.</p>'
    rows.sort(key=lambda x: x[0])
    marks = []
    for ore in ores:
        for l in ctx.lots(ore):
            mk = known_mark(l["known"])
            if mk not in marks:
                marks.append(mk)
    note = ('Every blueprint you own against the lots of the state file. Covered: the lots read hold at least what the recipe '
            'takes (at its quality floor where it names one). Check in game: that rests on a lot or a quality not read, on pieces '
            'against lots read in SCU, or on an item. Short: how much is missing. Refinery orders are not counted. '
            f'Recipes {mark("game")}; the comparison {mark("inf")}' + (f'; lots {" ".join(marks)}' if marks else "") + '.')
    return ('<div class="tbl"><table>\n  <thead><tr><th>Blueprint you own</th><th></th><th>Each material against what you hold</th></tr></thead>\n'
            '  <tbody>\n' + "\n".join(r[1] for r in rows) + f'\n  </tbody>\n</table></div>\n<p class="note">{note}</p>')


# ====================================================================== the blocks: side list and jump list
COUNTS = {"plans": "open", "ores": "ores", "blueprints": "owned", "ships": "fleet", "journal": "entries"}


def b_toc(ctx, arg):
    t = ctx.tree
    groups, order = {}, []
    for sec in t.root.find_all(lambda n: n.tag == "section" and "sec" in n.classes and n.get("id")):
        g = sec.get("data-group", "")
        if g not in groups:
            groups[g] = []
            order.append(g)
        h2 = sec.first(lambda n: n.tag == "h2")
        label = sec.get("data-toc") or (heading_text(t, h2) if h2 else sec.get("id"))
        count = ""
        kind, sid = COUNTS.get(sec.get("id")), sec.get("id")
        if kind == "open":
            count = f'{sum(1 for o in ctx.state["objectives"] if o["status"] != "done")} open'
        elif kind == "ores":
            count = str(len(sec.find_all(lambda n: n.tag == "article" and "ore" in n.classes and ctx.by_hand(n))))
        elif kind == "owned" and "blueprints" in ctx.state:       # the bp-owned block writes the table: count the state file's list
            count = f'{len(ctx.state["blueprints"])} owned'
        elif kind == "owned":
            box = t.by_id().get("bp-owned")
            if box is not None:
                count = f'{len(box.find_all(lambda n: n.tag == "tr" and n.parent is not None and n.parent.tag == "tbody" and ctx.by_hand(n)))} owned'
        elif kind == "fleet":
            box = t.by_id().get("fleet")
            if box is not None:
                count = str(len(box.find_all(lambda n: n.tag == "tr" and n.parent is not None and n.parent.tag == "tbody")))
        elif kind == "entries":
            count = str(len(journal_entries(ctx)))
        small = f" <small>{esc(count)}</small>" if count and count not in ("0", "0 owned") else ""
        groups[g].append(f'    <a href="#{esc(sid)}">{esc(label)}{small}</a>')
    out = ['<nav class="toc" aria-label="Sections">']
    for g in order:
        out.append(f'  <div class="grp">' + (f"<span>{esc(g)}</span>" if g else "") + "\n" + "\n".join(groups[g]) + "\n  </div>")
    out.append("</nav>")
    return "\n".join(out)


def b_jump(ctx, arg):
    t = ctx.tree
    opts, seen = [], set()
    for sec in t.root.find_all(lambda n: n.tag == "section" and "sec" in n.classes and n.get("id")):
        h2 = sec.first(lambda n: n.tag == "h2")
        sec_name = heading_text(t, h2) if h2 else sec.get("id")
        for h in [n for n in sec.walk() if n.tag in ("h2", "h3", "h4")]:
            text = heading_text(t, h)
            if h.tag == "h2":
                hid = sec.get("id")
            else:
                hid = h.get("id")
                if not hid:
                    anc = h.first(lambda n: n.tag == "a" and "anc" in n.classes)
                    hid = anc.get("href", "")[1:] if anc is not None else None
                node = h
                for _ in range(3):                    # the box a heading opens: its parent's id
                    if hid or node.parent is None or node.parent.tag is None:
                        break
                    kids = [c for c in node.parent.children]
                    if not kids or kids[0] is not node:
                        break
                    node = node.parent
                    hid = node.get("id")
            if not hid or hid in seen or not text:
                continue
            seen.add(hid)
            label = text if h.tag == "h2" else f"{text} · {sec_name}"
            opts.append(f'<option value="{esc(label)}" data-id="{esc(hid)}"></option>')
    return "\n".join(opts)


# ====================================================================== the blocks: Back and Forward (T672)
# The page opens in an Edge app window, which has no Back or Forward of its own on screen. Every move inside the page
# is a step of the window's history; `steps` draws the two buttons at the top of the side list, hidden until the
# script shows them (the page reads the same with scripts off), and `steps-script`, after it, walks the steps and puts
# the view back at each. Both are the same on every page: the tool writes them so that a test can read them and the
# check can say when one is missing, doubled, edited, or the script comes before its buttons.
STEPS_HTML = (
    '<div class="backfwd" data-steps role="group" aria-label="Back and forward" hidden>\n'
    '  <button type="button" data-step="back" title="Back (Alt+Left, or the mouse\'s back button)" disabled>'
    '&larr; Back</button>\n'
    '  <button type="button" data-step="forward" title="Forward (Alt+Right, or the mouse\'s forward button)" disabled>'
    'Forward &rarr;</button>\n'
    '</div>')

STEPS_SCRIPT = """<script>
/* Back and forward (T672, written by tools/gameplan.py). Every move inside the page (a link in the side list or in
   the page, the Jump box) is one step of the window's own history, so Back and Forward (the two buttons above,
   Alt+Left and Alt+Right, the mouse's side buttons) walk the moves. Leaving a step keeps its place in the step: the
   element with an id at the top of the main column and how far into it. Coming back to a step opens the folds around
   that place and around the step's #target and puts the view back; a step with no place kept shows its #target. A
   link to a fold opens it. A click on a link to the #target already in the address is a new step too, unless the
   view already stands at it. Built on the Navigation API (Edge, Chrome); without it the buttons stay hidden and the
   page behaves as before. The view script above keeps the view between visits; this one leaves the load to it. */
(function () {
  var nav = window.navigation;
  if (!nav || typeof nav.addEventListener !== 'function' || !nav.currentEntry || typeof nav.updateCurrentEntry !== 'function') return;
  var main = null;
  function column() { return main || (main = document.querySelector('main')); }
  function target(url) {
    var i = url.indexOf('#');
    if (i < 0 || i === url.length - 1) return null;
    try { return document.getElementById(decodeURIComponent(url.slice(i + 1))); } catch (e) { return null; }
  }
  /* Open the folds around an element, and the element itself too when it is a fold and self is set. */
  function reveal(el, self) {
    for (var p = self ? el : el.parentElement; p; p = p.parentElement) if (p.tagName === 'DETAILS' && !p.open) p.open = true;
  }
  /* Where the view stands: the element with an id at the top of the main column, how far into it, and the scroll. */
  function where() {
    var m = column(), at = { y: Math.round(window.scrollY) };
    if (!m || !document.elementFromPoint) return at;
    var r = m.getBoundingClientRect(), el = document.elementFromPoint(r.left + r.width / 2, 1);
    while (el && el !== m && !el.id) el = el.parentElement;
    if (el && el !== m && m.contains(el)) { at.at = el.id; at.d = Math.round(-el.getBoundingClientRect().top); }
    return at;
  }
  /* The place of the step being left, kept in that step. */
  function keep() {
    try {
      var s = nav.currentEntry.getState();
      if (!s || typeof s !== 'object' || Array.isArray(s)) s = {};
      s.gpPlace = where();
      nav.updateCurrentEntry({ state: s });
    } catch (e) {}
  }
  /* Back at a step: its folds open, then its place, else its #target, in view. */
  function show(state, url) {
    var t = target(url), p = state && typeof state === 'object' ? state.gpPlace : null, m = column(), top = null;
    if (t) reveal(t, true);
    if (p && typeof p === 'object') {
      var a = typeof p.at === 'string' && p.at ? document.getElementById(p.at) : null;
      if (a && m && m.contains(a)) {
        reveal(a, false);
        if (a.getClientRects().length && typeof p.d === 'number' && isFinite(p.d)) top = a.getBoundingClientRect().top + window.scrollY + p.d;
      }
      if (top === null && typeof p.y === 'number' && isFinite(p.y)) top = p.y;
    }
    if (top !== null) window.scrollTo({ top: Math.max(0, top), left: 0, behavior: 'instant' });
    else if (t) t.scrollIntoView({ block: 'start', behavior: 'instant' });
  }
  /* The view already stands at the element: its top within the first lines of the window. */
  function standing(el) {
    var top = el.getBoundingClientRect().top;
    return top > -2 && top < 80;
  }
  function quiet(r) {
    if (r && r.committed) r.committed.catch(function () {});
    if (r && r.finished) r.finished.catch(function () {});
  }
  nav.addEventListener('navigate', function (e) {
    var to = e.destination;
    if (!to || !to.sameDocument) return;
    if (e.navigationType === 'traverse') {
      keep();
      if (!e.canIntercept) return;
      var state = to.getState(), url = to.url;
      e.intercept({ scroll: 'manual', focusReset: 'manual', handler: function () { show(state, url); } });
      return;
    }
    var t = target(to.url);
    if (!e.hashChange) {
      /* The address does not change: a click on a link to the #target already in it (the browser would only replace
         the step), or a script's history.replaceState, which is no move. The click is a step of its own when the view
         stands elsewhere. */
      if (e.navigationType !== 'replace' || !e.userInitiated || !t || to.url !== location.href) return;
      if (e.cancelable && !standing(t)) {
        e.preventDefault();
        keep();
        reveal(t, true);
        try { quiet(nav.navigate(to.url, { history: 'push' })); } catch (x) {}
      } else reveal(t, true);
      return;
    }
    if (e.navigationType === 'push') keep();
    if (t) reveal(t, true);                          /* the browser then scrolls to it */
  });
  var bar = document.querySelector('[data-steps]');
  if (!bar) return;
  var back = bar.querySelector('[data-step="back"]'), fwd = bar.querySelector('[data-step="forward"]');
  if (!back || !fwd) return;
  function mark() { back.disabled = !nav.canGoBack; fwd.disabled = !nav.canGoForward; }
  back.addEventListener('click', function () { if (nav.canGoBack) history.back(); });
  fwd.addEventListener('click', function () { if (nav.canGoForward) history.forward(); });
  nav.addEventListener('currententrychange', mark);
  window.addEventListener('pageshow', mark);
  mark();
  bar.hidden = false;
})();
</script>"""


def b_steps(ctx, arg):
    return STEPS_HTML


def b_steps_script(ctx, arg):
    return STEPS_SCRIPT


# ====================================================================== the block: as-you-type search (T685)
# The Jump box searches as it is typed in: a list under the box, first the headings of the jump list (the datalist the
# `jump` block fills) whose name holds what was typed, then the blocks of the main column's text that hold it, each with
# a snippet and the section it sits in. `search` writes the list's style, its empty box and its script, the same on
# every page; the script takes the datalist off the box at load (so the browser's own dropdown never shows beside the
# list) and reads the names from it, so with scripts off the box keeps the datalist. It waits for the page to be read,
# so the block may stand anywhere; the page keeps it after `steps-script`.
SEARCH_LIMITS = {"NAMES": 8, "TEXTS": 12, "WAIT": 80}    # names shown, text hits shown, the debounce in milliseconds

SEARCH_HTML = """<style>
/* As-you-type search under the Jump box (T685, written by tools/gameplan.py): the page's own colors and fonts. */
.jumpfind { position: fixed; z-index: 60; box-sizing: border-box; overflow-y: auto; overscroll-behavior: contain;
  background: var(--surface); color: var(--ink); border: 1px solid var(--rule); border-radius: 8px;
  box-shadow: 0 6px 24px rgba(0, 0, 0, .22); padding: .25rem 0; font: 400 .88rem/1.35 var(--f-body); }
.jumpfind[hidden] { display: none; }
.jumpfind .jf-grp { display: block; padding: .45rem .75rem .2rem; }
.jumpfind .jf-opt { display: grid; gap: .1rem; padding: .35rem .75rem .35rem calc(.75rem - 3px); cursor: pointer;
  border-left: 3px solid transparent; }
.jumpfind .jf-opt:hover { background: var(--surface-2); }
.jumpfind .jf-opt[aria-selected="true"] { background: var(--go-soft); border-left-color: var(--go); }
.jumpfind .jf-name { color: var(--ink); font-weight: 600; overflow-wrap: anywhere; }
.jumpfind .jf-where { color: var(--muted); font-size: .76rem; overflow-wrap: anywhere; }
.jumpfind .jf-snip { color: var(--ink-2); overflow-wrap: anywhere; }
.jumpfind mark { background: var(--accent-soft); color: var(--accent-ink); border-radius: 2px; padding: 0 .1em; }
.jumpfind .jf-none { padding: .45rem .75rem; color: var(--muted); }
@media print { .jumpfind { display: none !important; } }
</style>
<div class="jumpfind" id="jumpfind" role="listbox" aria-label="Search results" hidden></div>"""

SEARCH_SCRIPT = """<script>
/* As-you-type search (T685, written by tools/gameplan.py). As the Jump box is typed in, a list under it shows first the
   headings of the jump list whose name holds the text (any case, anywhere in the name; names that start with it first),
   then the blocks of the main column's text that hold it, each with a snippet and the section it sits in. Arrow keys
   move through the list, Enter or a click goes there, Escape closes it; it closes too when the box empties or loses
   the focus. A move is one step of the window's history, made as the Jump box always made it (location.hash), so Back
   and Forward walk it. A text hit goes to the nearest element with an id around it, opens the folds around the hit
   and puts the hit in view. Hidden parts, scripts, styles and the side column are not searched. */
(function () {
  function start() {
    var box = document.getElementById('jump'), list = document.getElementById('jumpfind'), data = document.getElementById('jumplist');
    if (!box || !list || list.getAttribute('data-ready')) return;
    list.setAttribute('data-ready', '1');
    var NAMES = %(NAMES)d, TEXTS = %(TEXTS)d, WAIT = %(WAIT)d;
    var SKIP = { SCRIPT: 1, STYLE: 1, TEMPLATE: 1, NOSCRIPT: 1, DATALIST: 1, OPTION: 1, SELECT: 1, TEXTAREA: 1, INPUT: 1,
      BUTTON: 1, DIALOG: 1, SVG: 1, CANVAS: 1, IFRAME: 1, OBJECT: 1 };
    var BLOCK = 'p,li,td,th,dt,dd,h1,h2,h3,h4,h5,h6,summary,figcaption,caption,pre,blockquote,label,legend,div,details,' +
      'article,section,header,footer,ul,ol,dl,table,figure';
    var names = null, blocks = null, items = [], at = -1, timer = 0, shown = false;
    box.removeAttribute('list');                       /* the browser's own dropdown would show beside this list */
    box.setAttribute('role', 'combobox');
    box.setAttribute('aria-autocomplete', 'list');
    box.setAttribute('aria-controls', 'jumpfind');
    box.setAttribute('aria-expanded', 'false');

    function flat(s) { return String(s || '').replace(/\\s+/g, ' ').trim(); }
    function heading(h) {
      var t = '';
      for (var c = h.firstChild; c; c = c.nextSibling) {
        if (c.nodeType === 1 && c.classList && c.classList.contains('anc')) continue;
        t += c.textContent;
      }
      return flat(t);
    }
    /* The names: every option of the jump list, as the jump block wrote it ("Heading · Section"). */
    function readNames() {
      names = [];
      var opts = data ? data.querySelectorAll('option') : [];
      for (var i = 0; i < opts.length; i++) {
        var v = flat(opts[i].value || opts[i].textContent), id = opts[i].getAttribute('data-id');
        if (!v || !id) continue;
        var cut = v.lastIndexOf(' \\u00b7 '), name = cut > 0 ? v.slice(0, cut) : v;
        names.push({ id: id, name: name, where: cut > 0 ? v.slice(cut + 3) : '', low: name.toLowerCase(), all: v.toLowerCase() });
      }
    }
    /* The page's text, read once: the text of each block of <main>, in page order, with its section and heading. */
    function readBlocks() {
      blocks = [];
      var main = document.querySelector('main');
      if (!main) return;
      var own = new Map(), sec = '', sub = '', lastP = null, lastOwner = null;
      var w = document.createTreeWalker(main, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, { acceptNode: function (n) {
        if (n.nodeType === 3) return NodeFilter.FILTER_ACCEPT;
        if (SKIP[n.tagName.toUpperCase()] || n.hidden || n.getAttribute('aria-hidden') === 'true' ||
            (n.classList && n.classList.contains('anc'))) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      } });
      for (var n = w.nextNode(); n; n = w.nextNode()) {
        if (n.nodeType === 1) {
          if (n.tagName === 'SECTION' && n.classList.contains('sec')) {
            var h2 = n.querySelector('h2');
            sec = h2 ? heading(h2) : (n.id || '');
            sub = '';
          } else if (n.tagName === 'H3') sub = heading(n);
          continue;
        }
        if (!/\\S/.test(n.data)) continue;
        var p = n.parentNode, owner;
        if (p === lastP) owner = lastOwner;
        else {
          owner = p.closest ? p.closest(BLOCK) : null;
          if (!owner || !main.contains(owner)) owner = p;
          lastP = p; lastOwner = owner;
        }
        var rec = own.get(owner);
        if (!rec) { rec = { el: owner, parts: [], sec: sec, sub: owner.tagName === 'H3' ? '' : sub }; own.set(owner, rec); blocks.push(rec); }
        rec.parts.push(n.data);
      }
      for (var i = 0; i < blocks.length; i++) {
        var b = blocks[i];
        b.text = flat(b.parts.join(' ')).replace(/ ([,.;:!?])/g, '$1').split(' )').join(')').split('( ').join('(');
        b.low = b.text.toLowerCase();
        b.parts = null;
      }
    }
    function rank(n, q) {
      var i = n.low.indexOf(q);
      if (i === 0) return 0;
      if (i > 0) return ' (-/,\\u00b7'.indexOf(n.low.charAt(i - 1)) >= 0 ? 1 : 2;
      return n.all.indexOf(q) >= 0 ? 3 : -1;
    }
    function find(q) {
      var low = q.toLowerCase(), byRank = [[], [], [], []], hitIds = {}, hitNames = {}, out = { names: [], texts: [], more: 0 };
      for (var i = 0; i < names.length; i++) { var r = rank(names[i], low); if (r >= 0) byRank[r].push(names[i]); }
      out.names = byRank[0].concat(byRank[1], byRank[2], byRank[3]).slice(0, NAMES);
      for (i = 0; i < out.names.length; i++) { hitIds[out.names[i].id] = 1; hitNames[out.names[i].low] = 1; }
      for (i = 0; i < blocks.length; i++) {
        var b = blocks[i];
        if (b.low.indexOf(low) < 0) continue;
        if (/^H[1-6]$/.test(b.el.tagName) && ((b.el.id && hitIds[b.el.id]) || hitNames[b.low])) continue;   /* a name above */
        if (out.texts.length < TEXTS) out.texts.push(b); else out.more++;
      }
      return out;
    }
    /* The snippet: some words before the hit, the hit, some after. */
    function snippet(b, q) {
      var t = b.text, i = b.low.indexOf(q.toLowerCase()), a = Math.max(0, i - 40), z = Math.min(t.length, i + q.length + 80);
      if (a > 0) { var s = t.indexOf(' ', a); if (s >= 0 && s < i) a = s + 1; }
      if (z < t.length) { var e = t.lastIndexOf(' ', z); if (e > i + q.length) z = e; }
      return [(a > 0 ? '\\u2026' : '') + t.slice(a, i), t.slice(i, i + q.length), t.slice(i + q.length, z) + (z < t.length ? '\\u2026' : '')];
    }
    function el(tag, cls, text) {
      var e = document.createElement(tag);
      if (cls) e.className = cls;
      if (text) e.textContent = text;
      return e;
    }
    function option(item, top, bottom) {
      var o = el('div', 'jf-opt');
      o.setAttribute('role', 'option');
      o.id = 'jf-' + items.length;
      o.setAttribute('aria-selected', 'false');
      o.setAttribute('data-i', String(items.length));
      o.appendChild(top);
      if (bottom) o.appendChild(bottom);
      items.push(item);
      list.appendChild(o);
    }
    function show(q) {
      var got = find(q);
      list.textContent = '';
      items = []; at = -1;
      if (got.names.length) {
        list.appendChild(el('span', 'eyebrow jf-grp', 'Headings'));
        got.names.forEach(function (n) { option({ id: n.id }, el('span', 'jf-name', n.name), n.where ? el('span', 'jf-where', n.where) : null); });
      }
      if (got.texts.length) {
        var total = got.texts.length + got.more;
        list.appendChild(el('span', 'eyebrow jf-grp', 'In the page' + (got.more ? ' \\u00b7 first ' + got.texts.length + ' of ' + total : '')));
        got.texts.forEach(function (b) {
          var p = snippet(b, q), s = el('span', 'jf-snip');
          s.appendChild(document.createTextNode(p[0]));
          s.appendChild(el('mark', '', p[1]));
          s.appendChild(document.createTextNode(p[2]));
          option({ el: b.el }, s, el('span', 'jf-where', b.sub && b.sub !== b.sec ? b.sec + ' \\u00b7 ' + b.sub : b.sec));
        });
      }
      if (!items.length) list.appendChild(el('div', 'jf-none', 'Nothing on the page holds \\u201c' + q + '\\u201d.'));
      list.hidden = false;
      shown = true;
      box.setAttribute('aria-expanded', 'true');
      box.removeAttribute('aria-activedescendant');
      list.scrollTop = 0;
      place();
    }
    function close() {
      if (timer) { clearTimeout(timer); timer = 0; }
      list.hidden = true;
      shown = false;
      items = []; at = -1;
      box.setAttribute('aria-expanded', 'false');
      box.removeAttribute('aria-activedescendant');
    }
    /* Under the box (above it when the window has more room there), inside the window, never over the box. */
    function place() {
      if (!shown) return;
      var r = box.getBoundingClientRect(), vw = document.documentElement.clientWidth, vh = window.innerHeight;
      var rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
      var width = Math.min(Math.max(r.width, 34 * rem), vw - 16), left = Math.min(Math.max(8, r.left), vw - 8 - width);
      var below = vh - r.bottom - 12, above = r.top - 12;
      list.style.left = left + 'px';
      list.style.width = width + 'px';
      if (below >= 12 * rem || below >= above) {
        list.style.top = (r.bottom + 4) + 'px'; list.style.bottom = 'auto'; list.style.maxHeight = Math.max(below, 0) + 'px';
      } else {
        list.style.top = 'auto'; list.style.bottom = (vh - r.top + 4) + 'px'; list.style.maxHeight = above + 'px';
      }
    }
    function mark(i) {
      var opts = list.querySelectorAll('[role="option"]');
      if (!opts.length) return;
      at = (i + opts.length) %% opts.length;
      for (var k = 0; k < opts.length; k++) opts[k].setAttribute('aria-selected', String(k === at));
      box.setAttribute('aria-activedescendant', opts[at].id);
      var o = opts[at], top = o.offsetTop, bot = top + o.offsetHeight;
      if (top < list.scrollTop) list.scrollTop = top - 4;
      else if (bot > list.scrollTop + list.clientHeight) list.scrollTop = bot - list.clientHeight + 4;
    }
    function update() {
      if (timer) { clearTimeout(timer); timer = 0; }
      var q = flat(box.value);
      if (!q) { close(); return; }
      if (!names) readNames();
      if (!blocks) readBlocks();
      show(q);
    }
    /* Go to a hit: one step of the window's history, as the Jump box always made it. */
    function go(item) {
      close();
      box.value = '';
      box.blur();
      var hit = item.el || document.getElementById(item.id);
      if (!hit) return;
      var t = hit;
      while (t && !t.id) t = t.parentElement;
      if (t && t.id && location.hash !== '#' + encodeURIComponent(t.id) && location.hash !== '#' + t.id) location.hash = t.id;
      else if (!item.el) {                           /* the address names it already: no new step, the view goes there */
        for (var p = hit; p; p = p.parentElement) if (p.tagName === 'DETAILS' && !p.open) p.open = true;
        hit.scrollIntoView({ block: 'start' });
      }
      if (!item.el) return;
      for (var q = hit.parentElement; q; q = q.parentElement) if (q.tagName === 'DETAILS' && !q.open) q.open = true;
      requestAnimationFrame(function () { hit.scrollIntoView({ block: 'center' }); });
    }
    box.addEventListener('input', function () {
      if (timer) clearTimeout(timer);
      if (!flat(box.value)) { close(); return; }
      timer = setTimeout(update, WAIT);
    });
    box.addEventListener('keydown', function (e) {
      if (e.isComposing) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (!shown) update();
        if (shown && items.length) { e.preventDefault(); mark(at < 0 && e.key === 'ArrowUp' ? -1 : at + (e.key === 'ArrowDown' ? 1 : -1)); }
      } else if (e.key === 'Enter') {
        e.preventDefault();
        if (timer || !shown) update();
        if (shown && items.length) go(items[at >= 0 ? at : 0]);
      } else if (e.key === 'Escape') {
        if (shown) { e.preventDefault(); close(); }
        else if (box.value) { e.preventDefault(); box.value = ''; }
      }
    });
    box.addEventListener('focus', function () {
      if (!blocks) setTimeout(function () { if (!names) readNames(); if (!blocks) readBlocks(); }, 0);
      if (flat(box.value)) update();
    });
    box.addEventListener('blur', close);
    list.addEventListener('mousedown', function (e) { e.preventDefault(); });   /* the box keeps the focus */
    list.addEventListener('click', function (e) {
      var o = e.target.closest ? e.target.closest('[role="option"]') : null;
      if (o && items[+o.getAttribute('data-i')]) go(items[+o.getAttribute('data-i')]);
    });
    window.addEventListener('resize', place);
    document.addEventListener('scroll', place, { capture: true, passive: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
</script>""" % SEARCH_LIMITS


def b_search(ctx, arg):
    return SEARCH_HTML + "\n" + SEARCH_SCRIPT


BLOCKS = {
    "stamp": b_stamp, "now-next": b_now_next, "now-objectives": b_now_objectives, "now-orders": b_now_orders,
    "now-where": b_now_where, "ore-facts": b_ore_facts, "ore-refine": b_ore_refine, "ore-held": b_ore_held,
    "ore-places": b_ore_places, "ore-prices": b_ore_prices, "ore-uses": b_ore_uses, "ore-index": b_ore_index,
    "ore-chips": b_ore_chips, "ore-loadout": b_ore_loadout,
    "recipe-held": b_recipe_held, "held-other": b_held_other, "standing": b_standing, "methods": b_methods,
    "refineries": b_refineries, "lookalikes": b_lookalikes,
    "controls-open": b_controls_open, "journal-day": b_journal_day, "now-latest": b_now_latest,
    "now-calls": b_now_calls, "now-checks": b_now_checks,
    "bp-owned": b_bp_owned, "bp-reach": b_bp_reach, "bp-craftable": b_bp_craftable, "bp-catalog": b_bp_catalog,
    "bp-group": b_bp_group, "bp-pools": b_bp_pools,
    "steps": b_steps, "steps-script": b_steps_script, "search": b_search, "toc": b_toc, "jump": b_jump,
}
ORDER = list(BLOCKS)            # the jump list, last, reads every heading, those the other blocks wrote included
# The eight blocks every ore card holds, once each, for its own ore.
CARD_BLOCKS = ("ore-chips", "ore-places", "ore-loadout", "ore-facts", "ore-refine", "ore-prices", "ore-uses", "ore-held")
NEEDS_ARG = set(CARD_BLOCKS) | {"recipe-held", "journal-day", "standing", "bp-group"}
# The blocks the page cannot do without, each exactly once: without one, its figures would be typed by hand.
# Besides these: every ore of ores.json has one card, and every card holds its own CARD_BLOCKS; every journal day its
# journal-day; every recipe in the state file has a recipe-held somewhere; every standing with an id its ladder; every
# group of the blueprint catalog its bp-group (BP_GROUPS).
REQUIRED = ("stamp", "now-next", "now-objectives", "now-orders", "now-where", "now-calls", "now-checks", "now-latest",
            "methods", "refineries", "lookalikes", "controls-open", "held-other", "ore-index", "bp-owned", "bp-reach", "bp-craftable",
            "bp-catalog", "bp-pools", "steps", "steps-script", "search", "toc", "jump")


# ====================================================================== finding and rewriting the blocks
def find_blocks(page):
    """[(name, arg, begin_start, body_start, body_end, end_end)], and the marker problems."""
    out, errs = [], []
    markers = sorted([(m.start(), "begin", m) for m in BEGIN_RE.finditer(page)] + [(m.start(), "end", m) for m in END_RE.finditer(page)],
                     key=lambda x: x[0])
    known = {m.start() for _p, _k, m in markers}
    for m in ANY_MARKER_RE.finditer(page):
        if m.start() not in known:
            errs.append(f"line {page.count(chr(10), 0, m.start()) + 1}: a gp marker that is not '<!-- gp:begin name [arg] -->' or '<!-- gp:end name [arg] -->'")
    open_ = None

    def lineno(pos):
        return page.count("\n", 0, pos) + 1

    for pos, kind, m in markers:
        if kind == "begin":
            if open_ is not None:
                errs.append(f"line {lineno(pos)}: gp:begin {m.group(1)} inside the block {open_[1].group(1)}")
                continue
            open_ = (pos, m)
        else:
            if open_ is None:
                errs.append(f"line {lineno(pos)}: gp:end {m.group(1)} with no begin")
                continue
            bm = open_[1]
            if (m.group(1), m.group(2)) != (bm.group(1), bm.group(2)):
                errs.append(f"line {lineno(pos)}: gp:end {m.group(1)} {m.group(2) or ''} closes gp:begin {bm.group(1)} {bm.group(2) or ''}".replace("  ", " "))
            out.append((bm.group(1), bm.group(2), open_[0], bm.end(), m.start(), m.end()))
            open_ = None
    if open_ is not None:
        errs.append(f"line {page.count(chr(10), 0, open_[0]) + 1}: gp:begin {open_[1].group(1)} is never ended")
    for name, arg, b0, *_ in out:
        if name not in BLOCKS:
            errs.append(f"line {lineno(b0)}: unknown block {name!r}")
        elif (name in NEEDS_ARG) != bool(arg):
            errs.append(f"line {lineno(b0)}: block {name} " + ("needs an argument" if name in NEEDS_ARG else "takes no argument"))
    return out, errs


def block_spans(page):
    blocks, _ = find_blocks(page)
    return [(b[2], b[5]) for b in blocks]


def _indent_before(page, pos):
    line_start = page.rfind("\n", 0, pos) + 1
    lead = page[line_start:pos]
    return lead if lead.strip() == "" else ""


def render(page, state, paths, tree=None):
    """The page with every block rewritten, and {block label: problem} for blocks that could not be made. `tree` is the
    page as parsed already, when the caller has it."""
    blocks, errs = find_blocks(page)
    if errs:
        raise BlockError("; ".join(errs))
    ctx = Ctx(state, paths, page, tree)
    problems = {}
    for name in ORDER:
        if name == "jump" and ctx.tree.text != ctx.page:     # the jump list reads the headings the other blocks wrote
            ctx.refresh_tree()
        blocks, _ = find_blocks(ctx.page)
        edits = []
        for b in blocks:
            if b[0] != name:
                continue
            label = f"{b[0]} {b[1]}" if b[1] else b[0]
            try:
                body = BLOCKS[name](ctx, b[1])
            except BlockError as e:
                problems[label] = str(e)
                continue
            except Exception as e:                      # a block never stops the others with a traceback
                problems[label] = f"could not be made ({type(e).__name__}: {e})"
                continue
            if ANY_MARKER_RE.search(body):
                raise BlockError(f"block {label} wrote a gp marker")
            edits.append((b[3], b[4], "\n" + body + "\n" + _indent_before(ctx.page, b[2])))
        for start, end, new in reversed(edits):      # from the end, so the offsets before stay right
            ctx.page = ctx.page[:start] + new + ctx.page[end:]
    return ctx.page, problems


# ====================================================================== plan.json
def done_day(o, updated):
    """The day an objective's `done` names ("Dec 3"), in the year of `updated`, or the year before for a day after it
    (as a journal day is read); None when `done` is missing or names no day."""
    m = re.match(r"([A-Z][a-z]{2}) (\d{1,2})\Z", o.get("done") or "")
    if not m or m.group(1) not in MONTHS:
        return None
    up = datetime.datetime.fromisoformat(updated)
    mon, d = MONTHS.index(m.group(1)) + 1, int(m.group(2))
    try:
        return datetime.date(up.year - 1 if (mon, d) > (up.month, up.day) else up.year, mon, d)
    except ValueError:
        return None


def plan_objectives(state, cuts=None):
    """The objectives plan.json gets, as (index in the state file, objective) in the state file's order: every one not
    done, then the newest done ones, up to MAX_OBJECTIVES (the dashboard keeps no more). Newest is by the day `done`
    names, because the state file's order is not the order they were done in; a done objective that names no day
    counts as the oldest, and of two done the same day the one earlier in the state file is kept. Each one left out
    is listed in `cuts` when it is given; the page keeps them all. Keeping the state file's order keeps the
    dashboard's current objective (the first in progress, else the first not done) the same. More objectives not
    done than the dashboard keeps is a BlockError naming the count."""
    objs = list(enumerate(state["objectives"]))
    open_ = [(i, o) for i, o in objs if o["status"] != "done"]
    if len(open_) > MAX_OBJECTIVES:
        raise BlockError(f"state.objectives: {len(open_)} objectives are not done (planned, in progress or blocked), "
                         f"and the dashboard keeps at most {MAX_OBJECTIVES} (MAX_LIST in dashboard/scdash/plan.py); "
                         f"mark one done, or take one out of the state file")
    room = MAX_OBJECTIVES - len(open_)
    newest = sorted(((i, o) for i, o in objs if o["status"] == "done"),
                    key=lambda io: done_day(io[1], state["updated"]) or datetime.date.min, reverse=True)
    keep = {i for i, _ in newest[:room]}
    if cuts is not None:
        for i, o in sorted(newest[room:]):
            cuts.append(f"objectives[{i}] ({o['id']}, done {o.get('done') or 'on no day given'}): left out, as the "
                        f"dashboard keeps {MAX_OBJECTIVES} objectives (the open ones, then the newest done); the page "
                        f"keeps it")
    return [(i, o) for i, o in objs if o["status"] != "done" or i in keep]


def plan_from_state(state, cuts=None):
    """The dashboard's plan (dashboard/data/plan.json), whole, from the state file. A text longer than plan.py
    keeps is cut at a word, and the cut is listed in `cuts` when it is given."""
    p = state["plan"]
    objectives = []
    for i, o in plan_objectives(state, cuts):
        w = f"objectives[{i}]"
        d = {"id": o["id"], "title": cut_words(o["title"], MAX_TEXT, cuts, w + ".title"), "status": o["status"]}
        if o.get("next_step"):
            d["next_step"] = cut_words(o["next_step"], MAX_TEXT, cuts, w + ".next_step")
        if o.get("materials"):
            mats = []
            for j, m in enumerate(o["materials"]):
                floor = m.get("min_quality", 0)
                held = sum((dec(l["scu"]) for l in state["lots"] if l["ore"] == m["ore"] and counted(l, floor) == "counted"),
                           Decimal(0))
                x = {"name": cut_words(m["ore"], MAX_LABEL, cuts, f"{w}.materials[{j}].ore"), "need_scu": float(Decimal(m["need_scu"])),
                     "held_scu": float(Decimal(two(held)))}
                if "min_quality" in m:
                    x["min_quality"] = m["min_quality"]
                mats.append(x)
            d["materials"] = mats
        objectives.append(d)
    timers = [{"id": f"order-{o['id']}", "kind": "refinery",
               "label": cut_words(o["label"], MAX_LABEL, cuts, f"orders[{i}].label"),
               "location": cut_words(o["station"], MAX_LABEL, cuts, f"orders[{i}].station"), "ready_at": o["ready_at"]}
              for i, o in enumerate(state["orders"])]
    out = {"_about": "The user's plan for the dashboard, written whole by tools/gameplan.py from gameplan/data/state.json. "
                     "Edit the state file and run the tool; never edit this file by hand. Never committed.",
           "schema": 1, "updated": state["updated"]}
    for k in ("preflight", "notes"):
        if k in p:
            out[k] = [cut_words(x, MAX_TEXT, cuts, f"plan.{k}[{i}]") for i, x in enumerate(p[k])]
    if p.get("refine_method"):
        out["refine_method"] = p["refine_method"]
    out["objectives"] = objectives
    if p.get("current_run"):
        out["current_run"] = p["current_run"]
    out["runs"] = p.get("runs", [])
    out["timers"] = timers
    out["sell"] = p.get("sell", [])
    return out


def plan_bytes(plan):
    return (json.dumps(plan, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def dashboard_plan_module(paths):
    d = str(paths.dashboard)
    if d not in sys.path:
        sys.path.insert(0, d)
    try:
        from scdash import plan as dplan            # noqa: E402  (the dashboard's own loader)
    except Exception as e:                           # pragma: no cover - only without the dashboard
        raise BlockError(f"cannot load the dashboard's plan.py from {paths.dashboard} ({e})")
    return dplan


def plan_left_out(plan, paths):
    """What the dashboard's plan.normalize() would leave out or change, in its own words ('' when nothing)."""
    dplan = dashboard_plan_module(paths)
    _norm, skipped = dplan.normalize(plan)
    return dplan.left_out(skipped) if skipped else ""


# ====================================================================== writing
def atomic_write(path, data, tries=25, wait=0.1):
    """Write `data` (bytes) to `path` through a temporary file beside it and a rename, so a reader never sees
    half a file. A reader that holds the old file open (Windows) gets a few retries."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        for i in range(tries):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if i == tries - 1:
                    raise
                time.sleep(wait)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def history_copy(history, src, stem, suffix, stamp):
    """Copy `src` into history/ as <stem>.<stamp><suffix> (a second one in the same second gets -2, -3...)."""
    history.mkdir(parents=True, exist_ok=True)
    dest = history / f"{stem}.{stamp}{suffix}"
    n = 2
    while dest.exists():
        dest = history / f"{stem}.{stamp}-{n}{suffix}"
        n += 1
    shutil.copy2(src, dest)
    return dest


COPY_RE = re.compile(r"state\.([0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6})(?:-([0-9]+))?\.json\Z")


def newest_state_copy(history):
    """The newest copy of the state file in history/, by its stamp and then its -2, -3 (a name sort would put
    state.<stamp>-2.json before state.<stamp>.json)."""
    copies = []
    for p in (history.iterdir() if history.exists() else []):
        m = COPY_RE.match(p.name)
        if m:
            copies.append((m.group(1), int(m.group(2) or 1), p))
    return max(copies)[2] if copies else None


def build(paths, out=print, then_check=True):
    """Rewrite the blocks, write plan.json, keep copies of what changes; then check (unless `then_check` is false: refresh
    runs the check as its own step). Returns an exit code."""
    state, errs = load_state(paths.state)
    if errs:
        for e in errs:
            out("STATE  " + e)
        out("build: nothing written (the state file does not fit its shape)")
        return 1
    try:
        raw, old_page, crlf = read_page(paths.page)
        new_page, problems = render(old_page, state, paths)
        cuts = []
        plan = plan_from_state(state, cuts)
        left = plan_left_out(plan, paths)
    except (OSError, BlockError) as e:
        out(f"build: nothing written ({e})")
        return 1
    except Exception as e:                                  # never a traceback, and never half a build
        out(f"build: nothing written (an error in the tool: {type(e).__name__}: {e})")
        return 1
    if problems:
        for k, v in problems.items():
            out(f"BLOCK  {k}: {v}")
        out("build: nothing written")
        return 1
    if left:
        out(f"build: nothing written (the dashboard's plan.normalize() would leave out {left})")
        return 1
    # The page as built is checked in memory first: a build writes nothing it would then report as broken.
    probs = page_problems(new_page, state, paths, built=True) + pinned_history_problems(state, paths)
    if probs:
        for p in probs:
            out("FAIL   " + p)
        out(f"build: nothing written (the page as built would fail {len(probs)} check{'s' if len(probs) != 1 else ''})")
        return 1
    for c in cuts:
        out(f"cut    plan.json, {c}")
    pdata = plan_bytes(plan)
    new_raw = (new_page.replace("\n", "\r\n") if crlf else new_page).encode("utf-8")
    old_plan = paths.plan_out.read_bytes() if paths.plan_out.exists() else None
    page_changes = new_raw != raw
    plan_changes = pdata != old_plan
    if page_changes or plan_changes:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
        if page_changes:
            out(f"kept   {history_copy(paths.history, paths.page, paths.page.stem, paths.page.suffix, stamp)}")
        if plan_changes and old_plan is not None:
            out(f"kept   {history_copy(paths.history, paths.plan_out, 'plan', '.json', stamp)}")
        last = newest_state_copy(paths.history)
        if last is None or last.read_bytes() != paths.state.read_bytes():
            out(f"kept   {history_copy(paths.history, paths.state, 'state', '.json', stamp)}")
        if page_changes:
            atomic_write(paths.page, new_raw)
            out(f"wrote  {paths.page}")
        if plan_changes:
            atomic_write(paths.plan_out, pdata)
            out(f"wrote  {paths.plan_out}")
    else:
        out("build: nothing changed")
    return check(paths, out) if then_check else 0


def read_page(path):
    """(the bytes on disk, the text with \\n line ends, whether the file uses \\r\\n): a build keeps the page's own
    line ends."""
    raw = Path(path).read_bytes()
    if len(raw) > MAX_PAGE_BYTES:
        raise BlockError(f"{path}: {len(raw):,} bytes; the tool reads a page of at most {MAX_PAGE_BYTES:,}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise BlockError(f"{path}: not UTF-8 text ({e.reason} at byte {e.start})")
    nl = text.find("\n")
    crlf = nl > 0 and text[nl - 1] == "\r"
    return raw, text.replace("\r\n", "\n"), crlf


# ====================================================================== the checks
# Every attribute that names something to load or open. A value that is not "#...", "data:" or a relative path is
# refused: a scheme ("https:", "http:x", "file:", "javascript:"), "//host", a UNC path or an absolute one.
URL_ATTRS = ("src", "href", "srcset", "poster", "data", "action", "formaction", "xlink:href", "background", "ping",
             "cite", "longdesc", "manifest", "icon", "codebase", "archive", "usemap", "lowsrc", "dynsrc")
SCHEME_RE = re.compile(r"\s*([a-z][a-z0-9+.-]*):", re.I)
SCRIPT_NET_RE = re.compile(r"\b(?:fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|importScripts)\b|\bimport\s*\(|"
                           r"\b(?:https?|wss?|ftp):", re.I)
CSS_URL_RE = re.compile(r"url\(\s*(['\"]?)(.*?)\1\s*\)|image-set\(([^)]*)\)", re.I | re.S)


def url_problem(v):
    """Why a reference in the page is not local ('' when it is): the page loads nothing from the network and
    points only at files beside it."""
    v = (v or "").strip()
    if not v or v.startswith("#"):
        return ""
    m = SCHEME_RE.match(v)
    if m:
        if m.group(1).lower() == "data":
            return ""
        if len(m.group(1)) == 1:
            return "an absolute path (a drive letter)"
        return f"reaches the network or leaves the page ({m.group(1).lower()}:)"
    if v.startswith(("//", "\\\\", "/\\", "\\/")):
        return "reaches the network (//host)"
    if v.startswith(("/", "\\")):
        return "an absolute path"
    return ""


def _urls(attr, v):
    """The references inside one attribute value: srcset and ping hold several."""
    if attr == "srcset":
        return [part.strip().split()[0] for part in v.split(",") if part.strip()]
    if attr == "ping":
        return v.split()
    return [v]


def css_urls(css):
    """Every url() and image-set() reference in a piece of CSS."""
    out = []
    for m in CSS_URL_RE.finditer(css):
        if m.group(3) is not None:
            for a, b in re.findall(r"['\"]([^'\"]*)['\"]|url\(\s*['\"]?([^'\")\s]*)", m.group(3)):
                if (a or b).strip():
                    out.append((a or b).strip())
        else:
            out.append(m.group(2).strip())
    return out


def local_path(v):
    """The file a local reference names, percent-escapes decoded ('' for "#..." and data:)."""
    v = v.strip()
    if not v or v.startswith("#") or v.lower().startswith("data:"):
        return ""
    return urllib.parse.unquote(v.split("#")[0].split("?")[0])


def check_tags(tree):
    return [f"tags: {e}" for e in tree.errors]


def check_ids(tree):
    probs = []
    ids = {}
    for n in tree.root.walk():
        if "id" in n.attrs:
            ids.setdefault(n.attrs["id"], []).append(n)
    for i, ns in sorted(ids.items()):
        if len(ns) > 1:
            probs.append(f"ids: {i!r} is used {len(ns)} times (lines {', '.join(str(tree.line_of(n.start)) for n in ns)})")
    for n in tree.root.walk():
        for attr in ("href", "data-id"):
            v = n.get(attr)
            if v is None:
                continue
            target = v[1:] if attr == "href" and v.startswith("#") else v if attr == "data-id" else None
            if target is not None and target not in ids:
                probs.append(f"links: line {tree.line_of(n.start)} points to #{target}, and no element has that id")
    return probs


def check_pinned(tree, state):
    ids = tree.by_id()
    return [f"pinned: the id {i!r} is gone (it must stay: links from elsewhere use it)" for i in state.get("pinned_ids", []) if i not in ids]


def pinned_history_problems(state, paths):
    """A pinned id is never dropped: the list in the state file must hold every id of the newest copy in history/."""
    last = newest_state_copy(paths.history)
    if last is None:
        return []
    try:
        old = json.loads(last.read_text(encoding="utf-8")).get("pinned_ids") or []
    except (OSError, ValueError, AttributeError) as e:
        return [f"pinned: cannot read {last.name} to compare the pinned ids ({e})"]
    now = set(state.get("pinned_ids") or [])
    return [f"pinned: {i!r} was pinned in {last.name} and is gone from state.pinned_ids (a pinned id is never dropped)"
            for i in old if isinstance(i, str) and i not in now]


def check_files(tree, page, page_dir):
    probs = []
    base = Path(page_dir).resolve()

    def look(line, v):
        path = local_path(v)
        if not path or url_problem(v):
            return
        target = (base / path).resolve()
        if base not in target.parents and target != base:
            probs.append(f"files: line {line}: {v} is outside the page's folder")
        elif not target.exists():
            probs.append(f"files: line {line}: {v} is not on disk")
    for n in tree.root.walk():
        line = tree.line_of(n.start)
        for attr in ("src", "href", "srcset", "poster"):
            v = n.get(attr)
            if v:
                for u in _urls(attr, v):
                    look(line, u)
        for u in css_urls(n.get("style") or ""):
            look(line, u)
    for m in re.finditer(r"<style[^>]*>(.*?)</style>", page, re.S | re.I):
        for u in css_urls(m.group(1)):
            look(page.count("\n", 0, m.start(1)) + 1, u)
    return probs


def check_network(page, tree):
    probs = []
    for n in tree.root.walk():
        line = tree.line_of(n.start)
        for attr in URL_ATTRS:
            v = n.get(attr)
            if v:
                for u in _urls(attr, v):
                    why = url_problem(u)
                    if why:
                        probs.append(f"network: line {line}: <{n.tag} {attr}=\"{v[:60]}\"> {why}")
                        break
        if "srcdoc" in n.attrs:
            probs.append(f"network: line {line}: <{n.tag} srcdoc> embeds another page")
        if n.tag == "meta" and (n.get("http-equiv") or "").lower() == "refresh":
            probs.append(f"network: line {line}: a meta refresh sends the page elsewhere")
        if n.tag == "base":
            probs.append(f"network: line {line}: <base> moves every link of the page")
        for u in css_urls(n.get("style") or ""):
            why = url_problem(u)
            if why:
                probs.append(f"network: line {line}: a style url() {why}")
        if n.tag == "script":
            m = SCRIPT_NET_RE.search(tree.inner_html(n))
            if m:
                probs.append(f"network: line {line}: the script uses {m.group(0)!r}")
    for m in re.finditer(r"<style[^>]*>(.*?)</style>", page, re.S | re.I):
        css = m.group(1)
        for u in css_urls(css):
            why = url_problem(u)
            if why:
                probs.append(f"network: line {page.count(chr(10), 0, m.start(1)) + 1}: the stylesheet loads {u[:60]} ({why})")
        for imp in re.finditer(r"@import\s*(?:url\()?\s*['\"]?([^'\";)\s]*)", css, re.I):
            probs.append(f"network: line {page.count(chr(10), 0, m.start(1) + imp.start()) + 1}: the stylesheet loads "
                         f"{imp.group(1) or 'another file'} (the page is one file: no @import)")
    return probs


def check_marks(tree):
    probs = []
    for n in tree.root.walk():
        if "src" in n.classes:                             # any element: <small class="src x"> is the old tag too
            probs.append(f"marks: line {tree.line_of(n.start)}: an old source tag <{n.tag} class=\"{n.get('class')}\">"
                         f"{tree.text_of(n)[:30]}</{n.tag}>; write one of the five marks instead (<span class=\"k ref\">ref · UEX</span>)")
            continue
        if "k" not in n.classes:
            continue
        kinds = [c for c in n.classes if c != "k"]
        line = tree.line_of(n.start)
        if len(kinds) != 1 or kinds[0] not in KINDS:
            probs.append(f"marks: line {line}: a mark of an unknown kind (class=\"{n.get('class')}\"; the kinds are {', '.join(KINDS)})")
            continue
        text = tree.text_of(n)
        if not (text == KINDS[kinds[0]] or text.startswith(KINDS[kinds[0]] + " · ")):
            probs.append(f"marks: line {line}: a {kinds[0]} mark must start with the word \"{KINDS[kinds[0]]}\", not {text[:30]!r}")
    return probs


def _real_day(mmdd):
    """A day given as MMDD exists in some year (Feb 29 counts: a leap year is checked by the journal-day block)."""
    try:
        datetime.date(2000, int(mmdd[:2]), int(mmdd[2:]))
        return True
    except ValueError:
        return False


def check_journal(tree):
    probs = []
    sec = tree.by_id().get("journal")
    if sec is None:
        return ["journal: no element with id 'journal'"]
    days = sec.find_all(lambda n: n.tag == "details" and "day" in n.classes)
    in_day = set()
    for day in days:
        line = tree.line_of(day.start)
        dm = DAY_ID_RE.match(day.get("id", ""))
        if not dm or not _real_day(dm.group(1)):
            probs.append(f"journal: line {line}: a day needs id=\"day-MMDD\" with a real month and day, not {day.get('id', '')!r}")
            continue
        ns = []
        for li in day.find_all(lambda n: n.tag == "li" and n.parent is not None and "log" in n.parent.classes):
            in_day.add(li.start)
            ll = tree.line_of(li.start)
            m = ENTRY_ID_RE.match(li.get("id", ""))
            if not m:
                probs.append(f"journal: line {ll}: an entry needs id=\"j-MMDD-n\"")
                continue
            if m.group(1) != dm.group(1):
                probs.append(f"journal: line {ll}: entry {li.get('id')} sits in day-{dm.group(1)}")
            if li.first(lambda n: n.tag == "time") is None:
                probs.append(f"journal: line {ll}: entry {li.get('id')} has no <time>")
            hl = li.first(lambda n: n.tag == "b" and "hl" in n.classes)
            if hl is None or not tree.text_of(hl):
                probs.append(f"journal: line {ll}: entry {li.get('id')} has no headline (<b class=\"hl\">)")
            ns.append(int(m.group(2)))
        if ns and ns != list(range(len(ns), 0, -1)):
            probs.append(f"journal: line {line}: day-{dm.group(1)} numbers its entries {ns}; newest first, counting down to 1")
    for li in sec.find_all(lambda n: n.tag == "li" and n.parent is not None and "log" in n.parent.classes):
        if li.start not in in_day and not any(a.tag == "details" and "day" in a.classes for a in li.ancestors()):
            probs.append(f"journal: line {tree.line_of(li.start)}: an entry outside any day (<details class=\"day\">)")
    return probs


def check_required(tree, blocks, state):
    """The blocks the page cannot do without (REQUIRED, the ore cards', the journal days', the recipes')."""
    probs = []
    names = [b[0] for b in blocks]
    for name in REQUIRED:
        n = names.count(name)
        if n != 1:
            probs.append(f"blocks: the page needs the block {name} exactly once, and has it {n} times")
    if names.count("steps") == 1 and names.count("steps-script") == 1:
        at = {b[0]: b[2] for b in blocks if b[0] in ("steps", "steps-script")}
        if at["steps-script"] < at["steps"]:
            probs.append(f"blocks: steps-script at line {tree.line_of(at['steps-script'])} comes before steps at line "
                         f"{tree.line_of(at['steps'])}: the script finds the Back and Forward buttons as it runs, so it "
                         f"goes after them (at the end of the page, after the other scripts)")
    if names.count("search") == 1:                      # the search reads the Jump box and its list (T685)
        ids = tree.by_id()
        box, dl = ids.get("jump"), ids.get("jumplist")
        if box is None or box.tag != "input":
            probs.append('blocks: the search block needs the Jump box, an <input id="jump">, on the page')
        if dl is None or dl.tag != "datalist" or not any(x[0] == "jump" and dl.start <= x[2] < dl.end for x in blocks):
            probs.append('blocks: the search block reads its names from <datalist id="jumplist">, which must hold '
                         'the jump block')

    def inside(node, name, arg):
        return [b for b in blocks if b[0] == name and b[1] == arg and node.start <= b[2] < node.end]
    ores = {}
    for card in tree.root.find_all(lambda n: n.tag == "article" and "ore" in n.classes and n.get("id", "").startswith("ore-")):
        own = {b[1] for b in blocks if b[0] in CARD_BLOCKS and card.start <= b[2] < card.end and b[1]}
        arg = next((a for a in sorted(own) if slug(a) == card.get("id")[4:]), None)
        if arg is None:
            probs.append(f"blocks: the ore card #{card.get('id')} at line {tree.line_of(card.start)} has none of "
                         f"{', '.join(CARD_BLOCKS)} for its ore")
            continue
        ores[slug(arg)] = card
        for name in CARD_BLOCKS:
            if len([b for b in blocks if b[0] == name and b[1] and slug(b[1]) == slug(arg) and card.start <= b[2] < card.end]) != 1:
                probs.append(f"blocks: the ore card #{card.get('id')} needs {name} {arg} once")
    for name, arg, b0, *_ in blocks:
        card = ores.get(slug(arg or ""))
        if name in CARD_BLOCKS and (card is None or not card.start <= b0 < card.end):
            probs.append(f"blocks: {name} {arg} at line {tree.line_of(b0)} sits in no ore card for {arg}")
    journal = tree.by_id().get("journal")
    for day in (journal.find_all(lambda n: n.tag == "details" and "day" in n.classes) if journal is not None else []):
        dm = DAY_ID_RE.match(day.get("id", ""))
        if dm and len(inside(day, "journal-day", dm.group(1))) != 1:
            probs.append(f"blocks: the journal day #{day.get('id')} needs journal-day {dm.group(1)} once, inside it")
    for rid in (state or {}).get("recipes") or {}:
        if ("recipe-held", rid) not in {(b[0], b[1]) for b in blocks}:
            probs.append(f"blocks: the recipe {rid!r} of the state file has no recipe-held {rid} on the page")
    for g, word in BP_GROUPS:
        n = sum(1 for b in blocks if (b[0], b[1]) == ("bp-group", g))
        if n != 1:
            probs.append(f"blocks: the blueprint group {word} needs its block, bp-group {g}, once on the page, and has it {n} times")
    for sid in [s["id"] for s in (state or {}).get("standing") or [] if "id" in s]:
        n = sum(1 for b in blocks if (b[0], b[1]) == ("standing", sid))
        if n != 1:
            probs.append(f"blocks: the standing {sid!r} of the state file needs its ladder, standing {sid}, once on the page, "
                         f"and has it {n} times")
    return probs


def check_cards(tree, paths):
    """Every ore of ores.json has exactly one card (article.ore#ore-<slug>), and every card is an ore of it."""
    try:
        ores = json.loads((paths.ref / "ores.json").read_text(encoding="utf-8"))["ores"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"cards: cannot read {paths.ref / 'ores.json'} ({e})"]
    probs, slugs = [], {}
    for name in ores:
        slugs.setdefault(slug(name), []).append(name)
    for s, names in sorted(slugs.items()):
        if len(names) > 1:
            probs.append(f"cards: the ores {', '.join(repr(n) for n in names)} share the anchor #ore-{s}")
    cards, spans = {}, block_spans(tree.text)
    for n in tree.root.walk():                         # a card typed inside a gp block is no card: the build rewrites it
        if n.tag == "article" and "ore" in n.classes and n.get("id", "").startswith("ore-") and not any(a <= n.start < b for a, b in spans):
            cards.setdefault(n.get("id")[4:], []).append(n)
    for s, names in sorted(slugs.items()):
        got = len(cards.get(s, []))
        if got != 1:
            probs.append(f"cards: the ore {names[0]!r} needs one card (article.ore#ore-{s}) and has {got}"
                         + ("; python tools/gameplan.py cards writes the missing ones" if not got else ""))
    for s, ns in sorted(cards.items()):
        if s not in slugs:
            probs.append(f"cards: the card #ore-{s} at line {tree.line_of(ns[0].start)} is for no ore of {paths.ref / 'ores.json'}")
    ids = tree.by_id()
    sec = ids.get("ores")
    groups = {m: ids[f"ores-{m}"] for m in MODE_ORDER if f"ores-{m}" in ids}
    if groups:                                     # once the page has the mode groups, each card sits in its own, in order
        for m, g in groups.items():
            got = [s for s, ns in sorted(cards.items(), key=lambda kv: kv[1][0].start) if len(ns) == 1 and g.start <= ns[0].start < g.end]
            names = [slugs[s][0] for s in got if s in slugs]
            if names != sorted(names, key=lambda n: (n.casefold(), n)):
                probs.append(f"cards: the cards in #ores-{m} are not in alphabetical order ({', '.join(names)}); python tools/gameplan.py cards puts them back")
        for s, ns in sorted(cards.items()):
            if s not in slugs or len(ns) != 1:
                continue
            m = mode_of(ores[slugs[s][0]])
            inside = next((x for x, g in groups.items() if g.start <= ns[0].start < g.end), None)
            if inside != m:
                probs.append(f"cards: the card #ore-{s} sits " + (f"in #ores-{inside}" if inside else "in no group")
                             + f"; {slugs[s][0]} is {MODE_WORD[m].lower()} (#ores-{m})")
    if sec is not None:                            # a card count typed in the section's eyebrow must stay true
        for n in sec.walk():
            if "eyebrow" in n.classes:
                m = re.search(r"([0-9]+) cards?\b", tree.text_of(n))
                count = sum(len(v) for v in cards.values())
                if m and int(m.group(1)) != count:
                    probs.append(f"cards: the Ores eyebrow says {m.group(1)} cards; the section holds {count} "
                                 f"(change the eyebrow by hand to say {count} cards)")
    return probs


EYEBROW_RE = re.compile(r"\b([0-9]+)( cards?\b)")


def ore_card_count(tree):
    """The ore cards written by hand on a page (a card inside a gp block is no card)."""
    spans = block_spans(tree.text)
    return sum(1 for n in tree.root.walk() if n.tag == "article" and "ore" in n.classes and n.get("id", "").startswith("ore-")
               and not any(a <= n.start < b for a, b in spans))


def follow_eyebrow(old_page, new_page):
    """(the new page, what was done): the Ores eyebrow's "N cards" moved to the new count when it was true of the old page
    (N1, review T122). An eyebrow that was already wrong is left as it is; the build's check names it."""
    old_n, tree = ore_card_count(Tree(old_page)), Tree(new_page)
    new_n = ore_card_count(tree)
    sec = tree.by_id().get("ores")
    if sec is None or old_n == new_n:
        return new_page, []
    for n in sec.walk():
        if "eyebrow" not in n.classes or n.inner_end <= n.inner:
            continue
        inner = new_page[n.inner:n.inner_end]
        m = EYEBROW_RE.search(inner)
        if m and int(m.group(1)) == old_n and "<" not in inner:
            new_inner = inner[:m.start(1)] + str(new_n) + inner[m.end(1):]
            if new_n == 1:
                new_inner = new_inner.replace(f"{new_n} cards", f"{new_n} card", 1)
            elif m.group(2) == " card":
                new_inner = new_inner.replace(f"{new_n} card", f"{new_n} cards", 1)
            return (new_page[:n.inner] + new_inner + new_page[n.inner_end:],
                    [f"the Ores eyebrow now says {new_n} card{'' if new_n == 1 else 's'} (it said {old_n})"])
    return new_page, []


def warnings(paths):
    """What the check says without failing: an optional table that is missing, or from another build than the ores."""
    out = []
    try:
        build_ = (json.loads((paths.ref / "ores.json").read_text(encoding="utf-8")).get("_meta") or {}).get("build")
    except (OSError, ValueError, AttributeError):
        build_ = None
    for name, what in (("prices", "the ore cards print no prices"), ("blueprints", "the ore cards print no blueprints")):
        try:
            data = load_optional(paths, name)
        except BlockError:
            continue                                   # an unreadable table is a block problem, reported as such
        if data is None:
            out.append(f"{name}: {paths.optional(name)} is not on this PC; {what}")
            continue
        theirs = (data.get("_meta") or {}).get("build") if isinstance(data.get("_meta"), dict) else None
        if not theirs:
            out.append(f"{name}: {paths.optional(name)} states no build (_meta.build); ores.json is from build {build_ or 'not stated'}")
        elif build_ and theirs != build_:
            out.append(f"{name}: {paths.optional(name)} is from build {theirs}; ores.json is from build {build_}")
    return out


def check_blocks(page, state, paths, tree, built=False):
    blocks, errs = find_blocks(page)
    probs = [f"blocks: {e}" for e in errs]
    if errs:
        return probs
    probs += check_required(tree, blocks, state)
    if not state:
        return probs
    try:
        again, problems = render(page, state, paths, tree)
    except BlockError as e:
        return probs + [f"blocks: {e}"]
    for k, v in problems.items():
        probs.append(f"blocks: {k}: {v}")
    if again != page:
        new_blocks, _ = find_blocks(again)
        old = {(b[0], b[1], i): page[b[3]:b[4]] for i, b in enumerate(blocks)}
        new = {(b[0], b[1], i): again[b[3]:b[4]] for i, b in enumerate(new_blocks)}
        for key in old:
            if old[key] != new.get(key):
                name = f"{key[0]} {key[1]}" if key[1] else key[0]
                line = page.count("\n", 0, blocks[key[2]][2]) + 1
                probs.append(f"blocks: line {line}: {name} " + (
                    "does not settle: built twice it comes out different (a block reads what another writes)" if built
                    else "is out of date or was edited by hand (run build)"))
    return probs


def check_plan(state, paths):
    probs = []
    try:
        plan = plan_from_state(state)
        left = plan_left_out(plan, paths)
    except BlockError as e:
        return [f"plan: {e}"]
    if left:
        probs.append(f"plan: the dashboard's plan.normalize() would leave out {left}")
    if not paths.plan_out.exists():
        probs.append(f"plan: {paths.plan_out} does not exist (run build)")
    elif paths.plan_out.read_bytes() != plan_bytes(plan):
        probs.append(f"plan: {paths.plan_out} is out of date with the state file (run build)")
    return probs


def page_problems(page, state, paths, built=False, tree=None):
    """Every check on one page text (the file, or the page a build made in memory). A check that cannot run is
    itself a problem, never a traceback."""
    tree = tree if tree is not None and tree.text == page else Tree(page)
    runs = [("tags", lambda: check_tags(tree)), ("ids", lambda: check_ids(tree)),
            ("pinned", lambda: check_pinned(tree, state) if state else []),
            ("files", lambda: check_files(tree, page, paths.page.parent)), ("network", lambda: check_network(page, tree)),
            ("marks", lambda: check_marks(tree)), ("journal", lambda: check_journal(tree)),
            ("cards", lambda: check_cards(tree, paths)), ("blocks", lambda: check_blocks(page, state, paths, tree, built))]
    probs = []
    for name, fn in runs:
        try:
            probs += fn()
        except Exception as e:
            probs.append(f"{name}: the check could not run ({type(e).__name__}: {e})")
    return probs


def check(paths, out=print):
    """Every check on the page, the state file and plan.json. Returns 0 when all pass, else 1."""
    probs = []
    state, errs = load_state(paths.state)
    probs += [f"state: {e}" for e in errs]
    if errs:
        state = None
    try:
        _raw, page, _crlf = read_page(paths.page)
    except (OSError, BlockError, ValueError) as e:
        out(f"check: cannot read the page ({e})")
        return 1
    tree = Tree(page)
    probs += page_problems(page, state, paths, tree=tree)
    if state:
        for name, fn in (("pinned", lambda: pinned_history_problems(state, paths)), ("plan", lambda: check_plan(state, paths))):
            try:
                probs += fn()
            except Exception as e:
                probs.append(f"{name}: the check could not run ({type(e).__name__}: {e})")
    for p in probs:
        out("FAIL   " + p)
    for w in warnings(paths):
        out("WARN   " + w)
    blocks, _ = find_blocks(page)
    out(f"check: {len(probs)} problem{'s' if len(probs) != 1 else ''}; {len(blocks)} blocks, "
        f"{len(tree.by_id())} ids, {len(journal_entries(Ctx(state or {}, paths, page, tree)))} journal entries")
    return 1 if probs else 0


# ====================================================================== refresh: after a game patch (C5)
LIVE = ROOT.parents[4] if len(ROOT.parents) > 4 else None       # this repo is LIVE\user\client\0\controls\mappings
CATALOG = ROOT / "tools" / "gameplan_catalog.py"
MANIFEST_MAX = 1024 * 1024                                      # build_manifest.id is read up to this (as gamedata.py does)
CATALOG_TIMEOUT = 3600                                          # seconds before refresh stops the catalog's run
DASHBOARD_ROUTINE = ("the dashboard's tables (dashboard/reference/*.json and dashboard/data/reference/prices.json) have their own "
                     "routine, dashboard/reference/build_reference.py (dashboard/CLAUDE.md), which refresh does not run")
TABLE_WRITER = {"blueprints": "tools/gameplan_catalog.py build writes it (step 1)"}


def default_manifest():
    return LIVE / "build_manifest.id" if LIVE is not None else None


def installed_build(manifest):
    """(the installed build, as build_manifest.id names it in Data.Version, None), or (None, why it is not known)."""
    if manifest is None:
        return None, "no game folder above this repo: pass --manifest"
    p = Path(manifest)
    try:
        with open(p, "rb") as f:
            raw = f.read(MANIFEST_MAX + 1)
    except OSError as e:
        return None, f"cannot read {p} ({e.strerror or e})"
    if len(raw) > MANIFEST_MAX:
        return None, f"{p} is over {MANIFEST_MAX:,} bytes"
    try:
        ver = json.loads(raw.decode("utf-8-sig"))["Data"]["Version"]
    except (ValueError, KeyError, TypeError):
        ver = None
    if not isinstance(ver, str) or not ver.strip():
        return None, f"{p} names no Data.Version"
    return ver.strip(), None


def table_builds(paths):
    """[(name, path, its _meta.build or None, whether the file is there, whether the page can do without it)] for every game
    table the page reads."""
    out = []
    for name, path, optional in (("ores", paths.ref / "ores.json", False), ("refineries", paths.ref / "refineries.json", False),
                                 ("locations", paths.ref / "locations.json", False),
                                 ("contracts", paths.ref / "contracts.json", False), ("mining", paths.ref / "mining.json", False),
                                 ("blueprints", paths.blueprints, True), ("prices", paths.prices, True)):
        if not path.exists():
            out.append((name, path, None, False, optional))
            continue
        try:
            meta = json.loads(path.read_text(encoding="utf-8")).get("_meta")
        except (OSError, ValueError, AttributeError):
            meta = None
        b = meta.get("build") if isinstance(meta, dict) else None
        out.append((name, path, b.strip() if isinstance(b, str) and b.strip() else None, True, optional))
    return out


def run_catalog(paths, out):
    """tools/gameplan_catalog.py build, for the blueprint table at paths.blueprints from the ore table under paths.ref: it
    reads Data.p4k and lowers its own priority. Its lines go to `out`. Returns (its exit code, its last error line)."""
    cmd = [sys.executable, str(CATALOG), "build", "--out", str(paths.blueprints), "--ores", str(paths.ref / "ores.json")]
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, timeout=CATALOG_TIMEOUT,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"),
                              creationflags=NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        return 1, f"no end after {CATALOG_TIMEOUT // 60} minutes, so it was stopped"
    except OSError as e:
        return 1, f"it could not be started ({e})"
    for line in proc.stdout.decode("utf-8", "replace").splitlines():
        if line.strip():
            out("catalog " + line.rstrip())
    errs = [x.strip() for x in proc.stderr.decode("utf-8", "replace").splitlines() if x.strip()]
    return proc.returncode, (errs[-1] if errs else "")


def _stale_tables(paths, ver, out, which):
    """The names of the game tables in `which` that are not from build `ver` (missing, a page table; another build; none
    stated), each said in one line."""
    stale = []
    for name, path, b, there, optional in table_builds(paths):
        if name not in which:
            continue
        if not there:
            out(f"table  {name}: {shown_path(path)} is not on this PC" + ("" if optional else " (the page needs it)"))
            if not optional:
                stale.append(name)
            continue
        if b == ver:
            out(f"table  {name}: build {b}")
            continue
        stale.append(name)
        said = "states no build" if b is None else f"is from build {b}"
        out(f"STALE  {name}: {shown_path(path)} {said}; the game is build {ver}; "
            + TABLE_WRITER.get(name, "the dashboard's routine writes it"))
    return stale


DASHBOARD_TABLES = ("ores", "refineries", "locations", "contracts", "mining", "prices")


def refresh(paths, out=print, manifest=None):
    """After a game patch, one command (DESIGN-CATALOG Q5): first the dashboard's tables against the installed build (one
    from another build stops it before anything is read or written: they have their own routine, review T126 of T129, L1);
    then the blueprint table, build, check, and the blueprint table's build. It stops at the first step that fails, with
    that step's message. Returns an exit code: 0 when every step passed and every table is from the installed build."""
    out("refresh: first the dashboard's tables against the game's build, then 1 tools/gameplan_catalog.py build, 2 build, "
        "3 check, 4 the blueprint table's build; " + DASHBOARD_ROUTINE + ".")
    ver, why = installed_build(manifest if manifest is not None else default_manifest())
    if ver is None:
        out(f"refresh: stopped before step 1: the installed build is not known ({why})")
        return 1
    stale = _stale_tables(paths, ver, out, DASHBOARD_TABLES)
    if stale:
        out(f"refresh: stopped before step 1: {len(stale)} of the dashboard's tables not from the installed build "
            f"({', '.join(stale)}); {DASHBOARD_ROUTINE}: run it, then refresh again")
        return 1
    out("refresh: step 1 of 4, tools/gameplan_catalog.py build (it reads Data.p4k at a lowered priority: one run at a time)")
    rc, msg = run_catalog(paths, out)
    if rc != 0:
        out(f"refresh: stopped at step 1, tools/gameplan_catalog.py build (exit {rc})" + (f": {msg}" if msg else ""))
        return 1
    out("refresh: step 2 of 4, build")
    if build(paths, out, then_check=False) != 0:
        out("refresh: stopped at step 2, build (the lines above say why)")
        return 1
    out("refresh: step 3 of 4, check")
    if check(paths, out) != 0:
        out("refresh: stopped at step 3, check (the lines above say why)")
        return 1
    out("refresh: step 4 of 4, the build the blueprint table is from")
    stale = _stale_tables(paths, ver, out, ("blueprints",))
    if stale:
        out("refresh: stopped at step 4: the blueprint table is not from the installed build")
        return 1
    out(f"refresh: done; every table is from build {ver}")
    return 0


# ====================================================================== cards: a card for every ore
# `cards` writes what the page needs before `build` can fill the ore catalog: the index's shell, one group per way an ore
# is mined (div.block#ores-<mode>), and every card the page lacks (its shell: article, header, the two columns, the eight
# block markers), all cards in their group in alphabetical order. A card already on the page is moved whole: its text
# is kept byte for byte, and only the marker pairs of CARD_BLOCKS it lacks are added to it. A shell is hand territory
# once written; a second run changes nothing.
def _markers(name, arg, indent):
    return [f"{indent}<!-- gp:begin {name} {arg} -->", f"{indent}<!-- gp:end {name} {arg} -->"]


def card_shell(name, o, lead="  "):
    a, s = block_arg(name), slug(name)
    lines = ([f'<article class="ore" id="ore-{s}" data-mode="{mode_of(o)}">',
              f'  <header><h3>{esc(name)} <a class="anc" href="#ore-{s}">#</a></h3>',
              '    <div class="uses">'] + _markers("ore-chips", a, "      ") + ['    </div>', '  </header>',
              '  <div class="ore-body">', '    <div class="ore-col">']
             + _markers("ore-places", a, "      ") + _markers("ore-loadout", a, "      ") + _markers("ore-facts", a, "      ")
             + ['    </div>', '    <div class="ore-col">', '      <div class="part">', '        <h4>Where to refine</h4>']
             + _markers("ore-refine", a, "        ") + ['      </div>']
             + _markers("ore-prices", a, "      ") + _markers("ore-uses", a, "      ")
             + ['      <div class="part">', '        <h4>What you hold</h4>'] + _markers("ore-held", a, "        ")
             + ['      </div>', '    </div>', '  </div>', '</article>'])
    return "\n".join(lead + line for line in lines)


def group_shell(mode, lead="  "):
    gid = f"ores-{mode}"
    return (f'{lead}<div class="block" id="{gid}" data-mode="{mode}">\n'
            f'{lead}  <div class="bh"><h3>{MODE_WORD[mode]} <a class="anc" href="#{gid}">#</a></h3></div>\n{lead}</div>')


def index_shell(lead="  "):
    return (f'{lead}<div class="block" id="ore-index">\n{lead}  <div class="bh"><h3>Index <a class="anc" href="#ore-index">#</a></h3></div>\n'
            f'{lead}  <!-- gp:begin ore-index -->\n{lead}  <!-- gp:end ore-index -->\n{lead}</div>')


def _line_span(text, start, end):
    """[a, b) around text[start:end] widened to whole lines when only blanks share them."""
    a = text.rfind("\n", 0, start) + 1
    a = a if text[a:start].strip() == "" else start
    nl = text.find("\n", end)
    b = (nl + 1 if nl >= 0 else len(text)) if text[end:nl if nl >= 0 else len(text)].strip() == "" else end
    return a, b


def _lead(text, pos):
    a = text.rfind("\n", 0, pos) + 1
    return text[a:pos] if text[a:pos].strip() == "" else ""


def add_markers(card, name):
    """The text of an existing card with the marker pairs of CARD_BLOCKS it lacks added; nothing else changes. Where:
    ore-places before ore-loadout or ore-facts (or at the top of the first column, or under the header); ore-loadout
    on its own line directly before ore-facts (or after ore-places, or where ore-places would go); ore-prices and ore-uses
    after the part that holds ore-refine (or after ore-refine itself); anything else before </article>."""
    blocks, errs = find_blocks(card)
    if errs:
        raise BlockError(f"the ore card of {name}: {errs[0]}")
    have = {b[0]: b for b in blocks if b[0] in CARD_BLOCKS}
    arg = next((b[1] for b in blocks if b[0] in CARD_BLOCKS and b[1]), None) or block_arg(name)
    for want in CARD_BLOCKS:
        if want in have:
            continue
        t = Tree(card)
        blocks = {b[0]: b for b in find_blocks(card)[0] if b[0] in CARD_BLOCKS}
        pos = lead = None
        if want == "ore-chips":
            head = t.root.first(lambda n: n.tag == "header")
            uses = head.first(lambda n: n.tag == "div" and "uses" in n.classes) if head is not None else None
            pair = f"<!-- gp:begin ore-chips {arg} --><!-- gp:end ore-chips {arg} -->"
            if uses is not None:
                card = card[:uses.inner] + pair + card[uses.inner:]
            elif head is not None:
                card = card[:head.inner_end] + f'<div class="uses">{pair}</div>' + card[head.inner_end:]
            else:
                art = t.root.first(lambda n: n.tag == "article")
                card = card[:art.inner] + f'<header><div class="uses">{pair}</div></header>' + card[art.inner:]
            have[want] = True
            continue
        nxt = next((blocks[n] for n in (("ore-loadout", "ore-facts") if want == "ore-places" else ("ore-facts",)) if n in blocks), None)
        if want in ("ore-places", "ore-loadout") and nxt is not None:
            pos = card.rfind("\n", 0, nxt[2]) + 1
            lead = _lead(card, nxt[2])
        elif want == "ore-loadout" and "ore-places" in blocks:
            pos, lead = _line_span(card, blocks["ore-places"][2], blocks["ore-places"][5])[1], _lead(card, blocks["ore-places"][2])
        elif want in ("ore-places", "ore-loadout"):
            col = t.root.first(lambda n: n.tag == "div" and "ore-col" in n.classes) or t.root.first(lambda n: n.tag == "header")
            if col is not None and col.tag == "div":
                pos, lead = _line_span(card, col.start, col.inner)[1], _lead(card, col.start) + "  "
            elif col is not None:
                pos, lead = _line_span(card, col.start, col.end)[1], _lead(card, col.start)
        elif want in ("ore-prices", "ore-uses"):
            after = blocks.get("ore-prices") if want == "ore-uses" else None
            ref = blocks.get("ore-refine")
            if after is not None:
                pos, lead = _line_span(card, after[2], after[5])[1], _lead(card, after[2])
            elif ref is not None:
                parts = [n for n in t.root.walk() if n.tag == "div" and "part" in n.classes and n.start <= ref[2] < n.end]
                if parts:
                    part = max(parts, key=lambda n: n.start)
                    pos, lead = _line_span(card, part.start, part.end)[1], _lead(card, part.start)
                else:
                    pos, lead = _line_span(card, ref[2], ref[5])[1], _lead(card, ref[2])
        if pos is None:                                   # before the card's own </article>
            art = t.root.first(lambda n: n.tag == "article")
            pos, lead = _line_span(card, art.inner_end, art.end)[0], _lead(card, art.start) + "  "
        if pos > len(card) or (pos and card[pos - 1] != "\n"):
            card = card[:pos] + "\n" + card[pos:]
            pos += 1
        card = card[:pos] + "\n".join(_markers(want, arg, lead)) + "\n" + card[pos:]
        have[want] = True
    return card


def plan_cards(page, ores):
    """(the page with every ore's card in its group, [what was done]). The page comes back unchanged when there is
    nothing to do. Raises BlockError when it cannot place the cards safely."""
    tree = Tree(page)
    if tree.errors:
        raise BlockError(f"the page's tags do not balance ({tree.errors[0]})")
    blocks, errs = find_blocks(page)
    if errs:
        raise BlockError(errs[0])
    sec = tree.by_id().get("ores")
    if sec is None or sec.tag != "section":
        raise BlockError('the page has no <section id="ores">')
    by_slug = {}
    for name in ores:
        if slug(name) in by_slug:
            raise BlockError(f"the ores {by_slug[slug(name)]!r} and {name!r} share the anchor #ore-{slug(name)}")
        by_slug[slug(name)] = name
    spans = [(b[2], b[5]) for b in blocks]
    cards = {}
    for c in tree.root.walk():
        if c.tag == "article" and "ore" in c.classes and c.get("id", "").startswith("ore-"):
            s = c.get("id")[4:]
            if not sec.start <= c.start < sec.end:
                raise BlockError(f"the card #{c.get('id')} sits outside the Ores section")
            if any(a <= c.start < b for a, b in spans):
                raise BlockError(f"the card #{c.get('id')} sits inside a gp block")
            if s in cards:
                raise BlockError(f"two cards have the id #{c.get('id')}")
            if s not in by_slug:
                raise BlockError(f"the card #{c.get('id')} is for no ore of ores.json (fix its id, or take it out by hand)")
            cards[s] = c
    want = {m: sorted((n for n in ores if mode_of(ores[n]) == m), key=lambda n: (n.casefold(), n)) for m in MODE_ORDER}
    ids = tree.by_id()
    groups = {m: ids[f"ores-{m}"] for m in MODE_ORDER if f"ores-{m}" in ids and sec.start <= ids[f"ores-{m}"].start < sec.end}

    def done():
        if not any(b[0] == "ore-index" for b in blocks):
            return False
        starts = []
        for m in MODE_ORDER:
            if not want[m]:
                continue
            g = groups.get(m)
            if g is None:
                return False
            got = [s for s, c in sorted(cards.items(), key=lambda kv: kv[1].start) if g.start <= c.start < g.end]
            if got != [slug(n) for n in want[m]]:
                return False
            starts.append(g.start)
        if starts != sorted(starts):
            return False
        return all(len([b for b in blocks if b[0] == name and c.start <= b[2] < c.end]) == 1 for c in cards.values() for name in CARD_BLOCKS)
    if done():
        return page, []
    order = {slug(n): i for m in MODE_ORDER for i, n in enumerate(want[m])}
    mode_of_slug = {slug(n): m for m in MODE_ORDER for n in want[m]}

    def group_of(c):
        return next((m for m, g in groups.items() if g.start <= c.start < g.end), None)
    in_order = all(want[m] == [] or m in groups for m in MODE_ORDER) and all(group_of(c) == mode_of_slug[s] for s, c in cards.items())
    if in_order:
        for m in MODE_ORDER:
            got = [s for s, c in sorted(cards.items(), key=lambda kv: kv[1].start) if group_of(c) == m]
            in_order = in_order and got == sorted(got, key=lambda x: order[x])
    if in_order:
        return _insert_cards(page, ores, want, cards, by_slug, blocks)
    # Cards must move. Hand text between two cards would be left behind by the move, away from the card it follows:
    # refuse, and name it (M4).
    runs = sorted(cards.values(), key=lambda c: c.start)
    for c1, c2 in zip(runs, runs[1:]):
        between = page[c1.end:c2.start]
        if c1.parent is c2.parent and between.strip():
            raise BlockError(f"hand text sits between the cards #{c1.get('id')} and #{c2.get('id')} (line {tree.line_of(c1.end)}: "
                             f"{strip_tags(between)[:60]!r}); the cards must move, and it would not move with them: put it inside "
                             f"a card or out of the run of cards, then run cards again")
    for m, g in groups.items():
        inner = page[g.inner:g.inner_end]
        for c in sorted((c for c in cards.values() if g.start <= c.start < g.end), key=lambda c: -c.start):
            inner = inner[:c.start - g.inner] + inner[c.end - g.inner:]
        bh = g.first(lambda n: "bh" in n.classes)
        if bh is not None:
            inner = inner.replace(page[bh.start:bh.end], "", 1)
        if inner.strip():
            raise BlockError(f"the group #ores-{m} holds hand text besides its heading and its cards ({strip_tags(inner)[:60]!r}); "
                             f"the cards must move, and it would not move with them: take it out of the group, then run cards again")
    did = []
    texts = {}
    for s, c in cards.items():
        old = page[c.start:c.end]
        new = add_markers(old, by_slug[s])
        if new != old:
            did.append(f"markers added to the card of {by_slug[s]}")
        texts[s] = (_lead(page, c.start) or "  ") + new
    new_cards = [n for m in MODE_ORDER for n in want[m] if slug(n) not in cards]
    for n in new_cards:
        texts[slug(n)] = card_shell(n, ores[n])
    if new_cards:
        did.append(f"{len(new_cards)} card shell{'s' if len(new_cards) != 1 else ''} written: {', '.join(new_cards)}")
    moved = [by_slug[s] for s in cards]
    # 1. take every card out, from the end, keeping where the first one stood
    anchor = None
    for s, c in sorted(cards.items(), key=lambda kv: -kv[1].start):
        a, b = _line_span(page, c.start, c.end)
        page = page[:a] + page[b:]
        anchor = a
    # 2. the index's shell and the missing groups
    tree = Tree(page)
    sec = tree.by_id()["ores"]
    groups = {m: n for m in MODE_ORDER for n in [tree.by_id().get(f"ores-{m}")] if n is not None and sec.start <= n.start < sec.end}
    if anchor is None:
        head = sec.first(lambda n: "sec-head" in n.classes)
        anchor = _line_span(page, head.start, head.end)[1] if head is not None else _line_span(page, sec.start, sec.inner)[1]
    chunk = []
    if not any(b[0] == "ore-index" for b in find_blocks(page)[0]):
        if groups:
            first = min(groups.values(), key=lambda n: n.start)
            anchor = _line_span(page, first.start, first.end)[0]
        chunk.append(index_shell())
        did.append("the index's shell written")
    if not groups:
        add = [m for m in MODE_ORDER if want[m]]
        chunk += [group_shell(m) for m in add]
        if add:
            did.append(f"group shells written: {', '.join('#ores-' + m for m in add)}")
    if chunk:
        if anchor and page[anchor - 1] != "\n":
            page = page[:anchor] + "\n" + page[anchor:]
            anchor += 1
        page = page[:anchor] + "\n".join(chunk) + "\n" + page[anchor:]
    for m in MODE_ORDER:                                   # a group missing among others: beside its neighbours
        tree = Tree(page)
        ids = tree.by_id()
        if not want[m] or f"ores-{m}" in ids:
            continue
        before = [ids[f"ores-{x}"] for x in MODE_ORDER[:MODE_ORDER.index(m)] if f"ores-{x}" in ids]
        after = [ids[f"ores-{x}"] for x in MODE_ORDER[MODE_ORDER.index(m) + 1:] if f"ores-{x}" in ids]
        pos = _line_span(page, before[-1].start, before[-1].end)[1] if before else _line_span(page, after[0].start, after[0].end)[0]
        page = page[:pos] + group_shell(m) + "\n" + page[pos:]
        did.append(f"group shell written: #ores-{m}")
    # 3. the cards into their groups, alphabetical, each before its group's closing tag (from the last group up)
    tree = Tree(page)
    ids = tree.by_id()
    for m in reversed(MODE_ORDER):
        if not want[m]:
            continue
        g = ids[f"ores-{m}"]
        pos = _line_span(page, g.inner_end, g.end)[0]       # the start of the closing tag's line, when it has it alone
        if pos == g.inner_end and pos and page[pos - 1] != "\n":
            page = page[:pos] + "\n" + page[pos:]
            pos += 1
        page = page[:pos] + "".join(texts[slug(n)] + "\n" for n in want[m]) + page[pos:]
    if moved:
        did.append(f"{len(moved)} card{'s' if len(moved) != 1 else ''} already on the page placed in their groups, each kept as it was")
    return page, did


def _insert_cards(page, ores, want, cards, by_slug, blocks):
    """The page when every card on it already sits in its group, in order: the missing marker pairs added in place, each
    missing card's shell put beside its neighbours (before the first card that sorts after it, else after the group's
    last card), the index's shell before the first group. Nothing on the page moves (M4)."""
    did = []
    for s, c in sorted(cards.items(), key=lambda kv: -kv[1].start):
        old = page[c.start:c.end]
        new = add_markers(old, by_slug[s])
        if new != old:
            page = page[:c.start] + new + page[c.end:]
            did.append(f"markers added to the card of {by_slug[s]}")
    added = []
    for m in MODE_ORDER:
        for n in want[m]:
            tree = Tree(page)
            ids = tree.by_id()
            if f"ore-{slug(n)}" in ids:
                continue
            g = ids[f"ores-{m}"]
            here = sorted((c for c in tree.root.walk() if c.tag == "article" and "ore" in c.classes
                           and c.get("id", "").startswith("ore-") and g.start <= c.start < g.end), key=lambda c: c.start)
            after = next((c for c in here if (by_slug.get(c.get("id")[4:], "").casefold(), by_slug.get(c.get("id")[4:], ""))
                          > (n.casefold(), n)), None)
            if after is not None:
                pos = _line_span(page, after.start, after.end)[0]
            elif here:
                pos = _line_span(page, here[-1].start, here[-1].end)[1]
            else:
                pos = _line_span(page, g.inner_end, g.end)[0]
            if pos and page[pos - 1] != "\n":
                page = page[:pos] + "\n" + page[pos:]
                pos += 1
            page = page[:pos] + card_shell(n, ores[n]) + "\n" + page[pos:]
            added.append(n)
    if added:
        did.append(f"{len(added)} card shell{'s' if len(added) != 1 else ''} written beside their neighbours: {', '.join(added)}")
    if not any(b[0] == "ore-index" for b in find_blocks(page)[0]):
        tree = Tree(page)
        first = min((tree.by_id()[f"ores-{m}"] for m in MODE_ORDER if f"ores-{m}" in tree.by_id()), key=lambda n: n.start)
        pos = _line_span(page, first.start, first.end)[0]
        page = page[:pos] + index_shell() + "\n" + page[pos:]
        did.append("the index's shell written")
    did.append("nothing on the page moved")
    return page, did


def cards(paths, out=print):
    """Write the ore catalog's shells (index, groups, missing cards) into the page; then `build` fills them."""
    try:
        raw, page, crlf = read_page(paths.page)
        ores = json.loads((paths.ref / "ores.json").read_text(encoding="utf-8"))["ores"]
        if not isinstance(ores, dict):
            raise ValueError("its 'ores' is not a map")
        new, did = plan_cards(page, ores)
    except (OSError, ValueError, KeyError, TypeError, BlockError) as e:
        out(f"cards: nothing written ({e})")
        return 1
    if new == page:
        out("cards: nothing to do: every ore has its card, in its group")
        return 0
    new, more = follow_eyebrow(page, new)
    did += more
    tree = Tree(new)
    blocks, errs = find_blocks(new)
    probs = check_tags(tree) + [f"blocks: {e}" for e in errs]
    if not errs:
        # The eyebrow's count is the build's check (N1): an eyebrow that was already wrong never stops cards.
        probs += [p for p in check_required(tree, blocks, None) if "ore card" in p or "ore-index" in p]
        probs += [p for p in check_cards(tree, paths) if not p.startswith("cards: the Ores eyebrow")]
        probs += [p for p in check_ids(tree) if p.startswith("ids:")]
    if probs:
        for p in probs:
            out("FAIL   " + p)
        out("cards: nothing written (the page would not hold together)")
        return 1
    stamp = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    out(f"kept   {history_copy(paths.history, paths.page, paths.page.stem, paths.page.suffix, stamp)}")
    atomic_write(paths.page, (new.replace("\n", "\r\n") if crlf else new).encode("utf-8"))
    for d in did:
        out("did    " + d)
    out(f"wrote  {paths.page}; now run: python tools/gameplan.py build")
    return 0


# ====================================================================== shots
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
BELOW_NORMAL = 0x00004000
NO_WINDOW = 0x08000000
# Every browser here starts through tools/headless.py (T347, T350): it seeds the profile so the browser tries no Windows
# sign-in, and builds the shared part of the command line: headless, the profile, the GPU off, and the switch that keeps
# the pages out of Windows' Alt+Tab list (dead "game plan" entries piled up there, 30+ on 2026-11-30; T114).


def find_browser():
    env = os.environ.get("GAMEPLAN_BROWSER")
    if env:
        return env
    for b in BROWSERS:
        if os.path.exists(b):
            return b
    for name in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    return None


SHOT_WIDTHS = (1920, 1000)
SHOT_MAX_H = 32000          # the tallest window headless Edge was seen to draw whole (32,000 px at 1000 wide, 2026-11-29)
SHOT_PAD = 40               # below the section's foot
# Read into a copy of the page (never the page itself): each section alone, as the page's ?only= aid shows it, with
# the folds as the page opens them; the page's height then goes on <html data-gp-heights>.
MEASURE_SCRIPT = """<script>
(function () {
  function measure() {
    var secs = [].slice.call(document.querySelectorAll('section.sec[id]')), out = {};
    secs.forEach(function (s) {
      secs.forEach(function (o) { o.hidden = o !== s; });
      out[s.id] = Math.ceil(document.documentElement.scrollHeight);
    });
    document.documentElement.setAttribute('data-gp-heights', JSON.stringify(out));
  }
  if (document.readyState === 'complete') setTimeout(measure, 300); else addEventListener('load', function () { setTimeout(measure, 300); });
})();
</script>
"""


def measure_page(page, page_dir):
    """The page with a <base> on its own folder (so its pictures load from a copy elsewhere) and MEASURE_SCRIPT."""
    base = f'<base href="{esc(Path(page_dir).resolve().as_uri().rstrip("/") + "/")}">'
    m = re.search(r"<head[^>]*>", page, re.I)
    page = page[:m.end()] + base + page[m.end():] if m else base + page
    i = page.lower().rfind("</body>")
    return page[:i] + MEASURE_SCRIPT + page[i:] if i >= 0 else page + MEASURE_SCRIPT


def heights_from_dom(dom):
    """{section id: height} from a page MEASURE_SCRIPT ran in, as the browser dumped it ({} when it did not run)."""
    m = re.search(r"""data-gp-heights=(["'])(.*?)\1""", dom, re.S)
    if not m:
        return {}
    try:
        got = json.loads(html.unescape(m.group(2)))
    except ValueError:
        return {}
    return {k: v for k, v in got.items() if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v > 0}


def fixed_height(w, height=2600):
    """The window of a section whose height was not measured."""
    return height if w >= 1280 else int(height * 1.4)


def shot_list(page, widths=SHOT_WIDTHS, height=2600, big=True, heights=None):
    """(name, query, width, height) for every section of the page, plus the top of the page and Now at 4K.
    `heights` ({width: {section id: px}}, from measure_heights) makes each section's window its own full height, up to
    SHOT_MAX_H; without it, or for a section it lacks, the window is the fixed `height`."""
    tree = Tree(page)
    secs = [n.get("id") for n in tree.root.find_all(lambda n: n.tag == "section" and "sec" in n.classes and n.get("id"))]
    shots = [("00-top", "", 1920, 1080)]
    for i, sid in enumerate(secs, 1):
        for w in widths:
            h = (heights or {}).get(w, {}).get(sid)
            h = min(SHOT_MAX_H, h + SHOT_PAD) if h else fixed_height(w, height)
            shots.append((f"{i:02d}-{sid}-{w}", f"&only={sid}", w, h))
    if big and secs:
        shots.append((f"99-{secs[0]}-3840", f"&only={secs[0]}", 3840, 2160))
    return shots


def measure_command(page_path, w):
    """The measuring run's own switches; tools/headless.py adds the shared part (headless, the profile, the GPU off)."""
    return [f"--window-size={w},1200", "--force-device-scale-factor=1", "--hide-scrollbars",
            "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-extensions",
            "--virtual-time-budget=5000", "--dump-dom", Path(page_path).resolve().as_uri() + "?theme=light"]


def measure_heights(exe, profile, paths, page, widths, flags, out=print):
    """{width: {section id: px}}: one headless run per width on a copy of the page in a temporary folder, each through
    tools/headless.py on the folder `profile` (seeded again before each run). The guard's errors go on."""
    import headless
    work = Path(tempfile.mkdtemp(prefix="gameplan-measure-"))
    got = {}
    try:
        copy = work / "measure.html"
        copy.write_text(measure_page(page, paths.page.parent), encoding="utf-8")
        for w in widths:
            try:
                r = headless.run(exe, profile, measure_command(copy, w), timeout=180, capture_output=True, creationflags=flags)
                got[w] = heights_from_dom(r.stdout.decode("utf-8", "replace"))
            except (OSError, subprocess.SubprocessError) as e:
                got[w] = {}
                out(f"shots: could not measure the sections at {w} px ({type(e).__name__})")
            if not got[w]:
                out(f"shots: no section heights at {w} px; those shots are {fixed_height(w)} px tall")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return got


def shot_command(page_path, out_png, query, w, h, theme):
    """A shot's own switches; tools/headless.py adds the shared part (headless, the profile, the GPU off)."""
    url = Path(page_path).resolve().as_uri() + f"?theme={theme}" + query
    return [f"--screenshot={out_png}", f"--window-size={w},{h}", "--force-device-scale-factor=1", "--hide-scrollbars",
            "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-extensions",
            "--force-prefers-reduced-motion", url]


def shots(paths, out_dir=None, words=(), out=print, widths=None):
    """Headless screenshots of every section (`words` keeps those whose name holds one). `widths` replaces the default
    widths, and then no extra 3840 shot of Now is taken. Every browser starts through tools/headless.py, on one profile
    folder it seeds again before each run; when its guard stops the run, that is said and the exit is 1."""
    import headless
    exe = find_browser()
    if not exe:
        out("shots: no Edge, Chrome or Chromium found (set GAMEPLAN_BROWSER)")
        return 1
    page = paths.page.read_text(encoding="utf-8")
    out_dir = Path(out_dir or paths.page.parent / "shots")
    out_dir.mkdir(parents=True, exist_ok=True)
    profile = headless.new_profile("gameplan-shots-")
    flags = (BELOW_NORMAL | NO_WINDOW) if os.name == "nt" else 0
    bad = 0
    try:
        heights = measure_heights(exe, profile, paths, page, widths or SHOT_WIDTHS, flags, out)
        for name, query, w, h in shot_list(page, widths=widths or SHOT_WIDTHS, big=not widths, heights=heights):
            if words and not any(wd in name for wd in words):
                continue
            sid = query[len("&only="):]
            cut = sid and (heights.get(w, {}).get(sid) or 0) + SHOT_PAD > SHOT_MAX_H
            for theme in ("light", "dark"):
                png = out_dir / f"{name}-{theme}.png"
                if png.exists():
                    png.unlink()
                headless.run(exe, profile, shot_command(paths.page, png, query, w, h, theme), timeout=180,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
                ok = png.exists()
                bad += not ok
                out(("ok     " if ok else "FAIL   ") + f"{png}  {w} x {h}"
                    + (f"  (cut: the section is {heights[w][sid]:,} px tall)" if cut else ""))
    except (headless.GuardTripped, headless.GuardUnavailable, headless.NotSeeded) as e:
        out(f"shots: stopped by the browser guard of tools/headless.py ({type(e).__name__}): {e}")
        return 1
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    return 1 if bad else 0


# ====================================================================== command line
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("build", "check", "shots", "cards", "refresh"))
    ap.add_argument("words", nargs="*", help="shots: only the shots whose name holds one of these words")
    ap.add_argument("--prices", help="the UEX price snapshot, optional (default dashboard/data/reference/prices.json)")
    ap.add_argument("--blueprints", help="the blueprint table, optional (default gameplan/data/ref/blueprints.json)")
    ap.add_argument("--widths", help="shots: the window widths, comma separated (default 1920,1000, and Now at 3840)")
    ap.add_argument("--page", help="the page (default gameplan/index.html)")
    ap.add_argument("--state", help="the state file (default gameplan/data/state.json)")
    ap.add_argument("--plan-out", help="the dashboard's plan (default dashboard/data/plan.json)")
    ap.add_argument("--history", help="where copies go before a change (default gameplan/history)")
    ap.add_argument("--ref", help="the dashboard's reference tables (default dashboard/reference)")
    ap.add_argument("--rig", help="the rig reference (default dashboard/web/rig/rig.json)")
    ap.add_argument("--dashboard", help="the dashboard folder, for its plan.py (default dashboard)")
    ap.add_argument("--out", help="shots: the folder for the pictures (default: shots/ beside the page)")
    ap.add_argument("--manifest", help="refresh: the game's build_manifest.id (default: the one in the game folder above this repo)")
    a = ap.parse_args(argv)
    paths = Paths(a.page, a.state, a.plan_out, a.history, a.ref, a.rig, a.dashboard, a.prices, a.blueprints)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass
    if a.command == "build":
        return build(paths)
    if a.command == "check":
        return check(paths)
    if a.command == "cards":
        return cards(paths)
    if a.command == "refresh":
        return refresh(paths, print, manifest=a.manifest)
    widths = None
    if a.widths:
        try:
            widths = tuple(int(w) for w in a.widths.split(","))
        except ValueError:
            widths = ()
        if not widths or any(not 320 <= w <= 7680 for w in widths):
            print("shots: --widths takes window widths from 320 to 7680, comma separated (3840,1080)")
            return 2
    return shots(paths, a.out, a.words, widths=widths)


if __name__ == "__main__":
    sys.exit(main())
