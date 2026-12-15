"""scguide.kb.ship_items - the `ship_components` and `ship_weapons` tables (plan T854, stage K3).

Every ship item of the two groups plan 4.3 names, one record per EntityClassDefinition whose
`SAttachableComponentParams.AttachDef.Type` is one of COMPONENT_TYPES or WEAPON_TYPES. Ship-bound parts
(flight controllers, fuel tanks, intakes, shield controllers) are stage K4's and are not read here.

What a record holds [game, each read from the record itself]:
  - the item's words: `name` (AttachDef.Localization.Name), `desc` (its Description with the header block
    cut off), and from that header (gameplan_catalog.split_description) `grade` (the letter) and `use`
    (the header's Class: Military, Civilian, Stealth, Industrial, Competition);
  - `type` (AttachDef Type.SubType as written), `class` (CLASS_WORDS: this table's word for the Type),
    `size` (AttachDef.Size), `maker` (AttachDef.Manufacturer by the id rule, linked as `maker:<id>`);
  - `stats`: the common figures every item carries (health, distortion, wear, the power and coolant it
    generates or draws, its EM and IR signature, from the record's own components) and the figures of its
    type (SPECS; a weapon's ammunition joined from its AmmoParams record). A figure the record lacks is
    absent, never 0 (R-K5); every stat's unit is the record's own, written in _meta.fields.
  - Mining lasers and modules carry `stats.mining`, made by the dashboard's own rule, ported here
    (`r3`, `pct`, `mining_percents`, `mining_module_entry`, and the laser's part of `read_mining_laser`
    in dashboard/reference/build_reference.py; nothing under scguide/ may import that reader, R-K1), so
    their figures equal `mining.json`'s (R-K7). tools/test_guide_kb_ship_items.py imports both and holds
    them equal; a change to the dashboard's rule fails that test until the port follows it.

Left out, by common.REASONS: a record whose English name is missing or a placeholder (`no_name`); a
record marked a template in its own name (`template`: MASTER_ or a `template` word); one marked a test,
dummy or debug record in its name or kept in a test or dev folder (`placeholder`). AmmoParams records
are joined into the guns and countermeasure launchers that name them, not kept as records, and counted
once, in ship_weapons' census (the lead's ruling, T862): joined into a kept gun or launcher = kept; named
by a personal weapon or a magazine = `other_table` (fps_weapons, named beside the count under
`tables`); the rest = `not_joined`. The census is per Type.SubType, so a patch that adds an item type of these groups shows as a
new census line, never as silence.

A kept gun or launcher whose ammoParamsRecord names no record of the source (5.0 PTU 13441759:
BANU_EnergyRepeater_S2 names a GUID the database does not hold [PTU build, provisional]) is kept, with the
figures its ammunition would give left out (R-K5); the reference is listed in ship_weapons'
`_meta.census.AmmoParams.missing` as {reference: [the kept records that name it]}, written only when one
exists (the lead's ruling, T909). It is no AmmoParams record of the database, so it moves no count.
"""
import re

from . import common
import gameplan_catalog as gc            # noqa: E402  (common put tools/ on the path)


COMPONENTS, WEAPONS = 'ship_components', 'ship_weapons'
KIND = 'ship_item'
ENTITY = 'EntityClassDefinition'
AMMO = 'AmmoParams'

# AttachDef.Type -> the class word a record of it gets (any SubType)
COMPONENT_TYPES = {
    'PowerPlant': 'Power plant', 'Cooler': 'Cooler', 'Shield': 'Shield generator',
    'QuantumDrive': 'Quantum drive', 'JumpDrive': 'Jump drive', 'Radar': 'Radar',
    'QuantumInterdictionGenerator': 'Quantum interdiction generator', 'EMP': 'EMP generator',
    'MissileLauncher': 'Missile rack', 'GroundVehicleMissileLauncher': 'Ground vehicle missile rack',
    'BombLauncher': 'Bomb rack', 'WeaponDefensive': 'Countermeasure launcher', 'Turret': 'Turret',
    'TurretBase': 'Turret', 'UtilityTurret': 'Utility turret', 'LifeSupportGenerator': 'Life support',
}
WEAPON_TYPES = {
    'WeaponGun': 'Gun', 'Missile': 'Missile', 'WeaponMining': 'Mining laser',
    'MiningModifier': 'Mining module', 'SalvageHead': 'Salvage head', 'SalvageModifier': 'Salvage module',
    'TractorBeam': 'Tractor beam', 'TowingBeam': 'Towing beam',
}
SUBTYPE_WORDS = {('WeaponGun', 'Rocket'): 'Rocket pod', ('Missile', 'Torpedo'): 'Torpedo',
                 ('Missile', 'GroundVehicleMissile'): 'Ground vehicle missile', ('Missile', 'Rocket'): 'Rocket',
                 ('SalvageModifier', 'SalvageModifier_TractorBeam'): 'Tractor beam module'}
TABLE_OF = dict([(t, COMPONENTS) for t in COMPONENT_TYPES] + [(t, WEAPONS) for t in WEAPON_TYPES])

TEMPLATE_RE = re.compile(r'(^master_|(^|_)templates?(_|$))', re.I)
PLACEHOLDER_RE = re.compile(r'(^|_)(test|dummy|debug)(_|$)', re.I)
PLACEHOLDER_DIRS = ('/test/', '/dev/')
DAMAGE_TYPES = ('Physical', 'Energy', 'Distortion', 'Thermal', 'Biochemical', 'Stun')
WEAPON_PORT_TYPES = {'WeaponGun', 'WeaponMining', 'TractorBeam', 'TowingBeam', 'SalvageHead', 'Missile',
                     'MissileLauncher', 'Turret', 'TurretBase', 'UtilityTurret', 'WeaponDefensive', 'EMP',
                     'QuantumInterdictionGenerator', 'BombLauncher'}
RACK_PORT_TYPES = {'Missile', 'Bomb'}
JOINS_AMMO = {'WeaponGun', 'WeaponDefensive'}        # the types whose ammunition is joined into the record
FPS_TYPES = {'WeaponPersonal', 'WeaponAttachment'}    # personal weapons and their magazines: fps_weapons (K5)
FPS_TABLE = 'fps_weapons'
RACK_TYPES = {'MissileLauncher', 'GroundVehicleMissileLauncher', 'BombLauncher'}
TURRET_TYPES = {'Turret', 'TurretBase', 'UtilityTurret'}
DEPTH = 10

# ------------------------------------------------------------------------------------- the fields
FIELDS_COMMON = {
    'type': 'AttachDef Type.SubType, as the record writes them',
    'class': "this table's word for the item's AttachDef Type (and SubType where it names a kind of its own)",
    'size': 'AttachDef.Size',
    'grade': "the Grade letter of the description's header block (A best to D)",
    'use': "the Class of the description's header block (Military, Civilian, Stealth, Industrial, Competition)",
    'maker': 'the maker, AttachDef.Manufacturer by the id rule (an SCItemManufacturer record)',
    'desc': "the description's prose, its header block cut off, cleaned as names are",
    'links.maker': "['maker:<id>']: the maker's address (the compile checks that it exists)",
    'stats.health': 'hit points, SHealthComponentParams.Health',
    'stats.distortion_max': 'distortion the item takes before it shuts down, SDistortionParams.Maximum',
    'stats.wear_hours': 'hours of use to full wear, SDegradationParams.accumulators[0].MaxLifetimeHours',
    'stats.power_out': "power the item generates, units a second of resource Power (ItemResourceComponentParams, "
                       "its 'Online' state, else its first)",
    'stats.coolant_out': 'coolant the item generates, units a second of resource Coolant (the same state)',
    'stats.power_draw': 'power the item draws, units a second of resource Power (the same state)',
    'stats.coolant_draw': 'coolant the item draws, units a second of resource Coolant (the same state)',
    'stats.em': "EM signature, signatureParams.EMSignature.nominalSignature (the same state)",
    'stats.ir': "IR signature, signatureParams.IRSignature.nominalSignature (the same state)",
}

# Type -> [(stat, component, path in it, what it is)]; a path that is missing gives no stat
SPECS = {
    'Shield': [
        ('shield_hp', 'SCItemShieldGeneratorParams', 'MaxShieldHealth', 'shield hit points'),
        ('shield_regen', 'SCItemShieldGeneratorParams', 'MaxShieldRegen', 'shield hit points regained a second'),
        ('downed_delay', 'SCItemShieldGeneratorParams', 'DownedRegenDelay', 'seconds before regen after the shield falls'),
        ('damaged_delay', 'SCItemShieldGeneratorParams', 'DamagedRegenDelay', 'seconds before regen after a hit'),
        ('resist_physical', 'SCItemShieldGeneratorParams', 'ShieldResistance[0].Max', 'highest physical resistance (fraction)'),
        ('resist_energy', 'SCItemShieldGeneratorParams', 'ShieldResistance[1].Max', 'highest energy resistance (fraction)'),
        ('resist_distortion', 'SCItemShieldGeneratorParams', 'ShieldResistance[2].Max', 'highest distortion resistance (fraction)'),
        ('absorb_physical', 'SCItemShieldGeneratorParams', 'ShieldAbsorption[0].Max', 'highest physical absorption (fraction)'),
        ('absorb_energy', 'SCItemShieldGeneratorParams', 'ShieldAbsorption[1].Max', 'highest energy absorption (fraction)'),
        ('absorb_distortion', 'SCItemShieldGeneratorParams', 'ShieldAbsorption[2].Max', 'highest distortion absorption (fraction)'),
    ],
    'QuantumDrive': [
        ('qt_speed', 'SCItemQuantumDriveParams', 'params.driveSpeed', 'quantum travel speed, m/s'),
        ('qt_spool', 'SCItemQuantumDriveParams', 'params.spoolUpTime', 'spool-up time, s'),
        ('qt_cooldown', 'SCItemQuantumDriveParams', 'params.cooldownTime', 'cooldown after a jump, s'),
        ('qt_accel_1', 'SCItemQuantumDriveParams', 'params.stageOneAccelRate', 'stage one acceleration, m/s2'),
        ('qt_accel_2', 'SCItemQuantumDriveParams', 'params.stageTwoAccelRate', 'stage two acceleration, m/s2'),
        ('qt_fuel', 'SCItemQuantumDriveParams', 'quantumFuelRequirement', 'quantum fuel requirement, as the record gives it'),
    ],
    'JumpDrive': [
        ('alignment_rate', 'SCItemJumpDriveParams', 'alignmentRate', 'alignment rate, as the record gives it'),
        ('tuning_rate', 'SCItemJumpDriveParams', 'tuningRate', 'tuning rate, as the record gives it'),
        ('fuel_efficiency', 'SCItemJumpDriveParams', 'fuelUsageEfficiencyMultiplier', 'fuel use multiplier'),
    ],
    'Radar': [
        ('ping_cooldown', 'SCItemRadarComponentParams', 'pingProperties.cooldownTime', 'seconds between pings'),
        ('aim_assist_min', 'SCItemRadarComponentParams', 'aimAssist.distanceMinAssignment', 'aim assist, nearest distance, m'),
        ('aim_assist_max', 'SCItemRadarComponentParams', 'aimAssist.distanceMaxAssignment', 'aim assist, farthest distance, m'),
    ],
    'QuantumInterdictionGenerator': [
        ('jam_range', 'SCItemQuantumInterdictionGeneratorParams', 'jammerSettings.jammerRange', 'jammer range, m'),
        ('pulse_charge', 'SCItemQuantumInterdictionGeneratorParams', 'quantumInterdictionPulseSettings.chargeTimeSecs', 'pulse charge time, s'),
        ('pulse_discharge', 'SCItemQuantumInterdictionGeneratorParams', 'quantumInterdictionPulseSettings.dischargeTimeSecs', 'pulse discharge time, s'),
        ('pulse_cooldown', 'SCItemQuantumInterdictionGeneratorParams', 'quantumInterdictionPulseSettings.cooldownTimeSecs', 'pulse cooldown, s'),
        ('pulse_radius', 'SCItemQuantumInterdictionGeneratorParams', 'quantumInterdictionPulseSettings.radiusMeters', 'pulse radius, m'),
    ],
    'EMP': [
        ('emp_charge', 'SCItemEMPParams', 'chargeTime', 'charge time, s'),
        ('emp_damage', 'SCItemEMPParams', 'distortionDamage', 'distortion damage'),
        ('emp_radius', 'SCItemEMPParams', 'empRadius', 'radius, m'),
        ('emp_radius_min', 'SCItemEMPParams', 'minEmpRadius', 'radius of full effect, m'),
        ('emp_cooldown', 'SCItemEMPParams', 'cooldownTime', 'cooldown, s'),
    ],
    'BombLauncher': [('launch_delay', 'SCItemMissileRackParams', 'launchDelay', 'seconds between launches')],
    'MissileLauncher': [('launch_delay', 'SCItemMissileRackParams', 'launchDelay', 'seconds between launches')],
    'GroundVehicleMissileLauncher': [('launch_delay', 'SCItemMissileRackParams', 'launchDelay', 'seconds between launches')],
    'Missile': [
        ('speed', 'SCItemMissileParams', 'GCSParams.linearSpeed', 'speed, m/s'),
        ('tracking', 'SCItemMissileParams', 'targetingParams.trackingSignalType', 'the signature it tracks'),
        ('lock_time', 'SCItemMissileParams', 'targetingParams.lockTime', 'lock time, s'),
        ('lock_range_min', 'SCItemMissileParams', 'targetingParams.lockRangeMin', 'nearest lock, m'),
        ('lock_range_max', 'SCItemMissileParams', 'targetingParams.lockRangeMax', 'farthest lock, m'),
        ('lock_angle', 'SCItemMissileParams', 'targetingParams.lockingAngle', 'locking angle, degrees'),
        ('lifetime', 'SCItemMissileParams', 'maxLifetime', 'flight time, s'),
        ('arm_time', 'SCItemMissileParams', 'armTime', 'arming time, s'),
        ('blast_radius', 'SCItemMissileParams', 'explosionParams.maxRadius', 'blast radius, m'),
    ],
    'SalvageHead': [
        ('material_efficiency', 'SCItemWeaponComponentParams', 'fireActions[0].materialEfficiency', 'material efficiency, as the record gives it'),
        ('ramp_up', 'SCItemWeaponComponentParams', 'fireActions[0].rampUpTime', 'ramp-up time, s'),
    ],
    'TractorBeam': [
        ('force_max', 'SCItemWeaponComponentParams', 'fireActions[0].maxForce', 'greatest force, as the record gives it'),
        ('distance_max', 'SCItemWeaponComponentParams', 'fireActions[0].maxDistance', 'farthest reach, m'),
        ('distance_full', 'SCItemWeaponComponentParams', 'fireActions[0].fullStrengthDistance', 'reach at full strength, m'),
        ('angle_max', 'SCItemWeaponComponentParams', 'fireActions[0].maxAngle', 'widest angle, degrees'),
        ('volume_max', 'SCItemWeaponComponentParams', 'fireActions[0].maxVolume', 'largest volume, as the record gives it'),
    ],
}
SPECS['TowingBeam'] = SPECS['TractorBeam']

FIELDS_TYPED = {
    'stats.ports': 'weapon or missile ports the item holds, SItemPortContainerComponentParams.Ports',
    'stats.port_size': 'the largest MaxSize among those ports',
    'stats.yaw_speed': 'yaw speed, degrees a second (SCItemTurretParams, the yaw joint)',
    'stats.pitch_speed': 'pitch speed, degrees a second (SCItemTurretParams, the pitch joint)',
    'stats.yaw_limits': '[lowest, highest] yaw angle, degrees',
    'stats.pitch_limits': '[lowest, highest] pitch angle, degrees',
    'stats.fire_rate': 'shots a minute of the first fire mode (fireRate; a sequence: its first step)',
    'stats.fire_modes': "the fire modes' names, in the record's order",
    'stats.ammo': 'rounds or charges held, SAmmoContainerComponentParams.maxAmmoCount; absent when the record '
                  'gives 0 (a weapon that draws on power holds none)',
    'stats.ammo_size': 'the ammunition size, AmmoParams.size',
    'stats.projectile_speed': 'projectile speed, m/s, AmmoParams.speed',
    'stats.projectile_lifetime': 'projectile lifetime, s, AmmoParams.lifetime',
    'stats.range': 'range, m: projectile speed times lifetime (worked out, not a field of the record)',
    'stats.damage.*': 'damage of one hit by type (physical, energy, distortion, thermal, biochemical, stun), '
                      'only the types above 0: a missile from explosionParams.damage, a gun from its '
                      "AmmoParams' projectileParams.damage",
    'stats.speed_multiplier': 'salvage speed multiplier (weaponStats.salvageModifier)',
    'stats.radius_multiplier': 'salvage radius multiplier (weaponStats.salvageModifier)',
    'stats.extraction_efficiency': 'salvage extraction efficiency (weaponStats.salvageModifier)',
    'stats.mining.*': "mining figures by the dashboard's rule (build_reference.py, ported), equal to mining.json's: "
                      'a laser: power and extraction (beam damage), throttle_min, slots, and its modifiers in '
                      'percent (resistance, instability, window, rate, filter); a module: kind, seconds and '
                      'charges (active ones), power and extraction (multipliers), the percent modifiers '
                      '(resistance, instability, window, rate, overcharge, shatter) and filter',
}


def fields_for(types):
    out = dict(FIELDS_COMMON)
    for t in types:
        for stat, comp, path, what in SPECS.get(t, ()):
            out['stats.' + stat] = '%s (%s.%s)' % (what, comp, path)
    out.update(FIELDS_TYPED)
    return out


# ------------------------------------------------------------- the dashboard's mining rule, ported
MINING_PCT = (('resistance', 'resistanceModifier'), ('instability', 'laserInstability'),
              ('window', 'optimalChargeWindowSizeModifier'), ('rate', 'optimalChargeWindowRateModifier'),
              ('overcharge', 'catastrophicChargeWindowRateModifier'), ('shatter', 'shatterdamageModifier'))
MODULE_KINDS = {'ActivateOnDemand': 'active', 'ActivateOnAttach': 'passive'}


def r3(x):
    """build_reference.r3: a float32-ish value rounded for output (24.299999 -> 24.3); whole numbers as int."""
    if x is None:
        return None
    v = round(float(x), 3)
    return int(v) if v == int(v) else v


def pct(block, field):
    """build_reference._pct: one percent modifier of a block; 0 when the record leaves it null."""
    v = (block or {}).get(field)
    return r3(v.get('value')) if isinstance(v, dict) and v.get('value') is not None else 0


def mining_percents(block):
    return {key: pct(block, field) for key, field in MINING_PCT}


def mining_module_entry(short, mp):
    """build_reference.mining_module_entry, a ShapeError for an activation method it does not know."""
    method = mp.get('activationMethod')
    if method not in MODULE_KINDS:
        raise common.ShapeError(short, 'activationMethod', 'neither ActivateOnDemand nor ActivateOnAttach: %r' % method)
    mods = [m for m in mp.get('modifiers') or [] if m]
    damage = {}
    for m in mods:
        if m.get('_type') == 'ItemWeaponModifiersParams':
            v = (((m.get('weaponModifier') or {}).get('weaponStats')) or {}).get('damageMultiplier')
            damage[m.get('fireActionIndex')] = 1.0 if v is None else v
    laser = next((m.get('MiningLaserModifier') for m in mods if m.get('MiningLaserModifier')), None)
    filt = next((m.get('filterParams') for m in mods if m.get('filterParams')), None)
    life = next((m['modifierLifetime'].get('lifetime') for m in mods if isinstance(m.get('modifierLifetime'), dict)
                 and m['modifierLifetime'].get('lifetime') is not None), None)
    active = MODULE_KINDS[method] == 'active'
    out = {'record': short, 'kind': MODULE_KINDS[method], 'seconds': r3(life) if active else None,
           'charges': mp.get('charges') if active else None,
           'power': r3(damage.get(0, 1.0)), 'extraction': r3(damage.get(1, 1.0))}
    out.update(mining_percents(laser))
    out['filter'] = pct(filt, 'filterModifier')
    return out


# ------------------------------------------------------------------------------------- helpers
PATH_RE = re.compile(r'([^.\[\]]+)|\[(\d+)\]')


def get(d, path):
    """The value at a dotted path with [n] indexes, or None."""
    for name, idx in PATH_RE.findall(path):
        if idx:
            d = d[int(idx)] if isinstance(d, list) and int(idx) < len(d) else None
        else:
            d = d.get(name) if isinstance(d, dict) else None
        if d is None:
            return None
    return d


def comp(d, t):
    return next((c for c in (d or {}).get('Components') or [] if isinstance(c, dict) and c.get('_type') == t), None)


def num(v):
    """A figure as the output writes it (r3: float noise rounded, whole numbers as int); None when no number."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return r3(v)


def put(stats, key, v):
    if isinstance(v, str):
        v = common.clean_text(v) or None
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        v = num(v)
    elif isinstance(v, (list, dict)):
        v = v or None
    else:
        v = None
    if v is not None:
        stats[key] = v


def attach_def(d):
    return (comp(d, 'SAttachableComponentParams') or {}).get('AttachDef') or {}


def type_key(ad):
    return '%s.%s' % (ad.get('Type'), ad.get('SubType') or '')


def left_out_reason(src, rec, ad):
    """The common.REASONS word a record is left out under, or None when it is kept."""
    name = common.name_of(src, (ad.get('Localization') or {}).get('Name'))
    if name is None:
        return 'no_name'
    short = common.short(rec['name'])
    if TEMPLATE_RE.search(short):
        return 'template'
    path = '/' + (rec.get('file') or '').replace('\\', '/').lower()
    if PLACEHOLDER_RE.search(short) or any(p in path for p in PLACEHOLDER_DIRS) or common.placeholder_name(name):
        return 'placeholder'
    return None


# ------------------------------------------------------------------------------------- the scan
def scan(ctx):
    """([(table, type key, record, AttachDef, ammo ref)] for every entity of the two groups, in the source's
    order; the AmmoParams names that an entity of FPS_TYPES names), from the run's one item index
    (common.Context.items, read once per run and shared with every extractor; T879)."""
    mine, fps = [], set()
    for it in ctx.items().all:
        ad = it.ad or {}
        table = TABLE_OF.get(ad.get('Type'))
        if table:
            mine.append((table, type_key(ad), it.rec, ad, it.ammo))
        elif ad.get('Type') in FPS_TYPES and it.ammo:
            fps.add(it.ammo)
    return mine, fps


# ------------------------------------------------------------------------------------- one item
def resource_stats(stats, d):
    rc = comp(d, 'ItemResourceComponentParams')
    states = [s for s in (rc or {}).get('states') or [] if isinstance(s, dict)]
    state = next((s for s in states if s.get('name') == 'Online'), states[0] if states else None)
    if not state:
        return
    for delta in state.get('deltas') or []:
        for side, word in (('generation', 'out'), ('consumption', 'draw')):
            part = (delta or {}).get(side)
            if isinstance(part, dict) and part.get('resource') in ('Power', 'Coolant'):
                put(stats, '%s_%s' % (part['resource'].lower(), word), get(part, 'resourceAmountPerSecond.units'))
    put(stats, 'em', get(state, 'signatureParams.EMSignature.nominalSignature'))
    put(stats, 'ir', get(state, 'signatureParams.IRSignature.nominalSignature'))


def damage_of(info):
    out = {}
    for t in DAMAGE_TYPES:
        v = num((info or {}).get('Damage' + t))
        if v:
            out[t.lower()] = v
    return out


def port_stats(stats, d, kinds):
    ports = [p for p in (comp(d, 'SItemPortContainerComponentParams') or {}).get('Ports') or [] if isinstance(p, dict)]
    mine = [p for p in ports if any(isinstance(t, dict) and t.get('Type') in kinds for t in p.get('Types') or [])]
    if mine:
        stats['ports'] = len(mine)
        sizes = [num(p.get('MaxSize')) for p in mine if num(p.get('MaxSize')) is not None]
        if sizes:
            stats['port_size'] = max(sizes)


def turret_stats(stats, d):
    tp = comp(d, 'SCItemTurretParams') or {}
    for m in tp.get('movementList') or []:
        for axis in ('yaw', 'pitch'):
            a = (m or {}).get(axis + 'Axis')
            if isinstance(a, dict) and (axis + '_speed') not in stats:
                put(stats, axis + '_speed', a.get('speed'))
                lim = a.get('angleLimits') or {}
                lo, hi = num(lim.get('LowestAngle')), num(lim.get('HighestAngle'))
                if lo is not None and hi is not None:
                    stats[axis + '_limits'] = [lo, hi]


def first_action(fa):
    """A fire action as it fires: a sequence's first step's weapon action, else the action itself."""
    if isinstance(fa, dict) and fa.get('_type') == 'SWeaponActionSequenceParams':
        for s in fa.get('sequenceEntries') or []:
            wa = (s or {}).get('weaponAction')
            if isinstance(wa, dict):
                return wa
    return fa


def gun_stats(stats, src, d):
    w = comp(d, 'SCItemWeaponComponentParams') or {}
    acts = [first_action(fa) for fa in w.get('fireActions') or [] if isinstance(fa, dict)]
    modes = []
    for a in acts:
        if not isinstance(a, dict):
            continue
        name = common.name_of(src, a.get('localisedName')) or common.clean_text(a.get('name') or '') or None
        if name and name not in modes:
            modes.append(name)
    put(stats, 'fire_modes', modes)
    if acts and isinstance(acts[0], dict):
        put(stats, 'fire_rate', acts[0].get('fireRate'))
    ac = comp(d, 'SAmmoContainerComponentParams') or {}
    if num(ac.get('maxAmmoCount')):
        stats['ammo'] = num(ac.get('maxAmmoCount'))
    ref = ac.get('ammoParamsRecord')
    if isinstance(ref, str) and ref:
        # A reference to no record of the source (5.0 PTU 13441759: BANU_EnergyRepeater_S2 names a GUID the
        # database does not hold [PTU build, provisional]) leaves the figures the ammunition gives out (R-K5);
        # the gun is kept, and ammo_census lists the reference (T909, the lead's ruling).
        ammo = (src.record(ref, 6) or {}) if ref in src.by_name else {}
        put(stats, 'ammo_size', ammo.get('size'))
        speed, life = num(ammo.get('speed')), num(ammo.get('lifetime'))
        put(stats, 'projectile_speed', speed)
        put(stats, 'projectile_lifetime', life)
        if speed and life:
            stats['range'] = num(speed * life)
        put(stats, 'damage', damage_of((ammo.get('projectileParams') or {}).get('damage')))


def mining_laser(rec, d):
    """The laser's figures by build_reference.read_mining_laser's rule, from the record in hand."""
    lp = comp(d, 'SEntityComponentMiningLaserParams')
    if lp is None:
        return {}
    fas = [fa for fa in (comp(d, 'SCItemWeaponComponentParams') or {}).get('fireActions') or [] if fa]
    has_extraction = len(fas) >= 2 and fas[1].get('hitType') == 'Extraction'
    beams = [((fa.get('damagePerSecond') or {}).get('DamageEnergy') or 0) for fa in fas[:2]] + [0]
    ports = (comp(d, 'SItemPortContainerComponentParams') or {}).get('Ports') or []
    slots = sum(1 for p in ports if p and any(t and t.get('Type') == 'MiningModifier' for t in p.get('Types') or []))
    pcts = mining_percents(lp.get('miningLaserModifiers'))
    out = {'power': r3(beams[0]) if fas else None, 'extraction': r3(beams[1]) if has_extraction else None,
           'throttle_min': r3(lp.get('throttleMinimum')), 'slots': slots}
    for k in ('resistance', 'instability', 'window', 'rate'):
        out[k] = pcts[k]
    out['filter'] = pct(lp.get('filterParams'), 'filterModifier')
    return {k: v for k, v in out.items() if v is not None}


def mining_module(rec, d):
    mp = comp(d, 'EntityComponentAttachableModifierParams')
    if mp is None:
        return {}
    e = mining_module_entry(rec['name'], mp)
    return {k: v for k, v in e.items() if k != 'record' and v is not None}


def salvage_module(stats, d):
    mp = comp(d, 'EntityComponentAttachableModifierParams') or {}
    for m in mp.get('modifiers') or []:
        sm = get(m, 'weaponModifier.weaponStats.salvageModifier')
        if isinstance(sm, dict):
            put(stats, 'speed_multiplier', sm.get('salvageSpeedMultiplier'))
            put(stats, 'radius_multiplier', sm.get('radiusMultiplier'))
            put(stats, 'extraction_efficiency', sm.get('extractionEfficiency'))
            break


def item(src, rec, ad):
    """One kept record of either table."""
    d = src.record(rec, DEPTH) or {}
    typ, sub = ad.get('Type'), ad.get('SubType') or ''
    loc = ad.get('Localization') or {}
    out = {'id': common.make_id(rec['name']), 'guid': rec.get('guid') or '', 'kind': KIND,
           'class': SUBTYPE_WORDS.get((typ, sub)) or COMPONENT_TYPES.get(typ) or WEAPON_TYPES[typ],
           'type': type_key(ad), 'name': common.name_of(src, loc.get('Name'))}
    size = num(ad.get('Size'))
    if size is not None:
        out['size'] = size
    header, body = gc.split_description(src.label(loc.get('Description')) if loc.get('Description') else '')
    for key, hk in (('grade', 'Grade'), ('use', 'Class')):
        v = common.clean_text(header.get(hk) or '')
        if v and common.valid_text(v):
            out[key] = v
    maker = ad.get('Manufacturer')
    if isinstance(maker, str) and maker.strip():
        mid = common.make_id(maker)
        if mid:
            out['maker'] = mid
            out['links'] = {'maker': ['maker:%s' % mid]}
    stats = {}
    put(stats, 'health', (comp(d, 'SHealthComponentParams') or {}).get('Health'))
    put(stats, 'distortion_max', (comp(d, 'SDistortionParams') or {}).get('Maximum'))
    put(stats, 'wear_hours', get(comp(d, 'SDegradationParams'), 'accumulators[0].MaxLifetimeHours'))
    resource_stats(stats, d)
    for stat, cname, path, _ in SPECS.get(typ, ()):
        put(stats, stat, get(comp(d, cname), path))
    if typ in RACK_TYPES:
        port_stats(stats, d, RACK_PORT_TYPES)
    elif typ in TURRET_TYPES:
        port_stats(stats, d, WEAPON_PORT_TYPES)
        turret_stats(stats, d)
    elif typ in JOINS_AMMO:
        gun_stats(stats, src, d)
    elif typ == 'Missile':
        put(stats, 'damage', damage_of(get(comp(d, 'SCItemMissileParams'), 'explosionParams.damage')))
    elif typ == 'WeaponMining':
        put(stats, 'mining', mining_laser(rec, d))
    elif typ == 'MiningModifier':
        put(stats, 'mining', mining_module(rec, d))
    elif typ == 'SalvageModifier':
        salvage_module(stats, d)
    if stats:
        out['stats'] = stats
    desc = common.clean_text(body)
    if desc and common.valid_text(desc):
        out['desc'] = desc
    out['src'] = {'record': rec['name'], 'file': rec.get('file') or ''}
    return out


# ------------------------------------------------------------------------------------- the tables
def ammo_census(ctx, census, mine, fps):
    """AmmoParams, counted once, in ship_weapons (the lead's ruling, T862): joined into a kept gun or a
    kept countermeasure launcher of either table = kept; else named by a personal weapon or a magazine =
    other_table (fps_weapons); else not_joined (named by nothing kept, or by nothing at all)."""
    names = {r['name'] for r in ctx.by_struct(AMMO)}
    joined = {ref for tbl, tkey, rec, ad, ref in mine
              if ref and ad.get('Type') in JOINS_AMMO and not left_out_reason(ctx.src, rec, ad)}
    kept = names & joined
    other = (names & fps) - kept
    census.db(AMMO, len(names))
    census.keep(AMMO, len(kept))
    if other:
        census.leave_out(AMMO, 'other_table', len(other))
    if len(names) - len(kept) - len(other):
        census.leave_out(AMMO, 'not_joined', len(names) - len(kept) - len(other))


def missing_ammo(ctx, mine):
    """{reference: [record name]}: the ammunition references of the kept guns and countermeasure launchers of
    either table that name no record of the source, each with the kept records that name it (T909)."""
    out = {}
    for tbl, tkey, rec, ad, ref in mine:
        if ref and ad.get('Type') in JOINS_AMMO and ref not in ctx.src.by_name and not left_out_reason(ctx.src, rec, ad):
            out.setdefault(ref, set()).add(rec['name'])
    return {ref: sorted(names) for ref, names in sorted(out.items())}


def build_table(ctx, table, types):
    census = common.Census()
    records = {}
    mine, fps = scan(ctx)
    for tbl, tkey, rec, ad, ref in mine:
        if tbl != table:
            continue
        census.db(tkey, (census.types.get(tkey) or {}).get('db', 0) + 1)
        why = left_out_reason(ctx.src, rec, ad)
        if why:
            census.leave_out(tkey, why)
            continue
        r = item(ctx.src, rec, ad)
        if r['id'] in records:
            raise common.ShapeError(rec['name'], 'id', 'the id %r is also %s' % (r['id'], records[r['id']]['src']['record']))
        records[r['id']] = r
        census.keep(tkey)
    if table == WEAPONS:
        ammo_census(ctx, census, mine, fps)
    meta = {'census': census.as_meta(), 'fields': fields_for(types)}
    if table == WEAPONS and meta['census'].get(AMMO, {}).get('left_out', {}).get('other_table'):
        meta['census'][AMMO]['tables'] = {'other_table': FPS_TABLE}
    if table == WEAPONS:
        missing = missing_ammo(ctx, mine)
        if missing:                         # written only when one exists: a table without one keeps its bytes
            meta['census'][AMMO]['missing'] = missing
    return {'_meta': meta, 'records': dict(sorted(records.items()))}


def build_components(ctx):
    return build_table(ctx, COMPONENTS, COMPONENT_TYPES)


def build_weapons(ctx):
    return build_table(ctx, WEAPONS, WEAPON_TYPES)


DECL = {
    COMPONENTS: {'section': 'ship-items', 'kinds': {KIND: 'records'}, 'reads': [ENTITY]},
    WEAPONS: {'section': 'ship-items', 'kinds': {KIND: 'records'}, 'reads': [ENTITY, AMMO]},
}
TABLES = {COMPONENTS: build_components, WEAPONS: build_weapons}
