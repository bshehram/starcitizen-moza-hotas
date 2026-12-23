"""scguide.kb.surface - the sites of a planet whose whole surface is one object container (task T1068).

Star Citizen 5.0's Nyx I is laid out in one file, `nyx1.socpak`: its own XML holds every site as a tree [game],
region (locationType 1) > town (2) > site (3) > tiles, each with its position, and beside it one small file per
site with the group that runs it and its no-weapons flags. Game.log prints the same entity names
(`cluster_ht_a_compound_l_003_high (Lone Spur)`), so a record's `code` is what the log shows [seen, 2026-12-19].

What is read, all [game]:

  <planet>.xml                     the tree: entityName, class, locationType
  entdata/*.entxml                 each entity's position (meters from the planet's center), size, tile container
  hcd/<guid>.xml                   the site's group (a Faction_HCD_* preset) and its green-zone flags
  <tile>.socpak, and every container it names: `subsumptionmissionlinkcomponent.xml` counts what missions can use
                                   there (its ids are LocationEntityDeclaration records), `*_editor.xml` names the
                                   objects (medical beds, freight elevator terminals, security turrets)

Method, not read: a container with `_int` in its file name is the inside of a building, every other one the
ground around it [inferred, from the file names]; a site's group decides friend or foe (GROUPS: the outlaw groups'
guard factions react Hostile by default, the lawful ones' Neutral [game]); the land is the word in the region's
entity name; altitude is the distance from the center less the planet's 1,000 km radius; latitude and longitude are
the container's own axes (z = the pole), which need not be the game's. What a tile holds is what its file places
there: what the server adds later does not show.

`places` is keyed by the place id of dashboard/reference/locations.json (its `slug` of the name) and extends that
table's places. Ground with no name of its own (campsites, 'Unoccupied Territory', meteorite fields, probes) gets no
record; each town and region counts it in `unnamed`.
"""
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter

from . import common

TABLE = 'surface_sites'
DECL = {TABLE: {'section': 'places', 'kinds': {'place': 'places'}, 'reads': ['LocationEntityDeclaration', 'AtmosphereStateTemplate',
                                                                                           'AtmosphericCompositionTemplate']}}

# the planets laid out this way: their container, and the place id, name and system of locations.json
PLANETS = [{'pak': 'data\\objectcontainers\\pu\\system\\nyx\\nyx1.socpak', 'place': 'nyx-i', 'name': 'Nyx I',
            'system': 'Nyx', 'radius': 1000000.0, 'air': 'Nyx1',
            # the plants its own ground data places (nyx1.ale's resource distributions, read by task T1067) [game]
            'plants': ['Gatala Fungus', 'Heart of the Woods', 'Pouchweed', 'Sunset Berry'],
            # its star-map record names no jurisdiction [game]; the log's last notice before the surface was "Entered
            # Ungoverned Jurisdiction", with none after it there [seen, Dec 19, 2026]
            'law': 'Nobody\'s law holds here: the star map names no jurisdiction for it, and the log last said '
                   '"Ungoverned" on the way down.'}]

# the preset of a site's hcd file -> (who runs it, friend or foe); the two generic ones have no name of their own
GROUPS = {
    'Shubin': ('Shubin Interstellar', 'friendly'), 'Rayari': ('Rayari Incorporated', 'friendly'),
    'Covalex': ('Covalex', 'friendly'), 'PeoplesAlliance': ("People's Alliance", 'friendly'),
    'Foxwell': ('Foxwell Enforcement', 'friendly'), 'GenericLawful': ('Independent settlers', 'friendly'),
    'FirstLegion': ('First Legion', 'hostile'), 'Moraine': ('Moraine', 'hostile'),
    'ShatteredBlade': ('Shattered Blade', 'hostile'), 'GenericUnlawful': ('Unaffiliated outlaws', 'hostile'),
    'TEMPLATE': (None, None),
}
# a site's or town's use, by the word of its entityName
USES = [('outlaw_supplycache', 'Outlaw supply cache'), ('securitypost', 'Security post'), ('compound', 'Fortified compound'),
        ('construction', 'Construction site'), ('extraction', 'Mine'), ('habitation', 'Settlement'),
        ('agriculture', 'Farm'), ('moisture', 'Moisture farm'), ('logistics', 'Cargo depot'), ('surveyance', 'Survey site'),
        ('science', 'Research site'), ('communications', 'Communications site'), ('campsite', 'Campsite'),
        ('game_logic', 'Open ground'), ('meteorite', 'Meteorite field'), ('probe', 'Probe'), ('cave', 'Cave'),
        ('easteregg', 'Memorial')]
TOWN_USES = {'_ht_a_xs_': 'Lone site', '_meteorite_probe_': 'Meteorite field'}
SIZES = {'xs': 'XS', 's': 'S', 'm': 'M', 'l': 'L', 'xl': 'XL'}
UNNAMED = ('Campsite', 'Unoccupied Territory', 'Survey Site', 'Cave', None)
PADS = {'Amenity_LandingPad_S': 'S', 'Amenity_LandingPad_M': 'M', 'Amenity_LandingPad_L': 'L', 'Amenity_LandingPad_XL': 'XL'}
PAD_TILE = re.compile(r'tile_ht_a_landing_pad_(\d+)m_', re.I)
FREIGHT = 'FreightElevatorKiosk'
MED = 'Bed_Medical_Location'
TURRET = re.compile(r'InvisibleItemPort_Turret_Automated_Energy_BalancingSize(\d+)')
GENERATOR = 'Destroyable_PowerGenerator'        # the start of every power generator's declaration
# what a mission can send the player to: the start of a LocationEntityDeclaration name -> words
TARGETS = [
    ('Destroyable_MunitionsCache', 'Munitions caches to destroy'), ('Destroyable_Supplies', 'Supplies to destroy'),
    (GENERATOR, 'Power generators to destroy'), ('Destroyable_GasStorage', 'Gas tanks to destroy'),
    ('Destroyable_ServerRack', 'Server racks to destroy'), ('Interactable_Terminal_DataDiagnostics', 'Diagnostics terminals'),
    ('Interactable_Terminal_Data', 'Data terminals'), ('Powerable_', 'Machines to power up'),
    ('Repairable_', 'Machines to repair'), ('SurveyLocation_POI', 'Survey points'),
    ('MissingPersonSpawnHelper', 'Missing-person spots'), ('DeliveryTarget_Locker', 'Delivery lockers'),
]
INSIDE = re.compile(r'_int(_|\.|$)', re.I)
PAREN = re.compile(r'\(([^()]*)\)')
OC = re.compile(rb'objectcontainers[\\/][\w\\/.\- ]+?\.socpak', re.I)

FIELDS = {
    'place': 'the place id, the one locations.json and the app use',
    'kind': 'region, town or site',
    'name': 'the name Game.log prints in brackets', 'code': 'the entity name as Game.log prints it',
    'body': 'the planet', 'system': 'the star system', 'use': 'what it is, from its entity name',
    'land': "the kind of land, from the region's entity name",
    'size': 'the size in its entity name, XS to XL', 'region': 'the region it lies in (place id)',
    'town': 'the town it belongs to (place id)',
    'map_name': "a town's name on the star map, which shows its sites and not the town: its guild hall's site, else its "
                'largest site', 'map_site': 'that site (place id)',
    'map_guess': 'true: the town has no guild hall, so its largest site is named, a guess',
    'run_by': 'who runs it, from its own file',
    'stance': "friendly or hostile: the standing reaction of that group's guards; none for nobody's ground",
    'armistice': 'true: weapons are off here, by its green-zone flags', 'pos': "meters from the planet's center, x y z",
    'lat': "degrees on the container's own axes", 'lon': "degrees on the container's own axes",
    'altitude': "meters over the planet's 1,000 km radius", 'radius': 'the size of its area, meters',
    'pads': 'landing pads by size, in the open', 'freight': 'freight elevators beside its pads',
    'guild_halls': 'guild halls: four career boards, two notice boards and two medical beds each',
    'med_beds': 'tier 1 medical beds (no respawn)', 'turrets': 'automated security turrets',
    'turret_sizes': 'the size of each of those turrets, the smallest first',
    'generators': 'power generators a mission can send the player to destroy, in the open and indoors',
    'outdoors': 'what missions can use in the open', 'indoors': 'what missions can use inside buildings',
    'guard_spots': 'where its people come out: in the open, indoors', 'sites': 'named sites in it',
    'overview': "the planet's text, made from what was counted", 'orbit': 'what hangs over the planet',
    'targets': 'what missions can use, how many in the open and how many indoors',
    'town_list': 'the towns, with what each has', 'towns': 'towns in the region', 'friendly': 'named sites in it run by lawful people',
    'hostile': 'named sites in it run by outlaws', 'unnamed': 'ground in it with no name of its own, by kind',
}


def slug(text):
    """build_reference.slug: the place id of a name."""
    return re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')


def name_of(entity):
    m = PAREN.search(entity or '')
    return re.sub(r'\s+', ' ', m.group(1)).strip() if m else None


def use_of(entity, kind):
    e = (entity or '').lower()
    if kind == 'town':
        for k, v in TOWN_USES.items():
            if k in e:
                return v
    return next((v for k, v in USES if k in e), None)


def size_of(entity):
    m = re.search(r'_ ?(xs|s|m|l|xl)_', (entity or '').split('(')[0].lower())     # three sites are "..._remote_ xs_001"
    return SIZES[m.group(1)] if m else None


def land_of(entity):
    m = re.match(r'sector_ht_a_([a-z]+)_\d', (entity or '').lower())
    return m.group(1) if m else None


def floats(text):
    v = [float(x) for x in (text or '').split(',') if x.strip()]
    return v if len(v) == 3 else None


def where(pos, radius):
    """(latitude, longitude, altitude) of a position on the planet's own axes."""
    r = math.sqrt(sum(c * c for c in pos)) or 1.0
    return (round(math.degrees(math.asin(pos[2] / r)), 2), round(math.degrees(math.atan2(pos[1], pos[0])), 2),
            int(round(r - radius)))


def container_key(path):
    p = (path or '').lower().replace('/', '\\').strip()
    return p if p.startswith('data\\') else 'data\\' + p


class Tiles:
    """What a tile's container holds, its nested containers included: read once each, through `read(pak)`, which
    gives {inner path: bytes} of a container's XML parts, or {} when the build has none."""

    def __init__(self, read, parse, declared):
        self.read, self.parse, self.declared = read, parse, declared
        self._own, self._all = {}, {}

    def own(self, pak):
        if pak not in self._own:
            links, counts, objects = set(), Counter(), Counter()
            for inner, blob in (self.read(pak) or {}).items():
                for m in OC.findall(blob):
                    links.add(container_key(m.decode('latin-1')))
                low = inner.lower()
                if low.endswith('subsumptionmissionlinkcomponent.xml'):
                    for e in self.parse(blob).iter('EntityCount'):
                        name = self.declared.get((e.get('id') or '').lower())
                        if name:
                            counts[name] += int(e.get('count') or 0)
                elif low.endswith('_editor.xml'):
                    for e in self.parse(blob).iter('Object'):
                        t = e.get('type') or ''
                        if FREIGHT in t or t.startswith(MED) or TURRET.match(t):
                            objects[t] += 1
            links.discard(pak)
            self._own[pak] = (sorted(links), counts, objects)
        return self._own[pak]

    def content(self, pak):
        """{'out': Counter, 'in': Counter, 'objects': Counter} over the tile and all it names."""
        if pak not in self._all:
            seen, todo = set(), [pak]
            out = {'out': Counter(), 'in': Counter(), 'objects': Counter()}
            while todo:
                p = todo.pop()
                if p in seen:
                    continue
                seen.add(p)
                links, counts, objects = self.own(p)
                out['in' if INSIDE.search(p.rsplit('\\', 1)[-1]) else 'out'].update(counts)
                out['objects'].update(objects)
                todo += links
            self._all[pak] = out
        return self._all[pak]


def targets(counts):
    """The words of what a mission can use, from {declaration name: count}, each once, in TARGETS' order."""
    got = set()
    for n, c in counts.items():
        w = next((w for k, w in TARGETS if n.startswith(k)), None)
        if w and c:
            got.add(w)
    return [w for _k, w in TARGETS if w in got]


def add_content(rec, paks, tiles):
    """The fields a record gets from its tiles."""
    out, inn, objects, pads = Counter(), Counter(), Counter(), Counter()
    halls = 0
    for pak in paks:
        c = tiles.content(pak)
        out.update(c['out'])
        inn.update(c['in'])
        objects.update(c['objects'])
        stem = pak.rsplit('\\', 1)[-1]
        m = PAD_TILE.search(stem)
        if m:
            size = [PADS[k] for k in c['out'] if k in PADS]
            pads[size[0] if len(size) == 1 else '%d m' % int(m.group(1))] += 1
        halls += 'guildhall' in stem
    order = {'S': 0, 'M': 1, 'L': 2, 'XL': 3}
    sizes = sorted(int(TURRET.match(t).group(1)) for t in objects.elements() if TURRET.match(t))
    spots = {'open': out.get('SpawnCloset', 0), 'indoors': sum(v for k, v in inn.items() if k.startswith('SpawnCloset'))}
    rec.update({
        'pads': {k: pads[k] for k in sorted(pads, key=lambda k: (order.get(k, 4), k))},
        'freight': sum(n for t, n in objects.items() if FREIGHT in t), 'guild_halls': halls,
        'med_beds': sum(n for t, n in objects.items() if t.startswith(MED)),
        'turrets': len(sizes), 'turret_sizes': sizes,
        'generators': sum(n for c in (out, inn) for t, n in c.items() if t.startswith(GENERATOR)),
        'outdoors': targets(out), 'indoors': targets(inn), 'guard_spots': spots if any(spots.values()) else {}})


def children(node):
    for c in node.findall('ChildObjectContainers'):
        yield from c.findall('Child')


def own_file(planet, files):
    """The container's own XML: `<stem>.xml` at its top."""
    stem = planet['pak'].rsplit('\\', 1)[-1].rsplit('.', 1)[0]
    got = next((b for k, b in files.items() if k.lower() == stem + '.xml'), None)
    if got is None:
        raise common.TableError('%s: %s holds no %s.xml' % (TABLE, planet['pak'], stem))
    return got


def read_planet(planet, files, parse, tiles):
    """{place id: record} of one planet's container: `files` = {inner path with /: bytes}, `parse` = bytes -> element."""
    root = parse(own_file(planet, files))
    ents, hcd = {}, {}
    for k, b in files.items():
        low = '/' + k.lower()
        if '/entdata/' in low and low.endswith('.entxml'):
            t = parse(b)
            oc = t.find('.//EntityComponentObjectContainer')
            size = t.find('EntityComponentLocation')
            ents[(t.get('EntityCryGUID') or '').lower()] = (
                floats(t.get('Pos')), container_key(oc.get('objectContainer')) if oc is not None else None,
                float(size.get('locationSize')) if size is not None and size.get('locationSize') else None)
        elif '/hcd/' in low and low.endswith('.xml'):
            t = parse(b)
            g = t.find('.//greenZoneSettings')
            hcd[low.rsplit('/', 1)[-1][:-4]] = (
                (t.get('presetRecordName') or '').split('Faction_HCD_')[-1] or None,
                g is not None and g.get('noFPSWeapons') == '1' and g.get('noShipWeapons') == '1')
    out, seen = {}, Counter()

    def new(node, kind, region, town, land):
        entity = node.get('entityName') or ''
        guid = (node.get('guid') or '').lower()
        pos, _pak, size = ents.get(guid) or (None, None, None)
        if pos is None:
            raise common.TableError('%s: %s (%s) has no entdata position' % (TABLE, entity, guid))
        preset, arm = hcd.get(guid) or (None, False)
        if preset is not None and preset not in GROUPS:
            raise common.TableError('%s: %s: the group preset %s is new; add it to GROUPS' % (TABLE, entity, preset))
        by, stance = GROUPS.get(preset, (None, None))
        lat, lon, alt = where(pos, planet['radius'])
        return {'name': name_of(entity), 'kind': kind, 'code': entity, 'body': planet['name'], 'system': planet['system'],
                'use': use_of(entity, kind), 'land': land, 'size': size_of(entity) if kind != 'region' else None,
                'region': region, 'town': town, 'run_by': by, 'stance': stance, 'armistice': arm or None,
                'pos': [int(round(c)) for c in pos], 'lat': lat, 'lon': lon, 'altitude': alt if kind != 'region' else None,
                'radius': int(round(size)) if size else None}

    def keep(rec):
        pid = slug(rec['name'])
        seen[pid] += 1
        if seen[pid] > 1:                       # a name used twice on the planet: the later one keeps its own record
            pid = '%s-%d' % (pid, seen[pid])
        rec['place'] = pid
        out[pid] = rec
        return pid

    def paks_of(node):
        got = [ents.get((n.get('guid') or '').lower()) for n in node.iter('Child') if n is not node]
        return [e[1] for e in got if e and e[1]]

    for reg in children(root):
        if reg.get('class') != 'BaseLocationTemplate':
            continue
        land = land_of(reg.get('entityName'))
        r = new(reg, 'region', None, None, land)
        if not r['name']:                       # the memorial: a region of its own with one unnamed spot in it
            r.update(name='%s memorial' % planet['name'], kind='site', use=use_of(r['code'], 'site'), altitude=None)
        rid = keep(r)
        r_unnamed, r_count = Counter(), Counter()
        for tw in children(reg):
            t = new(tw, 'town', rid, None, land)
            tid = keep(t) if t['name'] else None
            t_unnamed, t_count, t_sites = Counter(), Counter(), []
            for lo in children(tw):
                s = new(lo, 'site', rid, tid, land)
                if s['name'] in UNNAMED:
                    t_unnamed[s['use'] or 'Other'] += 1
                    continue
                keep(s)
                add_content(s, paks_of(lo), tiles)
                t_count[s['stance'] or 'nobody'] += 1
                t_sites.append(s)
            r_unnamed.update(t_unnamed)
            r_count.update(t_count)
            if tid is None:
                continue
            add_content(t, paks_of(tw), tiles)
            on_map, guess = map_site(t_sites)
            if on_map:
                t.update(map_name=on_map['name'], map_site=on_map['place'], map_guess=guess or None)
            good, bad = t_count['friendly'], t_count['hostile']
            t.update(sites=sum(t_count.values()), friendly=good, hostile=bad, unnamed=dict(sorted(t_unnamed.items())),
                     run_by=None, stance='mixed' if good and bad else 'friendly' if good else 'hostile' if bad else None)
            r_count['towns'] += 1
        if r['kind'] == 'region':
            r.update(sites=sum(r_count[k] for k in ('friendly', 'hostile', 'nobody')), towns=r_count['towns'],
                     friendly=r_count['friendly'], hostile=r_count['hostile'], unnamed=dict(sorted(r_unnamed.items())),
                     run_by=None, stance=None)
    keep_zero = ('lat', 'lon', 'altitude')
    return {k: {f: v for f, v in rec.items() if v is not None and (v not in ([], {}, 0) or f in keep_zero)}
            for k, rec in out.items()}


def map_site(sites):
    """(the site a town stands under on the star map, is it a guess), or (None, False) for a town with no named site.
    The map shows the names of the sites, not the towns' [told by the user, Dec 19, 2026, over Nyx I: "Burchard's Main
    Site" for Liar's Ford]. The site with the guild hall is the town's hub, the one a quantum jump ends at [seen]; a
    town without one is named by its largest site, which nobody has looked for on the map."""
    halls = [s for s in sites if s.get('guild_halls')]
    best = min(halls or sites, key=lambda s: (-(s.get('radius') or 0), s['name']), default=None)
    return best, best is not None and not halls


def in_orbit(root):
    """How many terraformers and ship graveyards the container hangs over the planet."""
    c = Counter()
    for n in children(root):
        e = (n.get('entityName') or '').lower()
        if n.get('class') == 'LocationObjectContainer':
            c['terraformers' if 'terraformer' in e else 'ship_graveyards' if 'shipgraveyard' in e else 'other'] += 1
    return dict(sorted(c.items()))


def target_totals(root, files, parse, tiles):
    """[{what, open, indoors}] over every placed tile: where what a mission can send the player to stands."""
    got = {}
    for k, b in files.items():
        if '/entdata/' not in '/' + k.lower() or not k.lower().endswith('.entxml'):
            continue
        oc = parse(b).find('.//EntityComponentObjectContainer')
        if oc is None:
            continue
        c = tiles.content(container_key(oc.get('objectContainer')))
        for side in ('out', 'in'):
            for n, v in c[side].items():
                w = next((w for p, w in TARGETS if n.startswith(p)), None)
                if w:
                    got.setdefault(w, {'out': 0, 'in': 0})[side] += v
    return [{'what': w, 'open': got[w]['out'], 'indoors': got[w]['in']} for _p, w in TARGETS if w in got]


def air_of(src, ctx, name):
    """{gases, pressure, temperature in Celsius, humidity} of the planet's atmosphere records, {} without them."""
    out = {}
    for r in ctx.by_struct('AtmosphereStateTemplate'):
        if common.short(r['name']) == name:
            s = (src.record(r, 3) or {}).get('state') or {}
            if isinstance(s.get('temperature'), (int, float)):
                out['temperature'] = int(round(s['temperature'] - 273.15))
            out['pressure'], out['humidity'] = s.get('pressure'), s.get('humidity')
    for r in ctx.by_struct('AtmosphericCompositionTemplate'):
        if common.short(r['name']) == name:
            gases = ((src.record(r, 4) or {}).get('composition') or {}).get('gases') or []
            parts = {common.short(g.get('gasParams') or ''): g.get('parts') or 0 for g in gases if g}
            total = sum(parts.values())
            out['gases'] = {k: round(100.0 * v / total, 1) for k, v in parts.items() if total}
    return {k: v for k, v in out.items() if v not in (None, {})}


def overview(p, rows):
    """The planet's own text, from what was counted."""
    towns = [r for r in rows.values() if r['kind'] == 'town']
    big = [r for r in towns if r.get('use') != 'Lone site']
    halls = [r for r in big if r.get('guild_halls')]
    sites = [r for r in rows.values() if r['kind'] == 'site']
    foes = sum(1 for r in sites if r.get('stance') == 'hostile')
    lands = sorted({r['land'] for r in rows.values() if r['kind'] == 'region' and r.get('land')})
    air = p.get('air') or {}
    out = ['%s has %d regions, %d towns and %d lone sites, %d named sites in all. Its lands: %s.'
           % (p['name'], p['kinds'].get('region', 0), len(big), len(towns) - len(big), len(sites), ', '.join(lands))]
    if air.get('gases') and 'temperature' in air:
        out.append('Its air is %s, at a pressure of %s and a base temperature of %d \u00b0C; each land and the weather '
                   'move that. By those figures it can be breathed (a reading, not a test).'
                   % (', '.join('%g %% %s' % (v, re.sub(r'(?<!^)([A-Z])', r' \1', k).lower()) for k, v in air['gases'].items()
                                if v >= 1), air.get('pressure'), air['temperature']))
    if any(r.get('map_name') for r in towns):
        out.append('The star map names a town\'s main site, not the town (seen in play, Dec 19, 2026), so a town leads with '
                   'that name here, its own in brackets. A name with a "?" is the largest site of a town with no guild '
                   'hall: a guess.')
    out.append('Where to land: %d towns have a guild hall, with the four guild career boards, two notice boards and two '
               'medical beds; weapons are off at the hall\'s own site, not in the whole town. Open pads take every size, %d of them '
               'with a freight elevator. '
               'No site holds a shop, a ship terminal, fuel, repairs or a cash terminal in the files: come with a full '
               'tank.' % (len(halls), p['totals']['freight']))
    out.append('Friend or foe: lawful sites and outlaw ones stand in the same town (%d and %d of the named sites). %s '
               'have no guild hall: they are built round fortified compounds.'
               % (len([r for r in sites if r.get('stance') == 'friendly']), foes,
                  ', '.join(sorted(r['name'] for r in big if not r.get('guild_halls'))) or 'No town'))
    out.append('In the open: supplies, munitions caches, generators and gas tanks that missions target stand outside '
               'almost without exception; server racks, data terminals and stolen goods are inside buildings.')
    if p.get('law'):
        out.append(p['law'])
    if p.get('plants'):
        out.append('Plants in its ground data: %s.' % ', '.join(p['plants']))
    return out


def build(ctx):
    src = ctx.src
    census = common.Census()
    struct = DECL[TABLE]['reads'][0]
    for s in DECL[TABLE]['reads']:
        census.db(s, ctx.count(s))
        if s != struct:
            census.keep(s, ctx.count(s))       # read whole, one kept per planet named
    declared = {}
    for r in ctx.by_struct(struct):
        if r.get('guid'):
            declared[r['guid'].lower()] = common.short(r['name'])
        census.keep(struct)
    read = getattr(src, 'container', None) or (lambda _pak: {})
    parse = getattr(src, 'parse_xml', None) or ET.fromstring
    tiles = Tiles(read, parse, declared)
    places, planets = {}, {}
    for planet in PLANETS:
        files = {k.replace('\\', '/'): v for k, v in (read(planet['pak']) or {}).items()}
        if not files:
            continue                            # a fixture without it, or a build before 5.0
        rows = read_planet(planet, files, parse, tiles)
        places.update(rows)
        sites = [r for r in rows.values() if r['kind'] == 'site']
        root = parse(own_file(planet, files))
        p = planets[planet['place']] = {
            'place': planet['place'], 'name': planet['name'], 'container': planet['pak'].replace('\\', '/'),
            'air': air_of(src, ctx, planet['air']), 'plants': planet['plants'], 'law': planet['law'], 'orbit': in_orbit(root),
            'totals': {k: sum(r.get(k) or 0 for r in sites) for k in ('guild_halls', 'med_beds', 'freight', 'turrets')},
            'stances': dict(sorted(Counter(r.get('stance') or 'nobody' for r in sites).items())),
            'kinds': dict(sorted(Counter(r['kind'] for r in rows.values()).items()))}
        towns = sorted((r for r in rows.values() if r['kind'] == 'town' and r.get('use') != 'Lone site'),
                       key=lambda r: (rows[r['region']]['name'], r['name']))
        places[planet['place']] = {
            'place': planet['place'], 'kind': 'planet', 'name': planet['name'], 'body': planet['name'],
            'system': planet['system'], 'overview': overview(p, rows),
            'orbit': ['%d %s' % (n, k.replace('_', ' ')) for k, n in p['orbit'].items() if k != 'other'],
            'targets': target_totals(root, files, parse, tiles),
            'town_list': [{'town': 'place:%s' % common.make_id(r['place']), 'use': r.get('use'), 'region': rows[r['region']]['name'],
                           'land': r.get('land'), 'guild_hall': 'yes' if r.get('guild_halls') else 'no',
                           'pads': ', '.join('%s x %s' % (n, s) for s, n in (r.get('pads') or {}).items()) or 'none',
                           'beds': r.get('med_beds', 0), 'friendly': r.get('friendly', 0), 'hostile': r.get('hostile', 0)}
                          for r in towns]}
    meta = {'census': census.as_meta(), 'fields': {}, 'other_fields': {'places': FIELDS},
            'counts': {'places': len(places), 'planets': len(planets)}}
    return {'_meta': meta, 'records': {}, 'planets': planets, 'places': dict(sorted(places.items()))}


TABLES = {TABLE: build}
