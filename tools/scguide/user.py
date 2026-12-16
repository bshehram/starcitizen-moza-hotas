"""The user's store (SC Guide plan 4.5): its schema-2 validator, its share of the app data, its
history zips, and the dashboard's plan.

The store is one folder, `guide/data/user/`, typed by Claude and never by a tool:

    state.json                      the user's game state, schema 2 (SHAPES below is its whole shape)
    journal/<yyyy>/<yyyy-mm-dd>.json   a journal day: {"day", "entries": [...]}
    plans/<id>.json                 a plan document: {"id", "title", "status", "updated", "summary", "blocks", "refs"}
    notes/<topic>.json              a topic's notes: {"topic", "title", "notes": [...]}
    img/<file>                      pictures that blocks name (png, jpg, jpeg, webp)

Any other file in it is a fault (Windows' own Thumbs.db and desktop.ini are passed over). The rule
that ends the drift: a fact about the user's game is typed in one field of state.json, and every view
of it is derived (R-J1); history is the journal's. Texts follow scguide/text.py.

A journal entry is {"id", "kind", "title", "body"}, with optional "start" and "end" (clocks, 08:34),
"time_note" and "refs". `time_note` is the entry's time in words where no clock is given ("Morning",
"Afternoon, planning", "Before 9 AM"): plain text (text.check_plain: no markup, link, mark or bold), at
most 60 characters (MAX_TIME_NOTE_CHARS), shown beside the day; the one-time migration at the cutover
carried the old page's <time> words there.

A standing is one organization's standing on one ladder: `ladder` (kind ladder) and the optional `org`
(kind org, the reputation table's organization). Several organizations share one ladder in the game
(the faction ladder "Standing" [game, 4.10.3]), so the same ladder twice is a fault only with the same
`org` (or both without one), and the overlay hangs a standing with an `org` on the organization, one
without on the ladder.

Who gave or is turned down may be an organization with no mission-giver record of its own (a courier
firm, an agency): a blueprint's `from` links to a contract, a giver, an event or an org, and a
rejected entry's `giver` to a giver or an org (T881). The one field `giver` takes both kinds rather
than a second field `org` beside it: the address already names its kind, as `from`'s does, so the
duplicate rule (the same address twice), the hangar row and the overlay (the entry hangs on whatever
it links to) read one field, and no "exactly one of two" rule is needed.

`check_store` finds every fault, each with its file and the entry's id (R-J2 to R-J4): a fact with
no `known`, or a `known` of an unknown kind or with a `when` that is no ISO day or minute; an unknown
key; an unknown block or mark kind; markup; a link to no record (checked against the ids index, the
`live` channel only, R-T2, and the store's own records); a duplicate id; a day file whose name is not
its day; a note with no mark or no `as_of`. A fault stops `build` before anything is written; the one
file a refused build writes is `build-status.js`, naming the fault.

The ids index is the mapping C1 builds over the game tables: `ids.get("kind:id")` gives the record's
name, and None (or no key) when there is no such record. Any `Mapping[str, str]` will do.

What `build` writes (only after every check passed, R-J5 first):
  - a zip of the whole store under `user-history/` when it differs from the newest zip (its
    content hash is in the zip's comment); all of the last 30 days are kept, then the newest of each
    week, and the newest of all always;
  - into the live channel's app folder: `user.js` (Now, the objectives with their needs, the
    hangar, the plan, note and journal indexes, and the overlay: per `kind:id`, what the user owns,
    fitted, keeps there, is standing on, rejected, planned, wrote or noted about it),
    `journal.<yyyy-mm>.js`, `plans.js` and `notes.js`, each a classic script
    `SCG.put("<name>", JSON.parse("..."))` holding no markup and no time of the run (R-C1);
  - `dashboard/data/plan.json` (scguide/dashplan.py), when a path is given;
  - `build-status.js`, beside the channel folders: {"ok": true} or the fault.
Each store file is read once: the zip holds the bytes that were checked, never a second read of the
disk. Every change is worked out first and made all or none (`commit`): when a target is held past the
retry (about two seconds) or cannot be written, the changes made before it are put back byte for byte,
the build says so on a `WRITE` line, writes only build-status.js naming it, and exits 1, never with a
traceback. Pruning comes after: a zip held then stays until the next build.
`check` changes nothing and says whether all of that is current.

Times (`updated`, an order's `ready_at`, a blueprint's `received`) are ISO's extended form with the
offset and nothing else, 2026-12-20T10:20:00-08:00, which the dashboard's normalize() and a browser both
read (is_time). A lone surrogate (a \\ud800 escape with no pair) anywhere in a file is a fault naming the
file and the field: it is no character, and UTF-8 cannot hold it.

The store's share of the search index is `search_rows()`; C1 merges it into `search.js`.
Tests: `python -m unittest discover -s tools -p "test_guide_user.py"`.
"""

import datetime
import hashlib
import io
import json
import os
import re
import tempfile
import time
import zipfile
from decimal import Decimal
from pathlib import Path

from . import dashplan
from . import text as T

SCHEMA = 2
ROOT = Path(__file__).resolve().parents[2]
MAX_STATE_BYTES = 1024 * 1024
MAX_STORE_FILE_BYTES = 1024 * 1024
MAX_APP_FILE_BYTES = 2_097_152            # R-C5
MAX_NOTE_CHARS = 300                      # a state fact's `note`: a line, never prose
MAX_TIME_NOTE_CHARS = 60                  # a journal entry's `time_note`: a few words beside the day
KNOWN_KINDS = ("seen", "you", "game", "ref", "inf")
OBJ_STATUSES = ("planned", "in_progress", "done", "blocked")     # the dashboard's (dashboard/scdash/plan.py)
ORDER_STATES = ("running", "ready")
ENTRY_KINDS = ("session", "plan", "decision", "note")
PLAN_STATUSES = ("current", "planned", "on hold", "done", "set aside")
NOTE_STATUSES = ("current", "superseded")
IGNORED_FILES = ("Thumbs.db", "desktop.ini")
MAX_WHAT_WORDS = 2
YEARS = (2000, 2999)
KEEP_DAYS = 30
LATEST = 3

ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,60}\Z")
AMOUNT_RE = re.compile(r"[0-9]{1,6}(?:\.[0-9]{1,4})?\Z")
DAY_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
MINUTE_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})[ T]([0-9]{2}):([0-9]{2})\Z")
TIME_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}[+-][0-9]{2}:[0-9]{2}\Z")
CLOCK_RE = re.compile(r"([0-9]{2}):([0-9]{2})\Z")
SURROGATE_RE = re.compile("[\ud800-\udfff]")
ENTRY_ID_RE = re.compile(r"j-([0-9]{8})-([1-9][0-9]{0,2})\Z")
ZIP_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})-([0-9]{6})(?:-([0-9]{1,3}))?\.zip\Z")


class Fault:
    """One fault of the store: the file (relative to the store), where in it, what is wrong."""

    def __init__(self, file, where, msg):
        self.file, self.where, self.msg = file, where, msg

    def __str__(self):
        return f"{self.file}: {self.where}: {self.msg}" if self.where else f"{self.file}: {self.msg}"

    __repr__ = __str__


class Paths:
    """Where the store's inputs and outputs are. `plan_out` None writes no plan.json."""

    def __init__(self, data=None, plan_out=None, channel="live"):
        data = Path(data) if data else ROOT / "guide" / "data"
        self.user = data / "user"
        self.history = data / "user-history"
        self.app = data / "app" / channel
        self.status = data / "app" / "build-status.js"
        self.plan_out = Path(plan_out) if plan_out else None


# ---------------------------------------------------------------------------------- reading
def _strict_json(raw):
    def pairs(items):
        seen = {}
        for k, v in items:
            if k in seen:
                raise ValueError(f"the key {k!r} twice in one object")
            seen[k] = v
        return seen

    def no_const(c):
        raise ValueError(f"{c} is not JSON")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=no_const)


def store_files(user_dir):
    """Every file of the store, as (relative posix path, path), sorted; Windows' own files left out."""
    user_dir = Path(user_dir)
    out = []
    for p in user_dir.rglob("*"):
        if p.is_file() and p.name not in IGNORED_FILES:
            out.append((p.relative_to(user_dir).as_posix(), p))
    return sorted(out)


class Store:
    def __init__(self):
        self.state = None
        self.days = []        # (rel, obj), sorted by path
        self.plans = []       # (rel, obj)
        self.notes = []       # (rel, obj)
        self.imgs = set()     # file names under img/
        self.raw = []         # (rel, bytes) of every file, as read once: what is checked is what build zips
        self.faults = []


def _surrogate_at(obj, where):
    """The path of the first text (a value or a key) holding a lone surrogate, which JSON's \\ud800
    escapes can make and which is no character: it cannot be written as UTF-8. None when there is
    none. Walked with a list, not by recursion."""
    todo = [(obj, where)]
    while todo:
        v, w = todo.pop()
        if isinstance(v, str):
            if SURROGATE_RE.search(v):
                return w
        elif isinstance(v, list):
            todo += [(x, f"{w}[{i}]") for i, x in reversed(list(enumerate(v)))]
        elif isinstance(v, dict):
            items = list(v.items())
            for k, x in reversed(items):
                name = k.encode("ascii", "backslashreplace").decode("ascii")
                if SURROGATE_RE.search(k):
                    todo.append((k, f"{w}.{name}" if w else name))
                else:
                    todo.append((x, f"{w}.{name}" if w else name))
    return None


def read_store(user_dir):
    """The store's files, parsed; a file that cannot be read, or one the store does not know, is a
    fault. Each file is read once, and its bytes kept in `raw` for the zip."""
    st = Store()
    user_dir = Path(user_dir)
    for rel, p in store_files(user_dir):
        parts = rel.split("/")
        if parts[0] == "img" and len(parts) == 2:
            if T.IMG_RE.match(rel) and parts[1].lower().endswith(T.IMG_TYPES):
                try:
                    st.raw.append((rel, p.read_bytes()))
                except OSError as e:
                    st.faults.append(Fault(rel, "", f"cannot read it ({e})"))
                    continue
                st.imgs.add(parts[1])
            else:
                st.faults.append(Fault(rel, "", "a picture is a png, jpg, jpeg or webp with a plain name"))
            continue
        if not rel.endswith(".json") or not (
                rel == "state.json" or (parts[0] == "journal" and len(parts) == 3)
                or (parts[0] in ("plans", "notes") and len(parts) == 2)):
            st.faults.append(Fault(rel, "", "a file the store does not know (state.json, journal/<yyyy>/<day>.json, "
                                            "plans/<id>.json, notes/<topic>.json, img/<file>)"))
            continue
        cap = MAX_STATE_BYTES if rel == "state.json" else MAX_STORE_FILE_BYTES
        try:
            with open(p, "rb") as f:
                data = f.read(cap + 1)
                size = len(data) if len(data) <= cap else os.fstat(f.fileno()).st_size
        except OSError as e:
            st.faults.append(Fault(rel, "", f"cannot read it ({e})"))
            continue
        if size > cap:
            st.faults.append(Fault(rel, "", f"{size:,} bytes; the store's files are at most {cap:,}"))
            continue
        st.raw.append((rel, data))
        try:
            obj = _strict_json(data)
        except (OSError, ValueError) as e:
            st.faults.append(Fault(rel, "", f"cannot read it ({e})"))
            continue
        bad = _surrogate_at(obj, "state" if rel == "state.json" else "")
        if bad is not None:
            st.faults.append(Fault(rel, bad, "a lone surrogate (a \\ud800 to \\udfff escape with no pair): it is no "
                                             "character and cannot be written as UTF-8; type the character itself"))
            continue
        if rel == "state.json":
            st.state = obj
        elif parts[0] == "journal":
            st.days.append((rel, obj))
        elif parts[0] == "plans":
            st.plans.append((rel, obj))
        else:
            st.notes.append((rel, obj))
    if st.state is None and not any(f.file == "state.json" for f in st.faults):
        st.faults.append(Fault("state.json", "", "missing: the store starts with its state file"))
    return st


# ---------------------------------------------------------------------------------- values
def _date_ok(y, m, d):
    try:
        return YEARS[0] <= int(y) <= YEARS[1] and bool(datetime.date(int(y), int(m), int(d)))
    except ValueError:
        return False


def is_day(v):
    m = DAY_RE.match(v) if isinstance(v, str) else None
    return bool(m) and _date_ok(*m.groups())


def is_when(v):
    """An ISO day (2026-12-20) or minute (2026-12-20 10:03, or with a T)."""
    if is_day(v):
        return True
    m = MINUTE_RE.match(v) if isinstance(v, str) else None
    return bool(m) and _date_ok(*m.groups()[:3]) and int(m.group(4)) < 24 and int(m.group(5)) < 60


def is_time(v):
    """A full time with its offset, in ISO's extended form and nothing else: 2026-12-20T10:20:00-08:00
    (a T, seconds, and the offset as +hh:mm or -hh:mm; UTC is +00:00). The dashboard's normalize()
    (datetime.fromisoformat) and a browser's Date both read that form; the compact ISO form
    (20261220T102000-0800), a Z, a space for the T or fractions of a second are refused (review T866,
    finding 6)."""
    if not isinstance(v, str) or not TIME_RE.match(v):
        return False
    try:
        t = datetime.datetime.fromisoformat(v)
    except ValueError:
        return False
    return YEARS[0] <= t.year <= YEARS[1]                 # TIME_RE holds the offset; this the date's own sense


def is_clock(v):
    m = CLOCK_RE.match(v) if isinstance(v, str) else None
    return bool(m) and int(m.group(1)) < 24 and int(m.group(2)) < 60


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


# Field rules: name -> (type, required). Types: a shape name; [type] a list; ("link", kinds);
# ("enum", values); or one of the scalar names in Checker.scalar.
LINK = lambda *k: ("link", k)                      # noqa: E731
SHAPES = {
    "state": {"schema": ("int", True), "updated": ("time", True), "build": ("plain", True),
              "home": (LINK("place"), False), "balance": ("balance", False), "ships": (["ship"], True),
              "items": (["item"], False), "lots": (["lot"], True), "orders": (["order"], True),
              "standing": (["standing"], False), "blueprints": (["owned_bp"], False),
              "rejected": (["rejected"], False), "objectives": (["objective"], True), "plan": ("plan", True)},
    "known": {"kind": (("enum", KNOWN_KINDS), True), "what": ("what", False), "when": ("when", False)},
    "balance": {"auec": ("count", True), "known": ("known", True)},
    "ship": {"ship": (LINK("ship"), True), "at": (LINK("place"), True), "pledge": ("bool", False),
             "fitted": (["fitted"], False), "known": ("known", True), "note": ("note", False)},
    "fitted": {"item": (LINK("ship_item"), True), "crafted": ("bool", False), "known": ("known", False)},
    "item": {"item": (LINK("gear", "ship_item"), True), "n": ("count1", True), "at": (LINK("place"), True),
             "crafted": ("bool", False), "known": ("known", True), "note": ("note", False)},
    "lot": {"ore": (LINK("ore", "resource"), True), "q": ("quality_or_null", True), "scu": ("amount_or_unread", True),
            "at": (LINK("place"), True), "known": ("known", True), "note": ("note", False)},
    "order": {"id": ("id", True), "station": (LINK("place"), True), "state": (("enum", ORDER_STATES), True),
              "ready_at": ("time", True), "label": ("plain", True), "known": ("known", True), "note": ("note", False),
              "lots": (["order_lot"], True)},
    "order_lot": {"ore": (LINK("ore", "resource"), True), "q": ("quality_or_null", True),
                  "scu": ("amount_or_unread", True)},
    "standing": {"ladder": (LINK("ladder"), True), "org": (LINK("org"), False), "value": ("int", True),
                 "goal_rank": ("plain", False),
                 "known": ("known", True), "note": ("note", False)},
    "owned_bp": {"bp": (LINK("bp"), True), "received": ("when_or_time", False),
                 "from": (LINK("contract", "giver", "event", "org"), False), "known": ("known", True), "note": ("note", False)},
    "rejected": {"giver": (LINK("giver", "org"), True), "what": ("plain", False), "known": ("known", True),
                 "note": ("note", False)},
    "objective": {"id": ("id", True), "n": ("n", True), "status": (("enum", OBJ_STATUSES), True),
                  "chip": ("plain", True), "title": ("plain", True), "plan": (LINK("plan"), False),
                  "next_step": ("plain", False), "materials": (["material"], False), "done": ("day", False),
                  "slots_label": ("plain", False), "slots": (["slot"], False)},
    "slot": {"k": ("plain", True), "v": ("plain", True), "have": ("bool", False), "first": ("bool", False)},
    "material": {"ore": (LINK("ore", "resource"), True), "need_scu": ("amount", True), "min_quality": ("quality", False),
                 "floor_open": ("bool", False)},
    "plan": {"preflight": (["plain"], False), "notes": (["plain"], False), "refine_method": (LINK("method"), False),
             "current_run": ("id", False), "runs": (["run"], False), "sell": (["sell"], False)},
    # A run and a sell entry go to plan.json as they are (links made names), and the dashboard's
    # plan.normalize() is their judge; every other text in them is plain or exactly a link.
    "run": {"id": ("id", True), "status": (("enum", OBJ_STATUSES), False), "targets": (["target"], False), "_open": True},
    "target": {"ore": ("plain_or_link", True), "min_quality": ("quality", False), "skip_below": ("quality", False)},
    "sell": {"_open": True},
}
FACTS = ("ships", "items", "lots", "orders", "standing", "blueprints", "rejected")     # each entry has a known (R-J2)


class Checker:
    """Checks values against SHAPES, recording faults for one file."""

    def __init__(self, file, exists, faults):
        self.file, self.exists, self.faults = file, exists, faults

    def fault(self, where, msg):
        self.faults.append(Fault(self.file, where, msg))

    def shape(self, obj, shape, where):
        if shape == "target" and isinstance(obj, str):
            return self.scalar(obj, "plain_or_link", where)
        if not isinstance(obj, dict):
            return self.fault(where, "should be an object")
        spec = SHAPES[shape]
        for k, v in obj.items():
            if k not in spec:
                if spec.get("_open"):
                    self.open_value(v, f"{where}.{k}")
                else:
                    self.fault(f"{where}.{k}", "unknown key")
                continue
            self.value(v, spec[k][0], f"{where}.{k}")
        for k, rule in spec.items():
            if k != "_open" and rule[1] and k not in obj:
                self.fault(f"{where}.{k}", "missing")

    def open_value(self, v, where):
        if isinstance(v, str):
            self.scalar(v, "plain_or_link", where)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                self.open_value(x, f"{where}[{i}]")
        elif isinstance(v, dict):
            for k, x in v.items():
                self.open_value(x, f"{where}.{k}")
        elif v is not None and not isinstance(v, (bool, int, float)):
            self.fault(where, "should be a text, a number, true or false, a list or an object")

    def value(self, v, typ, where):
        if isinstance(typ, list):
            if not isinstance(v, list):
                return self.fault(where, "should be a list")
            for i, x in enumerate(v):
                self.value(x, typ[0], f"{where}[{i}]")
        elif isinstance(typ, tuple) and typ[0] == "link":
            self.link(v, typ[1], where)
        elif isinstance(typ, tuple) and typ[0] == "enum":
            if v not in typ[1]:
                self.fault(where, f"not one of {', '.join(typ[1])}: {str(v)[:30]!r}")
        elif typ in SHAPES:
            self.shape(v, typ, where)
        else:
            self.scalar(v, typ, where)

    def link(self, v, kinds, where):
        parts = T.link_parts(v)
        if not parts:
            return self.fault(where, f"not a link: {str(v)[:60]!r} (kind:id with a known kind)")
        if kinds and parts[0] not in kinds:
            return self.fault(where, f"a link to a {parts[0]}: this field takes a {' or '.join(kinds)}")
        if not self.exists(v):
            self.fault(where, f"a link to no record: {v}")

    def scalar(self, v, typ, where):
        ok, why = True, ""
        if typ in ("plain", "what", "note", "plain_or_link", "id"):
            if not isinstance(v, str) or not v.strip():
                return self.fault(where, "should be a text")
        if typ == "plain":
            try:
                T.check_plain(v)
            except T.TextError as e:
                ok, why = False, e.msg
        elif typ == "plain_or_link":
            if T.link_parts(v):
                return self.link(v, None, where)
            try:
                T.check_plain(v)
            except T.TextError as e:
                ok, why = False, e.msg
        elif typ == "note":
            if len(v) > MAX_NOTE_CHARS:
                ok, why = False, f"a note is at most {MAX_NOTE_CHARS} characters; a longer thing is a note or a journal entry"
            else:
                try:
                    T.compile_text(v, self.exists)
                except T.TextError as e:
                    ok, why = False, e.msg
        elif typ == "what":
            try:
                T.check_plain(v)
            except T.TextError as e:
                ok, why = False, e.msg
            if ok and len(v.split()) > MAX_WHAT_WORDS:
                ok, why = False, f"the source in a mark is at most {MAX_WHAT_WORDS} words, not {v[:40]!r}"
        elif typ == "id":
            ok, why = bool(ID_RE.match(v)), f"not a valid id: {v[:40]!r}"
        elif typ == "time":
            ok, why = is_time(v), f"a time with its offset, as 2026-12-20T10:20:00-08:00, not {str(v)[:40]!r}"
        elif typ == "when":
            ok, why = is_when(v), f"an ISO day or minute (2026-12-20, 2026-12-20 10:03), not {str(v)[:40]!r}"
        elif typ == "when_or_time":
            ok, why = is_when(v) or is_time(v), f"an ISO day, minute or time, not {str(v)[:40]!r}"
        elif typ == "day":
            ok, why = is_day(v), f"an ISO day (2026-12-20), not {str(v)[:40]!r}"
        elif typ == "clock":
            ok, why = is_clock(v), f"a clock time (08:34), not {str(v)[:20]!r}"
        elif typ == "int":
            ok, why = _int(v), "should be a whole number"
        elif typ == "count":
            ok, why = _int(v) and v >= 0, "should be a whole number of zero or more"
        elif typ == "count1":
            ok, why = _int(v) and v >= 1, "should be a whole number of one or more"
        elif typ == "n":
            ok, why = _int(v) and 1 <= v <= 999, "an objective's number is a whole number from 1 to 999"
        elif typ in ("quality", "quality_or_null"):
            ok = (v is None and typ == "quality_or_null") or (_int(v) and 0 <= v <= 1000)
            why = "a quality is a whole number from 0 to 1000" + (", or null when not read" if typ == "quality_or_null" else "")
        elif typ == "bool":
            ok, why = isinstance(v, bool), "should be true or false"
        elif typ in ("amount", "amount_or_unread"):
            unread = typ == "amount_or_unread" and v == dashplan.UNREAD
            ok = unread or (isinstance(v, str) and bool(AMOUNT_RE.match(v)))
            why = ("an amount is typed as read, as text: up to 6 digits, a point and up to 4 (\"0.80\")"
                   + (f", or \"{dashplan.UNREAD}\"" if typ == "amount_or_unread" else ""))
        else:                                                   # pragma: no cover - a typo in SHAPES
            raise AssertionError(typ)
        if not ok:
            self.fault(where, why)


def _dupes(values):
    seen, out = set(), []
    for v in values:
        if v in seen and v not in out:
            out.append(v)
        seen.add(v)
    return out


# ---------------------------------------------------------------------------------- the check
class Compiled:
    """A checked store, compiled: what the app data and the plan are made from."""

    def __init__(self):
        self.state = None
        self.days = []          # [{"day", "entries": [...]}], oldest first
        self.plans = []
        self.topics = []
        self.names = {}         # store address -> name
        self.uses = []          # (link, role, store address of the user, extra) for the overlay
        self.asks = []          # {"in": address, "text": tokens}
        self.plan = None        # the dashboard's plan
        self.cuts = []
        self.raw = []           # (rel, bytes) of the store's files as checked: the zip holds these


def _addresses(st):
    """The store's own addresses, from the files as they are (before their check)."""
    out = set()
    def items(x, key):
        v = x.get(key) if isinstance(x, dict) else None
        return v if isinstance(v, list) else []
    for o in items(st.state, "objectives"):
        if isinstance(o, dict) and isinstance(o.get("id"), str):
            out.add(f"objective:{o['id']}")
    for _rel, d in st.days:
        for e in items(d, "entries"):
            if isinstance(e, dict) and isinstance(e.get("id"), str):
                out.add(f"entry:{e['id']}")
    for _rel, p in st.plans:
        if isinstance(p, dict) and isinstance(p.get("id"), str):
            out.add(f"plan:{p['id']}")
    for _rel, t in st.notes:
        for n in items(t, "notes"):
            if isinstance(n, dict) and isinstance(n.get("id"), str):
                out.add(f"note:{n['id']}")
    return out


def _keys(obj, allowed, required, file, where, faults):
    if not isinstance(obj, dict):
        faults.append(Fault(file, where, "should be an object"))
        return False
    for k in obj:
        if k not in allowed:
            faults.append(Fault(file, f"{where}.{k}" if where else k, "unknown key"))
    for k in required:
        if k not in obj:
            faults.append(Fault(file, f"{where}.{k}" if where else k, "missing"))
    return all(k in obj for k in required)


def check_store(st, ids):
    """(faults, Compiled or None). `ids` is the live ids index: a mapping of game `kind:id` to name."""
    faults = list(st.faults)
    comp = Compiled()
    comp.raw = list(st.raw)
    own = _addresses(st)

    def exists(link):
        parts = T.link_parts(link)
        if not parts:
            return False
        return link in own if parts[0] in T.STORE_KINDS else bool(ids.get(link))

    # state.json
    s = st.state
    if isinstance(s, dict):
        n0 = len(faults)
        Checker("state.json", exists, faults).shape(s, "state", "state")
        if s.get("schema") != SCHEMA:
            faults.append(Fault("state.json", "state.schema", f"this tool reads schema {SCHEMA}"))
        if len(faults) == n0:
            _state_rules(s, faults)
    elif s is not None:
        faults.append(Fault("state.json", "", "should be an object"))
    objs = (s.get("objectives") if isinstance(s, dict) else None) or []
    objective_ids = {o["id"] for o in objs if isinstance(o, dict) and isinstance(o.get("id"), str)} if isinstance(objs, list) else set()

    # journal days
    entry_ids = []
    for rel, d in st.days:
        stem = rel.rsplit("/", 1)[1][:-5]
        folder = rel.split("/")[1]
        if not is_day(stem) or folder != stem[:4]:
            faults.append(Fault(rel, "", "a day file is journal/<yyyy>/<yyyy-mm-dd>.json, named by its day"))
            continue
        if not _keys(d, ("day", "entries"), ("day", "entries"), rel, "", faults):
            continue
        if d["day"] != stem:
            faults.append(Fault(rel, "day", f"the file is named {stem} and says {str(d['day'])[:20]!r}: a day file's name is its day"))
            continue
        if not isinstance(d["entries"], list) or not d["entries"]:
            faults.append(Fault(rel, "entries", "a day file holds at least one entry"))
            continue
        day = {"day": stem, "entries": []}
        for i, e in enumerate(d["entries"]):
            eid = e.get("id") if isinstance(e, dict) else None
            where = str(eid) if isinstance(eid, str) else f"entries[{i}]"
            ok = _keys(e, ("id", "kind", "start", "end", "time_note", "title", "body", "refs"),
                       ("id", "kind", "title", "body"), rel, where, faults)
            if not ok:
                continue
            m = ENTRY_ID_RE.match(eid) if isinstance(eid, str) else None
            if not m or m.group(1) != stem.replace("-", ""):
                faults.append(Fault(rel, where, f"an entry's id is j-{stem.replace('-', '')}-<n> on this day"))
                continue
            entry_ids.append((rel, eid))
            ctx = T.BlockContext(exists, objective_ids, st.imgs)
            out = {"id": eid}
            n0 = len(faults)
            if e["kind"] not in ENTRY_KINDS:
                faults.append(Fault(rel, f"{where}.kind", f"not one of {', '.join(ENTRY_KINDS)}"))
            out["kind"] = e["kind"]
            for k in ("start", "end"):
                if k in e:
                    if not is_clock(e[k]):
                        faults.append(Fault(rel, f"{where}.{k}", f"a clock time (08:34), not {str(e[k])[:20]!r}"))
                    out[k] = e[k]
            if "time_note" in e:
                tn = e["time_note"]
                try:
                    T.check_plain(tn)
                    if len(tn) > MAX_TIME_NOTE_CHARS:
                        raise T.TextError(f"at most {MAX_TIME_NOTE_CHARS} characters, not {len(tn)}")
                except T.TextError as err:
                    faults.append(Fault(rel, f"{where}.time_note", f"the time in words is plain text: {err.msg}"))
                out["time_note"] = tn
            out["title"] = _text(ctx, e["title"], f"{where}.title", rel, faults)
            out["body"] = _blocks(ctx, e["body"], f"{where}.body", rel, faults)
            out["refs"] = _refs(ctx, e.get("refs", []), f"{where}.refs", rel, faults)
            if len(faults) == n0:
                day["entries"].append(out)
                addr = f"entry:{eid}"
                _record_uses(comp, ctx, addr, "written")
                comp.asks += [{"in": addr, "text": a} for a in ctx.asks]
        comp.days.append(day)
    for eid in _dupes([e for _r, e in entry_ids]):
        files = sorted({r for r, e in entry_ids if e == eid})
        faults.append(Fault(files[0], eid, f"the id {eid} twice (in {', '.join(files)})"))

    # plans
    plan_ids = []
    for rel, p in st.plans:
        stem = rel.rsplit("/", 1)[1][:-5]
        if not _keys(p, ("id", "title", "status", "updated", "summary", "blocks", "refs"),
                     ("id", "title", "status", "updated", "summary", "blocks"), rel, "", faults):
            continue
        if p["id"] != stem or not ID_RE.match(stem):            # a plan's id is its file's name
            faults.append(Fault(rel, "id", f"a plan's file is plans/<its id>.json: {str(p['id'])[:40]!r} in {stem}.json"))
            continue
        plan_ids.append(stem)
        ctx = T.BlockContext(exists, objective_ids, st.imgs)
        n0 = len(faults)
        if p["status"] not in PLAN_STATUSES:
            faults.append(Fault(rel, "status", f"not one of {', '.join(PLAN_STATUSES)}"))
        if not is_when(p["updated"]):
            faults.append(Fault(rel, "updated", f"an ISO day or minute, not {str(p['updated'])[:30]!r}"))
        out = {"id": stem, "title": _text(ctx, p["title"], "title", rel, faults), "status": p["status"],
               "updated": p["updated"], "summary": _text(ctx, p["summary"], "summary", rel, faults),
               "blocks": _blocks(ctx, p["blocks"], "blocks", rel, faults),
               "refs": _refs(ctx, p.get("refs", []), "refs", rel, faults)}
        if len(faults) == n0:
            comp.plans.append(out)
            _record_uses(comp, ctx, f"plan:{stem}", "planned")
            comp.asks += [{"in": f"plan:{stem}", "text": a} for a in ctx.asks]

    # notes
    note_ids, notes_all = [], {}
    for rel, t in st.notes:
        stem = rel.rsplit("/", 1)[1][:-5]
        if not _keys(t, ("topic", "title", "notes"), ("topic", "title", "notes"), rel, "", faults):
            continue
        if t["topic"] != stem or not ID_RE.match(stem):
            faults.append(Fault(rel, "topic", f"a topic's file is notes/<its topic>.json: {str(t['topic'])[:40]!r} in {stem}.json"))
            continue
        if not isinstance(t["notes"], list) or not t["notes"]:
            faults.append(Fault(rel, "notes", "a topic holds at least one note"))
            continue
        tctx = T.BlockContext(exists)
        topic = {"topic": stem, "title": _text(tctx, t["title"], "title", rel, faults), "notes": []}
        for i, n in enumerate(t["notes"]):
            nid = n.get("id") if isinstance(n, dict) else None
            where = str(nid) if isinstance(nid, str) else f"notes[{i}]"
            if not _keys(n, ("id", "text", "about", "as_of", "status", "replaces"), ("id", "text", "about", "status"),
                         rel, where, faults):
                continue
            n0 = len(faults)
            if not isinstance(nid, str) or not ID_RE.match(nid):
                faults.append(Fault(rel, where, f"not a valid id: {str(nid)[:40]!r}"))
                continue
            note_ids.append((rel, nid))
            ctx = T.BlockContext(exists)
            toks = _text(ctx, n["text"], f"{where}.text", rel, faults)
            if toks is not None and not any(isinstance(x, list) and x[0] == "m" for x in toks):
                faults.append(Fault(rel, f"{where}.text", "a note carries at least one mark ({seen: ...}, {you: ...}, ...)"))
            if "as_of" not in n:
                faults.append(Fault(rel, f"{where}.as_of", "missing: every note has its day"))
            elif not is_when(n["as_of"]):
                faults.append(Fault(rel, f"{where}.as_of", f"an ISO day or minute, not {str(n['as_of'])[:30]!r}"))
            if n["status"] not in NOTE_STATUSES:
                faults.append(Fault(rel, f"{where}.status", f"not one of {', '.join(NOTE_STATUSES)}"))
            about = _refs(ctx, n["about"], f"{where}.about", rel, faults)
            out = {"id": nid, "text": toks, "about": about, "as_of": n.get("as_of"), "status": n["status"]}
            if "replaces" in n:
                out["replaces"] = n["replaces"]
            if len(faults) == n0:
                topic["notes"].append(out)
                notes_all[nid] = (rel, out, ctx)
        comp.topics.append(topic)
    for nid in _dupes([n for _r, n in note_ids]):
        files = sorted({r for r, n in note_ids if n == nid})
        faults.append(Fault(files[0], nid, f"the id {nid} twice (in {', '.join(files)})"))
    for nid, (rel, n, ctx) in notes_all.items():
        r = n.get("replaces")
        if r is not None:
            if r == nid:
                faults.append(Fault(rel, f"{nid}.replaces", "a note cannot replace itself: name the note it corrects"))
            elif not isinstance(r, str) or r not in notes_all:
                faults.append(Fault(rel, f"{nid}.replaces", f"no note {str(r)[:40]!r}"))
            elif notes_all[r][1]["status"] != "superseded":
                faults.append(Fault(rel, f"{nid}.replaces", f"the note {r} it replaces is marked "
                                                            f"{notes_all[r][1]['status']}: a replaced note is marked superseded"))
        if n["status"] == "current":
            _record_uses(comp, ctx, f"note:{nid}", "noted")

    if faults:
        return faults, None

    # names of the store's own records (a title's words, its links named: game links by the index, a
    # link to another store record by that record's title, one level deep, else its address), then
    # every link completed with its target's name
    def titles(name_of):
        out = {f"objective:{o['id']}": o["title"] for o in s["objectives"]}
        for d in comp.days:
            for e in d["entries"]:
                out[f"entry:{e['id']}"] = T.words(T.fill_names(e["title"], name_of))
        for p in comp.plans:
            out[f"plan:{p['id']}"] = T.words(T.fill_names(p["title"], name_of))
        for t in comp.topics:
            for n in t["notes"]:
                out[f"note:{n['id']}"] = dashplan.cut_words(T.words(T.fill_names(n["text"], name_of)), 80)
        return out
    first = titles(lambda link: ids.get(link) or link)
    names = titles(lambda link: first.get(link) or ids.get(link))
    comp.names = names

    def name_of(link):
        return names.get(link) or ids.get(link)
    comp.name_of = name_of
    comp.days = T.fill_names(comp.days, name_of)
    comp.plans = T.fill_names(comp.plans, name_of)
    comp.topics = T.fill_names(comp.topics, name_of)
    comp.asks = T.fill_names(comp.asks, name_of)
    comp.state = s
    try:
        comp.plan = dashplan.plan_from_store(s, name_of, comp.cuts)
        left = dashplan.left_out(comp.plan)
    except dashplan.PlanError as e:
        return [Fault("state.json", "", str(e))], None
    if left:
        return [Fault("state.json", "plan", f"the dashboard's plan.normalize() would leave out {left}")], None
    return [], comp


def _text(ctx, v, where, rel, faults):
    try:
        return ctx.text(v, where)
    except T.TextError as e:
        faults.append(Fault(rel, e.where or where, e.msg))
        return None


def _blocks(ctx, v, where, rel, faults):
    if not isinstance(v, list):
        faults.append(Fault(rel, where, "should be a list of blocks"))
        return None
    out = []
    for i, b in enumerate(v):
        try:
            out.append(T.compile_block(b, ctx, f"{where}[{i}]"))
        except T.TextError as e:
            faults.append(Fault(rel, e.where or f"{where}[{i}]", e.msg))
    return out


def _refs(ctx, v, where, rel, faults):
    if not isinstance(v, list):
        faults.append(Fault(rel, where, "should be a list of links"))
        return None
    out = []
    for i, x in enumerate(v):
        try:
            out.append(ctx.link(x, f"{where}[{i}]"))
        except T.TextError as e:
            faults.append(Fault(rel, e.where, e.msg))
    return out


def _record_uses(comp, ctx, addr, role):
    for link in ctx.links:
        if link != addr:
            comp.uses.append((link, role, addr, None))


def _state_rules(s, faults):
    """The rules across the state's entries (after its shape fits)."""
    def f(where, msg):
        faults.append(Fault("state.json", where, msg))
    for key, field in (("objectives", "id"), ("objectives", "n"), ("orders", "id")):
        for v in _dupes([x[field] for x in s.get(key) or []]):
            f(f"state.{key}", f"the {field} {v!r} twice")
    for key, field in (("blueprints", "bp"), ("rejected", "giver")):
        for v in _dupes([x[field] for x in s.get(key) or []]):
            f(f"state.{key}", f"{v} is listed twice")
    for v in _dupes([(x["ladder"], x.get("org")) for x in s.get("standing") or []]):   # one org's standing on one ladder
        f("state.standing", f"{v[0]}{' for ' + v[1] if v[1] else ''} is listed twice")
    going = [o["id"] for o in s["objectives"] if o["status"] == "in_progress"]
    if len(going) > 1:
        f("state.objectives", f"{', '.join(going)} are all in progress; Now shows one, so one is")
    runs = [r["id"] for r in s["plan"].get("runs") or []]
    for v in _dupes(runs):
        f("state.plan.runs", f"the id {v!r} twice")
    cur = s["plan"].get("current_run")
    if cur and cur not in runs:
        f("state.plan.current_run", f"no run {cur!r}")
    for key in FACTS:
        for i, x in enumerate(s.get(key) or []):
            if "known" not in x:                         # the shapes require it; kept as the rule's own line
                f(f"state.{key}[{i}].known", "missing: every fact has its known (R-J2)")


# ---------------------------------------------------------------------------------- user.js
def _pair(link, name_of):
    return [link, name_of(link)]


def _known(k):
    return {x: k[x] for x in ("kind", "what", "when") if x in k}


def _note(v, name_of):
    return T.fill_names(T.compile_text(v), name_of) if v else None


def _put(d, k, v):
    if v is not None:
        d[k] = v


def hangar(state, name_of):
    """The hangar, from state.json alone (R-J1): no text is read for a fact."""
    def entry(x, links, plain=(), bools=()):
        d = {}
        for k in links:
            if k in x:
                d[k] = _pair(x[k], name_of)
        for k in plain:
            if k in x:
                d[k] = x[k]
        for k in bools:
            if k in x:
                d[k] = x[k]
        if "known" in x:
            d["known"] = _known(x["known"])
        _put(d, "note", _note(x.get("note"), name_of))
        return d
    out = {"ships": [], "items": [], "lots": [], "orders": [], "blueprints": [], "standing": [], "rejected": []}
    for x in state["ships"]:
        d = entry(x, ("ship", "at"), bools=("pledge",))
        if x.get("fitted"):
            d["fitted"] = [entry(f, ("item",), bools=("crafted",)) for f in x["fitted"]]
        out["ships"].append(d)
    for x in state.get("items") or []:
        out["items"].append(entry(x, ("item", "at"), ("n",), ("crafted",)))
    for x in state["lots"]:
        out["lots"].append(entry(x, ("ore", "at"), ("q", "scu")))
    for x in state["orders"]:
        d = entry(x, ("station",), ("id", "state", "ready_at", "label"))
        d["lots"] = [entry(l, ("ore",), ("q", "scu")) for l in x["lots"]]
        out["orders"].append(d)
    for x in state.get("blueprints") or []:
        out["blueprints"].append(entry(x, ("bp", "from"), ("received",)))
    for x in state.get("standing") or []:
        out["standing"].append(entry(x, ("ladder", "org"), ("value", "goal_rank")))
    for x in state.get("rejected") or []:
        out["rejected"].append(entry(x, ("giver",), ("what",)))
    return out


def objectives(state, name_of):
    """Each objective with its needs against the lots (the dashboard's counting rule)."""
    out = []
    for o in state["objectives"]:
        d = {k: o[k] for k in ("id", "n", "status", "chip", "title", "next_step", "done", "slots_label", "slots") if k in o}
        if "plan" in o:
            d["plan"] = _pair(o["plan"], name_of)
        if o.get("materials"):
            needs = []
            for m in o["materials"]:
                floor = m.get("min_quality", 0)
                lots = [{"q": l["q"], "scu": l["scu"], "at": _pair(l["at"], name_of), "counts": dashplan.counted(l, floor)}
                        for l in state["lots"] if l["ore"] == m["ore"]]
                n = {"ore": _pair(m["ore"], name_of), "need_scu": m["need_scu"],
                     "held_scu": dashplan.two(dashplan.held(state, m)), "lots": lots}
                for k in ("min_quality", "floor_open"):
                    if k in m:
                        n[k] = m[k]
                needs.append(n)
            d["needs"] = needs
        out.append(d)
    return out


def overlay(comp):
    """Per `kind:id` the store names: what the user owns, fitted, keeps there, is standing on,
    rejected, planned, wrote or noted about it. Store records are [address, name] pairs."""
    s, name_of = comp.state, comp.name_of
    ov = {}

    def add(link, role, item):
        lst = ov.setdefault(link, {}).setdefault(role, [])
        if item not in lst:
            lst.append(item)
    if s.get("home"):
        ov.setdefault(s["home"], {})["home"] = True
    for x in s["ships"]:
        add(x["ship"], "owned", {"what": "ship", "at": _pair(x["at"], name_of)})
        add(x["at"], "here", _pair(x["ship"], name_of))
        for f in x.get("fitted") or []:
            add(f["item"], "fitted", {"on": _pair(x["ship"], name_of), "crafted": f.get("crafted", False)})
    for x in s.get("items") or []:
        add(x["item"], "owned", {"what": "item", "n": x["n"], "at": _pair(x["at"], name_of)})
        add(x["at"], "here", _pair(x["item"], name_of))
    for x in s["lots"]:
        add(x["ore"], "owned", {"what": "lot", "q": x["q"], "scu": x["scu"], "at": _pair(x["at"], name_of)})
        add(x["at"], "here", _pair(x["ore"], name_of))
    for x in s["orders"]:
        add(x["station"], "here", {"order": x["id"], "label": x["label"]})
        for l in x["lots"]:
            add(l["ore"], "refining", {"q": l["q"], "scu": l["scu"], "at": _pair(x["station"], name_of),
                                       "ready_at": x["ready_at"]})
    for x in s.get("blueprints") or []:
        add(x["bp"], "owned", {"what": "blueprint", "received": x.get("received")})
        if x.get("from"):
            add(x["from"], "awarded", _pair(x["bp"], name_of))
    for x in s.get("standing") or []:
        d = {"value": x["value"]}
        _put(d, "goal_rank", x.get("goal_rank"))
        if x.get("org"):                       # an org's standing hangs on the org: several orgs share a ladder
            d["ladder"] = _pair(x["ladder"], name_of)
            ov.setdefault(x["org"], {})["standing"] = d
        else:
            ov.setdefault(x["ladder"], {})["standing"] = d
    for x in s.get("rejected") or []:
        ov.setdefault(x["giver"], {})["rejected"] = True
    for o in s["objectives"]:
        me = _pair(f"objective:{o['id']}", name_of)
        for m in o.get("materials") or []:
            add(m["ore"], "planned", me)
        if o.get("plan"):
            add(o["plan"], "planned", me)
    for link in _plan_links(s["plan"]):
        ov.setdefault(link, {})["dashboard"] = True          # named by the dashboard's plan (a run, a sale, the method)
    for link, role, addr, _x in comp.uses:
        add(link, role, _pair(addr, name_of))
    return {k: ov[k] for k in sorted(ov)}


def _plan_links(p):
    out = []
    if p.get("refine_method"):
        out.append(p["refine_method"])

    def walk(x):
        if isinstance(x, str) and T.link_parts(x):
            out.append(x)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
    walk(p.get("runs") or [])
    walk(p.get("sell") or [])
    return out


def user_value(comp):
    s, name_of = comp.state, comp.name_of
    objs = objectives(s, name_of)
    current = next((o["id"] for o in objs if o["status"] == "in_progress"),
                   next((o["id"] for o in objs if o["status"] != "done"), None))
    entries = [(d["day"], e) for d in comp.days for e in d["entries"]]
    latest = sorted(entries, key=lambda de: (de[0], int(de[1]["id"].rsplit("-", 1)[1])), reverse=True)[:LATEST]
    months = {}
    for d in comp.days:
        m = months.setdefault(d["day"][:7], {"month": d["day"][:7], "file": f"journal.{d['day'][:7]}", "days": 0, "entries": 0})
        m["days"] += 1
        m["entries"] += len(d["entries"])
    h = hangar(s, name_of)
    u = {"schema": 1, "updated": s["updated"], "build": s["build"]}
    if s.get("home"):
        u["home"] = _pair(s["home"], name_of)
    if s.get("balance"):
        u["balance"] = {"auec": s["balance"]["auec"], "known": _known(s["balance"]["known"])}
    u["now"] = {"orders": h["orders"], "ships": [{"ship": x["ship"], "at": x["at"]} for x in h["ships"]],
                "latest": [{"id": e["id"], "day": day, "kind": e["kind"], "title": e["title"]} for day, e in latest],
                "asks": comp.asks}
    if current:
        u["now"]["objective"] = current
    u["objectives"] = objs
    u["hangar"] = h
    u["plans"] = [{k: p[k] for k in ("id", "title", "status", "updated", "summary")} for p in comp.plans]
    u["notes"] = [{"topic": t["topic"], "title": t["title"],
                   "current": sum(1 for n in t["notes"] if n["status"] == "current"),
                   "superseded": sum(1 for n in t["notes"] if n["status"] == "superseded")} for t in comp.topics]
    u["journal"] = [months[k] for k in sorted(months, reverse=True)]
    u["overlay"] = overlay(comp)
    return u


def search_rows(comp):
    """The store's share of the search index: [kind, id, name, its words] per store record."""
    rows = []
    for d in comp.days:
        for e in d["entries"]:
            body = " ".join(T.words(t) for b in e["body"] for t in _block_texts(b))
            rows.append(["entry", e["id"], T.words(e["title"]), body])
    for p in comp.plans:
        body = " ".join(T.words(t) for b in p["blocks"] for t in _block_texts(b))
        rows.append(["plan", p["id"], T.words(p["title"]), (T.words(p["summary"]) + " " + body).strip()])
    for t in comp.topics:
        for n in t["notes"]:
            if n["status"] == "current":
                rows.append(["note", n["id"], comp.names[f"note:{n['id']}"], T.words(n["text"])])
    for o in comp.state["objectives"]:
        rows.append(["objective", o["id"], o["title"], o.get("next_step", "")])
    return rows


def _block_texts(b):
    for k, v in b.items():
        if k in ("p", "h", "ask", "alt"):
            yield v
        elif k in ("list", "steps"):
            yield from v
        elif k == "table":
            yield from v["head"]
            for r in v["rows"]:
                yield from r


def script(name, value):
    """A classic script handing one value to the app: SCG.put(name, JSON.parse("...")). The JSON is
    a string literal, so it parses fast and can carry no code; ASCII only, so the bytes are the same
    on every machine."""
    inner = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return f"SCG.put({json.dumps(name)}, JSON.parse({json.dumps(inner, ensure_ascii=True)}));\n".encode("ascii")


def app_files(comp):
    """{file name: bytes} of the store's app data, for the live channel's folder."""
    files = {"user.js": script("user", user_value(comp))}
    months = {}
    for d in comp.days:
        months.setdefault(d["day"][:7], []).append(d)
    for m, days in months.items():
        files[f"journal.{m}.js"] = script(f"journal.{m}", {"month": m, "days": sorted(days, key=lambda d: d["day"], reverse=True)})
    files["plans.js"] = script("plans", {"plans": sorted(comp.plans, key=lambda p: p["id"])})
    files["notes.js"] = script("notes", {"topics": sorted(comp.topics, key=lambda t: t["topic"])})
    return files


JOURNAL_FILE_RE = re.compile(r"journal\.[0-9]{4}-[0-9]{2}\.js\Z")


def status_bytes(faults):
    if not faults:
        return script("build-status", {"ok": True})
    return script("build-status", {"ok": False, "faults": len(faults), "fault": str(faults[0])})


# ---------------------------------------------------------------------------------- writing
WRITE_TRIES = 21                          # 0.1 s apart: about two seconds while a reader holds a file


def write_bytes(path, data, tries=None):
    """Through a temporary file beside the target and a rename, retried while a reader holds the
    old file (Windows refuses the rename then)."""
    tries = tries or WRITE_TRIES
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
                time.sleep(0.1)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def remove_file(path, tries=None):
    """Remove a file, retried while a reader holds it."""
    tries = tries or WRITE_TRIES
    for i in range(tries):
        try:
            os.unlink(path)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.1)


class CommitError(Exception):
    """A change of the build could not be made (a file held past the retry, or any OSError): the
    changes made before it were put back. `undo` lists the ones that could not be."""

    def __init__(self, path, error, undo):
        super().__init__(f"{path}: {error}")
        self.path, self.error, self.undo = path, error, undo


def commit(changes):
    """Make every change of `changes`, a list of (path, bytes, or None to remove the file), in order,
    or none of them: when one fails, those made before it are put back as they were (their bytes
    read before each change) and CommitError is raised. Returns nothing."""
    done = []
    for path, data in changes:
        path = Path(path)
        try:
            old = path.read_bytes() if path.exists() else None
            if data is None:
                remove_file(path)
            else:
                write_bytes(path, data)
        except OSError as e:
            undo = []
            for p, before in reversed(done):
                try:
                    if before is None:
                        remove_file(p)
                    else:
                        write_bytes(p, before)
                except OSError as e2:
                    undo.append(f"{p}: {type(e2).__name__}: {e2}")
            raise CommitError(path, f"{type(e).__name__}: {e}", undo) from None
        done.append((path, old))


def raw_hash(raw):
    """The store's content hash over (rel, bytes) pairs in path order; a zip's comment holds it."""
    h = hashlib.sha256()
    for rel, data in raw:
        h.update(rel.encode("utf-8") + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()


def store_hash(user_dir):
    """The content hash of the store as it is on disk now."""
    return raw_hash([(rel, p.read_bytes()) for rel, p in store_files(user_dir)])


def history_zips(history):
    """The history's zips, oldest first, as (path, datetime of its stamp)."""
    out = []
    if Path(history).is_dir():
        for p in Path(history).iterdir():
            m = ZIP_RE.match(p.name)
            if m and p.is_file():
                y, mo, d, hms = m.group(1), m.group(2), m.group(3), m.group(4)
                try:
                    t = datetime.datetime(int(y), int(mo), int(d), int(hms[:2]), int(hms[2:4]), int(hms[4:]))
                except ValueError:
                    continue
                out.append((p, t, int(m.group(5) or 0)))
    return [(p, t) for p, t, _n in sorted(out, key=lambda x: (x[1], x[2]))]


def zip_hash(path):
    try:
        with zipfile.ZipFile(path) as z:
            c = z.comment.decode("ascii", "replace")
    except (OSError, zipfile.BadZipFile):
        return None
    m = re.fullmatch(r"scguide-user sha256=([0-9a-f]{64})", c)
    return m.group(1) if m else None


def zip_bytes(raw):
    """A zip of the store's files from their bytes as read (`raw`, (rel, bytes) in path order), its
    content hash in the comment. Made in memory: what build checked is what it zips."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, data in raw:
            info = zipfile.ZipInfo(rel, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
        z.comment = f"scguide-user sha256={raw_hash(raw)}".encode("ascii")
    return buf.getvalue()


def new_zip(raw, history, now):
    """(path, bytes) of the zip `build` adds under `history` when the store differs from the newest
    zip there, or None when nothing changed. Writes nothing."""
    zips = history_zips(history)
    if zips and zip_hash(zips[-1][0]) == raw_hash(raw):
        return None
    stamp = now.strftime("%Y-%m-%d-%H%M%S")
    name, k = f"{stamp}.zip", 1
    while (Path(history) / name).exists():
        k += 1
        name = f"{stamp}-{k}.zip"
    return Path(history) / name, zip_bytes(raw)


def prune_history(history, now, held=None):
    """Every zip of the last KEEP_DAYS days is kept; before that, the newest of each ISO week; the
    newest of all always. Returns the paths removed. Only this tool's zip names are touched. A zip
    that cannot be removed (held past the retry) stays, and goes into `held` when a list is given:
    the next build tries again."""
    zips = history_zips(history)
    if not zips:
        return []
    cut = now - datetime.timedelta(days=KEEP_DAYS)
    keep = {zips[-1][0]}
    weeks = {}
    for p, t in zips:
        if t >= cut:
            keep.add(p)
        else:
            weeks[t.isocalendar()[:2]] = p          # oldest first, so the newest of a week stays
    keep.update(weeks.values())
    removed = []
    for p, _t in zips:
        if p not in keep:
            try:
                remove_file(p)
            except OSError as e:
                if held is not None:
                    held.append((p, f"{type(e).__name__}: {e}"))
                continue
            removed.append(p)
    return removed


def restore_zip(zip_path, dest):
    """Unpack a history zip into `dest`, which must be absent or empty (move the store aside first)."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"{dest} is not empty: move the store aside first")
    with zipfile.ZipFile(zip_path) as z:
        for n in z.namelist():
            parts = n.split("/")
            if n.startswith("/") or "\\" in n or ":" in n or any(x in ("", ".", "..") for x in parts):
                raise ValueError(f"{zip_path}: an entry outside the store: {n!r}")
        for n in z.namelist():
            target = dest.joinpath(*n.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(n))


# ---------------------------------------------------------------------------------- build, check
def prepare(paths, ids):
    """(faults, Compiled, {file: bytes}, plan bytes or None): everything a build would write, made in
    memory and checked."""
    st = read_store(paths.user)
    faults, comp = check_store(st, ids)
    if faults:
        return faults, None, None, None
    files = app_files(comp)
    for name, data in files.items():
        if len(data) > MAX_APP_FILE_BYTES:
            faults.append(Fault(name, "", f"{len(data):,} bytes, more than the app data's {MAX_APP_FILE_BYTES:,} (R-C5)"))
    if faults:
        return faults, None, None, None
    return [], comp, files, dashplan.plan_bytes(comp.plan)


def build(paths, ids, now=None, out=print):
    """Check the store, zip it if it changed, write its app data and the dashboard's plan. Nothing is
    written but build-status.js when any check fails. Returns an exit code."""
    if not paths.user.is_dir():
        out(f"user: no store at {paths.user}; nothing of the store written")
        return 0
    try:
        faults, comp, files, plan = prepare(paths, ids)
    except Exception as e:                                  # never a traceback, and never half a build
        faults = [Fault("store", "", f"an error in the tool: {type(e).__name__}: {e}")]
    if faults:
        for f in faults:
            out(f"STORE  {f}")
        write_bytes(paths.status, status_bytes(faults))
        out(f"user: nothing written but {paths.status.name} ({len(faults)} fault{'s' if len(faults) != 1 else ''})")
        return 1
    now = now or datetime.datetime.now()
    # every change, worked out before any is made: the zip of the bytes checked (R-J5 first), the app
    # files, the journal months gone, the plan, the status last; made all or none (commit)
    try:
        changes, lines = [], []
        z = new_zip(comp.raw, paths.history, now)
        if z:
            changes.append(z)
            lines.append(f"kept   {z[0]}")
        for name, data in files.items():
            target = paths.app / name
            if not target.exists() or target.read_bytes() != data:
                changes.append((target, data))
                lines.append(f"wrote  {target}")
        if paths.app.is_dir():
            for p in sorted(paths.app.iterdir()):
                if JOURNAL_FILE_RE.match(p.name) and p.name not in files:
                    changes.append((p, None))
                    lines.append(f"gone   {p}")
        if paths.plan_out is not None and (not paths.plan_out.exists() or paths.plan_out.read_bytes() != plan):
            changes.append((paths.plan_out, plan))
            lines.append(f"wrote  {paths.plan_out}")
        changes.append((paths.status, status_bytes([])))
        commit(changes)
    except (OSError, CommitError) as e:
        held = e.path if isinstance(e, CommitError) else getattr(e, "filename", None) or "a file"
        why = e.error if isinstance(e, CommitError) else f"{type(e).__name__}: {e}"
        fault = Fault("build", "", f"could not write {held} ({why}); nothing written: close what holds it and build again")
        out(f"WRITE  {fault}")
        for u in getattr(e, "undo", []):
            out(f"WRITE  could not put back {u}")
        try:
            write_bytes(paths.status, status_bytes([fault]))
        except OSError as e2:
            out(f"WRITE  could not write {paths.status} either ({type(e2).__name__}: {e2})")
        return 1
    for line in lines:
        out(line)
    held = []
    for p in prune_history(paths.history, now, held):
        out(f"pruned {p}")
    for p, why in held:
        out(f"held   {p}: not pruned ({why}); the next build tries again")
    for c in comp.cuts:
        out(f"cut    plan.json, {c}")
    return 0


def check(paths, ids, out=print):
    """Every check of the store and of what it wrote; changes nothing. Returns 0 or 1."""
    if not paths.user.is_dir():
        out(f"user: no store at {paths.user}")
        return 0
    probs = []
    try:
        faults, comp, files, plan = prepare(paths, ids)
    except Exception as e:
        faults = [Fault("store", "", f"an error in the tool: {type(e).__name__}: {e}")]
    probs += [f"STORE  {f}" for f in faults]
    if not faults:
        for name, data in files.items():
            t = paths.app / name
            if not t.exists():
                probs.append(f"APP    {t} does not exist (run build)")
            elif t.read_bytes() != data:
                probs.append(f"APP    {t} is out of date with the store (run build)")
        if paths.app.is_dir():
            for p in paths.app.iterdir():
                if JOURNAL_FILE_RE.match(p.name) and p.name not in files:
                    probs.append(f"APP    {p} names a month the journal no longer has (run build)")
        if paths.plan_out is not None:
            if not paths.plan_out.exists():
                probs.append(f"PLAN   {paths.plan_out} does not exist (run build)")
            else:
                try:
                    about = json.loads(paths.plan_out.read_bytes().decode("utf-8")).get("_about")
                except (ValueError, AttributeError):
                    about = None
                if about != dashplan.ABOUT:
                    probs.append(f"PLAN   {paths.plan_out} was not written by this tool (its _about: {str(about)[:60]!r})")
                elif paths.plan_out.read_bytes() != plan:
                    probs.append(f"PLAN   {paths.plan_out} is out of date with the store (run build)")
        zips = history_zips(paths.history)
        if not zips or zip_hash(zips[-1][0]) != raw_hash(comp.raw):
            probs.append(f"ZIP    the store as it is has no zip in {paths.history} (run build)")
    for p in probs:
        out(p)
    return 1 if probs else 0
