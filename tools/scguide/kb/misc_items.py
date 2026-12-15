"""scguide.kb.misc_items - the `misc_items` table: carried odds and ends no other table holds, such as
coins, medals, dice, posters, filters, mission items and decorative bottles (plan T854, stage K7, the
lead's ruling of 2026-12-15: nothing named is left unread).

What it reads [game, build 4.10.201.48085, T867's reading]: every EntityClassDefinition whose AttachDef
type is Misc.Utility (83 records, mostly in scitem/carryables) or Bottle.Default (13 decorations in
scitem/flair, each named "Bottle", with no consumable component), counted per Type.SubType; kept when
named, else left out by `tools.name_and_reason` (template, placeholder, ai_only, no_name). Kind `item`.

A record's figures, each only where the record holds it (R-K5): the common ones (tools.base_record),
health (SHealthComponentParams.Health) and resource (a ResourceContainer's capacity and default contents,
as on the family heirloom medal).
"""
from . import common
from . import tools as it            # the K7 item helpers live in tools.py

TABLE = 'misc_items'
TYPES = ('Misc.Utility', 'Bottle.Default')
DECL = {TABLE: {'section': 'gear',
                'kinds': {'item': 'records'},
                'reads': ['EntityClassDefinition (%s), counted per Type.SubType' % ', '.join(TYPES)]}}
GENERATOR_EXTRA = (it.__file__,) + tuple(it.GENERATOR_EXTRA)   # tools.py, and the maker rule base_record imports (T886)

FIELDS = dict(it.BASE_FIELDS)
FIELDS.update(it.RESOURCE_FIELDS)
FIELDS['health'] = 'the hit points of the item itself, SHealthComponentParams.Health'


def build_record(src, rec, data, name):
    r = it.base_record(src, rec, data, name, 'item')
    it.put(r, 'health', it.num((it.comp(data, 'SHealthComponentParams') or {}).get('Health')))
    it.put(r, 'resource', it.resource(data, rec))
    tail = {k: r.pop(k) for k in ('links', 'src') if k in r}
    r.update(tail)
    return r


def build(ctx):
    census = common.Census()
    chosen = it.select(ctx, census, lambda key: key in TYPES)
    records = it.keep_records(TABLE, [build_record(ctx.src, rec, ctx.src.record(rec, it.FULL_DEPTH), name)
                                      for rec, name in chosen])
    return {'_meta': {'census': census.as_meta(), 'fields': FIELDS}, 'records': records}


TABLES = {TABLE: build}
