"""scguide.kb.armor - the `armor` table: every armor piece, undersuit and backpack (plan T854, stage K6).

Reads the source's EntityClassDefinition records whose item type (`SAttachableComponentParams.AttachDef.Type`)
starts with `Char_Armor` [game]. Its census counts them per `Type.SubType` pair, as T853's survey does
(`Char_Armor_Helmet.Light`, ...): every such record is kept, or left out by a reason of common.REASONS:

  template      its short name holds the word "template"
  no_name       the English text gives it no name (common.name_of)
  placeholder   it has a name, and the name is the game's test text ("TEST STRING NAME", common.placeholder_name)

One record per game item (its id by the id rule, so a blueprint's link to the item it makes resolves). The
fold of finishes is the table's (plan 4.3 and section 9, "Finishes fold in the table, not the view"): the
rule the game plan page uses today (`gameplan/design/catalog/DESIGN-CATALOG.md` section 5, rule 3, ported
here from `tools/gameplan.py`, which the cutover retires): an armor piece is `<set>_<piece>_<model>_<finish>`
(PIECE_RE, matched on the short name as the game spells it); one entry is one set and model; within a
piece the base is the finish `01_01`, else the shortest name; a flight suit's set keeps the word; any other
record is an entry of its own. Each record names its entry (`entry`), its piece and its finish word; the
map `entries` holds each entry once: its name (the words its pieces' names share, without the piece word),
its subgroup as the page names it, and its pieces in the page's order with their records, base first.

What the page's armor group shows is a subset: it folds only the items a player blueprint makes, so one of
its entries is an entry here with the same set and model (test_guide_kb_armor.PageFold proves the rule
equal on the fixture; the notes of T865 compare the real tables).

Stats, each from its own component and absent when the record lacks the component (R-K5):
  SCItemSuitArmorParams      the damage multipliers of its DamageResistanceMacro, the impact force
                             resistance, and the body parts it protects
  SCItemClothingParams       the temperature range, radiation capacity and scrub rate, g-force resistance
  SCItemInventoryContainerComponentParams   its InventoryContainer's capacity, in micro SCU
  SCItemSuitHelmetParams     the helmet's atmosphere capacity
  SCItemGasTankParams        the mass of each gas in the tank
  SCItemSuitThrusterPackParams              the EVA pack's top speed, without and with boost
  SAttachableComponentParams the item's own volume, in micro SCU

The maker (ruling T876 section 7, the one maker rule of K4b, applied here by T886): `maker` and `links.maker` are
written only for a maker places_extra keeps, or, when the item names a record places_extra leaves out, for the one
kept maker of that record's English name (ship_specs.Makers, which imports places_extra.maker_reason); a GUID, a
reference to no record or a name no kept maker has (or two have) gives no maker. `maker_name` is the named
record's English name, as before. `_meta.makers` counts each case. On 4.10.201.48085 this drops the 2 links to
`fta` and `mis` (records with a placeholder name, ruling T876 section 3).
"""
import re

from . import common, places_extra, ship_specs
import gameplan_catalog as gc            # noqa: E402  (common put tools/ on the path)

TABLE = 'armor'
# split_description decides the header and the prose; the maker rule (ship_specs.Makers) decides links.maker
GENERATOR_EXTRA = [gc.__file__, ship_specs.__file__, places_extra.__file__]
KIND = 'gear'
DECL = {TABLE: {'section': 'gear', 'kinds': {KIND: 'records'},
                'reads': ['EntityClassDefinition with an AttachDef.Type of Char_Armor_*, counted per Type.SubType']}}

TYPE_PREFIX = 'Char_Armor'

# --- the page's fold (DESIGN-CATALOG section 5, rule 3), as tools/gameplan.py has it on 2026-12-15
PIECE_RE = re.compile(r"(?P<set>.+?)_(?P<piece>helmet|core|arms|legs|backpack|undersuit|suit|flightsuit|jacket|pants)"
                      r"_(?P<model>[0-9]{2})_(?P<fin>.+)\Z")
ARMOR_ONLY_PIECES = ('jacket', 'pants')
PIECES = ('helmet', 'core', 'jacket', 'arms', 'legs', 'pants', 'backpack', 'undersuit', 'suit', 'flightsuit')
PIECE_SHOWN = {'jacket': 'Core', 'pants': 'Legs', 'flightsuit': 'Flight suit'}
PIECE_WORD_RE = re.compile(r'\b(?:Helmet|Core|Arms|Legs|Backpack|Undersuit)\b')
WEIGHTS = ('Light', 'Medium', 'Heavy')
CLASS_OF = {'Char_Armor_Helmet': 'Helmet', 'Char_Armor_Torso': 'Core', 'Char_Armor_Arms': 'Arms',
            'Char_Armor_Legs': 'Legs', 'Char_Armor_Backpack': 'Backpack', 'Char_Armor_Undersuit': 'Undersuit'}
RESIST = (('physical', 'PhysicalResistance'), ('energy', 'EnergyResistance'), ('distortion', 'DistortionResistance'),
          ('thermal', 'ThermalResistance'), ('biochemical', 'BiochemicalResistance'), ('stun', 'StunResistance'))

FIELDS = {
    'class': 'the piece by its item type: Helmet, Core (Char_Armor_Torso), Arms, Legs, Backpack, Undersuit',
    'weight': 'Light, Medium or Heavy: the item subtype, when it is one of the three',
    'item_type': "the game's item type and subtype, as Type.SubType",
    'maker': "the maker's code, lower case (its record SCItemManufacturer.<code>); only a maker places_extra keeps, "
             "or the one kept maker of the named record's English name (ship_specs.Makers)",
    'maker_name': "the maker's English name",
    'entry': 'the entry of `entries` this record folds into (its set and model, or the record alone)',
    'piece': 'the piece word of the fold (helmet, core, arms, legs, backpack, undersuit, suit, flightsuit, jacket, pants)',
    'finish': "what the finish's name adds to its piece's base name (absent on the base)",
    'desc': 'the description, its header lines cut off, cleaned',
    'header.*': "the description's header lines as the game writes them ('Damage Reduction': '30%', ...)",
    'protects': 'the body parts the armor protects (SCItemSuitArmorParams.protectedBodyParts, BodyPart.<name>)',
    'stats.damage_macro': 'the DamageResistanceMacro the armor names (its short name)',
    'stats.resist.physical': 'the damage multiplier for physical damage, as the macro gives it: 1 = full damage, 0.7 = 30 % less',
    'stats.resist.energy': 'the damage multiplier for energy damage (as stats.resist.physical)',
    'stats.resist.distortion': 'the damage multiplier for distortion damage (as stats.resist.physical)',
    'stats.resist.thermal': 'the damage multiplier for thermal damage (as stats.resist.physical)',
    'stats.resist.biochemical': 'the damage multiplier for biochemical damage (as stats.resist.physical)',
    'stats.resist.stun': 'the damage multiplier for stun damage (as stats.resist.physical)',
    'stats.impact_force': "the macro's impactForceResistance, as given (a multiplier on impact force [verify])",
    'stats.temp_min': 'the lowest temperature it is rated for, in degrees Celsius (TemperatureResistance.MinResistance)',
    'stats.temp_max': 'the highest temperature it is rated for, in degrees Celsius (TemperatureResistance.MaxResistance)',
    'stats.radiation_capacity': 'RadiationResistance.MaximumRadiationCapacity, as given (the unit is not in the record)',
    'stats.radiation_scrub': 'RadiationResistance.RadiationDissipationRate, as given (per second [verify])',
    'stats.gforce_resist': 'Flight.gForceResistance, as given',
    'stats.storage_uscu': "what it carries: its InventoryContainer's capacity, in micro SCU (1,000,000 = 1 SCU)",
    'stats.volume_uscu': 'the room it takes in an inventory, in micro SCU',
    'stats.atmosphere': "the helmet's atmosphereCapacity, as given (the unit is not in the record)",
    'stats.gas.*': 'the mass of each gas in its tank, by GasParams name, as given (kg [verify])',
    'stats.eva_speed': "the EVA thruster pack's top speed, m/s (DefaultThrustParams MaxLinearVelocity)",
    'stats.eva_speed_boost': "the EVA thruster pack's top speed with boost, m/s",
    'links.maker': "the maker's record, as maker:<code>",
}
ENTRY_FIELDS = {
    'id': 'the entry id: <set>_<model> for a set, the record id for a record that folds alone',
    'name': "the words the base pieces' names share, without the piece word; a lone record's own name",
    'sub': "the page's subgroup: Light / Medium / Heavy armor (the most pieces' weight, a tie to the heavier), "
           'Backpacks, Undersuits and flight suits, Helmets, Other armor',
    'set': 'the set part of the fold (absent for a lone record)',
    'model': 'the model number of the fold (absent for a lone record)',
    'pieces': '[{piece, shown, records}]: each piece in the page order, its word as shown, its records base first',
}


# ------------------------------------------------------------------------------------------ the fold
def armor_match(short_name, item_type=TYPE_PREFIX):
    """{set, piece, model, fin} of an armor record's short name, or None (DESIGN-CATALOG section 5, rule 3)."""
    m = PIECE_RE.match(short_name or '')
    if m is None or (m['piece'] in ARMOR_ONLY_PIECES and not (item_type or '').startswith(TYPE_PREFIX)):
        return None
    d = m.groupdict()
    if d['piece'] == 'flightsuit':
        d['set'] += '_flightsuit'
    return d


def _fold_ws(s):
    return re.sub(r'\s+', ' ', s).strip()


def words_common(names):
    """The words every name starts with and ends with (never cut inside a word)."""
    lists = [n.split() for n in names]
    pre = []
    for ws in zip(*lists):
        if len(set(ws)) != 1:
            break
        pre.append(ws[0])
    suf = []
    for ws in zip(*[list(reversed(x[len(pre):])) for x in lists]):
        if len(set(ws)) != 1:
            break
        suf.insert(0, ws[0])
    return ' '.join(pre + suf)


def set_name(names):
    if len(names) == 1:
        return names[0]
    bare = [_fold_ws(PIECE_WORD_RE.sub(' ', n)) for n in names]
    return words_common(bare) or bare[0] or names[0]


def finish_word(fin, base):
    """What a finish's name adds to its base's: "Brava Helmet Night" of "Brava Helmet" -> "Night"."""
    if fin == base:
        return fin
    if base and base in fin:
        return _fold_ws(fin.replace(base, ' ')) or fin
    a, b = fin.split(), base.split()
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    j = 0
    while j < min(len(a), len(b)) - i and a[-1 - j] == b[-1 - j]:
        j += 1
    return ' '.join(a[i:len(a) - j]) or fin


def armor_sub(items):
    """An entry's subgroup from its base pieces' (type, subtype), as the page's _armor_sub."""
    weights = [s for t, s in items if s in WEIGHTS and t != 'Char_Armor_Backpack']
    if weights:
        return '%s armor' % max(WEIGHTS, key=lambda x: (weights.count(x), WEIGHTS.index(x)))
    types = {t for t, _s in items}
    if types == {'Char_Armor_Backpack'}:
        return 'Backpacks'
    if 'Char_Armor_Undersuit' in types:
        return 'Undersuits and flight suits'
    if types == {'Char_Armor_Helmet'}:
        return 'Helmets'
    if any(t.startswith('Char_Clothing') for t in types):
        return 'Clothing'
    return 'Other armor'


def fold(items):
    """items: {id: {'short', 'name', 'type', 'subtype'}} -> (entries, {id: (entry id, piece, finish word)})."""
    sets, singles = {}, []
    for rid in sorted(items):
        it = items[rid]
        m = armor_match(it['short'], it['type'])
        if m:
            sets.setdefault((m['set'], m['model']), {}).setdefault(m['piece'], []).append((rid, m['fin'] == '01_01'))
        else:
            singles.append(rid)
    entries, of = {}, {}

    def base_of(cands):
        bases = [r for r, b in cands if b]
        return bases[0] if bases else min((r for r, _b in cands), key=lambda r: (len(items[r]['name']), items[r]['name'], r))

    for (set_key, model), pieces in sorted(sets.items()):
        eid = common.make_id('%s_%s' % (set_key, model))
        order = sorted(pieces, key=lambda p: (PIECES.index(p) if p in PIECES else len(PIECES), p))
        out, bases = [], []
        for p in order:
            base = base_of(pieces[p])
            bases.append(base)
            rest = sorted((r for r, _b in pieces[p] if r != base), key=lambda r: (items[r]['name'].casefold(), r))
            out.append({'piece': p, 'shown': PIECE_SHOWN.get(p, p.capitalize()), 'records': [base] + rest})
            of[base] = (eid, p, None)
            for r in rest:
                of[r] = (eid, p, finish_word(items[r]['name'], items[base]['name']))
        entries[eid] = {'id': eid, 'name': set_name([items[r]['name'] for r in bases]),
                        'sub': armor_sub([(items[r]['type'], items[r]['subtype']) for r in bases]),
                        'set': set_key, 'model': model, 'pieces': out}
    for rid in singles:
        if rid in entries:
            raise common.ShapeError(items[rid]['short'], 'entry', 'its id is also the id of the set entry %s' % rid)
        it = items[rid]
        entries[rid] = {'id': rid, 'name': it['name'], 'sub': armor_sub([(it['type'], it['subtype'])]),
                        'pieces': [{'piece': CLASS_OF.get(it['type'], 'other').lower(),
                                    'shown': CLASS_OF.get(it['type'], 'Other'), 'records': [rid]}]}
        of[rid] = (rid, None, None)
    return dict(sorted(entries.items())), of


# ------------------------------------------------------------------------------------------ records
def components(data):
    """{component type: the component} (the first of each type)."""
    out = {}
    for c in (data or {}).get('Components') or []:
        if isinstance(c, dict) and c.get('_type') and c['_type'] not in out:
            out[c['_type']] = c
    return out


def attach_def(data):
    return (components(data).get('SAttachableComponentParams') or {}).get('AttachDef') or {}


def num(v):
    """A figure as the record gives it: an int stays an int, a whole float stays a float; None, bool, text: None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return v


def put(d, key, v):
    if v is not None:
        d[key] = v


def stats_of(src, rec_name, comps, ad):
    s = {}
    armor = comps.get('SCItemSuitArmorParams')
    if armor:
        macro_name = armor.get('damageResistance')
        if isinstance(macro_name, str) and macro_name:
            macro = src.record(macro_name, 4)
            if not isinstance(macro, dict):
                raise common.ShapeError(rec_name, 'SCItemSuitArmorParams.damageResistance',
                                        'the record %s is not in the source' % macro_name)
            put(s, 'damage_macro', common.short(macro_name))
            dr = macro.get('damageResistance') or {}
            resist = {}
            for key, field in RESIST:
                put(resist, key, num((dr.get(field) or {}).get('Multiplier')))
            if resist:
                s['resist'] = resist
            put(s, 'impact_force', num((macro.get('impactForceResistance') or {}).get('impactForceResistance')))
    cloth = comps.get('SCItemClothingParams')
    if cloth:
        t = cloth.get('TemperatureResistance') or {}
        put(s, 'temp_min', num(t.get('MinResistance')))
        put(s, 'temp_max', num(t.get('MaxResistance')))
        r = cloth.get('RadiationResistance') or {}
        put(s, 'radiation_capacity', num(r.get('MaximumRadiationCapacity')))
        put(s, 'radiation_scrub', num(r.get('RadiationDissipationRate')))
        put(s, 'gforce_resist', num((cloth.get('Flight') or {}).get('gForceResistance')))
    inv = comps.get('SCItemInventoryContainerComponentParams')
    if inv and isinstance(inv.get('containerParams'), str) and inv['containerParams']:
        cont = src.record(inv['containerParams'], 4)
        if not isinstance(cont, dict):
            raise common.ShapeError(rec_name, 'SCItemInventoryContainerComponentParams.containerParams',
                                    'the record %s is not in the source' % inv['containerParams'])
        cap = ((cont.get('inventoryType') or {}).get('capacity') or {})
        put(s, 'storage_uscu', num(cap.get('microSCU')))
    put(s, 'volume_uscu', num((ad.get('inventoryOccupancyVolume') or {}).get('microSCU')))
    helmet = comps.get('SCItemSuitHelmetParams')
    if helmet:
        put(s, 'atmosphere', num(helmet.get('atmosphereCapacity')))
    tank = comps.get('SCItemGasTankParams')
    if tank:
        gas = {}
        for g in tank.get('tankComposition') or []:
            if isinstance(g, dict) and isinstance(g.get('Gas'), str) and num(g.get('Mass')) is not None:
                k = common.short(g['Gas'])
                gas[k] = gas.get(k, 0) + g['Mass']
        if gas:
            s['gas'] = gas
    pack = comps.get('SCItemSuitThrusterPackParams')
    if pack:
        v = ((pack.get('DefaultThrustParams') or {}).get('MaxLinearVelocityParams') or {})
        put(s, 'eva_speed', num(v.get('MaxLinearVelocity')))
        put(s, 'eva_speed_boost', num(v.get('MaxLinearVelocityWithBoost')))
    return s


def maker_of(src, ad, makers):
    """(the maker's id to write and link, or None; the named record's English name, or None) of the item's maker.
    The id follows the one maker rule (`makers`, a ship_specs.Makers of the run's source): a maker places_extra
    keeps, else the one kept maker of the record's English name, else none (ruling T876 section 7; T886)."""
    m = ad.get('Manufacturer')
    mk, mk_name = makers.of(m)
    name = None
    if isinstance(m, str) and m:
        d = src.record(m, 3) or {}
        name = common.name_of(src, (d.get('Localization') or {}).get('Name'))
    return (common.make_id(mk) if mk else None), name or mk_name


def build(ctx):
    src = ctx.src
    census = common.Census()
    makers = ship_specs.Makers(ctx)
    found = {}                      # census key -> [records]
    for it in ctx.items().of_types(lambda t: isinstance(t, str) and t.startswith(TYPE_PREFIX)):
        found.setdefault('%s.%s' % (it.type, it.sub), []).append(it.rec)
    records, items = {}, {}
    for key in sorted(found):
        census.db(key, len(found[key]))
        for r in found[key]:
            short_name = common.short(r['name'])
            data = src.record(r, 7) or {}
            comps = components(data)
            ad = attach_def(data)
            loc = ad.get('Localization') or {}
            name = common.name_of(src, loc.get('Name'))
            if 'template' in short_name.lower():
                census.leave_out(key, 'template')
                continue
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
            rec = {'id': rid, 'guid': guid, 'kind': KIND, 'name': name}
            put(rec, 'class', CLASS_OF.get(ad['Type']))
            if ad.get('SubType') in WEIGHTS:
                rec['weight'] = ad['SubType']
            rec['item_type'] = key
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
            armor = comps.get('SCItemSuitArmorParams') or {}
            parts = [common.short(p) for p in armor.get('protectedBodyParts') or [] if isinstance(p, str) and p]
            if parts:
                rec['protects'] = parts
            stats = stats_of(src, r['name'], comps, ad)
            if stats:
                rec['stats'] = stats
            if code:
                rec['links'] = {'maker': ['maker:%s' % code]}
            rec['src'] = {'record': r['name'], 'file': r.get('file') or ''}
            records[rid] = rec
            items[rid] = {'short': short_name, 'name': name, 'type': ad['Type'], 'subtype': ad.get('SubType')}
            census.keep(key)
    entries, of = fold(items)
    for rid, (eid, piece, fin) in of.items():
        records[rid]['entry'] = eid
        put(records[rid], 'piece', piece)
        put(records[rid], 'finish', fin)
    ordered = {}
    for rid in sorted(records):          # a fixed key order in every record: the shape a reader sees
        r = records[rid]
        ordered[rid] = {k: r[k] for k in ('id', 'guid', 'kind', 'name', 'class', 'weight', 'item_type', 'entry', 'piece',
                                          'finish', 'maker', 'maker_name', 'protects', 'stats', 'header', 'desc', 'links',
                                          'src') if k in r}
    meta = {'census': census.as_meta(), 'fields': dict(FIELDS), 'entry_fields': dict(ENTRY_FIELDS),
            'makers': dict(sorted(makers.counts.items())),
            'generated_by': 'tools/guide.py kb build (do not edit by hand)'}
    check_entries(entries, ordered)
    return {'_meta': meta, 'records': ordered, 'entries': entries}


def check_entries(entries, records):
    """The fold holds together: every record in exactly one entry, every entry's records exist and name it."""
    seen = {}
    for eid, e in entries.items():
        for p in e['pieces']:
            for rid in p['records']:
                if rid not in records:
                    raise common.TableError('armor: entry %s names the record %s, which is not in the table' % (eid, rid))
                if rid in seen:
                    raise common.TableError('armor: record %s is in the entries %s and %s' % (rid, seen[rid], eid))
                if records[rid].get('entry') != eid:
                    raise common.TableError('armor: record %s names the entry %s, not %s' % (rid, records[rid].get('entry'), eid))
                seen[rid] = eid
    lost = sorted(set(records) - set(seen))
    if lost:
        raise common.TableError('armor: %d record(s) in no entry: %s' % (len(lost), ', '.join(lost[:5])))


TABLES = {TABLE: build}
