"""scguide.ids - every game record as one node with one address, and the ids index (plan T854, 4.2).

Every record the app shows is a Node: its kind, its id (the id rule of plan 4.3: lower case, every
character outside a-z0-9_ turned into _), its name, the table it came from, its data, and its links,
each `(relation, kind, id, soft)`. The address `kind:id` must be unique over every table (R-K4): the
compile fails the second table that repeats one, naming both.

One adapter per table maps the table's own keys to the id rule (plan section 11, C1: a reused table is
never read by its own keys anywhere else):
  - a new table (stages K3 to K10): `records`, already keyed by id, each with `kind`, `name` and an
    optional `links` map {relation: ["kind:id", ...]} (every target must exist: R-C2); and the side
    maps sections.SIDE_KINDS names (K8's `loose_ranks`, kind `rank`), keyed by id, each with a name;
  - `blueprints` (K1, the catalog): `blueprints` keyed by record name (BP_CRAFT_...), `pools` by pool
    record name; a blueprint links its pools, its slots' resources and ores; a pool its contracts;
  - the dashboard's tables, each keyed as its `_meta.lookup` says: `ores` by English name, `resources`
    by resource GUID (the id is the ResourceType record's name), `ships` by class key, `contracts` by
    internal contract name (with its mission set from `briefs`), `locations` by log code (one node per
    `place` id, which several codes share), `shops` by shop name, `law` by crime name and jurisdiction,
    `refineries` by station place id and method record.
A link an adapter makes by joining on a name (an option's resource name, a place's body) is soft: a
target missing is counted and printed by the compile, never a failure, because the two tables were
not made to agree on names. A link a table declares (`links`, a pool's blueprint, a blueprint's pool)
is hard: a target missing fails the build and names the record (R-C2).

The ids index (`index()`) is {"kind:id": name} over every game node: the store's links are checked
against it, and its names fill the store's link tokens (scguide/user.py takes any Mapping).
"""
import re

ID_BAD = re.compile(r'[^a-z0-9_]')
ADDR = re.compile(r'([a-z_]+):([a-z0-9_]+)\Z')


def ident(raw):
    """The id rule (plan 4.3) applied to a key as a table has it."""
    return ID_BAD.sub('_', str(raw).lower())


class IdError(Exception):
    """Two records with one address, or a link that is no address."""


class Node:
    __slots__ = ('kind', 'id', 'name', 'table', 'raw', 'data', 'links', 'words')

    def __init__(self, kind, raw, name, table, data, id_=None, words=()):
        self.kind, self.raw, self.table = kind, raw, table
        self.id = id_ if id_ is not None else ident(raw)
        self.name = name if isinstance(name, str) and name.strip() else str(raw)
        self.data = data
        self.links = []
        self.words = [w for w in words if isinstance(w, str) and w]

    @property
    def addr(self):
        return '%s:%s' % (self.kind, self.id)

    def link(self, rel, kind, raw, soft=False, is_id=False):
        if raw in (None, ''):
            return
        self.links.append((rel, kind, raw if is_id else ident(raw), soft))


def split_addr(addr):
    """(kind, id) of "kind:id", or IdError."""
    m = ADDR.match(addr) if isinstance(addr, str) else None
    if not m:
        raise IdError('%r is no kind:id address' % (addr,))
    return m.group(1), m.group(2)


# ------------------------------------------------------------------------------------------ adapters
ID_RULE = re.compile(r'[a-z0-9_]+\Z')


def rule_id(table, part, key):
    """A new table's key as its id, or IdError: the K stages key their records by id already, so a key
    outside the id rule (plan 4.3) would make an address no link can reach (review T873, finding 11)."""
    if not isinstance(key, str) or not ID_RULE.match(key):
        raise IdError('%s: %s %r is no id of the id rule (lower case a-z, 0-9 and _; plan 4.3); as an id it '
                      'would be %r' % (table, part, key, ident(key)))
    return key


def new_table(table, doc, _tables):
    from . import sections                       # the side maps a table's declaration names
    for part, kind in sorted(sections.SIDE_KINDS.get(table, {}).items()):
        for key, r in sorted((doc.get(part) or {}).items()):
            yield Node(kind, key, (r or {}).get('name'), table, dict(r or {}, kind=kind),
                       id_=rule_id(table, '%s key' % part, key))
    for key, r in (doc.get('records') or {}).items():
        rule_id(table, 'record', key)
        data = {k: v for k, v in r.items() if k != 'links'}
        n = Node(r.get('kind'), key, r.get('name'), table, data, id_=key,
                 words=[r.get('class'), r.get('maker')])
        for rel, targets in sorted((r.get('links') or {}).items()):
            for t in targets or []:
                try:
                    kind, id_ = split_addr(t)
                except IdError as e:
                    raise IdError('%s: record %s: links.%s: %s' % (table, key, rel, e))
                n.link(rel, kind, id_, is_id=True)
        yield n


def blueprints(table, doc, tables):
    res_by_name = {}
    for raw, v in ((tables.get('resources') or {}).get('resources') or {}).items():
        if isinstance(v, dict) and v.get('name'):
            res_by_name.setdefault(v['name'].lower(), v.get('record') or raw)
    for raw, b in (doc.get('blueprints') or {}).items():
        item = b.get('item') or {}
        maker = (item.get('manufacturer') or {}).get('name')
        n = Node('bp', raw, item.get('name'), table, b, words=[item.get('type'), maker, b.get('category')])
        for p in b.get('pools') or []:
            n.link('pool', 'pool', p.get('pool'))
        for tier in b.get('tiers') or []:
            for slot in tier.get('slots') or []:
                for o in slot.get('options') or []:
                    if o.get('ore'):
                        n.link('ore', 'ore', o['ore'], soft=True)
                    elif o.get('resource'):
                        n.link('resource', 'resource', res_by_name.get(o['resource'].lower(), o['resource']), soft=True)
        yield n
    for raw, p in (doc.get('pools') or {}).items():
        givers = sorted({a.get('giver') for a in p.get('awards') or [] if a.get('giver')})
        n = Node('pool', raw, raw, table, p, words=givers)
        for b in p.get('blueprints') or []:
            n.link('blueprint', 'bp', b.get('blueprint'))
        for a in p.get('awards') or []:
            if a.get('kind') == 'contract':
                n.link('contract', 'contract', a.get('contract'), soft=True)
        yield n


def ores(table, doc, _tables):
    for raw, v in (doc.get('ores') or {}).items():
        n = Node('ore', raw, raw, table, v, words=[v.get('refined')])
        n.link('resource', 'resource', v.get('resource'), soft=True)
        yield n


def resources(table, doc, _tables):
    for raw, v in (doc.get('resources') or {}).items():
        yield Node('resource', v.get('record') or raw, v.get('name'), table, dict(v, guid=raw))


def ships(table, doc, _tables):
    for raw, v in (doc.get('ships') or {}).items():
        yield Node('ship', raw, v.get('name'), table, v, words=[raw, v.get('maker')])


def contracts(table, doc, tables):
    briefs = tables.get('briefs') or {}
    fam_of = {k: (v or {}).get('family') for k, v in (briefs.get('contracts') or {}).items()}
    for raw, v in (doc.get('contracts') or {}).items():
        n = Node('contract', raw, v.get('title'), table, v, words=[v.get('giver'), raw])
        n.link('set', 'set', fam_of.get(raw), soft=True)
        yield n
    for raw, v in (briefs.get('families') or {}).items():
        words = [w for w in raw.split('/') if w and w != '-']
        yield Node('set', raw, ' / '.join(words) or raw, table, v, words=[v.get('giver'), v.get('kind')])


def locations(table, doc, _tables):
    by_place = {}
    for code, v in sorted((doc.get('locations') or {}).items()):
        if isinstance(v, dict) and v.get('place'):
            by_place.setdefault(v['place'], []).append((code, v))
    named = {}
    for place, codes in by_place.items():
        first = next((v for c, v in codes if c == v.get('name')), codes[0][1])
        named.setdefault((first.get('name') or '').lower(), place)
    for place, codes in sorted(by_place.items()):
        first = next((v for c, v in codes if c == v.get('name')), codes[0][1])
        data = {k: first.get(k) for k in ('kind', 'body', 'system', 'src') if first.get(k) is not None}
        data['codes'] = [c for c, _v in codes]
        n = Node('place', place, first.get('name'), table, data, words=[first.get('short'), first.get('body')])
        for rel, field in (('parent', 'body'), ('system', 'system')):
            target = named.get((first.get(field) or '').lower())
            if first.get(field) and target != place:
                n.link('parent' if rel == 'parent' else 'system', 'place', target or first.get(field), soft=True)
        yield n


def shops(table, doc, _tables):
    for raw, v in (doc.get('shops') or {}).items():
        n = Node('shop', raw, v.get('name'), table, v, words=[v.get('kind')])
        n.link('place', 'place', v.get('place'), soft=True)
        yield n


def law(table, doc, _tables):
    for raw, v in (doc.get('infractions') or {}).items():
        yield Node('crime', raw, v.get('name'), table, v)
    for raw, v in (doc.get('jurisdictions') or {}).items():
        n = Node('jurisdiction', raw, v.get('name'), table, v)
        n.link('parent', 'jurisdiction', v.get('parent'), soft=True)
        yield n


def refineries(table, doc, _tables):
    for raw, v in (doc.get('stations') or {}).items():
        n = Node('refinery', raw, v.get('name'), table, v, words=[v.get('system')])
        n.link('place', 'place', v.get('place'), soft=True)
        yield n
    for raw, v in (doc.get('methods') or {}).items():
        yield Node('method', raw, v.get('name'), table, v, words=[v.get('detail')])


# {table: (adapter, the files it reads: the first is its own)}; a table not here is a new table
REUSED = {
    'ores': (ores, ['ores']), 'resources': (resources, ['resources']), 'ships': (ships, ['ships']),
    'contracts': (contracts, ['contracts', 'briefs']), 'locations': (locations, ['locations']),
    'shops': (shops, ['shops']), 'law': (law, ['law']), 'refineries': (refineries, ['refineries']),
}
GAME_ADAPTERS = {'blueprints': blueprints}


def adapter_of(table):
    if table in REUSED:
        return REUSED[table][0]
    return GAME_ADAPTERS.get(table, new_table)


def index(nodes):
    """The ids index: {"kind:id": name} of every game node (a plain dict, so any Mapping use works)."""
    return {n.addr: n.name for n in nodes}
