"""scguide.ids - every game record as one node with one address, and the ids index (plan T854, 4.2).

Every record the app shows is a Node: its kind, its id (the id rule of plan 4.3: lower case, every
character outside a-z0-9_ turned into _), its name, the table it came from, its data, and its links.
The address `kind:id` must be unique over every table (R-K4): the compile fails the second table that
repeats one, naming both.

A link is (relation, tries, qualifier, words) (ruling T876, M1 to M6). `tries` are the targets in order,
each ('id', kind, id), ('name', [kinds], name) or ('none', kind, words) (an adapter's join that
found nothing, counted under that kind); the compile takes the first that reaches a record (a
name reaches one only when exactly one record of that kind bears it, whitespace collapsed and case
folded: M5). Which relations exist, and what a link that reaches nothing does (fail, or stay on the
record as its `words`), is sections.RELATIONS' alone, never the adapter's. `Node.link_from(rel, kind,
raw)` states a link from the other end: "the record kind:raw links to me by rel" (M2).

One adapter per table maps the table's own keys to the id rule (plan section 11, C1: a reused table is
never read by its own keys anywhere else):
  - a new table (stages K3 to K10): `records`, already keyed by id, each with `kind`, `name` and an
    optional `links` map {relation: ["kind:id", ...]}; and the side maps sections.SIDE_KINDS names
    (K8's `loose_ranks`, kind `rank`), keyed by id, each with a name. `reputation` adds each rank's
    `rewards` (q: the rank's name), `mission_extras` its plain address fields (a giver's `org`, an older
    contract's `giver_link` or else its `giver` text, `requires.missions`, `rep[].org` and
    `rep[].ladder`), `places_extra` its `places` (the extension of `locations`: a place's
    `jurisdiction`, and its star-map parent when the star map gives exactly one);
  - `blueprints` (K1, the catalog): `blueprints` keyed by record name (BP_CRAFT_...), `pools` by pool
    record name; a blueprint links its pools (a pool's `blueprints` state the same from the pool's end),
    its slots' ores and resources and the item it makes; a pool's contract awards state the contract's
    pool link from the pool's end, and the pool links each award's giver;
  - the dashboard's tables, each keyed as its `_meta.lookup` says: `ores` by English name, `resources`
    by resource GUID (the id is the ResourceType record's name), `ships` by class key, `contracts` by
    internal contract name (with its mission set, ladder, system and pools from `briefs`), `locations`
    by log code (one node per `place` id, which several codes share), `shops` by shop name, `law` by
    crime name and jurisdiction (a jurisdiction's id is its record's), `refineries` by station place id
    and method record.

The ids index (`index()`) is {"kind:id": name} over every game node: the store's links are checked
against it, and its names fill the store's link tokens (scguide/user.py takes any Mapping).
"""
import re

ID_BAD = re.compile(r'[^a-z0-9_]')
ADDR = re.compile(r'([a-z_]+):([a-z0-9_]+)\Z')
DISABLED = ' (DISABLED)'


def ident(raw):
    """The id rule (plan 4.3) applied to a key as a table has it."""
    return ID_BAD.sub('_', str(raw).lower())


def norm_name(s):
    """A name as a join compares it (M5) and a node shows it: whitespace collapsed (a line break, a
    no-break space, two spaces: 8 names of ships.json [seen, T876])."""
    return ' '.join(str(s).split())


class IdError(Exception):
    """Two records with one address, or a link that is no address."""


class Node:
    __slots__ = ('kind', 'id', 'name', 'table', 'raw', 'data', 'links', 'froms', 'words')

    def __init__(self, kind, raw, name, table, data, id_=None, words=()):
        self.kind, self.raw, self.table = kind, raw, table
        self.id = id_ if id_ is not None else ident(raw)
        self.name = norm_name(name) if isinstance(name, str) and name.strip() else str(raw)
        self.data = data
        self.links = []          # (rel, tries, q, words)
        self.froms = []          # (rel, source kind, source id, words): link_from
        self.words = [w for w in words if isinstance(w, str) and w]

    @property
    def addr(self):
        return '%s:%s' % (self.kind, self.id)

    def link_try(self, rel, tries, words, q=None):
        """The general form: the first of `tries` that reaches a record is the target."""
        tries = [t for t in tries if t[2] not in (None, '')]
        if tries:
            self.links.append((rel, tries, q, str(words)))

    def link(self, rel, kind, raw, q=None, is_id=False, words=None):
        """A link to kind:ident(raw) (kind:raw with is_id)."""
        if raw in (None, ''):
            return
        self.link_try(rel, [('id', kind, raw if is_id else ident(raw))], raw if words is None else words, q)

    def link_addr(self, rel, addr, q=None, where=None):
        """A link to an address as a table writes it ("kind:id"); IdError when it is none."""
        if addr in (None, ''):
            return
        try:
            kind, id_ = split_addr(addr)
        except IdError as e:
            raise IdError('%s: %s' % (where, e) if where else str(e))
        self.link_try(rel, [('id', kind, id_)], addr, q)

    def link_name(self, rel, kinds, name, q=None):
        """A join on a name (M5): the first kind holding exactly one record of that name."""
        if isinstance(name, str) and name.strip():
            self.link_try(rel, [('name', list(kinds), name)], norm_name(name), q)

    def link_from(self, rel, kind, raw, is_id=False, words=None):
        """The record kind:raw links to this one by `rel` (M2): stored as that record's own link."""
        if raw in (None, ''):
            return
        self.froms.append((rel, kind, raw if is_id else ident(raw), str(raw if words is None else words)))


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
    """The generic adapter: side maps, then `records` (a record's `links` read as addresses)."""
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
                n.link_addr(rel, t, where='%s: record %s: links.%s' % (table, key, rel))
        yield n


def reputation(table, doc, tables):
    """The generic adapter, and each rank's rewards (addresses), qualified by the rank's name."""
    for n in new_table(table, doc, tables):
        if n.kind == 'ladder':
            for rank in n.data.get('ranks') or []:
                for t in (rank or {}).get('rewards') or []:
                    n.link_addr('reward', t, q=(rank or {}).get('name'),
                                where='%s: record %s: ranks[].rewards' % (table, n.id))
        yield n


def mission_extras(table, doc, tables):
    """The generic adapter, and the addresses K9 writes in plain fields (ruling T876, 2.1)."""
    for n in new_table(table, doc, tables):
        d, where = n.data, '%s: record %s' % (table, n.id)
        if n.kind == 'giver':
            n.link_addr('org', d.get('org'), where=where + ': org')
        elif n.kind == 'contract':
            if d.get('giver_link'):
                n.link_addr('giver', d['giver_link'], where=where + ': giver_link')
            else:
                n.link_name('giver', ['giver', 'org'], d.get('giver'))
            for t in ((d.get('requires') or {}).get('missions') or []) if isinstance(d.get('requires'), dict) else []:
                n.link_addr('requires', t, where=where + ': requires.missions')
            for field, rel in (('org', 'rep_org'), ('ladder', 'rep_ladder')):
                seen = []
                for r in d.get('rep') or []:
                    t = (r or {}).get(field)
                    if t and t not in seen:          # once per contract
                        seen.append(t)
                        n.link_addr(rel, t, where='%s: rep[].%s' % (where, field))
        yield n


_OBJ_PLACES = {}


def starmap_parent(pe_doc, place):
    """The place id of a place's star-map parent: the star-map objects places_extra.places[place].starmap
    lists, each one's `parent` object, and the places whose `starmap` lists that object (a star-map
    object names no place itself [seen, T882]), without the place itself; exactly one distinct, else
    None (ruling T876, 2.2)."""
    pe_doc = pe_doc or {}
    places = pe_doc.get('places') or {}
    sm = pe_doc.get('starmap') or {}
    key = id(places)
    if key not in _OBJ_PLACES or _OBJ_PLACES[key][0] is not places:
        obj_places = {}
        for p, v in places.items():
            for obj in (v or {}).get('starmap') or []:
                obj_places.setdefault(obj, set()).add(ident(p))
        _OBJ_PLACES.clear()
        _OBJ_PLACES[key] = (places, obj_places)
    obj_places = _OBJ_PLACES[key][1]
    found = set()
    for obj in (places.get(place) or {}).get('starmap') or []:
        for p in obj_places.get((sm.get(obj) or {}).get('parent'), ()):
            if p != ident(place):
                found.add(p)
    return found.pop() if len(found) == 1 else None


def places_extra(table, doc, tables):
    """The generic adapter (its records: the makers), and one node per `places` entry, kind `place`:
    sections.EXTENDS merges it into locations' node (the jurisdiction link, and the star-map parent)."""
    yield from new_table(table, doc, tables)
    for key, v in sorted((doc.get('places') or {}).items()):
        data = dict(v or {})
        n = Node('place', key, None, table, data)
        if isinstance(data.get('jurisdiction'), str):
            n.link_addr('jurisdiction', data['jurisdiction'], where='%s: places.%s.jurisdiction' % (table, key))
        parent = starmap_parent(doc, key)
        if parent:
            n.link('parent', 'place', parent, is_id=True)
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
                        n.link('ore', 'ore', o['ore'])
                    elif o.get('resource'):
                        n.link('resource', 'resource', res_by_name.get(o['resource'].lower(), o['resource']),
                               words=o['resource'])
        e = item.get('entity')
        if e:                                    # the id rule; the first kind that holds the id
            n.link_try('makes', [('id', k, ident(e)) for k in ('gear', 'ship_item', 'ship', 'item')], e)
        yield n
    for raw, p in (doc.get('pools') or {}).items():
        givers = sorted({a.get('giver') for a in p.get('awards') or [] if a.get('giver')})
        n = Node('pool', raw, raw, table, p, words=givers)
        for b in p.get('blueprints') or []:
            n.link_from('pool', 'bp', b.get('blueprint'))
        for a in p.get('awards') or []:
            if a.get('kind') == 'contract' and isinstance(a.get('contract'), str):
                c = a['contract']
                n.link_from('pool', 'contract', c[:-len(DISABLED)] if c.endswith(DISABLED) else c, words=c)
            g = a.get('giver')
            fac = (a.get('faction') or {}).get('record') if isinstance(a.get('faction'), dict) else None
            tries = [('name', ['giver'], g)] if isinstance(g, str) and g.strip() else []
            tries += [('id', 'org', ident(fac))] if fac else []
            tries += [('name', ['org'], g)] if isinstance(g, str) and g.strip() else []
            if tries:
                n.link_try('giver', tries, norm_name(g) if isinstance(g, str) and g.strip() else fac)
        yield n


def town_name(v):
    """A town of a planet's ground by the name the star map shows, its main site's, and its own after it (task T1081):
    "Burchard's Main Site (Liar's Ford)", with a "?" where that name is a guess; its own name alone with none."""
    return '%s%s (%s)' % (v['map_name'], '?' if v.get('map_guess') else '', v.get('name')) if v.get('map_name') else v.get('name')


def ore_grounds(v, spots):
    """[{place, ground, per_km2, towns, regions}]: where on a ground planet (Nyx I, T1067) the ore's rocks stand, from its
    `found` entries' `grounds` and the spot's own list of them (names, the towns wholly on it, the regions by towns)."""
    out = []
    for f in v.get('found') or []:
        known = (spots.get((f or {}).get('spot')) or {}).get('grounds') or {}
        for g in (f or {}).get('grounds') or []:
            d = known.get(g) or {}
            out.append({'place': f.get('name'), 'ground': d.get('name') or g, 'per_km2': f.get('per_km2'),
                        'towns': ['%s, %s' % (town_name(t), t.get('region')) for t in d.get('towns') or []],
                        'regions': ['%s, %s of %s towns' % (r.get('name'), r.get('towns'), r.get('of')) for r in d.get('regions') or []]})
    return out


def ores(table, doc, _tables):
    spots = doc.get('spots') or {}
    for raw, v in (doc.get('ores') or {}).items():
        ground = ore_grounds(v, spots)
        v = dict(v, ground=ground) if ground else v
        n = Node('ore', raw, raw, table, v, words=[v.get('refined')])
        n.link('resource', 'resource', v.get('resource'))
        seen = []
        for f in v.get('found') or []:
            for place in ((spots.get((f or {}).get('spot')) or {}).get('places') or []):
                if place not in seen:
                    seen.append(place)
                    n.link('found', 'place', place)
        yield n


def resources(table, doc, _tables):
    for raw, v in (doc.get('resources') or {}).items():
        yield Node('resource', v.get('record') or raw, v.get('name'), table, dict(v, guid=raw))


def ships(table, doc, _tables):
    for raw, v in (doc.get('ships') or {}).items():
        yield Node('ship', raw, v.get('name'), table, v, words=[raw, v.get('maker')])


def contracts(table, doc, tables):
    briefs = tables.get('briefs') or {}
    bc = briefs.get('contracts') or {}
    fams = briefs.get('families') or {}
    scope_of = {k: (v or {}).get('scope') for k, v in (briefs.get('ladders') or {}).items()}
    ladders = {}                                 # a ladder record's scope -> its ids (K8's reputation)
    for key, r in ((tables.get('reputation') or {}).get('records') or {}).items():
        if (r or {}).get('kind') == 'ladder' and r.get('scope'):
            ladders.setdefault(r['scope'], []).append(key)
    for raw, v in (doc.get('contracts') or {}).items():
        b = bc.get(raw) or {}
        shown = v.get('filled') or [v.get('title')]          # its title as the mobiGlas shows it, where the table has one
        n = Node('contract', raw, shown[0], table, v, words=[v.get('giver'), raw] + shown[1:])
        n.link('set', 'set', b.get('family'))
        n.link_name('giver', ['giver', 'org'], v.get('giver'))
        lad = (fams.get(b.get('family')) or {}).get('ladder') if b.get('family') else None
        if lad:
            scope = scope_of.get(lad)
            hits = ladders.get(scope, []) if scope else []
            rank = b.get('rank') if isinstance(b.get('rank'), list) else None
            if len(hits) == 1:
                n.link('ladder', 'ladder', hits[0], q=rank, is_id=True, words=scope)
            else:                                # no ladder record bears that scope: kept as words
                n.link_try('ladder', [('none', 'ladder', scope or lad)], scope or lad, q=rank)
        n.link_name('system', ['place'], b.get('system'))
        for p in b.get('blueprints') or []:
            if isinstance(p, dict):
                n.link('pool', 'pool', p.get('pool'))
        yield n
    for raw, v in fams.items():
        words = [w for w in raw.split('/') if w and w != '-']
        yield Node('set', raw, ' / '.join(words) or raw, table, v, words=[v.get('giver'), v.get('kind')])


def surface_sites(table, doc, tables):
    """One node per `places` entry, kind `place`: sections.EXTENDS merges it into locations' node. It is part of its
    town, else of its region, else of its planet; the system is written here only for a place locations lacks."""
    known = {v.get('place') for v in ((tables.get('locations') or {}).get('locations') or {}).values()
             if isinstance(v, dict)}
    planets = {p.get('name'): k for k, p in (doc.get('planets') or {}).items()}
    for key, v in sorted((doc.get('places') or {}).items()):
        n = Node('place', key, town_name(v), table, dict(v or {}), words=[v.get('code'), v.get('body')])
        parent = v.get('town') or v.get('region') or planets.get(v.get('body'))
        if parent and parent != key:
            n.link('parent', 'place', parent)
        if key not in known and v.get('system'):
            n.link_name('system', ['place'], v['system'])
        yield n


def locations(table, doc, tables):
    by_place = {}
    for code, v in sorted((doc.get('locations') or {}).items()):
        if isinstance(v, dict) and v.get('place'):
            by_place.setdefault(v['place'], []).append((code, v))
    pe = tables.get('places_extra')
    surface = {k: v for k, v in ((tables.get('surface_sites') or {}).get('places') or {}).items()
               if v.get('kind') != 'planet'}
    for place, codes in sorted(by_place.items()):
        first = next((v for c, v in codes if c == v.get('name')), codes[0][1])
        data = {k: first.get(k) for k in ('kind', 'body', 'system', 'src') if first.get(k) is not None}
        data['codes'] = [c for c, _v in codes]
        n = Node('place', place, town_name(first), table, data, words=[first.get('short'), first.get('body')])
        own = norm_name(first.get('name') or '').casefold()
        for rel, field in (('parent', 'body'), ('system', 'system')):
            v = first.get(field)
            if rel == 'parent' and (place in surface or starmap_parent(pe, place)):
                continue                         # the star map's parent wins (places_extra writes it), and a
                                                 # planet's own sites name theirs (surface_sites)
            if isinstance(v, str) and norm_name(v).casefold() != own:
                n.link_name(rel, ['place'], v)
        yield n


def shops(table, doc, _tables):
    """One node per shop, and one per place of `services`, kind `place`, which sections.EXTENDS merges into
    locations' node: the star map's services, the largest hangar and pad, and the notes, each with its source."""
    for pid, v in sorted((doc.get('services') or {}).items()):
        notes = []
        for note in v.get('notes') or []:
            of = ': %s' % note['source'] if note.get('source') else ''
            notes.append('%s [%s%s]' % (note['text'], note.get('src') or 'verify', of))
        yield Node('place', pid, v.get('name'), table, {'amenities': v.get('amenities') or [], 'notes': notes,
                                                        'hangar': v.get('hangar'), 'pad': v.get('pad')})
    for raw, v in (doc.get('shops') or {}).items():
        v = dict(v)
        if v.get('where'):
            v['where'] = sorted(set(v['where'].values()))
        if v.get('sells'):
            v['sells_src'] = ('ref: players\' reports to UEX, read 2026-12-19' if v.get('uex')
                              else 'verify: from its name, no report lists it')
        n = Node('shop', raw, v.get('name'), table, v, words=[v.get('kind'), v.get('sells')] + (v.get('uex') or []))
        seen = []
        for p in [v.get('place')] + list(v.get('places') or []):
            if p and p not in seen:
                seen.append(p)
                n.link('place', 'place', p)
        yield n


def law(table, doc, _tables):
    for raw, v in (doc.get('infractions') or {}).items():
        yield Node('crime', raw, v.get('name'), table, v)
    for raw, v in (doc.get('jurisdictions') or {}).items():
        n = Node('jurisdiction', v.get('record') or raw, v.get('name'), table, v)
        n.link_name('parent', ['jurisdiction'], v.get('parent'))
        for c in v.get('enforces') or []:
            n.link_name('enforces', ['crime'], c)
        yield n


def refineries(table, doc, _tables):
    for raw, v in (doc.get('stations') or {}).items():
        n = Node('refinery', raw, v.get('name'), table, v, words=[v.get('system')])
        n.link('place', 'place', v.get('place'))
        yield n
    for raw, v in (doc.get('methods') or {}).items():
        yield Node('method', raw, v.get('name'), table, v, words=[v.get('detail')])


# {table: (adapter, the files it reads: the first is its own)}; a table not here is a new table
REUSED = {
    'ores': (ores, ['ores']), 'resources': (resources, ['resources']), 'ships': (ships, ['ships']),
    'contracts': (contracts, ['contracts', 'briefs']), 'locations': (locations, ['locations']),
    'shops': (shops, ['shops']), 'law': (law, ['law']), 'refineries': (refineries, ['refineries']),
}
GAME_ADAPTERS = {'blueprints': blueprints, 'reputation': reputation, 'mission_extras': mission_extras,
                 'places_extra': places_extra, 'surface_sites': surface_sites}


def adapter_of(table):
    if table in REUSED:
        return REUSED[table][0]
    return GAME_ADAPTERS.get(table, new_table)


def index(nodes):
    """The ids index: {"kind:id": name} of every game node (a plain dict, so any Mapping use works)."""
    return {n.addr: n.name for n in nodes}
