"""scguide.kb.fps_weapons - the `fps_weapons` table: personal weapons, their attachments and magazines,
with the ammunition joined in (plan T854, stage K5; section 4.3's row, section 4.2's Gear section).

What it reads [game, build 4.10.201.48085, T853's survey and T864's reading]: every EntityClassDefinition
whose SAttachableComponentParams.AttachDef.Type is WeaponPersonal or WeaponAttachment, counted in the
census by `Type.SubType` (the way T853 counted them: WeaponPersonal.Small, .Medium, .Large, .Knife,
.Gadget, .Grenade, .Weapon, .UNDEFINED; WeaponAttachment.Magazine, .IronSight, .Barrel,
.BottomAttachment, .Utility, .Missile, .FiringMechanism, .PowerArray, .Ventilation). An entity of any
other type is not this table's and is not counted.

Who is left out, and why (the first rule that matches decides; every reason is one of common.REASONS):
  other_table    WeaponPersonal.Gadget: the multi-tool, tractor and medical gadgets are the `tools` table's
                 (K7), the lead's ruling of 2026-12-15; `_meta.other_table` names the table beside the type
  template       the record's own name holds "template"
  placeholder    its name holds "test", "dummy" or "debug" as a word between underscores (the dev
                 folder's `..._test_inf_ammo` copies of real guns)
  internal_part  a WeaponAttachment.FiringMechanism, .PowerArray or .Ventilation, or any WeaponAttachment in
                 a ship folder (`/scitem/ships/`): the parts inside a ship gun, never held by a player
  no_name        global.ini gives it no name (common.name_of); never named from its class
  placeholder    its English name is the game's test text ("TEST STRING NAME"; common.placeholder_name, T879)
The rest are kept, one record each, kind `gear` (plan 4.2), keyed by common.make_id.

A record's figures (each read only where the record holds it: a missing figure is absent, never 0, R-K5):
  every record   class, type, maker, size, grade, volume_uscu, card (the description's "Key: value" lines),
                 desc (the prose after them)
  a weapon       fire_modes (one per SCItemWeaponComponentParams.fireActions entry; a charged or sequence
                 action's inner action is read when the outer one lacks a figure), magazine, ports,
                 attachments (the stock loadout), ammo (joined from the stock magazine's AmmoParams, or the
                 weapon's own SAmmoContainerComponentParams)
  a magazine     capacity, ammo
  an attachment  mods (every figure of modifier.weaponStats that changes something: a ...Multiplier,
                 ...Modifier or ...Scale other than 1, any other number other than 0), zeroing_max_m,
                 zeroing_step_m
Melee damage (SMeleeWeaponComponentParams) and a grenade's blast are not read: their figures sit in other
records this stage did not survey [verify]; such a record carries its common fields only.

AmmoParams (FPS ammunition) is no row of its own: its figures are joined into each magazine and weapon
that names it, and `_meta.ammo_joined` counts the AmmoParams records joined (the lead's ruling: not a
census row). Links (`links.stock_parts`, `links.maker`) are written by the id rule; one to a magazine or an
attachment this table left out is not written (the compile checks every link, plan C1). `links.stock_parts` was
`links.gear` until T886: the link's key is the relation's name, `gear -stock_parts-> gear` in sections.RELATIONS.

The maker (ruling T876 section 7, the one maker rule of K4b, applied here by T886): a record's AttachDef
Manufacturer is judged by ship_specs.Makers, which imports places_extra.maker_reason. The maker is written and
linked only when places_extra keeps that record; else, when the record's English name is the name of exactly one
kept maker, that maker; else its English name alone as `maker_name`; a GUID, a reference to no record or a maker
with no name gives none. `_meta.makers` counts each case. On 4.10.201.48085, 100 records named VOLT (70) or LBCO
(30), two records places_extra leaves out [seen, T882].
"""
import re

from . import common, places_extra, ship_specs

TABLE = 'fps_weapons'
GENERATOR_EXTRA = [ship_specs.__file__, places_extra.__file__]   # the maker rule (ship_specs.Makers) decides links.maker
TYPES = ('WeaponPersonal', 'WeaponAttachment')
DECL = {TABLE: {'section': 'gear', 'kinds': {'gear': 'records'},
                'reads': ['EntityClassDefinition (%s)' % ', '.join(TYPES), 'AmmoParams (joined)']}}
OTHER_TABLE = {'WeaponPersonal.Gadget': 'tools'}
INTERNAL_SUBTYPES = {'FiringMechanism', 'PowerArray', 'Ventilation'}
SHIP_FOLDER = '/scitem/ships/'
TEMPLATE_RE = re.compile(r'template', re.I)
PLACEHOLDER_RE = re.compile(r'(^|_)(test|dummy|debug)(_|$)', re.I)
READ_DEPTH = 9          # a kept record whole: modifier.weaponStats.recoilModifier.aimRecoilModifier.curveRecoil.x
DAMAGE_KINDS = ('Physical', 'Energy', 'Distortion', 'Thermal', 'Biochemical', 'Stun')
SUBTYPE_CLASS = {'Magazine': 'Magazine', 'IronSight': 'Optic', 'Barrel': 'Barrel attachment',
                 'BottomAttachment': 'Underbarrel attachment', 'Utility': 'Utility attachment',
                 'Knife': 'Knife', 'Grenade': 'Grenade', 'Missile': 'Missile'}
ACTION_PREFIX, ACTION_SUFFIX = 'SWeaponActionFire', 'Params'

FIELDS = {
    'class': "what the item is, in the game's words: the shop's display type (SCItemPurchasableParams.displayType), "
             "else the description's 'Item Type' line, else a word for its sub-type (Optic, Magazine, ...)",
    'type': "the game's item type and sub-type, AttachDef.Type.SubType (WeaponPersonal.Medium, WeaponAttachment.IronSight)",
    'maker': "the maker's code, the SCItemManufacturer record's short name in lower case (links.maker names it); "
             "only a maker places_extra keeps, or the one kept maker of the same English name (ship_specs.Makers)",
    'maker_name': "the maker's English name, written only when no kept maker carries it (the record places_extra "
                  "leaves out, and no kept maker or more than one has that name)",
    'size': 'AttachDef.Size, as the record gives it',
    'grade': 'AttachDef.Grade, as the record gives it',
    'volume_uscu': 'the inventory volume, AttachDef.inventoryOccupancyVolume.microSCU, in micro-SCU (1,000,000 to the SCU)',
    'card.*': "the description's opening 'Key: value' lines, as the game writes them (Magazine Size, Rate Of Fire, "
              "Effective Range, Attachments, ...): the shop card's text, not read from the stat components",
    'desc': 'the prose of the description, after its Key: value lines',
    'fire_modes[].name': "the fire mode's name in English (localisedName), else the record's own name for it",
    'fire_modes[].kind': 'the fire action type without SWeaponAction[Fire]...Params: Single, Rapid, Burst, Charged, Beam, '
                         'and the wrappers Sequence, Parallel, DynamicCondition',
    'fire_modes[].inner': "a wrapper's first inner action type (a charged shot's Single, a dynamic condition's "
                          "default Rapid, ...); the mode's figures the wrapper itself lacks are read from it",
    'fire_modes[].inner_count': 'how many actions a wrapper holds, when more than one (a parallel action fires them together)',
    'fire_modes[].rate': 'fireRate as the record gives it (the shop cards give rates in rounds a minute [verify: the unit is not in the record])',
    'fire_modes[].pellets': 'launchParams.pelletCount: projectiles a shot',
    'fire_modes[].ammo_cost': 'launchParams.ammoCost: rounds a shot takes from the magazine',
    'fire_modes[].heat_per_shot': 'heatPerShot, as the record gives it',
    'fire_modes[].wear_per_shot': 'wearPerShot, as the record gives it',
    'fire_modes[].burst': 'shotCount of a burst action: shots a burst',
    'magazine': "the id of the weapon's stock magazine (SCItemWeaponComponentParams.ammoContainerRecord), "
                'when this table keeps that magazine',
    'ports[].port': 'an attachment port of the weapon (SItemPortContainerComponentParams.Ports[].Name); a port '
                    'that names no item type it takes (the hand grab point) is not listed',
    'ports[].takes': 'the attachment sub-types the port takes (Magazine, IronSight, Barrel, BottomAttachment, Utility, ...)',
    'ports[].size_min': "the port's MinSize",
    'ports[].size_max': "the port's MaxSize",
    'attachments.*': 'the stock loadout: port name to the id of the item fitted there (SEntityComponentDefaultLoadoutParams); '
                     'a port the loadout leaves empty is absent',
    'capacity': "a magazine's rounds, SAmmoContainerComponentParams.maxAmmoCount",
    'ammo.record': 'the AmmoParams record the ammunition figures are joined from, as Struct.NAME',
    'ammo.speed_mps': 'projectile speed, AmmoParams.speed, in m/s',
    'ammo.lifetime_s': 'projectile lifetime, AmmoParams.lifetime, in seconds',
    'ammo.range_m': 'speed times lifetime, in m: how far a round flies before it is gone [worked out from the two figures]',
    'ammo.damage.*': 'damage a projectile, by kind (projectileParams.damage.Damage<kind>); only the kinds above 0',
    'ammo.drop_start_m.*': 'distance where damage begins to fall, by kind (damageDropParams.damageDropMinDistance), in m; only above 0',
    'ammo.drop_per_m.*': 'damage lost a meter past that distance, by kind (damageDropParams.damageDropPerMeter); only above 0',
    'ammo.drop_min.*': 'the damage it falls to at most, by kind (damageDropParams.damageDropMinDamage); only above 0',
    'mods.*': "an attachment's effect: every figure of modifier.weaponStats that changes something, keyed by its path "
              'there (recoilModifier.decayMultiplier, aimModifier.zoomScale, pellets, ...): a ...Multiplier, '
              '...Modifier or ...Scale other than 1, any other number other than 0; values as the record gives them',
    'zeroing_max_m': "an optic's longest zeroing range, zeroingParams.maxRange, in m",
    'zeroing_step_m': "an optic's zeroing step, zeroingParams.rangeIncrement, in m",
    'links.maker': 'maker:<code>, the maker record',
    'links.stock_parts': 'gear:<id> of the stock magazine and the stock attachments this table keeps',
}


# ---------------------------------------------------------------------------------------- helpers
def _num(v):
    """A number the record holds (bool is no number), else None."""
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _put(out, key, v):
    """Set out[key] only for a real figure: no None, no empty text, no empty map."""
    if v is None or v == '' or v == {} or v == []:
        return
    out[key] = v


def _comp(data, ctype):
    for c in (data or {}).get('Components') or []:
        if isinstance(c, dict) and c.get('_type') == ctype:
            return c
    return None


def attach_def(data):
    c = _comp(data, 'SAttachableComponentParams')
    ad = (c or {}).get('AttachDef')
    return ad if isinstance(ad, dict) else None


def type_key(ad):
    return '%s.%s' % (ad.get('Type') or 'UNDEFINED', ad.get('SubType') or 'UNDEFINED')


def reason_for(rec, ad, name):
    """The left-out reason of a record of this table's types, or None to keep it."""
    key = type_key(ad)
    short = common.short(rec['name'])
    if key in OTHER_TABLE:
        return 'other_table'
    if TEMPLATE_RE.search(short):
        return 'template'
    if PLACEHOLDER_RE.search(short):
        return 'placeholder'
    if ad.get('Type') == 'WeaponAttachment' and (ad.get('SubType') in INTERNAL_SUBTYPES
                                                  or SHIP_FOLDER in '/' + (rec.get('file') or '').lower()):
        return 'internal_part'
    if name is None:
        return 'no_name'
    if common.placeholder_name(name):
        return 'placeholder'
    return None


def ref_name(v, struct):
    """'Struct.NAME' from a reference the reader returns, else None."""
    if not isinstance(v, str) or not v.startswith(struct + '.'):
        return None
    return v


def nonneutral(value, prefix=''):
    """{path: number} of every leaf that changes something: a ...Multiplier/...Modifier/...Scale other
    than 1, any other number other than 0. Text, booleans and `_type` are not figures."""
    out = {}
    if isinstance(value, dict):
        for k, v in value.items():
            if k.startswith('_'):
                continue
            out.update(nonneutral(v, '%s.%s' % (prefix, k) if prefix else k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            out.update(nonneutral(v, '%s[%d]' % (prefix, i)))
    else:
        n = _num(value)
        if n is not None:
            leaf = re.sub(r'\[\d+\]$', '', prefix.rsplit('.', 1)[-1])
            if leaf in ('x', 'y', 'z') and '.' in prefix:
                leaf = prefix.rsplit('.', 2)[-2]
            neutral = 1 if leaf.endswith(('Multiplier', 'Modifier', 'Scale')) else 0
            if n != neutral:
                out[prefix] = n
    return out


# ---------------------------------------------------------------------------------------- the build
class Reader:
    def __init__(self, ctx):
        self.src = ctx.src
        self.ammo_joined = set()
        self._cache = {}

    def data(self, rec_name, depth=READ_DEPTH):
        key = (rec_name, depth)
        if key not in self._cache:
            rec = self.src.by_name.get(rec_name)
            self._cache[key] = self.src.record(rec, depth) if rec is not None else None
        return self._cache[key]

    def ammo(self, ammo_ref, owner):
        """The joined ammunition block of an AmmoParams record (None when it names none)."""
        name = ref_name(ammo_ref, 'AmmoParams')
        if name is None:
            return None
        d = self.data(name, 6)
        if not isinstance(d, dict):
            return None
        self.ammo_joined.add(name)
        out = {'record': name}
        speed, life = _num(d.get('speed')), _num(d.get('lifetime'))
        _put(out, 'speed_mps', speed)
        _put(out, 'lifetime_s', life)
        if speed is not None and life is not None:
            out['range_m'] = round(speed * life, 3)
        pp = d.get('projectileParams')
        if pp is not None and not isinstance(pp, dict):
            raise common.ShapeError(name, 'projectileParams', 'not a structure')
        pp = pp or {}

        def kinds(block):
            res = {}
            for k in DAMAGE_KINDS:
                n = _num((block or {}).get('Damage' + k)) if isinstance(block, dict) else None
                if n is not None and n > 0:
                    res[k] = n
            return res
        _put(out, 'damage', kinds(pp.get('damage')))
        drop = pp.get('damageDropParams') if isinstance(pp.get('damageDropParams'), dict) else {}
        _put(out, 'drop_start_m', kinds(drop.get('damageDropMinDistance')))
        _put(out, 'drop_per_m', kinds(drop.get('damageDropPerMeter')))
        _put(out, 'drop_min', kinds(drop.get('damageDropMinDamage')))
        return out

    def container_ammo(self, data):
        """(capacity, ammo block) of a record's own SAmmoContainerComponentParams."""
        c = _comp(data, 'SAmmoContainerComponentParams')
        if not c:
            return None, None
        return _num(c.get('maxAmmoCount')), self.ammo(c.get('ammoParamsRecord'), None)


WRAPPER_KEYS = ('weaponAction', 'defaultWeaponAction', 'weaponActions', 'sequenceEntries')


def is_action(v):
    """A weapon action: SWeaponAction...Params (an action's NLPCAudioTriggers struct shares the prefix
    without the suffix, so the suffix is required)."""
    t = str(v.get('_type') or '') if isinstance(v, dict) else ''
    return t.startswith('SWeaponAction') and t.endswith(ACTION_SUFFIX)


def inner_actions(action):
    """The actions a wrapper holds, in the record's order [game, 4.10.3]: a charged action's
    `weaponAction`, a dynamic condition's `defaultWeaponAction`, a parallel action's `weaponActions[]`,
    a sequence's `sequenceEntries[]` (each holding one as `weaponAction`). Only those keys are read."""
    out = []
    for k in WRAPPER_KEYS:
        v = action.get(k)
        for x in (v if isinstance(v, list) else [v]):
            if is_action(x):
                out.append(x)
            elif isinstance(x, dict) and is_action(x.get('weaponAction')):
                out.append(x['weaponAction'])
    return out


def kind_of(action):
    """SWeaponActionFireSingleParams -> Single, SWeaponActionSequenceParams -> Sequence."""
    kind = str(action.get('_type') or '')
    for pre in (ACTION_PREFIX, 'SWeaponAction'):
        if kind.startswith(pre):
            kind = kind[len(pre):]
            break
    return kind[:-len(ACTION_SUFFIX)] if kind.endswith(ACTION_SUFFIX) else kind


def fire_mode(action, rec_name, src, i):
    """One fire mode, or None for an empty entry of the list (the game's files hold 15 [game, 4.10.3])."""
    if action is None:
        return None
    if not is_action(action):
        raise common.ShapeError(rec_name, 'fireActions[%d]' % i, 'not a weapon action')
    out = {}
    label = common.name_of(src, action.get('localisedName')) if isinstance(action.get('localisedName'), str) else None
    own = action.get('name') if isinstance(action.get('name'), str) else None
    inners = inner_actions(action)
    inner = inners[0] if inners else {}
    _put(out, 'name', label or own or (inner.get('name') if isinstance(inner.get('name'), str) else None))
    _put(out, 'kind', kind_of(action))
    if inner:
        _put(out, 'inner', kind_of(inner))
    if len(inners) > 1:
        out['inner_count'] = len(inners)

    def pick(key, holder='action'):
        for a in (action, inner):
            blk = a if holder == 'action' else a.get('launchParams')
            if isinstance(blk, dict):
                n = _num(blk.get(key))
                if n is not None:
                    return n
        return None
    _put(out, 'rate', pick('fireRate'))
    _put(out, 'pellets', pick('pelletCount', 'launch'))
    _put(out, 'ammo_cost', pick('ammoCost', 'launch'))
    _put(out, 'heat_per_shot', pick('heatPerShot'))
    _put(out, 'wear_per_shot', pick('wearPerShot'))
    _put(out, 'burst', pick('shotCount'))
    return out


def build_record(rd, rec, data, ad, name, kept_ids, makers):
    src = rd.src
    rid = common.make_id(rec['name'])
    r = {'id': rid, 'guid': rec.get('guid') or '', 'kind': 'gear', 'name': name}
    desc = common.name_of(src, (ad.get('Localization') or {}).get('Description')) if isinstance(ad.get('Localization'), dict) else None
    card, prose = {}, ''
    if desc:
        raw = src.label((ad.get('Localization') or {}).get('Description'))
        head, body = common.gc.split_description(raw)
        card.update(head)
        while True:                                  # a weapon's second block: Magazine Size, Rate Of Fire, ...
            more, rest = common.gc.split_description(body)
            if not more:
                break
            card.update(more)
            body = rest
        prose = common.clean_text(body)
    card = {k: common.clean_text(v) for k, v in card.items() if common.clean_text(v)}
    pur = _comp(data, 'SCItemPurchasableParams') or {}
    dt = pur.get('displayType') if isinstance(pur.get('displayType'), str) else None
    # a display type whose text has line breaks is a description, not a type word (one record in 4.10.3)
    cls = common.name_of(src, dt) if dt and '\\n' not in src.label(dt) and '\n' not in src.label(dt) else None
    cls = cls or card.get('Item Type') or SUBTYPE_CLASS.get(ad.get('SubType'))
    _put(r, 'class', cls)
    r['type'] = type_key(ad)
    mk, mk_name = makers.of(ad.get('Manufacturer'))     # the one maker rule (ruling T876 section 7)
    links = {}
    if mk:
        r['maker'] = common.make_id(mk)
        links['maker'] = ['maker:' + r['maker']]
    _put(r, 'maker_name', mk_name)
    _put(r, 'size', _num(ad.get('Size')))
    _put(r, 'grade', _num(ad.get('Grade')))
    vol = ad.get('inventoryOccupancyVolume')
    _put(r, 'volume_uscu', _num(vol.get('microSCU')) if isinstance(vol, dict) else None)
    _put(r, 'card', card)
    _put(r, 'desc', prose)
    gear = []

    weapon = _comp(data, 'SCItemWeaponComponentParams')
    if weapon is not None:
        fa = weapon.get('fireActions')
        if fa is not None and not isinstance(fa, list):
            raise common.ShapeError(rec['name'], 'SCItemWeaponComponentParams.fireActions', 'not a list')
        modes = [m for m in (fire_mode(a, rec['name'], src, i) for i, a in enumerate(fa or [])) if m is not None]
        _put(r, 'fire_modes', modes)
        mag = ref_name(weapon.get('ammoContainerRecord'), 'EntityClassDefinition')
        ammo = None
        if mag:
            mid = common.make_id(mag)
            if mid in kept_ids:
                r['magazine'] = mid
                gear.append('gear:' + mid)
            mdata = rd.data(mag)
            if isinstance(mdata, dict):
                ammo = rd.container_ammo(mdata)[1]
        if ammo is None:
            ammo = rd.container_ammo(data)[1]
        _put(r, 'ammo', ammo)
    elif ad.get('SubType') == 'Magazine' or _comp(data, 'SAmmoContainerComponentParams'):
        cap, ammo = rd.container_ammo(data)
        _put(r, 'capacity', cap)
        _put(r, 'ammo', ammo)

    ports = []
    pc = _comp(data, 'SItemPortContainerComponentParams')
    for p in (pc or {}).get('Ports') or []:
        if not isinstance(p, dict) or not isinstance(p.get('Name'), str):
            continue
        port = {'port': p['Name']}
        takes = []
        for t in p.get('Types') or []:
            if isinstance(t, dict):
                takes.extend(s for s in (t.get('SubTypes') or []) if isinstance(s, str) and s)
        if not takes:                                # a port that takes no item (the hand's grab point)
            continue
        port['takes'] = sorted(set(takes))
        _put(port, 'size_min', _num(p.get('MinSize')))
        _put(port, 'size_max', _num(p.get('MaxSize')))
        ports.append(port)
    if weapon is not None:
        _put(r, 'ports', ports)
        lo = (_comp(data, 'SEntityComponentDefaultLoadoutParams') or {}).get('loadout')
        entries = lo.get('entries') if isinstance(lo, dict) else None
        fitted = {}
        for e in entries if isinstance(entries, list) else []:
            if not isinstance(e, dict):
                continue
            port, cls_name = e.get('itemPortName'), e.get('entityClassName')
            if isinstance(port, str) and port and isinstance(cls_name, str) and cls_name:
                iid = common.make_id(cls_name)
                if iid in kept_ids:
                    fitted[port] = iid
                    gear.append('gear:' + iid)
        _put(r, 'attachments', dict(sorted(fitted.items())))

    mod = _comp(data, 'SWeaponModifierComponentParams')
    if mod is not None:
        stats = (mod.get('modifier') or {}).get('weaponStats') if isinstance(mod.get('modifier'), dict) else None
        _put(r, 'mods', dict(sorted(nonneutral(stats).items())) if isinstance(stats, dict) else None)
        z = mod.get('zeroingParams') if isinstance(mod.get('zeroingParams'), dict) else {}
        for key, out in (('maxRange', 'zeroing_max_m'), ('rangeIncrement', 'zeroing_step_m')):
            n = _num(z.get(key))
            if n is not None and n > 0:
                r[out] = n

    if gear:
        links['stock_parts'] = sorted(set(gear))
    _put(r, 'links', links)
    r['src'] = {'record': rec['name'], 'file': rec.get('file') or ''}
    return r


def build(ctx):
    src = ctx.src
    census = common.Census()
    counts, chosen = {}, []
    for it in ctx.items().of_types(lambda t: t in TYPES):
        rec, ad = it.rec, it.ad
        key = type_key(ad)
        counts[key] = counts.get(key, 0) + 1
        loc = ad.get('Localization') if isinstance(ad.get('Localization'), dict) else {}
        name = common.name_of(src, loc.get('Name')) if isinstance(loc.get('Name'), str) else None
        why = reason_for(rec, ad, name)
        if why:
            census.leave_out(key, why)
        else:
            census.keep(key)
            chosen.append((rec, name))
    for key, n in counts.items():
        census.db(key, n)
    kept_ids = {common.make_id(rec['name']) for rec, _ in chosen}
    rd = Reader(ctx)
    makers = ship_specs.Makers(ctx)
    records = {}
    for rec, name in chosen:
        data = rd.data(rec['name'])
        ad = attach_def(data)
        if ad is None:
            raise common.ShapeError(rec['name'], 'SAttachableComponentParams.AttachDef', 'gone on the full read')
        r = build_record(rd, rec, data, ad, name, kept_ids, makers)
        if r['id'] in records:
            raise common.TableError('%s: two records give the id %s' % (TABLE, r['id']))
        records[r['id']] = r
    other = {k: OTHER_TABLE[k] for k in sorted(counts) if k in OTHER_TABLE}
    meta = {'census': census.as_meta(), 'fields': FIELDS, 'ammo_joined': len(rd.ammo_joined),
            'makers': dict(sorted(makers.counts.items()))}
    if other:
        meta['other_table'] = other
    return {'_meta': meta, 'records': dict(sorted(records.items()))}


TABLES = {TABLE: build}
