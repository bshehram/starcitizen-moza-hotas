"""scguide.kb.tools - the `tools` table: multi-tools and their heads' tools, the tractor beam, the salvage
and repair tool, the fire extinguisher, rangefinders, flares, FPS mining gadgets, datapads, game pieces,
mobiGlas units, removable chips, deployables and EVA thruster packs (plan T854, stage K7; section 4.2's
Gear section).

What it reads [game, build 4.10.201.48085, T853's survey and T867's reading]: every EntityClassDefinition
whose AttachDef type is one of these, counted in the census by `Type.SubType`:
  WeaponPersonal.Gadget   every one (the lead's ruling, 2026-12-15: `fps_weapons` leaves them out as
                          `other_table`): the multi-tool with each default head, MaxLift, Cambio, APX
                          extinguisher, XDL rangefinder, QuikFlare
  Gadget.*                Gadget.Gadget (the FPS mining gadgets: OptiMax, BoreMax, ...) and Gadget.UNDEFINED
                          (the chess pieces)
  Misc.Gadget             datapads and tablets
  MobiGlas.*              the mobiGlas units
  RemovableChip.*         access, credit and utility chips
  FPS_Deployable.*        the trip mines and timed explosive (none has an English name in 4.10.3)
  Suit.ThrusterPack       the EVA thruster packs (the lead's ruling, 2026-12-15: kept here with their figures)
The helpers in the first part of this file are shared with consumables.py and misc_items.py,
which import them from here (so an edit here moves their `_meta.generator` too).

Who is left out, the first rule that matches deciding (every reason is one of common.REASONS):
  template      the record's own name holds "template"
  placeholder   its display-name key is the game's placeholder key (@LOC_PLACEHOLDER, @LOC_UNINITIALIZED,
                @LOC_EMPTY), or its own name holds test, dummy, debug or placeholder as a word between
                underscores (`test_Gadget`, `grin_multitool_01_energy_placeholder`)
  ai_only       its own name ends in `_AI` (`grin_multitool_01_AI`, the NPC's copy of the multi-tool)
  no_name       global.ini gives it no name (common.name_of); never named from its class
  placeholder   its English name is the game's test text ("TEST STRING NAME"; common.placeholder_name, T879)

A record's figures, each only where the record holds it (a missing figure is absent, never 0, R-K5):
  every record   class, type, maker, size, grade, volume_uscu, card, desc (base_record), health
  a gadget with a weapon component
                 modes: one per SCItemWeaponComponentParams.fireActions entry (a Parallel or Sequence
                 action's inner actions follow it, each with `part_of`): its name, its kind, and every
                 number it gives directly or one level down (`figures`), by the game's field names. The
                 rest of the weapon component (AI, recoil, camera, about 800 figures) is not read.
                 loadout: what each port holds as made (SEntityComponentDefaultLoadoutParams)
  a mining gadget
                 mods: every figure of EntityComponentAttachableModifierParams.modifiers, by field; charges
  a thruster pack
                 eva_speed, eva_speed_boost, legacy_speed (SCItemSuitThrusterPackParams)

The maker (ruling T876 section 7, the one maker rule of K4b, applied here by T886): base_record writes `maker` and
`links.maker` only for a maker places_extra keeps, or, when the item names a record places_extra leaves out, for
the one kept maker of that record's English name; else that name alone as `maker_name`; a GUID or a reference to
no record gives none. The rule is ship_specs.Makers (it imports places_extra.maker_reason), made once per source
read (`makers_of`) and shared by tools, consumables and misc_items, so no table counts its cases in `_meta`.
"""
import re

from . import common, places_extra, ship_specs

GENERATOR_EXTRA = [ship_specs.__file__, places_extra.__file__]   # the maker rule (ship_specs.Makers) decides links.maker

FULL_DEPTH = 8                  # a kept record's stat components, read in full
TEMPLATE_RE = re.compile(r'template', re.I)
PLACEHOLDER_RE = re.compile(r'(^|_)(test|dummy|debug|placeholder)(_|$)', re.I)
AI_RE = re.compile(r'_AI$')
CARD_LINE = re.compile(r'^\s*([A-Z][A-Za-z0-9 ().,/&\-]{0,40}?)\s*:\s*(\S.*?)\s*$')    # 'Rate of Fire: N / A (Beam)'

# the fields every item record of the three tables may carry (beside common.COMMON_FIELDS)
BASE_FIELDS = {
    'class': "what the item is, in the game's words: the shop's display type (SCItemPurchasableParams.displayType), "
             "else the description's 'Item Type' line",
    'type': "the game's item type and sub-type, AttachDef.Type.SubType (WeaponPersonal.Gadget, Food.Bar)",
    'maker': "the maker's code, the SCItemManufacturer record's short name in lower case (links.maker names it); "
             "only a maker places_extra keeps, or the one kept maker of the same English name (ship_specs.Makers)",
    'maker_name': "the maker's English name, written only when no kept maker carries it (the record places_extra "
                  "leaves out, and no kept maker or more than one has that name)",
    'size': 'AttachDef.Size, as the record gives it',
    'grade': 'AttachDef.Grade, as the record gives it',
    'volume_uscu': 'the inventory volume, AttachDef.inventoryOccupancyVolume.microSCU, in micro-SCU (1,000,000 to the SCU)',
    'card.*': "the description's opening 'Key: value' lines, as the game writes them (Item Type, Manufacturer, "
              "Effects, ...): the shop card's text, not read from the stat components",
    'desc': 'the prose of the description, after its Key: value lines',
    'links.maker': 'maker:<code>, the maker record',
}


def comp(data, ctype):
    """The record's first component of one type, or None."""
    for c in (data or {}).get('Components') or []:
        if isinstance(c, dict) and c.get('_type') == ctype:
            return c
    return None


def attach_def(data):
    ad = (comp(data, 'SAttachableComponentParams') or {}).get('AttachDef')
    return ad if isinstance(ad, dict) else None


def type_key(ad):
    return '%s.%s' % (ad.get('Type') or 'UNDEFINED', ad.get('SubType') or 'UNDEFINED')


def num(v):
    """A number, or None for anything else (a boolean is no number)."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def put(out, key, v):
    """Set out[key] = v unless v is a figure the record lacks (None, '', {} or []): R-K5."""
    if v is None or v == '' or v == {} or v == []:
        return
    out[key] = v


def ref_name(v, struct):
    """'Struct.NAME' from a reference the reader returns, else None."""
    return v if isinstance(v, str) and v.startswith(struct + '.') else None


def scan(ctx):
    """[(rec, ad, type key)] of every EntityClassDefinition with an AttachDef, from the run's one item
    index (common.Context.items, read once per run and shared with every extractor; T879)."""
    return [(it.rec, it.ad, type_key(it.ad)) for it in ctx.items().of_types(lambda t: True)]


def name_and_reason(src, rec, ad):
    """(the cleaned English name, None) to keep the record, or (None, the left-out reason)."""
    short = common.short(rec['name'])
    loc = ad.get('Localization') if isinstance(ad.get('Localization'), dict) else {}
    key = loc.get('Name') if isinstance(loc.get('Name'), str) else None
    if TEMPLATE_RE.search(short):
        return None, 'template'
    if common.placeholder_key(key) or PLACEHOLDER_RE.search(short):
        return None, 'placeholder'
    if AI_RE.search(short):
        return None, 'ai_only'
    name = common.name_of(src, key)
    if not name:
        return None, 'no_name'
    return (None, 'placeholder') if common.placeholder_name(name) else (name, None)


def select(ctx, census, wanted):
    """Count every scanned record whose type key `wanted(key)` accepts, keep or leave it out by
    name_and_reason, and return [(rec, name)] of the kept ones in the source's order."""
    counts, chosen = {}, []
    for rec, ad, key in scan(ctx):
        if not wanted(key):
            continue
        counts[key] = counts.get(key, 0) + 1
        name, why = name_and_reason(ctx.src, rec, ad)
        if why:
            census.leave_out(key, why)
        else:
            census.keep(key)
            chosen.append((rec, name))
    for key, n in counts.items():
        census.db(key, n)
    return chosen


def description(src, ad):
    """(card, prose) of the record's description: its 'Key: value' blocks and the prose after them."""
    loc = ad.get('Localization') if isinstance(ad.get('Localization'), dict) else {}
    key = loc.get('Description') if isinstance(loc.get('Description'), str) else None
    if not common.name_of(src, key):
        return {}, ''
    # The opening blocks of 'Key: value' lines, blank lines between blocks allowed. Looser than
    # gameplan_catalog.split_description, whose pattern stops at 'Rate of Fire: N / A (Beam)' and left
    # the tractor beam's second block in its prose (seen on 4.10.201.48085).
    lines = src.label(key).replace('\\n', '\n').split('\n')
    card, i = {}, 0
    while i < len(lines):
        if not lines[i].strip():
            i += 1
            continue
        m = CARD_LINE.match(lines[i])
        if not m:
            break
        card[m.group(1).strip()] = m.group(2)
        i += 1
    card = {k: common.clean_text(v) for k, v in card.items() if common.clean_text(v)}
    return card, common.clean_text('\n'.join(lines[i:]))


_MAKERS = []    # [(source, ship_specs.Makers)]: the maker rule of the source being read


def makers_of(src):
    """The one maker rule (ruling T876 section 7; T886) for `src`: a ship_specs.Makers, made at the first call for a
    source and kept while the run reads that source, so the three tables built on base_record share one."""
    if not _MAKERS or _MAKERS[0][0] is not src:
        _MAKERS[:] = [(src, ship_specs.Makers(common.Context(src, 'live', common.DATA)))]
    return _MAKERS[0][1]


def base_record(src, rec, data, name, kind):
    """The fields every item record has: id, guid, kind, name, class, type, maker, size, grade,
    volume_uscu, card, desc, links.maker, src (each only when the record holds it)."""
    ad = attach_def(data)
    if ad is None:
        raise common.ShapeError(rec['name'], 'SAttachableComponentParams.AttachDef', 'gone on the full read')
    r = {'id': common.make_id(rec['name']), 'guid': rec.get('guid') or '', 'kind': kind, 'name': name}
    card, prose = description(src, ad)
    pur = comp(data, 'SCItemPurchasableParams') or {}
    dt = pur.get('displayType') if isinstance(pur.get('displayType'), str) else None
    label = src.label(dt) if dt else ''
    cls = common.name_of(src, dt) if dt and '\\n' not in label and '\n' not in label else None
    put(r, 'class', cls or card.get('Item Type'))
    r['type'] = type_key(ad)
    links = {}
    mk, mk_name = makers_of(src).of(ad.get('Manufacturer'))     # the one maker rule (ruling T876 section 7)
    if mk:
        r['maker'] = common.make_id(mk)
        links['maker'] = ['maker:' + r['maker']]
    put(r, 'maker_name', mk_name)
    put(r, 'size', num(ad.get('Size')))
    put(r, 'grade', num(ad.get('Grade')))
    vol = ad.get('inventoryOccupancyVolume')
    put(r, 'volume_uscu', num(vol.get('microSCU')) if isinstance(vol, dict) else None)
    put(r, 'card', card)
    put(r, 'desc', prose)
    put(r, 'links', links)
    r['src'] = {'record': rec['name'], 'file': rec.get('file') or ''}
    return r


def resource(data, rec):
    """A ResourceContainer's capacity and default contents: {'capacity_uscu', 'contents': [{resource,
    weight}]}, each part only when the record holds it; None without the component."""
    c = comp(data, 'ResourceContainer')
    if c is None:
        return None
    out = {}
    cap = c.get('capacity')
    put(out, 'capacity_uscu', num(cap.get('microSCU')) if isinstance(cap, dict) else None)
    contents = []
    for e in c.get('defaultComposition') or []:
        if not isinstance(e, dict):
            continue
        res = ref_name(e.get('entry'), 'ResourceType')
        if res is None:
            raise common.ShapeError(rec['name'], 'ResourceContainer.defaultComposition.entry', 'not a ResourceType')
        item = {'resource': common.make_id(res)}
        put(item, 'weight', num(e.get('weight')))
        contents.append(item)
    put(out, 'contents', contents)
    return out or None


RESOURCE_FIELDS = {
    'resource.capacity_uscu': 'what the container holds at most, ResourceContainer.capacity.microSCU, in micro-SCU',
    'resource.contents[].resource': "a resource it holds when made, the ResourceType record's short name in lower "
                                    "case (dashboard/reference/resources.json names resources the same way [verify])",
    'resource.contents[].weight': "that resource's share of the default contents, as the record weighs it",
}


def keep_records(table, built):
    """{id: record} from a list of records, refusing two records with one id (R-K4)."""
    out = {}
    for r in built:
        if r['id'] in out:
            raise common.TableError('%s: two records give the id %s' % (table, r['id']))
        out[r['id']] = r
    return dict(sorted(out.items()))


def side_problems(table, part, entries):
    """R-K5 for a side map (not `records`): no null or empty leaf. Raises TableError."""
    for k, v in entries.items():
        for path, val in common.leaf_paths(v):
            if val is None or val == '':
                raise common.TableError('%s: %s.%s: %s is %s (R-K5)' % (table, part, k, path,
                                                                        'null' if val is None else 'empty'))


# ----------------------------------------------------------------------------------------- tools
TABLE = 'tools'
WHOLE_TYPES = ('Gadget', 'MobiGlas', 'RemovableChip', 'FPS_Deployable')
ONE_TYPES = ('WeaponPersonal.Gadget', 'Misc.Gadget', 'Suit.ThrusterPack')
DECL = {TABLE: {'section': 'gear',
                'kinds': {'gear': 'records'},
                'reads': ['EntityClassDefinition (%s, %s), counted per Type.SubType'
                          % (', '.join(t + '.*' for t in WHOLE_TYPES), ', '.join(ONE_TYPES))]}}

ACTION_PREFIXES = ('SWeaponActionFire', 'SWeaponAction')
ACTION_SUFFIX = 'Params'

FIELDS = dict(BASE_FIELDS)
FIELDS.update({
    'health': 'the hit points of the item itself, SHealthComponentParams.Health',
    'modes[].name': "the fire action's name in English (localisedName), else the record's own name for it",
    'modes[].kind': 'the fire action type without SWeaponAction[Fire]...Params: TractorBeam, SalvageRepair, '
                    'HealingBeam, Extinguisher, Parallel, ...',
    'modes[].part_of': 'the name of the Parallel or Sequence action this one runs inside',
    'modes[].figures.*': "every number the fire action gives directly or one level down (a.b), by the game's field "
                         "name, as the record gives it: forces in newtons, distances in meters, times in seconds, "
                         "rates per second, mSCU in milli-SCU [game field names; units inferred]",
    'loadout.*': 'what a port holds as made: port name to the item record short name in lower case (the id rule; '
                 'magazines and heads are kept in fps_weapons when they have a name)',
    'mods.*': 'a figure of EntityComponentAttachableModifierParams.modifiers, by its field name without "Modifier" '
              '(a mining gadget: resistance, instability, optimalChargeWindowSize, ...), as the record gives it: '
              'percent changes',
    'charges': 'how many uses the gadget has (EntityComponentAttachableModifierParams.charges; -1 = no limit)',
    'eva_speed': "the EVA pack's top speed, m/s (DefaultThrustParams.MaxLinearVelocityParams.MaxLinearVelocity)",
    'eva_speed_boost': "the EVA pack's top speed with boost, m/s (MaxLinearVelocityWithBoost)",
    'legacy_speed': "the pack's LegacyThrustParams.MaxLinearVelocity, m/s, as the record gives it",
})


def wanted(key):
    return key.split('.', 1)[0] in WHOLE_TYPES or key in ONE_TYPES


def action_kind(t):
    t = t or ''
    for p in ACTION_PREFIXES:
        if t.startswith(p):
            t = t[len(p):]
            break
    return t[:-len(ACTION_SUFFIX)] if t.endswith(ACTION_SUFFIX) else t


def figures(action):
    """{path: number} of every number the action gives directly or one level down."""
    out = {}
    for k, v in action.items():
        if k.startswith('_'):
            continue
        if num(v) is not None:
            out[k] = v
        elif isinstance(v, dict):
            for k2, v2 in v.items():
                if not k2.startswith('_') and num(v2) is not None:
                    out['%s.%s' % (k, k2)] = v2
    return dict(sorted(out.items()))


def modes(src, rec, weapon):
    out = []

    def walk(actions, part_of):
        if not isinstance(actions, list):
            raise common.ShapeError(rec['name'], 'SCItemWeaponComponentParams.fireActions', 'not a list')
        for a in actions:
            if not isinstance(a, dict):
                continue
            m = {}
            label = common.name_of(src, a.get('localisedName')) if isinstance(a.get('localisedName'), str) else None
            own = a.get('name') if isinstance(a.get('name'), str) else None
            put(m, 'name', label or own)
            put(m, 'kind', action_kind(a.get('_type')))
            put(m, 'part_of', part_of)
            put(m, 'figures', figures(a))
            out.append(m)
            for v in a.values():          # a wrapper's inner actions: a list of fire actions
                if isinstance(v, list) and v and all(isinstance(x, dict) and str(x.get('_type', '')).startswith(
                        'SWeaponAction') for x in v):
                    walk(v, m.get('name') or m.get('kind'))
    walk(weapon.get('fireActions') or [], None)
    return out


def loadout(data):
    out = {}
    lo = comp(data, 'SEntityComponentDefaultLoadoutParams')
    for e in ((lo or {}).get('loadout') or {}).get('entries') or []:
        if not isinstance(e, dict):
            continue
        port, cls = e.get('itemPortName'), e.get('entityClassName')
        if isinstance(port, str) and port and isinstance(cls, str) and cls:
            out[port] = common.make_id(cls)
    return out


def mods(rec, c):
    out = {}
    for m in c.get('modifiers') or []:
        if not isinstance(m, dict):
            continue
        for group, body in m.items():
            if group.startswith('_') or not isinstance(body, dict):
                continue
            for field, v in body.items():
                if field.startswith('_'):
                    continue
                val = num(v.get('value')) if isinstance(v, dict) else num(v)
                if val is not None:
                    out[field[:-len('Modifier')] if field.endswith('Modifier') else field] = val
    return dict(sorted(out.items()))


def build_record(src, rec, data, name):
    r = base_record(src, rec, data, name, 'gear')
    health = comp(data, 'SHealthComponentParams')
    put(r, 'health', num((health or {}).get('Health')))
    weapon = comp(data, 'SCItemWeaponComponentParams')
    if weapon is not None:
        put(r, 'modes', modes(src, rec, weapon))
    put(r, 'loadout', loadout(data))
    mod = comp(data, 'EntityComponentAttachableModifierParams')
    if mod is not None:
        put(r, 'mods', mods(rec, mod))
        put(r, 'charges', num(mod.get('charges')))
    pack = comp(data, 'SCItemSuitThrusterPackParams')
    if pack is not None:
        v = ((pack.get('DefaultThrustParams') or {}).get('MaxLinearVelocityParams') or {})
        put(r, 'eva_speed', num(v.get('MaxLinearVelocity')))
        put(r, 'eva_speed_boost', num(v.get('MaxLinearVelocityWithBoost')))
        put(r, 'legacy_speed', num((pack.get('LegacyThrustParams') or {}).get('MaxLinearVelocity')))
    # the record keys in the Guide's order: links and src last
    tail = {k: r.pop(k) for k in ('links', 'src') if k in r}
    r.update(tail)
    return r


def build(ctx):
    census = common.Census()
    chosen = select(ctx, census, wanted)
    records = keep_records(TABLE, [build_record(ctx.src, rec, ctx.src.record(rec, FULL_DEPTH), name)
                                      for rec, name in chosen])
    meta = {'census': census.as_meta(), 'fields': FIELDS}
    return {'_meta': meta, 'records': records}


TABLES = {TABLE: build}
