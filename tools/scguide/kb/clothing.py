"""scguide.kb.clothing - the `clothing` table: every piece of clothing, eyewear and piercing (plan T854, stage
K6, its second half; eyewear and piercings since T879, the lead's ruling: SC Guide holds everything a player can
wear).

Reads the source's EntityClassDefinition records whose item type (`SAttachableComponentParams.AttachDef.Type`)
starts with `Char_Clothing`, or is `Char_Accessory_Eyes` (eyewear) or `Char_Head_Piercings` [game].
Its census counts them per `Type.SubType` pair, as T853's survey and the `armor` table do
(`Char_Clothing_Hat.UNDEFINED`, ...): every such record is kept, or left out by a reason of common.REASONS:

  template       its short name holds the word "template"
  internal_part  its subtype is `Medical`: the body models of the medical view (`med_body_*`, `med_skeleton_*`,
                 all named "Body", their files under `characters/human/body/` [game, 4.10.3]), not clothing
                 a player holds or wears [inferred from the names and the folder]
  no_name        the English text gives it no name (common.name_of; the game's "<= PLACEHOLDER =>" included)
  placeholder    it has a name, and the name is the game's test text ("TEST STRING NAME", common.placeholder_name)

One record per game item, its id by the id rule, of the kind `gear`, as `armor` (so a blueprint's link to the
item it makes resolves, and `kind:id` stays unique over both tables: their records are different items). No
fold of finishes: DESIGN-CATALOG section 5 rule 3 gives none for clothing (the lead's ruling, T869), so every
record is an entry of its own in the map `entries`, in the shape of `armor`'s lone records, and each record
names it (`entry`). The four clothing items the game plan page files under its armor group (subgroup
"Clothing") are four of these entries (test_guide_kb_clothing.PageItems).

Stats are armor's (armor.stats_of, imported): a clothing record carries SCItemClothingParams (temperature,
radiation, g-force), often an InventoryContainer (pockets), sometimes SCItemSuitArmorParams or an EVA pack; a
figure is absent when the record lacks its component (R-K5).
"""
from . import common
from . import armor, places_extra, ship_specs
from .armor import attach_def, components, maker_of, put, stats_of
import gameplan_catalog as gc            # noqa: E402  (common put tools/ on the path)

TABLE = 'clothing'
# split_description; the stats and helpers come from armor.py; the maker rule (ship_specs.Makers, as in armor.py:
# T886) decides links.maker
GENERATOR_EXTRA = [gc.__file__, armor.__file__, ship_specs.__file__, places_extra.__file__]
KIND = armor.KIND                                 # 'gear', as armor's records
DECL = {TABLE: {'section': 'gear', 'kinds': {KIND: 'records'},
                'reads': ['EntityClassDefinition with an AttachDef.Type of Char_Clothing_*, Char_Accessory_Eyes or '
                          'Char_Head_Piercings, counted per Type.SubType']}}

TYPE_PREFIX = 'Char_Clothing'
WORN_TYPES = ('Char_Accessory_Eyes', 'Char_Head_Piercings')      # read beside Char_Clothing_* (T879)
INTERNAL_SUBTYPES = ('Medical',)
# the class word by item type; Torso_0 holds shirts and Torso_1 jackets and outfits [inferred from the names, 4.10.3]
CLASS_OF = {'Char_Clothing_Torso_0': 'Shirt', 'Char_Clothing_Torso_1': 'Jacket', 'Char_Clothing_Torso_2': 'Torso layer 2',
            'Char_Clothing_Legs': 'Legs', 'Char_Clothing_Feet': 'Feet', 'Char_Clothing_Hands': 'Hands',
            'Char_Clothing_Hat': 'Hat', 'Char_Clothing_Backpack': 'Backpack',
            'Char_Accessory_Eyes': 'Eyewear', 'Char_Head_Piercings': 'Piercing'}
SUB_OF = {'Shirt': 'Shirts', 'Jacket': 'Jackets and outfits', 'Torso layer 2': 'Other clothing', 'Legs': 'Pants',
          'Feet': 'Footwear', 'Hands': 'Gloves', 'Hat': 'Hats', 'Backpack': 'Backpacks', 'Eyewear': 'Eyewear',
          'Piercing': 'Piercings'}

# armor's descriptions, less the fold's words and the two stats no clothing record carries on 4.10.3 (a helmet's
# atmosphere and a suit's gas tank [game]); R-K6 still fails the run should one appear
FIELDS = dict((k, v) for k, v in armor.FIELDS.items() if k not in ('piece', 'finish', 'stats.atmosphere', 'stats.gas.*'))
FIELDS.update({
    'class': 'the piece by its item type: Shirt (Char_Clothing_Torso_0), Jacket (Torso_1), Torso layer 2, Legs, Feet, '
             'Hands, Hat, Backpack, Eyewear (Char_Accessory_Eyes), Piercing (Char_Head_Piercings)',
    'entry': 'the entry of `entries` that holds this record: the record alone (clothing is not folded)',
})
ENTRY_FIELDS = {
    'id': 'the entry id: the record id (each clothing record is an entry of its own)',
    'name': "the record's own name",
    'sub': 'the subgroup by class: Shirts, Jackets and outfits, Pants, Footwear, Gloves, Hats, Backpacks, Eyewear, '
           'Piercings, Other clothing',
    'pieces': "[{piece, shown, records}]: one piece, the class's word in lower case and as shown, and the one record",
}


def build(ctx):
    src = ctx.src
    census = common.Census()
    makers = ship_specs.Makers(ctx)
    found = {}                      # census key -> [records]
    for it in ctx.items().of_types(lambda t: isinstance(t, str) and (t.startswith(TYPE_PREFIX) or t in WORN_TYPES)):
        found.setdefault('%s.%s' % (it.type, it.sub), []).append(it.rec)
    records, entries = {}, {}
    for key in sorted(found):
        census.db(key, len(found[key]))
        for r in found[key]:
            short_name = common.short(r['name'])
            data = src.record(r, 7) or {}
            comps = components(data)
            ad = attach_def(data)
            loc = ad.get('Localization') or {}
            if 'template' in short_name.lower():
                census.leave_out(key, 'template')
                continue
            if ad.get('SubType') in INTERNAL_SUBTYPES:
                census.leave_out(key, 'internal_part')
                continue
            name = common.name_of(src, loc.get('Name'))
            if name is None:
                census.leave_out(key, 'no_name')
                continue
            if common.placeholder_name(name):
                census.leave_out(key, 'placeholder')
                continue
            rid = common.make_id(short_name)
            if rid in records:
                raise common.ShapeError(r['name'], 'id', 'its id %s is also the id of %s' % (rid, records[rid]['src']['record']))
            guid = r.get('guid') or ''
            if not guid:
                raise common.ShapeError(r['name'], 'guid', 'the record has no GUID')
            cls = CLASS_OF.get(ad['Type'])
            rec = {'id': rid, 'guid': guid, 'kind': KIND, 'name': name}
            put(rec, 'class', cls)
            if ad.get('SubType') in armor.WEIGHTS:
                rec['weight'] = ad['SubType']
            rec['item_type'] = key
            rec['entry'] = rid
            code, maker_name = maker_of(src, ad, makers)
            put(rec, 'maker', code)
            put(rec, 'maker_name', maker_name)
            header, body = gc.split_description(src.label(loc.get('Description')) or '')
            header = {k: common.clean_text(v) for k, v in header.items() if common.valid_text(common.clean_text(v) or '')}
            if header:
                rec['header'] = header
            desc = common.clean_text(body)
            if desc and common.valid_text(desc):
                rec['desc'] = desc
            worn = comps.get('SCItemSuitArmorParams') or {}
            parts = [common.short(p) for p in worn.get('protectedBodyParts') or [] if isinstance(p, str) and p]
            if parts:
                rec['protects'] = parts
            stats = stats_of(src, r['name'], comps, ad)
            if stats:
                rec['stats'] = stats
            if code:
                rec['links'] = {'maker': ['maker:%s' % code]}
            rec['src'] = {'record': r['name'], 'file': r.get('file') or ''}
            records[rid] = rec
            entries[rid] = {'id': rid, 'name': name, 'sub': SUB_OF.get(cls, 'Other clothing'),
                            'pieces': [{'piece': (cls or 'other').lower(), 'shown': cls or 'Other', 'records': [rid]}]}
            census.keep(key)
    ordered = {}
    for rid in sorted(records):          # a fixed key order in every record: the shape a reader sees
        r = records[rid]
        ordered[rid] = {k: r[k] for k in ('id', 'guid', 'kind', 'name', 'class', 'weight', 'item_type', 'entry', 'maker',
                                          'maker_name', 'protects', 'stats', 'header', 'desc', 'links', 'src') if k in r}
    meta = {'census': census.as_meta(), 'fields': dict(FIELDS), 'entry_fields': dict(ENTRY_FIELDS),
            'makers': dict(sorted(makers.counts.items())),
            'generated_by': 'tools/guide.py kb build (do not edit by hand)'}
    entries = dict(sorted(entries.items()))
    check_entries(entries, ordered)
    return {'_meta': meta, 'records': ordered, 'entries': entries}


def check_entries(entries, records):
    """Every record is the one record of its own entry, and every entry's record exists and names it."""
    if set(entries) != set(records):
        lost = sorted(set(records) ^ set(entries))
        raise common.TableError('clothing: records and entries differ: %s' % ', '.join(lost[:5]))
    for eid, e in entries.items():
        recs = [rid for p in e['pieces'] for rid in p['records']]
        if recs != [eid] or records[eid].get('entry') != eid:
            raise common.TableError('clothing: entry %s holds %s, not its own record alone' % (eid, recs))


TABLES = {TABLE: build}
