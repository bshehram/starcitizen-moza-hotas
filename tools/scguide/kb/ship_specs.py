"""scguide.kb.ship_specs - the `ship_specs` table: what each vehicle class is built of (plan T854, K4).

One record per vehicle class, keyed by the id rule over the class key `dashboard/reference/ships.json`
uses (`class` holds the key as the game spells it), kind `ship`: its total health, the flight figures of
the flight controller its stock loadout fits (IFCSParams), its hydrogen and quantum fuel, its thrusters,
its shield controller, the signal multipliers of its armor, the stock loadout tree port by port (a link
`ship_item:<id>` on every item of a type the K3 tables hold, when the item has an English name) and the
paints the stock loadout fits. Mass, hull-part health and the ports' own tags are in the vehicle XMLs,
which are encrypted [game, T853]: not read.

Also kind `ship_item`, things a player buys or earns that ship_components does not hold (the lead's
ruling of 2026-12-15, T863): every flight blade (a flight controller whose class or name says Blade,
with its figures) and every paint (its fit: the ship family its RequiredTags name [game]).

What is kept and what is left out, per record type (AttachDef Type.SubType; the census, R-K2):
  - a vehicle (NOITEM_Vehicle.*): `template` when its class says _Template, `no_name` when no English
    name is found (VehicleComponentParams.vehicleName, then StaticEntityClassData displayParams.name,
    then AttachDef Localization Name), else kept. AI, unmanned, tutorial and no-interior classes and the
    salvage debris are kept with a `variant` mark read from the class name or folder (plan 4.2: the
    700-odd AI and derelict classes behind a filter) [the meaning of each suffix: inferred].
  - a ship-bound part (flight controller, thruster, fuel, quantum and external tank, intake, shield
    controller): kept when a kept vehicle's stock loadout carries it (its figures are that vehicle's);
    else the reason of the left-out vehicle that carries it; else `placeholder` when the record carries
    the game's placeholder component, else `internal_part` (a ship internal no player holds by itself).
    A flight blade is kept as a record of its own.
  - a paint: `template` / `no_name` as a vehicle, else kept.
A class key of `ships.json` with no vehicle record fails the table (never a skip). When `ships.json`'s
`_meta.build` is another build than the one read, the failure says first that the input is stale: build the
dashboard tables from that build before this table (`lost_keys_error`; on the ptu channel they stay LIVE's, so
the table waits for LIVE). Seen on the 5.0 PTU (13441759): 17 of LIVE's keys have no record [PTU build,
provisional] (T909).

Links to other tables, by those tables' own rules (ruling T876 sections 4 and 7, stage K4b):
  - a loadout item of a K3 type links `ship_item:<id>` only when ship_items.left_out_reason gives no reason for
    it (the function imported: the K3 tables keep exactly those); else the node keeps `item` and `type` and
    gains `left_out`, the reason.
  - a record's maker (`maker`, `links.maker`) is written only when its AttachDef Manufacturer names a record
    places_extra keeps as a maker (places_extra.maker_reason, imported). A reference that is a GUID (a record
    not in the database), names no SCItemManufacturer record, or names one places_extra leaves out (a paint's
    logo in common.PAINT_LOGO_DIR, a placeholder, no name) writes neither; then, when that record's English
    name equals the name of exactly one kept maker, that maker is written and linked instead, and when it has
    a name that equals none, the name alone is written as `maker_name`. Nothing is matched by likeness.
    `_meta.makers` counts the records of each case.
"""
import re
from collections import Counter

from . import common, places_extra, ship_items

TABLE = 'ship_specs'
DECL = {TABLE: {'section': 'ships', 'kinds': {'ship': 'records', 'ship_item': 'records'},
                'reads': ['EntityClassDefinition (NOITEM_Vehicle, FlightController, MainThruster, '
                          'ManneuverThruster, FuelTank, QuantumFuelTank, ExternalFuelTank, FuelIntake, '
                          'ShieldController, Paints)']}}
GENERATOR_EXTRA = [ship_items.__file__, places_extra.__file__]   # their keep rules decide this table's links
GUID_RE = re.compile(r'\A[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z', re.I)

VEHICLE = 'NOITEM_Vehicle'
VEHICLE_WORD = {'Vehicle_Spaceship': 'ship', 'Vehicle_GroundVehicle': 'ground vehicle',
                'Vehicle_PowerSuit': 'power suit'}
FC, PAINT = 'FlightController', 'Paints'
PART_TYPES = ('FlightController', 'MainThruster', 'ManneuverThruster', 'FuelTank', 'QuantumFuelTank',
              'ExternalFuelTank', 'FuelIntake', 'ShieldController')
# the item types the K3 tables hold (plan 4.3: ship_components, ship_weapons), K3's own list imported: a loadout
# item of one of these types that K3 keeps (ship_items.left_out_reason) gets a link ship_item:<id>; the compile
# checks the target exists. Until T886 this was a copy of the list that lacked GroundVehicleMissileLauncher and
# UtilityTurret (85 loadout nodes with no link on 4.10.201.48085, T884's finding).
ITEM_TYPES = frozenset(ship_items.TABLE_OF)
TEMPLATE_RE = re.compile(r'_Template($|_)', re.I)
BLADE_RE = re.compile(r'blade', re.I)
VARIANTS = ((re.compile(r'_AI_|_PU_AI', re.I), 'ai'), (re.compile(r'_Unmanned', re.I), 'unmanned'),
            (re.compile(r'_Tutorial', re.I), 'tutorial'), (re.compile(r'_NoInterior', re.I), 'no interior'))
PLACEHOLDER_COMP = 'ItemResourceContainerPlaceholderParams'
LOADOUT_DEPTH = 40           # a vehicle read this deep (build_reference's FIT_DEPTH): every nested loadout
NO_FIT = 'not in the readable files (the vehicle XMLs are encrypted)'

FIELDS = {
    'class': 'the class key as the game spells it (ships.json keys its rows by it; the id is its lower case)',
    'vehicle': 'ship, ground vehicle or power suit (the record\'s AttachDef SubType)',
    'variant': 'a mark read from the class name or folder: ai (_AI_, _PU_AI), unmanned, tutorial, no interior, '
               'salvage debris (entities/salvagable/); absent on a player\'s class [the meaning: inferred]',
    'item': 'for kind ship_item: flight blade or paint',
    'maker': 'the maker\'s code (the short name of an SCItemManufacturer record places_extra keeps); for a record '
             'whose Manufacturer is no kept maker (a paint\'s logo, a GUID), the one kept maker of the same English '
             'name, else absent',
    'maker_name': 'the English name of the record\'s Manufacturer when that is no kept maker and its name equals no '
                  'kept maker\'s name (a paint\'s logo named after the paint); no link',
    'size': 'the record\'s AttachDef Size',
    'health': 'total health, SHealthComponentParams.Health (hull-part health is in the encrypted vehicle XML)',
    'flight.controller': 'the flight controller the figures are read from (for a ship: the one its stock loadout fits)',
    'flight.scm_speed': 'IFCSParams.scmSpeed, m/s',
    'flight.boost_forward': 'IFCSParams.boostSpeedForward, m/s',
    'flight.boost_backward': 'IFCSParams.boostSpeedBackward, m/s',
    'flight.max_speed': 'IFCSParams.maxSpeed, m/s',
    'flight.angular_velocity.x': 'IFCSParams.maxAngularVelocity.x, degrees a second (x pitch [inferred])',
    'flight.angular_velocity.y': 'IFCSParams.maxAngularVelocity.y, degrees a second (y roll [inferred])',
    'flight.angular_velocity.z': 'IFCSParams.maxAngularVelocity.z, degrees a second (z yaw [inferred])',
    'flight.boost_capacitor': 'IFCSParams.afterburner.capacitorMax, the boost capacitor (the record\'s unit)',
    'flight.boost_regen': 'IFCSParams.afterburner.capacitorRegenPerSec, capacitor regained a second',
    'fuel.hydrogen_scu': 'the stock FuelTank tanks\' ResourceContainer capacity summed, SCU',
    'fuel.quantum_scu': 'the stock QuantumFuelTank tanks\' capacity summed, SCU',
    'fuel.external_scu': 'the stock ExternalFuelTank tanks\' capacity summed, SCU',
    'fuel.intake_rate': 'the stock FuelIntake intakes\' SCItemFuelIntakeParams.fuelPushRate summed (the record\'s unit)',
    'thrusters.*': 'per SCItemThrusterParams.thrusterType (Main, Retro, ...) of the stock thrusters: `n` how many, '
                   '`thrust` their thrustCapacity summed (the record\'s unit, newtons [inferred])',
    'shield.face_type': 'SCItemShieldEmitterParams.FaceType of the stock shield controller (Bubble, Quadrant, ...)',
    'shield.max_reallocation': 'SCItemShieldEmitterParams.MaxReallocation',
    'shield.reconfiguration_cooldown': 'SCItemShieldEmitterParams.ReconfigurationCooldown, seconds',
    'signature.ir': 'the stock armor\'s SCItemVehicleArmorParams.signalInfrared, a multiplier',
    'signature.em': 'the stock armor\'s signalElectromagnetic, a multiplier',
    'signature.cs': 'the stock armor\'s signalCrossSection, a multiplier',
    'loadout[].port': 'the item port\'s name (the stock loadout, port by port, in the record\'s order; absent when the record gives an empty one)',
    'loadout[].item': 'the class fitted there, as the record names it (absent: an empty port)',
    'loadout[].type': 'the fitted record\'s AttachDef Type.SubType (absent: the reference names no record)',
    'loadout[].link': 'ship_item:<id> when the item is of a type the K3 tables hold and they keep it '
                      '(ship_items.left_out_reason gives no reason)',
    'loadout[].left_out': 'for an item of a type the K3 tables hold that they leave out: the reason (no_name, '
                          'template, placeholder); no link',
    'loadout[].under': 'the loadout nested under this item, the same shape',
    'loadout[].under[].*': 'a nested entry: port, item, type, link, left_out and under as above, at any depth',
    'paints': 'the English names of the paints the stock loadout fits',
    'fits': 'for a paint: the tags its RequiredTags names, the ship family it fits [game]',
    'fits_note': 'for a paint whose RequiredTags is empty: ' + NO_FIT,
    'links.maker': 'maker:<id> of the maker (written with `maker`, never with `maker_name`)',
    'links.items': 'every ship_item:<id> of the stock loadout, once each, sorted',
}


def comps(d):
    return [c for c in (d or {}).get('Components') or [] if isinstance(c, dict)]


def comp(d, t):
    return next((c for c in comps(d) if c.get('_type') == t), None)


def attach(d):
    return (comp(d, 'SAttachableComponentParams') or {}).get('AttachDef') or {}


def num(v):
    """A figure as written (int when whole), None for anything not a number."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return int(v) if float(v).is_integer() else round(float(v), 6)


def put(out, key, v):
    """out[key] = v unless v is absent (None, '', {}, []): a figure the record lacks is left out (R-K5)."""
    if v is None or v == '' or v == {} or v == []:
        return
    out[key] = v


def vehicle_name(src, d):
    v = comp(d, 'VehicleComponentParams') or {}
    keys = [v.get('vehicleName')]
    for s in (d or {}).get('StaticEntityClassData') or []:
        keys.append(((s or {}).get('displayParams') or {}).get('name'))
    keys.append((attach(d).get('Localization') or {}).get('Name'))
    return next((n for n in (common.name_of(src, k) for k in keys if k) if n), None)


class Reader:
    """The entity classes of the source, read once: AttachDef per record, and each part's data on demand."""

    def __init__(self, ctx):
        self.src = ctx.src
        self.recs = ctx.by_struct('EntityClassDefinition')
        self.by_full = {r['name']: r for r in self.recs}
        self.by_short = {}
        for r in self.recs:
            self.by_short.setdefault(common.short(r['name']).lower(), r)
        self.att, self._data = {}, {}
        for it in ctx.items().all:          # the run's one item index (T879): AttachDef read once per run
            self.att[it.rec['name']] = it.ad or {}

    def kind(self, name):
        a = self.att.get(name) or {}
        return a.get('Type'), a.get('SubType')

    def data(self, name, depth=8):
        if name not in self._data:
            self._data[name] = self.src.record(self.by_full[name], depth) or {}
        return self._data[name]

    def resolve(self, entry):
        """The full record name a loadout entry fits, the text it names when that is no record, or None."""
        ref = entry.get('entityClassReference')
        if isinstance(ref, str) and ref in self.by_full:
            return ref, True
        cls = entry.get('entityClassName')
        if isinstance(cls, str) and cls.strip():
            r = self.by_short.get(cls.strip().lower())
            return (r['name'], True) if r else (cls.strip(), False)
        if isinstance(ref, str) and ref:
            r = self.by_short.get(common.short(ref).lower())
            return (r['name'], True) if r else (common.short(ref), False)
        return None, False


def entries_of(d):
    lo = comp(d, 'SEntityComponentDefaultLoadoutParams') or {}
    return ((lo.get('loadout') or {}).get('entries')) or []


def walk(rd, entries, carried, links, owner):
    """The loadout tree as records (port, item, type, link or left_out, under); `carried` gets every record fitted."""
    out = []
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        port = e.get('itemPortName')
        if port is not None and not isinstance(port, str):
            raise common.ShapeError(owner, 'loadout entry itemPortName', 'not a text: %r' % (port,))
        node = {}
        put(node, 'port', port)                 # an entry with an empty port name (seen on AI classes) has none
        name, known = rd.resolve(e)
        if name:
            node['item'] = common.short(name)
            if known:
                carried.append(name)
                t, st = rd.kind(name)
                put(node, 'type', '%s.%s' % (t, st) if t else None)
                if t in ITEM_TYPES:             # K3's own keep rule: a link only to a record its tables keep
                    why = ship_items.left_out_reason(rd.src, rd.by_full[name], rd.att[name])
                    if why:
                        node['left_out'] = why
                    else:
                        node['link'] = 'ship_item:%s' % common.make_id(name)
                        links.add(node['link'])
        put(node, 'under', walk(rd, ((e.get('loadout') or {}).get('entries')), carried, links, owner))
        out.append(node)
    return out


def flight_of(ifcs, controller):
    out = {'controller': controller}
    for key, field in (('scm_speed', 'scmSpeed'), ('boost_forward', 'boostSpeedForward'),
                       ('boost_backward', 'boostSpeedBackward'), ('max_speed', 'maxSpeed')):
        put(out, key, num(ifcs.get(field)))
    av = ifcs.get('maxAngularVelocity') or {}
    put(out, 'angular_velocity', {a: num(av.get(a)) for a in 'xyz' if num(av.get(a)) is not None})
    ab = ifcs.get('afterburner') or {}
    put(out, 'boost_capacitor', num(ab.get('capacitorMax')))
    put(out, 'boost_regen', num(ab.get('capacitorRegenPerSec')))
    return out


def capacity(d):
    return num((((comp(d, 'ResourceContainer') or {}).get('capacity')) or {}).get('standardCargoUnits'))


def add(total, v):
    return v if total is None else (total if v is None else num(total + v))


def specs(rd, carried):
    """flight, fuel, thrusters, shield and signature from the parts a vehicle carries."""
    out, fuel, thr = {}, {}, {}
    for name in carried:
        t, _st = rd.kind(name)
        if t == FC and 'flight' not in out:
            ifcs = comp(rd.data(name), 'IFCSParams')
            if ifcs:
                out['flight'] = flight_of(ifcs, common.short(name))
        elif t in ('FuelTank', 'QuantumFuelTank', 'ExternalFuelTank'):
            key = {'FuelTank': 'hydrogen_scu', 'QuantumFuelTank': 'quantum_scu', 'ExternalFuelTank': 'external_scu'}[t]
            fuel[key] = add(fuel.get(key), capacity(rd.data(name)))
        elif t == 'FuelIntake':
            rate = num((comp(rd.data(name), 'SCItemFuelIntakeParams') or {}).get('fuelPushRate'))
            fuel['intake_rate'] = add(fuel.get('intake_rate'), rate)
        elif t in ('MainThruster', 'ManneuverThruster'):
            p = comp(rd.data(name), 'SCItemThrusterParams') or {}
            kind = p.get('thrusterType') if isinstance(p.get('thrusterType'), str) and p.get('thrusterType') else t
            g = thr.setdefault(kind, {'n': 0})
            g['n'] += 1
            th = add(g.get('thrust'), num(p.get('thrustCapacity')))
            put(g, 'thrust', th)
        elif t == 'ShieldController' and 'shield' not in out:
            p = comp(rd.data(name), 'SCItemShieldEmitterParams') or {}
            s = {}
            put(s, 'face_type', p.get('FaceType') if isinstance(p.get('FaceType'), str) else None)
            put(s, 'max_reallocation', num(p.get('MaxReallocation')))
            put(s, 'reconfiguration_cooldown', num(p.get('ReconfigurationCooldown')))
            put(out, 'shield', s)
        elif t == 'Armor' and 'signature' not in out:
            p = comp(rd.data(name), 'SCItemVehicleArmorParams') or {}
            s = {}
            for key, field in (('ir', 'signalInfrared'), ('em', 'signalElectromagnetic'), ('cs', 'signalCrossSection')):
                put(s, key, num(p.get(field)))
            put(out, 'signature', s)
    put(out, 'fuel', {k: v for k, v in fuel.items() if v is not None})
    put(out, 'thrusters', thr)
    return out


def variant_of(name, rec):
    if '/entities/salvagable/' in (rec.get('file') or '').lower():
        return 'salvage debris'
    return next((word for rx, word in VARIANTS if rx.search(name)), None)


class Makers:
    """The SCItemManufacturer records of the source, judged by places_extra's maker rule (maker_reason,
    imported): which a record may link to, and the one kept maker of each English name."""

    def __init__(self, ctx):
        self.src = ctx.src
        self.recs = {r['name']: r for r in ctx.by_struct('SCItemManufacturer')}
        self.kept, self.name_of, self.counts = set(), {}, Counter()
        names = {}
        for rname, r in self.recs.items():
            d = places_extra.maker_data(self.src, r)
            name, _why = places_extra.maker_name(self.src, d)
            self.name_of[rname] = name
            if places_extra.maker_reason(self.src, r, d) is None:
                self.kept.add(rname)
                names.setdefault(name, []).append(rname)
        self.by_name = {n: rs[0] for n, rs in names.items() if len(rs) == 1}

    def of(self, ref):
        """(the maker record to write and link, or None; the English name to write as maker_name, or None)
        for a record's AttachDef Manufacturer, and counts the case."""
        if not isinstance(ref, str) or not ref or ref.lower().endswith('.none'):
            self.counts['none_named'] += 1
            return None, None
        if GUID_RE.match(common.short(ref)):
            self.counts['guid'] += 1                  # the reader names a reference to no record by its GUID
            return None, None
        if ref in self.kept:
            self.counts['kept_maker'] += 1
            return ref, None
        if ref not in self.recs:
            self.counts['no_record'] += 1             # names no SCItemManufacturer record of the source
            return None, None
        name = self.name_of[ref]
        if name is None:
            self.counts['no_name'] += 1
            return None, None
        if name in self.by_name:
            self.counts['same_name_maker'] += 1
            return self.by_name[name], None
        self.counts['name_only'] += 1
        return None, name


def base(r, kind, name, att, makers):
    out = {'id': common.make_id(r['name']), 'guid': r.get('guid'), 'kind': kind, 'name': name,
           'class': common.short(r['name'])}
    mk, mk_name = makers.of(att.get('Manufacturer'))
    if mk:
        out['maker'] = common.short(mk)
        out['links'] = {'maker': ['maker:%s' % common.make_id(mk)]}
    put(out, 'maker_name', mk_name)
    put(out, 'size', num(att.get('Size')))
    return out


def build(ctx):
    rd = Reader(ctx)
    makers = Makers(ctx)
    census = common.Census()
    rtype = {n: '%s.%s' % rd.kind(n) for n in rd.att if rd.kind(n)[0] in (VEHICLE, PAINT) + PART_TYPES}
    for t, n in _counts(rtype).items():
        census.db(t, n)
    records, carried_by, reason_of = {}, {}, {}

    def keep(rec):
        if rec['id'] in records:
            raise common.ShapeError(rec['src']['record'], 'id', 'id %s is also %s' % (rec['id'], records[rec['id']]['class']))
        records[rec['id']] = rec

    for name in sorted(n for n in rtype if rd.kind(n)[0] == VEHICLE):
        r, d = rd.by_full[name], rd.data(name, LOADOUT_DEPTH)
        cls = common.short(name)
        vname = vehicle_name(rd.src, d)
        why = 'template' if TEMPLATE_RE.search(cls) else ('no_name' if not vname else 'placeholder' if common.placeholder_name(vname) else None)
        carried, links = [], set()
        tree = walk(rd, entries_of(d), carried, links, name)
        for part in carried:
            carried_by.setdefault(part, set()).add(why or 'kept')
        if why:
            census.leave_out(rtype[name], why)
            reason_of[name] = why
            continue
        rec = base(r, 'ship', vname, attach(d), makers)
        rec['vehicle'] = VEHICLE_WORD.get(rd.kind(name)[1], rd.kind(name)[1])
        put(rec, 'variant', variant_of(cls, r))
        put(rec, 'health', num((comp(d, 'SHealthComponentParams') or {}).get('Health')))
        rec.update(specs(rd, carried))
        paints = sorted({common.name_of(rd.src, (rd.att[p].get('Localization') or {}).get('Name')) or common.short(p)
                         for p in carried if rd.kind(p)[0] == PAINT})
        put(rec, 'paints', paints)
        put(rec, 'loadout', tree)
        if links:
            rec.setdefault('links', {})['items'] = sorted(links)
        rec['src'] = {'record': name, 'file': r.get('file')}
        keep(rec)
        census.keep(rtype[name])

    for name in sorted(n for n in rtype if rd.kind(n)[0] != VEHICLE):
        t = rd.kind(name)[0]
        r, att = rd.by_full[name], rd.att[name]
        cls = common.short(name)
        label = common.name_of(rd.src, (att.get('Localization') or {}).get('Name'))
        blade = t == FC and 'kept' not in carried_by.get(name, ()) and bool(BLADE_RE.search(cls) or BLADE_RE.search(label or ''))
        if t == PAINT or blade:
            why = 'template' if TEMPLATE_RE.search(cls) else ('no_name' if not label else 'placeholder' if common.placeholder_name(label) else None)
            if why:
                census.leave_out(rtype[name], why)
                continue
            rec = base(r, 'ship_item', label, att, makers)
            if t == PAINT:
                rec['item'] = 'paint'
                tags = sorted(set(str(att.get('RequiredTags') or '').split()))
                if tags:
                    rec['fits'] = tags
                else:
                    rec['fits_note'] = NO_FIT
            else:
                rec['item'] = 'flight blade'
                ifcs = comp(rd.data(name), 'IFCSParams')
                if ifcs:
                    rec['flight'] = flight_of(ifcs, cls)
            rec['src'] = {'record': name, 'file': r.get('file')}
            keep(rec)
            census.keep(rtype[name])
            continue
        whys = carried_by.get(name, set())
        if 'kept' in whys:
            census.keep(rtype[name])
        elif whys:
            census.leave_out(rtype[name], sorted(whys)[0])
        elif comp(rd.data(name, 3), PLACEHOLDER_COMP):
            census.leave_out(rtype[name], 'placeholder')
        else:
            census.leave_out(rtype[name], 'internal_part')

    reused = ctx.reused('ships') or {}
    ships = reused.get('ships') or {}
    accounted = {common.short(n).lower() for n in rtype if rd.kind(n)[0] == VEHICLE}
    lost = sorted(k for k in ships if k.lower() not in accounted)
    if lost:
        raise common.TableError(lost_keys_error(lost, reused, ctx))
    meta = {'census': census.as_meta(), 'fields': FIELDS, 'makers': dict(sorted(makers.counts.items())),
            'inputs': common.inputs_hash([ctx.reused_path('ships')]),
            'ships_json': {'keys': len(ships),
                           'kept': sum(1 for k in ships if common.make_id(k) in records),
                           'left_out': dict(sorted(Counter(reason_of[n] for n in (('EntityClassDefinition.' + k) for k in ships)
                                                           if n in reason_of).items()))},
            'generated_by': 'tools/guide.py kb build (do not edit by hand)'}
    return {'_meta': meta, 'records': dict(sorted(records.items()))}


def lost_keys_error(lost, reused, ctx):
    """The failure for class keys of ships.json with no vehicle record (still a failure, never a skip: T909).
    When ships.json states a build and the source another, the input is stale and the text says so first, with
    what to do: the dashboard's tables are built from the build read before this table (on the ptu channel they
    are LIVE's, and are not rebuilt from the PTU). Otherwise, or when either build is not known, the keys alone."""
    keys = '%d class key(s) of ships.json have no vehicle record: %s' % (
        len(lost), ', '.join(lost[:5]) + (', ...' if len(lost) > 5 else ''))
    theirs = str((reused.get('_meta') or {}).get('build') or '')
    ours = common.build_of(ctx.src).get('version', '')
    if not (theirs and ours) or theirs == ours:
        return keys
    head = ('ships.json is from build %s and the game read is build %s: a stale input, so this table is not written. '
            % (theirs, ours))
    if ctx.channel == 'ptu':
        todo = ('On the ptu channel the reused tables are LIVE\'s (%s), not rebuilt from the PTU: this table waits for '
                'the build to reach LIVE. ' % ctx.reused_path('ships').parent)
    else:
        todo = ('Build the dashboard tables from build %s first (python dashboard/reference/build_reference.py, '
                'the game closed), then this table. ' % ours)
    return head + todo + keys


def _counts(rtype):
    out = {}
    for t in rtype.values():
        out[t] = out.get(t, 0) + 1
    return out


TABLES = {TABLE: build}
