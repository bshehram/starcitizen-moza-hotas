"""scguide.diff - `guide.py kb diff`: what a patch changed, record by record and field by field (plan T854,
sections 4.8 and 4.9; stage C2).

What is compared:
  - the Guide's game tables of two channels, guide/data/game/<from>/*.json against game/<to>/*.json
    (`--from live|prev|ptu`, `--to live|ptu`; the default is prev -> live, what the last patch changed;
    live -> ptu is "what the PTU would change");
  - when the diff ends in `live`, the dashboard's tracked reference tables, dashboard/reference/*.json,
    as git holds them (`git show HEAD:<path>`) against the files on disk: on a patch day the generators
    have rewritten them and the lead has not committed yet, so missions and contracts are covered. These
    are read only; nothing under dashboard/ is ever written here (R-D2).

The records of a table are the entries of each top-level map of records (a map whose values are all
objects; `_meta` is never one), and of a top-level list of objects whose items each carry one id key.
Whatever else a table holds (a list of rules, a scalar) is one pseudo-record named `(table)`.
Records are matched by `guid` first (a record's own `guid` field; `resources.json`, keyed by GUID, by
its key), then by their key in the map. A rename is found by guid only, never by name (plan 4.8):
  added     a record of the new side matched by nothing
  removed   a record of the old side matched by nothing
  renamed   the same guid under another key, or with another name (its field changes come with it)
  changed   the same record (by guid or by key) with at least one field changed
A field is named by its path in the record (`stats.damage.physical`). Two objects are compared key by
key at any depth; two lists of objects whose items all carry one of ID_KEYS (distinct on each side) are
compared item by item by that id (`ports[hp_left].size`), other lists of objects by position
(`fit.guns[0].n`), and lists of plain values as a whole (`modes`: old -> new). A key present on one side
only is "absent" on the other (never 0). For two numbers the change and the percent are given (no
percent when the old value is 0); for a number whose direction is declared in DIRECTIONS the change is
called a buff or a nerf, for any other number only up or down. Nothing is called a buff or a nerf from
a field's name.

Where a record has an address (kind:id, the address the store links to), ADDRESS_MAPS gives it, by the
rules scguide/ids.py uses for the same maps (a test holds the two equal on the fixture). "Touches you"
lists every changed, renamed or removed record whose address the store links to (scguide/relink.py
finds the links); with no store it says so and lists nothing.

Output, guide/data/changes/<from build>__<to build>/ (each file through a temporary file and a rename;
files of an earlier run of the same pair that this run does not write are removed):
  <table>.json             per game table, and dashboard.<file>.json per dashboard table: the counts and the
                           four lists (each field change: field, old, new, and for numbers delta, pct, dir)
  summary.json             the two sides, the counts per table, `renames` {old address: new address} (the
                           map `guide.py user relink` applies; only a diff that ends in live writes one, and
                           only renames whose address changed), and `touches`
  report.md                the readable report (a table found on one side only is one line, its records
                           not listed: a new extractor, or a table that failed on the new build) (`kb diff --report` prints it): by table, then by record, the
                           largest relative change first, each line `name: field old -> new (+x %, buff)`
Light: JSON and git only, no archive; may run while the game runs.
"""
import fnmatch
import json
import re
import subprocess
from pathlib import Path

from .kb import common

CHANGES = 'changes'
TOP = '(table)'
MISSING = object()
SAFE = re.compile(r'[^A-Za-z0-9._-]')
ID_KEYS = ('id', 'guid', 'port', 'slot', 'record', 'key', 'name')
DASH_DIR = 'dashboard/reference'

# The directions declared for the fields the user asked about (T874's brief: weapon damage, fire rate,
# range, ammunition; ship hull health, speeds, cargo; component power, cooling, durability, shields;
# contract pay; blueprint craft time and material amounts). (table, map, field glob, +1 when higher is
# better for the user / -1 when higher is worse, the source). The field meanings are the extractors' own
# _meta.fields; that more or less is better is the user's ask, said in the brief [the user, Dec 15].
# Every field not here gets up / down only.
# T880 declared the other tables (fps_weapons, armor, clothing, tools, consumables, mission_extras, the
# reputation table's reward sizes) and the fields of ship_items / ship_specs the first list missed, each
# only where the records or the game's own text say which way is better: a personal attachment's figure
# where its shop card line ("Spread: -20%", "Aim Recoil: +15%", "Audible Range: -60%") moves with it
# [game, 4.10.201.48085; the counts in each reason], a mining gadget's or module's where its description
# calls the change a gain or a cost [game]. A field whose sign the records do not settle is left out on
# purpose, so it reads up / down: the list of those, with the reason for each, is in T880's report.
# A glob is fnmatch's: `*` matches anything (dots and brackets too); never write `[` in one (a class).
DIRECTIONS = [
    # ship_weapons, fields of scguide/kb/ship_items.py FIELDS_TYPED
    ('ship_weapons', 'records', 'stats.damage.*', +1, 'damage of one hit by type: more is more harm done'),
    ('ship_weapons', 'records', 'stats.fire_rate', +1, 'shots a minute: more is more fire'),
    ('ship_weapons', 'records', 'stats.range', +1, 'range, m: farther reach'),
    ('ship_weapons', 'records', 'stats.ammo', +1, 'rounds held: more shots before a reload'),
    ('ship_weapons', 'records', 'stats.projectile_speed', +1, 'projectile speed, m/s: easier hits'),
    # ship_weapons, the rest (T880): durability and draw as on a component, missiles, tractor beams,
    # salvage modules, mining lasers and modules (ship_items.py FIELDS_COMMON, FIELDS_TYPED, SPECS)
    ('ship_weapons', 'records', 'stats.health', +1, 'hit points: durability'),
    ('ship_weapons', 'records', 'stats.distortion_max', +1, 'distortion taken before it shuts down: durability'),
    ('ship_weapons', 'records', 'stats.wear_hours', +1, 'hours of use to full wear: durability'),
    ('ship_weapons', 'records', 'stats.power_draw', -1, 'power drawn: less leaves more for the rest'),
    ('ship_weapons', 'records', 'stats.em', -1, 'EM signature: lower is harder to detect'),
    ('ship_weapons', 'records', 'stats.ir', -1, 'IR signature: lower is harder to detect'),
    ('ship_weapons', 'records', 'stats.speed', +1, "a missile's speed, m/s: harder to outrun"),
    ('ship_weapons', 'records', 'stats.lock_time', -1, "a missile's lock time, s: a quicker lock"),
    ('ship_weapons', 'records', 'stats.lock_range_max', +1, "a missile's farthest lock, m: locks from farther out"),
    ('ship_weapons', 'records', 'stats.force_max', +1, "a tractor beam's greatest force: heavier loads"),
    ('ship_weapons', 'records', 'stats.distance_max', +1, "a tractor beam's farthest reach, m"),
    ('ship_weapons', 'records', 'stats.distance_full', +1, "a tractor beam's reach at full strength, m"),
    ('ship_weapons', 'records', 'stats.volume_max', +1, "a tractor beam's largest volume: bigger objects"),
    ('ship_weapons', 'records', 'stats.speed_multiplier', +1,
     "a scraper module's salvage speed (the game's text: Hart 0.8 'work quickly', Cinch 0.6 'more time') [game]"),
    ('ship_weapons', 'records', 'stats.extraction_efficiency', +1,
     "a scraper module's extraction efficiency (Trawler 0.6: 'less efficient ... more burn off') [game]"),
    ('ship_weapons', 'records', 'stats.mining.power', +1,
     "laser power, or a module's power multiplier: the game's text calls more a boost, less a cost (Focus III) [game]"),
    ('ship_weapons', 'records', 'stats.mining.extraction', +1,
     "extraction power, or a module's multiplier: less is a cost (Stampede 0.85) [game]"),
    ('ship_weapons', 'records', 'stats.mining.slots', +1, "a laser's module slots: more modules"),
    ('ship_weapons', 'records', 'stats.mining.resistance', -1,
     "the rock's resistance, %: more is a cost (Brandt +15: 'more resistant'), less a gain (Lifeline) [game]"),
    ('ship_weapons', 'records', 'stats.mining.instability', -1,
     "laser instability, %: less is a gain (Lifeline -20: 'reducing laser instability') [game]"),
    ('ship_weapons', 'records', 'stats.mining.window', +1,
     "optimal charge window size, %: larger is a gain (Focus III +40), smaller a cost (Rieger-C3 -1) [game]"),
    ('ship_weapons', 'records', 'stats.mining.rate', +1,
     "optimal charge window rate, %: the window fills faster (gadgets: Okunis +100 'fill speed') [game]"),
    ('ship_weapons', 'records', 'stats.mining.overcharge', -1,
     "catastrophic charge rate, %: more is a cost (Lifeline +60: 'carefully managed to avoid an accident') [game]"),
    ('ship_weapons', 'records', 'stats.mining.shatter', -1,
     "shatter damage, %: less is a gain (Brandt -30: 'shatter less hazardous') [game]"),
    # ship_components, fields of ship_items.py FIELDS_COMMON and SPECS
    ('ship_components', 'records', 'stats.health', +1, 'hit points: durability'),
    ('ship_components', 'records', 'stats.distortion_max', +1, 'distortion taken before it shuts down: durability'),
    ('ship_components', 'records', 'stats.wear_hours', +1, 'hours of use to full wear: durability'),
    ('ship_components', 'records', 'stats.power_out', +1, 'power generated: component power'),
    ('ship_components', 'records', 'stats.coolant_out', +1, 'coolant generated: cooling'),
    ('ship_components', 'records', 'stats.power_draw', -1, 'power drawn: less leaves more for the rest'),
    ('ship_components', 'records', 'stats.coolant_draw', -1, 'coolant drawn: less leaves more for the rest'),
    ('ship_components', 'records', 'stats.shield_hp', +1, 'shield hit points: shield health'),
    ('ship_components', 'records', 'stats.shield_regen', +1, 'shield regained a second'),
    ('ship_components', 'records', 'stats.qt_speed', +1, 'quantum travel speed'),
    # ship_components, the rest (T880)
    ('ship_components', 'records', 'stats.qt_fuel', -1, 'quantum fuel the drive needs: less is better [the user, Dec 15]'),
    ('ship_components', 'records', 'stats.qt_spool', -1, 'quantum spool-up time, s: shorter is better'),
    ('ship_components', 'records', 'stats.qt_cooldown', -1, 'cooldown after a jump, s: shorter is better'),
    ('ship_components', 'records', 'stats.qt_accel_*', +1, 'quantum acceleration by stage, m/s2: up to speed sooner'),
    ('ship_components', 'records', 'stats.downed_delay', -1,
     'seconds before shield regen after the shield falls: lower is better [the user, Dec 15]'),
    ('ship_components', 'records', 'stats.damaged_delay', -1, 'seconds before shield regen after a hit: lower is better'),
    ('ship_components', 'records', 'stats.ping_cooldown', -1, "a radar's seconds between pings: shorter is better"),
    ('ship_components', 'records', 'stats.launch_delay', -1, "a missile or bomb rack's seconds between launches"),
    ('ship_components', 'records', 'stats.yaw_speed', +1, "a turret's yaw speed, degrees a second"),
    ('ship_components', 'records', 'stats.pitch_speed', +1, "a turret's pitch speed, degrees a second"),
    ('ship_components', 'records', 'stats.ammo', +1, "a countermeasure launcher's charges held: more decoys"),
    ('ship_components', 'records', 'stats.em', -1, 'EM signature: lower is harder to detect (what a stealth component is for)'),
    ('ship_components', 'records', 'stats.ir', -1, 'IR signature: lower is harder to detect (what a stealth component is for)'),
    # ship_specs, fields of scguide/kb/ship_specs.py
    ('ship_specs', 'records', 'health', +1, 'total health: hull health'),
    ('ship_specs', 'records', 'flight.scm_speed', +1, 'SCM speed'),
    ('ship_specs', 'records', 'flight.max_speed', +1, 'top speed'),
    ('ship_specs', 'records', 'flight.boost_forward', +1, 'boost speed forward'),
    ('ship_specs', 'records', 'flight.boost_backward', +1, 'boost speed backward'),
    ('ship_specs', 'records', 'flight.angular_velocity.*', +1, 'turn rates'),
    # ship_specs, the rest (T880)
    ('ship_specs', 'records', 'flight.boost_capacitor', +1, 'the boost capacitor: more boost'),
    ('ship_specs', 'records', 'flight.boost_regen', +1, 'boost capacitor regained a second'),
    ('ship_specs', 'records', 'fuel.hydrogen_scu', +1, 'hydrogen fuel held, SCU: longer flight'),
    ('ship_specs', 'records', 'fuel.quantum_scu', +1, 'quantum fuel held, SCU: farther jumps'),
    ('ship_specs', 'records', 'fuel.external_scu', +1, 'external fuel tanks held, SCU'),
    ('ship_specs', 'records', 'fuel.intake_rate', +1, 'hydrogen taken in by the intakes: refills sooner'),
    ('ship_specs', 'records', 'thrusters.*.thrust', +1, "a thruster group's summed thrust: more acceleration"),
    ('ship_specs', 'records', 'shield.reconfiguration_cooldown', -1, "the shield controller's reconfiguration cooldown, s"),
    ('ship_specs', 'records', 'signature.*', -1, "the armor's signal multipliers (IR, EM, cross-section): lower is harder to detect"),
    # fps_weapons, fields of scguide/kb/fps_weapons.py FIELDS (personal weapons, magazines, attachments)
    ('fps_weapons', 'records', 'ammo.damage.*', +1, 'damage of one projectile by kind: more is more harm done'),
    ('fps_weapons', 'records', 'ammo.speed_mps', +1, 'projectile speed, m/s: easier hits'),
    ('fps_weapons', 'records', 'ammo.range_m', +1, 'how far a round flies, m: farther reach'),
    ('fps_weapons', 'records', 'ammo.lifetime_s', +1, 'how long a round flies, s (range_m is speed times this): farther reach'),
    ('fps_weapons', 'records', 'ammo.drop_start_m.*', +1, 'distance where damage begins to fall, m: farther is better'),
    ('fps_weapons', 'records', 'ammo.drop_per_m.*', -1, 'damage lost a meter past that distance: less is better'),
    ('fps_weapons', 'records', 'ammo.drop_min.*', +1, 'the damage it falls to at most: higher is better'),
    ('fps_weapons', 'records', 'capacity', +1, "a magazine's rounds: more shots before a reload"),
    ('fps_weapons', 'records', 'fire_modes*.rate', +1, "a fire mode's fire rate: more is more fire"),
    ('fps_weapons', 'records', 'fire_modes*.ammo_cost', -1, 'rounds a shot takes from the magazine: fewer is better'),
    ('fps_weapons', 'records', 'fire_modes*.heat_per_shot', -1, 'heat a shot: less is better'),
    ('fps_weapons', 'records', 'fire_modes*.wear_per_shot', -1, 'wear a shot: less is better'),
    ('fps_weapons', 'records', 'zeroing_max_m', +1, "an optic's longest zeroing range, m: zeroes farther"),
    # fps_weapons attachments: a mods.* figure moves the weapon's own by that factor; each sign is the one its
    # shop card line moves with on 4.10.201.48085 (agreeing / all with both, from T880's count) [game]
    ('fps_weapons', 'records', 'mods.damageMultiplier', +1, "damage, card 'Damage' (12/12) [game]"),
    ('fps_weapons', 'records', 'mods.fireRateMultiplier', +1, "fire rate, card 'Fire Rate' (9/9) [game]"),
    ('fps_weapons', 'records', 'mods.projectileSpeedMultiplier', +1, "projectile speed, card 'Projectile Speed' (5/5) [game]"),
    ('fps_weapons', 'records', 'mods.ammoCostMultiplier', -1, "rounds a shot, card 'Ammo Consumption' (2/2) [game]"),
    ('fps_weapons', 'records', 'mods.heatGenerationMultiplier', -1, "heat, card 'Heat' (3/3) [game]"),
    ('fps_weapons', 'records', 'mods.chargeTimeMultiplier', -1, "charge time, the text's 'Charge Time' (2/2) [game]"),
    ('fps_weapons', 'records', 'mods.aimModifier.zoomTimeScale', -1,
     "time to aim, card 'Aim Time' (40/40; 'increases aim time in favor of reduced recoil') [game]"),
    ('fps_weapons', 'records', 'mods.soundRadiusMultiplier', -1,
     "how far the shot is heard, card 'Audible Range' (12/12): a suppressor lowers it [game]"),
    ('fps_weapons', 'records', 'mods.spreadModifier.minMultiplier', -1, "spread, card 'Spread' (15/15) [game]"),
    ('fps_weapons', 'records', 'mods.spreadModifier.maxMultiplier', -1, "spread, card 'Spread' (15/15) [game]"),
    ('fps_weapons', 'records', 'mods.spreadModifier.attackMultiplier', -1,
     "spread a shot, card 'Spread' (15/16; 'shot spread at the cost of accuracy') [game]"),
    ('fps_weapons', 'records', 'mods.spreadModifier.firstAttackMultiplier', -1, "first shot's spread, card 'Spread' (15/16) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.aimRecoilModifier.maxMultiplier.*', -1,
     "aim recoil, card 'Aim Recoil' (9/10) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.aimRecoilModifier.shotKick*Multiplier.*', -1,
     "aim recoil kick, card 'Aim Recoil' (9/10) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.aimRecoilModifier.random*Multiplier', -1,
     "aim recoil wander, card 'Aim Recoil' (7/9) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.aimRecoilModifier.curveRecoil.*MaxDegreesModifier', -1,
     "aim recoil angle, card 'Aim Recoil' (48/49) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.fireRecoilStrength*Multiplier', -1,
     "visual recoil, card 'Visual Recoil' (12/12) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.angleRecoilStrengthMultiplier', -1,
     "visual recoil, card 'Visual Recoil' (12/12) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.animatedRecoilMultiplier', -1,
     "visual recoil, card 'Visual Recoil' (11/12) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.randomness*Multiplier', -1,
     "visual recoil, card 'Visual Recoil' (12/12 each) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.headRotationMultiplier.*', -1,
     "visual recoil, card 'Visual Recoil' (39/39) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.curveRecoil.*MaxValueModifier', -1,
     "visual recoil, card 'Visual Recoil' (105/106) [game]"),
    ('fps_weapons', 'records', 'mods.recoilModifier.curveRecoil.*noiseModifier.*', -1,
     "visual recoil shake, card 'Visual Recoil' (71/71) [game]"),
    # armor and clothing (armor.py stats_of, which clothing.py imports): the description's header lines
    # "Damage Reduction: 5%" for a multiplier of 0.95, "Temp. Rating", "Radiation Protection", "Radiation
    # Scrub Rate", "Carrying Capacity" [game]
    ('armor', 'records', 'stats.resist.*', -1, "the damage multiplier by kind: 0.95 is the card's 'Damage Reduction: 5%' [game]"),
    ('armor', 'records', 'stats.temp_min', -1, "the lowest temperature it is rated for, C (card 'Temp. Rating'): colder is better"),
    ('armor', 'records', 'stats.temp_max', +1, "the highest temperature it is rated for, C (card 'Temp. Rating'): hotter is better"),
    ('armor', 'records', 'stats.radiation_capacity', +1, "card 'Radiation Protection', REM [game]"),
    ('armor', 'records', 'stats.radiation_scrub', +1, "card 'Radiation Scrub Rate', REM/s [game]"),
    ('armor', 'records', 'stats.storage_uscu', +1, "what it carries, micro-SCU (card 'Carrying Capacity')"),
    ('armor', 'records', 'stats.eva_speed', +1, "a flight suit's EVA top speed, m/s"),
    ('armor', 'records', 'stats.eva_speed_boost', +1, "a flight suit's EVA top speed with boost, m/s"),
    ('armor', 'records', 'stats.gas.Oxygen', +1, 'oxygen held in its tank: longer air'),
    ('clothing', 'records', 'stats.resist.*', -1, "the damage multiplier by kind (as armor's) [game]"),
    ('clothing', 'records', 'stats.temp_min', -1, 'the lowest temperature it is rated for, C: colder is better'),
    ('clothing', 'records', 'stats.temp_max', +1, 'the highest temperature it is rated for, C: hotter is better'),
    ('clothing', 'records', 'stats.radiation_capacity', +1, "card 'Radiation Protection', REM (as armor's)"),
    ('clothing', 'records', 'stats.radiation_scrub', +1, "card 'Radiation Scrub Rate', REM/s (as armor's)"),
    ('clothing', 'records', 'stats.storage_uscu', +1, 'what it carries, micro-SCU'),
    ('clothing', 'records', 'stats.eva_speed', +1, 'EVA top speed, m/s'),
    ('clothing', 'records', 'stats.eva_speed_boost', +1, 'EVA top speed with boost, m/s'),
    # tools (scguide/kb/tools.py FIELDS): thruster packs, the multi-tool's beams, mining gadgets; a gadget's
    # mods.* is a percent on the rock, its sign the one its description calls a gain [game]
    ('tools', 'records', 'eva_speed', +1, "an EVA pack's top speed, m/s"),
    ('tools', 'records', 'eva_speed_boost', +1, "an EVA pack's top speed with boost, m/s"),
    ('tools', 'records', 'modes*.figures.maxForce', +1, "a tractor head's greatest force: heavier loads"),
    ('tools', 'records', 'modes*.figures.maxDistance', +1,
     "a beam's farthest reach, m (the fire-action field ship_items.py reads as a tractor beam's farthest reach)"),
    ('tools', 'records', 'modes*.figures.fullStrengthDistance', +1, "a tractor head's reach at full strength, m"),
    ('tools', 'records', 'modes*.figures.maxVolume', +1, "a tractor head's largest volume: bigger objects"),
    ('tools', 'records', 'mods.resistance', -1, "the rock's resistance (Sabir -50: 'easier to crack') [game]"),
    ('tools', 'records', 'mods.laserInstability', -1, "laser instability (WaveShift -35: 'keep instability in check') [game]"),
    ('tools', 'records', 'mods.optimalChargeWindowSize', +1, "the optimal window's size (OptiMax -30: a 'drawback') [game]"),
    ('tools', 'records', 'mods.optimalChargeWindowRate', +1, "how fast the window fills (WaveShift -30: 'fill slower') [game]"),
    ('tools', 'records', 'mods.clusterFactor', +1, "clustering on shatter (Okunis -20: 'some valuable resource will be lost') [game]"),
    # consumables (scguide/kb/consumables.py FIELDS): effects are compared by position, so a glob cannot tell a
    # good stat from a bad one; only a field that has one meaning in every effect is declared
    ('consumables', 'records', 'effects*.health', +1, 'health restored a micro-SCU (healthChange): more healing'),
    ('consumables', 'records', 'charges', +1, "a hacking chip's charges: more uses"),
    # mission_extras (scguide/kb/mission_extras.py FIELDS), and the reputation table's reward sizes, which a
    # mission's rep[].size names
    ('mission_extras', 'records', 'reward.amount', +1, "a mission's reward"),
    ('mission_extras', 'records', 'reward.max', +1, "a mission's highest reward when it can grow"),
    ('mission_extras', 'records', 'buy_in', -1, 'what taking the mission costs, aUEC: less is better'),
    ('reputation', 'reward_sizes', 'amount', +1, 'reputation a reward size gives (a loss is negative): more gained, or less lost'),
    # the dashboard's tables (build_reference.py's own fields)
    ('dashboard/ships', 'ships', 'cargo_scu', +1, 'cargo capacity, SCU'),
    ('dashboard/briefs', 'contracts', 'pay', +1, "a contract's pay, aUEC"),
    # blueprints (guide_catalog.Builder: a tier's craft_s, an option's amount)
    ('blueprints', 'blueprints', 'tiers*craft_s', -1, 'craft time, s: shorter is better'),
    ('blueprints', 'blueprints', 'tiers*amount', -1, 'material needed: less is better'),
]

# Which maps hold records with an address, and how the address is made: the rules of scguide/ids.py
# for the same maps. (table, map) -> (kind, the id's raw value from (key, record), the name)
def _ident(raw):
    return common.ID_BAD.sub('_', str(raw).lower())


ADDRESS_MAPS = {
    ('blueprints', 'blueprints'): ('bp', lambda k, r: k, lambda k, r: (r.get('item') or {}).get('name')),
    ('blueprints', 'pools'): ('pool', lambda k, r: k, lambda k, r: k),
    ('dashboard/ores', 'ores'): ('ore', lambda k, r: k, lambda k, r: k),
    ('dashboard/resources', 'resources'): ('resource', lambda k, r: r.get('record') or k, lambda k, r: r.get('name')),
    ('dashboard/ships', 'ships'): ('ship', lambda k, r: k, lambda k, r: r.get('name')),
    ('dashboard/contracts', 'contracts'): ('contract', lambda k, r: k, lambda k, r: r.get('title')),
    ('dashboard/briefs', 'families'): ('set', lambda k, r: k, None),
    ('dashboard/locations', 'locations'): ('place', lambda k, r: r.get('place'), lambda k, r: r.get('name')),
    ('dashboard/shops', 'shops'): ('shop', lambda k, r: k, lambda k, r: r.get('name')),
    ('dashboard/law', 'infractions'): ('crime', lambda k, r: k, lambda k, r: r.get('name')),
    ('dashboard/law', 'jurisdictions'): ('jurisdiction', lambda k, r: r.get('record') or k, lambda k, r: r.get('name')),
    ('dashboard/refineries', 'stations'): ('refinery', lambda k, r: k, lambda k, r: r.get('name')),
    ('dashboard/refineries', 'methods'): ('method', lambda k, r: k, lambda k, r: r.get('name')),
}
GUID_KEYED = {('dashboard/resources', 'resources')}      # keyed by the record's GUID (ids.resources)


class DiffError(Exception):
    """A diff that cannot be made: no tables on a side, a bad channel pair."""


# ------------------------------------------------------------------------------------------ records
def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _list_key(items):
    """The ID_KEYS key every item (all objects) carries, with distinct plain values; else None."""
    if not items or not all(isinstance(x, dict) for x in items):
        return None
    for k in ID_KEYS:
        vals = [x.get(k) for x in items]
        if all(isinstance(v, (str, int)) and not isinstance(v, bool) for v in vals) and len(set(vals)) == len(vals):
            return k
    return None


def _sidemaps(table):
    from . import sections
    return sections.SIDE_KINDS.get(table, {})


def records_of(table, doc):
    """{(map, key): {'map', 'key', 'addr' or None, 'guid' or None, 'name', 'data'}} of one table."""
    out = {}
    if not isinstance(doc, dict):
        return out
    side = _sidemaps(table)
    rest = {}
    for part, v in doc.items():
        if part == '_meta':
            continue
        if isinstance(v, dict) and v and all(isinstance(x, dict) for x in v.values()):
            entries = list(v.items())
        elif isinstance(v, list) and _list_key(v) and _list_key(v) != 'name':
            k = _list_key(v)
            entries = [(str(x[k]), x) for x in v]
        else:
            rest[part] = v
            continue
        for key, r in entries:
            addr, name = None, r.get('name')
            if part == 'records' and r.get('kind'):
                addr = '%s:%s' % (r['kind'], key)
            elif part in side:
                addr = '%s:%s' % (side[part], key)
            elif (table, part) in ADDRESS_MAPS:
                kind, idf, namef = ADDRESS_MAPS[(table, part)]
                raw = idf(key, r)
                addr = '%s:%s' % (kind, _ident(raw)) if raw not in (None, '') else None
                name = (namef(key, r) if namef else None) or name
            guid = key if (table, part) in GUID_KEYED else r.get('guid')
            out[(part, key)] = {'map': part, 'key': key, 'addr': addr,
                                'guid': guid if isinstance(guid, str) and guid else None,
                                'name': name if isinstance(name, str) and name.strip() else key, 'data': r}
    if rest:
        out[('', TOP)] = {'map': '', 'key': TOP, 'addr': None, 'guid': None, 'name': TOP, 'data': rest}
    return out


# ------------------------------------------------------------------------------------------- fields
def diff_values(old, new, path, out):
    """Append (path, old, new) for every difference; MISSING stands for an absent key."""
    if isinstance(old, dict) and isinstance(new, dict):
        for k in sorted(set(old) | set(new), key=str):
            p = '%s.%s' % (path, k) if path else str(k)
            diff_values(old.get(k, MISSING), new.get(k, MISSING), p, out)
        return
    if isinstance(old, list) and isinstance(new, list):
        if old == new:
            return
        ko, kn = _list_key(old), _list_key(new)
        key = ko if ko and ko == kn else None
        if key:
            o = {x[key]: x for x in old}
            n = {x[key]: x for x in new}
            order = [x[key] for x in old] + [x[key] for x in new if x[key] not in o]
            for i in order:
                diff_values(o.get(i, MISSING), n.get(i, MISSING), '%s[%s]' % (path, i), out)
            return
        if all(isinstance(x, dict) for x in old + new):
            for i in range(max(len(old), len(new))):
                diff_values(old[i] if i < len(old) else MISSING, new[i] if i < len(new) else MISSING,
                            '%s[%d]' % (path, i), out)
            return
        out.append((path, old, new))
        return
    if old is MISSING and new is MISSING:
        return
    if _is_num(old) and _is_num(new):
        if old != new:
            out.append((path, old, new))
        return
    if type(old) is not type(new) or old != new:
        out.append((path, old, new))


def direction(table, part, field):
    """(+1 / -1, source) declared for the field, or (None, None)."""
    for t, m, glob, sign, why in DIRECTIONS:
        if t == table and m == part and fnmatch.fnmatchcase(field, glob):
            return sign, why
    return None, None


def field_change(table, part, path, old, new):
    c = {'field': path}
    if old is not MISSING:
        c['old'] = old
    if new is not MISSING:
        c['new'] = new
    if _is_num(old) and _is_num(new):
        delta = round(new - old, 9)
        c['delta'] = int(delta) if float(delta).is_integer() and isinstance(old, int) and isinstance(new, int) else delta
        c['pct'] = round(delta / abs(old) * 100, 2) if old else None
        sign, _why = direction(table, part, path)
        if sign is None:
            c['dir'] = 'up' if delta > 0 else 'down'
        else:
            c['dir'] = 'buff' if sign * delta > 0 else 'nerf'
    return c


def record_fields(table, part, old, new):
    out = []
    diff_values(old, new, '', out)
    return [field_change(table, part, p, o, n) for p, o, n in out]


def _brief(r):
    return {k: r[k] for k in ('map', 'key', 'addr', 'guid', 'name') if r.get(k) is not None}


def diff_table(table, old_doc, new_doc):
    """The table's diff: {'table', 'counts', 'added', 'removed', 'renamed', 'changed'}."""
    old, new = records_of(table, old_doc), records_of(table, new_doc)
    matched, used_new = [], set()
    by_guid = {}
    for k, r in new.items():
        if r['guid']:
            by_guid.setdefault((r['map'], r['guid']), []).append(k)
    old_left = []
    for k, r in old.items():
        hits = by_guid.get((r['map'], r['guid'])) if r['guid'] else None
        if hits and len(hits) == 1 and hits[0] not in used_new:
            matched.append((k, hits[0], 'guid'))
            used_new.add(hits[0])
        else:
            old_left.append(k)
    removed = []
    for k in old_left:
        if k in new and k not in used_new and not (old[k]['guid'] and new[k]['guid'] and old[k]['guid'] != new[k]['guid']
                                                    and (new[k]['map'], old[k]['guid']) in by_guid):
            matched.append((k, k, 'key'))
            used_new.add(k)
        else:
            removed.append(k)
    added = [k for k in new if k not in used_new]
    out = {'table': table, 'added': [_brief(new[k]) for k in added], 'removed': [_brief(old[k]) for k in removed],
           'renamed': [], 'changed': []}
    for ko, kn, how in matched:
        o, n = old[ko], new[kn]
        fields = record_fields(table, o['map'], o['data'], n['data'])
        if how == 'guid' and (ko != kn or o['name'] != n['name']):
            fields = [c for c in fields if c['field'] not in ('id', 'name')]     # the rename line says them
            out['renamed'].append({'guid': o['guid'], 'old': _brief(o), 'new': _brief(n), 'fields': fields})
        elif fields:
            out['changed'].append(dict(_brief(n), fields=fields))
    out['counts'] = {k: len(out[k]) for k in ('added', 'removed', 'renamed', 'changed')}
    return out


# ----------------------------------------------------------------------------------------- the sides
def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def game_tables(folder):
    """{table: doc} of a channel folder."""
    return {p.stem: read_json(p) for p in sorted(Path(folder).glob('*.json'))} if Path(folder).is_dir() else {}


def git(root, *args):
    """git's stdout as bytes, or None when git fails."""
    try:
        r = subprocess.run(['git', '-C', str(root)] + list(args), capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def dashboard_pairs(root):
    """[(stem, old doc or None, new doc or None, same bytes?)] of every tracked dashboard/reference/*.json:
    git's HEAD against the file on disk."""
    listed = git(root, 'ls-files', '-z', '--', DASH_DIR)
    if listed is None:
        raise DiffError('git could not list %s in %s' % (DASH_DIR, root))
    out = []
    for name in sorted(x for x in listed.decode('utf-8').split('\0') if x):
        if not name.endswith('.json') or '/' in name[len(DASH_DIR) + 1:]:
            continue
        old_b = git(root, 'show', 'HEAD:%s' % name)
        p = Path(root) / name
        new_b = p.read_bytes() if p.is_file() else None
        same = old_b is not None and new_b is not None and old_b.replace(b'\r\n', b'\n') == new_b.replace(b'\r\n', b'\n')
        load = lambda b: json.loads(b.decode('utf-8')) if b is not None else None   # noqa: E731
        try:
            out.append((Path(name).stem, None if same else load(old_b), None if same else load(new_b), same))
        except ValueError as e:
            raise DiffError('%s is not JSON: %s' % (name, e))
    return out


def side_build(tables):
    """The version most of a side's tables carry, or '?'."""
    count = {}
    for doc in tables.values():
        b = ((doc or {}).get('_meta') or {}).get('build')
        v = b.get('version') if isinstance(b, dict) else b
        if v:
            count[str(v)] = count.get(str(v), 0) + 1
    return max(sorted(count), key=lambda v: count[v]) if count else '?'


# -------------------------------------------------------------------------------------------- report
def fmt(v):
    if v is MISSING:
        return '(absent)'
    if isinstance(v, bool) or v is None:
        return json.dumps(v)
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return '%.6g' % v
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, separators=(', ', ': '))
    return s if len(s) <= 80 else s[:77] + '...'


def _weight(c):
    """Sort weight of a field change: a percent's size, an inf for a number from 0, -1 for no number."""
    if 'dir' not in c:
        return -1.0
    return abs(c['pct']) if c.get('pct') is not None else float('inf')


def line_of(name, c):
    s = '%s: %s %s -> %s' % (name, c['field'], fmt(c.get('old', MISSING)), fmt(c.get('new', MISSING)))
    if 'dir' in c:
        if c.get('pct') is not None:
            s += ' (%+g %%, %s)' % (c['pct'], c['dir'])
        else:
            s += ' (%s%s, %s)' % ('+' if c['delta'] > 0 else '', fmt(c['delta']), c['dir'])
    return s


def _label(r):
    return '%s (%s)' % (r['name'], r.get('addr') or ('%s/%s' % (r['map'], r['key']) if r.get('map') else r['key']))


NO_CLONE = "The dashboard's own tables were not compared: this copy is not a Git clone, so it has no older ones."


def report(summary, tables, note=None):
    """The report's text; `note` is one line more under the count of tables."""
    f, t = summary['from'], summary['to']
    lines = ['# SC Guide changes: %s %s -> %s %s' % (f['channel'], f['build'], t['channel'], t['build']), '']
    changed = [d for d in tables if any(d['counts'].values())]
    lines.append('%d table(s) compared, %d with changes.' % (len(tables), len(changed)))
    if note:
        lines.append(note)
    for d in changed:
        c = d['counts']
        if d.get('side'):
            lines += ['', '## %s: a table on the %s side only (%d record(s)); its records are not listed'
                      % (d['table'], d['side'], c['added'] + c['removed'])]
            continue
        lines += ['', '## %s: %d added, %d removed, %d renamed, %d changed'
                  % (d['table'], c['added'], c['removed'], c['renamed'], c['changed'])]
        for r in d['renamed']:
            lines.append('renamed: %s -> %s' % (_label(r['old']), _label(r['new'])))
        recs = [(r['new']['name'], r['new']['key'], r['fields']) for r in d['renamed'] if r['fields']] + \
            [(r['name'], r['key'], r['fields']) for r in d['changed']]
        seen = {}
        for name, _k, _f in recs:
            seen[name] = seen.get(name, 0) + 1
        # a name two changed records share is followed by the record's key, so each line says which
        recs = [(name if seen[name] == 1 else '%s [%s]' % (name, key), fields) for name, key, fields in recs]
        recs.sort(key=lambda x: (-max(_weight(c) for c in x[1]), x[0]))
        for name, fields in recs:
            for c in sorted(fields, key=lambda c: (-_weight(c), c['field'])):
                lines.append(line_of(name, c))
        for r in d['added']:
            lines.append('added: %s' % _label(r))
        for r in d['removed']:
            lines.append('removed: %s' % _label(r))
    lines += ['', '## Touches you']
    if summary['touches'] is None:
        lines.append('No store yet (guide/data/user/): nothing listed.')
    elif not summary['touches']:
        lines.append('No changed, renamed or removed record is linked from the store.')
    else:
        for x in summary['touches']:
            lines.append('%s %s (%s): %s' % (x['what'], x['addr'], x['table'], ', '.join(x['where'][:5])
                                             + (' and %d more' % (len(x['where']) - 5) if len(x['where']) > 5 else '')))
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------------------------- run
SIDES_FROM, SIDES_TO = ('live', 'prev', 'ptu'), ('live', 'ptu')


def make(data, frm='prev', to='live', only=None, root=None, store_links=None):
    """(folder name, {file: text}, summary, [table diffs]) of a diff, made in memory. `store_links` is
    {address: [where]} of the store's links, or None when there is no store."""
    if frm not in SIDES_FROM or to not in SIDES_TO or frm == to:
        raise DiffError('a diff runs from live, prev or ptu to live or ptu, two different sides (not %s -> %s)' % (frm, to))
    data = Path(data)
    old_t, new_t = game_tables(data / 'game' / frm), game_tables(data / 'game' / to)
    if not old_t or not new_t:
        raise DiffError('no game tables in %s' % (data / 'game' / (frm if not old_t else to)))
    want = set(x.strip() for x in only.split(',') if x.strip()) if only else None
    diffs = []
    for t in sorted(set(old_t) | set(new_t)):
        if want is None or t in want:
            d = diff_table(t, old_t.get(t) or {}, new_t.get(t) or {})
            if t not in old_t or t not in new_t:
                d['side'] = 'new' if t not in old_t else 'old'      # a table on one side only
            diffs.append(d)
    cloned = root is None or (Path(root) / '.git').exists()          # a folder, or a worktree's file
    if to == 'live' and root is not None and cloned:
        for stem, o, n, same in dashboard_pairs(root):
            if want is not None and stem not in want and 'dashboard/' + stem not in want:
                continue
            d = diff_table('dashboard/' + stem, {} if same else (o or {}), {} if same else (n or {}))
            diffs.append(d)
    if want:
        unknown = sorted(w for w in want if w not in {d['table'] for d in diffs} and 'dashboard/' + w not in {d['table'] for d in diffs})
        if unknown:
            raise DiffError('no table %s on either side' % ', '.join(unknown))
    fb, tb = side_build(old_t), side_build(new_t)
    renames = {}
    if to == 'live':
        for d in diffs:
            for r in d['renamed']:
                a, b = r['old'].get('addr'), r['new'].get('addr')
                if a and b and a != b:
                    renames[a] = b
    touches = None
    if store_links is not None:
        touches = []
        for d in diffs:
            for what, recs in (('renamed', [r['old'] for r in d['renamed']]), ('changed', d['changed']),
                               ('removed', d['removed'])):
                for r in recs:
                    if r.get('addr') in store_links:
                        touches.append({'what': what, 'addr': r['addr'], 'table': d['table'],
                                        'where': sorted(store_links[r['addr']])})
    summary = {'from': {'channel': frm, 'build': fb}, 'to': {'channel': to, 'build': tb},
               'tables': {d['table']: d['counts'] for d in diffs}, 'renames': renames, 'touches': touches}
    folder = '%s__%s' % (SAFE.sub('_', fb).strip('_.') or 'unknown', SAFE.sub('_', tb).strip('_.') or 'unknown')
    if frm == 'ptu' or to == 'ptu':
        folder += '__' + ('%s_%s' % (frm, to))
    files = {}
    for d in diffs:
        files['%s.json' % d['table'].replace('/', '.')] = dump(d)
    files['summary.json'] = dump(summary)
    files['report.md'] = report(summary, diffs, None if cloned or to != 'live' else NO_CLONE)
    return folder, files, summary, diffs


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=1, sort_keys=False) + '\n'


def write(data, folder, files):
    """Write the files into guide/data/changes/<folder>/; remove that folder's other .json / .md files."""
    out = Path(data) / CHANGES / folder
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        p = out / name
        if not p.exists() or p.read_text(encoding='utf-8') != text:
            common.write_atomic(p, text)
    for p in out.iterdir():
        if p.is_file() and p.suffix in ('.json', '.md') and p.name not in files:
            p.unlink()
    return out


def latest_live(data):
    """The newest changes folder whose summary ends in live, or None."""
    best = None
    for s in Path(data, CHANGES).glob('*/summary.json'):
        doc = read_json(s) or {}
        if (doc.get('to') or {}).get('channel') == 'live':
            if best is None or s.stat().st_mtime > best.stat().st_mtime:
                best = s
    return best.parent if best else None
