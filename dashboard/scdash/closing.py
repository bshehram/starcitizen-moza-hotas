"""The closing state: the last known value of each item of a recording (plan T539 §5.4).

One fold, used by the recorder's writer (`recorder.py` gives it each line it writes and keeps the
result as `data/record/last.json`) and by the readers (`lastread.py`, `scdash.py last`, which fold the
lines `recordread.load` reads back). One code, so the file on disk and a fold of the recording agree by
construction. Pure: the standard library only, and nothing of the service (`recorder` imports this
module, never the other way round).

**An item** is a `tel` reading under its own name (`balance_auec`, `o.actor.vitals.heart_rate`) or
one of a `page` line's `PAGE_ITEMS` under `page.<key>` (`page.where`). A value is null, a bool, an
int (not a bool) of size at most 2**53, a finite float, or a text of at most `MAX_TEXT` characters;
anything else is ignored (the item keeps what it had).

**The rules of `take(line)`.** The fold holds `cur` (items holding now), `done` (items that stopped
holding, each with the time it stopped), `last_t` (the `t` of the last line taken) and `running`
(true from the start). "Stops at t" moves the item from `cur` to `done` with that time; a value that
holds again replaces its `done` entry when it stops again.

1. A line that is not a dict, whose `t` is not an int from 0 to 2**53 (a bool is not one), or whose
   `k` is not a str, is ignored. Otherwise `last_t = t`.
2. `head`: every item in `cur` stops at the old `last_t`; the recording's `start` is `t`, `tz` its
   `tz` when a text; `running` is true.
3. `tel`, only while `running`: `r` null stops every reading in `cur` at `t`; `r` a dict: with `full`
   1, every reading in `cur` that `r` does not name stops at `t`, then per name a null value stops it
   and any other value holds from now. A name is a str of at most `NAME_MAX` characters that does not
   start with `page.`.
4. `page`, only while `running`: the same for the keys of `PAGE_ITEMS` alone, as `page.<key>`.
5. `svc` "game gone": every item in `cur` stops at `t`; `game_gone` is `t`; `running` is false. So
   the tail's page lines ("No game running") change nothing.
6. `svc` "game appeared" or "service started": `running` is true.
7. `end`: every item in `cur` stops at `t`; `end` is `t` and `why` its `why` when a text.
8. Any other kind: nothing but `last_t`.

`full` counts only as the int 1 (`True` is not 1 here). A new name past `MAX_ITEMS` names (held and
stopped together) is ignored.

**Times.** `items(at=None)` gives `done` and each item still in `cur` with `t` = `at`, by default
`last_t`: the "game gone" mark for what was current at the quit, the line that took it away for what
went earlier, and the file's last line for a recording cut short.

`take`, `load`, `merge` and `fold` never raise, whatever they are given.
"""
import math
import re

VERSION = 1
PAGE_ITEMS = ("state", "where", "ship", "view", "mode", "master", "op")
MAX_ITEMS = 1024            # names kept; a new name past it is ignored
MAX_TEXT = 120              # a text value longer than this is ignored
NAME_MAX = 160              # an item's name longer than this is ignored
T_MAX = 1 << 53             # a time is an int from 0 to this
NUM_MAX = 1 << 53           # an int value larger than this in size is ignored
PAGE_PREFIX = "page."
RUN_WORDS = ("game appeared", "service started")   # svc words that set `running` (rule 6)

# A recording's file name: a copy of `recorder.NAME_RE`'s pattern (this module imports nothing of the
# service; `tests/test_closing.py` asserts the two patterns are equal).
NAME_RE = re.compile(r"run-([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2})-([0-9]{2})-([0-9]{2})-([0-9]{3})Z"
                     r"(?:-([1-9][0-9]{0,5}))?\.jsonl")

_ABSENT = object()


def _int(v):
    return type(v) is int


def _time(v):
    """A time: an int (not a bool) from 0 to T_MAX."""
    return type(v) is int and 0 <= v <= T_MAX


def _value(v):
    """A value an item may hold: null, a bool, a bounded int, a finite float, or a short text."""
    if v is None or type(v) is bool:
        return True
    if type(v) is int:
        return -NUM_MAX <= v <= NUM_MAX
    if type(v) is float:
        return math.isfinite(v)
    if type(v) is str:
        return len(v) <= MAX_TEXT
    return False


def _text(v):
    return v if type(v) is str and len(v) <= MAX_TEXT else None


def _name(v):
    return type(v) is str and 0 < len(v) <= NAME_MAX


def _tel_name(v):
    return _name(v) and not v.startswith(PAGE_PREFIX)


def _entry(e):
    """An item's entry {"v", "t"} judged: a new dict, or None when it does not fit."""
    if type(e) is not dict:
        return None
    v, t = e.get("v", _ABSENT), e.get("t")
    if v is _ABSENT or not _value(v) or not _time(t):
        return None
    return {"v": v, "t": t}


def _items_of(obj):
    """An items dict judged: each entry that fits, at most MAX_ITEMS of them (by name order)."""
    out = {}
    if type(obj) is not dict:
        return out
    try:
        names = sorted(k for k in obj if _name(k))
    except Exception:                        # a key that cannot be compared: nothing kept
        return out
    for k in names:
        if len(out) >= MAX_ITEMS:
            break
        e = _entry(obj.get(k))
        if e is not None:
            out[k] = e
    return out


def _recording_of(obj):
    """A recording dict judged: None unless a dict whose `name` fits NAME_RE; each other field that
    does not fit is None."""
    if type(obj) is not dict:
        return None
    name = obj.get("name")
    if type(name) is not str or not NAME_RE.fullmatch(name):
        return None
    out = {"name": name}
    for k in ("start", "game_gone", "end"):
        out[k] = obj.get(k) if _time(obj.get(k)) else None
    for k in ("tz", "why"):
        out[k] = _text(obj.get(k))
    return out


class Closing:
    """The fold over one recording's lines (the rules in this module's docstring)."""

    def __init__(self, base=None):
        self._cur = {}                       # name -> value, holding now
        self._done = dict(_items_of(base))   # name -> {"v", "t"}, stopped holding (or from an earlier recording)
        self._names = len(self._done)        # distinct names in _cur and _done together
        self._last_t = None
        self._running = True
        self._rec = {"name": None, "start": None, "tz": None, "game_gone": None, "end": None, "why": None}
        self.changed = False                 # the base came from disk: nothing new yet

    # -- the fold
    def take(self, line):
        """One line dict, as written or as read: any shape, never raises."""
        try:
            self._take(line)
        except Exception:                    # an object no JSON line can be (a dict subclass that raises)
            pass

    def _take(self, line):
        if not isinstance(line, dict):
            return
        t, k = line.get("t"), line.get("k")
        if not _time(t) or type(k) is not str:
            return
        old_t, self._last_t = self._last_t, t
        if old_t != t and self._cur:
            self.changed = True              # the held items' time moves with the last line
        if k == "head":
            self._stop_all(old_t if old_t is not None else t)
            self._set_rec("start", t)
            tz = _text(line.get("tz"))
            if tz is not None:
                self._set_rec("tz", tz)
            self._running = True
        elif k == "tel":
            if self._running and "r" in line:
                self._tel(line.get("r"), self._full(line), t)
        elif k == "page":
            if self._running:
                self._page(line, self._full(line), t)
        elif k == "svc":
            what = line.get("what")
            if what == "game gone":
                self._stop_all(t)
                self._set_rec("game_gone", t)
                self._running = False
            elif what in RUN_WORDS:
                self._running = True
        elif k == "end":
            self._stop_all(t)
            self._set_rec("end", t)
            why = _text(line.get("why"))
            if why is not None:
                self._set_rec("why", why)

    @staticmethod
    def _full(line):
        f = line.get("full")
        return type(f) is int and f == 1

    def _tel(self, r, full, t):
        if r is None:
            for name in [n for n in self._cur if not n.startswith(PAGE_PREFIX)]:
                self._stop(name, t)
            return
        if type(r) is not dict:
            return
        if full:
            for name in [n for n in self._cur if not n.startswith(PAGE_PREFIX) and n not in r]:
                self._stop(name, t)
        for name, v in list(r.items()):
            if _tel_name(name):
                self._put(name, v, t)

    def _page(self, line, full, t):
        if full:
            for key in PAGE_ITEMS:
                if key not in line and PAGE_PREFIX + key in self._cur:
                    self._stop(PAGE_PREFIX + key, t)
        for key in PAGE_ITEMS:
            if key in line:
                self._put(PAGE_PREFIX + key, line[key], t)

    def _put(self, name, v, t):
        if v is None:
            if name in self._cur:
                self._stop(name, t)
            return
        if not _value(v):
            return
        if name not in self._cur and name not in self._done:
            if self._names >= MAX_ITEMS:
                return
            self._names += 1
        old = self._cur.get(name, _ABSENT)
        if old is _ABSENT or old != v or type(old) is not type(v):
            self._cur[name] = v
            self.changed = True

    def _stop(self, name, t):
        self._done[name] = {"v": self._cur.pop(name), "t": t}
        self.changed = True

    def _stop_all(self, t):
        for name in list(self._cur):
            self._stop(name, t)

    def _set_rec(self, key, value):
        if self._rec[key] != value:
            self._rec[key] = value
            self.changed = True

    # -- what it holds
    def items(self, at=None):
        """{name: {"v": value, "t": ms}}: the stopped items with their stop time, and each held item
        with `at` (default: the last line's `t`)."""
        when = at if at is not None else self._last_t
        out = {name: dict(e) for name, e in self._done.items()}
        for name, v in self._cur.items():
            out[name] = {"v": v, "t": when}
        return out

    def recording(self):
        """{"name", "start", "tz", "game_gone", "end", "why"}, None where not said."""
        return dict(self._rec)

    def set_name(self, name):
        """The recording's file name (the lines do not carry it); one that does not fit NAME_RE is None."""
        self._set_rec("name", name if type(name) is str and NAME_RE.fullmatch(name) else None)

    def as_dict(self, written_ms):
        """The object of last.json: {"v", "written", "recording", "items"}, the items in name order."""
        items = self.items()
        self.changed = False
        return {"v": VERSION, "written": written_ms, "recording": self.recording(),
                "items": {name: items[name] for name in sorted(items)}}


def load(obj):
    """Judge a parsed last.json: (items, recording) with every part that does not fit dropped alone;
    ({}, None) for anything that is not such an object (`v` must be the int 1). Never raises."""
    try:
        if type(obj) is not dict or type(obj.get("v")) is not int or obj.get("v") != VERSION:
            return {}, None
        return _items_of(obj.get("items")), _recording_of(obj.get("recording"))
    except Exception:
        return {}, None


def merge(a, b):
    """Two items dicts: per name the entry with the newer `t` (equal: b's). Never raises: what is not
    an items dict counts as an empty one, and an entry that does not fit is left out."""
    a, b = _items_of(a), _items_of(b)
    out = dict(a)
    for name, e in b.items():
        old = out.get(name)
        if old is None or e["t"] >= old["t"]:
            out[name] = e
    return out


def fold(lines, base=None, name=None):
    """A Closing over an iterable of line dicts (anything else: no lines)."""
    c = Closing(base)
    if name is not None:
        c.set_name(name)
    try:
        it = iter(lines)
    except Exception:
        return c
    while True:
        try:
            line = next(it)
        except StopIteration:
            break
        except Exception:
            break
        c.take(line)
    return c
