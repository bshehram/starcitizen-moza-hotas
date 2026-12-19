"""scguide.sections - what the app shows, declared once (plan T854, sections 4.2 and 4.6).

The compile (scguide/compile.py) reads only these declarations to lay out the app data, so a new game
table needs an extractor and an entry in TABLES here, never new view code. A table the compile finds
with no entry here fails the build (a table nobody declared would show nowhere).

  SECTIONS   the sixteen sections in nav order: route, label, group (You, Knowledge, App)
  KINDS      every kind (plan 4.2) and the one section its records open in
  TABLES     per table: its kinds, the list's columns ([field path, label]), facets and sort keys,
             the blocks of its record page, in order, and `label`, the words over its list
  EXTENDS    the parts of a table whose entries add to another table's records of the same kind:id
             (ruling T876, M7): `ship_specs` adds a ship's spec to the `ships` record of its class and makes
             a ship of `ships` for a class ships.json lacks; `places_extra`'s `places` add to `locations`
  SIDE_KINDS side maps of a table that hold records of a kind (K8's `loose_ranks`: kind `rank`)
  OWNER_RELS the relations whose first target's name stands beside a record's own (`_owner` in rows)
  RELATIONS  every relation a link may have, keyed by (source kind, relation, target kind): the name of
             the list it makes on the target (`back`), the words for each direction, and how a link
             that joins nothing is treated (ruling T876, M1 and M3): `hard` fails the build; `soft`
             keeps the link as its words on the record (`unlinked`) and fails only when the relation
             has 50 links or more and over `ceiling` percent of them join nothing (`ceiling` None:
             never). A link whose triple is not here fails the build.
"""

SECTIONS = [
    ('now', 'Now', 'You'), ('plans', 'Plans', 'You'), ('journal', 'Journal', 'You'),
    ('hangar', 'Hangar', 'You'), ('notes', 'Notes', 'You'),
    ('blueprints', 'Blueprints', 'Knowledge'), ('ores', 'Ores', 'Knowledge'), ('ships', 'Ships', 'Knowledge'),
    ('ship-items', 'Ship items', 'Knowledge'), ('gear', 'Gear', 'Knowledge'), ('missions', 'Missions', 'Knowledge'),
    ('reputation', 'Reputation', 'Knowledge'), ('places', 'Places', 'Knowledge'),
    ('search', 'Search', 'App'), ('changes', 'Changes', 'App'), ('about', 'About', 'App'),
]
ROUTES = [s[0] for s in SECTIONS]

KINDS = {
    'bp': 'blueprints', 'pool': 'blueprints',
    'ore': 'ores', 'resource': 'ores', 'refinery': 'ores', 'method': 'ores',
    'ship': 'ships', 'maker': 'ships',
    'ship_item': 'ship-items',
    'gear': 'gear', 'loot': 'gear', 'item': 'gear',
    'contract': 'missions', 'set': 'missions', 'giver': 'missions', 'event': 'missions', 'board': 'missions',
    'org': 'reputation', 'ladder': 'reputation', 'faction': 'reputation', 'rank': 'reputation',
    'place': 'places', 'shop': 'places', 'jurisdiction': 'places', 'crime': 'places',
    # the store's (plan 4.5)
    'entry': 'journal', 'plan': 'plans', 'objective': 'plans', 'note': 'notes',
}
STORE_KINDS = ('entry', 'plan', 'objective', 'note')

NAME = ['name', 'Name']
STD = ['stats', 'table', 'links', 'text', 'yours', 'ref', 'source']    # the generic blocks (plan 4.6)


def _t(kinds, columns, facets=(), sort=('name',), layout=STD):
    return {'kinds': list(kinds), 'columns': [NAME] + [list(c) for c in columns], 'facets': list(facets),
            'sort': list(sort), 'layout': list(layout)}


TABLES = {
    # reused: the blueprint catalog (stage K1) and the dashboard's tables
    'blueprints': _t(['bp', 'pool'], [('category', 'Category'), ('source', 'Source'), ('item.type', 'Type')],
                     facets=['category', 'source'], layout=['recipe', 'quality', 'links', 'yours', 'source']),
    'ores': _t(['ore'], [('tier', 'Tier'), ('modes', 'Mined by')], facets=['tier'],
               layout=['ore_places', 'ore_quality', 'links', 'yours', 'ref', 'source']),
    'resources': _t(['resource'], [('refined', 'Refines into')]),
    'refineries': _t(['refinery', 'method'], [('system', 'System'), ('speed', 'Speed'), ('yield', 'Yield')],
                     facets=['system']),
    'ships': _t(['ship'], [('maker', 'Maker'), ('career', 'Career'), ('crew', 'Crew'), ('cargo_scu', 'Cargo (SCU)'),
                           ('_variant', 'Variant')], facets=['maker', 'career', '_variant'],
                layout=['stats', 'loadout', 'links', 'yours', 'ref', 'source']),
    # the `board` records and a contract's `taken` are joined at the build (boards.py, T1077)
    'contracts': _t(['contract', 'set', 'board'], [('kind', 'Kind'), ('giver', 'Giver'), ('setting', 'Setting'),
                                                   ('taken.board', 'Contract board')],
                    facets=['kind', 'giver', 'setting', 'taken.board'], layout=['brief', 'links', 'yours', 'ref', 'source']),
    'locations': _t(['place'], [('kind', 'Kind'), ('body', 'Body'), ('system', 'System')],
                    facets=['kind', 'system']),
    'shops': _t(['shop'], [('kind', 'Kind'), ('sells', 'Sells'), ('place', 'Place')], facets=['kind']),
    'law': _t(['crime', 'jurisdiction'], [('felony', 'Felony'), ('parent', 'Parent')]),
    # new (stages K3 to K10): every record has id, guid, kind, name, src, and optional `links`
    'ship_components': _t(['ship_item', 'maker'], [('class', 'Class'), ('size', 'Size'), ('grade', 'Grade'),
                                                    ('maker', 'Maker')], facets=['class', 'size', 'grade', 'maker']),
    'ship_weapons': _t(['ship_item'], [('class', 'Class'), ('size', 'Size'), ('maker', 'Maker')],
                       facets=['class', 'size', 'maker']),
    # its `ship` records extend `ships` (EXTENDS); its own records are the flight blades and paints
    'ship_specs': _t(['ship_item'], [('item', 'Class'), ('size', 'Size'), ('_owner', 'Maker')], facets=['item']),
    'fps_weapons': _t(['gear'], [('class', 'Class'), ('size', 'Size'), ('maker', 'Maker')], facets=['class', 'maker']),
    'armor': _t(['gear'], [('class', 'Class'), ('maker', 'Maker')], facets=['class', 'maker']),
    'clothing': _t(['gear'], [('class', 'Class'), ('maker', 'Maker')], facets=['class', 'maker']),
    'tools': _t(['gear'], [('class', 'Class'), ('maker', 'Maker')], facets=['class']),
    'consumables': _t(['gear'], [('class', 'Class')], facets=['class']),
    'misc_items': _t(['item'], [('class', 'Class')], facets=['class']),
    # no facet `kind` (it named no column, seen in C1's build): the split by kind is the category (C3, display.py)
    'reputation': _t(['org', 'ladder', 'faction', 'rank'], [('_owner', 'Organization'), ('class', 'Class')],
                     facets=['class'],           # an organization's: a guild, or a company at a guild's board (T1077)
                     layout=['stats', 'rungs', 'links', 'yours', 'source']),
    'mission_extras': _t(['giver', 'event', 'contract'], [('class', 'Class')], facets=['class']),
    # its `records` are the makers; its `places` extend `locations` (EXTENDS)
    'places_extra': _t(['maker'], [('class', 'Class')]),
    'loot': _t(['loot'], [('class', 'Class')]),
    # no records of its own: its `places` extend `locations` (EXTENDS)
    'surface_sites': _t(['place'], [('kind', 'Kind')]),
}

# the words the app prints over each table's list (ruling T876, 2.4; a proposal the design renames)
LABELS = {
    'blueprints': 'Blueprints and pools', 'ores': 'Ores', 'resources': 'Resources',
    'refineries': 'Refineries and methods', 'ships': 'Ships and vehicles', 'contracts': 'Contracts, mission sets and contract boards',
    'locations': 'Places', 'shops': 'Shops', 'law': 'Crimes and jurisdictions', 'ship_components': 'Ship components',
    'ship_weapons': 'Ship weapons and tools', 'ship_specs': 'Flight blades and paints', 'fps_weapons': 'Personal weapons',
    'armor': 'Armor', 'clothing': 'Clothing', 'tools': 'Tools and gadgets', 'consumables': 'Food, drink and medical',
    'misc_items': 'Other carried items', 'reputation': 'Organizations, ladders and factions',
    'mission_extras': 'Givers, events and older missions', 'places_extra': 'Makers', 'loot': 'Loot tables',
    'surface_sites': 'Sites on a planet',
}
for _name, _decl in TABLES.items():
    _decl['label'] = LABELS.get(_name)

# side maps of a new table whose entries are records of a kind too (keyed by id, each with a name):
# K8's loose ranks, which contracts name as prerequisites
SIDE_KINDS = {'reputation': {'loose_ranks': 'rank'}}

# a record's owner, shown beside its name in rows and search (several ladders share one name: K8)
OWNER_RELS = ('org', 'maker')

# (ruling T876, M7) the entries of `part` with `kind` (every entry of a side map) are no records of `table`:
# each is merged into `base`'s node of the same address as data[table]; an entry with no base node fails
# the build ('fail') or becomes a node of `base` made from the entry alone ('node', compile.orphan_data)
EXTENDS = [
    {'table': 'ship_specs', 'part': 'records', 'kind': 'ship', 'base': 'ships', 'orphans': 'node'},
    {'table': 'places_extra', 'part': 'places', 'kind': 'place', 'base': 'locations', 'orphans': 'fail'},
    # a planet laid out site by site (Nyx I): a site locations.json does not name yet is a place all the same
    {'table': 'surface_sites', 'part': 'places', 'kind': 'place', 'base': 'locations', 'orphans': 'node'},
    # what a place offers (shops.json's `services`, T1072): hangars, clinics, the star map's services, notes
    {'table': 'shops', 'part': 'services', 'kind': 'place', 'base': 'locations', 'orphans': 'fail'},
]


def extensions_of(table):
    return [e for e in EXTENDS if e['table'] == table]


# ------------------------------------------------------------------------------------- relations
# ruling T876, section 2: every relation the tables hold. A row with several target kinds is one entry
# per kind, alike but for its key. The labels are a proposal, renamed freely with the design.
LABEL_OF = {
    'items': 'Stock loadout', 'fitted_on': 'Stock on', 'reward': 'Rank rewards', 'rank_reward_of': 'Reward at',
    'archetype': 'Draws from', 'drawn_by': 'Drawn by', 'item': 'Can drop', 'dropped_by': 'Dropped by',
    'requires': 'Requires first', 'rep_org': 'Moves reputation with', 'rep_ladder': 'Moves reputation with',
    'rep_contracts': 'Missions that move it', 'makes': 'Makes', 'made_by': 'Blueprint', 'found': 'Found at',
    'parent': 'Part of', 'children': 'Holds', 'system': 'System', 'in_system': 'In this system',
    'set': 'Mission set', 'pool': 'Blueprint pools',
    'board': 'Contract board', 'boards': 'Contract boards', 'hall': 'Stands at', 'guild': 'Guild',
    'guild_contracts': 'Contracts that count for it', 'guild_companies': 'Companies',
}


def _label(name):
    return LABEL_OF.get(name) or name.replace('_', ' ').capitalize()


RELATIONS = {}


def _r(src, rel, dsts, back, mode, ceiling=None):
    for dst in dsts.split():
        RELATIONS[(src, rel, dst)] = {'back': back, 'mode': mode, 'ceiling': ceiling,
                                      'label': _label(rel), 'back_label': _label(back)}


H, S = 'hard', 'soft'
# 2.1 written by an extractor
_r('ship', 'items', 'ship_item', 'fitted_on', H)
_r('ship', 'maker', 'maker', 'ships', S, 1)
_r('ship_item', 'maker', 'maker', 'ship_items', S, 1)
_r('gear', 'maker', 'maker', 'gear', S, 1)
# K5 (fps_weapons `links.stock_parts`): a weapon's stock magazine and attachments; it writes a link only to a
# record it keeps, so every link joins (422 of 422 on 4.10.201.48085 [seen, T882]). The lead's ruling (T886).
_r('gear', 'stock_parts', 'gear', 'stock_part_of', H)
_r('item', 'maker', 'maker', 'misc_items', S, 1)
_r('org', 'ladder', 'ladder', 'orgs', H)
_r('org', 'ally', 'org', 'ally_of', H)
_r('org', 'enemy', 'org', 'enemy_of', H)
_r('faction', 'org', 'org', 'factions', H)
_r('faction', 'ally_faction', 'faction', 'ally_faction_of', H)
_r('faction', 'enemy_faction', 'faction', 'enemy_faction_of', H)
_r('ladder', 'reward', 'gear ship_item ship', 'rank_reward_of', S, 25)
_r('loot', 'archetype', 'loot', 'drawn_by', H)
_r('loot', 'layer', 'loot', 'layer_of', H)
_r('loot', 'item', 'gear ship_item ship', 'dropped_by', S, 25)
_r('giver', 'org', 'org', 'givers', H)
_r('contract', 'giver', 'giver org', 'contracts', S, None)
_r('contract', 'requires', 'contract', 'required_by', H)
_r('contract', 'rep_org', 'org', 'rep_contracts', H)
_r('contract', 'rep_ladder', 'ladder', 'rep_contracts', H)
_r('place', 'jurisdiction', 'jurisdiction', 'places', H)
# 2.2 made by an adapter from the reused tables and the catalog
_r('bp', 'pool', 'pool', 'blueprints', H)
_r('bp', 'ore', 'ore', 'blueprints', S, 5)
_r('bp', 'resource', 'resource', 'blueprints', S, 5)
_r('bp', 'makes', 'gear ship_item ship item', 'made_by', S, 20)
_r('contract', 'pool', 'pool', 'contracts', S, 10)
_r('pool', 'giver', 'giver org', 'pools', S, 10)
_r('contract', 'set', 'set', 'contracts', H)
_r('contract', 'ladder', 'ladder', 'contracts', S, 5)
_r('contract', 'system', 'place', 'contracts', S, 5)
_r('ore', 'resource', 'resource', 'ores', S, 5)
_r('ore', 'found', 'place', 'ores', S, 5)
_r('place', 'parent', 'place', 'children', S, 5)
_r('place', 'system', 'place', 'in_system', S, 5)
_r('shop', 'place', 'place', 'shops', S, 5)
_r('refinery', 'place', 'place', 'refineries', S, 5)
_r('jurisdiction', 'parent', 'jurisdiction', 'children', S, 5)
_r('jurisdiction', 'enforces', 'crime', 'enforced_in', S, 5)
# 2.3 made by the join of the contract boards and guilds (boards.py, T1077): each end is a record it has in hand
_r('contract', 'board', 'board', 'contracts', H)
_r('contract', 'guild', 'org', 'guild_contracts', H)
_r('board', 'hall', 'place', 'boards', H)
_r('board', 'guild', 'org', 'boards', H)
_r('org', 'guild', 'org', 'guild_companies', H)
del H, S


def relation(src, rel, dst):
    """The registry entry of a triple, or None (an undeclared relation, which fails the build)."""
    return RELATIONS.get((src, rel, dst))


def rel_key(triple):
    """The manifest's and the messages' name of a triple: "gear maker maker"."""
    return ' '.join(triple)


def section_of(kind):
    return KINDS.get(kind)


def problems():
    """Faults of the declarations themselves (a test runs it): a kind with no section, a section that is
    no route, a table naming a kind KINDS does not know, an extension of no declared table."""
    out = []
    for kind, sec in KINDS.items():
        if sec not in ROUTES:
            out.append('kind %s: section %s is no route' % (kind, sec))
    for t, d in TABLES.items():
        for k in d['kinds']:
            if k not in KINDS:
                out.append('table %s: kind %s is not in KINDS' % (t, k))
        for block in d['layout']:
            if not isinstance(block, str) or not block:
                out.append('table %s: a layout block is no name' % t)
    for t, sides in SIDE_KINDS.items():
        for _part, kind in sides.items():
            if t not in TABLES or kind not in TABLES[t]['kinds']:
                out.append('side map of %s: kind %s must be among the table\'s kinds' % (t, kind))
    for e in EXTENDS:
        if e.get('table') not in TABLES or e.get('base') not in TABLES:
            out.append('extension %s of %s: both must be declared' % (e.get('table'), e.get('base')))
        elif e.get('kind') not in TABLES[e['base']]['kinds'] or e.get('orphans') not in ('fail', 'node'):
            out.append('extension %s of %s: its kind must be the base\'s, orphans "fail" or "node"' % (e['table'], e['base']))
    labels, groups = {}, {}
    for (src, rel, dst), spec in sorted(RELATIONS.items()):
        for k in (src, dst):
            if k not in KINDS or k in STORE_KINDS:
                out.append('relation %s: kind %s is no game kind' % (rel_key((src, rel, dst)), k))
        if spec['mode'] not in ('hard', 'soft') or (spec['mode'] == 'hard' and spec['ceiling'] is not None):
            out.append('relation %s: mode must be hard (no ceiling) or soft' % rel_key((src, rel, dst)))
        if not (spec.get('back') and spec.get('label') and spec.get('back_label')):
            out.append('relation %s: a back name and both labels are needed' % rel_key((src, rel, dst)))
        seen = labels.setdefault((dst, spec['back']), spec['back_label'])
        if seen != spec['back_label']:
            out.append('kind %s: back-list %s has two labels, %r and %r' % (dst, spec['back'], seen, spec['back_label']))
        mode = groups.setdefault((src, rel), (spec['mode'], spec['ceiling']))
        if mode != (spec['mode'], spec['ceiling']):
            out.append('relation %s -%s->: its target kinds differ in mode or ceiling' % (src, rel))
    if len(set(ROUTES)) != len(ROUTES) or len(ROUTES) != 16:
        out.append('there must be sixteen distinct sections')
    return out
