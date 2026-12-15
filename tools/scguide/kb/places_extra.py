"""scguide.kb.places_extra - what the reused locations.json and shops.json lack (plan T854, stage K9).

Read from the game's database [game] (record types of plan 4.3's K9 row, counted in `_meta.census`):

  StarMapObject            a star-map object: name, description, type, parent, jurisdiction, amenities,
                           respawn kind, travel flags; kept in `starmap`, keyed by the id rule
  StarMapAmenityTypeEntry  an amenity (Docking, Refinery, Hangar (XL) ...): kept in `amenity_types`
  ShopFranchise            a shop chain's display name: kept in `franchises`
  SCItemManufacturer       a maker (kind `maker`, in `records`): name, code, description; the item tables
                           link to it as `maker:<id>` by the id rule

`places` joins the star map to dashboard/reference/locations.json: locations keys its entries by the codes
Game.log prints, and a star-map object's short name is such a code; the entry's `place` is the place id.
Every place id that some star-map object's code maps to gets an entry with that object's amenities
(display names, an empty list when the record lists none), its jurisdiction and the objects
(`starmap`, only those this table keeps). This is plan 7's "every place id of locations.json that has a
star-map object carries its amenities"; a test checks it on the installed build.

The amenity lists [game, T868 on 4.10.201.48085]: 281 of the 2,133 star-map objects list amenities, as
references to the 25 StarMapAmenityTypeEntry records (all in one file); the most listed are Vehicle
Services (348 references), Commodity Trading (225) and Hangar (XL) (204).

Left out, each by a reason of common.REASONS: a star-map object in a mission_item or player_related folder,
or with "template" in its name, is a `template` (the rule dashboard/reference/build_reference.py uses);
`PlaceholderStarMapRecord`, and any record whose name is the game's placeholder key (`@LOC_PLACEHOLDER`,
`@LOC_UNINITIALIZED`, `@LOC_EMPTY`), is a `placeholder`; one with no name text is `no_name`. A maker record
in the paint-logo folder (common.PAINT_LOGO_DIR, `scitemmanufacturer/paintcolorlogos`: the logo of one paint,
named after the paint or its real maker) is an `internal_part`. That maker rule is `maker_reason`, which
ship_specs imports so that it links a ship, paint or blade only to a maker this table keeps (ruling T876 section 7).
"""
from . import common

TABLE = 'places_extra'
DECL = {TABLE: {'section': 'places',
                'kinds': {'maker': 'records'},
                'reads': ['StarMapObject', 'StarMapAmenityTypeEntry', 'ShopFranchise', 'SCItemManufacturer']}}


FIELDS = {
    'code': "the maker's code (Code), as item names and records use it",
    'short': "the maker's short name, cleaned; absent where the game gives none",
    'desc': "the maker's English description, cleaned; absent where the game gives none",
}

OTHER_FIELDS = {
    'starmap': 'every star-map object kept: keyed by id (the id rule), each with id, guid, name, desc, type (its '
               'StarMapObjectType name), parent (a `starmap` id), place (the locations.json place id, when its code is '
               'a key there), jurisdiction (`jurisdiction:<id>`, the Jurisdiction record by the id rule), amenities '
               '(display names of `amenity_types`, when it lists any), respawn (respawnLocationType, when not None), '
               'hidden (hideInStarmap), block_travel (blockTravel), scannable (isScannable), qt_arrival (the quantum '
               'arrival radius in meters, when it has travel data) and src',
    'amenity_types': 'every StarMapAmenityTypeEntry: keyed by id, each with id, guid, key (its own name field), name '
                     '(the English name, cleaned) and src',
    'franchises': 'every ShopFranchise kept: keyed by id, each with id, guid, name and src',
    'places': 'one entry per locations.json place id that a star-map object maps to, kept or not: keyed by the place '
              'id, each with place, amenities (display names, sorted; [] when its records list none), jurisdiction '
              '(as in `starmap`, when one names it) and starmap (the kept `starmap` ids behind it)',
}


name_and_reason = common.name_and_reason     # one placeholder rule for every extractor (T879)


def src_of(rec):
    return {'record': rec['name'], 'file': rec.get('file') or ''}


def drop_empty(d):
    return {k: v for k, v in d.items() if v is not None and v != '' and v != [] and v != {}}


def flag(d, field, rec):
    v = d.get(field)
    if v is not None and not isinstance(v, bool):
        raise common.ShapeError(rec['name'], field, 'not a boolean')
    return v


def is_template(rec):
    f = (rec.get('file') or '').replace('\\', '/').lower()
    code = common.short(rec['name'])
    return '/mission_item/' in f or '/player_related/' in f or 'template' in code.lower()


# ------------------------------------------------------------------------------- the maker rule
# One rule for which SCItemManufacturer record is a maker: this table's records, and the makers ship_specs
# links a ship, paint or blade to (ruling T876 section 7: import it, never restate it).
def in_paint_logos(rec):
    """True when the record's file is in common.PAINT_LOGO_DIR: a paint's logo, no maker."""
    return ('/%s/' % common.PAINT_LOGO_DIR) in '/' + (rec.get('file') or '').replace('\\', '/').lower()


def maker_data(src, rec):
    """The record as this table reads a maker (depth 2: Code and Localization)."""
    return src.record(rec, 2) or {}


def maker_name(src, d):
    """(the cleaned English name, None) of a maker record's data, or (None, the left-out reason):
    common.name_and_reason of its Localization.Name."""
    loc = d.get('Localization') if isinstance(d.get('Localization'), dict) else {}
    return name_and_reason(src, loc.get('Name'))


def maker_reason(src, rec, d=None):
    """The common.REASONS word this table leaves an SCItemManufacturer record out under, or None when it keeps
    it as a maker: `internal_part` for a paint logo (whatever its name), else the reason of its name.
    `d` is the record's data as maker_data reads it (read here when not given)."""
    if in_paint_logos(rec):
        return 'internal_part'
    return maker_name(src, maker_data(src, rec) if d is None else d)[1]


def build(ctx):
    src = ctx.src
    census = common.Census()
    for struct in DECL[TABLE]['reads']:
        census.db(struct, ctx.count(struct))
    records, starmap, amen, fran = {}, {}, {}, {}

    # amenity types
    amen_name = {}
    for r in ctx.by_struct('StarMapAmenityTypeEntry'):
        d = src.record(r, 1) or {}
        name, why = name_and_reason(src, d.get('displayName'))
        if why:
            census.leave_out('StarMapAmenityTypeEntry', why)
            continue
        aid = common.make_id(r['name'])
        amen[aid] = drop_empty({'id': aid, 'guid': r.get('guid') or None,
                                'key': d.get('name') if isinstance(d.get('name'), str) else None,
                                'name': name, 'src': src_of(r)})
        amen_name[r['name']] = name
        census.keep('StarMapAmenityTypeEntry')

    # franchises
    for r in ctx.by_struct('ShopFranchise'):
        d = src.record(r, 1) or {}
        name, why = name_and_reason(src, d.get('localizedName'))
        if why:
            census.leave_out('ShopFranchise', why)
            continue
        fid = common.make_id(r['name'])
        fran[fid] = {'id': fid, 'guid': r.get('guid') or None, 'name': name, 'src': src_of(r)}
        census.keep('ShopFranchise')

    # makers
    for r in ctx.by_struct('SCItemManufacturer'):
        if in_paint_logos(r):
            census.leave_out('SCItemManufacturer', maker_reason(src, r))
            continue
        d = maker_data(src, r)
        loc = d.get('Localization') if isinstance(d.get('Localization'), dict) else {}
        why = maker_reason(src, r, d)
        if why:
            census.leave_out('SCItemManufacturer', why)
            continue
        name = maker_name(src, d)[0]
        mid = common.make_id(r['name'])
        records[mid] = drop_empty({
            'id': mid, 'guid': r.get('guid') or None, 'kind': 'maker', 'name': name,
            'code': d.get('Code').strip() if isinstance(d.get('Code'), str) else None,
            'short': common.name_of(src, loc.get('ShortName')), 'desc': common.name_of(src, loc.get('Description')),
            'src': src_of(r)})
        census.keep('SCItemManufacturer')

    # star map
    types = {}
    raw = {}
    for r in ctx.by_struct('StarMapObject'):
        d = src.record(r, 2) or {}
        a = d.get('amenities') or []
        if not isinstance(a, list):
            raise common.ShapeError(r['name'], 'amenities', 'not a list')
        for x in a:
            if x is not None and x not in amen_name:
                raise common.ShapeError(r['name'], 'amenities', 'refers to %s, which is no amenity kept' % x)
        names = sorted({amen_name[x] for x in a if x})
        jur = 'jurisdiction:%s' % common.make_id(d['jurisdiction']) \
            if isinstance(d.get('jurisdiction'), str) and d['jurisdiction'].strip() else None
        raw[r['name']] = (names, jur)
        if is_template(r):
            census.leave_out('StarMapObject', 'template')
            continue
        if common.short(r['name']) == 'PlaceholderStarMapRecord':
            census.leave_out('StarMapObject', 'placeholder')
            continue
        name, why = name_and_reason(src, d.get('name'))
        if why:
            census.leave_out('StarMapObject', why)
            continue
        t = d.get('type')
        if isinstance(t, str) and t not in types:
            types[t] = (src.record(t, 0) or {}).get('name')
        qt = d.get('quantumTravelData') if isinstance(d.get('quantumTravelData'), dict) else None
        sid = common.make_id(r['name'])
        resp = d.get('respawnLocationType')
        starmap[sid] = drop_empty({
            'id': sid, 'guid': r.get('guid') or None, 'name': name, 'desc': common.name_of(src, d.get('description')),
            'type': types.get(t) if isinstance(t, str) else None,
            'parent': common.make_id(d['parent']) if isinstance(d.get('parent'), str) and d['parent'].strip() else None,
            'jurisdiction': jur, 'amenities': names,
            'respawn': resp if isinstance(resp, str) and resp not in ('None', '') else None,
            'hidden': flag(d, 'hideInStarmap', r), 'block_travel': flag(d, 'blockTravel', r),
            'scannable': flag(d, 'isScannable', r),
            'qt_arrival': qt.get('arrivalRadius') if qt and isinstance(qt.get('arrivalRadius'), (int, float))
            and not isinstance(qt.get('arrivalRadius'), bool) else None,
            'src': src_of(r)})
        census.keep('StarMapObject')

    # join to locations.json by code
    locs = (ctx.reused('locations').get('locations') or {})
    places = {}
    for rname, (names, jur) in raw.items():
        code = common.short(rname)
        pid = (locs.get(code) or {}).get('place')
        if not pid:
            continue
        sid = common.make_id(rname)
        if sid in starmap:
            starmap[sid]['place'] = pid
        p = places.setdefault(pid, {'place': pid, 'amenities': set(), 'jurisdiction': set(), 'starmap': []})
        p['amenities'].update(names)
        if jur:
            p['jurisdiction'].add(jur)
        if sid in starmap:
            p['starmap'].append(sid)
    for pid, p in places.items():
        if len(p['jurisdiction']) > 1:
            raise common.TableError('%s: place %s has star-map records of two jurisdictions: %s'
                                    % (TABLE, pid, ', '.join(sorted(p['jurisdiction']))))
        out = {'place': pid, 'amenities': sorted(p['amenities'])}       # [] is the records' answer: none listed
        if p['jurisdiction']:
            out['jurisdiction'] = next(iter(p['jurisdiction']))
        if p['starmap']:
            out['starmap'] = sorted(p['starmap'])
        places[pid] = out

    for part, rows in (('starmap', starmap), ('amenity_types', amen), ('franchises', fran)):
        for k, v in rows.items():
            if not v.get('guid'):
                raise common.TableError('%s: %s.%s has no guid (R-K4)' % (TABLE, part, k))
            for path, val in common.leaf_paths(v):
                if val is None or val == '':
                    raise common.TableError('%s: %s.%s: %s is empty (R-K5)' % (TABLE, part, k, path))

    meta = {'census': census.as_meta(), 'fields': FIELDS, 'other_fields': OTHER_FIELDS,
            'counts': {'makers': len(records), 'starmap': len(starmap), 'amenity_types': len(amen),
                       'franchises': len(fran), 'places': len(places),
                       'places_with_amenities': sum(1 for p in places.values() if p['amenities'])}}
    return {'_meta': meta, 'records': dict(sorted(records.items())), 'starmap': dict(sorted(starmap.items())),
            'amenity_types': dict(sorted(amen.items())), 'franchises': dict(sorted(fran.items())),
            'places': dict(sorted(places.items()))}


TABLES = {TABLE: build}
