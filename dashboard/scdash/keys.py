"""The keys beside each strip row, the keyboard-only list and the hands block (plan T781 §4.6,
§4.7; stage K4).

Everything a key says comes from `data/rig/actions.json`, the list `tools/gamedata.py actions`
writes (dashboard/RIG.md): each listed action's `inputs` (stage K1a) and the `lists` block (stage
K1b). Nothing here reads a game file, and nothing the game typed reaches the page without the
list: a label is the list's, a key's words are the list's `parts`, and a held item's class is a
lookup key only, never sent (KY-M8). A binding's raw string decides `shared` and is then dropped.

- `Loader` reads the list once per change of its size and time, by the route's rule
  (`actions.read_served`), into a `Snapshot`: `(map, action)` to its listed entry, each actionmap's
  dead operator modes, the activation tags, the `lists` block, and the list's build and game part.
  The service calls `load()` only when the start-up step publishes and when a game run ends, never
  per payload.
- `context()` is §4.6's table: what the user's hands are on, with the tool's family.
- `controls_block()` adds `keys`, `items[].parts` and `extra` to a view's strip; `hands_block()` is
  the message's top-level `hands`.
- `keys_word()` is KY-M6: "ok", "old" or "none".

dashboard/STATE.md ("`hands`", and Controls under "Blocks the views share") has the shapes.
"""
import json
import math

from . import actions as actionslib
from .words import clean_text

KEYS_MAX = 16                 # the most items an `extra` list or a hands block sends (`total` counts all)
HELD_MAX_S = 1800.0           # a held item older than this no longer counts (§4.6, KY-M2)
CONTEXTS = ("rig", "ground", "tool", "foot", "none")
HANDS_CONTEXTS = ("ground", "tool", "foot")   # the hands are off the rig: the view's own `controls` is null
DEVS = ("kb", "mouse", "pad")
# The strip modes that are operator modes (the list's group `modes.dead` is by operator mode);
# travel and cargo have none: nothing is left out there.
STRIP_OPERATOR = {"combat": "combat", "mining": "mining", "salvage": "salvage"}
EXTRA_TITLE = "Keyboard and mouse only"
PAD_GROUP = "On the controller"
KB_GROUP = "Keyboard and mouse only"
TITLES = {"ground": "Ground vehicle", "foot": "On foot"}   # the service's own words, when the list has none
TEXT_MAX = 120                # a label or a title
WORD_MAX = 40                 # one word of a key
PARTS_MAX = 6                 # words of one binding
INPUTS_MAX = 12               # bindings of one action
WAS_MAX = 8                   # entries of `was`
DOWN = ("downed", "dead")


def _text(x, n=TEXT_MAX):
    """A text of the list, cleaned (no control or bidi character) and cut, or None."""
    if not isinstance(x, str):
        return None
    t = clean_text(x).strip()[:n]
    return t or None


def _parts(x):
    """A binding's words: 1 to PARTS_MAX texts, each cleaned, or None."""
    if not isinstance(x, list) or not 0 < len(x) <= PARTS_MAX:
        return None
    out = [_text(w, WORD_MAX) for w in x]
    return out if all(out) else None


# ---------------------------------------------------------------------------- the list

class Snapshot:
    """One read of the list. Never changed after it is made (the board reads it from its own
    thread)."""

    def __init__(self, acts, dead, tags, lists, build, game_read):
        self.acts = acts              # (map, id) -> the listed action's dict (label, act, inputs)
        self.dead = dead              # map -> frozenset of operator modes the map is dead in
        self.tags = tags              # activation name -> its short tag ("" for most)
        self.lists = lists            # {"activities", "contexts", "tools"} or None
        self.build = build            # `_meta.build.version`
        self.game_read = game_read    # `_meta.game_read`

    def tag(self, mode):
        return self.tags.get(mode, "") if isinstance(mode, str) else ""


def parse(raw):
    """A Snapshot of the list's bytes, or None when they are not a list (`actions.list_facts`)."""
    facts = actionslib.list_facts(raw)
    if facts is None:
        return None
    doc = json.loads(raw.decode("utf-8"))
    meta = doc["_meta"]
    tags = {}
    act = meta.get("activation")
    for name, v in (act.items() if isinstance(act, dict) else ()):
        if isinstance(name, str) and isinstance(v, dict):
            t = v.get("tag")
            tags[name] = (_text(t, WORD_MAX) or "") if isinstance(t, str) else ""
    acts, dead = {}, {}
    groups = doc.get("groups")
    for g in groups if isinstance(groups, list) else ():
        if not isinstance(g, dict) or not isinstance(g.get("id"), str):
            continue
        m = g["id"]
        modes = g.get("modes")
        d = modes.get("dead") if isinstance(modes, dict) else None
        dead[m] = frozenset(x for x in d if isinstance(x, str)) if isinstance(d, list) else frozenset()
        for a in g.get("actions") if isinstance(g.get("actions"), list) else ():
            if isinstance(a, dict) and isinstance(a.get("id"), str):
                acts[(m, a["id"])] = a
    lists = doc.get("lists")
    if not isinstance(lists, dict):
        lists = None
    return Snapshot(acts, dead, tags, lists, facts["build"], facts["game_read"])


class Loader:
    """The list at `path`, read again only when its size or time changed (a stat, by the route's
    rule, then the read)."""

    def __init__(self, path):
        self.path = path
        self._sig = None
        self.snap = None

    def load(self):
        sig = actionslib.served_signature(self.path) if self.path is not None else None
        if sig is None:
            self._sig, self.snap = None, None
        elif sig != self._sig:
            self._sig = sig
            try:
                self.snap = parse(actionslib.read_served(self.path))
            except (ValueError, RecursionError, KeyError, TypeError, AttributeError):
                self.snap = None
        return self.snap


def keys_word(snap, installed=None, saved_now=None, saved_recorded=None, saved_known=False):
    """KY-M6: "none" with no usable list; "old" when its build is not the installed one (when
    that is known), its game part was not read, or the saved profile's stat differs from the
    step's record (`saved_known`: the record holds one, null included); else "ok"."""
    if snap is None:
        return "none"
    if not snap.game_read:
        return "old"
    if isinstance(installed, str) and installed and installed != snap.build:
        return "old"
    if saved_known and saved_now != saved_recorded:
        return "old"
    return "ok"


# ---------------------------------------------------------------------------- one binding

def binding(b, act_tag, snap=None):
    """A listed input as the payload's (§4.7): `dev`, `parts`, `tag` (its own `mode`'s tag, else
    the action's), `changed` (`src` "user", with `was` the replaced bindings' words), `shared`
    (False here: `mark_shared` decides), `axis` when set; a cleared slot is `{dev, cleared,
    changed, was}`. The raw string rides along as `_raw` until `mark_shared` takes it out. None
    for anything else."""
    if not isinstance(b, dict) or b.get("dev") not in DEVS:
        return None
    dev = b["dev"]
    ws = b.get("was")
    was = [p for p in (_parts(w.get("parts")) for w in ws[:WAS_MAX] if isinstance(w, dict)) if p] \
        if isinstance(ws, list) else []
    if b.get("cleared") is True:
        return {"dev": dev, "cleared": True, "changed": True, "was": was}
    parts = _parts(b.get("parts"))
    if parts is None:
        return None
    mode = b.get("mode")
    tag = (snap.tag(mode) if snap is not None else "") if isinstance(mode, str) and mode else (act_tag or "")
    changed = b.get("src") == "user"
    out = {"dev": dev, "parts": parts, "tag": tag, "changed": changed, "shared": False}
    if changed:
        out["was"] = was
    if b.get("axis") is True:
        out["axis"] = True
    raw = b.get("raw")
    out["_raw"] = raw if isinstance(raw, str) else None
    return out


def inputs_of(entry, snap):
    """(the action's tag, its inputs as the payload's) for a listed entry."""
    tag = snap.tag(entry.get("act"))
    xs = entry.get("inputs")
    out = [x for x in (binding(b, tag, snap) for b in (xs[:INPUTS_MAX] if isinstance(xs, list) else ())) if x]
    return tag, out


def mark_shared(drawn):
    """`drawn`: [(action key, inputs)] of one block. An input is `shared` exactly when another
    action of the block holds the same `dev` and raw string (KY-M4); then every `_raw` goes."""
    holders = {}
    for key, xs in drawn:
        for x in xs:
            r = x.get("_raw")
            if r is not None:
                holders.setdefault((x["dev"], r), set()).add(key)
    for key, xs in drawn:
        for x in xs:
            r = x.pop("_raw", None)
            if r is not None and "shared" in x:
                x["shared"] = len(holders.get((x["dev"], r), ())) > 1


# ---------------------------------------------------------------------------- the hands

def tool_family(cls, head, tools):
    """(family, the tool's name, the head's name) for a held item's class, or None when it is
    no listed tool. The class is matched EXACTLY against `tools[].class` (a magazine, the MaxLift's
    battery `grin_tractor_01_mag` or a drink never counts: the review T795 of K3). A multi-tool (a
    tool with `heads`) takes its head's family and name, the head matched exactly; with no head
    known its own family ("other" for the plain multi-tool, KY-M7) and the head None. Names are the list's."""
    if not isinstance(cls, str) or not isinstance(tools, list):
        return None
    for t in tools:
        if not isinstance(t, dict) or t.get("class") != cls:
            continue
        name = _text(t.get("name"))
        heads = t.get("heads")
        if isinstance(heads, list):
            for hd in heads:
                if isinstance(hd, dict) and isinstance(head, str) and hd.get("class") == head \
                        and isinstance(hd.get("family"), str):
                    return hd["family"], name, _text(hd.get("name"))
            fam = t.get("family")              # no head known: the tool's own family ("other" for the plain multi-tool)
            return (fam if isinstance(fam, str) else "other"), name, None
        fam = t.get("family")
        return (fam, name, None) if isinstance(fam, str) else None
    return None


def held_age(held, now):
    """Seconds since the held item's draw, or None."""
    t = held.get("t") if isinstance(held, dict) else None
    if not (isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t)):
        return None
    if not (isinstance(now, (int, float)) and math.isfinite(now)):
        return None
    return max(0.0, now - t)


def context(seat, eva, health, ship_type, ground_class, held, now, tools=None, strip=False):
    """§4.6's table: (word, family, tool) with `word` one of CONTEXTS, `family` the tool's family
    (only for "tool", else None), `tool` the `tool_family` triple or None.

    ground: the pilot's seat of a ground vehicle (`ship_type` "GROUND", or `ground_class` true:
    the ships table calls the class one). tool: a held item of a listed class, the seat not
    "pilot" or "seat", drawn at most HELD_MAX_S ago. foot: seat "foot", not EVA, not downed or
    dead. Else rig with a strip, none without. `held` must already be None while the game is not
    running (the board's job)."""
    if seat == "pilot" and (ship_type == "GROUND" or ground_class is True):
        return "ground", None, None
    if held is not None and seat not in ("pilot", "seat"):
        age = held_age(held, now)
        tf = tool_family(held.get("class"), held.get("head"), tools) if age is not None and age <= HELD_MAX_S else None
        if tf is not None:
            return "tool", tf[0], tf
    if seat == "foot" and eva is not True and health not in DOWN:
        return "foot", None, None
    return ("rig" if strip else "none"), None, None


def _item(entry, snap):
    """A list's entry as a drawn item: {what, tag, inputs}, or None with no label."""
    what = _text(entry.get("label")) if isinstance(entry, dict) else None
    if not what:
        return None, None
    tag, xs = inputs_of(entry, snap)
    return {"what": what, "tag": tag, "inputs": xs}, (entry.get("map"), entry.get("id"))


def _context_list(snap, key):
    if snap is None or snap.lists is None:
        return None
    cs = snap.lists.get("contexts")
    c = cs.get(key) if isinstance(cs, dict) else None
    return c if isinstance(c, dict) and isinstance(c.get("items"), list) else None


def hands_none(word="none"):
    """The block for `rig` and `none` (and the payload that failed to build): every other key null."""
    return {"context": word, "since_s": None, "title": None, "name": None, "head": None, "keys": None,
            "groups": None, "total": None}


def hands_block(word, snap, keys, tool=None, family=None, since_s=None, name=None):
    """The message's top-level `hands` (§4.7). `word` from `context()`; `keys` the KY-M6 word;
    `tool` the `tool_family` triple for "tool"; `name` the ground vehicle's name as the strip
    words it (or None). The context's list split in two, items with a gamepad binding first, each
    such item's inputs with the pad's first; at most KEYS_MAX items over both; `total` the list's
    length. With no list: the title alone, `groups` and `total` null, `keys` "none"."""
    if word not in HANDS_CONTEXTS:
        return hands_none(word if word in CONTEXTS else "none")
    key = {"ground": "ground", "foot": "foot"}.get(word) or ("tool.%s" % family)
    c = _context_list(snap, key) if keys != "none" else None
    title = _text(c.get("title")) if c else None
    title = title or TITLES.get(word)
    out = {"context": word, "since_s": None, "title": title, "name": None, "head": None,
           "keys": keys if c else "none", "groups": None, "total": None}
    if word == "tool":
        out["since_s"] = int(since_s) if isinstance(since_s, (int, float)) and math.isfinite(since_s) else None
        out["name"] = tool[1] if tool else None
        out["head"] = tool[2] if tool and tool[1] else None
    elif word == "ground":
        out["name"] = _text(name)
    if not c:
        return out
    pad, kb, drawn = [], [], []
    for e in c["items"]:
        it, k = _item(e, snap)
        if it is None:
            continue
        if any(x["dev"] == "pad" for x in it["inputs"]):
            it["inputs"].sort(key=lambda x: x["dev"] != "pad")   # stable: the pad's first
            pad.append((it, k))
        else:
            kb.append((it, k))
    total = len(pad) + len(kb)
    pad, kb = pad[:KEYS_MAX], kb[:max(0, KEYS_MAX - len(pad))]
    mark_shared([(k, it["inputs"]) for it, k in pad + kb])
    groups = [{"title": t, "items": [it for it, _ in g]} for t, g in ((PAD_GROUP, pad), (KB_GROUP, kb)) if g]
    out.update(groups=groups, total=total)
    return out


# ---------------------------------------------------------------------------- a view's strip

def plain(base, items):
    """A strip with `keys` "none": today's block, `parts` and `extra` null (KY-M6)."""
    out = dict(base, keys="none", extra=None)
    out["items"] = [dict(i, parts=None) for i in base["items"]]
    return out


def controls_block(base, items, mode, snap, keys):
    """A view's `controls` (§4.7): `base` today's block ({mode, title, items: [{where, what,
    status}]}), `items` the strip's items as refdata gives them (each with `parts`: [{what,
    actions: [[map, id]]}]), `mode` the strip's mode. With `keys` "none" (no list): `plain`.
    Each part's actions in the strip row's order, each with the list's label, its tag and its
    inputs (an action the list does not have is left out); `extra` the mode's keyboard-only list
    less the entries whose actionmap is dead in the strip's operator mode, at most KEYS_MAX,
    `total` its length, null when empty. `shared` over the strip and the list together."""
    if snap is None or keys not in ("ok", "old"):
        return plain(base, items)
    drawn = []
    out_items = []
    for i, it in enumerate(base["items"]):
        src = items[i] if i < len(items) else {}
        parts = []
        for p in src.get("parts") or ():
            if not isinstance(p, dict):
                continue
            acts = []
            for pair in p.get("actions") or ():
                if not (isinstance(pair, (list, tuple)) and len(pair) == 2):
                    continue
                e = snap.acts.get((pair[0], pair[1]))
                label = _text(e.get("label")) if isinstance(e, dict) else None
                if not label:
                    continue
                tag, xs = inputs_of(e, snap)
                drawn.append(((pair[0], pair[1]), xs))
                acts.append({"label": label, "tag": tag, "inputs": xs})
            parts.append({"what": _text(p.get("what")) or it["what"], "actions": acts})
        out_items.append(dict(it, parts=parts))
    extra = None
    acts = (snap.lists or {}).get("activities")
    lst = acts.get(mode) if isinstance(acts, dict) else None
    entries = lst.get("items") if isinstance(lst, dict) else None
    if isinstance(entries, list):
        op = STRIP_OPERATOR.get(mode)
        kept = []
        for e in entries:
            if not isinstance(e, dict):
                continue
            if op is not None and op in snap.dead.get(e.get("map"), ()):
                continue                                  # dead in this operator mode (KY-M5)
            it, k = _item(e, snap)
            if it is not None:
                kept.append((it, k))
        if kept:
            shown = kept[:KEYS_MAX]
            drawn.extend((k, it["inputs"]) for it, k in shown)
            extra = {"title": EXTRA_TITLE, "total": len(kept), "items": [it for it, _ in shown]}
    mark_shared(drawn)
    return dict(base, keys=keys, items=out_items, extra=extra)
