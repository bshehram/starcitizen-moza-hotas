"""SC Guide: the pages of ship_components, ship_weapons, fps_weapons, armor, clothing, tools and consumables (plan T854 stage C3 part A, second half).

Each table's page is declared here with `display.decl(...)` in the form display.py uses, and the table is taken
out of `display.PENDING` (`D.PENDING.discard('<table>')`) once its declaration passes the R-C8 check on the real
tables. display.py imports this module at its end.

Two custom blocks are made here, both tables of field and value:
  card <path>   the Key: value lines the game prints on an item's card (`card.*`, `header.*`, `chip.*`): the key
                as the game spells it, the value as it gives it, in the record's order
  mods          a personal weapon attachment's modifiers (`mods`, nested): each leaf named by its path in
                words ("Recoil · aim recoil · decay multiplier"), the figure as the record gives it
Units are the ones `_meta.fields` gives; a figure whose unit the record does not state has none.
"""
import re

from scguide import display as D

CAMEL = re.compile(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])')


def words(key):
    """'pitchMaxDegreesModifier' -> 'pitch max degrees'; 'damageMultiplier' -> 'damage multiplier'."""
    w = CAMEL.sub(' ', str(key)).replace('_', ' ').lower().split()
    if len(w) > 1 and w[-1] == 'modifier':
        w = w[:-1]
    return ' '.join(w)


def path_words(path):
    """'recoilModifier.aimRecoilModifier.decayMultiplier' -> 'Recoil · aim recoil · decay multiplier'."""
    s = ' · '.join(words(p) for p in path.split('.'))
    return s[:1].upper() + s[1:]


def leaves(v, p=''):
    """[(dotted path, value)] of every leaf under a dict, in the record's order."""
    if isinstance(v, dict):
        out = []
        for k, x in v.items():
            out.extend(leaves(x, (p + '.' if p else '') + str(k)))
        return out
    return [(p, v)]


def field_table(cap, head, rows):
    rows = [r for r in rows if r[1] is not None]
    if not rows:
        return None
    vals = [r[1] for r in rows if isinstance(r[1], str)]
    num = bool(vals) and all(re.fullmatch(r'[-+]?[0-9][0-9,]*(\.[0-9]+)?', v) for v in vals)
    out = {'b': 'table', 'cap': cap, 'head': list(head), 'align': ['l', 'r' if num else 'l'], 'rows': rows}
    if len(rows) > D.FOLD:
        out['fold'] = D.FOLD
    return out


def card_block(name, path, cap):
    """Register the custom block `name`: the map at `path` (the game's card lines) as a table of field and value."""
    def make(table, node, ctx):
        m = D.value_at(node.data, path)
        if not isinstance(m, dict):
            return None
        return field_table(cap, ('Field', 'Value'), [[str(k), D.fmt(v)] for k, v in leaves(m)])
    D.CUSTOM[name] = make
    D.CUSTOM_PATHS[name] = KEYS_OF[path]


def mods_block(table, node, ctx):
    m = D.value_at(node.data, 'mods')
    if not isinstance(m, dict):
        return None
    return field_table('Modifiers', ('Modifier', 'Value'), [[path_words(k), D.fmt(v)] for k, v in leaves(m)])


def modes_block(table, node, ctx):
    """A tool's fire actions (`modes[]`): one table per action, captioned by its name and kind (and the action it
    runs inside), its raw figures (`figures`, the keys of MODES_KEYS) each named by its path in words, as the record
    gives them."""
    out = []
    for m in D.value_at(node.data, 'modes') if isinstance(D.value_at(node.data, 'modes'), list) else []:
        if not isinstance(m, dict):
            continue
        cap = 'Action: %s' % (m.get('name') or '?')
        if m.get('kind'):
            cap += ' (%s)' % words(m['kind'])
        if m.get('part_of'):
            cap += ', inside %s' % m['part_of']
        figs = m.get('figures') if isinstance(m.get('figures'), dict) else {}
        blk = field_table(cap, ('Figure', 'Value'), [[path_words(k), D.fmt(v)] for k, v in leaves(figs)])
        if blk is None:
            blk = {'b': 'text', 'cap': cap, 'paras': ['The record gives no figures for this action.']}
        out.append(blk)
    return out or None


D.CUSTOM['items_modes'] = modes_block

def port_block(name, path, cap):
    """Register the custom block `name`: the map port -> item id at `path` as a table of port and part, the part a
    link when the item is a record of the guide (kind gear), else its id as the record gives it."""
    def make(table, node, ctx):
        m = D.value_at(node.data, path)
        if not isinstance(m, dict):
            return None
        rows = []
        for port, item in m.items():
            cell = D.link_cell('gear:' + item, ctx.name) if isinstance(item, str) else D.fmt(item)
            rows.append([str(port), cell if isinstance(cell, list) else D.fmt(item)])
        return field_table(cap, ('Port', 'Part'), rows)
    D.CUSTOM[name] = make
    D.CUSTOM_PATHS[name] = (path + '.*',)


def set_block(table, node, ctx):
    """display.set_pieces, left out when the entry is this record alone with no finish (every clothing record,
    and an armor piece of no set): a table naming only the page's own record says nothing."""
    ent = ctx.entries.get(node.id)
    pieces = (ent[1].get('pieces') or []) if ent else []
    if len(pieces) == 1 and (pieces[0].get('records') or []) == [node.id]:
        return None
    return D.set_pieces(table, node, ctx)


D.CUSTOM['items_set'] = set_block
D.CUSTOM_PATHS['items_set'] = ()

# The leaf keys each generic block reads, one per line, as the 4.10.3 tables and the compile fixture hold them
# (T899, review T897 F1: no `.**`, so a key a patch adds fails the build by name until it is listed here; these
# blocks then show it, named by its key as the game spells it). A key holding a list of records is never one.
def keys(base, text):
    return tuple('%s.%s' % (base, k) for k in text.strip('\n').split('\n') if k)


CARD_KEYS = keys('card', """
Additional Burst Shots
Aim Recoil
Aim Time
Ammo Consumption
Attachment Point
Attachments
Audible Range
Battery
Battery Size
Canister Size
Capacity
Charge Time
Class
Cluster Modifier
Damage
Effect
Effective Range
Effects
Fire Rate
Full Range
HEI
Heat
Horizontal Aim Recoil
Instability
Item Type
Laser Instability
Magazine
Magazine Size
Magnification
Manufacturer
Max. Effective
NDR
Optimal Charge Window Rate
Optimal Charge Window Size
Parallax
Pellets
Projectile Speed
RECALL NOTICE
Rate Of Fire
Rate of Fire
Recoil Smoothness
Recoil Stability
Recoil Time
Resistance
Size
Spread
Spread Max
Spread Min
Spread Per Shot
Type
Vertical Aim Recoil
Visual Recoil
Warning
Zoom
""")

HEADER_KEYS = keys('header', """
Backpack Compatibility
Backpacks
Carry Capacity
Carrying Capacity
Core Compatability
Core Compatibility
Damage Reduction
Item Type
Radiation Protection
Radiation Scrub Rate
Temp. Rating
""")

CHIP_KEYS = keys('chip', """
Duration
ErrorChance
""")

MODS_KEYS = keys('mods', """
aimModifier.secondZoomScale
aimModifier.zoomScale
aimModifier.zoomTimeScale
ammoCostMultiplier
burstShots
chargeTimeMultiplier
clusterFactor
damageMultiplier
fireRateMultiplier
heatGenerationMultiplier
laserInstability
optimalChargeWindowRate
optimalChargeWindowSize
pellets
projectileSpeedMultiplier
recoilModifier.aimRecoilModifier.curveRecoil.maxLimitsModifier.x
recoilModifier.aimRecoilModifier.curveRecoil.maxLimitsModifier.y
recoilModifier.aimRecoilModifier.curveRecoil.minLimitsModifier.x
recoilModifier.aimRecoilModifier.curveRecoil.minLimitsModifier.y
recoilModifier.aimRecoilModifier.curveRecoil.noiseCurvesModifier.pitchNoiseMaxValueModifier
recoilModifier.aimRecoilModifier.curveRecoil.noiseCurvesModifier.rollNoiseMaxValueModifier
recoilModifier.aimRecoilModifier.curveRecoil.noiseCurvesModifier.yawNoiseMaxValueModifier
recoilModifier.aimRecoilModifier.curveRecoil.pitchMaxDegreesModifier
recoilModifier.aimRecoilModifier.curveRecoil.rollMaxDegreesModifier
recoilModifier.aimRecoilModifier.curveRecoil.yawMaxDegreesModifier
recoilModifier.aimRecoilModifier.decayMultiplier
recoilModifier.aimRecoilModifier.endDecayMultiplier
recoilModifier.aimRecoilModifier.maxMultiplier.x
recoilModifier.aimRecoilModifier.maxMultiplier.y
recoilModifier.aimRecoilModifier.randomPitchMultiplier
recoilModifier.aimRecoilModifier.randomYawMultiplier
recoilModifier.aimRecoilModifier.shotKickFirstMultiplier.x
recoilModifier.aimRecoilModifier.shotKickFirstMultiplier.y
recoilModifier.aimRecoilModifier.shotKickMultiplier.x
recoilModifier.aimRecoilModifier.shotKickMultiplier.y
recoilModifier.angleRecoilStrengthMultiplier
recoilModifier.animatedRecoilMultiplier
recoilModifier.curveRecoil.positionModifiers.maxLimitsModifier.x
recoilModifier.curveRecoil.positionModifiers.maxLimitsModifier.z
recoilModifier.curveRecoil.positionModifiers.minLimitsModifier.x
recoilModifier.curveRecoil.positionModifiers.minLimitsModifier.z
recoilModifier.curveRecoil.positionModifiers.noiseModifier.xNoiseModifier
recoilModifier.curveRecoil.positionModifiers.noiseModifier.yNoiseModifier
recoilModifier.curveRecoil.positionModifiers.noiseModifier.zNoiseModifier
recoilModifier.curveRecoil.positionModifiers.xMaxValueModifier
recoilModifier.curveRecoil.positionModifiers.yMaxValueModifier
recoilModifier.curveRecoil.positionModifiers.zMaxValueModifier
recoilModifier.curveRecoil.recoilTimeModifier
recoilModifier.curveRecoil.rotationModifiers.noiseModifier.xNoiseModifier
recoilModifier.curveRecoil.rotationModifiers.noiseModifier.yNoiseModifier
recoilModifier.curveRecoil.rotationModifiers.noiseModifier.zNoiseModifier
recoilModifier.curveRecoil.rotationModifiers.xMaxValueModifier
recoilModifier.curveRecoil.rotationModifiers.yMaxValueModifier
recoilModifier.curveRecoil.rotationModifiers.zMaxValueModifier
recoilModifier.curveRecoilHead.positionModifier.noiseModifier.x
recoilModifier.curveRecoilHead.positionModifier.noiseModifier.y
recoilModifier.curveRecoilHead.positionModifier.noiseModifier.z
recoilModifier.curveRecoilHead.positionModifier.offsetModifier.x
recoilModifier.curveRecoilHead.positionModifier.offsetModifier.y
recoilModifier.curveRecoilHead.positionModifier.offsetModifier.z
recoilModifier.curveRecoilHead.rotationModifier.noiseModifier.x
recoilModifier.curveRecoilHead.rotationModifier.noiseModifier.y
recoilModifier.curveRecoilHead.rotationModifier.noiseModifier.z
recoilModifier.curveRecoilHead.rotationModifier.offsetModifier.x
recoilModifier.curveRecoilHead.rotationModifier.offsetModifier.y
recoilModifier.curveRecoilHead.rotationModifier.offsetModifier.z
recoilModifier.decayMultiplier
recoilModifier.endDecayMultiplier
recoilModifier.fireRecoilStrengthFirstMultiplier
recoilModifier.fireRecoilStrengthMultiplier
recoilModifier.fireRecoilTimeMultiplier
recoilModifier.frontalOscillationDecayMultiplier
recoilModifier.frontalOscillationRandomnessMultiplier
recoilModifier.frontalOscillationRotationMultiplier
recoilModifier.frontalOscillationStrengthMultiplier
recoilModifier.headRotationMultiplier.x
recoilModifier.headRotationMultiplier.y
recoilModifier.headRotationMultiplier.z
recoilModifier.randomnessBackPushMultiplier
recoilModifier.randomnessMultiplier
resistance
salvageModifier.extractionEfficiency
soundRadiusMultiplier
spreadModifier.additiveModifier
spreadModifier.attackMultiplier
spreadModifier.decayMultiplier
spreadModifier.firstAttackMultiplier
spreadModifier.maxMultiplier
spreadModifier.minMultiplier
""")

MODES_KEYS = keys('modes[].figures', """
additionalForceDuringZeroGHandholding
aimFireDetectionRadius
aimFireDetectionTemperature
aimPointThicknessDamageThreshold
ammoPerMSCU
ammoPerSecond
attachDetachParams.aimRigDistance
attachDetachParams.attachHoloDefaultRange
attachDetachParams.attachHoloRangeModifier
attachDetachParams.boxBufferZoneMultiplier
attachDetachParams.boxBufferZoneRayCastLength
attachDetachParams.detachAccelerationPopAmount
attachDetachParams.detachAimRange
attachDetachParams.holoPreviewScrollValue
attachDetachParams.itemPortDetachForceModifier
attachDetachParams.maxThrowForce
attachDetachParams.minThrowForce
attachDetachParams.noTetherBreakingDistanceMultiplier
attachDetachParams.releaseDistanceCargoAttachment
attachDetachParams.releaseDistancePlacement
attachDetachParams.throwChargeTime
attachDetachParams.visionFieldMultiplier
audioLoopTimeBetweenFirstShots
autoDosageTargetBDLModifier
batteryDrainPerSec
beamStrengthValueParams.inactive
beamStrengthValueParams.stable
beamStrengthValues.beamEffectBlendCoeff
beamStrengthValues.beamEffectBlendRange
beamStrengthValues.breaking
beamStrengthValues.impactControllingTarget
beamStrengthValues.impactGrapple
beamStrengthValues.impactInvalidTarget
beamStrengthValues.impactSizeScale
beamStrengthValues.noTarget
beamStrengthValues.stable
beamStrengthValues.unstable
chargeDownTime
chargeUpTime
coneAngle
damageMapValues.damageMapMultiplier
damageMapValues.visualHitRadius
damagePerSecond.DamageBiochemical
damagePerSecond.DamageDistortion
damagePerSecond.DamageEnergy
damagePerSecond.DamagePhysical
damagePerSecond.DamageStun
damagePerSecond.DamageThermal
damageThreshold
endDamageScales.w
endDamageScales.x
endDamageScales.y
endDamageScales.z
extinguishStrength
extinguishStrengthFalloffDistance
extinguishingRange
fireDetectionIntervalTime
fireDetectionRange
fireRate
fullDamageRange
fullStrengthDistance
glowParams.idleGlow
glowParams.inactiveGlow
glowParams.stableGlow
glowParams.unstableGlow
grappleParams.coastSpeed
grappleParams.lookOrientationInfluenceFactor
grappleParams.maxSpeed
grappleParams.negativeAccelerationLimit
grappleParams.positiveAccelerationLimit
healingBreakTime
healthToAmmoRatio
heatCostPerSecond
heatPerSecond
heatPerShot
hitRadius
impactEffect.distanceFromImpactPoint
inputParams.distanceAccelerationFactor
inputParams.distanceAccelerationTimePeriod
inputParams.distanceChangePerAction
launchParams.ammoCost
launchParams.damageMultiplier
launchParams.heatCost
launchParams.pelletCount
launchParams.soundRadius
mSCUPerSec
materialEfficiency
materialGatheringGracePeriod
maxAimRadius
maxAngle
maxDamageMapRepairRate
maxDistance
maxDoseForAutoAdjustment
maxEnergyDraw
maxForce
maxHealthRepairRate
maxPlayerLookRotationScale
maxRadius
maxRangeExtinguishStrength
maxRepairRatio.w
maxRepairRatio.x
maxRepairRatio.y
maxRepairRatio.z
maxSensorDistance
maxVehicleDamageRatio
maxVolume
minDistance
minEnergyDraw
minForce
minRadius
minRepairRatio.w
minRepairRatio.x
minRepairRatio.y
minRepairRatio.z
movementParams.accelerationFactor
movementParams.enterPushPullThreshold
movementParams.exitPushPullThreshold
movementParams.maxAcceleration
movementParams.maxSpeed
movementParams.minAcceleration
movementParams.minSpeed
movementParams.rotationSingleAxisDeadzone
multitractorParams.beamAlignmentSlopeCoefficient
multitractorParams.enterLeadForceThresholdModifier
multitractorParams.followBeamDeadzoneAlignment
multitractorParams.followBeamDeadzoneBlendStart
multitractorParams.followBeamDeadzoneEnd
multitractorParams.followBeamDeadzoneMisalignment
multitractorParams.leadBeamDeadzoneBlendStart
multitractorParams.leadBeamDeadzoneEnd
overloadDuration
primeParams.additionalStorageTimePerVolt
primeParams.baseStorageTime
primeParams.hitRadius
primeParams.lowerRandomLossLimitPercentage
primeParams.maxChargeLossPercentage
primeParams.maxPrimeAmount
primeParams.minChargeLossPercentage
primeParams.minPrimeAmount
primeParams.minToMaxChargeTime
primeParams.minigameRadius
primeParams.recoilInterval
primeParams.resourceRatePrimeScalar
primeParams.secondsToFail
primeParams.unstablePrimingModifier
primeParams.upperRandomLossLimitPercentage
primeUnstableAudioRetriggerTime
rampDownTime
rampUpTime
rangeParams.aimPointIntegritySmoothTime
rangeParams.aimPointSensorRadius
rangeParams.maxBeamDistance
rangeParams.maxSensorDistance
rangeParams.maxVoltBoostDistance
recoilInterval
repairedMaterialRatio
resourceRate
rotationParams.degreesPerAction
rotationParams.degreesPerActionScrollWheel
rotationParams.forceFractionRotation
rotationParams.maxAngularAcceleration
rotationParams.maxAngularVelocity
safeRangeValueFactor
sensorRange
soundEmittingInterval
soundRadius
spinDownTime
spinUpTime
startDamageScales.w
startDamageScales.x
startDamageScales.y
startDamageScales.z
temperatureReadOutParams.smoothingFactor
temperatureReadOutParams.smoothingSamples
temperatureReadOutParams.updateIntervalTime
tetherBreakTime
thrustParams.maxSpeed
thrustParams.negativeAccelerationLimit
thrustParams.positiveAccelerationLimit
vehicleParams.impactRadius
vehicleParams.maxShield
vehicleParams.shieldToForceRatio
vehicleParams.thrusterPassModifierAngular
vehicleParams.thrusterPassModifierLinear
vibrationParams.vibrationImpulse
volumeForceCoefficient
wearPerSec
wearPerSecond
wearPerShot
zeroDamageRange
""")

KEYS_OF = {'card': CARD_KEYS, 'header': HEADER_KEYS, 'chip': CHIP_KEYS}
D.CUSTOM_PATHS['items_modes'] = ('modes[].name', 'modes[].kind', 'modes[].part_of') + MODES_KEYS

card_block('items_card', 'card', "On the game's card")
card_block('items_header', 'header', "On the game's card")
card_block('items_chip', 'chip', 'Hacking chip')
port_block('items_attachments', 'attachments', 'Stock attachments')
port_block('items_loadout', 'loadout', 'Stock parts')
D.CUSTOM['items_mods'] = mods_block
D.CUSTOM_PATHS['items_mods'] = MODS_KEYS


# ===================================================================================== declarations
# A K table's common lines: its links (the links block), its record (the source block), its GUID and file.
K = D.K_COMMON

SHIP_ITEM_HEAD = '''
head type | Item type
head size | Size
head grade | Grade
text desc | Description
consume class
consume maker
'''

D.decl('ship_components', 'ship_item', K + SHIP_ITEM_HEAD + '''
head use | Class
stats Stats
group Durability
stats.health | Hit points |
stats.distortion_max | Distortion before it shuts down |
stats.wear_hours | Use to full wear | hours
group Power and signatures
stats.power_out | Power output | units a second
stats.power_draw | Power draw | units a second
stats.em | EM signature |
stats.ir | IR signature |
group Shield
stats.shield_hp | Shield hit points |
stats.shield_regen | Regained a second | hit points
stats.damaged_delay | Regen delay after a hit | s
stats.downed_delay | Regen delay after the shield falls | s
stats.absorb_physical | Physical absorption, highest | fraction
stats.absorb_energy | Energy absorption, highest | fraction
stats.absorb_distortion | Distortion absorption, highest | fraction
stats.resist_physical | Physical resistance, highest | fraction
stats.resist_energy | Energy resistance, highest | fraction
stats.resist_distortion | Distortion resistance, highest | fraction
group Quantum drive
stats.qt_speed | Speed | m/s
stats.qt_spool | Spool-up | s
stats.qt_cooldown | Cooldown after a jump | s
stats.qt_fuel | Quantum fuel requirement |
stats.qt_accel_1 | Stage one acceleration | m/s2
stats.qt_accel_2 | Stage two acceleration | m/s2
group Jump drive
stats.alignment_rate | Alignment rate |
stats.tuning_rate | Tuning rate |
stats.fuel_efficiency | Fuel use multiplier |
group Radar
stats.ping_cooldown | Time between pings | s
stats.aim_assist_min | Aim assist, nearest | m
stats.aim_assist_max | Aim assist, farthest | m
group EMP
stats.emp_charge | Charge time | s
stats.emp_cooldown | Cooldown | s
stats.emp_damage | Distortion damage |
stats.emp_radius | Radius | m
stats.emp_radius_min | Radius of full effect | m
group Quantum interdiction
stats.jam_range | Jammer range | m
stats.pulse_charge | Pulse charge time | s
stats.pulse_discharge | Pulse discharge time | s
stats.pulse_cooldown | Pulse cooldown | s
stats.pulse_radius | Pulse radius | m
group Mounts
stats.ports | Weapon or missile ports |
stats.port_size | Largest port size |
stats.launch_delay | Time between launches | s
group Turret
stats.pitch_speed | Pitch speed | degrees a second
stats.yaw_speed | Yaw speed | degrees a second
stats.pitch_limits | Pitch limits, lowest and highest | degrees
stats.yaw_limits | Yaw limits, lowest and highest | degrees
group Ammunition and fire
stats.ammo | Rounds or charges |
stats.ammo_size | Ammunition size |
stats.fire_modes | Fire modes |
stats.fire_rate | Fire rate, first mode | shots a minute
stats.projectile_speed | Projectile speed | m/s
stats.projectile_lifetime | Projectile lifetime | s
stats.range | Range (worked out) | m
''')

D.decl('ship_weapons', 'ship_item', K + SHIP_ITEM_HEAD + '''
stats Stats
group Damage
stats.damage.physical | Physical damage |
stats.damage.energy | Energy damage |
group Fire
stats.fire_modes | Fire modes |
stats.fire_rate | Fire rate, first mode | shots a minute
stats.ammo | Rounds or charges |
stats.ammo_size | Ammunition size |
stats.projectile_speed | Projectile speed | m/s
stats.projectile_lifetime | Projectile lifetime | s
stats.range | Range (worked out) | m
stats.ramp_up | Ramp-up time | s
group Missile
stats.speed | Speed | m/s
stats.lifetime | Flight time | s
stats.arm_time | Arming time | s
stats.blast_radius | Blast radius | m
stats.tracking | Tracks |
stats.lock_time | Lock time | s
stats.lock_angle | Locking angle | degrees
stats.lock_range_min | Nearest lock | m
stats.lock_range_max | Farthest lock | m
group Beam
stats.distance_full | Reach at full strength | m
stats.distance_max | Farthest reach | m
stats.angle_max | Widest angle | degrees
stats.force_max | Greatest force |
stats.volume_max | Largest volume |
group Salvage
stats.extraction_efficiency | Extraction efficiency |
stats.radius_multiplier | Radius multiplier |
stats.speed_multiplier | Speed multiplier |
stats.material_efficiency | Material efficiency |
group Mining
stats.mining.power | Laser power |
stats.mining.extraction | Extraction power |
stats.mining.window | Optimal charge window |
stats.mining.rate | Optimal charge rate |
stats.mining.resistance | Resistance |
stats.mining.instability | Instability |
stats.mining.filter | Inert material filter |
group Mining laser
stats.mining.slots | Module slots |
stats.mining.throttle_min | Lowest throttle |
group Mining module
stats.mining.kind | Module type |
stats.mining.charges | Uses |
stats.mining.seconds | Lasts | seconds
stats.mining.shatter | Shatter damage |
stats.mining.overcharge | Overcharge rate |
group Durability and signatures
stats.health | Hit points |
stats.distortion_max | Distortion before it shuts down |
stats.wear_hours | Use to full wear | hours
stats.power_draw | Power draw | units a second
stats.em | EM signature |
stats.ir | IR signature |
''')

GEAR_HEAD = '''
head type | Item type
head size | Size
head grade | Grade
text desc | Description
consume class
consume maker
'''

DROP = ''.join('''
group {0} damage
ammo.damage.{0} | Damage a round |
ammo.drop_start_m.{0} | Drop-off starts at | m
ammo.drop_per_m.{0} | Lost a meter |
ammo.drop_min.{0} | Least damage |
'''.format(t) for t in ('Physical', 'Energy', 'Distortion', 'Stun'))

D.decl('fps_weapons', 'gear', K + GEAR_HEAD + '''
stats Stats
group Ammunition
ammo.speed_mps | Projectile speed | m/s
ammo.lifetime_s | Projectile lifetime | s
ammo.range_m | Range (worked out) | m
capacity | Rounds in a magazine |
''' + DROP + '''
group Thermal damage
ammo.damage.Thermal | Damage a round |
group Optic
zeroing_max_m | Longest zeroing range | m
zeroing_step_m | Zeroing step | m
group Inventory
volume_uscu | Volume | micro-SCU
table fire_modes[] | Fire modes | name:Mode, kind:Action, rate:Fire rate, burst:Shots a burst, pellets:Projectiles a shot, ammo_cost:Rounds a shot, heat_per_shot:Heat a shot, wear_per_shot:Wear a shot, inner:Inner action, inner_count:Actions inside
table ports[] | Attachment ports | port:Port, takes:Takes, size_min:Smallest size, size_max:Largest size
custom items_attachments
custom items_mods
custom items_card
hide ammo.record | the AmmoParams record the ammunition figures are joined from, a build detail
hide magazine | the stock magazine's id, which the stock attachments table and the links block show
''')


MAG_ROW = 'Rounds in a magazine'
CARD_ROUNDS = ('Magazine Size', 'Battery Size')


def magazine_rounds(blocks, node, ctx):
    """The stats row "Rounds in a magazine" from where the game holds it (T921: "?" on the P6-LR and the Karna, whose
    own records hold no capacity): the record's own capacity; else its stock magazine's record ("Rounds in the stock
    magazine"); else the game's card on the record ("Rounds in a magazine (the game's card)"); else no row."""
    data = node.data if isinstance(node.data, dict) else {}
    found = None
    if D.fmt(data.get('capacity')) is None:
        mag = ctx.records.get(data.get('magazine')) if isinstance(data.get('magazine'), str) else None
        cap = D.fmt(mag.get('capacity')) if isinstance(mag, dict) else None
        if cap is not None:
            found = ['Rounds in the stock magazine', cap, None]
        else:
            card = data.get('card') if isinstance(data.get('card'), dict) else {}
            for k in CARD_ROUNDS:
                if isinstance(card.get(k), str) and card[k].strip():
                    found = ['Rounds in a magazine (the game\'s card)', card[k].strip(), None]
                    break
    for b in blocks:
        if b.get('b') != 'stats':
            continue
        for g in b['groups']:
            for i, it in enumerate(g['items']):
                if it[0] == MAG_ROW and it[1] is None:
                    if found:
                        g['items'][i] = found
                    else:
                        del g['items'][i]
                    break
        b['groups'] = [g for g in b['groups'] if g['items']]
    return [b for b in blocks if b.get('b') != 'stats' or b['groups']]


D.ADJUST[('fps_weapons', 'gear')] = magazine_rounds

WEAR_STATS = '''
stats Stats
group Damage taken (1 = full damage)
stats.resist.physical | Physical |
stats.resist.energy | Energy |
stats.resist.distortion | Distortion |
stats.resist.thermal | Thermal |
stats.resist.biochemical | Biochemical |
stats.resist.stun | Stun |
stats.impact_force | Impact force |
stats.damage_macro | Resistance profile |
group Environment
stats.temp_min | Lowest temperature | degrees Celsius
stats.temp_max | Highest temperature | degrees Celsius
stats.radiation_capacity | Radiation capacity |
stats.radiation_scrub | Radiation scrubbed |
stats.gforce_resist | G-force resistance |
group EVA
stats.eva_speed | Top speed | m/s
stats.eva_speed_boost | Top speed with boost | m/s
group Inventory
stats.storage_uscu | Carries | micro-SCU
stats.volume_uscu | Volume | micro-SCU
'''

WEAR_HEAD = '''
head item_type | Item type
head weight | Weight
head maker_name | Maker
head protects | Protects
text desc | Description
custom items_set
custom items_header
consume class
consume maker
hide entry | the entry id of the set or model, which the set table names
'''

D.decl('armor', 'gear', K + WEAR_HEAD + '''
head finish | Finish
hide piece | the piece word of the set's fold, which the set table shows
''' + WEAR_STATS + '''
stats.atmosphere | Atmosphere capacity |
stats.gas.Oxygen | Oxygen |
''')

D.decl('clothing', 'gear', K + WEAR_HEAD + WEAR_STATS)

D.decl('tools', 'gear', K + GEAR_HEAD + '''
head charges | Charges (-1: no limit)
stats Stats
group Item
health | Hit points |
volume_uscu | Volume | micro-SCU
group EVA pack
eva_speed | Top speed | m/s
eva_speed_boost | Top speed with boost | m/s
legacy_speed | Legacy top speed | m/s
custom items_loadout
custom items_mods
custom items_modes
custom items_card
''')

D.decl('consumables', 'gear', K + GEAR_HEAD + '''
head container | Comes in
stats Stats
group Contents
content_uscu | Holds | micro-SCU
one_shot | Consumed in one go |
reclosable | Can be closed again |
resource.capacity_uscu | Holds at most | micro-SCU
charges | Charges |
group Inventory
volume_uscu | Volume | micro-SCU
table contents[] | Contents | subtype:Content, ratio:Ratio
table effects[] | Effects on the body | stat:Body stat, points:Points:per micro-SCU, health:Health change:per micro-SCU, cooldown:Cooldown change:per micro-SCU, total:Total (worked out)
table effects[] | Buffs | buff:Buff, text:In the game's words, value:Value, duration:Duration:s
table effects[] | Gases | gas:Gas, mass:Gas mass:per micro-SCU
hide effects[].from | the content each effect comes from, which the Contents table lists
hide effects[].kind | the kind of each effect, which the table it sits in says
table resource.contents[] | Contents when made | resource:Resource, weight:Share
custom items_chip
custom items_card
''')

for _t in ('ship_components', 'ship_weapons', 'fps_weapons', 'armor', 'clothing', 'tools', 'consumables'):
    D.PENDING.discard(_t)
