"""The store's text: three inline forms and typed blocks, compiled to tokens (SC Guide plan, 4.5).

Nothing in the store is HTML. A text is a string in which three forms have meaning, and everything
else is literal:

    **bold**              -> ["b", "bold"]
    {kind: detail}        -> ["m", kind, detail]      kind: seen, you, game, ref, inf
    {kind}                -> ["m", kind]              a mark with no detail
    [[kind:id]]           -> ["l", "kind:id", name]   the record's name, filled in by fill_names()
    [[kind:id|words]]     -> ["l", "kind:id", "words"]

A backslash before { } [ ] * or another backslash makes that character literal (\\} is a closing
brace inside a mark's detail). A backslash before anything else is a literal backslash. A run of
literal characters is one plain string in the token list.

A text fails (TextError, with where it failed) on: a mark of an unknown kind; a mark, a bold or a
link that is not closed; a closing brace, or ]], with nothing open (write \\} or \\]\\] for one);
a mark, a bold or a link inside another; a link whose address is no kind:id of a known kind, or
names no record; a < followed by a letter, a / or a ! (markup, R-J4), anywhere; and a lone
surrogate (a \\ud800 escape with no pair), which is no character (review T866, finding 5).

Blocks (a list of dicts, each with exactly one type key): {"p": text}, {"h": text},
{"list": [text]}, {"steps": [text]}, {"table": {"head": [text], "rows": [[text]]}},
{"img": "img/<file>", "alt": text}, {"ask": text}, and {"live": name, ...} with name one of
needs (objective: an objective's id, or blueprints: [bp links]), standing (ladder: a ladder link)
and reach (no parameters). An unknown block, an unknown key in a block, an empty text, an empty
table cell (write ? for a value not known) or a picture the store's img/ folder does not hold
fails. A live block is checked here and passed on with its parameters; what it shows is joined
from the store and the game tables when the app data is compiled.

Plain text, for the fields that go to the dashboard as typed (an objective's title, a run's note),
is checked by check_plain(): none of the three forms and no markup, so the dashboard and the app
show the same words.
"""

import re

MARK_KINDS = ("seen", "you", "game", "ref", "inf")
# Every kind a link may name (plan 4.2): the game tables' kinds, then the store's own.
GAME_KINDS = ("bp", "pool", "ore", "resource", "refinery", "method", "ship", "ship_item", "gear", "contract",
              "set", "giver", "event", "org", "ladder", "faction", "place", "shop", "jurisdiction", "crime",
              "loot", "maker", "board")
STORE_KINDS = ("entry", "plan", "note", "objective")
LINK_KINDS = GAME_KINDS + STORE_KINDS

LINK_RE = re.compile(r"([a-z_]+):([A-Za-z0-9_.-]{1,120})\Z")
MARKUP_RE = re.compile(r"<[A-Za-z/!]")
SURROGATE_RE = re.compile("[\ud800-\udfff]")      # a lone surrogate: no character, and no UTF-8 for it
ESCAPABLE = frozenset("{}[]*\\")
LIVE = ("needs", "standing", "reach")
IMG_RE = re.compile(r"img/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})\Z")
IMG_TYPES = (".png", ".jpg", ".jpeg", ".webp")
BLOCK_KEYS = {"p": (), "h": (), "list": (), "steps": (), "table": (), "img": ("alt",), "ask": (),
              "live": ("objective", "blueprints", "ladder")}


class TextError(ValueError):
    """A fault in a text or a block. `where` is the path inside the field ("body[2].list[0]")."""

    def __init__(self, msg, where=""):
        super().__init__(msg)
        self.msg = msg
        self.where = where

    def __str__(self):
        return f"{self.where}: {self.msg}" if self.where else self.msg


def link_parts(address):
    """(kind, id) of a link address, or None when it is no kind:id of a known kind."""
    if not isinstance(address, str):
        return None
    m = LINK_RE.match(address)
    if not m or m.group(1) not in LINK_KINDS:
        return None
    return m.group(1), m.group(2)


def _unescape(raw):
    out, i = [], 0
    while i < len(raw):
        if raw[i] == "\\" and i + 1 < len(raw) and raw[i + 1] in ESCAPABLE:
            out.append(raw[i + 1])
            i += 2
        else:
            out.append(raw[i])
            i += 1
    return "".join(out)


def _scan_to(s, i, end, what, opened_at):
    """The raw text from `i` up to the unescaped `end`, and the index after it. A mark, a bold or a
    link opened inside is a fault (no form holds another), as is the end of the text."""
    j = i
    while j < len(s):
        if s[j] == "\\" and j + 1 < len(s) and s[j + 1] in ESCAPABLE:
            j += 2
            continue
        if s.startswith(end, j):
            return s[i:j], j + len(end)
        if s[j] == "{" or s.startswith("[[", j) or (s.startswith("**", j) and end != "**"):
            inner = "a mark" if s[j] == "{" else ("a link" if s[j] == "[" else "a bold")
            raise TextError(f"{inner} inside {what} (character {j + 1}); close {what} first, or escape it with a backslash")
        j += 1
    raise TextError(f"{what} opened at character {opened_at + 1} is not closed (it needs {end!r})")


def compile_text(s, exists=None):
    """The tokens of one text. `exists(address)` says whether a link's target is a record; None
    checks only the address's form. A link with no words is ["l", address] until fill_names()."""
    if not isinstance(s, str):
        raise TextError("should be a text")
    _no_surrogate(s)
    m = MARKUP_RE.search(s)
    if m:
        raise TextError(f"markup at character {m.start() + 1} ({s[m.start():m.start() + 12]!r}); the store holds no "
                        "HTML: use **bold**, a {kind: detail} mark or a [[kind:id]] link")
    out, buf, i = [], [], 0

    def flush():
        if buf:
            out.append("".join(buf))
            buf.clear()

    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s) and s[i + 1] in ESCAPABLE:
            buf.append(s[i + 1])
            i += 2
        elif s.startswith("**", i):
            raw, j = _scan_to(s, i + 2, "**", "a bold", i)
            words = _unescape(raw)
            if not words.strip():
                raise TextError(f"an empty bold at character {i + 1}")
            flush()
            out.append(["b", words])
            i = j
        elif c == "{":
            raw, j = _scan_to(s, i + 1, "}", "a mark", i)
            kind, colon, detail = raw.partition(":")
            kind = kind.strip()
            if kind not in MARK_KINDS:
                raise TextError(f"a mark of an unknown kind: {kind[:20]!r} at character {i + 1} (the kinds: "
                                f"{', '.join(MARK_KINDS)}; write \\{{ for a literal brace)")
            detail = _unescape(detail).strip()
            if colon and not detail:
                raise TextError(f"the mark at character {i + 1} has a colon and no detail; write {{{kind}}}")
            flush()
            out.append(["m", kind, detail] if detail else ["m", kind])
            i = j
        elif s.startswith("[[", i):
            raw, j = _scan_to(s, i + 2, "]]", "a link", i)
            address, bar, words = raw.partition("|")
            address = address.strip()
            if not link_parts(address):
                raise TextError(f"a link to {address[:60]!r} at character {i + 1}: an address is kind:id with a known "
                                f"kind ({', '.join(LINK_KINDS)})")
            if exists is not None and not exists(address):
                raise TextError(f"a link to no record: {address}")
            words = _unescape(words).strip()
            if bar and not words:
                raise TextError(f"the link to {address} has a bar and no words; drop the bar for the record's name")
            flush()
            out.append(["l", address, words] if words else ["l", address])
            i = j
        elif c == "}":
            raise TextError(f"a closing brace with no mark open, at character {i + 1}; write \\}} for a literal one")
        elif s.startswith("]]", i):
            raise TextError(f"]] with no link open, at character {i + 1}; write \\]\\] for literal brackets")
        else:
            buf.append(c)
            i += 1
    flush()
    return out


def _no_surrogate(s):
    m = SURROGATE_RE.search(s)
    if m:
        raise TextError(f"a lone surrogate at character {m.start() + 1} ({ascii(m.group())}): it is no character "
                        "and cannot be written as UTF-8; type the character itself")


def check_plain(s):
    """A plain text, shown as typed by the dashboard and the app: none of the store's inline forms,
    no markup and no lone surrogate. Raises TextError."""
    if not isinstance(s, str) or not s.strip():
        raise TextError("should be a text")
    _no_surrogate(s)
    m = MARKUP_RE.search(s)
    if m:
        raise TextError(f"markup at character {m.start() + 1} ({s[m.start():m.start() + 12]!r})")
    for form, what in (("[[", "a link"), ("**", "a bold"), ("{", "a brace"), ("}", "a brace"), ("]]", "]]")):
        k = s.find(form)
        if k >= 0:
            raise TextError(f"{what} at character {k + 1}: this field is plain text, shown as typed on the dashboard; "
                            "put links and marks in the plan document")


def _links_in(tokens):
    for t in tokens:
        if isinstance(t, list) and t and t[0] == "l":
            yield t[1]


def compile_nonempty(s, exists, where):
    try:
        toks = compile_text(s, exists)
    except TextError as e:
        raise TextError(e.msg, where) from None
    if not toks or all(isinstance(t, str) and not t.strip() for t in toks):
        raise TextError("an empty text", where)
    return toks


class BlockContext:
    """What a block needs to be checked: which links exist, which objectives the store has, and the
    store's img/ folder. Every link and every question (an ask block) met is recorded, for the
    overlay and for Now."""

    def __init__(self, exists, objective_ids=(), img_names=()):
        self.exists = exists
        self.objective_ids = set(objective_ids)
        self.img_names = set(img_names)
        self.links = []          # every link address met, in order
        self.asks = []           # the tokens of every ask block met

    def text(self, s, where):
        toks = compile_nonempty(s, self.exists, where)
        self.links.extend(_links_in(toks))
        return toks

    def link(self, address, where, kinds=None):
        parts = link_parts(address)
        if not parts:
            raise TextError(f"not a link: {str(address)[:60]!r} (kind:id with a known kind)", where)
        if kinds and parts[0] not in kinds:
            raise TextError(f"a link to a {parts[0]}: this field takes a {' or '.join(kinds)}", where)
        if self.exists is not None and not self.exists(address):
            raise TextError(f"a link to no record: {address}", where)
        self.links.append(address)
        return address


def _text_list(ctx, v, where):
    if not isinstance(v, list) or not v:
        raise TextError("should be a list of texts, at least one", where)
    return [ctx.text(x, f"{where}[{i}]") for i, x in enumerate(v)]


def compile_block(b, ctx, where):
    if not isinstance(b, dict):
        raise TextError("a block is an object with one type key", where)
    types = [k for k in b if k in BLOCK_KEYS]
    if len(types) != 1:
        unknown = [k for k in b if k not in BLOCK_KEYS]
        if not types and unknown:
            raise TextError(f"an unknown block: {unknown[0]!r} (the blocks: {', '.join(BLOCK_KEYS)})", where)
        raise TextError(f"a block has exactly one type key, not {len(types)}", where)
    t = types[0]
    for k in b:
        if k != t and k not in BLOCK_KEYS[t]:
            raise TextError(f"an unknown key {k!r} in a {t} block", where)
    w = f"{where}.{t}"
    v = b[t]
    if t in ("p", "h"):
        return {t: ctx.text(v, w)}
    if t == "ask":
        toks = ctx.text(v, w)
        ctx.asks.append(toks)
        return {t: toks}
    if t in ("list", "steps"):
        return {t: _text_list(ctx, v, w)}
    if t == "table":
        if not isinstance(v, dict) or set(v) != {"head", "rows"}:
            raise TextError("a table is {\"head\": [...], \"rows\": [[...]]}", w)
        head = _text_list(ctx, v["head"], f"{w}.head")
        if not isinstance(v["rows"], list) or not v["rows"]:
            raise TextError("a table needs at least one row", f"{w}.rows")
        rows = []
        for i, r in enumerate(v["rows"]):
            if not isinstance(r, list) or len(r) != len(head):
                raise TextError(f"a row has {len(head)} cells, as the head does", f"{w}.rows[{i}]")
            rows.append([ctx.text(x, f"{w}.rows[{i}][{j}]") for j, x in enumerate(r)])
        return {t: {"head": head, "rows": rows}}
    if t == "img":
        m = IMG_RE.match(v) if isinstance(v, str) else None
        if not m or not m.group(1).lower().endswith(IMG_TYPES):
            raise TextError(f"a picture is img/<file> ({', '.join(IMG_TYPES)}), not {str(v)[:60]!r}", w)
        if m.group(1) not in ctx.img_names:
            raise TextError(f"no picture {v} in the store's img/ folder", w)
        if "alt" not in b:
            raise TextError("a picture needs its alt text", where)
        return {t: v, "alt": ctx.text(b["alt"], f"{where}.alt")}
    # live
    if v not in LIVE:
        raise TextError(f"an unknown live table: {str(v)[:30]!r} (the live tables: {', '.join(LIVE)})", w)
    params = {k: b[k] for k in b if k != t}
    out = {t: v}
    if v == "needs":
        if len(params) != 1 or not ({"objective", "blueprints"} & set(params)):
            raise TextError("a needs table takes one of objective (an objective's id) or blueprints (bp links)", where)
        if "objective" in params:
            if params["objective"] not in ctx.objective_ids:
                raise TextError(f"no objective {str(params['objective'])[:40]!r} in state.json", f"{where}.objective")
            out["objective"] = params["objective"]
            ctx.links.append(f"objective:{params['objective']}")
        else:
            bps = params["blueprints"]
            if not isinstance(bps, list) or not bps:
                raise TextError("blueprints is a list of bp links, at least one", f"{where}.blueprints")
            out["blueprints"] = [ctx.link(x, f"{where}.blueprints[{i}]", ("bp",)) for i, x in enumerate(bps)]
    elif v == "standing":
        if set(params) != {"ladder"}:
            raise TextError("a standing table takes ladder (a ladder link), and nothing else", where)
        out["ladder"] = ctx.link(params["ladder"], f"{where}.ladder", ("ladder",))
    elif params:
        raise TextError("a reach table takes no parameters", where)
    return out


def compile_blocks(blocks, ctx, where):
    if not isinstance(blocks, list):
        raise TextError("should be a list of blocks", where)
    return [compile_block(b, ctx, f"{where}[{i}]") for i, b in enumerate(blocks)]


def fill_names(x, name_of):
    """`x` with every ["l", address] completed to ["l", address, name]. Lists are rebuilt; a link
    that already has its words is kept."""
    if isinstance(x, list):
        if len(x) == 2 and x[0] == "l" and isinstance(x[1], str) and link_parts(x[1]):
            return ["l", x[1], name_of(x[1])]
        return [fill_names(v, name_of) for v in x]
    if isinstance(x, dict):
        return {k: fill_names(v, name_of) for k, v in x.items()}
    return x


def words(tokens, marks=False):
    """The words a reader sees in a text's tokens: plain text, bold, a link's words; a mark as
    "kind detail" only when `marks` is true. A link still without words shows its address."""
    out = []
    for t in tokens:
        if isinstance(t, str):
            out.append(t)
        elif t[0] == "b":
            out.append(t[1])
        elif t[0] == "l":
            out.append(t[2] if len(t) > 2 else t[1])
        elif t[0] == "m" and marks:
            out.append(" ".join(t[1:]))
    return re.sub(r"\s+", " ", "".join(out)).strip()
