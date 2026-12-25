"""scguide.compile - `guide.py build` and `check`: the game tables, the ref layers and the store made
into the app data the page loads (plan T854, sections 4.4, 4.6, 4.7, 4.13; R-C1 to R-C7).

Inputs (JSON only, never an archive, R-C7):
  guide/data/game/<channel>/*.json   the game tables (`kb build`); each must be declared in sections.TABLES
  dashboard/reference/<t>.json       the tables the Guide reuses (`--ref` moves the folder; the tests'
                                     fixture has its own): ids.REUSED names them
  guide/data/ref/*.json              community layers: {"_meta": {"source", "day", "kind", "by": "name"},
                                     "values": {exact record name: value}}; joined by exact name only
  guide/data/user/                   the store, through scguide/user.py (stage J1) when that module exists

Output, guide/data/app/<channel>/, each file a classic script `SCG.put("<name>", JSON.parse("..."))`:
  <table>.rows.js    {"table", "columns", "rows": [[kind, id, name, chunk, <a value per column>...]]}, and for
                     a table with an `entries` map (armor, clothing: the fold of finishes, stage K6)
                     "entries": [[entry id, name, [the addresses of its records, base first]]]
  <table>.dNN.js     {"table", "chunk", "records": {"kind:id": detail}}; a detail is {kind, id, name, table,
                     section, data, links: {rel: [[addr, name]]}, back: {back name: [[addr, name]]},
                     unlinked (only when a soft link joined nothing): {rel: [words]}, ref (only when a
                     layer has the record): [{source, day, value}]; a link carrying a qualifier (a
                     contract's rank band on its ladder, a rank's name on its reward) is [addr, name, q],
                     in `links` and in the target's `back` alike
  search.NN.js       {"kind": [...], "id": [...], "name": [...], "words": [...]}, parallel arrays: every game
                     record in table order, then the store's rows (user.search_rows), cut into parts of
                     at most SEARCH_PART written bytes (ruling T876, 5: the app loads every part and
                     concatenates); a record's words hold its owner's name (sections.OWNER_RELS: an
                     item's maker), which rows carry too, as the column `_owner` where a table declares it
  manifest.js        written LAST: schema, channel, build, generated, sections, kinds, per table its
                     label, files, count, chunks, columns, facets, sort, layout, build and date (and
                     `extends` / `extended_by`, M7); `relations` (every entry of sections.RELATIONS with
                     its links and how many joined nothing); `search` {files, count}; the store's
                     `updated`; and the sha256 of every file it names
  ../build-status.js {"ok": true}, or the first fault: the only file a refused build writes (a ptu
                     build keeps its own in app/ptu/, R-T1)

Rules this module keeps:
  - Every link's (source kind, relation, target kind) must be declared in sections.RELATIONS, else the
    build fails naming the table, the record and the triple (ruling T876, M1). A link of a `hard`
    relation must reach a record (R-C2): else the build fails naming the record, the relation and the
    target, and writes nothing but build-status.js. A link of a `soft` relation that reaches nothing is
    kept as its words on the record (`unlinked`), counted in the manifest's `relations`, and printed;
    when the relation (its source kind and name, over all its target kinds) has 50 links or more and
    more than its ceiling percent of them reach nothing, the build fails naming the relation and its
    first five such links (M3, M4). A join on a name links only a unique match (M5, ids.py).
  - Every link A -rel-> B puts A in B's `back` under the relation's `back` name, whichever table
    declared it (R-C3), and every link and back-link carries its target's name (R-C4). One (relation,
    target) stated twice, from either end (Node.link_from, M2), is one link.
  - A table's parts that sections.EXTENDS names are merged into the base table's records of the same
    address (M7): data[<table>] holds the entry; an entry with no base record fails the build, or makes
    a record of the base table (`orphans: node`: the 17 ship classes ships.json lacks). Every ship
    gets `data._variant`: its spec's `variant` when it has a spec, else ships.json's (ruling T876, 1).
  - Detail chunks are cut by a hash of the address, never by position: a table has 2^k chunks, the
    least k for which every chunk's written bytes stay under CHUNK_LIMIT, so adding one record moves no
    other record unless the count of chunks has to double (R-C5: no file over MAX_FILE).
  - Nothing of the clock goes into app data: a second build of the same inputs writes the same bytes
    (R-C1). Every file goes through a temporary file and a rename; files no longer named are removed
    after the manifest is written.
  - A build is all or nothing (4.13; fix round T877 after review T873): every file of the app folder, the
    status file and the store's status and plan are read before the first write, and any fault after it
    (a file held, the store's build failing, the manifest not written) puts them all back as they were,
    removes the files the build added, and leaves build-status.js naming the fault (exit 1).
  - An input is read whole or the build fails naming it (exit 2): a table that cannot be read, that is no
    JSON object, or holds NaN or an infinity (named by its path in the table: `ships.json:
    ships.<key>.mass is NaN`) is never compiled as an empty table; the writer refuses NaN too. A reused
    table the folder does not hold is only `missing` in the manifest. A new table's keys must be ids of
    the id rule already (ids.rule_id). Strings holding the game's markup (`<EM4>`) are cleaned as
    common.clean_text cleans the K tables' text, line breaks kept (plain()); other strings are kept as
    they are.
  - A record too big for any chunk fails naming the record. `check` also names any other `.js` file in the
    app folder that no manifest names (the page would never load it), except while the store has faults.
"""
import argparse
import contextlib
import hashlib
import importlib
import importlib.util
import json
import math
import os
import re
import sys
import time
from pathlib import Path

from . import boards, display, ids, sections
from .kb import common

SCHEMA = 1
MAX_FILE = 2_097_152                 # R-C5
CHUNK_LIMIT = 1_900_000              # a chunk's written bytes; the JSON.parse escaping adds ~9 % (P0, T855)
MAX_CHUNKS = 4096
SEARCH_PART = 1_000_000              # a search part's written bytes (ruling T876, 5)
LINK_FLOOR = 50                      # a soft relation's ceiling applies from this many links (M3)
REF_DIR = common.ROOT / 'dashboard' / 'reference'
PLAN_OUT = common.ROOT / 'dashboard' / 'data' / 'plan.json'
OWN_FILE = re.compile(r'(?:[a-z0-9_]+\.rows|[a-z0-9_]+\.d[0-9]{2,4}|search|search\.[0-9]{2,4}|manifest|changes)\.js\Z')


class BuildError(Exception):
    """A fault that stops the build: a link to no record, an address twice, an undeclared table."""


# ------------------------------------------------------------------------------------- the scripts
def script(name, value):
    """`SCG.put(name, JSON.parse("..."))`, ASCII only: the same form as scguide/user.py writes. A value
    JSON.parse would refuse (NaN, an infinity) is a BuildError naming the file, never written (T877)."""
    try:
        inner = json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=False, allow_nan=False)
    except ValueError as e:
        raise BuildError('%s: %s (JSON.parse refuses it)' % (name, e))
    return ('SCG.put(%s, JSON.parse(%s));\n' % (json.dumps(name), json.dumps(inner, ensure_ascii=True))).encode('ascii')


def status_bytes(fault=None, count=0):
    if fault is None:
        return script('build-status', {'ok': True})
    return script('build-status', {'ok': False, 'faults': count, 'fault': str(fault)})


def sha(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------------------------------ inputs
class _NotFinite:
    """A number JSON.parse refuses (NaN, Infinity, or a float past the double's range), as read."""
    __slots__ = ('text',)

    def __init__(self, text):
        self.text = text


def _first_not_finite(v, path=()):
    """(path, _NotFinite) of the first such number in a parsed document, or None."""
    if isinstance(v, _NotFinite):
        return path, v
    items = v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()
    for k, x in items:
        hit = _first_not_finite(x, path + (str(k),))
        if hit:
            return hit
    return None


def read_json(path, missing_ok=False):
    """A table or a layer as a dict. A file that is not there is None only with `missing_ok` (a reused
    table the folder lacks); any other read fault, a document that is no JSON object, or a number
    JSON.parse refuses is a BuildError naming the file (and the record): a table that cannot be read is
    never compiled as an empty one (review T873, findings 6 and 10)."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        if missing_ok:
            return None
        raise BuildError('%s could not be read: it does not exist' % path)
    except OSError as e:
        raise BuildError('%s could not be read (%s: %s)' % (path, type(e).__name__, e.strerror or e))
    bad = []

    def not_finite(text):
        bad.append(text)
        return _NotFinite(text)

    def number(text):
        f = float(text)
        return f if math.isfinite(f) else not_finite(text)
    try:
        doc = json.loads(raw.decode('utf-8'), parse_constant=not_finite, parse_float=number)
    except ValueError as e:
        raise BuildError('%s is not valid JSON: %s' % (path, e))
    if bad:
        where, v = _first_not_finite(doc)
        raise BuildError('%s: %s is %s, a number JSON.parse refuses (no table may hold NaN or an infinity)'
                         % (path.name, '.'.join(where) or 'the document', v.text))
    if not isinstance(doc, dict):
        raise BuildError('%s is no JSON object (a %s); a table is never compiled as an empty one'
                         % (path, type(doc).__name__))
    return doc


def has_game_tables(game_dir):
    """True when `kb build` has written at least one game table into the folder."""
    return any(Path(game_dir).glob('*.json'))


def missing_line(run):
    """[] when every table `kb build` writes is there, else [the line that names the ones that are not]: a
    link into one of them fails with words about a record, which says nothing of the cause (T1158)."""
    gone = sorted(t for t in set(sections.TABLES) - set(ids.REUSED) if not (run.game / ('%s.json' % t)).is_file())
    return ['%d game table(s) are not there: %s. %s' % (len(gone), ', '.join(gone), first_step(run.channel))] if gone else []


def first_step(channel):
    """What to run when it has not, for `build`, `check` and `guide.py status`. The command stands last, with
    no period, so that it can be copied."""
    return ('The game\'s own tables come first, with the game closed: python tools/guide.py kb build%s'
            % ('' if channel == 'live' else ' --channel %s' % channel))


def load_tables(game_dir, ref_dir):
    """({table: doc} in compile order, {file name: doc} of the reused files, [missing reused tables])."""
    tables, missing = {}, []
    for p in sorted(Path(game_dir).glob('*.json')):
        if p.stem not in sections.TABLES:
            raise BuildError('game table %s is not declared in scguide/sections.py (TABLES)' % p.stem)
        tables[p.stem] = read_json(p)
    files = {}
    for table, (_fn, names) in ids.REUSED.items():
        for name in names:
            if name not in files:
                files[name] = read_json(Path(ref_dir) / ('%s.json' % name), missing_ok=True)
        if files[names[0]] is None:
            missing.append(table)
        elif table in tables:
            raise BuildError('table %s is both a game table and a reused one' % table)
        else:
            tables[table] = files[names[0]]
    return tables, files, missing


def load_layers(ref_layer_dir):
    """[{source, day, kind, values}] of every community layer, sorted by file name."""
    out = []
    for p in sorted(Path(ref_layer_dir).glob('*.json')) if ref_layer_dir and Path(ref_layer_dir).is_dir() else []:
        doc = read_json(p) or {}
        m = doc.get('_meta') or {}
        if not (m.get('source') and m.get('day') and m.get('kind') and isinstance(doc.get('values'), dict)):
            raise BuildError('ref layer %s needs _meta.source, _meta.day, _meta.kind and a `values` map' % p.name)
        if m.get('by', 'name') != 'name':
            raise BuildError('ref layer %s: only a join by exact name is allowed' % p.name)
        out.append({'source': m['source'], 'day': m['day'], 'kind': m['kind'], 'values': doc['values'], 'file': p.name})
    return out


def table_build(doc):
    b = ((doc or {}).get('_meta') or {}).get('build')
    if isinstance(b, dict):
        return {k: str(b[k]) for k in ('version', 'change', 'branch') if b.get(k) not in (None, '')}
    return {'version': str(b)} if b else {}


# ------------------------------------------------------------------------------------------- nodes
def plain(v):
    """Text as plan 4.4 wants it, plain: in a string holding the game's markup (`<EM4>`, common.TAG_RE)
    every tag becomes a space and the spaces are folded, as common.clean_text cleans the K tables' text,
    but its line breaks are kept, as they are in every string without markup; every other value comes
    back as it is (keys are never touched). The reused tables and K1's catalog keep the markup (review
    T873, finding 13: 766 strings of the 4.10.3 blueprint table)."""
    if isinstance(v, str):
        if not common.TAG_RE.search(v):
            return v
        v = re.sub(r'[ \t]+', ' ', common.TAG_RE.sub(' ', v))
        return re.sub(r' ?\n ?', '\n', v).strip(' ')
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    return v


def plain_node(n):
    n.name = plain(n.name) or n.name
    n.data = plain(n.data)
    n.words = [w for w in (plain(w) for w in n.words) if w]


# the kinds of locations.json a site's own kind stands for
ORPHAN_PLACE = {'town': 'settlement', 'site': 'outpost'}


def orphan_data(ext, n, tables):
    """The data of a base record made from an extension entry alone (`orphans: node`; ruling T876, 1.2
    and 1.6): its name and vehicle kind, `no_base`, the entry under its table's name, and the name of
    the maker record its entry links (looked up in places_extra's records), when it links one."""
    data = {'name': n.name, 'kind': n.data.get('vehicle'), 'no_base': True, ext['table']: n.data}
    if n.kind == 'place':                        # a planet's site locations.json does not name yet
        data.update(kind=ORPHAN_PLACE.get(n.data.get('kind'), n.data.get('kind')), body=n.data.get('body'),
                    system=n.data.get('system'), codes=[n.data['code']] if n.data.get('code') else None)
    makers = ((tables.get('places_extra') or {}).get('records') or {})
    for rel, tries, _q, _w in n.links:
        if rel == 'maker' and tries[0][0] == 'id' and (makers.get(tries[0][2]) or {}).get('name'):
            data['maker'] = ids.norm_name(makers[tries[0][2]]['name'])
            break
    return {k: v for k, v in data.items() if v is not None}


def make_nodes(tables, files):
    """{addr: Node} of every record, extensions merged into their base records (M7)."""
    return make_nodes_ext(tables, files)[0]


def make_nodes_ext(tables, files):
    """({addr: Node} of every record, extensions merged into their base records (M7), {table: [the
    manifest's `extends` entries]}). BuildError on a kind no section knows or an address held twice."""
    nodes, owner, ext_nodes = {}, {}, []
    ctx = dict(files)
    ctx.update(tables)

    def add(table, n):
        if n.kind not in sections.KINDS or n.kind in sections.STORE_KINDS:
            raise BuildError('%s: record %s has the kind %r, which is no game kind of sections.KINDS'
                             % (table, n.raw, n.kind))
        if n.addr in nodes:
            raise BuildError('%s: record %s has the address %s, which %s already holds (record %s)'
                             % (table, n.raw, n.addr, owner[n.addr], nodes[n.addr].raw))
        nodes[n.addr], owner[n.addr] = n, table

    for table, doc in tables.items():
        exts = {e['kind']: e for e in sections.extensions_of(table)}
        for n in ids.adapter_of(table)(table, doc or {}, ctx):
            plain_node(n)
            if n.kind in exts:
                ext_nodes.append((exts[n.kind], n))
            else:
                add(table, n)
    stats = {}
    for e, n in ext_nodes:
        if e['base'] not in tables:
            raise BuildError('%s extends table %s, which is missing' % (e['table'], e['base']))
        st = stats.setdefault((e['table'], e['kind']), {'table': e['base'], 'kind': e['kind'], 'merged': 0,
                                                        'orphans': 0, 'bare': 0, 'done': set()})
        b = nodes.get(n.addr)
        if b is not None and b.table == e['base']:
            if n.addr in st['done']:
                raise BuildError('%s: two entries extend %s' % (e['table'], n.addr))
            st['done'].add(n.addr)
            b.data = dict(b.data, **{e['table']: n.data})
            b.links.extend(n.links)
            b.froms.extend(n.froms)
            b.words.extend(w for w in n.words if w not in b.words)
            st['merged'] += 1
        elif b is not None or e['orphans'] != 'node':
            raise BuildError('%s: record %s extends %s, which table %s does not hold'
                             % (e['table'], n.raw, n.addr, e['base']))
        else:
            o = ids.Node(e['kind'], n.raw, n.name, e['base'], orphan_data(e, n, tables), id_=n.id, words=n.words)
            o.links, o.froms = n.links, n.froms
            add(e['base'], o)
            st['orphans'] += 1
    for e in sections.EXTENDS:
        if e['table'] in tables and e['base'] in tables:
            st = stats.setdefault((e['table'], e['kind']), {'table': e['base'], 'kind': e['kind'], 'merged': 0,
                                                            'orphans': 0, 'bare': 0, 'done': set()})
            st['bare'] = sum(1 for a, n in nodes.items() if n.table == e['base'] and n.kind == e['kind']
                             and a not in st['done'] and not n.data.get('no_base'))
    boards.join(nodes, ctx, lambda table, n: (plain_node(n), add(table, n)))      # the guild halls (T1077)
    for n in nodes.values():                     # ruling T876, 1.4: the spec's mark wins
        if n.table == 'ships':
            spec = n.data.get('ship_specs')
            v = spec.get('variant') if isinstance(spec, dict) else n.data.get('variant')
            n.data = dict(n.data)
            n.data.pop('_variant', None)
            if v not in (None, ''):
                n.data['_variant'] = v
    extends = {}
    for (table, _k), st in sorted(stats.items()):
        extends.setdefault(table, []).append({k: st[k] for k in ('table', 'kind', 'merged', 'orphans', 'bare')})
    return nodes, extends


def _kinds(t):
    return list(t[1]) if t[0] == 'name' else [t[1]]


def resolve(nodes):
    """({addr: {'links': {rel: [(addr, q)]}, 'back': {back: [(addr, q)]}}}, {addr: {rel: [words]}},
    {triple: [links, unjoined]}). BuildError on an undeclared triple, a hard link to no record (R-C2),
    or a soft relation over its ceiling (M3)."""
    out = {a: {'links': {}, 'back': {}} for a in nodes}
    unlinked, stats, misses = {}, {t: [0, 0] for t in sections.RELATIONS}, {}
    by_name = {}
    for a, n in nodes.items():
        by_name.setdefault((n.kind, ids.norm_name(n.name).casefold()), []).append(a)

    def declared(n, rel, kind, src_kind=None, dst_kind=None):
        triple = (src_kind or n.kind, rel, dst_kind or kind)
        if triple not in sections.RELATIONS:
            raise BuildError('%s: record %s (%s): the relation %s -%s-> %s is not declared in sections.RELATIONS'
                             % (n.table, n.raw, n.addr, triple[0], rel, triple[2]))
        return triple

    def find(tries):
        for t in tries:
            if t[0] == 'id':
                a = '%s:%s' % (t[1], t[2])
                if a in nodes:
                    return a
            elif t[0] == 'name':
                for k in t[1]:
                    hits = by_name.get((k, ids.norm_name(t[2]).casefold()), [])
                    if len(hits) == 1:
                        return hits[0]
        return None

    def put(src, rel, dst, q):
        triple = (nodes[src].kind, rel, nodes[dst].kind)
        stats[triple][0] += 1
        fw = out[src]['links'].setdefault(rel, [])
        if all(t != dst for t, _q in fw):
            fw.append((dst, q))
            bk = out[dst]['back'].setdefault(sections.RELATIONS[triple]['back'], [])
            if all(t != src for t, _q in bk):
                bk.append((src, q))

    def miss(n, triple, words, rel_on_record, target):
        spec = sections.RELATIONS[triple]
        if spec['mode'] == 'hard':
            raise BuildError('%s: record %s (%s): the link %s goes to %s, which no table holds'
                             % (n.table, n.raw, n.addr, triple[1], target))
        stats[triple][0] += 1
        stats[triple][1] += 1
        unlinked.setdefault(n.addr, {}).setdefault(rel_on_record, set()).add(words)
        misses.setdefault((triple[0], triple[1]), []).append('%s -> %s' % (n.addr, words))

    for addr, n in nodes.items():
        for rel, tries, q, words in n.links:
            for t in tries:
                for k in _kinds(t):
                    declared(n, rel, k)
            target = find(tries)
            if target is not None:
                declared(n, rel, None, dst_kind=nodes[target].kind)
                put(addr, rel, target, q)
            else:
                first = tries[0]
                miss(n, (n.kind, rel, _kinds(first)[0]), words, rel,
                     '%s:%s' % (first[1], first[2]) if first[0] == 'id' else repr(words))
    for addr, n in nodes.items():
        for rel, src_kind, src_id, words in n.froms:
            triple = declared(n, rel, None, src_kind=src_kind, dst_kind=n.kind)
            src = '%s:%s' % (src_kind, src_id)
            if src in nodes:
                put(src, rel, addr, None)
            else:                                # the words stand on the stating record, under `back`
                miss(n, triple, words, sections.RELATIONS[triple]['back'], src)
    groups = {}
    for triple, (links, unj) in stats.items():
        g = groups.setdefault((triple[0], triple[1]), [0, 0, []])
        g[0], g[1] = g[0] + links, g[1] + unj
        g[2].append(triple[2])
    for (src, rel), (links, unj, dsts) in sorted(groups.items()):
        ceiling = sections.RELATIONS[(src, rel, dsts[0])]['ceiling']
        if ceiling is not None and links >= LINK_FLOOR and unj * 100 > ceiling * links:
            raise BuildError('relation %s -%s-> %s: %d of %d links join no record (%.1f %%, ceiling %g %%); first: %s'
                             % (src, rel, '|'.join(sorted(set(dsts))), unj, links, unj * 100.0 / links, ceiling,
                                '; '.join(misses[(src, rel)][:5])))
    return out, {a: {r: sorted(w) for r, w in sorted(m.items())} for a, m in unlinked.items()}, stats


def value_at(data, path):
    v = data
    for part in path.split('.'):
        if not isinstance(v, dict):
            return None
        v = v.get(part)
    if isinstance(v, list):
        v = ', '.join(str(x) for x in v if isinstance(x, (str, int, float)) and not isinstance(x, bool)) or None
    return v if isinstance(v, (str, int, float, bool)) else None


def chunk_of(addr, n):
    return int(hashlib.sha256(addr.encode('utf-8')).hexdigest()[:8], 16) % n


def chunk_name(table, i):
    return '%s.d%02d.js' % (table, i)


# ---------------------------------------------------------------------------------------- compile
def entry(t, q, name):
    return [t, name[t]] if q is None else [t, name[t], q]


def search_parts(search, cap=None):
    """{"search.NN.js": bytes} of the search arrays in parts, records in order, a part closed before the
    record that would take its written bytes past `cap` (SEARCH_PART). The bytes a record adds are
    counted exactly: the writer escapes character by character."""
    cap = SEARCH_PART if cap is None else cap
    keys = ('kind', 'id', 'name', 'words')

    def esc(v):
        return len(json.dumps(json.dumps(v, ensure_ascii=False), ensure_ascii=True)) - 2

    count, parts, start = len(search['kind']), {}, 0
    while True:
        name = 'search.%02d' % len(parts)
        size, end = len(script(name, {k: [] for k in keys})), start
        while end < count:
            add = sum(esc(search[k][end]) for k in keys) + (len(keys) if end > start else 0)
            if end > start and size + add > cap:
                break
            size, end = size + add, end + 1
        blob = script(name, {k: search[k][start:end] for k in keys})
        if len(blob) != size:
            raise BuildError('%s: %d bytes written where %d were counted' % (name, len(blob), size))
        parts[name + '.js'] = blob
        start = end
        if start >= count:
            return parts


def compile_game(tables, files, missing, layers, channel):
    """(files {name: bytes}, manifest dict without `files`, search arrays, {"kind:id": name},
    {triple: [links, unjoined]}). Pure: reads nothing, writes nothing."""
    nodes, extends = make_nodes_ext(tables, files)
    rel, unlinked, relstats = resolve(nodes)
    name = {a: n.name for a, n in nodes.items()}
    refs = {}
    by_kind_name = {}
    for a, n in nodes.items():
        by_kind_name.setdefault((n.kind, n.name), []).append(a)
    for layer in layers:
        for nm, value in sorted(layer['values'].items()):
            for a in by_kind_name.get((layer['kind'], nm), []):
                refs.setdefault(a, []).append({'source': layer['source'], 'day': layer['day'], 'value': value})
    faults = display.census(tables, nodes)          # R-C8 (C3): every key shown, consumed or hidden
    if faults:
        raise BuildError('display: %d key(s) not declared (R-C8); first: %s' % (len(faults), '; '.join(faults[:5])))
    cats, words = display.categories(tables, nodes)
    owner = {}
    for a in nodes:
        for r in sections.OWNER_RELS:
            if rel[a]['links'].get(r):
                owner[a] = name[sorted(t for t, _q in rel[a]['links'][r])[0]]
                break
    out, man_tables = {}, {}
    for table in tables:
        decl = sections.TABLES[table]
        mine = [a for a, n in nodes.items() if n.table == table]
        ent_of, base_of = display.entries_index(tables[table])
        dctx = display.Ctx(name, {r: e for r, e in ent_of.items()}, words, records=display.records_of(tables[table]))
        details = {}
        for a in mine:
            n = nodes[a]
            d = {'kind': n.kind, 'id': n.id, 'name': n.name, 'table': table, 'section': sections.section_of(n.kind),
                 'data': n.data,
                 'links': {r: [entry(t, q, name) for t, q in sorted(ts, key=lambda x: x[0])]
                           for r, ts in sorted(rel[a]['links'].items())},
                 'back': {r: [entry(t, q, name) for t, q in sorted(ts, key=lambda x: x[0])]
                          for r, ts in sorted(rel[a]['back'].items())}}
            if a in unlinked:
                d['unlinked'] = unlinked[a]
            if a in refs:
                d['ref'] = refs[a]
            d['page'] = display.page(table, n, dctx)
            details[a] = d
        k = 1
        while True:
            parts = [dict() for _ in range(k)]
            for a in sorted(details):
                parts[chunk_of(a, k)][a] = details[a]
            blobs = [script(chunk_name(table, i)[:-3], {'table': table, 'chunk': i, 'records': p})
                     for i, p in enumerate(parts)]
            over = [i for i, b in enumerate(blobs) if len(b) > CHUNK_LIMIT]
            if not over:
                break
            alone = [i for i in over if len(parts[i]) == 1]
            if alone or k >= MAX_CHUNKS:
                # name the record: alone in its chunk, or the biggest of the first chunk over (finding 13)
                i = alone[0] if alone else over[0]
                size = {a: len(script(chunk_name(table, i)[:-3], {'table': table, 'chunk': i, 'records': {a: parts[i][a]}}))
                        for a in parts[i]}
                a = max(sorted(size), key=size.get)
                raise BuildError('%s: record %s is %d bytes in a chunk of its own, over %d (R-C5)'
                                 % (table, a, size[a], CHUNK_LIMIT) if size[a] > CHUNK_LIMIT else
                                 '%s: a chunk is over %d bytes with %d chunks; its biggest record is %s (%d bytes)'
                                 % (table, CHUNK_LIMIT, k, a, size[a]))
            k *= 2
        chunk_files = []
        for i, b in enumerate(blobs):
            out[chunk_name(table, i)] = b
            chunk_files.append(chunk_name(table, i))
        cols = [c[0] for c in decl['columns']]
        with_base = display.has_entries(tables[table])
        columns = decl['columns'] + [['_cat', 'Category']] + ([['_base', 'Base record']] if with_base else [])
        rows = []
        for a in mine:
            n = nodes[a]
            data = dict(n.data, name=n.name, _owner=owner.get(a))
            extra = [display.cat_id(table, n)] + ([base_of.get(n.id, True)] if with_base else [])
            rows.append([n.kind, n.id, n.name, chunk_of(a, k)] + [value_at(data, c) for c in cols] + extra)
        rows_name = '%s.rows.js' % table
        rows_doc = {'table': table, 'columns': columns, 'rows': rows}
        entries = (tables[table] or {}).get('entries')
        if isinstance(entries, dict):                # a level above the records (K6's fold of finishes)
            kind_of = {n.id: n.kind for a, n in nodes.items() if n.table == table}
            rows_doc['entries'] = [[eid, plain((e or {}).get('name')) or eid,
                                    ['%s:%s' % (kind_of[r], r) for p in (e or {}).get('pieces') or []
                                     for r in p.get('records') or [] if r in kind_of]]
                                   for eid, e in sorted(entries.items())]
        out[rows_name] = script('%s.rows' % table, rows_doc)
        exts = sorted({e['table'] for e in sections.EXTENDS if e['base'] == table and e['table'] in tables})
        man_tables[table] = {
            'label': decl.get('label'), 'kinds': decl['kinds'], 'count': len(mine), 'rows': rows_name, 'chunks': k, 'files': [rows_name] + chunk_files,
            'columns': columns, 'facets': decl['facets'], 'sort': decl['sort'], 'layout': decl['layout'],
            'build': table_build(tables[table]), 'generated': ((tables[table] or {}).get('_meta') or {}).get('generated'),
            'extended_by': exts}
        if table in extends:
            man_tables[table]['extends'] = extends[table]
    for t in missing:
        man_tables[t] = {'missing': True, 'kinds': sections.TABLES[t]['kinds']}
    search = {'kind': [], 'id': [], 'name': [], 'words': []}
    for a, n in nodes.items():
        search['kind'].append(n.kind)
        search['id'].append(n.id)
        search['name'].append(n.name)
        words = [w for w in n.words if w != n.name] + ([owner[a]] if a in owner and owner[a] not in n.words else [])
        search['words'].append(' '.join(words))
    builds = [m['build'] for m in man_tables.values() if m.get('build')]
    common_build = max(builds, key=builds.count) if builds else {}
    gens = [m['generated'] for m in man_tables.values() if m.get('generated')]
    manifest = {'schema': SCHEMA, 'channel': channel, 'build': common_build, 'generated': max(gens) if gens else None,
                'sections': [{'route': r, 'label': l, 'group': g} for r, l, g in sections.SECTIONS],
                'kinds': sections.KINDS, 'tables': man_tables,
                'relations': {sections.rel_key(t): dict(spec, links=relstats[t][0], unjoined=relstats[t][1])
                              for t, spec in sorted(sections.RELATIONS.items())},
                'layers': [{'file': l['file'], 'source': l['source'], 'day': l['day'], 'kind': l['kind']} for l in layers],
                'display': display.manifest_part(tables, nodes, display.facet_labels(tables, nodes, name))}
    return out, manifest, search, ids.index(nodes.values()), relstats


# ------------------------------------------------------------------------------------------ the store
def store_module():
    """scguide.user (stage J1) when it exists; its own import errors are not hidden."""
    if importlib.util.find_spec('scguide.user') is None:
        return None
    return importlib.import_module('scguide.user')


def changes_module():
    """scguide.changes_app (stage C3 part B) when it exists, looked up as the store is: its
    `files(data_dir, channel, index) -> ({file name: bytes}, manifest entry or None)` writes the Changes
    files (DATA.md section 7). Absent, the manifest's `changes` is null."""
    if importlib.util.find_spec('scguide.changes_app') is None:
        return None
    return importlib.import_module('scguide.changes_app')


class Run:
    """One build or check: paths, and everything made in memory."""

    def __init__(self, args, store=None):
        self.data = Path(args.data)
        self.channel = args.channel
        self.app = self.data / 'app' / self.channel
        # R-T1: a ptu build writes only under app/ptu/, its status file included; live keeps app/build-status.js.
        self.status = self.data / 'app' / 'build-status.js' if self.channel == 'live' else self.app / 'build-status.js'
        self.game = self.data / 'game' / self.channel
        self.ref = Path(args.ref) if args.ref else REF_DIR
        self.layers = self.data / 'ref'
        # X1-R3 (the cutover, 2026-12-15): dashboard/data/plan.json by default, but only from the default data
        # folder; a build or check given another --data touches no plan.json unless --plan-out names one, so a
        # test, a scratch build or a worktree build never overwrites the real plan. --no-plan wins over both.
        if args.no_plan:
            self.plan_out = None
        elif args.plan_out:
            self.plan_out = Path(args.plan_out)
        else:
            self.plan_out = PLAN_OUT if self.data.resolve() == common.DATA.resolve() else None
        self.store = store

    def make(self, out):
        """(files, manifest, ids index, store (faults, comp, files) or None). BuildError on a fault."""
        tables, files, missing = load_tables(self.game, self.ref)
        if not tables:
            raise BuildError('no tables: neither %s nor %s holds one (run `guide.py kb build`)' % (self.game, self.ref))
        app, manifest, search, index, relstats = compile_game(tables, files, missing, load_layers(self.layers),
                                                              self.channel)
        for t, (links, unj) in sorted(relstats.items()):
            if unj:
                out('UNJOINED  %s: %d of %d link(s) join no record (kept as words; ceiling %s)'
                    % (sections.rel_key(t), unj, links, '%g %%' % sections.RELATIONS[t]['ceiling']
                       if sections.RELATIONS[t]['ceiling'] is not None else 'none'))
        st = None
        if self.store is not None and (self.data / 'user').is_dir():
            paths = self.store.Paths(self.data, self.plan_out, self.channel)
            faults, comp, sfiles, _plan = self.store.prepare(paths, index)
            st = (faults, comp, sfiles or {}, paths)
            if not faults:
                for row in self.store.search_rows(comp):
                    for key, v in zip(('kind', 'id', 'name', 'words'), row):
                        search[key].append(v)
                manifest['user'] = {'updated': (getattr(comp, 'state', None) or {}).get('updated'),
                                    'files': sorted(sfiles)}
        pending = sorted(t for t in display.PENDING if t in manifest['tables'] and not manifest['tables'][t].get('missing'))
        if pending:
            out('DISPLAY   %d table(s) with no declared page yet (scguide/display.py PENDING): %s'
                % (len(pending), ', '.join(pending)))
        manifest['changes'] = None
        cm = changes_module()
        if cm is not None:
            cfiles, centry = cm.files(self.data, self.channel, index)
            for k in sorted(cfiles or {}):
                if not OWN_FILE.match(k) and not re.fullmatch(r'changes\.d[0-9]{2,4}\.js', k):
                    raise BuildError('changes_app: %s is no name the app loads' % k)
            app.update(cfiles or {})
            manifest['changes'] = centry
        parts = search_parts(search)
        app.update(parts)
        manifest['search'] = {'files': sorted(parts), 'count': len(search['kind'])}
        named = dict(app)
        if st and not st[0]:
            named.update(st[2])
        manifest['files'] = {k: sha(v) for k, v in sorted(named.items())}
        app['manifest.js'] = script('manifest', manifest)
        for k, v in list(app.items()) + list(named.items()):
            if len(v) > MAX_FILE:
                raise BuildError('%s is %d bytes, over %d (R-C5)' % (k, len(v), MAX_FILE))
        return app, manifest, index, st


def write_file(path, data):
    path = Path(path)
    if path.exists() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    # bytes as they are, through a temporary file beside the target and a rename retried ~2 s while a
    # reader holds the old file (common.write_atomic's way; it takes text, and a file put back may be any bytes)
    tmp = path.with_name('.%s.%d.tmp' % (path.name, os.getpid()))
    try:
        tmp.write_bytes(data)
        for attempt in range(21):
            try:
                os.replace(str(tmp), str(path))
                break
            except PermissionError:
                if attempt == 20:
                    raise
                time.sleep(0.1)
    finally:
        if tmp.exists():
            tmp.unlink()
    return True


class StoreFailed(Exception):
    """The store's build returned an exit code other than 0, after the game files were written."""

    def __init__(self, rc, fault):
        super().__init__('the store\'s build failed (exit %d)%s' % (rc, ': %s' % fault if fault else ''))


def store_fault(path):
    """The fault text the store's build put in its status file, or None."""
    if not path:
        return None
    try:
        m = re.match(r'SCG\.put\("build-status", JSON\.parse\((".*")\)\);\n\Z', Path(path).read_text(encoding='ascii'), re.S)
        doc = json.loads(json.loads(m.group(1))) if m else {}
    except (OSError, ValueError):
        return None
    return None if doc.get('ok', True) else doc.get('fault')


def snapshot(run, st):
    """{path: bytes, or None when absent} of every file a build may change: each file of the app folder,
    the status file, and the store's status and plan."""
    paths = {run.status}
    if run.app.is_dir():
        paths.update(p for p in run.app.iterdir() if p.is_file())
    for attr in ('status', 'plan_out') if st else ():          # J1's Paths; another store may lack them
        if getattr(st[3], attr, None):
            paths.add(Path(getattr(st[3], attr)))
    return {p: (p.read_bytes() if p.is_file() else None) for p in paths}


def restore(before, app_dir):
    """Put every file of `before` back as it was, and remove the app folder's files it did not hold.
    Returns ["path: why"] of those that could not be."""
    undo = []
    now = {p for p in Path(app_dir).iterdir() if p.is_file()} if Path(app_dir).is_dir() else set()
    for p in sorted(now - set(before)):
        try:
            p.unlink()
        except OSError as e:
            undo.append('%s: %s: %s' % (p, type(e).__name__, e))
    for p, data in sorted(before.items()):
        try:
            if data is None:
                if p.exists():
                    p.unlink()
            else:
                write_file(p, data)
        except OSError as e:
            undo.append('%s: %s: %s' % (p, type(e).__name__, e))
    return undo


def stale_files(app_dir, named):
    return sorted(p for p in Path(app_dir).iterdir() if OWN_FILE.match(p.name) and p.name not in named) \
        if Path(app_dir).is_dir() else []


def cmd_build(args, store=None, out=print):
    run = Run(args, store)
    if not has_game_tables(run.game):               # before the lock: nothing at all is written
        out('build: there are no game tables yet, so nothing was written. %s' % first_step(run.channel))
        return 2
    lock = common.Lock(run.data, wait=args.lock_wait)
    try:
        with lock:
            t0 = time.monotonic()
            try:
                app, manifest, index, st = run.make(out)
            except (BuildError, ids.IdError) as e:
                for line in ['build: FAILED, nothing written: %s' % e] + missing_line(run):
                    out(line)
                write_file(run.status, status_bytes(e, 1))
                return 2
            if st and st[0]:
                for f in st[0]:
                    out('STORE  %s' % f)
                write_file(run.status, status_bytes(st[0][0], len(st[0])))
                out('build: the store has %d fault(s); nothing written but %s' % (len(st[0]), run.status.name))
                return 1
            # all or none (review T873, finding 9): every file the build or the store may change is read
            # first, and any fault after the first write puts them all back, as user.build does its own
            before = snapshot(run, st)
            written, gone = 0, []
            try:
                for name in sorted(app):
                    if name != 'manifest.js':
                        written += write_file(run.app / name, app[name])
                if st:
                    rc = run.store.build(st[3], index, out=out)
                    if rc:
                        raise StoreFailed(rc, store_fault(getattr(st[3], 'status', None)))
                written += write_file(run.app / 'manifest.js', app['manifest.js'])
                for p in stale_files(run.app, app):
                    p.unlink()
                    gone.append(p.name)
                write_file(run.status, status_bytes())
            except (OSError, StoreFailed) as e:
                fault = e if isinstance(e, StoreFailed) else 'could not write %s (%s: %s)' % (
                    getattr(e, 'filename', None) or 'a file', type(e).__name__, e.strerror or e)
                undo = restore(before, run.app)
                for u in undo:
                    out('WRITE  could not put back %s' % u)
                try:
                    write_file(run.status, status_bytes(fault, 1))
                except OSError as e2:
                    out('WRITE  could not write %s either (%s: %s)' % (run.status, type(e2).__name__, e2))
                out('build: FAILED, %s: %s' % ('every file put back as it was' if not undo else
                                               '%d file(s) could not be put back' % len(undo), fault))
                return 1
            for name in gone:
                out('gone   %s' % name)
            out('build: %d table(s), %d file(s) written of %d, %.1f s'
                % (len(manifest['tables']), written, len(app), time.monotonic() - t0))
    except common.LockBusy as e:
        out('build: %s; waited %g s' % (e, args.lock_wait))
        return 4
    return cmd_check(args, store=store, out=out)


def cmd_check(args, store=None, out=print):
    run = Run(args, store)
    if not has_game_tables(run.game):
        out('check: there are no game tables yet. %s' % first_step(run.channel))
        return 1
    probs = []
    try:
        app, manifest, index, st = run.make(out)
    except (BuildError, ids.IdError) as e:
        for line in ['check: FAILED: %s' % e] + missing_line(run):
            out(line)
        return 1
    if st and st[0]:
        probs += ['STORE  %s' % f for f in st[0]]
    for name, data in sorted(app.items()):
        p = run.app / name
        if not p.exists():
            probs.append('APP    %s does not exist (run build)' % name)
        elif p.read_bytes() != data:
            probs.append('APP    %s is out of date (run build)' % name)
    for name, h in manifest['files'].items():
        p = run.app / name
        if name not in app and (not p.exists() or sha(p.read_bytes()) != h):
            probs.append('APP    %s differs from the manifest\'s hash (run build)' % name)
    for p in stale_files(run.app, app):
        probs.append('APP    %s is named by no manifest (run build)' % p.name)
    if run.app.is_dir() and not (st and st[0]):
        # any other script in the app folder: the page loads only the manifest's files, so it is no part
        # of the app data (review T873, finding 13); skipped while the store has faults, as the manifest
        # then leaves out the store's own files
        for p in sorted(run.app.iterdir()):
            if (p.is_file() and p.suffix.lower() == '.js' and p.name not in manifest['files']
                    and p.name not in app and p != run.status and not OWN_FILE.match(p.name)):
                probs.append('APP    %s is a script no manifest names; no build wrote it (remove it)' % p.name)
    if run.app.is_dir():
        for p in sorted(run.app.iterdir()):
            if p.is_file() and p.stat().st_size > MAX_FILE:
                probs.append('SIZE   %s is %d bytes, over %d (R-C5)' % (p.name, p.stat().st_size, MAX_FILE))
    versions = {}
    for t, m in manifest['tables'].items():
        if m.get('build', {}).get('version'):
            versions.setdefault(m['build']['version'], []).append(t)
    if len(versions) > 1:
        probs.append('BUILD  the tables are of %d builds: %s' % (len(versions), '; '.join(
            '%s: %s' % (v, ', '.join(ts)) for v, ts in sorted(versions.items()))))
    if st and not st[0]:
        lines = []
        if run.store.check(st[3], index, out=lines.append):
            probs += lines or ['STORE  the store\'s check failed']
    for line in probs:
        out(line)
    out('check: %s' % ('%d problem(s)' % len(probs) if probs else 'app data current, %d file(s)' % len(manifest['files'])))
    return 1 if probs else 0


# ------------------------------------------------------------------------------------- command line
def add_parsers(sub, common_opts):
    """`build` and `check` for guide.py's parser; `common_opts(p)` adds guide.py's --channel and --data
    (and an option the compile does not read)."""
    for cmd, helptext in (('build', 'compile the app data, then check it'), ('check', 'change nothing; say what is stale')):
        p = sub.add_parser(cmd, help=helptext)
        common_opts(p)
        p.add_argument('--ref', help='the reused tables\' folder (default dashboard/reference)')
        p.add_argument('--plan-out', help='where the dashboard\'s plan.json goes (default: %s from the default data '
                                          'folder, none from another --data)' % PLAN_OUT.relative_to(common.ROOT).as_posix())
        p.add_argument('--no-plan', action='store_true', help='write no plan.json')
        p.add_argument('--lock-wait', type=float, default=common.LOCK_WAIT, help=argparse.SUPPRESS)


def run(args, store=None, out=print):
    if store is None:
        store = store_module()
    return (cmd_build if args.cmd == 'build' else cmd_check)(args, store=store, out=out)


def parse_args(argv):
    ap = argparse.ArgumentParser(description='SC Guide: build and check the app data')
    sub = ap.add_subparsers(dest='cmd', required=True)

    def opts(p):
        p.add_argument('--channel', choices=common.CHANNELS, default='live')
        p.add_argument('--data', default=str(common.DATA))
    add_parsers(sub, opts)
    return ap.parse_args(argv)


def main(argv=None, store=None, out=print):
    """The tests' way in, and `python -m scguide.compile` until guide.py dispatches here."""
    return run(parse_args(argv), store=store, out=out)


if __name__ == '__main__':
    sys.exit(main())
