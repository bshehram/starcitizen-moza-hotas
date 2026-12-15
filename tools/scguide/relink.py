"""scguide.relink - the store's links, and `guide.py user relink` (plan T854, 4.8; R-J6; stage C2).

A link to a game record sits in the store in exactly two forms (scguide/user.py and scguide/text.py):
  - a whole string that is the address `kind:id`, in a link position: in state.json a field user.SHAPES
    types as a link, a `plain_or_link` field (a target's ore) or a value of an open entry (a run's or a
    sell entry's own keys) that reads as an address (text.link_parts); in a journal entry or a plan its
    `refs`, in a note its `about`, and in a `live` block its `blueprints` and `ladder`;
  - a link token inside a text, `[[kind:id]]` or `[[kind:id|words]]`, read as text.py reads it (a
    backslash before [ or another escapable character makes it literal).
Nothing else is a link: a plain text that happens to read `ship:x` is left alone.

`store_links(user_dir)` lists them ({address: ["file: where", ...]}, for the diff's "touches you").
`relink(user_dir, renames)` rewrites every link whose address the rename map names, and nothing else
(R-J6): each file is changed only inside the JSON strings that hold such a link, byte for byte elsewhere,
written through a temporary file and a rename; it returns what it changed. The rename map is the one a
diff that ends in `live` wrote (`summary.json`'s `renames`, scguide/diff.py); a diff that ends in `ptu`
is refused, since a store link never names a PTU record (R-T2).
"""
import json
import re
from pathlib import Path

from . import text as T
from . import user as U

STORE_SUFFIX = '.json'
WS = re.compile(r'[ \t\r\n]*')
SCALAR = re.compile(r'-?[0-9][0-9.eE+-]*|true|false|null')


class RelinkError(Exception):
    """A rename map that may not be applied, or a store file that cannot be read."""


# ---------------------------------------------------------------------- a JSON reader that keeps places
def string_spans(s):
    """[(path, start, end, value)] of every string VALUE of the JSON text `s` (object keys are not values);
    `path` is a tuple of keys and list indexes; `s[start:end]` is the string as written, quotes included."""
    out = []
    i = _value(s, WS.match(s, 0).end(), (), out)
    if WS.match(s, i).end() != len(s):
        raise ValueError('text after the JSON value')
    return out


def _string(s, i):
    if s[i] != '"':
        raise ValueError('a string expected at %d' % i)
    j = i + 1
    while s[j] != '"':
        j += 2 if s[j] == '\\' else 1
    return json.loads(s[i:j + 1]), j + 1


def _value(s, i, path, out):
    c = s[i]
    if c == '"':
        v, j = _string(s, i)
        out.append((path, i, j, v))
        return j
    if c in '{[':
        close, n = ('}' if c == '{' else ']'), 0
        i = WS.match(s, i + 1).end()
        if s[i] == close:
            return i + 1
        while True:
            if c == '{':
                key, i = _string(s, i)
                i = WS.match(s, i).end()
                if s[i] != ':':
                    raise ValueError('a colon expected at %d' % i)
                i = WS.match(s, i + 1).end()
                i = _value(s, i, path + (key,), out)
            else:
                i = _value(s, i, path + (n,), out)
                n += 1
            i = WS.match(s, i).end()
            if s[i] == ',':
                i = WS.match(s, i + 1).end()
                continue
            if s[i] != close:
                raise ValueError('%s expected at %d' % (close, i))
            return i + 1
    m = SCALAR.match(s, i)
    if not m:
        raise ValueError('a value expected at %d' % i)
    return m.end()


# ------------------------------------------------------------------------------------- where links are
def text_links(s):
    """[(start, end, address)] of the link tokens of a text: the address's place inside `s`."""
    out, i = [], 0
    while i < len(s):
        if s[i] == '\\' and i + 1 < len(s) and s[i + 1] in T.ESCAPABLE:
            i += 2
            continue
        if s.startswith('[[', i):
            j = i + 2
            while j < len(s) and s[j] != '|' and not s.startswith(']]', j):
                j += 1
            out.append((i + 2, j, s[i + 2:j]))
            i = j
            continue
        i += 1
    return out


def _state_positions(obj, shape, path, out):
    """Add to `out` the paths of state.json whose string is a whole link, by user.SHAPES."""
    if shape == 'target' and isinstance(obj, str):
        if T.link_parts(obj):
            out.add(path)
        return
    if not isinstance(obj, dict) or shape not in U.SHAPES:
        return
    spec = U.SHAPES[shape]
    for k, v in obj.items():
        if k in spec and k != '_open':
            _typed(v, spec[k][0], path + (k,), out)
        elif spec.get('_open'):
            _open(v, path + (k,), out)


def _typed(v, typ, path, out):
    if isinstance(typ, list):
        for i, x in enumerate(v if isinstance(v, list) else []):
            _typed(x, typ[0], path + (i,), out)
    elif isinstance(typ, tuple) and typ[0] == 'link':
        if isinstance(v, str):
            out.add(path)
    elif typ == 'plain_or_link':
        if isinstance(v, str) and T.link_parts(v):
            out.add(path)
    elif isinstance(typ, str) and typ in U.SHAPES:
        _state_positions(v, typ, path, out)


def _open(v, path, out):
    if isinstance(v, str):
        if T.link_parts(v):
            out.add(path)
    elif isinstance(v, list):
        for i, x in enumerate(v):
            _open(x, path + (i,), out)
    elif isinstance(v, dict):
        for k, x in v.items():
            _open(x, path + (k,), out)


def _doc_positions(rel, doc):
    """The paths of a store file whose string is a whole link."""
    out = set()
    if rel == 'state.json':
        _state_positions(doc, 'state', (), out)
        return out

    def walk(x, path):
        if isinstance(x, dict):
            if 'live' in x:
                bps = x.get('blueprints')
                if isinstance(bps, list):
                    out.update(path + ('blueprints', i) for i, s in enumerate(bps) if isinstance(s, str))
                if isinstance(x.get('ladder'), str):
                    out.add(path + ('ladder',))
            for k, v in x.items():
                if k in ('refs', 'about') and isinstance(v, list):
                    out.update(path + (k, i) for i, s in enumerate(v) if isinstance(s, str))
                else:
                    walk(v, path + (k,))
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, path + (i,))
    walk(doc, ())
    return out


def where(path):
    s = ''
    for p in path:
        s += '[%d]' % p if isinstance(p, int) else ('.%s' % p if s else str(p))
    return s


def file_links(rel, raw):
    """[(path, span start, span end, value, [(start, end, address)] inside the value, whole?)] of one
    store file's text: every string value that holds a link."""
    try:
        doc = json.loads(raw)
        spans = string_spans(raw)
    except (ValueError, IndexError) as e:
        raise RelinkError('%s is not readable JSON: %s' % (rel, e))
    whole = _doc_positions(rel, doc)
    out = []
    for path, a, b, v in spans:
        if path in whole:
            out.append((path, a, b, v, [(0, len(v), v)], True))
        else:
            toks = text_links(v)
            if toks:
                out.append((path, a, b, v, toks, False))
    return out


def _files(user_dir):
    return [(rel, p) for rel, p in U.store_files(user_dir) if rel.endswith(STORE_SUFFIX)]


def store_links(user_dir):
    """{address: sorted ["file: where"]} of every link of the store; None when there is no store."""
    user_dir = Path(user_dir)
    if not user_dir.is_dir():
        return None
    out = {}
    for rel, p in _files(user_dir):
        for path, _a, _b, _v, toks, _whole in file_links(rel, p.read_bytes().decode('utf-8')):
            for _s, _e, addr in toks:
                out.setdefault(addr, set()).add('%s: %s' % (rel, where(path)))
    return {k: sorted(v) for k, v in out.items()}


def relink(user_dir, renames, write=True):
    """Rewrite the links the rename map names; [(file, where, old address, new address)] of each change.
    With write False nothing is written (a dry run)."""
    changes = []
    for rel, p in _files(user_dir):
        raw = p.read_bytes().decode('utf-8')
        edits = []
        for path, a, b, v, toks, _whole in file_links(rel, raw):
            new_v, last, hit = '', 0, False
            for s, e, addr in toks:
                if addr in renames:
                    new_v += v[last:s] + renames[addr]
                    last, hit = e, True
                    changes.append((rel, where(path), addr, renames[addr]))
            if hit:
                edits.append((a, b, json.dumps(new_v + v[last:], ensure_ascii=False)))
        if edits and write:
            for a, b, enc in sorted(edits, reverse=True):
                raw = raw[:a] + enc + raw[b:]
            U.write_bytes(p, raw.encode('utf-8'))
    return changes


def renames_of(changes_dir):
    """The rename map of a changes folder, refusing one whose diff does not end in live (R-T2)."""
    p = Path(changes_dir) / 'summary.json'
    try:
        doc = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        raise RelinkError('no readable %s: %s' % (p, e))
    if (doc.get('to') or {}).get('channel') != 'live':
        raise RelinkError('%s is a diff to %s: the store links only live records (R-T2)'
                          % (Path(changes_dir).name, (doc.get('to') or {}).get('channel')))
    ren = doc.get('renames')
    if not isinstance(ren, dict) or not all(isinstance(k, str) and isinstance(v, str) and T.link_parts(k)
                                            and T.link_parts(v) for k, v in ren.items()):
        raise RelinkError('%s: `renames` must map addresses to addresses' % p)
    return ren
