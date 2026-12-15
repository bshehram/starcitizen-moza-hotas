"""scguide.changes_app - the Changes files the app reads: the newest diff of `guide.py kb diff` made into
scripts a file:// page can load (plan T854, stage C3 part B; the data contract is T885's DATA.md section 7;
R-C9: `manifest.changes` and these files hold the newest diff that ends in the channel, each file under
R-C5's limit, `null` with no diff).

Called by compile.py's hook (stage C3 part A), looked up as `store_module()` looks up the store:

    files(data_dir, channel, index) -> ({file name: bytes}, manifest entry or None)

`data_dir` is guide/data, `channel` `live` or `ptu`, `index` the build's ids index ({"kind:id": name},
compile_game's fourth value). Pure: it reads the changes folder and writes nothing. The hook puts the
files into the app folder beside the others (so `manifest.files` hashes them) and the entry into
`manifest.changes`; with no diff it gets ({}, None) and writes `"changes": null`. A fault (a summary that
names a table file the folder lacks, a file over the limit, a table named `changes`) is a
compile.BuildError, so the build fails and writes nothing. OWN_FILE matches every name this module
writes: the hook adds it to compile.OWN_FILE so that a `changes.js` of an earlier build is removed as
stale when there is no diff any more (compile.OWN_FILE matches `changes.dNN.js` already, not `changes.js`).

Which diff (each a folder guide/data/changes/<from>__<to>[__<sides>]/ written by scguide/diff.py):
  live   diff.latest_live(): the newest folder whose summary ends in live (prev -> live after a patch)
  ptu    the newest folder whose summary goes from live to ptu ("what the PTU would change"); its touches
         are left out (`null`), as the PTU channel shows nothing of the store (plan 4.9, R-T3), and it has
         no rename map (diff.py writes renames only for a diff that ends in live)

What is written (DATA.md section 7; three choices of this module are marked [C3-B]):
  changes.js      {"from": {channel, build}, "to": {channel, build}, "renames": {old address: new address},
                  "touches": [...] or null (no store, or the ptu channel), "tables": [...]}
    a touch       {"address", "name", "what", "lines", "yours"}: `what` is diff.py's (changed, renamed,
                  removed); `address` is the record's address in this build when the build holds it (a
                  renamed record's NEW address, so a link opens it), else null (a removed record); `name`
                  the record's name now (a removed one's last name); `lines` the report's lines about the
                  record, each with its leading word dropped (the record's name, or "renamed:"), the
                  field worded by field_label(): "stats.fire_rate 600 -> 540 (-10 %, nerf)", and for a
                  rename first "Old Gun (ship_item:a) -> New Gun (ship_item:b)"; a removed record has no
                  line; `yours` the store places that link it, as diff.py lists them
    a table       {"table", "label", "added", "removed", "renamed", "changed", "chunks": [i, ...]} and
                  "side": "new" / "old" for a table found on one side only. [C3-B] `chunks` is a list
                  (DATA.md's example has `"chunk": 0`): every chunk the table's lists are in, in order, []
                  when all four counts are 0. Every table the diff compared is listed, at 0 too
  changes.dNN.js  {"chunk": i, "tables": {table: {"added", "removed", "renamed", "changed"}}}; a table too
                  big for one chunk is split across chunks under the same name, the app concatenates its
                  parts in chunk order; every part carries all four lists
    added         [address or null, name]                  (address null when this build lacks it)
    removed       [null, name]                             (gone from this build)
    renamed       [old address, new address, new name, old name, fields]   [C3-B] DATA.md shows the first
                  three; the old name (S4 prints both names) and the field changes that came with the
                  rename are appended. The two addresses are the ids diff.py gives each side (shown as
                  words), null where a side has none
    changed       [address or null, name, fields]
    a field       [field words, old, new, change or null, direction or null]: old and new worded by
                  diff.fmt ("(absent)" for a field on one side only, never 0); change as the report words
                  it ("+20 %", or "+2" from 0); direction diff.py's own ("buff", "nerf", "up", "down") or
                  null for a value that is no number. Nothing is called a buff or a nerf here.

Records are the diff's: every map of records in a table is listed, not only its `records` (armor's and
clothing's `entries`, places_extra's places, the blueprint table's side maps), a record with no address as
its name alone; so a table's counts here can be larger than its count in the manifest [seen: a diff of the
real 4.10.201.48085 tables against a prev side holding one table listed 7,728 added rows with no address
among about 19,600, all in one chunk of 1.13 MB].

Tables: the diff's table names are kept, except that a dashboard table the app holds as a reused table
(ids.REUSED: dashboard/briefs and dashboard/contracts are both `contracts`) is listed under the app's
name, its lists after one another; its label is sections.TABLES' label. Any other table (a dashboard
table the app does not hold, dashboard/crafting) keeps its diff name, which is also its label [C3-B: no
words are invented for it]. Order: the app's tables in sections.TABLES order, then the rest in the diff's.
Within a table: added and removed in the diff's order, changed records and their fields in the report's
(the largest relative change first; a name two records share is followed by the record's key in
brackets, as in the report). Names and values are cleaned of the game's markup as compile.plain cleans
app data. A chunk is closed before the item that would take its written bytes past CHUNK_LIMIT (the
compile's, counted exactly as compile.search_parts counts: the writer escapes character by character).

Field words: field_label() gives the label part A declares for the field's path in its app table
(scguide/display.py), else the path as diff.py names it. The lookup itself is declared_label(), which
returns None until the lead connects it to display.py (the brief's note: part A was not on main when
this module was written).
"""
import json
import re
from pathlib import Path

from . import compile as gcompile
from . import diff, ids, sections

NAME = 'changes'
OWN_FILE = re.compile(r'changes(?:\.d[0-9]{2,4})?\.js\Z')
LISTS = ('added', 'removed', 'renamed', 'changed')
DASH = 'dashboard/'


# ------------------------------------------------------------------------------------- which diff
def _summary(folder):
    return diff.read_json(Path(folder) / 'summary.json') or {}


def folder_for(data_dir, channel):
    """The changes folder of the channel's newest diff, or None."""
    if channel == 'live':
        return diff.latest_live(data_dir)
    if channel != 'ptu':
        raise gcompile.BuildError('changes: no channel %r (live or ptu)' % channel)
    best = None
    for s in sorted(Path(data_dir, diff.CHANGES).glob('*/summary.json')):
        doc = diff.read_json(s) or {}
        if (doc.get('from') or {}).get('channel') == 'live' and (doc.get('to') or {}).get('channel') == 'ptu':
            key = (s.stat().st_mtime, s.parent.name)
            if best is None or key > best[0]:
                best = (key, s.parent)
    return best[1] if best else None


# ------------------------------------------------------------------------------------- words
def declared_label(table, kind, path):
    """The label part A (scguide/display.py) declares for `path` in the app table `table` (a record of
    `kind`, or None), or None. A path is matched with every `[...]` read as `[]`, against the head facts and
    the stats figures of the table's declared pages (`display.parse`); with no kind, a label only when every
    declared kind of the table that names the path gives the same one. Nothing else is guessed."""
    try:
        from scguide import display
    except ImportError:
        return None
    want = re.sub(r'\[[^\]]*\]', '[]', path)
    kinds = [kind] if kind else sorted({k for (tb, k) in display.DECL if tb == table})
    found = set()
    for k in kinds:
        if (table, k) not in display.DECL:
            continue
        blocks, _shown, _consumed, _hidden, head = display.parse(table, k)
        for hp, label in head:
            if hp == want and label:
                found.add(label)
        for blk in blocks:
            for grp in blk.get('groups', ()):
                for ip, label, unit in grp['items']:
                    if ip == want and label:
                        found.add('%s (%s)' % (label, unit) if unit else label)
    return found.pop() if len(found) == 1 else None


def field_label(table, kind, path):
    """The words for a changed field: the declared label, else the path as diff.py names it."""
    return declared_label(table, kind, path) or path


def app_table(table):
    """The name the Changes files list a diff table under: a dashboard table the app reuses gets the app's
    table name (ids.REUSED), every other table keeps its own."""
    if table.startswith(DASH):
        stem = table[len(DASH):]
        for name, (_adapter, stems) in ids.REUSED.items():
            if stem in stems:
                return name
    return table


def label_of(table):
    decl = sections.TABLES.get(table)
    return (decl or {}).get('label') or table


def _kind(addr):
    return addr.split(':', 1)[0] if isinstance(addr, str) and ':' in addr else None


def _value(v):
    return diff.fmt(diff.MISSING if v is diff.MISSING else gcompile.plain(v))


def _change(c):
    """The change as the report words it after the values: '+20 %', '+2' from 0, None for no number."""
    if 'dir' not in c:
        return None
    if c.get('pct') is not None:
        return '%+g %%' % c['pct']
    return '%s%s' % ('+' if c['delta'] > 0 else '', diff.fmt(c['delta']))


def _ordered(fields):
    return sorted(fields, key=lambda c: (-diff._weight(c), c['field']))


def field_cells(table, kind, c):
    return [field_label(table, kind, c['field']), _value(c.get('old', diff.MISSING)),
            _value(c.get('new', diff.MISSING)), _change(c), c.get('dir')]


def field_line(table, kind, c):
    """The report's line for the field (diff.line_of) with the record's name dropped, the field worded."""
    shown = dict(c, field=field_label(table, kind, c['field']))
    for side in ('old', 'new'):
        if side in shown:
            shown[side] = gcompile.plain(shown[side])
    return diff.line_of('', shown)[2:]


# ------------------------------------------------------------------------------------- the lists
class _Names:
    """A record's name: the build's (compile-cleaned) name when the build holds its address, else its own."""

    def __init__(self, index):
        self.index = index

    def here(self, addr):
        return addr if isinstance(addr, str) and addr in self.index else None

    def name(self, r):
        a = self.here(r.get('addr'))
        return self.index[a] if a else (gcompile.plain(r.get('name')) or r.get('key'))


def table_lists(doc, at, names):
    """The four lists of one diff table, as the app reads them."""
    seen = {}
    for nm in [r['new']['name'] for r in doc['renamed'] if r['fields']] + [r['name'] for r in doc['changed']]:
        seen[nm] = seen.get(nm, 0) + 1
    changed = []
    for r in doc['changed']:
        kind = _kind(r.get('addr'))
        name = names.name(r)
        if seen.get(r['name'], 0) > 1:
            name = '%s [%s]' % (name, r['key'])
        weight = max(diff._weight(c) for c in r['fields'])
        changed.append((-weight, name, [names.here(r.get('addr')), name,
                                        [field_cells(at, kind, c) for c in _ordered(r['fields'])]]))
    changed.sort(key=lambda x: (x[0], x[1]))
    return {
        'added': [[names.here(r.get('addr')), names.name(r)] for r in doc['added']],
        'removed': [[None, gcompile.plain(r.get('name')) or r.get('key')] for r in doc['removed']],
        'renamed': [[r['old'].get('addr'), r['new'].get('addr'), names.name(r['new']),
                     gcompile.plain(r['old'].get('name')) or r['old'].get('key'),
                     [field_cells(at, _kind(r['new'].get('addr')), c) for c in _ordered(r['fields'])]]
                    for r in doc['renamed']],
        'changed': [row for _w, _n, row in changed],
    }


def touch_of(t, doc, at, names):
    """One `touches` entry from the summary's touch and its table's diff."""
    what, addr = t['what'], t['addr']
    if what == 'renamed':
        r = next((x for x in doc['renamed'] if x['old'].get('addr') == addr), None)
        rec = r['new'] if r else None
        lines = (['%s -> %s' % (diff._label(r['old']), diff._label(r['new']))]
                 + [field_line(at, _kind(rec.get('addr')), c) for c in _ordered(r['fields'])]) if r else []
    elif what == 'changed':
        rec = next((x for x in doc['changed'] if x.get('addr') == addr), None)
        lines = [field_line(at, _kind(addr), c) for c in _ordered(rec['fields'])] if rec else []
    else:
        rec = next((x for x in doc['removed'] if x.get('addr') == addr), None)
        lines = []
    if rec is None:
        raise gcompile.BuildError('changes: the summary\'s touch %s %s is in no list of %s' % (what, addr, t['table']))
    return {'address': None if what == 'removed' else names.here(rec.get('addr')),
            'name': (gcompile.plain(rec.get('name')) or rec.get('key')) if what == 'removed' else names.name(rec),
            'what': what, 'lines': lines, 'yours': list(t.get('where') or [])}


# ------------------------------------------------------------------------------------- the chunks
def _esc(text):
    """The bytes `text` takes inside the written JSON.parse("...") string (compile.script's escaping)."""
    return len(json.dumps(text, ensure_ascii=True)) - 2


def _js(v):
    return json.dumps(v, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def _empty():
    return {k: [] for k in LISTS}


class _Packer:
    """Fills changes.dNN.js in order, counting each chunk's written bytes exactly as it grows."""

    def __init__(self, cap):
        self.cap, self.out, self.i, self.doc, self.size = cap, {}, 0, None, 0

    def name(self):
        return gcompile.chunk_name(NAME, self.i)[:-3]

    def start(self):
        self.doc = {'chunk': self.i, 'tables': {}}
        self.size = len(gcompile.script(self.name(), self.doc))

    def cost(self, t, lst, item):
        """The bytes the item adds to the open chunk (with its table's part, when the chunk has none yet)."""
        add, filled = 0, False
        if t not in self.doc['tables']:
            add += _esc(_js(t) + ':' + _js(_empty())) + (1 if self.doc['tables'] else 0)
        else:
            filled = bool(self.doc['tables'][t][lst])
        return add + _esc(_js(item)) + (1 if filled else 0)

    def close(self):
        blob = gcompile.script(self.name(), self.doc)
        if len(blob) != self.size:
            raise gcompile.BuildError('%s: %d bytes written where %d were counted' % (self.name(), len(blob), self.size))
        self.out[self.name() + '.js'] = blob

    def put(self, t, lst, item):
        """Add the item; the number of the chunk it went into."""
        if self.doc is None:
            self.start()
        add = self.cost(t, lst, item)
        if self.size + add > self.cap and self.doc['tables']:
            self.close()
            self.i += 1
            self.start()
            add = self.cost(t, lst, item)
        if self.size + add > self.cap:
            raise gcompile.BuildError('%s: an item of %s (%s) takes a chunk of %d bytes, over %d (R-C5): %s'
                                      % (self.name(), t, lst, self.size + add, self.cap, _js(item)[:120]))
        self.doc['tables'].setdefault(t, _empty())[lst].append(item)
        self.size += add
        return self.i


def chunks_of(order, lists, cap=None):
    """{"changes.dNN.js": bytes} and {table: [chunk numbers]}: every list item of every table, in order,
    a chunk closed before the item that would take its written bytes past `cap` (CHUNK_LIMIT)."""
    pack = _Packer(gcompile.CHUNK_LIMIT if cap is None else cap)
    where = {t: [] for t in order}
    for t in order:
        for lst in LISTS:
            for item in lists[t][lst]:
                i = pack.put(t, lst, item)
                if not where[t] or where[t][-1] != i:
                    where[t].append(i)
    if pack.doc is not None:
        pack.close()
    return pack.out, where


# ------------------------------------------------------------------------------------- the files
def files(data_dir, channel, index, cap=None):
    """({file: bytes}, the manifest's `changes` entry) of the channel's newest diff, or ({}, None)."""
    if NAME in sections.TABLES:
        raise gcompile.BuildError('changes: a table named %r would share its chunk files with the Changes files' % NAME)
    folder = folder_for(data_dir, channel)
    if folder is None:
        return {}, None
    summary = _summary(folder)
    tables = summary.get('tables')
    if not isinstance(tables, dict) or not isinstance(summary.get('from'), dict) or not isinstance(summary.get('to'), dict):
        raise gcompile.BuildError('changes: %s holds no diff summary' % (Path(folder) / 'summary.json'))
    names = _Names(index)
    docs = {}
    for t, counts in tables.items():
        p = Path(folder) / ('%s.json' % t.replace('/', '.'))
        doc = diff.read_json(p)
        if not isinstance(doc, dict) or any(not isinstance(doc.get(k), list) for k in LISTS):
            raise gcompile.BuildError('changes: %s, named by its summary, is missing or no table diff' % p)
        if {k: len(doc[k]) for k in LISTS} != {k: (counts or {}).get(k) for k in LISTS}:
            raise gcompile.BuildError('changes: %s does not hold the counts its summary gives (%s)' % (p, counts))
        docs[t] = doc
    lists, entries = {}, {}
    for t, doc in docs.items():
        at = app_table(t)
        part = table_lists(doc, at, names)
        if at not in lists:
            lists[at] = {k: [] for k in LISTS}
            entries[at] = {'table': at, 'label': label_of(at)}
        for k in LISTS:
            lists[at][k].extend(part[k])
        if doc.get('side'):
            entries[at]['side'] = doc['side']
    order = [t for t in sections.TABLES if t in lists] + [t for t in lists if t not in sections.TABLES]
    chunk_files, where = chunks_of(order, lists, cap)
    store = channel == 'live' and summary.get('touches') is not None
    touches = None
    if store:
        touches = [touch_of(x, docs[x['table']], app_table(x['table']), names) for x in summary['touches']]
    head = {'from': summary['from'], 'to': summary['to'],
            'renames': (summary.get('renames') or {}) if channel == 'live' else {},
            'touches': touches,
            'tables': [dict(entries[t], **{k: len(lists[t][k]) for k in LISTS}, chunks=where[t]) for t in order]}
    out = {'changes.js': gcompile.script(NAME, head)}
    out.update(chunk_files)
    for k, v in out.items():
        if len(v) > gcompile.MAX_FILE:
            raise gcompile.BuildError('%s is %d bytes, over %d (R-C5)' % (k, len(v), gcompile.MAX_FILE))
    entry = {'from': summary['from'], 'to': summary['to'], 'files': list(out)}
    return out, entry
