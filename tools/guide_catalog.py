#!/usr/bin/env python3
"""guide_catalog.py - every crafting blueprint in the installed game, as one data table (the catalog tool).

Its `build` command writes the whole catalog to the file its --out names, a research command since the
cutover of 2026-12-15 (no file by default, and no reader of one; SC Guide's own blueprint table is
`python tools/guide.py kb build --only blueprints`, which runs the same Builder with no SCMDB extract):
one entry per CraftingBlueprintRecord in the game's record database, with the item it makes,
each slot of its recipe (what it takes, how much, and what the input's quality changes), the pools
that hold it and everything in the data that hands those pools out (contracts, event tiers), plus an
index per resource (what each ore is for) and one per display name (what a "Received Blueprint:
<name>" line in Game.log points to). The shape is described field by field in SHAPE below.

Its `dashboard` command writes dashboard/reference/crafting.json (tracked) for the side-screen dashboard:
per ore, how many of the game's player blueprints take it, of which kinds, the stats its quality moves and
the items that take the most of it, a slim extract of the same catalog built in memory. It never reads the
SCMDB extract, so the tracked table is game data alone and the same on a clone that holds no extract.
The table's fields are described in its own _meta.lookup (CRAFTING_LOOKUP below).

Its `blueprints` command writes dashboard/reference/blueprints.json (tracked) for the dashboard's Crafting
view and blueprint table: one row per player blueprint, with what it makes,
the first tier's time and needs, the stats the needs' quality moves, the pools that hold it and whether
every player has it from the start. Built the same way, from the game alone (never the SCMDB extract, no
git-ignored file). Not to be confused with the whole catalog `build` writes. Its fields are in its own
_meta.lookup (BLUEPRINTS_LOOKUP below).

Read-only sources: Data\\Game2.dcb and the English global.ini inside Data.p4k (through the DataCore
reader of dashboard/reference/build_reference.py), dashboard/reference/ores.json (only to name ores
the way the dashboard does), and optionally guide/data/scmdb.json, an extract this script's
`scmdb` command makes from an SCMDB snapshot on disk. Nothing goes online.

Usage (from the project root):
    python tools/guide_catalog.py build --out FILE    write the whole catalog to FILE (--out is required)
    python tools/guide_catalog.py build --out FILE --check   build in memory; exit 0 when FILE is current,
                                                       1 when it would change (writes nothing)
    python tools/guide_catalog.py scmdb --from DIR    compare the game's data with an SCMDB snapshot
                                                       (merged-*.json and crafting_blueprints-*.json
                                                       saved in DIR), write the extract that `build`
                                                       reads, and print the differences
    python tools/guide_catalog.py dashboard        write dashboard/reference/crafting.json
    python tools/guide_catalog.py dashboard --check   build in memory; exit 0 when the table is current,
                                                       1 when it would change (writes nothing)
    python tools/guide_catalog.py blueprints       write dashboard/reference/blueprints.json
    python tools/guide_catalog.py blueprints --check  the same check for that table
Options: --p4k PATH (Data.p4k elsewhere), --out FILE, --ores FILE, --scmdb FILE (an extract; not for
`dashboard` or `blueprints`), --fixture FILE (an invented record set instead of the game; the tests use it).
After a game patch: python dashboard/reference/build_reference.py first (ores are named from its ores.json),
then `dashboard` and `blueprints` (and `build --out FILE` when the whole catalog is wanted).

A run that changes nothing keeps the old `generated` date, so two runs on one build give identical
bytes. Every file is written through a temporary file beside it and a rename; a run sweeps only the
temporary files of runs that have ended, so two runs at once do not break each other. Needs the game
installed for `build` and `scmdb` (or --fixture), and a zstd decoder (Python 3.14+, or
`python -m pip install zstandard`); run it with plain `python`, not `python -I`.
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
import re
import struct
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent                  # ...\mappings\tools
ROOT = HERE.parent                                      # ...\mappings
SCMDB_FILE = ROOT / 'guide' / 'data' / 'scmdb.json'    # git-ignored; not in guide/data/ref/, whose every .json is a layer
ORES_FILE = ROOT / 'dashboard' / 'reference' / 'ores.json'
TODAY = datetime.date.today().isoformat()

CONTRACT_LISTS = ('contracts', 'introContracts', 'serviceBeaconContracts', 'PVPBountyContract', 'legacyContracts')
CLASSES = {
    'player': 'Makes an item a player can carry, wear or fit (every category but MissionItem), and is not a '
              'template file nobody hands out.',
    'mission': 'Category MissionItem: a carryable mission object (collector materials, a microsatellite, a '
               'prototype ship component), crafted for a contract, not for the player.',
    'internal': 'Makes no item: the generic dismantle recipe (no category, no entity class).',
    'other': "A player category, but the file sits in a $templates folder and no pool or default list holds "
             "it (a template, not obtainable as far as the data shows), or the item it names is no record of "
             "this build.",
}
UNITS = {
    'SCU': 'CraftingCost_Resource stores its amount as an SStandardCargoUnit (field standardCargoUnits): '
           'standard cargo units of that resource.',
    'count': 'CraftingCost_Item stores its amount as a plain integer: that many of the item (a hand-mined '
             'gem, a piece of Saldynium ore, a Yormandi eye).',
    'cSCU': 'SCentiCargoUnit (centiSCU), if a recipe ever stores one (none in 4.10.3).',
    'uSCU': 'SMicroCargoUnit (microSCU), if a recipe ever stores one (none in 4.10.3).',
}
QUANTITY_UNITS = {'SStandardCargoUnit': ('standardCargoUnits', 'SCU'),
                  'SCentiCargoUnit': ('centiSCU', 'cSCU'),
                  'SMicroCargoUnit': ('microSCU', 'uSCU')}
RANGE_KINDS = {'CraftingGameplayPropertyModifierValueRange_Linear': 'linear',
               'CraftingGameplayPropertyModifierValueRange_LinearIntegerAdditive': 'additive'}
RANGE_FIELDS = {'startQuality': 'q0', 'endQuality': 'q1', 'modifierAtStart': 'm0', 'modifierAtEnd': 'm1',
                'additiveModifierAtStart': 'a0', 'additiveModifierAtEnd': 'a1'}
SOURCES = {
    'game': 'Read from the installed game files for this build: Data\\Game2.dcb records and '
            'Data\\Localization\\english\\global.ini in Data.p4k.',
    'ref': 'A community source, named and dated on the entry (SCMDB, scmdb.net, through the extract in '
           'guide/data/scmdb.json).',
}
NOTES = [
    'Amounts are as the game stores them (32-bit floats, rounded to 6 decimals by the reader). Only '
    'craft_s, pool_weight, pool_size, systems, the description header split, class, obtain and the two '
    'indexes are worked out.',
    "A pool entry's odds per draw would be weight / pool_weight; whether a blueprint already owned is "
    'skipped is not in the data.',
    "An award's `on` names the true flags of BlueprintRewards.missionResults by the values of the file's "
    'EMissionResult enum, in order (listed in _meta.enums); that the five flags are indexed by that enum is '
    'a reading (the count and the names match). SCMDB reads index 0 as complete and index 1 as accept [ref].',
    "A tier's `choose` is how many of its slots the recipe fills (mandatoryCost.count). Most recipes fill "
    'every slot; the ones that fill fewer are listed in _meta.fill_some: any `choose` of those slots will do.',
    'Reading, not a game fact: `source` counts an award as not released when its contract or handler is '
    'notForRelease or workInProgress, when the contract template is (template_not_for_release, '
    'template_work_in_progress), when the contract generates no instances (max_instances 0, seen only on '
    "an event's contract), or when a temporary blueprint's modifier is not enabled. The flags themselves "
    'are copied as stored on every award.',
    'A shared display name (names[...].unique false) cannot tell its records apart: never take the first '
    'record of the list as the one a "Received Blueprint" line meant.',
    'An item with no English name in global.ini gets a name made from its record (item.name_src "record"); '
    'such names are left out of the names index, since no game text can carry them.',
    "A scenario's `enabled` is its schedule.enabled in the files; it does not say whether CIG runs the "
    'scenario on the live servers.',
    'No recipe stores an output count; results is null except on 37 magazines, which store an empty list.',
    'Categories have no display names in the game; the record name is the category.',
]


# =========================================================================== small helpers
def short(name):
    """'CraftingBlueprintRecord.BP_CRAFT_X' -> 'BP_CRAFT_X'; None stays None."""
    if not name:
        return name
    return name.split('.', 1)[1] if '.' in name else name


def valid_text(s):
    return bool(s) and not s.startswith('@') and not s.startswith('<=')


def as_num(x):
    """An integral float comes out as an int (1710.0 -> 1710); anything else as it is."""
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


def text_bytes(path):
    """A text file's bytes with CRLF read as LF, so a CRLF and an LF checkout hash the same."""
    return Path(path).read_bytes().replace(b'\r\n', b'\n')


GENERATOR_HASH = hashlib.sha256(text_bytes(__file__)).hexdigest()[:12]
# every key the 4.10.3 descriptions open with is one to four capitalized words ("Item Type",
# "Temp. Rating", "Max. Integrity"); a sentence with a colon in it is not a header
HEADER_RE = re.compile(r'^([A-Z][A-Za-z.]*(?: [A-Z][A-Za-z.]*){0,3}): (\S.*?)\s*$')


def split_description(desc):
    """The game's item description -> ({'Item Type': ..., 'Grade': ...}, the rest). The header is the
    run of 'Key: value' lines the description opens with; the game writes line breaks as a literal
    backslash-n."""
    lines = (desc or '').replace('\\n', '\n').split('\n')
    header, i = {}, 0
    while i < len(lines):
        m = HEADER_RE.match(lines[i])
        if not m:
            break
        header[m.group(1)] = m.group(2)
        i += 1
    body = '\n'.join(lines[i:]).strip()
    return header, body


def lower_priority():
    """Yield to the game: below-normal priority on Windows, nice +5 elsewhere. Best effort."""
    try:
        if os.name == 'nt':
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00004000)    # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(5)
    except (OSError, AttributeError, ImportError):
        pass


# =========================================================================== record sources
ENUMS = ('EMissionResult',)


def read_enums(dc):
    """Every enum of a DataCore v8 file: {name: [value names in order]}. The enum table (8 bytes each:
    name offset, value count, first value) follows the property table; the value names are blob
    offsets in the enum-option array that ends where the text table starts."""
    B = dc.B
    c = struct.unpack_from('<26i', B, 16)
    n_struct, n_prop, n_enum, n_enumopt = c[0], c[1], c[2], c[23]
    o = 16 + 26 * 4 + n_struct * 16 + n_prop * 12
    opt0 = dc.text0 - 4 * n_enumopt
    out = {}
    for i in range(n_enum):
        name_off, cnt, first = struct.unpack_from('<iHH', B, o + i * 8)
        out[dc.blob(name_off)] = [dc.blob(struct.unpack_from('<i', B, opt0 + 4 * (first + k))[0]) for k in range(cnt)]
    return out


class GameSource:
    """The installed build, read through dashboard/reference/build_reference.py's Game (Data.p4k ->
    Game2.dcb memory-mapped, global.ini). Labels are decoded line by line, as UTF-8 or, for a line
    that is not, as Windows-1252, so a stray degree sign does not turn into a replacement mark."""

    def __init__(self, p4k):
        sys.path.insert(0, str(ROOT / 'dashboard' / 'reference'))
        sys.path.insert(0, str(ROOT / 'tools'))
        import build_reference as br    # noqa: E402  (the repo's DataCore v8 reader)
        import gamedata                 # noqa: E402
        self.game = br.Game(Path(p4k))
        self.build = dict(self.game.build)
        self.records = self.game.dc.records
        self.by_name = self.game.dc.by_name
        self.enums = {k: v for k, v in read_enums(self.game.dc).items() if k in ENUMS}
        raw = self.game.arc.read(gamedata.LABELS_ENTRY) or b''
        self.labels = {}
        for line in raw.split(b'\n'):
            try:
                s = line.decode('utf-8')
            except UnicodeDecodeError:
                s = line.decode('cp1252', 'replace')
            key, sep, val = s.lstrip('﻿').partition('=')
            if sep:
                self.labels[key.split(',')[0].strip().lower()] = val.strip()

    def record(self, rec, depth=12):
        return self.game.dc.record(rec, depth)

    def label(self, key):
        if not key:
            return ''
        if key.startswith('@'):
            return self.labels.get(key[1:].lower(), '')
        return key

    def container(self, pak):
        """{inner path: bytes} of the XML parts of one stored .socpak of the archive, {} when it has none."""
        base, inner = self.game.arc.socpak_files(pak)
        return {e[0].replace('\\', '/'): self.game.arc.socpak_read(base, e) for k, e in (inner or {}).items()
                if k.endswith(('.xml', '.entxml'))}

    @staticmethod
    def parse_xml(blob):
        """The root element of an XML part, plain or CryXmlB."""
        import gamedata
        if blob[:7] == b'CryXmlB':
            return gamedata.cryxml_to_tree(blob)
        return ET.fromstring(blob)

    def close(self):
        self.game.close()


class FixtureSource:
    """An invented record set in one JSON file: {"build": {...}, "labels": {...}, "records":
    [{"name", "struct", "file", "guid", "data"}, ...]}. `data` is the record as the reader would
    return it (references as record names)."""

    def __init__(self, path):
        doc = json.loads(Path(path).read_text(encoding='utf-8'))
        self.build = doc.get('build') or {'version': 'fixture', 'change': '0'}
        self.labels = {k.lower(): v for k, v in (doc.get('labels') or {}).items()}
        self.enums = doc.get('enums') or {}
        self.containers = doc.get('containers') or {}      # {socpak: {inner path: XML text}}
        self.records, self._data = [], {}
        for r in doc.get('records') or []:
            rec = {'name': r['name'], 'struct': r['struct'], 'file': r.get('file', ''), 'guid': r.get('guid', '')}
            self.records.append(rec)
            self._data[r['name']] = r.get('data') or {'_type': r['struct']}
        self.by_name = {r['name']: r for r in self.records}

    def container(self, pak):
        return {k: v.encode('utf-8') for k, v in (self.containers.get(pak) or {}).items()}

    def record(self, rec, depth=12):
        name = rec['name'] if isinstance(rec, dict) else rec
        d = self._data.get(name)
        return copy.deepcopy(d) if d is not None else None

    def label(self, key):
        if not key:
            return ''
        if key.startswith('@'):
            return self.labels.get(key[1:].lower(), '')
        return key

    def close(self):
        pass


# =========================================================================== the builder
class Builder:
    def __init__(self, src, ores=None, scmdb=None):
        self.src = src
        self.ores = ores or {}
        self.scmdb = scmdb or {}
        self.unhandled = Counter()
        self.by_struct = defaultdict(list)
        for r in src.records:
            self.by_struct[r['struct']].append(r)
        self._cache = {}
        self._tags = None
        self.feeders = defaultdict(list)     # ScenarioProgress record -> the contracts that add points to it
        self._load_resources()

    # ---------------------------------------------------------------- lookups
    def text(self, key):
        t = self.src.label(key) if key else ''
        return t if valid_text(t) else ''

    def rec(self, name, depth=3):
        if not name:
            return None
        k = (name, depth)
        if k not in self._cache:
            self._cache[k] = self.src.record(name, depth)
        return self._cache[k]

    def note_type(self, where, t):
        self.unhandled['%s: %s' % (where, t)] += 1

    def _load_resources(self):
        self.res = {}
        raw_of = defaultdict(list)
        for r in self.by_struct['ResourceType']:
            d = self.src.record(r, 1) or {}
            s = short(r['name'])
            name = self.text(d.get('displayName'))
            self.res[s] = {'name': name or s, 'refined': short(d.get('refinedVersion'))}
            if d.get('refinedVersion'):
                raw_of[short(d['refinedVersion'])].append(s)
        by_raw = {}
        for k in sorted(self.ores):
            v = self.ores[k] or {}
            if v.get('resource'):
                by_raw.setdefault(v['resource'], k)
        self.ore_of = {}
        for s in self.res:
            ore = by_raw.get(s)
            if ore is None:
                for raw in sorted(raw_of.get(s, [])):
                    if raw in by_raw:
                        ore = by_raw[raw]
                        break
            self.ore_of[s] = ore

    def resource_name(self, s):
        return (self.res.get(s) or {}).get('name') or s

    def tags(self):
        if self._tags is None:
            parent, names = {}, {}
            for r in self.by_struct['Tag']:
                d = self.src.record(r, 1) or {}
                names[r['name']] = d.get('tagName')
                for ch in d.get('children') or []:
                    if ch:
                        parent[ch] = r['name']
            self._tags = (parent, names)
        return self._tags

    def system_of_tag(self, tag):
        """The star system a location tag sits under: the tag just below the one named 'System'."""
        parent, names = self.tags()
        cur, seen = tag, set()
        while cur and cur not in seen:
            seen.add(cur)
            up = parent.get(cur)
            if up and names.get(up) == 'System':
                return names.get(cur)
            cur = up
        return None

    def smo_system(self, name):
        d = self.rec(name, 1) or {}
        t = d.get('locationHierarchyTag')
        return self.system_of_tag(t) if t else None

    def locality(self, name):
        k = ('locality', name)
        if k not in self._cache:
            d = self.rec(name, 1) or {}
            systems = {self.smo_system(x) for x in d.get('availableLocations') or [] if x}
            self._cache[k] = (short(name), sorted(s for s in systems if s))
        return self._cache[k]

    def scenario(self, name):
        if not name:
            return None
        d = self.rec(name, 3) or {}
        sched = d.get('schedule') or {}
        return {'scenario': short(name), 'name': d.get('name'), 'enabled': sched.get('enabled')}

    def standing(self, name):
        if not name:
            return None
        d = self.rec(name, 1) or {}
        return {'rank': short(name), 'name': self.text(d.get('displayName')), 'value': d.get('minReputation')}

    def faction(self, name):
        if not name:
            return None
        d = self.rec(name, 1) or {}
        return {'record': short(name), 'name': self.text(d.get('displayName'))}

    def item(self, entity):
        """What a blueprint makes, or what an item cost is, from its EntityClassDefinition."""
        k = ('item', entity)
        if k in self._cache:
            return self._cache[k]
        d = self.rec(entity, 6)
        out = {'entity': short(entity), 'name': '', 'type': None, 'subtype': None, 'size': None,
               'grade': None, 'manufacturer': None, 'header': {}, 'description': ''}
        resource = None
        if d is None:
            out['missing'] = True
        for c in (d or {}).get('Components') or []:
            if not c:
                continue
            if c.get('_type') == 'SAttachableComponentParams':
                a = c.get('AttachDef') or {}
                loc = a.get('Localization') or {}
                out['name'] = self.text(loc.get('Name'))
                out['type'], out['subtype'] = a.get('Type'), a.get('SubType')
                out['size'], out['grade'] = a.get('Size'), a.get('Grade')
                if a.get('Manufacturer'):
                    m = self.rec(a['Manufacturer'], 3) or {}
                    out['manufacturer'] = {'code': m.get('Code') or short(a['Manufacturer']),
                                           'name': self.text((m.get('Localization') or {}).get('Name'))}
                out['header'], out['description'] = split_description(self.text(loc.get('Description')))
            elif c.get('_type') == 'ResourceContainer' and resource is None:
                for e in c.get('defaultComposition') or []:
                    if e and e.get('entry'):
                        resource = short(e['entry'])
                        break
        self._cache[k] = (out, resource)
        return self._cache[k]

    # ---------------------------------------------------------------- recipes
    def effects(self, contexts, where):
        out = []
        for c in contexts or []:
            if not c:
                continue
            t = c.get('_type')
            if t != 'CraftingCostContext_ResultGameplayPropertyModifiers':
                continue
            lst = c.get('gameplayPropertyModifiers') or {}
            if lst.get('_type') != 'CraftingGameplayPropertyModifiers_List':
                self.note_type(where + ' modifier list', lst.get('_type'))
            for m in lst.get('gameplayPropertyModifiers') or []:
                if not m:
                    continue
                if m.get('_type') != 'CraftingGameplayPropertyModifierCommon':
                    self.note_type(where + ' modifier', m.get('_type'))
                stat = short(m.get('gameplayPropertyRecord'))
                pdef = self.rec(m.get('gameplayPropertyRecord'), 2) or {}
                ranges = []
                for v in m.get('valueRanges') or []:
                    if v is None:
                        ranges.append(None)
                        continue
                    kind = RANGE_KINDS.get(v.get('_type'))
                    if kind is None:
                        self.note_type(where + ' range', v.get('_type'))
                        kind = v.get('_type')
                    rr = {'kind': kind}
                    for f, val in v.items():
                        if f != '_type':
                            rr[RANGE_FIELDS.get(f, f)] = as_num(val)
                    ranges.append(rr)
                out.append({'stat': stat, 'label': self.text(pdef.get('propertyName')),
                            'ranges': ranges if any(x is not None for x in ranges) else None})
        return out

    def option(self, o, where):
        t = o.get('_type')
        mq = o.get('minQuality')
        if t == 'CraftingCost_Resource':
            q = o.get('quantity') or {}
            field, unit = QUANTITY_UNITS.get(q.get('_type'), (None, None))
            if field is None:
                self.note_type(where + ' quantity', q.get('_type'))
            s = short(o.get('resource'))
            out = {'kind': 'resource', 'resource': s, 'name': self.resource_name(s), 'ore': self.ore_of.get(s),
                   'amount': q.get(field) if field else None, 'unit': unit, 'min_quality': mq}
        elif t == 'CraftingCost_Item':
            info, res = self.item(o.get('entityClass'))
            out = {'kind': 'item', 'entity': short(o.get('entityClass')), 'name': info['name'],
                   'resource': res, 'ore': self.ore_of.get(res) if res else None,
                   'amount': o.get('quantity'), 'unit': 'count', 'min_quality': mq}
        elif t == 'CraftingCost_Select':
            return {'kind': 'select', 'choose': o.get('count'),
                    'options': [self.option(x, where) for x in o.get('options') or [] if x]}
        else:
            self.note_type(where + ' option', t)
            return {'kind': t}
        for c in o.get('context') or []:
            if c and c.get('_type') == 'CraftingCostContext_QuantityMultiplier':
                out['multiplier'] = c.get('multiplier')
            elif c and c.get('_type') != 'CraftingCostContext_ResultGameplayPropertyModifiers':
                self.note_type(where + ' option context', c.get('_type'))
        eff = self.effects(o.get('context'), where)
        if eff:
            out['effects'] = eff
        return out

    def slot(self, s, where):
        if s.get('_type') != 'CraftingCost_Select':
            # a bare cost where a slot is expected: one unnamed slot holding it
            return {'slot': None, 'name': '', 'choose': 1, 'options': [self.option(s, where)], 'effects': []}
        ni = s.get('nameInfo') or {}
        for c in s.get('context') or []:
            if c and c.get('_type') not in ('CraftingCostContext_ResultGameplayPropertyModifiers',):
                self.note_type(where + ' slot context', c.get('_type'))
        return {'slot': ni.get('debugName'), 'name': self.text(ni.get('displayName')), 'choose': s.get('count'),
                'options': [self.option(o, where) for o in s.get('options') or [] if o],
                'effects': self.effects(s.get('context'), where)}

    def tier(self, t, where):
        rc = (t or {}).get('recipe') or {}
        costs = rc.get('costs') or {}
        ct = costs.get('craftTime') or {}
        craft = as_num((ct.get('days') or 0) * 86400 + (ct.get('hours') or 0) * 3600 + (ct.get('minutes') or 0) * 60
                       + (ct.get('seconds') or 0)) if ct else None
        mc = costs.get('mandatoryCost') or {}
        composition = None
        for c in mc.get('context') or []:
            if c and c.get('_type') == 'CraftingCostContext_ResultCompositionInclusion':
                composition = c.get('option')
            elif c:
                self.note_type(where + ' recipe context', c.get('_type'))
        if mc.get('_type') == 'CraftingCost_Select':
            slots = [self.slot(s, where) for s in mc.get('options') or [] if s]
            choose = mc.get('count')
        elif mc:
            slots, choose = [self.slot(mc, where)], 1
        else:
            slots, choose = [], None
        optional = [self.slot(s, where) for s in costs.get('optionalCosts') or [] if s]
        res = rc.get('results')
        results = None if res is None else [x for x in res.get('results') or []]
        if rc.get('processSpecificData') is not None:
            self.note_type(where + ' recipe process', rc['processSpecificData'].get('_type'))
        r = t.get('research')
        research = None if r is None else {'costs': r.get('researchCosts'), 'unlock': r.get('unlockRequirements')}
        return {'craft_s': craft, 'composition': composition, 'choose': choose, 'slots': slots,
                'optional': optional, 'results': results, 'research': research}

    # ---------------------------------------------------------------- awards
    def prereqs(self, plist, at):
        regions, systems, req = [], set(), []
        for p in plist or []:
            if not p:
                continue
            t = p.get('_type')
            if t == 'ContractPrerequisite_Locality':
                name, lsys = self.locality(p.get('localityAvailable'))
                if name:
                    regions.append(name)
                systems.update(lsys)
            elif t == 'ContractPrerequisite_Location':
                loc = p.get('locationAvailable')
                s = self.smo_system(loc) if loc else None
                if s:
                    systems.add(s)
                req.append({'kind': 'location', 'location': short(loc),
                            'name': self.text((self.rec(loc, 1) or {}).get('name')), 'at': at})
            elif t == 'ContractPrerequisite_CompletedContractTags':
                _parent, names = self.tags()
                e = {'kind': 'completed_tags',
                     'tags': [names.get(x) or short(x) for x in (p.get('requiredCompletedContractTags') or {}).get('tags') or [] if x],
                     'count': p.get('requiredCountValue')}
                excl = [names.get(x) or short(x) for x in (p.get('excludedCompletedContractTags') or {}).get('tags') or [] if x]
                if excl:
                    e['excluded'] = excl
                    e['excluded_count'] = p.get('excludedCountValue')
                e['at'] = at
                req.append(e)
            elif t == 'ContractPrerequisite_CrimeStat':
                req.append({'kind': 'crimestat', 'min': as_num(p.get('minCrimeStat')),
                            'max': as_num(p.get('maxCrimeStat')), 'at': at})
            elif t == 'ContractPrerequisite_Reputation':
                f = self.faction(p.get('factionReputation')) or {}
                req.append({'kind': 'reputation', 'faction': f.get('name') or f.get('record'),
                            'scope': short(p.get('scope')), 'min': self.standing(p.get('minStanding')),
                            'max': self.standing(p.get('maxStanding')), 'exclude': p.get('exclude'), 'at': at})
            elif t == 'ContractPrerequisite_LocationProperty':
                req.append({'kind': 'location_property', 'property': p.get('propertyVariableName'),
                            'level': p.get('locationLevelType'), 'at': at})
            else:
                self.note_type('prerequisite', t)
                req.append({'kind': short(t) if t and '.' in t else t, 'at': at})
        return regions, systems, req

    def tag_systems(self, overrides):
        out = set()
        for prop in (overrides or {}).get('propertyOverrides') or []:
            v = (prop or {}).get('value') or {}
            if v.get('_type') != 'MissionPropertyValue_Location':
                continue
            for mc in v.get('matchConditions') or []:
                for ts in (mc or {}).get('tagSearch') or []:
                    for tg in (ts or {}).get('positiveTags') or []:
                        s = self.system_of_tag(tg) if tg else None
                        if s:
                            out.add(s)
        return out

    @staticmethod
    def sparam(po, name):
        for s in (po or {}).get('stringParamOverrides') or []:
            if s and s.get('param') == name and s.get('value'):
                return s['value']
        return None

    def on_names(self, flags):
        """BlueprintRewards.missionResults -> the EMissionResult names of its true flags (an index as
        text when the enum is not in the file)."""
        names = self.src.enums.get('EMissionResult') or []
        return [names[i] if i < len(names) else str(i) for i, f in enumerate(flags or []) if f]

    @staticmethod
    def bparam(po, name):
        for s in (po or {}).get('boolParamOverrides') or []:
            if s and s.get('param') == name:
                return s.get('value')
        return None

    def contract_awards(self):
        """Every blueprint pool a contract hands out, with the contract's context."""
        awards = defaultdict(list)
        for r in self.by_struct['ContractGenerator']:
            gname = short(r['name'])
            d = self.src.record(r, 12) or {}
            gen_scen = d.get('required_active_scenarios') or []
            for h in d.get('generators') or []:
                if not h:
                    continue
                hp = h.get('contractParams') or {}
                hgiver = self.sparam(hp, 'Contractor')
                avail = h.get('defaultAvailability') or {}
                h_regions, h_systems, h_req = self.prereqs(avail.get('prerequisites'), 'handler')
                for key in CONTRACT_LISTS:
                    for c in h.get(key) or []:
                        if not c:
                            continue
                        found = []
                        for x in (c.get('contractResults') or {}).get('contractResults') or []:
                            if x and x.get('_type') == 'BlueprintRewards' and x.get('blueprintPool'):
                                found.append(('contract', x))
                        po = c.get('paramOverrides') or {}
                        subs = [s for s in c.get('subContracts') or [] if s]
                        for src_mods in [po, hp] + subs:
                            for m in (src_mods or {}).get('modifierOverrides') or []:
                                if m and m.get('_type') == 'MissionModifier_TemporaryBlueprint' and m.get('blueprintPool'):
                                    found.append(('temporary', m))
                        scen = []
                        for sname in list(gen_scen) + list(h.get('required_active_scenarios') or []) + \
                                list(c.get('required_active_scenarios') or []):
                            if sname and all(x['scenario'] != short(sname) for x in scen):
                                scen.append(self.scenario(sname))
                        released = not (h.get('notForRelease') or c.get('notForRelease')
                                        or h.get('workInProgress') or c.get('workInProgress'))
                        tmpl = (self.rec(c['template'], 1) or {}) if c.get('template') else {}
                        t_nfr, t_wip = bool(tmpl.get('notForRelease')), bool(tmpl.get('workInProgress'))
                        max_inst = (c.get('generationParams') or {}).get('maxInstances')
                        released = released and not (t_nfr or t_wip) and max_inst != 0
                        for plug in c.get('contractPlugins') or []:
                            if plug and plug.get('_type') == 'SContractPlugin_SScenarioProgress' and \
                                    plug.get('scenarioProgressRecord'):
                                self.feeders[short(plug['scenarioProgressRecord'])].append(
                                    {'generator': gname, 'contract': (c.get('debugName') or '').strip(),
                                     'released': released, 'scenarios': scen})
                        if not found:
                            continue
                        be = self.rec(c['missionBrokerEntry'], 6) if c.get('missionBrokerEntry') else None
                        if be is not None:
                            title = self.sparam(po, 'Title') or be.get('title')
                            giver = self.sparam(po, 'Contractor') or hgiver or be.get('missionGiver')
                        else:
                            title = self.sparam(po, 'Title') or self.sparam(hp, 'Title')
                            giver = self.sparam(po, 'Contractor') or hgiver
                        c_regions, c_systems, c_req = self.prereqs(c.get('additionalPrerequisites'), 'contract')
                        tag_sys = self.tag_systems(po)
                        variants, v_systems = [], set()
                        for s in subs:
                            s_regions, s_systems, s_req = self.prereqs(s.get('additionalPrerequisites'), 'variant')
                            v_systems |= s_systems
                            stitle = self.sparam(s, 'Title')
                            variants.append({'regions': s_regions, 'systems': sorted(s_systems), 'requires': s_req,
                                             'title': self.text(stitle) if stitle else None})
                        illegal = self.bparam(po, 'Illegal')
                        if illegal is None:
                            illegal = self.bparam(hp, 'Illegal')
                        desc = self.sparam(po, 'Description') or self.sparam(hp, 'Description') or \
                            ((be or {}).get('description') if be is not None else None)
                        base = {'generator': gname, 'handler': h.get('debugName'), 'contract': (c.get('debugName') or '').strip(),
                                'list': key, 'title': (self.text(title) or None) if title else None,
                                'giver': (self.text(giver) or None) if giver else None,
                                'faction': self.faction(h.get('factionReputation')),
                                'scope': short(h.get('reputationScope')), 'illegal': illegal,
                                'template': short(c.get('template')), 'template_not_for_release': t_nfr,
                                'template_work_in_progress': t_wip, 'max_instances': max_inst}
                        for kind, x in found:
                            if kind == 'contract':
                                a = {'kind': 'contract'}
                                a.update(base)
                                a.update({'chance': x.get('chance'), 'on': self.on_names(x.get('missionResults')),
                                          'standing': ({'min': self.standing(c.get('minStanding')),
                                                        'max': self.standing(c.get('maxStanding'))}
                                                       if c.get('minStanding') or c.get('maxStanding') else None),
                                          'regions': h_regions + c_regions,
                                          'systems': sorted(h_systems | c_systems | tag_sys | v_systems),
                                          'requires': h_req + c_req, 'scenarios': scen, 'variants': variants,
                                          'once': avail.get('onceOnly'),
                                          'not_for_release': bool(h.get('notForRelease') or c.get('notForRelease')),
                                          'work_in_progress': bool(h.get('workInProgress') or c.get('workInProgress')),
                                          'description': self.text(desc).replace('\\n', '\n') if desc else None,
                                          'src': 'game'})
                            else:
                                a = {'kind': 'temporary'}
                                a.update(base)
                                a.update({'modifier': x.get('modifierName'), 'enabled': x.get('enabled'),
                                          'not_for_release': bool(h.get('notForRelease') or c.get('notForRelease')),
                                          'work_in_progress': bool(h.get('workInProgress') or c.get('workInProgress')),
                                          'scenarios': scen, 'src': 'game'})
                            awards[short(x['blueprintPool'])].append(a)
        return awards

    def event_awards(self, awards):
        """Pools handed out at a points tier of an event (ScenarioProgress). The event's gate is the
        scenarios of the contracts that add points to it (their SContractPlugin_SScenarioProgress)."""
        for r in self.by_struct['ScenarioProgress']:
            d = self.src.record(r, 8) or {}
            feed = self.feeders.get(short(r['name']), [])
            fed_scen = []
            for f in feed:
                for s in f['scenarios']:
                    if s and all(x['scenario'] != s['scenario'] for x in fed_scen):
                        fed_scen.append(s)
            fed = {'contracts': len(feed), 'released': sum(1 for f in feed if f['released']),
                   'ungated': sum(1 for f in feed if f['released'] and all(s.get('enabled') for s in f['scenarios'])),
                   'scenarios': sorted(fed_scen, key=lambda s: s['scenario'])}
            for frt in d.get('factionRewardTiers') or []:
                fac = (frt or {}).get('faction')
                fd = (self.rec(fac, 1) or {}) if fac else {}
                if fd.get('factionReputationRef'):
                    faction = self.faction(fd['factionReputationRef'])
                else:
                    faction = {'record': short(fac), 'name': self.text(fd.get('name'))} if fac else None
                for tp in (frt or {}).get('tierProgressions') or []:
                    if not tp:
                        continue
                    for k, tr in enumerate(tp.get('tierRewards') or []):
                        pools = (tr or {}).get('blueprintPool') or []
                        if isinstance(pools, str):
                            pools = [pools]
                        for p in pools:
                            if not p:
                                continue
                            awards[short(p)].append({
                                'kind': 'event_tier', 'progress': short(r['name']), 'tier': k + 1,
                                'min_points': tr.get('minPoints'), 'faction': faction,
                                'progression': self.text(tp.get('progressionText')) or None,
                                'scenario': self.scenario(tp.get('periodMissionScenario')),
                                'fed_by': fed, 'src': 'game'})

    # ---------------------------------------------------------------- the whole table
    def build(self):
        props = {}
        for r in sorted(self.by_struct['CraftingGameplayPropertyDef'], key=lambda r: r['name']):
            d = self.src.record(r, 4) or {}
            props[short(r['name'])] = {'label': self.text(d.get('propertyName')),
                                       'unit': self.text(d.get('unitFormat')),
                                       'transform': describe_transform(d.get('displayTransformation')),
                                       'overrides': [{'label': self.text(o.get('propertyName')),
                                                      'item_types': ((o.get('condition') or {}).get('matchItemTypes') or [])}
                                                     for o in d.get('nameOverrides') or [] if o],
                                       'src': 'game'}
        defaults = set()
        for r in self.by_struct['CraftingGlobalParams']:
            d = self.src.record(r, 4) or {}
            sel = d.get('defaultBlueprintSelection') or {}
            if sel.get('_type') not in (None, 'DefaultBlueprintSelection_Whitelist'):
                self.note_type('default selection', sel.get('_type'))
            defaults.update(short(x) for x in sel.get('blueprintRecords') or [] if x)

        # pools and what hands them out
        awards = self.contract_awards()
        self.event_awards(awards)
        pools, member = {}, defaultdict(list)
        for r in sorted(self.by_struct['BlueprintPoolRecord'], key=lambda r: r['name']):
            d = self.src.record(r, 3) or {}
            pname = short(r['name'])
            entries = [{'blueprint': short((e or {}).get('blueprintRecord')), 'weight': (e or {}).get('weight')}
                       for e in d.get('blueprintRewards') or []]
            real = [e for e in entries if e['blueprint']]
            total = as_num(round(sum(e['weight'] or 0 for e in real), 6))
            pool = {'blueprints': entries, 'pool_weight': total, 'pool_size': len(real),
                    'awards': sorted(awards.get(pname, []), key=award_key), 'src': 'game'}
            if len(real) != len(entries):
                pool['null_entries'] = len(entries) - len(real)
            pools[pname] = pool
            for e in real:
                member[e['blueprint']].append({'pool': pname, 'weight': e['weight'], 'pool_weight': total,
                                               'pool_size': len(real)})
        for pname in awards:
            if pname not in pools:
                self.note_type('award of an unknown pool', pname)

        # SCMDB answers where the game data names no award (src ref)
        ref_note = self.scmdb.get('source')
        for pname, lst in sorted((self.scmdb.get('awards') or {}).items()):
            if pname in pools and not any(a['src'] == 'game' for a in pools[pname]['awards']):
                for a in lst:
                    e = dict(a)
                    e['src'], e['ref'] = 'ref', ref_note
                    pools[pname]['awards'].append(e)

        # blueprints
        blueprints = {}
        for r in sorted(self.by_struct['CraftingBlueprintRecord'], key=lambda r: r['name']):
            key = short(r['name'])
            d = self.src.record(r, 20) or {}
            bp = d.get('blueprint') or {}
            cat = short(bp.get('category'))
            psd = bp.get('processSpecificData') or {}
            entity = psd.get('entityClass') if psd.get('_type') == 'CraftingProcess_Creation' else None
            if psd.get('_type') not in ('CraftingProcess_Creation', 'GenericCraftingProcess_Dismantle'):
                self.note_type('blueprint process', psd.get('_type'))
            item = dict(self.item(entity)[0]) if entity else None
            if item is not None:
                item['name_src'] = 'game' if item['name'] else 'record'
                if not item['name']:
                    item['name'] = record_name(key)
            tiers = [self.tier(t, key) for t in bp.get('tiers') or [] if t]
            mine = sorted(member.get(key, []), key=lambda m: m['pool'])
            is_default = key in defaults
            if entity is None or cat is None:
                cls = 'internal'
            elif cat == 'MissionItem':
                cls = 'mission'
            elif item.get('missing'):
                cls = 'other'
            elif '/$templates/' in (r.get('file') or '') and not mine and not is_default:
                cls = 'other'
            else:
                cls = 'player'
            e = {'id': None, 'class': cls, 'category': cat, 'default': is_default,
                 'obtain': 'default' if is_default else ('pool' if mine else 'none'),
                 'source': source_of(is_default, [pools[m['pool']] for m in mine]),
                 'item': item, 'tiers': tiers, 'pools': mine}
            game_only = source_of(is_default, [dict(pools[m['pool']], awards=[a for a in pools[m['pool']]['awards']
                                                                             if a['src'] == 'game']) for m in mine])
            if game_only != e['source']:
                e['source_ref'] = True
            if psd.get('_type') == 'GenericCraftingProcess_Dismantle':
                dt = psd.get('dismantleTime') or {}
                e['dismantle'] = {'efficiency': psd.get('efficiency'),
                                  'time_s': as_num((dt.get('days') or 0) * 86400 + (dt.get('hours') or 0) * 3600
                                                   + (dt.get('minutes') or 0) * 60 + (dt.get('seconds') or 0))}
            name_key = bp.get('blueprintName')
            if name_key and self.text(name_key):
                e['blueprint_name'] = self.text(name_key)
            e['src'] = 'game'
            blueprints[key] = e
        ids = make_ids(blueprints)
        for key, e in blueprints.items():
            e['id'] = ids[key]

        # categories: no labels in the game; the order is BlueprintCategoryDatabaseRecord's list
        categories = {}
        for r in self.by_struct['BlueprintCategoryDatabaseRecord']:
            d = self.src.record(r, 2) or {}
            for i, c in enumerate(d.get('categories') or []):
                if c and short(c) not in categories:
                    categories[short(c)] = {'order': i, 'label': None, 'src': 'game'}
        for e in blueprints.values():
            if e['category'] and e['category'] not in categories:
                categories[e['category']] = {'order': None, 'label': None, 'src': 'game'}
        for name, c in categories.items():
            c['blueprints'] = sum(1 for e in blueprints.values() if e['category'] == name)

        # per resource: what each ore or item input is for
        uses = defaultdict(list)
        for key, e in blueprints.items():
            for t in e['tiers']:
                for s in t['slots'] + t['optional']:
                    for o in flat_options(s['options']):
                        if o.get('kind') not in ('resource', 'item'):
                            continue
                        rk = o.get('resource') or o.get('entity')
                        effs = s['effects'] + (o.get('effects') or [])
                        u = {'blueprint': key, 'item': (e['item'] or {}).get('name') or '', 'class': e['class'],
                             'slot': s['slot'], 'amount': o.get('amount'), 'unit': o.get('unit'),
                             'min_quality': o.get('min_quality'),
                             'stats': sorted({x['label'] or x['stat'] for x in effs if x['ranges'] is not None}),
                             'no_effect': sorted({x['label'] or x['stat'] for x in effs if x['ranges'] is None})}
                        if o.get('kind') == 'item':
                            u['entity'] = o.get('entity')
                        uses[rk].append(u)
        resources = {}
        for rk in sorted(uses, key=lambda s: (s.lower(), s)):
            lst = sorted(uses[rk], key=lambda u: (u['blueprint'], u['slot'] or ''))
            resources[rk] = {'name': self.resource_name(rk), 'ore': self.ore_of.get(rk),
                             'blueprints': len({u['blueprint'] for u in lst}),
                             'player_blueprints': len({u['blueprint'] for u in lst if u['class'] == 'player'}),
                             'uses': lst, 'src': 'game'}

        # per display name: what a "Received Blueprint: <name>" line points to
        by_name = defaultdict(list)
        for key, e in blueprints.items():
            nm = (e['item'] or {}).get('name')
            if nm and (e['item'] or {}).get('name_src') == 'game':
                by_name[nm].append(key)
        order = {'player': 0, 'other': 1, 'mission': 2, 'internal': 3}
        names = {}
        for nm in sorted(by_name, key=lambda s: (s.lower(), s)):
            recs = sorted(by_name[nm], key=lambda k: (order[blueprints[k]['class']], k))
            names[nm] = {'records': recs, 'unique': len(recs) == 1}

        counts = {
            'blueprints': len(blueprints),
            'by_class': dict(sorted(Counter(e['class'] for e in blueprints.values()).items())),
            'by_obtain': dict(sorted(Counter(e['obtain'] for e in blueprints.values()).items())),
            'player_by_obtain': dict(sorted(Counter(e['obtain'] for e in blueprints.values()
                                                    if e['class'] == 'player').items())),
            'player_by_source': dict(sorted(Counter(e['source'] for e in blueprints.values()
                                                    if e['class'] == 'player').items())),
            'defaults': len(defaults),
            'pools': len(pools),
            'pools_with_game_award': sum(1 for p in pools.values() if any(a['src'] == 'game' for a in p['awards'])),
            'pools_with_ref_award_only': sum(1 for p in pools.values() if p['awards'] and
                                             not any(a['src'] == 'game' for a in p['awards'])),
            'pools_with_no_award': sum(1 for p in pools.values() if not p['awards']),
            'awards_by_kind': dict(sorted(Counter(a['kind'] for p in pools.values() for a in p['awards']
                                                  if a['src'] == 'game').items())),
            'awards_not_for_release': sum(1 for p in pools.values() for a in p['awards'] if a.get('not_for_release')),
            'resources': len(resources),
            'names': len(names),
            'names_shared': sum(1 for n in names.values() if not n['unique']),
        }
        meta = {'build': self.src.build.get('version'), 'change': self.src.build.get('change'),
                'generated': TODAY, 'generator': GENERATOR_HASH, 'inputs': None,
                'generated_by': 'tools/guide_catalog.py build (do not edit by hand)',
                'sources': dict(SOURCES), 'counts': counts, 'classes': dict(CLASSES), 'units': dict(UNITS),
                'notes': list(NOTES),
                'enums': {k: list(v) for k, v in sorted(self.src.enums.items())},
                'fill_some': sorted(k for k, e in blueprints.items() for t in e['tiers']
                                    if t['choose'] is not None and t['choose'] < len(t['slots'])),
                'unhandled': dict(sorted(self.unhandled.items()))}
        if self.scmdb:
            meta['scmdb'] = {k: self.scmdb.get(k) for k in ('source', 'version', 'fetched') if k in self.scmdb}
        return {'_meta': meta, 'blueprints': blueprints, 'pools': pools, 'properties': props,
                'categories': categories, 'resources': resources, 'names': names}


def record_name(key):
    """A readable stand-in name made from a blueprint's record name, for an item the game gives no
    English name: 'BP_CRAFT_COOL_AEGS_S04_Javelin_SCItem' -> 'COOL AEGS S04 Javelin'."""
    s = re.sub(r'^BP_CRAFT_', '', key)
    s = re.sub(r'_SCItem$', '', s)
    return s.replace('_', ' ').strip() or key


def award_open(a):
    """(usable, gated) for one award: usable = released (contract, handler and template neither
    notForRelease nor workInProgress, instances not 0, a temporary blueprint's modifier enabled);
    gated = it waits on a scenario whose schedule.enabled is false."""
    if a.get('not_for_release') or a.get('work_in_progress'):
        return False, False
    # readings (see NOTES): a flagged template, a contract with no instances, a disabled modifier
    if a.get('template_not_for_release') or a.get('template_work_in_progress') or a.get('max_instances') == 0:
        return False, False
    if a.get('kind') == 'temporary' and a.get('enabled') is False:
        return False, False
    if a.get('kind') == 'event_tier':
        fed = a.get('fed_by') or {}
        sc = a.get('scenario')
        gated = (sc is not None and not sc.get('enabled')) or (fed.get('contracts', 0) > 0 and fed.get('ungated', 0) == 0)
        return True, gated
    return True, any(not (s or {}).get('enabled') for s in a.get('scenarios') or [])


def source_of(is_default, pools):
    """One word for how a blueprint is had, from the data (worked out):
    default    in the default list (owned from the start);
    contract   a pool of it is handed out by a released contract whose scenarios are all enabled
               (or which needs none);
    event      only through an event's points tier whose feeding contracts are not all gated;
    temporary  only as a mission's temporary blueprint;
    gated      every released award waits on a scenario whose schedule.enabled is false;
    pool-only  in a pool, but nothing released hands the pool out;
    none       in no pool and not a default.
    An award known only from SCMDB (src ref) counts like a game one; `source_ref` then says so."""
    if is_default:
        return 'default'
    if not pools:
        return 'none'
    found = set()
    for p in pools:
        for a in p['awards']:
            usable, gated = award_open(a)
            if not usable:
                continue
            if gated:
                found.add('gated')
            else:
                found.add({'contract': 'contract', 'event_tier': 'event', 'temporary': 'temporary'}.get(a['kind'], 'contract'))
    for word in ('contract', 'event', 'temporary', 'gated'):
        if word in found:
            return word
    return 'pool-only'


def make_ids(blueprints):
    """A stable anchor id per blueprint: the record name in lower case, [a-z0-9_] only, without the
    'bp_craft_' prefix; the whole name when two would collide."""
    first = {}
    for key in blueprints:
        i = re.sub(r'[^a-z0-9_]', '_', key.lower())
        first[key] = i[len('bp_craft_'):] if i.startswith('bp_craft_') and len(i) > len('bp_craft_') else i
    count = Counter(first.values())
    out = {}
    for key, i in first.items():
        out[key] = i if count[i] == 1 else re.sub(r'[^a-z0-9_]', '_', key.lower())
    if len(set(out.values())) != len(out):
        raise ValueError('blueprint ids are not unique')
    return out


def flat_options(opts):
    for o in opts or []:
        if o.get('kind') == 'select':
            yield from flat_options(o.get('options'))
        else:
            yield o


def describe_transform(t):
    if not t:
        return None
    kind = (t.get('_type') or '').replace('CraftingDisplayTransformation_', '')
    if kind == 'Sequence':
        return ' then '.join(describe_transform(x) or '' for x in t.get('transformations') or [] if x)
    extra = ['%s %s' % (k, as_num(v)) for k, v in t.items() if k != '_type']
    return ' '.join([kind] + extra)


def award_key(a):
    return (a.get('kind') or '', a.get('generator') or a.get('progress') or '', a.get('contract') or '',
            a.get('list') or '', a.get('tier') or 0, a.get('src') or '')


# =========================================================================== output
def dump(doc):
    """Deterministic JSON: _meta indented, then one line per entry of every other map."""
    out = ['{']
    keys = list(doc)
    for i, k in enumerate(keys):
        comma = ',' if i < len(keys) - 1 else ''
        v = doc[k]
        if k == '_meta' or not isinstance(v, dict):
            body = json.dumps(v, ensure_ascii=False, indent=2)
            out.append('  %s: %s%s' % (json.dumps(k), body.replace('\n', '\n  '), comma))
            continue
        out.append('  %s: {' % json.dumps(k))
        items = list(v.items())
        for j, (kk, vv) in enumerate(items):
            out.append('    %s: %s%s' % (json.dumps(kk, ensure_ascii=False),
                                         json.dumps(vv, ensure_ascii=False, separators=(', ', ': ')),
                                         ',' if j < len(items) - 1 else ''))
        out.append('  }' + comma)
    out.append('}')
    return '\n'.join(out) + '\n'


def write_atomic(path, text):
    """Write through a temporary file beside the target and a rename, retried for about two seconds
    while a reader holds the old file (Windows refuses the rename then)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name('.%s.%d.tmp' % (path.name, os.getpid()))
    try:
        tmp.write_bytes(text.encode('utf-8'))
    except OSError:
        if tmp.exists():
            tmp.unlink()
        raise
    for attempt in range(21):
        try:
            os.replace(str(tmp), str(path))
            return
        except PermissionError:
            if attempt == 20:
                tmp.unlink()
                raise
            time.sleep(0.1)


def process_ids():
    """Every running process id, as a set, from one Toolhelp snapshot of the process table on
    Windows. The snapshot opens no process, so the game's is never touched (no OpenProcess). None
    off Windows, or when the snapshot cannot be taken."""
    if os.name != 'nt':
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):                       # PROCESSENTRY32W
            _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD),
                        ('th32ProcessID', wintypes.DWORD), ('th32DefaultHeapID', ctypes.c_size_t),
                        ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                        ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', ctypes.c_long),
                        ('dwFlags', wintypes.DWORD), ('szExeFile', ctypes.c_wchar * 260)]
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)  # a private instance: no other ctypes user is disturbed
        snapshot = k32.CreateToolhelp32Snapshot
        snapshot.argtypes, snapshot.restype = [wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE
        first, nxt, close = k32.Process32FirstW, k32.Process32NextW, k32.CloseHandle
        first.argtypes = nxt.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        first.restype = nxt.restype = close.restype = wintypes.BOOL
        close.argtypes = [wintypes.HANDLE]
        snap = snapshot(0x2, 0)                               # TH32CS_SNAPPROCESS
        if not snap or snap == wintypes.HANDLE(-1).value:
            return None
        try:
            e = Entry()
            e.dwSize = ctypes.sizeof(Entry)
            ids, ok = set(), first(snap, ctypes.byref(e))
            while ok:
                ids.add(e.th32ProcessID)
                ok = nxt(snap, ctypes.byref(e))
        finally:
            close(snap)
        return ids or None
    except (OSError, AttributeError, ImportError, ValueError):
        return None


def pid_running(pid, ids=None):
    """Whether a process with this id is running. On Windows: whether it is in `ids`, a snapshot from
    process_ids() (never os.kill there: signal 0 is CTRL_C_EVENT on Windows). Elsewhere
    os.kill(pid, 0), which sends no signal. When it cannot be told, it counts as running."""
    if pid == os.getpid():
        return True
    if os.name == 'nt':
        return ids is None or pid in ids
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:                       # PermissionError: it runs, as another user
        return True
    return True


def sweep_temps(path):
    """Remove the temporary files that runs which have ended left beside an output: a run killed
    mid-write leaves its .<name>.<pid>.tmp. A file whose pid is a running process is left alone, since
    it may be another run's write in progress (two runs at once, say a service and a run by hand); a
    file of an ended run whose id a new process has taken waits for a later sweep. A name write_atomic
    does not make is never touched. The files are listed before the processes are, so a run that
    starts during the sweep has no file in the list."""
    path = Path(path)
    if not path.parent.is_dir():
        return
    pat = re.compile(r'\.%s\.([1-9][0-9]{0,9})\.tmp' % re.escape(path.name))
    found = []
    for p in path.parent.glob('.%s.*.tmp' % path.name):
        m = pat.fullmatch(p.name)
        if m:
            found.append((p, int(m.group(1))))
    if not found:
        return
    ids = process_ids()
    for p, pid in found:
        if pid_running(pid, ids):
            continue
        try:
            p.unlink()
        except OSError:
            pass


def keep_date(doc, old_text, dumper=None):
    """The new text, with the old `generated` date when that is the only difference. `dumper` writes the
    text (`dump` by default)."""
    dump = dumper or globals()['dump']
    text = dump(doc)
    if old_text is None or text == old_text:
        return text
    try:
        od = json.loads(old_text).get('_meta', {}).get('generated')
    except ValueError:
        return text
    if od and od != doc['_meta']['generated']:
        trial = dict(doc)
        trial['_meta'] = dict(doc['_meta'], generated=od)
        t2 = dump(trial)
        if t2 == old_text:
            return t2
    return text


def inputs_hash(files):
    h = hashlib.sha256()
    for p in files:
        p = Path(p)
        try:
            h.update(p.name.encode() + b'\0' + text_bytes(p) + b'\0')
        except OSError:
            h.update(p.name.encode() + b'\0missing\0')
    return h.hexdigest()[:12]


def load_json(path, what):
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except ValueError as e:
        sys.exit('%s (%s) is not valid JSON: %s' % (p, what, e))


def open_source(args):
    if args.fixture:
        return FixtureSource(args.fixture)
    if not args.p4k or not Path(args.p4k).is_file():
        import gamedata                                # beside this file (parse_args puts the folder on the path)
        sys.exit(gamedata.not_found(args.p4k, gamedata.P4K_FLAG))
    lower_priority()
    return GameSource(args.p4k)


def make_doc(args):
    ores_doc = load_json(args.ores, 'ores table')
    if ores_doc is None:
        sys.exit('ores table not found: %s (every ore name comes from it; pass --ores <path>)' % args.ores)
    scmdb = load_json(args.scmdb, 'SCMDB extract') or {}
    src = open_source(args)
    try:
        doc = Builder(src, ores_doc.get('ores') or {}, scmdb).build()
    finally:
        src.close()
    files = [args.ores] + ([args.scmdb] if Path(args.scmdb).exists() else [])
    doc['_meta']['inputs'] = inputs_hash(files)
    return doc


def cmd_build(args):
    out = Path(args.out)
    if not args.check:
        sweep_temps(out)
    doc = make_doc(args)
    old = out.read_text(encoding='utf-8') if out.exists() else None
    text = keep_date(doc, old)
    c = doc['_meta']['counts']
    print('  %d blueprints (%s), %d pools (%d with an award in the game data, %d with none), %d resources'
          % (c['blueprints'], ', '.join('%s %d' % kv for kv in c['by_class'].items()), c['pools'],
             c['pools_with_game_award'], c['pools_with_no_award'], c['resources']))
    if doc['_meta']['unhandled']:
        print('  WARNING: record shapes this script does not know (listed in _meta.unhandled):')
        for k, v in doc['_meta']['unhandled'].items():
            print('    %s (x%d)' % (k, v))
    if args.check:
        if old == text:
            print('--check: %s is up to date' % out)
            return 0
        print('--check: %s would change' % out)
        return 1
    if old == text:
        print('  %s unchanged (%d bytes)' % (out, len(text.encode('utf-8'))))
        return 0
    write_atomic(out, text)
    print('  %s written (%d bytes)' % (out, len(text.encode('utf-8'))))
    return 0


# =========================================================================== the dashboard's crafting table
# `dashboard` writes dashboard/reference/crafting.json (tracked): what each ore crafts, as a slim extract of
# the catalog's `resources` index, for the dashboard's ore table and Mining cards (plan T277 §4.10). It builds
# the same catalog `build` does, in memory, but never with the SCMDB extract: a tracked table of game data
# must not vary with a git-ignored community file (the extract changes pool awards only, nothing here).
CRAFTING_FILE = ROOT / 'dashboard' / 'reference' / 'crafting.json'
# The game stores no label for a blueprint category (NOTES); these are the dashboard's words for the
# category records. A category with no word keeps its record name and is listed in _meta.unmapped_kinds.
# Utility is new in 5.0 (build 5.0.205.33738): the MaxLift tractor beam and six mining gadgets [game].
KIND_WORDS = {'FPSArmours': 'armor', 'FPSWeapons': 'personal weapons', 'Utility': 'gadgets'}
KIND_PATTERNS = ((re.compile(r'VehicleWeaponsS[0-9]+'), 'ship weapons'),
                 (re.compile(r'VehicleComponentS[0-9]+'), 'ship components'))
CRAFTING_STATS = 4                     # stat labels kept per ore
CRAFTING_TOP = 3                       # items kept per ore
CRAFTING_LOOKUP = (
    "Keyed by the ore's name as dashboard/reference/ores.json has it. Per ore, over the game's player "
    "blueprints (class player) with a recipe slot that takes it: blueprints = how many distinct blueprints; "
    "kinds = how many of them per kind, the most first (a word for the blueprint's category record, the record "
    "name where there is none: listed in unmapped_kinds); stats = up to four stat labels the ore's quality "
    "moves, the one the most of the blueprints move first; no_effect = how many of the blueprints take the ore "
    "in a slot where its quality moves nothing; top = up to three distinct items that take the most of it, by "
    "amount, then item name ({item, slot, amount, unit}; an item that takes it in several slots is named once, "
    "with its largest amount; an item with no name, or only one made from its record, is left out; unit SCU, "
    "or count for items such as "
    "hand-mined gems). An ore no player blueprint takes has no entry. A resource no ore of ores.json names "
    "is listed in not_ores and left out.")


def kind_word(category):
    """The dashboard's word for a category record, and whether it has one ('FPSArmours' -> ('armor', True);
    an unknown 'FPSGadgets' -> ('FPSGadgets', False))."""
    if category in KIND_WORDS:
        return KIND_WORDS[category], True
    for pat, word in KIND_PATTERNS:
        if category and pat.fullmatch(category):
            return word, True
    return category or '', False


def ore_names_hash(ores):
    """The hash of what the crafting table takes from ores.json: each ore's name and its resource record
    (the pairs that name a resource's ore), so a change elsewhere in ores.json leaves the table current."""
    pairs = sorted([k, (v or {}).get('resource')] for k, v in ores.items())
    return hashlib.sha256(json.dumps(pairs, ensure_ascii=False).encode('utf-8')).hexdigest()[:12]


def crafting_table(catalog, ores):
    """The slim per-ore table of a built catalog (the doc Builder.build returns), in the shape of
    dashboard/reference/crafting.json. `catalog` is only read, never changed."""
    blueprints = catalog['blueprints']
    by_ore, not_ores = defaultdict(list), []
    for rk, r in catalog['resources'].items():
        if r.get('ore') is None:
            not_ores.append(rk)
            continue
        by_ore[r['ore']].extend(u for u in r['uses'] if u['class'] == 'player')
    table, unmapped, n_uses = {}, set(), 0
    for ore in sorted(by_ore, key=lambda s: (s.lower(), s)):
        uses = by_ore[ore]
        if not uses:
            continue
        n_uses += len(uses)
        per_bp = defaultdict(list)
        for u in uses:
            per_bp[u['blueprint']].append(u)
        kinds, stats, no_effect = Counter(), Counter(), 0
        for bp, lst in per_bp.items():
            word, known = kind_word(blueprints[bp]['category'])
            if not known:
                unmapped.add(word)
            kinds[word] += 1
            for label in sorted({s for u in lst for s in u['stats']}):
                stats[label] += 1
            if any(not u['stats'] for u in lst):
                no_effect += 1
        best = {}                                   # item name -> its use with the largest amount
        for u in uses:
            a = u['amount']
            if not u['item'] or not isinstance(a, (int, float)) or isinstance(a, bool):
                continue                            # an item with no name is never in top (plan round 4),
            if (blueprints[u['blueprint']].get('item') or {}).get('name_src') == 'record':
                continue                            # nor one whose name is made from its record (no English name)
            b = best.get(u['item'])
            if b is None or (-a, u['slot'] or '') < (-b['amount'], b['slot'] or ''):
                best[u['item']] = u
        top = sorted(best.values(), key=lambda u: (-u['amount'], u['item']))[:CRAFTING_TOP]
        table[ore] = {'blueprints': len(per_bp),
                      'kinds': [{'kind': k, 'count': n} for k, n in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))],
                      'stats': [s for s, n in sorted(stats.items(), key=lambda kv: (-kv[1], kv[0]))][:CRAFTING_STATS],
                      'no_effect': no_effect,
                      'top': [{'item': u['item'], 'slot': u['slot'], 'amount': u['amount'], 'unit': u['unit']}
                              for u in top]}
    meta = {'build': catalog['_meta']['build'], 'change': catalog['_meta']['change'], 'generated': TODAY,
            'generator': GENERATOR_HASH, 'inputs': ore_names_hash(ores),
            'generated_by': 'tools/guide_catalog.py dashboard (do not edit by hand)',
            'lookup': CRAFTING_LOOKUP,
            'counts': {'ores': len(table), 'uses': n_uses},
            'unmapped_kinds': sorted(unmapped), 'not_ores': sorted(not_ores)}
    return {'_meta': meta, 'ores': table}


def make_crafting(args):
    """The crafting table, built from the game (or --fixture) and ores.json alone: no SCMDB extract."""
    ores_doc = load_json(args.ores, 'ores table')
    if ores_doc is None:
        sys.exit('ores table not found: %s (every ore name comes from it; pass --ores <path>)' % args.ores)
    ores = ores_doc.get('ores') or {}
    src = open_source(args)
    try:
        catalog = Builder(src, ores, {}).build()
    finally:
        src.close()
    return crafting_table(catalog, ores)


def cmd_dashboard(args):
    out = Path(args.out)
    if not args.check:
        sweep_temps(out)
    doc = make_crafting(args)
    old = out.read_text(encoding='utf-8') if out.exists() else None
    text = keep_date(doc, old)
    m = doc['_meta']
    print('  %d ores, %d uses by player blueprints; resources that are no ore: %s'
          % (m['counts']['ores'], m['counts']['uses'], ', '.join(m['not_ores']) or 'none'))
    if m['unmapped_kinds']:
        print('  categories with no word in KIND_WORDS (kept as record names): %s' % ', '.join(m['unmapped_kinds']))
    if args.check:
        if old == text:
            print('--check: %s is up to date' % out)
            return 0
        print('--check: %s would change' % out)
        return 1
    if old == text:
        print('  %s unchanged (%d bytes)' % (out, len(text.encode('utf-8'))))
        return 0
    write_atomic(out, text)
    print('  %s written (%d bytes)' % (out, len(text.encode('utf-8'))))
    return 0


# =========================================================================== the dashboard's blueprint table
# `blueprints` writes dashboard/reference/blueprints.json (tracked): one row per player blueprint, for the
# dashboard's Crafting view and its blueprint table (stage AC1; rulings U119, U120).
# Built as `dashboard` builds, with Builder(src, ores, {}): no SCMDB extract, no git-ignored file.
BLUEPRINTS_FILE = ROOT / 'dashboard' / 'reference' / 'blueprints.json'
BLUEPRINTS_LOOKUP = (
    "One row per blueprint of class player in the game's records, sorted by key (lower case first, then exact). "
    "key = the CraftingBlueprintRecord's name; name = the made item's English name, name_src 'game', or a name "
    "made from the record where the game has none, name_src 'record' (no game text shows such a name); kind = "
    "the dashboard's word for the blueprint's category record (armor, personal weapons, ship weapons, ship "
    "components), the record name where there is none (listed in unmapped_kinds); slot = the made item's type "
    "as the game stores it, '.' and its subtype after it when the subtype is a text other than UNDEFINED, null "
    "with no type; size = the made item's size, null when not a number; time_s = the first tier's craft time in "
    "seconds, null with none (counts.multi_tier: the rows with more than one tier); needs = over the first "
    "tier's mandatory recipe slots, every resource or item the recipe takes, in the recipe's order: resource "
    "(its name, else its record's name), ore (the ore of dashboard/reference/ores.json it is, null when none), "
    "amount and unit (SCU, or count for an item such as a hand-mined gem) and min_quality as stored, slot (the "
    "recipe slot's name, else its record name, else null) and alt: true when the recipe lets the crafter "
    "choose, because the slot fills fewer of its options than it offers or the tier fills fewer of its slots "
    "than it has (so the need is one of several, never needed whole; counts.with_alternatives: the rows with "
    "one); stats = the labels of the stats the needs' quality moves (a modifier with a value range), sorted, "
    "each once; pools = the names of the reward pools (BlueprintPoolRecord) that hold the blueprint, sorted, "
    "[] for one in none (a default blueprint, or one nothing hands out); start = true for a blueprint every "
    "player has from the start, one the game's default list names (CraftingGlobalParams, "
    "defaultBlueprintSelection), else false. Game data alone.")


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _item_slot(item):
    """The made item's type as the game stores it, '.' and its subtype after it when the subtype is a
    text other than UNDEFINED; None with no type."""
    t = item.get('type')
    if not isinstance(t, str) or not t:
        return None
    sub = item.get('subtype')
    return '%s.%s' % (t, sub) if isinstance(sub, str) and sub and sub != 'UNDEFINED' else t


def blueprint_row(key, e):
    """One row of dashboard/reference/blueprints.json from a catalog entry `e` (Builder.build's
    `blueprints[key]`, class player), as BLUEPRINTS_LOOKUP says. `e` is only read."""
    item = e.get('item') or {}
    tiers = e.get('tiers') or []
    first = tiers[0] if tiers else {'craft_s': None, 'choose': None, 'slots': []}
    slots = first.get('slots') or []
    tier_alt = _number(first.get('choose')) and first['choose'] < len(slots)
    needs, stats = [], set()
    for s in slots:
        opts = list(flat_options(s.get('options')))
        alt = bool(tier_alt or (_number(s.get('choose')) and s['choose'] < len(opts)))
        for o in opts:
            if o.get('kind') not in ('resource', 'item'):
                continue
            rec = o.get('resource') if o.get('kind') == 'resource' else o.get('entity')
            needs.append({'resource': o.get('name') or rec, 'ore': o.get('ore'), 'amount': o.get('amount'),
                          'unit': o.get('unit'), 'min_quality': o.get('min_quality'),
                          'slot': s.get('name') or s.get('slot') or None, 'alt': alt})
            stats.update(x['label'] or x['stat'] for x in (s.get('effects') or []) + (o.get('effects') or [])
                         if x.get('ranges') is not None)
    return {'key': key, 'name': item.get('name'), 'name_src': item.get('name_src'),
            'kind': kind_word(e.get('category'))[0], 'slot': _item_slot(item),
            'size': item.get('size') if _number(item.get('size')) else None,
            'time_s': first.get('craft_s') if _number(first.get('craft_s')) else None,
            'needs': needs, 'stats': sorted(stats),
            'pools': sorted({m['pool'] for m in e.get('pools') or []}), 'start': e.get('default') is True}


def blueprints_table(catalog, ores):
    """The dashboard's blueprint table of a built catalog (the doc Builder.build returns), in the shape of
    dashboard/reference/blueprints.json. `catalog` is only read, never changed."""
    keys = sorted((k for k, e in catalog['blueprints'].items() if e.get('class') == 'player'),
                  key=lambda k: (k.lower(), k))
    rows, unmapped = [], set()
    for k in keys:
        e = catalog['blueprints'][k]
        word, known = kind_word(e.get('category'))
        if not known:
            unmapped.add(word)
        rows.append(blueprint_row(k, e))
    counts = {'blueprints': len(rows),
              'with_pools': sum(1 for r in rows if r['pools']),
              'pools': len({p for r in rows for p in r['pools']}),
              'multi_tier': sum(1 for k in keys if len(catalog['blueprints'][k].get('tiers') or []) > 1),
              'with_alternatives': sum(1 for r in rows if any(n['alt'] for n in r['needs'])),
              'named_by_record': sum(1 for r in rows if r['name_src'] == 'record')}
    meta = {'build': catalog['_meta']['build'], 'change': catalog['_meta']['change'], 'generated': TODAY,
            'generator': GENERATOR_HASH, 'inputs': ore_names_hash(ores),
            'generated_by': 'tools/guide_catalog.py blueprints (do not edit by hand)',
            'lookup': BLUEPRINTS_LOOKUP, 'counts': counts, 'unmapped_kinds': sorted(unmapped)}
    return {'_meta': meta, 'rows': rows}


def dump_rows(doc):
    """Deterministic JSON for a table of rows: _meta indented as `dump` writes it, then one line per row."""
    meta = json.dumps(doc['_meta'], ensure_ascii=False, indent=2).replace('\n', '\n  ')
    rows = [json.dumps(r, ensure_ascii=False, separators=(', ', ': ')) for r in doc['rows']]
    body = ',\n    '.join(rows)
    return '{\n  "_meta": %s,\n  "rows": [%s]\n}\n' % (meta, ('\n    ' + body + '\n  ') if rows else '')


def make_blueprints(args):
    """The blueprint table, built from the game (or --fixture) and ores.json alone: no SCMDB extract. Stops
    when two blueprint records share a key (the catalog keys a blueprint by its record's short name)."""
    ores_doc = load_json(args.ores, 'ores table')
    if ores_doc is None:
        sys.exit('ores table not found: %s (every ore name comes from it; pass --ores <path>)' % args.ores)
    ores = ores_doc.get('ores') or {}
    src = open_source(args)
    try:
        names = Counter(short(r['name']) for r in src.records if r['struct'] == 'CraftingBlueprintRecord')
        twice = sorted(k for k, n in names.items() if n > 1)
        if twice:
            sys.exit('two blueprint records share a key: %s' % ', '.join(twice))
        catalog = Builder(src, ores, {}).build()
    finally:
        src.close()
    return blueprints_table(catalog, ores)


def cmd_blueprints(args):
    out = Path(args.out)
    if not args.check:
        sweep_temps(out)
    doc = make_blueprints(args)
    old = out.read_text(encoding='utf-8') if out.exists() else None
    text = keep_date(doc, old, dump_rows)
    c, m = doc['_meta']['counts'], doc['_meta']
    print('  %d player blueprints (%d in a pool, %d pools; %d from the start; %d with more than one tier, %d with a '
          'choice, %d named from the record)' % (c['blueprints'], c['with_pools'], c['pools'],
                                                 sum(1 for r in doc['rows'] if r['start']), c['multi_tier'],
                                                 c['with_alternatives'], c['named_by_record']))
    if m['unmapped_kinds']:
        print('  categories with no word in KIND_WORDS (kept as record names): %s' % ', '.join(m['unmapped_kinds']))
    if args.check:
        if old == text:
            print('--check: %s is up to date' % out)
            return 0
        print('--check: %s would change' % out)
        return 1
    if old == text:
        print('  %s unchanged (%d bytes)' % (out, len(text.encode('utf-8'))))
        return 0
    write_atomic(out, text)
    print('  %s written (%d bytes)' % (out, len(text.encode('utf-8'))))
    return 0


# =========================================================================== SCMDB comparison
def _newest(folder, prefix):
    found = sorted(Path(folder).glob(prefix + '*.json'))
    return found[-1] if found else None


def scmdb_extract(merged, game_doc, source, fetched):
    """The part of an SCMDB snapshot that `build` may use: per pool, the contracts SCMDB says award it,
    kept for the pools the game data names no award for. Returns (extract, differences)."""
    pools_by_guid = {}
    for k, p in (merged.get('blueprintPools') or {}).items():
        pools_by_guid[k] = p.get('name')
    awards = defaultdict(list)
    for c in (merged.get('contracts') or []) + (merged.get('legacyContracts') or []):
        for br in c.get('blueprintRewards') or []:
            pname = br.get('poolName') or pools_by_guid.get(br.get('blueprintPool'))
            if not pname:
                continue
            ms = c.get('minStanding') or {}
            # SCMDB merges contracts that differ only in their debug name: `debugNames` lists them all
            names = [c.get('debugName')] + [n for n in c.get('debugNames') or [] if n != c.get('debugName')]
            for n in names:
                awards[pname].append({'kind': 'contract', 'contract': n, 'title': c.get('title'),
                                      'giver': c.get('contractorName'), 'chance': br.get('chance'),
                                      'trigger': br.get('trigger'), 'systems': sorted(c.get('systems') or []),
                                      'standing': ({'name': ms.get('name'), 'value': ms.get('minReputation')}
                                                   if ms else None)})
    game_pools = game_doc['pools']
    no_award = sorted(p for p, v in game_pools.items() if not any(a['src'] == 'game' for a in v['awards']))
    keep = {p: sorted(awards[p], key=lambda a: (a['contract'] or '', a['title'] or ''))
            for p in no_award if awards.get(p)}
    extract = {'source': source, 'version': merged.get('version'), 'fetched': fetched, 'awards': keep}
    return extract, awards


def compare(game_doc, merged, crafting, scmdb_awards):
    """Differences between the game's records and SCMDB, as text lines."""
    lines = []
    g_bp = game_doc['blueprints']
    s_bp = {b.get('tag'): b for b in (crafting or {}).get('blueprints') or []}
    only_game = sorted(set(g_bp) - set(s_bp))
    only_scmdb = sorted(set(s_bp) - set(g_bp))
    lines.append('blueprints: game %d, SCMDB %d; only in the game: %s; only in SCMDB: %s'
                 % (len(g_bp), len(s_bp), ', '.join(only_game) or 'none', ', '.join(only_scmdb) or 'none'))
    recipe_diffs = 0
    for key in sorted(set(g_bp) & set(s_bp)):
        g = g_bp[key]['tiers']
        s = s_bp[key].get('tiers') or []
        gl = [[(o.get('name'), o.get('amount'), o.get('min_quality')) for o in flat_options(sl['options'])]
              for t in g for sl in t['slots']]
        sl_ = [[(o.get('resourceName') or o.get('itemName'), o.get('quantity'), o.get('minQuality'))
                for o in slot.get('options') or []] for t in s for slot in t.get('slots') or []]
        gt = [t['craft_s'] for t in g]
        st = [t.get('craftTimeSeconds') for t in s]
        if gl != sl_ or gt != st:
            recipe_diffs += 1
            if recipe_diffs <= 40:
                lines.append('recipe differs: %s: game %s %s / SCMDB %s %s' % (key, gt, gl, st, sl_))
    lines.append('recipes compared: %d, differing: %d' % (len(set(g_bp) & set(s_bp)), recipe_diffs))
    g_pools = game_doc['pools']
    s_pools = {p.get('name'): p for p in (merged.get('blueprintPools') or {}).values()}
    lines.append('pools: game %d, SCMDB %d; only in the game: %s; only in SCMDB: %s'
                 % (len(g_pools), len(s_pools), ', '.join(sorted(set(g_pools) - set(s_pools))) or 'none',
                    ', '.join(sorted(set(s_pools) - set(g_pools))) or 'none'))
    member_diffs = 0
    guid_to_key = {}
    for key, b in s_bp.items():
        if b.get('guid'):
            guid_to_key[b['guid']] = key
    for p in sorted(set(g_pools) & set(s_pools)):
        gm = sorted(e['blueprint'] for e in g_pools[p]['blueprints'] if e['blueprint'])
        sm = sorted(guid_to_key.get(e.get('blueprintRecord'), e.get('blueprintRecord') or '?')
                    for e in s_pools[p].get('blueprints') or [])
        if gm != sm:
            member_diffs += 1
            lines.append('pool members differ: %s: game-only %s, SCMDB-only %s'
                         % (p, sorted(set(gm) - set(sm)), sorted(set(sm) - set(gm))))
    lines.append('pool members compared: %d pools, differing: %d' % (len(set(g_pools) & set(s_pools)), member_diffs))
    award_diffs = 0
    for p in sorted(g_pools):
        g_aw = [a for a in g_pools[p]['awards'] if a['src'] == 'game' and a['kind'] == 'contract']
        unreleased = {a['contract'] for a in g_aw if not award_open(a)[0]}
        g_c = sorted({a['contract'] for a in g_aw})
        s_c = sorted({a['contract'] for a in scmdb_awards.get(p, []) if a.get('contract')})
        # SCMDB lists a sub-contract as <parent>_<index>
        s_base = {re.sub(r'_\d+$', '', c) for c in s_c}
        only_g = [c for c in g_c if c not in s_c and c not in s_base]
        only_s = [c for c in s_c if c not in g_c and re.sub(r'_\d+$', '', c) not in g_c]
        if only_g or only_s:
            award_diffs += 1
            lines.append('awarding contracts differ: %s: game-only released %s; game-only not released %s; '
                         'SCMDB-only %s' % (p, [c for c in only_g if c not in unreleased],
                                            [c for c in only_g if c in unreleased], only_s))
    lines.append('awarding contracts compared per pool (sub-contracts folded into their parent): %d pools, '
                 'differing: %d' % (len(g_pools), award_diffs))
    return lines


def cmd_scmdb(args):
    folder = Path(getattr(args, 'from'))
    mfile = _newest(folder, 'merged')
    cfile = _newest(folder, 'crafting_blueprints')
    if not mfile:
        sys.exit('no merged-*.json in %s' % folder)
    merged = json.loads(mfile.read_text(encoding='utf-8'))
    crafting = json.loads(cfile.read_text(encoding='utf-8')) if cfile else None
    fetched = args.fetched or datetime.date.fromtimestamp(mfile.stat().st_mtime).isoformat()
    source = 'SCMDB %s, fetched %s' % (merged.get('version'), fetched)
    args.scmdb = str(Path(args.scmdb).with_suffix('.none'))       # build the game side without an old extract
    game_doc = make_doc(args)
    extract, all_awards = scmdb_extract(merged, game_doc, source, fetched)
    lines = compare(game_doc, merged, crafting, all_awards)
    lines.append('pools with no award in the game data: %d; SCMDB names contracts for %d of them: %s'
                 % (sum(1 for v in game_doc['pools'].values() if not any(a['src'] == 'game' for a in v['awards'])),
                    len(extract['awards']), ', '.join(sorted(extract['awards'])) or 'none'))
    report = '\n'.join(lines) + '\n'
    if args.report:
        write_atomic(args.report, report)
    print(report)
    if args.check:
        return 0
    text = json.dumps(extract, ensure_ascii=False, indent=1, sort_keys=True) + '\n'
    out = Path(args.out_extract)
    sweep_temps(out)
    old = out.read_text(encoding='utf-8') if out.exists() else None
    if old != text:
        write_atomic(out, text)
        print('  %s written' % out)
    else:
        print('  %s unchanged' % out)
    return 0


# =========================================================================== main
def default_p4k():
    try:
        import gamedata
    except ImportError:
        return None
    return gamedata.LIVE / 'Data.p4k' if getattr(gamedata, 'LIVE', None) else None


def parse_args(argv=None):
    sys.path.insert(0, str(HERE))
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('build', 'scmdb'):
        p = sub.add_parser(name)
        p.add_argument('--p4k', type=Path, default=default_p4k())
        p.add_argument('--ores', default=str(ORES_FILE))
        p.add_argument('--scmdb', default=str(SCMDB_FILE), help='an SCMDB extract made by the scmdb command')
        p.add_argument('--fixture', help='an invented record set instead of the game (for the tests)')
        p.add_argument('--check', action='store_true', help='write nothing')
        if name == 'build':
            p.add_argument('--out', required=True, help='the file to write (required: no default file)')
        else:
            p.add_argument('--from', required=True, help='folder holding merged-*.json and crafting_blueprints-*.json')
            p.add_argument('--fetched', help='the date the snapshot was fetched (default: its file date)')
            p.add_argument('--report', help='also write the differences to this file')
            p.add_argument('--out-extract', default=str(SCMDB_FILE))
    p = sub.add_parser('dashboard', help='write the dashboard\'s crafting table (never reads the SCMDB extract)')
    p.add_argument('--p4k', type=Path, default=default_p4k())
    p.add_argument('--ores', default=str(ORES_FILE))
    p.add_argument('--fixture', help='an invented record set instead of the game (for the tests)')
    p.add_argument('--check', action='store_true', help='write nothing')
    p.add_argument('--out', default=str(CRAFTING_FILE))
    p = sub.add_parser('blueprints', help='write the dashboard\'s blueprint table (never reads the SCMDB extract)')
    p.add_argument('--p4k', type=Path, default=default_p4k())
    p.add_argument('--ores', default=str(ORES_FILE))
    p.add_argument('--fixture', help='an invented record set instead of the game (for the tests)')
    p.add_argument('--check', action='store_true', help='write nothing')
    p.add_argument('--out', default=str(BLUEPRINTS_FILE))
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.cmd == 'build':
        return cmd_build(args)
    if args.cmd == 'dashboard':
        return cmd_dashboard(args)
    if args.cmd == 'blueprints':
        return cmd_blueprints(args)
    return cmd_scmdb(args)


if __name__ == '__main__':
    sys.exit(main())
