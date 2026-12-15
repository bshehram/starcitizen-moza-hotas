"""scguide.kb.consumables - the `consumables` table: food, drink, medical items, hacking chips, the oxygen
cap and the MedGel canister, with what each does per micro-SCU, and the med beds' tiers (plan T854, stage
K7; section 4.2's Gear section).

What it reads [game, build 4.10.201.48085, T853's survey and T867's reading]:
  EntityClassDefinition   every record whose AttachDef type is Food.*, Drink.* or FPS_Consumable.*, and
                          Misc.Consumable and Container.Medical (the lead's ruling, 2026-12-15), counted per
                          Type.SubType; left out by `tools.name_and_reason`. Records `records`, kind `gear`.
  ConsumableSubtype       what a content does per micro-SCU (`effectsPerMicroSCU`): every one kept in
                          `subtypes`, keyed by its typeName in the id rule (its record name is a GUID)
  ConsumableType          the six groups of subtypes: every one kept in `consumable_types`
  MedicalItemTierConfig   the med beds' tiers (respawn range, what each heals, drug efficacy), the drug
                          efficacy per medical item type, the MedGel a bed uses: kept in `med_beds`,
                          `drug_efficacy` and `medical_config`
Not read: Bottle.Default (13 records in scitem/flair, each named "Bottle", with no consumable component):
decorations, kept in `misc_items`. So Drink counts 107 records, not the survey's "about 120".

An item's figures, each only where the record holds it (R-K5): the common ones (tools.base_record);
content_uscu, contents (subtype and ratio), effects (each content's effects, with `total` worked out as the
figure per micro-SCU times content_uscu times the ratio), one_shot, reclosable, container; a hacking chip's
charges and chip values; a container's resource (capacity and default contents).
"""
from . import common
from . import tools as it            # the K7 item helpers live in tools.py

TABLE = 'consumables'
WHOLE_TYPES = ('Food', 'Drink', 'FPS_Consumable')
ONE_TYPES = ('Misc.Consumable', 'Container.Medical')
STRUCTS = ('ConsumableSubtype', 'ConsumableType', 'MedicalItemTierConfig')
DECL = {TABLE: {'section': 'gear',
                'kinds': {'gear': 'records'},
                'reads': ['EntityClassDefinition (%s, %s), counted per Type.SubType'
                          % (', '.join(t + '.*' for t in WHOLE_TYPES), ', '.join(ONE_TYPES))] + list(STRUCTS)}}
GENERATOR_EXTRA = (it.__file__,) + tuple(it.GENERATOR_EXTRA)   # tools.py, and the maker rule base_record imports (T886)

EFFECT_FIELDS = {
    'kind': 'status (changes a body stat), buff (adds a buff), gas (adds a gas), health (changes health), '
            'resource (adds a resource)',
    'text': "the effect's own words in English (effectDescription), where the game gives any",
    'stat': 'the body stat a status effect changes (statType: Hunger, Thirst, BloodDrugLevel, ...)',
    'points': 'statPointChange, per micro-SCU',
    'cooldown': 'statCooldownChange, per micro-SCU',
    'buff': 'the buff a buff effect adds (buffType)',
    'duration': "the buff's duration set by this content, buffDurationOverride.durationOverride, seconds [inferred]",
    'value': "the buff's value set by this content, buffValueOverride.valueOverride",
    'gas': "the gas a gas effect adds, the GasParams record's short name in lower case",
    'mass': 'gasMass.Mass, per micro-SCU',
    'health': 'healthChange, per micro-SCU',
    'resource': 'consumableResourceType',
    'amount': 'amount, per micro-SCU',
}
FIELDS = dict(it.BASE_FIELDS)
FIELDS.update(it.RESOURCE_FIELDS)
FIELDS.update({
    'content_uscu': 'how much it holds, SCItemConsumableParams.consumableVolume.microSCU, in micro-SCU',
    'contents[].subtype': 'a content, its id in this table\'s `subtypes` map',
    'contents[].ratio': "that content's ratio as the record gives it",
    'effects[].from': 'the content (an id of `subtypes`) the effect comes from',
    'effects[].total': 'worked out: the figure per micro-SCU (points, health, mass or amount) times content_uscu '
                       'times the content\'s ratio; absent for a buff',
    'one_shot': 'consumed in one go (oneShotConsume)',
    'reclosable': 'can be closed again after opening (canBeReclosed)',
    'container': "what it comes in, the game's tag (containerTypeTag: bottle, can, injection, ...)",
    'charges': "a hacking chip's charges (HackingChipParams.maxCharges)",
    'chip.*': "a chip's values by name (RemovableChipParams.values: Duration, ErrorChance, ...), as the record gives them",
})
FIELDS.update({'effects[].' + k: v for k, v in EFFECT_FIELDS.items()})
OTHER_FIELDS = {
    'subtypes': 'ConsumableSubtype records keyed by typeName in the id rule: guid, type_name, name (consumableName '
                'when the game gives one), effects (each as an item\'s effects[], per micro-SCU), src',
    'consumable_types': 'ConsumableType records keyed by typeName in the id rule: guid, type_name, subtypes (ids), src',
    'med_beds': 'MedicalItemTierConfig.medBedConfigs keyed by tier in lower case: respawn_range (defaultRespawnRange, '
                'as the record gives it), heals (statTypesToHeal), drugs (subtype id to its efficacy)',
    'drug_efficacy': 'MedicalItemTierConfig.drugEfficacyConfig keyed by item type and sub-type: item_type, '
                     'item_subtype, drugs (subtype id to its efficacy), or drug_sets (several such maps, in the '
                     "record's order, where the game gives a list: the healing tools)",
    'efficacy': 'max_dose (maxDose), bdl_multiplier (BDLMultiplier), mins_per_dose_multiplier, value_per_dose_multiplier',
    'medical_config': 'the MedicalItemTierConfig record: guid, drug_types (availableDrugTypes, subtype ids), '
                      'medgel (bedResource and the micro-SCU a T1, T2, T3 surgery and a cloning use), src',
}
EFFECTS = {
    'ConsumableEffectModifyActorStatus': ('status', {'statType': 'stat', 'statPointChange': 'points',
                                                     'statCooldownChange': 'cooldown'}),
    'ConsumableEffectAddBuffEffect': ('buff', {'buffType': 'buff'}),
    'ConsumableEffectGas': ('gas', {}),
    'ConsumableEffectHealth': ('health', {'healthChange': 'health'}),
    'ConsumableEffectResource': ('resource', {'consumableResourceType': 'resource', 'amount': 'amount'}),
}
PER_USCU = ('points', 'health', 'mass', 'amount')


def wanted(key):
    return key.split('.', 1)[0] in WHOLE_TYPES or key in ONE_TYPES


def effect(src, rec, e):
    t = e.get('_type')
    if t not in EFFECTS:
        raise common.ShapeError(rec['name'], 'effectsPerMicroSCU', 'an effect type this table does not know: %s' % t)
    kind, names = EFFECTS[t]
    out = {'kind': kind}
    text = e.get('effectDescription')
    it.put(out, 'text', common.name_of(src, text) if isinstance(text, str) else None)
    for field, key in names.items():
        v = e.get(field)
        it.put(out, key, v if isinstance(v, str) and v else it.num(v))
    if kind == 'buff':
        d, v = e.get('buffDurationOverride'), e.get('buffValueOverride')
        it.put(out, 'duration', it.num(d.get('durationOverride')) if isinstance(d, dict) else None)
        it.put(out, 'value', it.num(v.get('valueOverride')) if isinstance(v, dict) else None)
    if kind == 'gas':
        g = e.get('gasMass') if isinstance(e.get('gasMass'), dict) else {}
        gas = it.ref_name(g.get('Gas'), 'GasParams')
        it.put(out, 'gas', common.make_id(gas) if gas else None)
        it.put(out, 'mass', it.num(g.get('Mass')))
    return out


def efficacy(e):
    out = {}
    for field, key in (('maxDose', 'max_dose'), ('BDLMultiplier', 'bdl_multiplier'),
                       ('minsPerDosageMultiplier', 'mins_per_dose_multiplier'),
                       ('ValuePerDosageMultiplier', 'value_per_dose_multiplier')):
        it.put(out, key, it.num((e or {}).get(field)))
    return out


def drugs(rec, entries, sub_ids, where):
    out = {}
    for d in entries or []:
        if not isinstance(d, dict):
            continue
        sid = sub_ids.get(d.get('consumableSubtype'))
        if sid is None:
            raise common.ShapeError(rec['name'], where, 'names a subtype this table does not hold')
        it.put(out, sid, efficacy(d.get('drugEfficacyForConsumableType')))
    return dict(sorted(out.items()))


def side_tables(ctx, census):
    """subtypes, consumable_types, med_beds, drug_efficacy, medical_config; and {subtype record: id}."""
    src = ctx.src
    for s in STRUCTS:
        census.db(s, ctx.count(s))
    subtypes, sub_ids = {}, {}
    for rec in ctx.by_struct('ConsumableSubtype'):
        d = src.record(rec, 4) or {}
        tn = d.get('typeName')
        if not isinstance(tn, str) or not tn:
            raise common.ShapeError(rec['name'], 'typeName', 'missing')
        sid = common.make_id(tn)
        if sid in subtypes:
            raise common.TableError('%s: two subtypes give the id %s' % (TABLE, sid))
        e = {'guid': rec.get('guid') or '', 'type_name': tn}
        cn = d.get('consumableName')
        it.put(e, 'name', common.name_of(src, cn) if isinstance(cn, str) else None)
        it.put(e, 'effects', [effect(src, rec, x) for x in d.get('effectsPerMicroSCU') or [] if isinstance(x, dict)])
        e['src'] = {'record': rec['name'], 'file': rec.get('file') or ''}
        subtypes[sid] = e
        sub_ids[rec['name']] = sid
        census.keep('ConsumableSubtype')
    types = {}
    for rec in ctx.by_struct('ConsumableType'):
        d = src.record(rec, 2) or {}
        tn = d.get('typeName')
        if not isinstance(tn, str) or not tn:
            raise common.ShapeError(rec['name'], 'typeName', 'missing')
        subs = []
        for s in d.get('subtypes') or []:
            if s is None:
                continue
            if s not in sub_ids:
                raise common.ShapeError(rec['name'], 'subtypes', 'names a subtype this table does not hold')
            subs.append(sub_ids[s])
        e = {'guid': rec.get('guid') or '', 'type_name': tn}
        it.put(e, 'subtypes', subs)
        e['src'] = {'record': rec['name'], 'file': rec.get('file') or ''}
        types[common.make_id(tn)] = e
        census.keep('ConsumableType')
    beds, efficacies, config = {}, {}, {}
    for rec in ctx.by_struct('MedicalItemTierConfig'):
        d = src.record(rec, 8) or {}
        for b in d.get('medBedConfigs') or []:
            if not isinstance(b, dict) or not isinstance(b.get('medBedTier'), str):
                raise common.ShapeError(rec['name'], 'medBedConfigs.medBedTier', 'missing')
            e = {}
            it.put(e, 'respawn_range', it.num(b.get('defaultRespawnRange')))
            it.put(e, 'heals', [s for s in b.get('statTypesToHeal') or [] if isinstance(s, str) and s])
            it.put(e, 'drugs', drugs(rec, b.get('drugEfficacyForConsumableTypes'), sub_ids, 'medBedConfigs.drugs'))
            beds[common.make_id(b['medBedTier'])] = e
        for group in d.get('drugEfficacyConfig') or []:
            if not isinstance(group, dict):
                continue
            itype = group.get('itemType')
            for sub in group.get('drugEfficacyForItemSubType') or []:
                if not isinstance(sub, dict):
                    continue
                isub = sub.get('itemSubType')
                # one DrugEfficacyForItemSubType wrapper (the FPS_Consumable sub-types), or a list of them
                # (WeaponPersonal Gadget and Small, the healing tools): one drug map per wrapper
                inner = sub.get('drugEfficacyForItemSubType')
                wrappers = [inner] if isinstance(inner, dict) else inner if isinstance(inner, list) else None
                if wrappers is None or not all(isinstance(w, dict) for w in wrappers):
                    raise common.ShapeError(rec['name'], 'drugEfficacyConfig.drugEfficacyForItemSubType',
                                            'neither a wrapper nor a list of wrappers')
                sets = [drugs(rec, w.get('drugEfficacyForItemSubType'), sub_ids, 'drugEfficacyConfig')
                        for w in wrappers]
                e = {'item_type': itype, 'item_subtype': isub}
                if len(sets) == 1:
                    e['drugs'] = sets[0]
                else:
                    e['drug_sets'] = sets
                efficacies[common.make_id('%s_%s' % (itype, isub))] = {k: v for k, v in e.items() if v}
        c = {'guid': rec.get('guid') or ''}
        dt = []
        for x in d.get('availableDrugTypes') or []:
            ref = x.get('consumableSubtype') if isinstance(x, dict) else None
            if ref not in sub_ids:
                raise common.ShapeError(rec['name'], 'availableDrugTypes', 'names a subtype this table does not hold')
            dt.append(sub_ids[ref])
        it.put(c, 'drug_types', dt)
        rc = d.get('resourceConsumption') if isinstance(d.get('resourceConsumption'), dict) else {}
        gel = {}
        res = it.ref_name(rc.get('bedResource'), 'ResourceType')
        it.put(gel, 'resource', common.make_id(res) if res else None)
        for field, key in (('resourceAmountForSurgeryT1', 'surgery_t1_uscu'), ('resourceAmountForSurgeryT2', 'surgery_t2_uscu'),
                           ('resourceAmountForSurgeryT3', 'surgery_t3_uscu'), ('resourceAmountForCloning', 'cloning_uscu')):
            v = rc.get(field)
            it.put(gel, key, it.num(v.get('microSCU')) if isinstance(v, dict) else None)
        it.put(c, 'medgel', gel)
        c['src'] = {'record': rec['name'], 'file': rec.get('file') or ''}
        config[common.make_id(rec['name'])] = c
        census.keep('MedicalItemTierConfig')
    return subtypes, types, beds, efficacies, config, sub_ids


def build_record(src, rec, data, name, subtypes, sub_ids):
    r = it.base_record(src, rec, data, name, 'gear')
    c = it.comp(data, 'SCItemConsumableParams')
    if c is not None:
        vol = c.get('consumableVolume')
        uscu = it.num(vol.get('microSCU')) if isinstance(vol, dict) else None
        it.put(r, 'content_uscu', uscu)
        contents, effects = [], []
        for x in c.get('defaultContents') or []:
            if not isinstance(x, dict) or x.get('consumableSubtype') is None:
                continue                  # an empty slot: a null reference holds no content (two noodle records)
            sid = sub_ids.get(x.get('consumableSubtype'))
            if sid is None:
                raise common.ShapeError(rec['name'], 'SCItemConsumableParams.defaultContents',
                                        'names a subtype this table does not hold')
            ratio = it.num(x.get('ratio'))
            part = {'subtype': sid}
            it.put(part, 'ratio', ratio)
            contents.append(part)
            for e in subtypes[sid].get('effects') or []:
                fx = dict(e, **{'from': sid})
                per = next((e[k] for k in PER_USCU if k in e), None)
                if per is not None and uscu is not None and ratio is not None:
                    fx['total'] = round(per * uscu * ratio, 6)
                effects.append(fx)
        it.put(r, 'contents', contents)
        it.put(r, 'effects', effects)
        for field, key in (('oneShotConsume', 'one_shot'), ('canBeReclosed', 'reclosable')):
            if isinstance(c.get(field), bool):
                r[key] = c[field]
        tag = c.get('containerTypeTag')
        it.put(r, 'container', tag if isinstance(tag, str) else None)
    hack = it.comp(data, 'HackingChipParams')
    it.put(r, 'charges', it.num((hack or {}).get('maxCharges')))
    chip = it.comp(data, 'RemovableChipParams')
    vals = {}
    for v in (chip or {}).get('values') or []:
        if isinstance(v, dict) and isinstance(v.get('name'), str) and v['name'] and it.num(v.get('value')) is not None:
            vals[v['name']] = v['value']
    it.put(r, 'chip', vals)
    it.put(r, 'resource', it.resource(data, rec))
    tail = {k: r.pop(k) for k in ('links', 'src') if k in r}
    r.update(tail)
    return r


def build(ctx):
    census = common.Census()
    subtypes, types, beds, efficacies, config, sub_ids = side_tables(ctx, census)
    chosen = it.select(ctx, census, wanted)
    records = it.keep_records(TABLE, [build_record(ctx.src, rec, ctx.src.record(rec, it.FULL_DEPTH), name, subtypes, sub_ids)
                                      for rec, name in chosen])
    sides = {'subtypes': subtypes, 'consumable_types': types, 'med_beds': beds, 'drug_efficacy': efficacies,
             'medical_config': config}
    for part, entries in sides.items():
        it.side_problems(TABLE, part, entries)
    meta = {'census': census.as_meta(), 'fields': FIELDS, 'other_fields': OTHER_FIELDS,
            'not_read': {'Bottle.Default': 'decorations with no consumable component, in scitem/flair: the '
                                           '`misc_items` table holds them; so Drink counts the Drink.* records only'}}
    doc = {'_meta': meta, 'records': records}
    doc.update((k, dict(sorted(v.items()))) for k, v in sides.items())
    return doc


TABLES = {TABLE: build}
