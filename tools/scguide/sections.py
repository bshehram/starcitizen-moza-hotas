"""scguide.sections - what the app shows, declared once (plan T854, sections 4.2 and 4.6).

The compile (scguide/compile.py) reads only these declarations to lay out the app data, so a new game
table needs an extractor and an entry in TABLES here, never new view code. A table the compile finds
with no entry here fails the build (a table nobody declared would show nowhere).

  SECTIONS   the sixteen sections in nav order: route, label, group (You, Knowledge, App)
  KINDS      every kind (plan 4.2) and the one section its records open in
  TABLES     per table: its kinds, the list's columns ([field path, label]), facets and sort keys,
             and the blocks of its record page, in order
  EXTENDS    a table whose records add to another table's records of the same kind:id (`ship_specs`
             adds a ship's flight figures and stock loadout to the `ships` record of its class)
  SIDE_KINDS side maps of a table that hold records of a kind (K8's `loose_ranks`: kind `rank`)
  OWNER_RELS the relations whose first target's name stands beside a record's own (`_owner` in rows)
  INVERSE    the name of each relation read backward (a back-link); a relation not listed reads
             backward as '<relation>_of'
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
    'contract': 'missions', 'set': 'missions', 'giver': 'missions', 'event': 'missions',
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
                           ('variant', 'Variant')], facets=['maker', 'career', 'variant'],
                layout=['stats', 'loadout', 'links', 'yours', 'ref', 'source']),
    'contracts': _t(['contract', 'set'], [('kind', 'Kind'), ('giver', 'Giver'), ('setting', 'Setting')],
                    facets=['kind', 'giver', 'setting'], layout=['brief', 'links', 'yours', 'ref', 'source']),
    'locations': _t(['place'], [('kind', 'Kind'), ('body', 'Body'), ('system', 'System')],
                    facets=['kind', 'system']),
    'shops': _t(['shop'], [('kind', 'Kind'), ('place', 'Place')], facets=['kind']),
    'law': _t(['crime', 'jurisdiction'], [('felony', 'Felony'), ('parent', 'Parent')]),
    # new (stages K3 to K10): every record has id, guid, kind, name, src, and optional `links`
    'ship_components': _t(['ship_item', 'maker'], [('class', 'Class'), ('size', 'Size'), ('grade', 'Grade'),
                                                    ('maker', 'Maker')], facets=['class', 'size', 'grade', 'maker']),
    'ship_weapons': _t(['ship_item'], [('class', 'Class'), ('size', 'Size'), ('maker', 'Maker')],
                       facets=['class', 'size', 'maker']),
    'ship_specs': _t(['ship'], []),
    'fps_weapons': _t(['gear'], [('class', 'Class'), ('size', 'Size'), ('maker', 'Maker')], facets=['class', 'maker']),
    'armor': _t(['gear'], [('class', 'Class'), ('maker', 'Maker')], facets=['class', 'maker']),
    'clothing': _t(['gear'], [('class', 'Class'), ('maker', 'Maker')], facets=['class', 'maker']),
    'tools': _t(['gear'], [('class', 'Class'), ('maker', 'Maker')], facets=['class']),
    'consumables': _t(['gear'], [('class', 'Class')], facets=['class']),
    'misc_items': _t(['item'], [('class', 'Class')], facets=['class']),
    'reputation': _t(['org', 'ladder', 'faction', 'rank'], [('_owner', 'Organization'), ('class', 'Class')],
                     facets=['kind'],
                     layout=['stats', 'rungs', 'links', 'yours', 'source']),
    'mission_extras': _t(['giver', 'event', 'set'], [('class', 'Class')], facets=['class']),
    'places_extra': _t(['place', 'maker'], [('class', 'Class')]),
    'loot': _t(['loot'], [('class', 'Class')]),
}

# side maps of a new table whose entries are records of a kind too (keyed by id, each with a name):
# K8's loose ranks, which contracts name as prerequisites
SIDE_KINDS = {'reputation': {'loose_ranks': 'rank'}}

# a record's owner, shown beside its name in rows and search (several ladders share one name: K8)
OWNER_RELS = ('org', 'maker')

EXTENDS = {'ship_specs': 'ships', 'places_extra': 'locations'}

INVERSE = {
    'maker': 'makes', 'pool': 'blueprints', 'contract': 'pools', 'resource': 'blueprints', 'ore': 'blueprints',
    'set': 'contracts', 'giver': 'contracts', 'ladder': 'contracts', 'event': 'contracts', 'org': 'ladders',
    'place': 'here', 'parent': 'children', 'loadout': 'carried_by', 'jurisdiction': 'places',
    'refinery': 'places_refined', 'makes': 'made_by', 'refs': 'written_about', 'about': 'noted',
    'drops': 'dropped_by', 'sold_at': 'sells', 'enemy': 'enemy', 'ally': 'ally',
}


def inverse(rel):
    return INVERSE.get(rel, '%s_of' % rel)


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
    for t, base in EXTENDS.items():
        if t not in TABLES or base not in TABLES:
            out.append('extension %s of %s: both must be declared' % (t, base))
    if len(set(ROUTES)) != len(ROUTES) or len(ROUTES) != 16:
        out.append('there must be sixteen distinct sections')
    return out
