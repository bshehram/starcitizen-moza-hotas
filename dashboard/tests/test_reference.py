"""Checks on the dashboard's reference tables in dashboard/reference/.

Standard library only; needs no game install. Run from the project root:
    python -m unittest dashboard/tests/test_reference.py
or  python -m unittest discover -s dashboard/tests -p test_reference.py

What is checked: the tables (and their hand-entered inputs) parse as JSON with no duplicate or
empty keys, follow their shape, say where every entry came from, and use `place` ids consistently
across locations.json, ores.json, refineries.json and shops.json; ships, contract kinds, shops and
prices against what the log samples print; that each part of the controls strip names the actions
its words describe (plan T781 stage K2); and that the generator never goes online by itself.
"""
import ast
import hashlib
import json
import math
import os
import random
import re
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import types
import unicodedata
import unittest
from collections import defaultdict
from pathlib import Path
from unittest import mock

import browser_gate  # noqa: F401  (the browser tripwire, T347)

REF = Path(__file__).resolve().parent.parent / 'reference'
ROOT = REF.parent.parent
SAMPLES = Path(__file__).resolve().parent / 'samples'
PRICES = REF.parent / 'data' / 'reference' / 'prices.json'
CARDS = ROOT / 'tools' / 'regen_cards.py'
TABLES = ('locations', 'resources', 'ores', 'salvage', 'refineries', 'controls', 'ships', 'contracts', 'shops', 'briefs',
          'law', 'mining', 'ship_weapons', 'daylight', 'guild_jobs')
BUILD = ('5.0.205.51942', '13486822')      # the build the pinned counts below hold for (read from 5.0.205.33738; the hotfix of 2026-12-23 changed none)
VIEWS = ('combat', 'cargo', 'salvage', 'mining', 'mission')
SETTINGS = ('foot', 'ship', 'vehicle', None)
SRC = {'game', 'ref', 'seen', 'user'}
PLACE_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
GUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
PLACE_FIELDS = ('name', 'short', 'kind', 'body', 'system')


class DuplicateKey(ValueError):
    pass


def _no_dupes(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise DuplicateKey('duplicate key %r' % k)
        if k == '':
            raise DuplicateKey('empty key')
        out[k] = v
    return out


def load(name):
    with open(REF / name, encoding='utf-8') as f:
        return json.load(f, object_pairs_hook=_no_dupes)


def read_cards(path):
    """The card tables of tools/regen_cards.py, read with ast (nothing in it is run), by device:
    js1 = AB6 + MHG_L + MHG_R, js2 = MTQ_L + MTQ_R. {device: {label: row}}."""
    import ast
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    consts = {n.targets[0].id: n.value.value for n in tree.body
              if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
              and isinstance(n.value, ast.Constant)}

    def ev(n):
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, ast.List):
            return [ev(x) for x in n.elts]
        if isinstance(n, ast.Dict):
            return {ev(k): ev(v) for k, v in zip(n.keys, n.values)}
        if isinstance(n, ast.Name):
            return consts[n.id]
        if isinstance(n, ast.Call) and getattr(n.func, 'id', None) == 'V':
            tag, text, color = (ev(a) for a in n.args)
            return {'Tag': tag, 'Text': text, 'Color': color}
        raise ValueError('unexpected card expression')

    tables = {n.targets[0].id: ev(n.value) for n in tree.body
              if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
              and n.targets[0].id in ('AB6', 'MHG_L', 'MHG_R', 'MTQ_L', 'MTQ_R')}
    out = {}
    for dev, names in (('js1', ('AB6', 'MHG_L', 'MHG_R')), ('js2', ('MTQ_L', 'MTQ_R'))):
        out[dev] = {row['Label']: row for t in names for row in tables[t] if 'Label' in row}
    return out


class ReferenceTables(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.t = {}
        for name in TABLES:
            cls.t[name] = load('%s.json' % name)
        cls.locs = cls.t['locations']['locations']
        cls.places = {}
        for k, v in cls.locs.items():
            if v.get('place'):
                cls.places.setdefault(v['place'], []).append((k, v))

    # ------------------------------------------------------------------ parsing and _meta
    def test_files_parse_without_duplicate_or_empty_keys(self):
        for name in TABLES:
            with self.subTest(table=name):
                load('%s.json' % name)          # raises on duplicates or empty keys
        for p in sorted(REF.glob('*.hand.json')):
            with self.subTest(hand=p.name):
                load(p.name)

    def test_meta(self):
        for name in TABLES:
            with self.subTest(table=name):
                m = self.t[name]['_meta']
                for k in ('build', 'change', 'generated', 'generator', 'sources'):
                    self.assertIn(k, m)
                self.assertRegex(m['generated'], DATE_RE)
                self.assertTrue(SRC <= set(m['sources']), 'every src value is explained in _meta.sources')

    def test_keys_are_clean(self):
        for name, main in (('locations', 'locations'), ('resources', 'resources'), ('ores', 'ores'),
                           ('ores', 'spots'), ('refineries', 'stations'), ('refineries', 'places'),
                           ('ships', 'ships'), ('ships', 'fleet'), ('contracts', 'contracts'),
                           ('contracts', 'generators'), ('contracts', 'titles'), ('shops', 'shops'),
                           ('ship_weapons', 'weapons'), ('daylight', 'bodies'), ('daylight', 'places'),
                           ('guild_jobs', 'sites')):
            with self.subTest(table=name, map=main):
                for k in self.t[name][main]:
                    self.assertTrue(k and k == k.strip(), 'key %r is empty or has outer spaces' % k)

    # ------------------------------------------------------------------ locations
    def test_locations_shape(self):
        for k, v in self.locs.items():
            with self.subTest(code=k):
                for f in ('name', 'short', 'kind', 'body', 'system', 'place', 'src'):
                    self.assertIn(f, v)
                self.assertTrue(isinstance(v['name'], str) and v['name'])
                self.assertTrue(isinstance(v['short'], str) and v['short'])
                self.assertTrue(isinstance(v['kind'], str) and v['kind'])
                for f in ('body', 'system'):
                    self.assertTrue(v[f] is None or (isinstance(v[f], str) and v[f]))
                self.assertIn(v['src'], SRC)
                if v['place'] is None:
                    self.assertTrue(v.get('candidates') or v.get('note'),
                                    'an entry with no place explains why (candidates or note)')
                else:
                    self.assertRegex(v['place'], PLACE_RE)

    def test_place_ids_are_consistent(self):
        for pid, entries in self.places.items():
            first = entries[0][1]
            for code, v in entries[1:]:
                with self.subTest(place=pid, code=code):
                    for f in PLACE_FIELDS:
                        self.assertEqual(v[f], first[f], '%s differs from %s on %r' % (code, entries[0][0], f))

    def test_candidates_point_at_real_places(self):
        for k, v in self.locs.items():
            if 'candidates' in v:
                with self.subTest(code=k):
                    self.assertIsNone(v['place'])
                    self.assertGreaterEqual(len(v['candidates']), 2)
                    self.assertEqual(len(set(v['candidates'])), len(v['candidates']))
                    for c in v['candidates']:
                        self.assertIn(c, self.places)

    def test_patterns(self):
        pats = self.t['locations']['patterns']
        prefixes = [p['prefix'] for p in pats]
        self.assertEqual(len(prefixes), len(set(prefixes)), 'duplicate pattern prefix')
        self.assertEqual(prefixes, sorted(prefixes, key=lambda s: (-len(s), s)), 'longest prefix first')
        for p in pats:
            with self.subTest(prefix=p.get('prefix')):
                self.assertTrue(p['prefix'] and p['name'] and p['kind'])
                self.assertIn(p['src'], SRC)
                self.assertNotIn(p['prefix'], self.locs)

    def test_known_codes(self):
        """A few codes the user's logs print, with the names the game gives them."""
        expect = {'LOC_RR_S3_L1': ('arc-l1', 'ARC-L1 Wide Forest Station'),
                  'RR_ARC_L1': ('arc-l1', 'ARC-L1 Wide Forest Station'),
                  'LOC_RR_S4_L2': ('mic-l2', 'MIC-L2 Long Forest Station'),
                  'RR_JP_StantonMagnus': ('nyx-gateway-stanton', 'Nyx Gateway'),
                  'OOC_Stanton_3b_Wala': ('wala', 'Wala'),
                  'NewBabbage_LOC': ('new-babbage', 'New Babbage'),
                  'Stanton4_NewBabbage': ('new-babbage', 'New Babbage')}
        for code, (pid, name) in expect.items():
            with self.subTest(code=code):
                self.assertEqual(self.locs[code]['place'], pid)
                self.assertEqual(self.locs[code]['name'], name)

    # ------------------------------------------------------------------ resources
    def test_resources(self):
        res = self.t['resources']['resources']
        self.assertGreater(len(res), 0)
        for k, v in res.items():
            with self.subTest(id=k):
                self.assertRegex(k, GUID_RE)
                self.assertTrue(v['name'] and v['record'])
                self.assertIn(v['src'], SRC)
        self.assertEqual(res['60f116f4-c02a-45b2-9ded-333747795124']['name'], 'Tungsten')

    # ------------------------------------------------------------------ ores
    def test_ores(self):
        ores, spots = self.t['ores']['ores'], self.t['ores']['spots']
        for ore, o in ores.items():
            with self.subTest(ore=ore):
                self.assertIn(o['src'], SRC)
                self.assertTrue(o['rocks'])
                for rk, r in o['rocks'].items():
                    self.assertIn(r['mode'], ('ship', 'vehicle', 'hand'))
                    self.assertTrue(r['signature'] is None or (isinstance(r['signature'], int) and r['signature'] > 0))
                    for c in r['clusters']:
                        for s in c['sizes']:
                            if 'scan' in s:
                                self.assertEqual(r['mode'], 'ship')
                                self.assertEqual(s['scan'], r['signature'] * s['rocks'])
                                for lk in s['lookalikes']:
                                    self.assertIn(lk['ore'], ores)
                                    self.assertNotEqual(lk['ore'], ore)
                                    for sp in lk['same_spots']:
                                        self.assertIn(sp, spots)
                    for p in r['composition']:
                        self.assertIn(p['ore'], ores)
                        self.assertLessEqual(p['min'], p['max'])
                for f in o['found']:
                    self.assertIn(f['spot'], spots)
                    self.assertIn(f['rock'], o['rocks'])
                    self.assertIn(f['src'], SRC)
                    self.assertTrue(0 < f['share'] <= 1)
                q = o.get('quality')
                if q:
                    self.assertIn(q['src'], SRC)
                    if 'values' in q:
                        self.assertEqual(q['values'], [b['value'] for b in q['bands']])
                        self.assertEqual(q['bands'][0]['from'], 0)
                        self.assertEqual(q['bands'][-1]['to'], 1000)
                        for a, b in zip(q['bands'], q['bands'][1:]):
                            self.assertEqual(a['to'] + 1, b['from'])
        for sid, s in spots.items():
            with self.subTest(spot=sid):
                self.assertRegex(sid, PLACE_RE)
                self.assertIn(s['src'], SRC)
                self.assertTrue(s['places'])
                for pid in s['places']:
                    self.assertIn(pid, self.places, 'spot place %r is not in locations.json' % pid)
                for mode, items in s['rocks'].items():
                    for it in items:
                        self.assertIn(it['ore'], ores)

    def test_planets_and_systems(self):
        """Stage PG (plan T277 §4.4, "The places' groups"; NP-R53): each spot's `planet` and each
        system's planets in orbit order, from the game's star map. Stanton's moons are checked against
        the game's own place codes in locations.json (OOC_Stanton_1a_Ariel is Hurston's, OOC_Stanton_1
        Hurston); Pyro's against the chooser's capture [ref]."""
        spots, systems = self.t['ores']['spots'], self.t['ores']['systems']
        self.assertEqual(systems, {
            'Nyx': {'planets': ['Nyx I'], 'moons': {}},           # since T1067: Nyx I's ores, by the ground
            'Pyro': {'planets': ['Pyro I', 'Monox', 'Bloom', 'Pyro IV', 'Pyro V', 'Terminus'],
                     'moons': {'Pyro V': ['Ignis', 'Vatra', 'Adir', 'Fairo', 'Fuego', 'Vuur']}},
            'Stanton': {'planets': ['Hurston', 'Crusader', 'ArcCorp', 'microTech'],
                        'moons': {'Hurston': ['Arial', 'Aberdeen', 'Magda', 'Ita'], 'Crusader': ['Cellin', 'Daymar', 'Yela'],
                                  'ArcCorp': ['Lyria', 'Wala'], 'microTech': ['Calliope', 'Clio', 'Euterpe']}}})
        for system, s in systems.items():
            for planet, ms in s['moons'].items():
                self.assertEqual(sorted(ms), sorted(x['name'] for x in spots.values() if x['kind'] == 'moon'
                                                     and x['planet'] == planet), planet)
        planet_names = {p for s in systems.values() for p in s['planets']}
        for sid, s in spots.items():
            with self.subTest(spot=sid):
                self.assertIn('planet', s)
                self.assertTrue(s['planet'] is None or s['planet'] in systems[s['system']]['planets'])
                if s['kind'] == 'planet':
                    self.assertEqual(s['planet'], s['name'])
                elif s['kind'] != 'moon':
                    self.assertEqual(s['planet'], s['body'] if s['body'] in planet_names else None)
        named = {s['system']: set() for s in spots.values()}
        for s in spots.values():
            named[s['system']] |= {s['planet']} - {None}
        self.assertEqual({k: sorted(v) for k, v in named.items()},
                         {k: sorted(v['planets']) for k, v in systems.items()}, 'every planet a spot names, no other')
        moons = {s['name']: s['planet'] for s in spots.values() if s['kind'] == 'moon'}
        codes = {}
        for k, v in self.locs.items():
            m = re.match(r'^OOC_Stanton_(\d)([a-z]?)_[A-Za-z]+$', k)
            if m:
                codes[(m.group(1), m.group(2))] = v['name']
        stanton = {codes[k]: codes[(k[0], '')] for k in codes if k[1]}
        self.assertEqual(len(stanton), 12)
        pyro = {m: 'Pyro V' for m in ('Adir', 'Fairo', 'Fuego', 'Ignis', 'Vatra', 'Vuur')}
        self.assertEqual(moons, dict(stanton, **pyro))
        self.assertEqual({s['planet'] for s in spots.values() if s['system'] == 'Nyx'}, {None, 'Nyx I'})
        for sid in ('aaron-halo', 'akiro-cluster', 'qv-breaker-station-brk-235', 'stanton-asteroid-mining-bases'):
            self.assertIsNone(spots[sid]['planet'], sid)
        self.assertEqual(spots['pyr2-l1-field']['planet'], 'Monox')
        self.assertEqual(list(spots['lyria'])[:5], ['name', 'kind', 'body', 'planet', 'system'])

    def test_the_slim_ore_table_keeps_planets_and_systems_whole(self):
        """refdata's slim hook (none of its patterns fits a spot object or `systems`) keeps each spot's
        `planet` and the `systems` part as the file has them."""
        import importlib
        if str(ROOT / 'dashboard') not in sys.path:
            sys.path.insert(0, str(ROOT / 'dashboard'))
        refdata = importlib.import_module('scdash.refdata')
        ref = refdata.RefData(folder=REF)
        t = ref._ore_table()
        self.assertEqual(t['systems'], self.t['ores']['systems'])
        for sid, s in self.t['ores']['spots'].items():
            with self.subTest(spot=sid):
                self.assertEqual({k: t['spots'][sid][k] for k in ('name', 'kind', 'body', 'planet', 'system')},
                                 {k: s[k] for k in ('name', 'kind', 'body', 'planet', 'system')})
                self.assertEqual(ref.spot_info(sid)['planet'], s['planet'])
        self.assertEqual(ref.system_planets('pyro'), tuple(self.t['ores']['systems']['Pyro']['planets']))
        self.assertEqual(ref.planet_moons('Pyro', 'Pyro V'), tuple(self.t['ores']['systems']['Pyro']['moons']['Pyro V']))

    def test_clustering_and_the_lone_rock(self):
        """Every clusters[] entry carries `clustering` (the record's probabilityOfClustering as it
        stands); `alone` is on exactly the ship rocks with a signature whose value is under 100, with
        `scan` the rock's own signature and look-alikes in the sizes' shape; and a lone rock never
        reaches `sizes[]` (the hero reads every entry there)."""
        ores = self.t['ores']['ores']
        with_alone = []
        for ore, o in ores.items():
            for code, r in o['rocks'].items():
                for c in r['clusters']:
                    with self.subTest(ore=ore, rock=code, preset=c['preset']):
                        self.assertIn('clustering', c)
                        v = c['clustering']
                        self.assertTrue(v is None or (isinstance(v, (int, float)) and not isinstance(v, bool)))
                        under = isinstance(v, (int, float)) and v < 100
                        want = r['mode'] == 'ship' and bool(r['signature']) and under
                        self.assertEqual('alone' in c, want)
                        if want:
                            with_alone.append(code)
                            self.assertEqual(c['alone']['scan'], r['signature'])
                            for lk in c['alone']['lookalikes']:
                                self.assertEqual(set(lk), {'ore', 'rocks', 'scan', 'diff', 'same_spots'})
                                self.assertNotEqual(lk['ore'], ore)
                                self.assertLessEqual(abs(lk['diff']), 0.01 * r['signature'])
                        self.assertFalse(any(s.get('rocks') == 1 for s in c['sizes']) and want,
                                         'a lone rock went into sizes[]')
        if (self.t['ores']['_meta']['build'], self.t['ores']['_meta']['change']) == BUILD:
            self.assertEqual(len(with_alone), 10)
            self.assertEqual({ores_of for ores_of, o in ores.items() for code in with_alone if code in o['rocks']},
                             {'Quantainium', 'Stileron', 'Savrilium', 'Ouratite', 'Riccite', 'Lindinium'})

    def test_ores_the_user_works_on(self):
        ores = self.t['ores']['ores']
        # on 5.0 some ores have a second surface rock, *_v5, at half the reading: Nyx I's (T1067) [game]
        for ore, sig in (('Tungsten', {3870}), ('Beryl', {3540, 1770}), ('Agricium', {3885, 1942})):
            with self.subTest(ore=ore):
                sigs = {r['signature'] for r in ores[ore]['rocks'].values() if r['mode'] == 'ship'}
                self.assertEqual(sigs, sig)
                self.assertEqual([f['spot'] for f in ores[ore]['found'] if str(f.get('rock')).endswith('_v5')],
                                 [] if ore == 'Tungsten' else ['nyx-i'])
                self.assertEqual(len(ores[ore]['quality']['values']), 8)
                self.assertTrue(any(f['mode'] == 'ship' for f in ores[ore]['found']))

    # ------------------------------------------------------------------ refineries
    def test_refineries(self):
        ref = self.t['refineries']
        ores = self.t['ores']['ores']
        for k, m in ref['methods'].items():
            with self.subTest(method=k):
                self.assertTrue(m['name'])
                self.assertIn(m['src'], SRC)
        self.assertTrue(ref['stations'])
        for pid, st in ref['stations'].items():
            with self.subTest(station=pid):
                self.assertIn(st['src'], SRC)
                self.assertEqual(st['place'], pid)
                self.assertIn(pid, self.places, 'refinery %r is not a place in locations.json' % pid)
                self.assertEqual(st['name'], self.places[pid][0][1]['name'])
                for ore, reports in st['yields'].items():
                    self.assertIn(ore, ores)
                    self.assertTrue(reports)
                    dates = [r['date'] for r in reports]
                    self.assertEqual(dates, sorted(dates, reverse=True), 'newest first')
                    for r in reports:
                        self.assertIsInstance(r['bonus'], int)
                        self.assertRegex(r['date'], DATE_RE)
                        self.assertIn(r['src'], SRC)
                        self.assertTrue(r['source'])
                        self.assertIn(r['source'], ref['_meta'].get('report_sources', {}))

    # ------------------------------------------------------------------ positions
    def test_positions(self):
        n = 0
        for k, v in self.locs.items():
            if 'pos' in v:
                n += 1
                with self.subTest(code=k):
                    self.assertEqual(len(v['pos']), 3)
                    self.assertTrue(all(isinstance(c, int) for c in v['pos']))
        self.assertGreater(n, 0)
        for pid, entries in self.places.items():
            ps = {tuple(v['pos']) for _k, v in entries if 'pos' in v}
            with self.subTest(place=pid):
                self.assertLessEqual(len(ps), 1, 'one place, one position')

    # ------------------------------------------------------------------ controls (card tables)
    def test_controls_match_the_cards(self):
        """Every control named in controls.hand.json exists on the cards, and controls.json still
        carries the cards' wording. Fails when a card label is renamed or a row's wording changes."""
        cards = read_cards(CARDS)
        hand = load('controls.hand.json')
        for mode, m in hand['modes'].items():
            refs = [c for it in m['items'] for c in it['controls']] + ([m['knob']] if m.get('knob') else [])
            for ref in refs:
                with self.subTest(mode=mode, control=ref):
                    dev, _, label = ref.partition(' ')
                    self.assertIn(label, cards.get(dev, {}), '%s is not on the cards' % ref)
        out = self.t['controls']['modes']
        self.assertEqual(set(out), set(hand['modes']))
        # the generator's own result, made now from the hand file and the card tables (no game file
        # read), is the committed table: before, a press row's wording (`card_text`'s press branch) and
        # `press` copied into the items were held only by the committed file (review T231)
        self.assertEqual(import_generator().build_controls(hand), out)
        tags = {'mining': 'Mine:', 'salvage': 'Salv:', 'missile': 'Msl:'}
        for mode, m in out.items():
            self.assertEqual([it.get('press') for it in m['items']], [it.get('press') for it in hand['modes'][mode]['items']], mode)
            for it in m['items']:
                for p in it['parts']:
                    with self.subTest(mode=mode, control=p['control']):
                        dev, _, label = p['control'].partition(' ')
                        row = cards[dev][label]
                        self.assertEqual(p['primary'], row['Primary'])
                        if it.get('press'):
                            # one press of a key that does two things: that job's own words (T221)
                            self.assertEqual(p['text'], next(j['Screen'] for j in row.get('Jobs') or [] if j['Press'] == it['press']))
                        else:
                            self.assertIn(p['text'], [row['Primary']] + [x['Text'] for x in row.get('Variants') or []
                                                                         if x['Tag'] in tags.values()])
                self.assertIn(it['src'], SRC)
                self.assertIn(it.get('status', 'flown'), ('flown', 'unverified', 'trial'))

    def test_no_two_controls_of_a_mode_say_the_same(self):
        """T221 (the README review T219 saw it in a published image): Cargo listed the AP key twice,
        hold and tap, with the same words, because the hand file lists a key once per press only to
        give each job its own status and both rows took the key's joint wording. Each row of a mode's
        strip says something of its own."""
        for mode, m in self.t['controls']['modes'].items():
            with self.subTest(mode=mode):
                texts = [it['text'] for it in m['items']]
                self.assertEqual(sorted(texts), sorted(set(texts)), 'two rows with the same words')
                self.assertEqual(len({it['where'] for it in m['items']}), len(m['items']), 'two rows with the same place')

    # ------------------------------------------------------------------ refining (places and methods)
    def test_refinery_places_and_methods(self):
        ref = self.t['refineries']
        self.assertTrue(ref['places'])
        for pid, p in ref['places'].items():
            with self.subTest(place=pid):
                self.assertIn(pid, self.places)
                self.assertEqual(p['name'], self.places[pid][0][1]['name'])
                self.assertEqual(p['src'], 'game')
                self.assertTrue(p['amenity'] or p['refinery_shop'])
        for pid in ref['stations']:
            with self.subTest(yield_station=pid):
                self.assertIn(pid, ref['places'], 'a station with reported yields has a refinery in the game files')
        self.assertEqual(len(ref['methods']), 9)
        for k, m in ref['methods'].items():
            with self.subTest(method=k):
                self.assertLessEqual(set(m), {'name', 'speed', 'yield', 'detail', 'src'},
                                     'the game holds no numeric cost or time per method: none is invented')
                self.assertIn(m['speed'], ('Slow', 'Normal', 'Fast'))
                self.assertIn(m['yield'], ('low', 'medium', 'high'))
                self.assertEqual(m['src'], 'game')
        self.assertEqual(ref['methods']['FastCareful']['name'], 'Pyrometric Chromalysis')

    # ------------------------------------------------------------------ privacy
    def test_no_personal_data(self):
        """Generic game data only: no Windows user folders, log file names or session ids."""
        bad = re.compile(r'(?i)(C:\\Users\\|AppData|logbackups|Game Build\(|playerId|accountId|geid\b)')
        for p in sorted(REF.glob('*.json')):
            with self.subTest(file=p.name):
                self.assertIsNone(bad.search(p.read_text(encoding='utf-8')))


# ====================================================================== helpers for the round-2 tables
SUB_RE = re.compile(r'^(.+)_(\d+)$')
MARKER_RE = re.compile(r'generator name \[([^\]]*)\], contract \[([^\]]*)\]')
ACCEPTED_RE = re.compile(r'Added notification "Contract (?:Accepted|Complete): +(.+?): "')
SHOP_RE = re.compile(r'shopName\[([^\]]+)\]')
CLASS_RE = re.compile(r"'([A-Z]{3,4}_[A-Za-z0-9_]+?)_(\d{6,})'")


def contract_kind(doc, generator=None, contract=None, title=None):
    """The lookup order contracts.json `_meta.lookup` describes, as the service is to do it.
    Returns (how, kind, view, setting)."""
    cs, gens = doc['contracts'], doc['generators']
    e = cs.get(contract) if contract else None
    if e is None and contract:
        m = SUB_RE.match(contract)
        if m and m.group(1) in cs and int(m.group(2)) < cs[m.group(1)].get('subs', 0):
            e = cs[m.group(1)]
    if e is not None:
        for a in e.get('also') or []:
            if a['generator'] == generator:
                return 'contract', a['kind'], a['view'], e['setting']
        return 'contract', e['kind'], e['view'], e['setting']
    g = gens.get(generator) if generator else None
    if g and g.get('view'):
        return 'generator', g.get('kind', 'unknown'), g['view'], g.get('setting')
    if title:
        t = doc['titles'].get(title)
        if t is None:
            t = next((p for p in doc['title_patterns'] if re.match(p['pattern'], title)), None)
        if t is not None:
            return 'title', t['kind'], t['view'], t['setting']
    for r in doc['rules']:
        for value in (contract, generator):
            if value and re.search(r['pattern'], value):
                return 'rule', r.get('kind', 'unknown'), r['view'], r.get('setting')
    return 'none', 'unknown', 'mission', None


def sample_text():
    """The real (sanitized) log samples. `built_*.log` files are lines made up from the game's
    text for activities no real log covers yet; they prove nothing about what the log prints,
    so the tables are not checked against them here."""
    return '\n'.join(p.read_text(encoding='utf-8', errors='replace')
                     for p in sorted(SAMPLES.glob('*.log')) if not p.name.startswith('built_'))


def fold(s):
    """Compare names without diacritics or case ('Gatac Hyūn' is 'Gatac Hyun' in the game files)."""
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c)).lower()


def import_generator():
    if str(REF) not in sys.path:
        sys.path.insert(0, str(REF))
    import build_reference
    return build_reference


# ====================================================================== the strip's actions (plan T781 stage K2)
RIG = ROOT / 'dashboard' / 'web' / 'rig' / 'rig.json'
MOZA = ROOT / 'MOZA.xml'
STRIP_TAGS = {'mining': 'Mine:', 'salvage': 'Salv:', 'missile': 'Msl:'}


def moza_binds(path=MOZA):
    """MOZA.xml read for KY-C3: ({input: {(actionmap, action)}} for every rebind to a real input, and
    the set of (actionmap, action) the file names at all, its clears included)."""
    import xml.etree.ElementTree as ET
    on, named = defaultdict(set), set()
    for am in ET.parse(path).getroot().iter('actionmap'):
        for act in am.iter('action'):
            named.add((am.get('name'), act.get('name')))
            for rb in act.iter('rebind'):
                inp = (rb.get('input') or '').strip()
                if inp and not inp.endswith('_'):
                    on[inp].add((am.get('name'), act.get('name')))
    return on, named


class StripActions(unittest.TestCase):
    """Plan T781 stage K2 (KY-C1 to KY-C3): each part of controls.json names the actions its words
    describe (`actions`, [actionmap, action] pairs) from the rig reference, so a later stage can put
    the game's keyboard, mouse and gamepad keys beside a strip row and never describe another action
    than the words do. Every part of every mode is checked, against rig.json and MOZA.xml."""

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()
        cls.modes = load('controls.json')['modes']
        cls.hand = load('controls.hand.json')
        cls.cards = read_cards(CARDS)
        rows = json.loads(RIG.read_text(encoding='utf-8'))['rows']
        cls.rig = {(r['device'], r['label']): r for r in rows}
        cls.rig_ids = {r['id'] for r in rows}
        cls.binds, cls.named = moza_binds()

    def parts(self):
        """(mode, hand item, part, rig row) for every part of every item of every mode: the hand item is
        the controls.hand.json item the table's item was made from (the same place in the list; the
        table does not copy `variant`), the rig row is found by its own device and label, not by the
        generator's id rule."""
        out = []
        for mode, m in sorted(self.modes.items()):
            hand_items = self.hand['modes'][mode]['items']
            self.assertEqual([it['controls'] for it in m['items']], [it['controls'] for it in hand_items], mode)
            for it, hit in zip(m['items'], hand_items):
                for p in it['parts']:
                    dev, _, label = p['control'].partition(' ')
                    out.append((mode, hit, p, self.rig.get((dev, label))))
        return out

    def actions_of(self, mode, control, variant=None):
        for _, hit, p, _ in [x for x in self.parts() if x[0] == mode]:
            if p['control'] == control and hit.get('variant') == variant:
                return p['actions']
        self.fail('%s has no %s part (variant %s)' % (mode, control, variant))

    def test_every_part_has_actions(self):
        """KY-C1: every part has `actions`, a list of [actionmap, action] pairs of non-empty strings;
        [] exactly on an unbound control."""
        parts = self.parts()
        self.assertEqual(len(parts), sum(len(it['controls']) for m in self.modes.values() for it in m['items']))
        self.assertGreater(len(parts), 50)
        for mode, it, p, row in parts:
            with self.subTest(mode=mode, control=p['control']):
                self.assertIsInstance(p.get('actions'), list)
                for pair in p['actions']:
                    self.assertIsInstance(pair, list)
                    self.assertEqual(len(pair), 2, pair)
                    self.assertTrue(all(isinstance(x, str) and x for x in pair), pair)
                self.assertEqual(p['actions'] == [], bool(p.get('unbound')))

    def test_each_part_names_the_actions_of_its_words(self):
        """KY-C2, every part of every mode against rig.json: the pairs are exactly the rig row's actions
        of the part the wording was taken from, in the row's order: the mode's card variant where the
        part's text is that variant's (the item's `variant`, else the mode's), else the primary; for a
        `press` item, that job's own actions. (Review item 4 of the plan: mining wording carries the
        mining action, never the primary one.)"""
        seen = defaultdict(int)
        for mode, it, p, row in self.parts():
            with self.subTest(mode=mode, control=p['control']):
                self.assertIsNotNone(row, '%s has no rig row' % p['control'])
                dev, _, label = p['control'].partition(' ')
                card = self.cards[dev][label]
                if it.get('press'):
                    job = next(j for j in row.get('jobs') or [] if j['press'] == it['press'])
                    part = it['press']
                    want = [[a['map'], a['action']] for a in row['actions']
                            if a['part'] == 'primary' and a['action'] in job['actions']]
                else:
                    variant = it.get('variant', self.hand['modes'][mode].get('variant'))
                    var = next((v for v in card.get('Variants') or [] if v['Tag'] == STRIP_TAGS.get(variant)), None)
                    part = variant if var is not None else 'primary'
                    self.assertEqual(p['text'], var['Text'] if var is not None else card['Primary'])
                    want = [[a['map'], a['action']] for a in row['actions'] if a['part'] == part]
                self.assertEqual(p['actions'], want)
                seen[part] += 1
        self.assertLessEqual({'primary', 'mining', 'salvage'}, set(seen), seen)     # variant parts were met

    def test_the_plans_examples(self):
        """KY-C2's examples [seen in rig.json, 2026-12-14]: the trigger in combat carries the game's
        default left live on it (rig.json's `stock`) after guns group 1; a right-hat push in mining its
        module slot, not the primary sub-target cycle; Cargo's tractor-distance item (`variant`
        salvage) the vehicle tractor action, not the primary scan angle."""
        self.assertEqual(self.actions_of('combat', 'js1 1'), [['spaceship_weapons', 'v_weapon_preset_fire_guns0'],
                                                              ['spaceship_weapons', 'v_weapon_preset_attack']])
        self.assertEqual(self.actions_of('mining', 'js1 12'), [['spaceship_mining', 'v_mining_use_consumable1']])
        self.assertEqual(self.actions_of('cargo', 'js1 17', 'salvage'),
                         [['spaceship_salvage', 'tractor_beam_vehicle_increase_distance']])
        self.assertEqual(self.actions_of('mining', 'js1 22'), [['spaceship_mining', 'v_increase_mining_throttle']])
        self.assertEqual(self.actions_of('mining', 'js2 Slider'), [['spaceship_mining', 'v_mining_throttle']])

    def test_every_action_is_bound_on_that_control(self):
        """KY-C3: every pair is an action MOZA.xml binds on one of that rig row's inputs, or a game
        default rig.json lists there (`stock`) that MOZA.xml does not name in that map, so that it
        stays live; so the keys beside a row cannot describe another action than the words do."""
        stock = []
        for mode, it, p, row in self.parts():
            for pair in p['actions']:
                with self.subTest(mode=mode, control=p['control'], action=pair):
                    key = tuple(pair)
                    if any(key in self.binds.get(i, ()) for i in row['inputs']):
                        continue
                    self.assertTrue([a for a in row['actions'] if (a['map'], a['action']) == key and a.get('stock')],
                                    '%s is neither bound on %s in MOZA.xml nor a default rig.json lists there'
                                    % (pair, row['inputs']))
                    self.assertNotIn(key, self.named, 'MOZA.xml names %s, so its default is not live' % (pair,))
                    stock.append(key)
        self.assertIn(('spaceship_weapons', 'v_weapon_preset_attack'), stock)

    def test_the_id_rule_is_the_rig_references(self):
        """rig_row_id gives every rig row's own id from its device and label (the rule of row_id in
        tools/regen_cards.py), and every control controls.hand.json names has a rig row."""
        for (dev, label), r in self.rig.items():
            with self.subTest(row=r['id']):
                self.assertEqual(self.br.rig_row_id('%s %s' % (dev, label)), r['id'])
        for mode, m in self.hand['modes'].items():
            for ref in [c for it in m['items'] for c in it['controls']]:
                with self.subTest(mode=mode, control=ref):
                    self.assertIn(self.br.rig_row_id(ref), self.rig_ids)

    def rig_copy(self, d, change):
        doc = json.loads(RIG.read_text(encoding='utf-8'))
        change(doc)
        p = Path(d) / 'rig.json'
        p.write_text(json.dumps(doc), encoding='utf-8')
        return p

    def test_a_control_rig_json_lacks_stops_the_run(self):
        """A control with no rig row, or a rig.json that cannot be read, stops the run with the reason
        and what to run; nothing is written with a part that has no actions."""
        with tempfile.TemporaryDirectory() as d:
            p = self.rig_copy(d, lambda doc: doc.__setitem__('rows', [r for r in doc['rows'] if r['id'] != 'js2-slider']))
            with self.assertRaises(SystemExit) as cm:
                self.br.build_controls(self.hand, rig_path=p)
            self.assertIn("mining: 'js2 Slider' has no row 'js2-slider' in rig.json", str(cm.exception.code))
            self.assertIn('regen_cards.py', str(cm.exception.code))
            for bad in ('missing.json', 'bad.json', 'norows.json'):
                with self.subTest(file=bad):
                    if bad != 'missing.json':
                        (Path(d) / bad).write_text('{"rows": 3}' if bad == 'norows.json' else '{"rows": [', encoding='utf-8')
                    with self.assertRaises(SystemExit) as cm:
                        self.br.build_controls(self.hand, rig_path=Path(d) / bad)
                    self.assertIn('cannot be read', str(cm.exception.code))
                    self.assertIn('regen_cards.py', str(cm.exception.code))

    def test_a_press_item_takes_its_jobs_actions(self):
        """A hand item with `press` (none today; the AP key's tap and hold until 2026-12-08, root
        reference/ISSUES.md item 35) names that job's actions only, each with its map; a rig row with
        no such job stops the run."""
        cards = self.br.read_card_tables()
        cards['js2']['10'] = dict(cards['js2']['10'], Jobs=[{'Press': 'tap', 'Screen': 'Dock'},
                                                            {'Press': 'hold', 'Screen': 'Autoland'}])

        def add_jobs(doc):
            r = next(r for r in doc['rows'] if r['id'] == 'js2-10')
            r['actions'].insert(0, {'part': 'primary', 'map': 'spaceship_docking', 'action': 'v_toggle_docking_request'})
            r['jobs'] = [{'press': 'tap', 'actions': ['v_toggle_docking_request']},
                         {'press': 'hold', 'actions': ['v_autoland']}]
        hand = {'modes': {'cargo': {'items': [{'where': 'AP key, tap', 'controls': ['js2 10'], 'press': 'tap'},
                                              {'where': 'AP key, hold', 'controls': ['js2 10'], 'press': 'hold'}]}}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(self.br, 'read_card_tables', return_value=cards):
            got = self.br.build_controls(hand, rig_path=self.rig_copy(d, add_jobs))
            tap, hold = [it['parts'][0] for it in got['cargo']['items']]
            self.assertEqual((tap['text'], tap['actions']), ('Dock', [['spaceship_docking', 'v_toggle_docking_request']]))
            self.assertEqual((hold['text'], hold['actions']), ('Autoland', [['spaceship_movement', 'v_autoland']]))
            with self.assertRaises(SystemExit) as cm:
                self.br.build_controls(hand, rig_path=self.rig_copy(d, lambda doc: None))
            self.assertIn("cargo: 'js2 10' has no tap job in rig.json", str(cm.exception.code))

    def test_build_controls_reads_only_the_rig_fields(self):
        """build_controls and part_actions read a rig row's keys only from RIG_ROW_FIELDS, an action's
        from RIG_ACTION_FIELDS and a job's from RIG_JOB_FIELDS, the lists read_rig_rows cuts rows to
        and rig_bytes hashes: a new key read there must be added to them, or the hash would miss its
        edits."""
        tree = ast.parse((REF / 'build_reference.py').read_text(encoding='utf-8'))
        read = {'rrow': set(), 'rig_row': set(), 'a': set(), 'job': set()}
        for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('build_controls', 'part_actions')]:
            for node in ast.walk(fn):
                if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in read \
                        and isinstance(node.slice, ast.Constant):
                    read[node.value.id].add(node.slice.value)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'get' \
                        and isinstance(node.func.value, ast.Name) and node.func.value.id in read and node.args \
                        and isinstance(node.args[0], ast.Constant):
                    read[node.func.value.id].add(node.args[0].value)
        self.assertTrue({'actions', 'jobs'} <= read['rig_row'], read)        # the walk found the reads
        self.assertTrue({'part', 'map', 'action'} <= read['a'], read)
        self.assertTrue({'press', 'actions'} <= read['job'], read)
        self.assertLessEqual(read['rrow'] | read['rig_row'], set(self.br.RIG_ROW_FIELDS))
        self.assertLessEqual(read['a'], set(self.br.RIG_ACTION_FIELDS))
        self.assertLessEqual(read['job'], set(self.br.RIG_JOB_FIELDS))
        rows = list(self.br.read_rig_rows().values())
        self.assertEqual(len(rows), len(self.rig))
        self.assertLessEqual({k for r in rows for k in r}, set(self.br.RIG_ROW_FIELDS))
        self.assertLessEqual({k for r in rows for a in r['actions'] for k in a}, set(self.br.RIG_ACTION_FIELDS))
        self.assertLessEqual({k for r in rows for j in r.get('jobs') or [] for k in j}, set(self.br.RIG_JOB_FIELDS))


# ====================================================================== ships
class Ships(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = load('ships.json')
        cls.ships, cls.fleet = cls.doc['ships'], cls.doc['fleet']
        cls.hand = load('ships.hand.json')

    def test_shape(self):
        how = self.doc['_meta']['cargo_how_means']
        self.assertGreater(len(self.ships), 500)
        for k, e in self.ships.items():
            with self.subTest(cls=k):
                self.assertRegex(k, r'^[A-Za-z0-9_]+$')
                self.assertTrue(e['name'])
                self.assertIn(e['kind'], ('ship', 'ground vehicle'))
                self.assertIn(e['cargo_how'], how)
                if e['cargo_how'] == 'several named grids':
                    self.assertEqual(e['cargo_scu'], self.hand['ships'].get(k, {}).get('cargo_scu'))  # null, or ours
                    self.assertGreaterEqual(len(e['cargo_grids']), 2)
                else:
                    self.assertIsInstance(e['cargo_scu'], int)
                    self.assertGreaterEqual(e['cargo_scu'], 0)
                    self.assertEqual(e['cargo_scu'] > 0, e['cargo_how'] in ('loadout', 'named grid'))
                self.assertTrue(e['crew'] is None or isinstance(e['crew'], int))
                self.assertEqual(e['src'], 'game')

    def test_golem_ox_cargo(self):
        self.assertEqual(self.ships['DRAK_Golem_OX']['cargo_scu'], 64)
        self.assertEqual(self.ships['DRAK_Golem_OX']['cargo_how'], 'loadout')
        self.assertEqual(self.ships['ANVL_Liberator']['cargo_scu'], 400)

    def test_fleet_is_claude_md_section_11(self):
        """Every ship in the root AGENTS.md section 11 table is a fleet class here, and no other."""
        text = (ROOT / 'reference' / 'FLEET.md').read_text(encoding='utf-8')
        sec = text[text.index('## 11. Fleet'):text.index('### 11.1')]
        names = {fold(n) for n in re.findall(r'^\| \*\*(.+?)\*\* \|', sec, re.M)}
        self.assertEqual(len(names), 10)           # the fleet of 2027-01-01: the six of 2026-12-13, the Dragonfly, the Ursa Medivac, the Clipper and the Pulse
        self.assertEqual(names, {fold(f['name']) for f in self.fleet.values()})
        for cls in self.fleet:
            self.assertIn(cls, self.ships)

    def test_fleet_jobs(self):
        jobs = {cls: f['job'] for cls, f in self.fleet.items()}
        self.assertEqual({c: j for c, j in jobs.items() if j},
                         {'DRAK_Golem_Teach': 'mining', 'DRAK_Golem_OX': 'cargo', 'ORIG_m80': 'combat',
                          'DRAK_Clipper': 'combat', 'RSI_Salvation': 'salvage'})
        self.assertEqual({c for c, j in jobs.items() if j is None}, {'ANVL_Liberator', 'ANVL_C8R_Pisces', 'MRAI_Pulse', 'DRAK_Dragonfly', 'RSI_Ursa_Medivac'})
        self.assertNotIn('DRAK_Golem', jobs, "the Teach's Special is its own class, not the plain Golem")
        for f in self.fleet.values():
            self.assertEqual(f['src'], 'user')
        self.assertEqual({c: f.get('job') for c, f in self.hand['fleet'].items()}, jobs)

    # Task T218: the pilot's seat's operator modes, written out from the game's records (T216's DIAGNOSIS
    # §4.1 and its out/availability.txt; the second array, `by_master`, read by T218), not from the code.
    # The records' lists, written out from the game's records (T216's DIAGNOSIS §4.1 for the Golem's and
    # the Golem OX's; the rest read by T218 and the fix round T252 [game, build 4.10.201.48085]).
    COMBAT = {'SCM': {'default': 'GUN', 'modes': ['GUN', 'MSL', 'SCN']},
              'NAV': {'default': 'QTM', 'modes': ['FLT', 'SCN', 'QTM']},
              'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'MSL', 'SCN']},
                            'NAV': {'default': 'QTM', 'modes': ['GUN', 'MSL', 'SCN', 'QTM']}}}
    SALVAGE = {'SCM': {'default': 'GUN', 'modes': ['GUN', 'TUR', 'MSL', 'SCN', 'SALV']},
               'NAV': {'default': 'QTM', 'modes': ['FLT', 'SCN', 'QTM', 'SALV']},
               'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'TUR', 'MSL', 'SCN', 'SALV']},
                             'NAV': {'default': 'QTM', 'modes': ['GUN', 'TUR', 'MSL', 'SCN', 'QTM', 'SALV']}}}
    RECORDS = {
        'OperatorModeAvailability_DRAK_Golem_MiningSeat': {
            'SCM': {'default': 'GUN', 'modes': ['GUN', 'MSL', 'SCN', 'MINE']},
            'NAV': {'default': 'QTM', 'modes': ['FLT', 'SCN', 'MINE', 'QTM']},
            'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'MSL', 'SCN', 'MINE']},
                          'NAV': {'default': 'QTM', 'modes': ['GUN', 'MSL', 'SCN', 'MINE', 'QTM']}}},
        'OperatorModeAvailability_GravLev': {
            'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN']}, 'NAV': {'default': 'GUN', 'modes': ['GUN', 'SCN']},
            'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN']}, 'NAV': {'default': 'GUN', 'modes': ['GUN', 'SCN']}}},
        'OperatorModeAvailability_SalvageSeat_Missiles': SALVAGE,
        'OperatorModeAvailability_SalvageSeat': SALVAGE,
        'OperatorModeAvailability_SalvageSeat_onlyguns': {
            'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN', 'SALV']},
            'NAV': {'default': 'QTM', 'modes': ['FLT', 'SCN', 'QTM', 'SALV']},
            'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN', 'SALV']},
                          'NAV': {'default': 'QTM', 'modes': ['GUN', 'SCN', 'QTM', 'SALV']}}},
        'OperatorModeAvailability_Industialist': {
            'SCM': {'default': 'GUN', 'modes': ['GUN', 'MSL', 'SCN', 'MINE', 'SALV']},
            'NAV': {'default': 'QTM', 'modes': ['FLT', 'SCN', 'MINE', 'QTM', 'SALV']},
            'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'MSL', 'SCN', 'MINE', 'SALV']},
                          'NAV': {'default': 'QTM', 'modes': ['GUN', 'MSL', 'SCN', 'MINE', 'QTM', 'SALV']}}},
        'OperatorModeAvailability_CombatSeat': COMBAT,
        'OperatorModeAvailability_CombatSeat_Nomissiles': {     # the Dragonfly's [game, build 5.0.205.51942]
            'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN']}, 'NAV': {'default': 'QTM', 'modes': ['FLT', 'SCN', 'QTM']},
            'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN']}, 'NAV': {'default': 'QTM', 'modes': ['GUN', 'SCN', 'QTM']}}},
        # The MOLE's pilot seat (T564), and the Prospector's (T571): the Golem's record without its missile mode
        # [game: the record's arrays differ from the Golem's only in the Missile entry, read 2026-12-09].
        'OperatorModeAvailability_MiningSeat': {
            'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN', 'MINE']},
            'NAV': {'default': 'QTM', 'modes': ['FLT', 'SCN', 'MINE', 'QTM']},
            'by_master': {'SCM': {'default': 'GUN', 'modes': ['GUN', 'SCN', 'MINE']},
                          'NAV': {'default': 'QTM', 'modes': ['GUN', 'SCN', 'MINE', 'QTM']}}},
    }
    # Each fleet ship's (record, seat item), and those of the ships that left the fleet on 2026-12-07 and of the
    # MOLE and the Prospector, both turned down by 2026-12-10 (root AGENTS.md §11), whose records stay checked. The Ironclad Assault's pilot-named seat item sits on
    # hardpoint_seat_remote_turret_left (fix round T252, review T235 item 2); the Ursa, back since 2026-12-31, is a
    # ground vehicle and has none. The Teach's Special has the Golem's seat and record [game].
    SEATS = {
        'DRAK_Golem_Teach': ('OperatorModeAvailability_DRAK_Golem_MiningSeat', 'DRAK_Golem_SCItem_Seat_Pilot'),
        'DRAK_Golem': ('OperatorModeAvailability_DRAK_Golem_MiningSeat', 'DRAK_Golem_SCItem_Seat_Pilot'),
        'DRAK_Golem_OX': ('OperatorModeAvailability_SalvageSeat_Missiles', 'DRAK_Golem_OX_SCItem_Seat_Pilot'),
        'RSI_Salvation': ('OperatorModeAvailability_SalvageSeat_onlyguns', 'RSI_Salvation_SCItem_SeatDashboard'),
        'GAMA_Hyun': ('OperatorModeAvailability_Industialist', 'GAMA_Hyun_Pilot_Seat'),
        'DRAK_Ironclad_Assault': ('OperatorModeAvailability_SalvageSeat', 'DRAK_Ironclad_SCItem_SeatDashboard_Pilot'),
        'ANVL_Liberator': ('OperatorModeAvailability_CombatSeat', 'ANVL_Liberator_Seat_Pilot'),
        'ORIG_m80': ('OperatorModeAvailability_CombatSeat', 'Orig_m80_Seat_Pilot'),
        'RSI_Perseus': ('OperatorModeAvailability_CombatSeat', 'RSI_Perseus_Pilot_SeatDashboard'),
        'DRAK_Corsair': ('OperatorModeAvailability_CombatSeat', 'DRAK_Corsair_Seat_Pilot'),
        'ANVL_C8R_Pisces': ('OperatorModeAvailability_CombatSeat', 'ANVL_Pisces_C8R_Seat_Pilot'),
        'CRUS_Spirit_C1': ('OperatorModeAvailability_CombatSeat', 'CRUS_Spirit_Seat_Pilot'),  # [game, build 5.0.205.33738]
        'ORIG_135c': ('OperatorModeAvailability_CombatSeat', 'ORIG_100i_SCItem_Seat_Pilot'),  # [game, build 5.0.205.33738]
        'RSI_Galaxy': ('OperatorModeAvailability_CombatSeat', 'RSI_Galaxy_Pilot_SeatDashboard'),  # [game, build 5.0.205.51942]
        'DRAK_Clipper': ('OperatorModeAvailability_CombatSeat', 'DRAK_Clipper_Pilot_Seat'),  # [game, build 5.0.205.51942]
        'DRAK_Dragonfly': ('OperatorModeAvailability_CombatSeat_Nomissiles', 'DRAK_Dragonfly_SCItem_Seat_Pilot'),  # [game, build 5.0.205.51942]
        'MRAI_Pulse': ('OperatorModeAvailability_GravLev', 'MRAI_Pulse_Seat_Pilot'),  # [game, build 5.0.205.51942]
        'ARGO_MOLE': ('OperatorModeAvailability_MiningSeat', 'ARGO_MOLE_SCItem_Seat'),
        'MISC_Prospector': ('OperatorModeAvailability_MiningSeat', 'MISC_Prospector_SCItem_Seat'),
    }

    def test_the_fleet_s_pilot_seats(self):
        """Every fleet ship, and every ship of SEATS, names its pilot seat's record, whose lists equal the
        literal; the Ursa (a ground vehicle) names none."""
        recs = self.doc['operator_records']
        for cls in sorted(set(self.fleet) | set(self.SEATS) | {'RSI_Ursa_Medivac'}):
            with self.subTest(cls=cls):
                e = self.ships[cls]
                got = (e.get('operator_modes'), e.get('pilot_seat'))
                self.assertEqual(got, self.SEATS.get(cls, (None, None)))
                if got[0] is not None:
                    self.assertEqual(recs[got[0]], self.RECORDS[got[0]])
        self.assertLessEqual(set(self.fleet) - {'RSI_Ursa_Medivac'}, set(self.SEATS))

    def test_a_seat_named_for_the_pilot_off_the_pilot_port(self):
        """Fix round T252 (review T235 item 2): with no pilot port, the seat item named for the pilot [game]."""
        for cls in ('DRAK_Ironclad', 'DRAK_Ironclad_Assault'):
            self.assertEqual((self.ships[cls].get('operator_modes'), self.ships[cls].get('pilot_seat')),
                             ('OperatorModeAvailability_SalvageSeat', 'DRAK_Ironclad_SCItem_SeatDashboard_Pilot'), cls)
        for cls in ('CRUS_Starfighter_Ion', 'CRUS_Starfighter_Inferno'):
            self.assertEqual((self.ships[cls].get('operator_modes'), self.ships[cls].get('pilot_seat')),
                             ('OperatorModeAvailability_CombatSeat', 'CRUS_Starfighter_SCItem_Seat_Pilot'), cls)
        self.assertNotIn('operator_modes', self.ships['DRAK_Caterpillar'], 'no seat for the pilot in its loadout')

    def test_the_pilot_seat_rule(self):
        """build_reference.pilot_seats on written-out loadouts: the pilot port first, then the item named for
        the pilot (not a co-pilot's), then one record carried by every seat not named for a turret."""
        br = import_generator()
        port = ('hardpoint_seat_pilot', 'X_Seat_Pilot', 'A')
        self.assertEqual(br.pilot_seats([port, ('hardpoint_seat', 'X_Seat_Gunner', 'B')]), {('X_Seat_Pilot', 'A')})
        self.assertEqual(br.pilot_seats([port, ('hardpoint_pilot_seat', 'Y', 'C')]), {('X_Seat_Pilot', 'A'), ('Y', 'C')})
        self.assertEqual(br.pilot_seats([('hardpoint_seat_remote_turret_left', 'X_SeatDashboard_Pilot', 'S'),
                                         ('hardpoint_seat_remote_turret_right', 'X_SeatDashboard_Operations', 'T')]),
                         {('X_SeatDashboard_Pilot', 'S')})
        for copilot in ('X_Seat_CoPilot', 'X_Seat_Co_Pilot'):
            self.assertEqual(br.pilot_seats([('hardpoint_seat_a', copilot, 'C'), ('hardpoint_seat_b', 'X_Seat_Gunner', 'G')]),
                             set(), copilot)
        self.assertEqual(br.pilot_seats([('hardpoint_seat_a', 'X_Seat_Front', 'S'), ('hardpoint_seat_b', 'X_Seat_Rear', 'S'),
                                         ('hardpoint_turret_top', 'X_Turret_Top', 'T')]), {(None, 'S')})
        self.assertEqual(br.pilot_seats([('hardpoint_seat_a', 'X_Seat_Front', 'S'), ('hardpoint_seat_b', 'X_Seat_Rear', 'R')]), set())
        self.assertEqual(br.pilot_seats([]), set())

    def test_operator_modes_shape(self):
        """Fix round T252 (review T235 item 7): each class names its record, kept once in `operator_records`."""
        names = {'GUN', 'MSL', 'SCN', 'MINE', 'SALV', 'QTM', 'FLT', 'TUR'}
        recs = self.doc['operator_records']
        for r, rec in recs.items():
            with self.subTest(record=r):
                self.assertTrue(r.startswith('OperatorModeAvailability_'))
                self.assertEqual(set(rec), {'SCM', 'NAV', 'by_master'})
                for part in (rec, rec['by_master']):
                    for m in ('SCM', 'NAV'):
                        self.assertEqual(set(part[m]), {'default', 'modes'})
                        self.assertTrue(set(part[m]['modes']) <= names)
                        self.assertIn(part[m]['default'], names | {None})
        count, used = 0, set()
        for k, e in self.ships.items():
            om = e.get('operator_modes')
            if om is None:
                self.assertNotIn('pilot_seat', e, k)
                continue
            count += 1
            used.add(om)
            with self.subTest(cls=k):
                self.assertEqual(e['kind'], 'ship', 'a ground vehicle has no master mode')
                self.assertIn(om, recs)
                self.assertTrue(e['pilot_seat'] is None or isinstance(e['pilot_seat'], str))
        self.assertEqual(used, set(recs), 'every record is named by a class')
        self.assertEqual(count, self.doc['_meta']['counts']['operator_modes'])
        self.assertEqual(len(recs), self.doc['_meta']['counts']['operator_records'])
        self.assertGreater(count, 1000)
        self.assertIn('operator_records', self.doc['_meta']['operator_modes_means'])

    def test_refdata_keeps_each_record_once(self):
        """RefData hands one dict per record, named, and the distinct records for a seat not known: the two
        pairs of records with the same lists count once [game]."""
        sys.path.insert(0, str(REF.parent))
        from scdash import refdata
        r = refdata.RefData(REF)
        golem = r.operator_modes('DRAK_Golem')
        self.assertEqual({k: v for k, v in golem.items() if k != 'record'}, self.RECORDS[golem['record']])
        self.assertEqual(golem['record'], 'OperatorModeAvailability_DRAK_Golem_MiningSeat')
        self.assertIs(r.operator_modes('drak_golem'), golem)
        self.assertIs(r.operator_modes('ANVL_Liberator'), r.operator_modes('DRAK_Corsair'))
        self.assertIsNone(r.operator_modes('RSI_Ursa_Medivac'))
        self.assertIsNone(r.operator_modes('NOT_A_CLASS_9'))
        self.assertNotIn('operator_modes', r.ship('DRAK_Golem'), 'kept out of the snapshot')
        distinct = r.operator_records()
        names = [x['record'] for x in distinct]
        self.assertEqual(len(self.doc['operator_records']), 15)     # 5.0 adds SalvageTurret
        self.assertEqual(len(names), 13)
        self.assertNotIn('OperatorModeAvailability_SalvageSeat_Missiles', names, 'the same lists as SalvageSeat')
        self.assertNotIn('OperatorModeAvailability_RefuelSeat', names, 'the same lists as CombatSeat_RemoteTurret')
        self.assertIn('OperatorModeAvailability_SalvageSeat', names)
        self.assertIs(r.operator_records(), distinct)
        self.assertEqual(refdata.RefData(REF / 'no such folder').operator_records(), ())

    def test_log_classes_resolve(self):
        """The vehicle classes the sanitized log samples print are keys (the log's own spelling)."""
        classes = set(m.group(1) for m in CLASS_RE.finditer(sample_text()))
        self.assertIn('ORIG_m80', classes)
        for c in sorted(classes):
            with self.subTest(cls=c):
                self.assertIn(c, self.ships)


# ====================================================================== a ship's stock fit (stage FW2d)
def _fit(guns=(), racks=(), shields=(), t_guns=(), t_racks=(), unlisted=0):
    """A fit in the table's shape from (size, n) pairs, the largest size first; the t_ lists are `turrets`'."""
    def rows(v):
        return [{'size': s, 'n': n} for s, n in v]
    return {'guns': rows(guns), 'racks': rows(racks), 'shields': rows(shields),
            'turrets': {'guns': rows(t_guns), 'racks': rows(t_racks), 'unlisted': unlisted}}


# Root AGENTS.md section 11's rows marked [game] for these four ships, written here by hand from that
# text (Origin M80: "2x S5 + 2x S4 guns, 4 missile racks, 2x S2 shields"; Drake Golem: "2x S1 guns, 2x S1 missile
# racks, 1x S1 shield"; RSI Salvation: "2x S1 guns, 2x S1 shields, no missile racks"; Anvil Liberator: "no pilot
# guns: 4x S4 missile racks, ... 2x S3 shields"). Section 11 gives the M80's racks no size; S4 is the records'.
# The `turrets` parts are from the walk of the records (ruling U56; the Architect's walk, T401's fit3_out.json), not
# from section 11, which gives the Liberator's turrets (one manned S5, two remote S3) without gun counts and without
# its two point-defense turrets (its 2 unlisted: each listed with nothing under it, its guns in its own default
# loadout).
FIT_KNOWN = {'ORIG_m80': _fit(guns=((5, 2), (4, 2)), racks=((4, 4),), shields=((2, 2),)),
             'DRAK_Golem': _fit(guns=((1, 2),), racks=((1, 2),), shields=((1, 1),)),
             'RSI_Salvation': _fit(guns=((1, 2),), shields=((1, 2),)),
             'ANVL_Liberator': _fit(racks=((4, 4),), shields=((3, 2),), t_guns=((5, 2), (3, 4)), unlisted=2)}
FIT_ROWS = (1010, 101)      # rows with a fit and without, on BUILD
# ships.json's _meta.counts on BUILD (ruling U59 row 7): the rows with a fit and, by the first stop the walk meets,
# those without. On 832c547 (stage FW2d) the reasons were 82, 8 and 1: RSI_Bengal_PU_AI_UEE_FleetWeek_2021 now stops
# first at a missile turret listed empty whose own loadout holds racks (ruling U60), before its item with no record.
FIT_COUNTS = {'fit': 1010, 'no_fit': {'unresolved item': 90, 'xml loadout': 9, 'own loadout': 2}}
# On BUILD: rows whose turrets.guns is not empty, rows whose turrets.racks is not empty, rows with unlisted above 0,
# and the sum of unlisted (ruling U56's walk, RULINGS-FW2d.md "What I read myself").
FIT_TURRET_COUNTS = (477, 22, 109, 628)
# Seven rows read apart from the builder, by the Architect's own walk of the records under the ruled rule (task T401,
# fit3.py: it shares the builder's record decoder, not its walk), pinned on BUILD (the FW2d-b brief, line 2). The
# Tumbril Storm's gun sits in a remote turret; the Ballista's and the Nova's missile launchers are ground racks
# (GroundVehicleMissileLauncher, ruling U57) in turrets; the Ursa Medivac's shield generator has size 0.
FIT_PINNED = {
    'TMBL_Storm': _fit(shields=((0, 1),), t_guns=((3, 1),)),
    'ANVL_Ballista': _fit(shields=((0, 2),), t_guns=((2, 2),), t_racks=((7, 2), (5, 2))),
    'TMBL_Nova': _fit(shields=((0, 3),), t_guns=((5, 1), (2, 2)), t_racks=((6, 2),)),
    'RSI_Perseus': _fit(racks=((5, 2),), shields=((3, 2),), t_guns=((8, 4), (3, 8)), unlisted=6),
    'ORIG_890Jump': _fit(racks=((5, 2),), shields=((4, 2),), t_guns=((4, 4), (3, 4)), t_racks=((4, 4),), unlisted=7),
    'RSI_Scorpius': _fit(guns=((3, 4),), racks=((4, 4),), shields=((2, 1),), unlisted=1),
    'RSI_Ursa_Medivac': _fit(shields=((0, 1),), t_guns=((1, 2),)),
}


class ShipFit(unittest.TestCase):
    """ships.json's `fit` (rulings U56 to U61, stage FW2d-b): where the
    class's default loadout puts its stock guns, racks and shields, outside turrets or in `turrets`, absent where
    the loadout does not walk."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('ships.json')
        cls.ships = cls.doc['ships']
        cls.br = import_generator()

    def on_build(self):
        return (self.doc['_meta']['build'], self.doc['_meta']['change']) == BUILD

    def test_up_r53_the_four_known_ships(self):
        for cls_name, want in FIT_KNOWN.items():
            with self.subTest(cls=cls_name):
                self.assertEqual(self.ships[cls_name].get('fit'), want)

    def test_seven_rows_read_apart_from_the_builder(self):
        """FIT_PINNED, from the Architect's own walk (task T401), on BUILD."""
        if not self.on_build():
            self.skipTest('pinned on build %s' % BUILD[0])
        for cls_name, want in FIT_PINNED.items():
            with self.subTest(cls=cls_name):
                self.assertEqual(self.ships[cls_name].get('fit'), want)

    def check_rows(self, rows, what):
        """A list of {size, n}: whole numbers, a size from 0 up (the S00 shield generators of ground vehicles have
        Size 0), a count from 1 up, sizes falling."""
        self.assertIsInstance(rows, list, what)
        sizes = []
        for r in rows:
            self.assertEqual(set(r), {'size', 'n'}, what)
            for v in r.values():
                self.assertIs(type(v), int, what)
            self.assertGreaterEqual(r['size'], 0, what)
            self.assertGreaterEqual(r['n'], 1, what)
            sizes.append(r['size'])
        self.assertEqual(sizes, sorted(set(sizes), reverse=True), what)

    def test_shape(self):
        """Present only as a whole fit: exactly guns, racks, shields and turrets; turrets exactly guns, racks and
        unlisted (a whole number from 0 up); all five lists of {size, n}; never an empty or null key."""
        n_fit = 0
        for k, e in self.ships.items():
            if 'fit' not in e:
                continue
            n_fit += 1
            with self.subTest(cls=k):
                f = e['fit']
                self.assertEqual(set(f), {'guns', 'racks', 'shields', 'turrets'})
                for kind in ('guns', 'racks', 'shields'):
                    self.check_rows(f[kind], kind)
                t = f['turrets']
                self.assertIsInstance(t, dict)
                self.assertEqual(set(t), {'guns', 'racks', 'unlisted'})
                self.check_rows(t['guns'], 'turrets.guns')
                self.check_rows(t['racks'], 'turrets.racks')
                self.assertIs(type(t['unlisted']), int)
                self.assertGreaterEqual(t['unlisted'], 0)
        if self.on_build():
            self.assertEqual((n_fit, len(self.ships) - n_fit), FIT_ROWS)

    def test_the_counts(self):
        """_meta.counts `fit` and `no_fit` (ruling U59 row 7) cover the table on every build: `fit` is the rows with
        one, the reasons are FIT_WHY's and occur, and fit plus no_fit is every row. Pinned on BUILD, with the turret
        counts of ruling U56's walk."""
        c = self.doc['_meta']['counts']
        rows = [e for e in self.ships.values() if isinstance(e, dict)]
        self.assertEqual(c['fit'], sum(1 for e in rows if 'fit' in e))
        self.assertEqual(c['fit'] + sum(c['no_fit'].values()), len(rows))
        for why, n in c['no_fit'].items():
            self.assertIn(why, self.br.FIT_WHY)
            self.assertIs(type(n), int)
            self.assertGreaterEqual(n, 1, 'only the reasons that occur')
        if self.on_build():
            self.assertEqual({'fit': c['fit'], 'no_fit': c['no_fit']}, FIT_COUNTS)
            fits = [e['fit'] for e in rows if 'fit' in e]
            self.assertEqual((sum(1 for f in fits if f['turrets']['guns']), sum(1 for f in fits if f['turrets']['racks']),
                              sum(1 for f in fits if f['turrets']['unlisted']), sum(f['turrets']['unlisted'] for f in fits)),
                             FIT_TURRET_COUNTS)

    def test_the_lookup(self):
        """The `fit` passage of _meta.lookup (the FW2d-b brief, "The two lookups"): where, never who; no text says a
        turret's guns are dropped or that an item without a size is no entry."""
        lk = self.doc['_meta']['lookup']
        for want in ('`fit` is where the class\'s default loadout', 'not what is fitted on a ship now',
                     '`turrets` holds what sits inside a turret', '`unlisted`', 'GroundVehicleMissileLauncher',
                     'Who fires a turret\'s weapons is not in the readable records', 'a gun, rack or shield with no size',
                     '`_meta.counts` has the rows with a `fit`'):
            self.assertIn(want, lk)
        # Each of FIT_WHY's six reasons, in the lookup's own words (review T418, plan point P-1).
        reasons = {'no loadout': 'has no default loadout', 'xml loadout': 'an XML loadout',
                   'unresolved item': 'an item with no record', 'no size': 'a gun, rack or shield with no size',
                   'own loadout': 'an item listed with nothing under it whose own default loadout holds a gun, rack or '
                                  'shield',
                   'too deep': 'a loadout that nests deeper than the walk reads'}
        self.assertEqual(set(reasons), set(self.br.FIT_WHY))
        for why, words in reasons.items():
            self.assertIn(words, lk, why)
        for gone in ('in no turret', 'no entry', 'dropped'):
            self.assertNotIn(gone, lk)

    def test_fit_counts_stops_on_a_row_with_neither_a_fit_nor_a_reason(self):
        """fit_counts (review T418, M16): a row with no `fit` counts under the FIT_WHY key its walk stopped at; a row
        with neither a `fit` nor a recorded reason (or a reason that is not a FIT_WHY key) stops the run, naming the
        row, so fit plus no_fit always covers the table. A value that is not an object is no row."""
        fit = _fit()
        ships = {'Has_Fit': {'fit': fit}, 'No_Fit': {'name': 'x'}, 'Not_A_Row': 'x'}
        self.assertEqual(self.br.fit_counts(ships, {'No_Fit': 'no loadout'}), {'fit': 1, 'no_fit': {'no loadout': 1}})
        for no_fit in ({}, {'No_Fit': None}, {'No_Fit': 'not a reason'}, {'Has_Fit': 'no loadout'}):
            with self.subTest(no_fit=no_fit):
                with self.assertRaises(SystemExit) as cm:
                    self.br.fit_counts(ships, no_fit)
                self.assertIn('No_Fit', str(cm.exception))
                self.assertIn('no fit and no reason', str(cm.exception))

    # ---------------------------------------------------------------- the walk on invented loadouts
    @staticmethod
    def entry(port, cls=None, kids=None, kind=None):
        e = {'_type': 'SItemPortLoadoutEntryParams', 'itemPortName': port, 'entityClassName': cls or '',
             'entityClassReference': None}
        if kids is not None or kind:
            e['loadout'] = {'_type': kind or 'SItemPortLoadoutManualParams', 'entries': kids or []}
        return e

    # class -> (Type, SubType, Size, is a turret, the kinds its own default loadout holds); missing: no record
    NONE, GUNS = frozenset(), frozenset({'guns'})
    ITEMS = {'Gimbal_S3': ('Turret', 'GunTurret', 3, False, NONE), 'Gun_S3': ('WeaponGun', 'Gun', 3, False, NONE),
             'Gun_S2': ('WeaponGun', 'Gun', 2, False, NONE), 'Rack_S2': ('MissileLauncher', 'MissileRack', 2, False, NONE),
             'Missile_S1': ('Missile', 'Missile', 1, False, NONE), 'Shield_S1': ('Shield', 'UNDEFINED', 1, False, NONE),
             'Shield_S0': ('Shield', 'UNDEFINED', 0, False, NONE),
             'Remote_Turret': ('Turret', 'TopTurret', 3, True, NONE), 'Manned_Turret': ('TurretBase', 'MannedTurret', 5, True, NONE),
             'Rocket_Pod': ('WeaponGun', 'Rocket', 3, False, NONE), 'Bomb_Rack': ('BombLauncher', 'BombRack', 3, False, NONE),
             'Gimbal_With_Own_Gun': ('Turret', 'GunTurret', 3, False, GUNS),
             'Snub_Fighter': ('NOITEM_Vehicle', 'Vehicle_Spaceship', 2, False, GUNS), 'Seat': ('Seat', 'UNDEFINED', 1, False, NONE)}

    def item_of(self, e):
        name = e.get('entityClassName')
        if not name:
            return None
        return self.ITEMS.get(name, False)

    def walk(self, entries):
        return self.br.fit_of(entries, self.item_of)

    def test_the_m80s_nesting(self):
        E = self.entry
        got = self.walk([E('hardpoint_weapon_left', 'Gimbal_S3', [E('hardpoint_class_2', 'Gun_S3')]),
                         E('hardpoint_weapon_right', 'Gimbal_S3', [E('hardpoint_class_2', 'Gun_S3')]),
                         E('hardpoint_weapon_nose', 'Gun_S2'),
                         E('hardpoint_missile_rack', 'Rack_S2', [E('missile_01_attach', 'Missile_S1')]),
                         E('hardpoint_shield_generator', 'Shield_S1'), E('hardpoint_paint'), E('hardpoint_seat', 'Seat')])
        self.assertEqual(got, _fit(guns=((3, 2), (2, 1)), racks=((2, 1),), shields=((1, 1),)))

    def test_rockets_bombs_and_a_carried_ship_are_in_no_list(self):
        """Rocket pods (WeaponGun, Rocket) and bomb racks (BombLauncher, BombRack) are in no list and do not stop the
        walk; nothing under a carried vehicle counts (ruling U59 row 5)."""
        E = self.entry
        got = self.walk([E('rockets', 'Rocket_Pod'), E('bombs', 'Bomb_Rack', [E('b', 'Missile_S1')]),
                         E('dock', 'Snub_Fighter', [E('w', 'Gimbal_S3', [E('c', 'Gun_S3')])]),
                         E('shield', 'Shield_S1')])
        self.assertEqual(got, _fit(shields=((1, 1),)))

    def test_a_size_0_item_counts_as_size_0(self):
        """A Size 0 item is listed as size 0, never dropped to leave [] for a list that holds an item: the ground
        vehicles' shield generators SHLD_SECO_S00_PIN_SCItem and SHLD_BASL_S00_Castra_SCItem have AttachDef Size 0
        [game] (the review of FW2d, finding F1)."""
        E = self.entry
        got = self.walk([E('hardpoint_shield_generator', 'Shield_S0'), E('hardpoint_shield_generator_2', 'Shield_S1')])
        self.assertEqual(got, _fit(shields=((1, 1), (0, 1))))
        self.assertEqual(self.walk([E('hardpoint_shield_generator', 'Shield_S0')]), _fit(shields=((0, 1),)))
        if self.on_build():
            self.assertEqual(self.ships['RSI_Ursa_Medivac']['fit']['shields'], [{'size': 0, 'n': 1}])

    def test_a_loadout_that_does_not_nest_as_the_rule_expects_gives_no_fit(self):
        E = self.entry
        cases = {'unresolved item': [E('w', 'Gimbal_S3', [E('c', 'No_Such_Gun')])],
                 'xml loadout': [E('w', 'Gimbal_S3', [E('c', 'Gun_S3')], kind='SItemPortLoadoutXMLParams')],
                 'own loadout': [E('w', 'Gimbal_With_Own_Gun')],
                 'too deep': [E('w', 'Gimbal_S3', [{'_type': 'SItemPortLoadoutEntryParams'}])]}
        cases['unresolved item, an empty port with something under it'] = [E('w', None, [E('c', 'Gun_S3')])]
        for why, entries in cases.items():
            with self.subTest(why=why):
                with self.assertRaises(self.br.NoFit) as cm:
                    self.walk(entries)
                self.assertEqual(str(cm.exception), why.split(',')[0])
                self.assertIn(str(cm.exception), self.br.FIT_WHY)

    def test_the_reader_gives_none_and_counts_why(self):
        """FitReader.fit, the one build_ships calls: None (so no `fit` key) for no component, an XML loadout or a
        loadout that does not walk; each counted by its reason, the last kept in `reason`."""
        dc = _FakeLoadoutDC({'Gimbal_S3': ('Turret', 'GunTurret', 3)})
        fr = self.br.FitReader(dc, _fake_by_short(dc))
        self.assertIsNone(fr.fit(None))
        self.assertEqual(fr.reason, 'no loadout')
        self.assertIsNone(fr.fit({'_type': 'SEntityComponentDefaultLoadoutParams',
                                  'loadout': {'_type': 'SItemPortLoadoutXMLParams', 'loadoutPath': 'x.xml'}}))
        self.assertIsNone(fr.fit({'loadout': {'_type': 'SItemPortLoadoutManualParams',
                                              'entries': [self.entry('w', 'Gimbal_S3', [self.entry('c', 'Missing')])]}}))
        self.assertEqual(fr.reason, 'unresolved item')
        self.assertEqual(dict(fr.why), {'no loadout': 1, 'xml loadout': 1, 'unresolved item': 1})
        self.assertEqual(fr.fit({'loadout': {'_type': 'SItemPortLoadoutManualParams', 'entries': [self.entry('w', 'Gimbal_S3')]}}),
                         _fit())
        self.assertIsNone(fr.reason)

    # ------------------------------------------------- the walk through FitReader (stage FW2d-b, rulings U56 to U61)
    # Every case about an item's own loadout goes through FitReader with _FakeLoadoutDC(loadouts=...), so the
    # reader's kinds are under test and not only fit_of fed hand-made flags (the FW2d-b brief, line 6).
    READER_ITEMS = {
        'Gimbal': ('Turret', 'GunTurret', 3), 'Gun': ('WeaponGun', 'Gun', 3), 'Gun_S1': ('WeaponGun', 'Gun', 1),
        'Rack': ('MissileLauncher', 'MissileRack', 2),
        'Ground_Rack': ('GroundVehicleMissileLauncher', 'GroundVehicleMissileRack', 7),
        'Missile': ('Missile', 'Missile', 2), 'Shield': ('Shield', 'UNDEFINED', 1), 'Seat': ('Seat', 'UNDEFINED', 1),
        'Rocket_Pod': ('WeaponGun', 'Rocket', 3), 'Bomb_Rack': ('BombLauncher', 'BombRack', 3),
        'Remote': ('Turret', 'TopTurret', 3, 'SInteractionLinkParams'),
        'Manned': ('TurretBase', 'MannedTurret', 5, 'SCItemSeatParams'),
        'Door_Gun': ('WeaponMount', 'WeaponControl', 1, 'SInteractionLinkParams'),
    }

    def reader(self, items=None, own=None):
        dc = _FakeLoadoutDC(dict(self.READER_ITEMS, **(items or {})), own or {})
        return self.br.FitReader(dc, _fake_by_short(dc))

    @staticmethod
    def lo(*entries):
        return {'loadout': {'_type': 'SItemPortLoadoutManualParams', 'entries': list(entries)}}

    def test_a_turrets_guns_and_racks_are_in_turrets_only(self):
        """Ruling U56: a gun under a remote turret and a rack under a manned turret are in turrets.guns and
        turrets.racks and in neither guns nor racks; a shield counts in `shields` wherever it sits."""
        E = self.entry
        fr = self.reader()
        got = fr.fit(self.lo(E('remote', 'Remote', [E('turret_left', 'Gimbal', [E('hardpoint_class_2', 'Gun')])]),
                             E('manned', 'Manned', [E('w', 'Gimbal', [E('c', 'Gun_S1')]),
                                                    E('r', 'Rack', [E('m', 'Missile')]), E('s', 'Shield')]),
                             E('nose', 'Gimbal', [E('c', 'Gun_S1')])))
        self.assertEqual(got, _fit(guns=((1, 1),), shields=((1, 1),), t_guns=((3, 1), (1, 1)), t_racks=((2, 1),)))
        with self.subTest("the Storm's shape: one remote turret holding one gun"):
            self.assertEqual(fr.fit(self.lo(E('turret', 'Remote', [E('gun', 'Gun')]))), _fit(t_guns=((3, 1),)))
        with self.subTest('a door gun is a turret by the same test'):
            self.assertEqual(fr.fit(self.lo(E('door', 'Door_Gun', [E('gun', 'Gun_S1')]))), _fit(t_guns=((1, 1),)))

    def test_a_ground_rack_is_a_rack(self):
        """Ruling U57: GroundVehicleMissileLauncher / GroundVehicleMissileRack outside a turret is in `racks`,
        inside one in turrets.racks, by its own size."""
        E = self.entry
        fr = self.reader()
        self.assertEqual(fr.fit(self.lo(E('rack', 'Ground_Rack', [E('m', 'Missile')]))), _fit(racks=((7, 1),)))
        self.assertEqual(fr.fit(self.lo(E('turret', 'Manned', [E('rack', 'Ground_Rack')]))), _fit(t_racks=((7, 1),)))

    def test_an_item_listed_empty_by_what_its_own_loadout_holds(self):
        """Ruling U60's table, each case read by FitReader from the item's own default loadout."""
        E = self.entry
        own = {'PDC_Own_Gun': [E('gun', 'Gun_S1')], 'Turret_Own_Rack': [E('rack', 'Rack')],
               'Turret_Own_Shield': [E('shield', 'Shield')],
               'Turret_Own_Gun_And_Shield': [E('gun', 'Gun_S1'), E('shield', 'Shield')],
               'Mount_Own_Gun': [E('gun', 'Gun')], 'Gimbal_Own_Gun': [E('gun', 'Gun')],
               'Turret_Own_Seat': [E('seat', 'Seat')]}
        items = {'PDC_Own_Gun': ('Turret', 'PDCTurret', 2, 'SInteractionLinkParams'),
                 'Turret_Own_Rack': ('Turret', 'MissileTurret', 3, 'SInteractionLinkParams'),
                 'Turret_Own_Shield': ('Turret', 'TopTurret', 3, 'SInteractionLinkParams'),
                 'Turret_Own_Gun_And_Shield': ('Turret', 'TopTurret', 3, 'SInteractionLinkParams'),
                 'Turret_Own_Seat': ('Turret', 'TopTurret', 3, 'SInteractionLinkParams'),
                 'Mount_Own_Gun': ('Turret', 'GunTurret', 3), 'Gimbal_Own_Gun': ('Turret', 'GunTurret', 3)}
        fr = self.reader(items, own)
        with self.subTest('a turret whose own loadout holds only a gun: a fit, unlisted 1'):
            self.assertEqual(fr.fit(self.lo(E('pdc', 'PDC_Own_Gun'), E('s', 'Shield'))), _fit(shields=((1, 1),), unlisted=1))
            self.assertEqual(fr.item({'entityClassName': 'PDC_Own_Gun'})[4], frozenset({'guns'}))
        with self.subTest('two of them: 2'):
            self.assertEqual(fr.fit(self.lo(E('pdc_1', 'PDC_Own_Gun'), E('pdc_2', 'PDC_Own_Gun'))), _fit(unlisted=2))
        with self.subTest('the same turret listed WITH its gun under it: a turret gun, unlisted 0 (review T418, M07)'):
            fr.why.clear()
            self.assertEqual(fr.fit(self.lo(E('pdc', 'PDC_Own_Gun', [E('gun', 'Gun_S1')]))), _fit(t_guns=((1, 1),)))
            self.assertEqual(dict(fr.why), {})
        for name, kinds in (('Turret_Own_Rack', {'racks'}), ('Turret_Own_Shield', {'shields'}),
                            ('Turret_Own_Gun_And_Shield', {'guns', 'shields'})):
            with self.subTest('a turret whose own loadout holds %s: own loadout' % sorted(kinds)):
                fr.why.clear()
                self.assertIsNone(fr.fit(self.lo(E('turret', name))))
                self.assertEqual(dict(fr.why), {'own loadout': 1})
                self.assertEqual(fr.item({'entityClassName': name})[4], frozenset(kinds))
        with self.subTest('the same guns-only item outside a turret: own loadout'):
            fr.why.clear()
            self.assertIsNone(fr.fit(self.lo(E('weapon', 'Gimbal_Own_Gun'))))
            self.assertEqual(dict(fr.why), {'own loadout': 1})
        with self.subTest('a mount listed empty inside a turret listed with children, its own loadout a gun: unlisted 1'):
            self.assertEqual(fr.fit(self.lo(E('turret', 'Remote', [E('left', 'Mount_Own_Gun'),
                                                                    E('right', 'Gimbal', [E('c', 'Gun')])]))),
                             _fit(t_guns=((3, 1),), unlisted=1))
        with self.subTest('own loadout holding nothing counted: goes on'):
            self.assertEqual(fr.fit(self.lo(E('turret', 'Turret_Own_Seat'))), _fit())
            self.assertEqual(fr.item({'entityClassName': 'Turret_Own_Seat'})[4], frozenset())

    def test_racks_deep_in_a_turrets_own_loadout_stop_the_walk(self):
        """A rack two levels down in a turret's own loadout, and a ground rack in one: each 'own loadout'; and an
        item inside an own loadout whose own loadout holds a rack counts as a rack (ruling U60, `_holds`)."""
        E = self.entry
        own = {'Turret_Rack_Deep': [E('arm', 'Gimbal', [E('rack', 'Rack')])],
               'Turret_Ground_Rack': [E('rack', 'Ground_Rack')],
               'Inner_Own_Rack': [E('rack', 'Rack')],
               'Turret_Inner_Item': [E('arm', 'Inner_Own_Rack', [E('c', 'Gun')])]}
        items = {n: ('Turret', 'TopTurret', 3, 'SInteractionLinkParams') for n in own}
        items['Inner_Own_Rack'] = ('Turret', 'GunTurret', 3)
        fr = self.reader(items, own)
        for name in ('Turret_Rack_Deep', 'Turret_Ground_Rack', 'Turret_Inner_Item'):
            with self.subTest(item=name):
                fr.why.clear()
                self.assertIsNone(fr.fit(self.lo(E('turret', name))))
                self.assertEqual(dict(fr.why), {'own loadout': 1})
                self.assertEqual(fr.item({'entityClassName': name})[4], frozenset({'racks'}) if name != 'Turret_Inner_Item'
                                 else frozenset({'racks', 'guns'}))

    def test_the_first_stop_names_the_reason(self):
        """The loadout's order, depth first: an empty turret whose own loadout holds a rack listed before an item with
        no record gives 'own loadout'; listed after it, 'unresolved item'."""
        E = self.entry
        fr = self.reader({'Turret_Own_Rack': ('Turret', 'MissileTurret', 3, 'SInteractionLinkParams')},
                         {'Turret_Own_Rack': [E('rack', 'Rack')]})
        for entries, why in (((E('turret', 'Turret_Own_Rack'), E('w', 'No_Such_Item')), 'own loadout'),
                             ((E('w', 'No_Such_Item'), E('turret', 'Turret_Own_Rack')), 'unresolved item')):
            with self.subTest(why=why):
                self.assertIsNone(fr.fit(self.lo(*entries)))
                self.assertEqual(fr.reason, why)

    def test_a_counted_item_with_no_size_stops_the_walk(self):
        """Ruling U61: a gun, a rack or a shield whose Size is not a whole number from 0 up (None, -1, True, 2.5),
        outside a turret and (the gun) inside one: 'no size', counted by FitReader; never a list that reads none."""
        E = self.entry
        for bad in (None, -1, True, 2.5):
            items = {'Gun_Bad': ('WeaponGun', 'Gun', bad), 'Rack_Bad': ('MissileLauncher', 'MissileRack', bad),
                     'Ground_Rack_Bad': ('GroundVehicleMissileLauncher', 'GroundVehicleMissileRack', bad),
                     'Shield_Bad': ('Shield', 'UNDEFINED', bad)}
            fr = self.reader(items)
            cases = {'gun': [E('w', 'Gimbal', [E('c', 'Gun_Bad')])], 'rack': [E('r', 'Rack_Bad')],
                     'ground rack': [E('r', 'Ground_Rack_Bad')], 'shield': [E('s', 'Shield_Bad')],
                     'gun in a turret': [E('t', 'Remote', [E('w', 'Gimbal', [E('c', 'Gun_Bad')])])],
                     'shield in a turret': [E('t', 'Manned', [E('s', 'Shield_Bad')])]}
            for what, entries in cases.items():
                with self.subTest(size=repr(bad), item=what):
                    fr.why.clear()
                    self.assertIsNone(fr.fit(self.lo(*entries)))
                    self.assertEqual(dict(fr.why), {'no size': 1})
        self.assertIn('no size', self.br.FIT_WHY)
        self.assertEqual(self.br.FIT_WHY['no size'], 'a gun, rack or shield whose record gives no whole Size from 0 up')
        with self.subTest('an item that is not counted needs no size'):
            fr = self.reader({'Gimbal_No_Size': ('Turret', 'GunTurret', None), 'Seat_No_Size': ('Seat', 'UNDEFINED', None)})
            self.assertEqual(fr.fit(self.lo(E('w', 'Gimbal_No_Size', [E('c', 'Gun')]), E('seat', 'Seat_No_Size'))),
                             _fit(guns=((3, 1),)))

    def test_rockets_and_bombs_through_the_reader(self):
        """A rocket pod and a bomb rack are in no list and do not stop the walk, outside a turret or in one."""
        E = self.entry
        fr = self.reader()
        self.assertEqual(fr.fit(self.lo(E('rockets', 'Rocket_Pod'), E('bombs', 'Bomb_Rack', [E('b', 'Missile')]),
                                        E('t', 'Remote', [E('rockets', 'Rocket_Pod')]))), _fit())

    def test_the_reader_sees_an_items_own_loadout(self):
        """FitReader.item's `own`: the kinds an item's own default loadout holds. An item the ship's loadout lists
        with nothing under it, outside every turret, whose record's own default loadout holds a counted item (a
        gun, a rack, a shield, at any depth, or an item that itself has such an own loadout), stops the walk with
        'own loadout'; one whose own loadout holds nothing counted does not (the review of FW2d, finding F2)."""
        E = self.entry
        items = {'Gimbal': ('Turret', 'GunTurret', 3), 'Gun': ('WeaponGun', 'Gun', 3),
                 'Rack': ('MissileLauncher', 'MissileRack', 2), 'Shield': ('Shield', 'UNDEFINED', 1),
                 'Seat': ('Seat', 'UNDEFINED', 1), 'Snub': ('NOITEM_Vehicle', 'Vehicle_Spaceship', 2)}
        own = {'Own_Gun': [E('hardpoint_class_2', 'Gun')],
               'Own_Rack': [E('hardpoint_rack', 'Rack')],
               'Own_Shield_Only': [E('hardpoint_shield_generator', 'Shield')],
               'Own_Gun_Deeper': [E('hardpoint_weapon', 'Gimbal', [E('hardpoint_class_2', 'Gun')])],
               'Own_Item_With_Own_Gun': [E('hardpoint_weapon', 'Own_Gun')],
               'Own_Seat_Only': [E('hardpoint_seat', 'Seat')],
               'Own_Snub_With_Gun': [E('dock', 'Snub', [E('hardpoint_weapon', 'Gimbal', [E('c', 'Gun')])])]}
        items.update({n: ('Turret', 'GunTurret', 3) for n in own})
        dc = _FakeLoadoutDC(items, own)
        fr = self.br.FitReader(dc, _fake_by_short(dc))

        def fit(*entries):
            return fr.fit({'loadout': {'_type': 'SItemPortLoadoutManualParams', 'entries': list(entries)}})

        for name, kinds in (('Own_Gun', {'guns'}), ('Own_Rack', {'racks'}), ('Own_Shield_Only', {'shields'}),
                            ('Own_Gun_Deeper', {'guns'}), ('Own_Item_With_Own_Gun', {'guns'})):
            with self.subTest(item=name):
                fr.why.clear()
                self.assertIsNone(fit(E('hardpoint_weapon', name)))
                self.assertEqual(dict(fr.why), {'own loadout': 1})
                self.assertEqual(fr.item({'entityClassName': name})[4], frozenset(kinds))
        for name in ('Own_Seat_Only', 'Own_Snub_With_Gun', 'Gimbal'):
            with self.subTest(item=name):
                fr.why.clear()
                self.assertEqual(fit(E('hardpoint_weapon', name), E('hardpoint_shield_generator', 'Shield')),
                                 _fit(shields=((1, 1),)))
                self.assertEqual(dict(fr.why), {})
                self.assertEqual(fr.item({'entityClassName': name})[4], frozenset())
        with self.subTest("listed with its gun under it: the ship's own loadout says what is there"):
            self.assertEqual(fit(E('hardpoint_weapon', 'Own_Gun', [E('hardpoint_class_2', 'Gun')])), _fit(guns=((3, 1),)))

    def test_the_turret_signs(self):
        """A turret is told by a seat or an interaction link on its record, not by its SubType."""
        dc = _FakeLoadoutDC({'Gimbal': ('Turret', 'GunTurret', 3), 'Remote': ('Turret', 'GunTurret', 3, 'SInteractionLinkParams'),
                             'Manned': ('TurretBase', 'MannedTurret', 5, 'SCItemSeatParams'),
                             'Door_Gun': ('WeaponMount', 'WeaponControl', 3, 'SInteractionLinkParams'),
                             'Seat': ('Seat', 'UNDEFINED', 1, 'SCItemSeatParams'), 'Gun': ('WeaponGun', 'Gun', 3)})
        fr = self.br.FitReader(dc, _fake_by_short(dc))
        turret = {n: fr.item({'entityClassName': n})[3] for n in ('Gimbal', 'Remote', 'Manned', 'Door_Gun', 'Seat', 'Gun')}
        self.assertEqual(turret, {'Gimbal': False, 'Remote': True, 'Manned': True, 'Door_Gun': True, 'Seat': False,
                                  'Gun': False})


class _FakeLoadoutDC:
    """Just enough of DataCore for FitReader: item records by short name, each (Type, SubType, Size, extra
    component types...); `loadouts` gives an item a default loadout of its own (its entries), the others have none."""

    def __init__(self, items, loadouts=None):
        self.items, self.loadouts = items, loadouts or {}
        self.by_name = {}
        self.records = [{'name': 'EntityClassDefinition.%s' % n, 'struct': 'EntityClassDefinition'} for n in items]

    def record(self, rec, depth=8):
        name = rec['name'].split('.', 1)[1]
        typ, sub, size, *extra = self.items[name]
        comps = [{'_type': 'SAttachableComponentParams', 'AttachDef': {'Type': typ, 'SubType': sub, 'Size': size}}]
        if name in self.loadouts:
            comps.append({'_type': 'SEntityComponentDefaultLoadoutParams',
                          'loadout': {'_type': 'SItemPortLoadoutManualParams', 'entries': self.loadouts[name]}})
        return {'Components': comps + [{'_type': t} for t in extra]}


def _fake_by_short(dc):
    return {r['name'].split('.', 1)[1].lower(): r for r in dc.records}


# ====================================================================== the law table (stage FW2d)
LAW_COUNTS = {'infractions': 40, 'records': 43, 'same_name': 2, 'jurisdictions': 13}     # on BUILD
# The overrides the jurisdictions set, counted by field, on BUILD: Klescher's two escalatedPaymentFineMultiplier
# overrides, 1280 and 64 [game] (ruling U59 row 4; read again at depth 3, 4 and 50 by task T411's probe).
LAW_OVERRIDES = {'escalatedPaymentFineMultiplier': 2}
# Three crimes and a shared name, read from the records apart from the builder (FW2d's law2.py, a dump of each
# InfractionDefinition's name text and defaultParameters, 2026-12-06), with each record's file. `lifetime` is the
# record's own figure: its unit is named neither by the records nor by the game's text (ruling U58).
LAW_PINNED = {
    # libs/foundry/records/lawsystem/infractiondefinitions/misdemeanours/vehicletheft.xml
    'Operating a Stolen Vehicle': {'name': 'Operating a Stolen Vehicle', 'felony': False, 'fine_x': 512, 'lifetime': 168,
                                   'record': 'VehicleTheft', 'src': 'game'},
    # libs/foundry/records/lawsystem/infractiondefinitions/felonies/murder.xml (escalatedPaymentFineMultiplier -1)
    'Homicide': {'name': 'Homicide', 'felony': True, 'fine_x': None, 'lifetime': 168, 'record': 'Murder', 'src': 'game'},
    # libs/foundry/records/lawsystem/infractiondefinitions/misdemeanours/batteryfirstdegree.xml (isFelony -1)
    'Battery (First Degree)': {'name': 'Battery (First Degree)', 'felony': None, 'fine_x': 320, 'lifetime': 168,
                               'record': 'BatteryFirstDegree', 'src': 'game'},
    # .../misdemeanours/felonytrespassing.xml (fine 320) and .../misdemeanours/felonytrespassingdirect.xml (160)
    'Trespassing (First Degree)': {'name': 'Trespassing (First Degree)', 'felony': False, 'fine_x': None, 'lifetime': 168,
                                   'record': None, 'src': 'game', 'same_name': [
                                       {'record': 'FelonyTrespassing', 'felony': False, 'fine_x': 320, 'lifetime': 168},
                                       {'record': 'FelonyTrespassingDirect', 'felony': False, 'fine_x': 160, 'lifetime': 168}]},
}
ENGLISH_RE = re.compile(r"^[A-Za-z][A-Za-z '&(),.\-]*[A-Za-z)]$")


class Law(unittest.TestCase):
    """reference/law.json."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('law.json')
        cls.inf, cls.jur = cls.doc['infractions'], cls.doc['jurisdictions']

    def on_build(self):
        return (self.doc['_meta']['build'], self.doc['_meta']['change']) == BUILD

    def test_up_r13_counts(self):
        records = [e['record'] for e in self.inf.values() if e['record']] + \
                  [r['record'] for e in self.inf.values() for r in e.get('same_name') or []]
        self.assertEqual(len(records), len(set(records)), 'each record once')
        got = {'infractions': len(self.inf), 'records': len(records),
               'same_name': sum(1 for e in self.inf.values() if 'same_name' in e), 'jurisdictions': len(self.jur)}
        self.assertEqual(got['records'], self.doc['_meta']['counts']['records'], 'every record is in an entry')
        if self.on_build():
            self.assertEqual(got, LAW_COUNTS)
            self.assertEqual(self.doc['_meta']['counts']['overrides'], LAW_OVERRIDES)

    def test_no_override_of_the_felony_flag_and_no_infraction_set(self):
        """On every build (ruling U59 row 4): an override of isFelony would make `felony` wrong inside that
        jurisdiction unseen, and an entry in a jurisdiction's infractionSets would be crimes `enforces` does not
        list. Both are counted by the builder; neither may appear."""
        c = self.doc['_meta']['counts']
        self.assertIsInstance(c['overrides'], dict)
        for k, n in c['overrides'].items():
            self.assertIs(type(n), int, k)
            self.assertGreaterEqual(n, 1, k)
        self.assertNotIn('isFelony', c['overrides'])
        self.assertEqual(c['infraction_sets'], 0)

    def test_names_are_the_games_english_text(self):
        for k, e in self.inf.items():
            with self.subTest(crime=k):
                self.assertEqual(k, e['name'])
                self.assertFalse(k.startswith('@'))
                self.assertRegex(k, ENGLISH_RE)
                self.assertEqual(e['src'], 'game')
                self.assertIn(e['felony'], (True, False, None))
                for f in ('fine_x', 'lifetime'):
                    self.assertTrue(e[f] is None or (type(e[f]) in (int, float) and e[f] >= 0), f)
                if e['record'] is None:
                    self.assertGreaterEqual(len(e['same_name']), 2)
                else:
                    self.assertNotIn('same_name', e)
        for k, e in self.jur.items():
            with self.subTest(jurisdiction=k):
                self.assertEqual(k, e['name'])
                self.assertRegex(k, ENGLISH_RE)
                self.assertEqual(e['src'], 'game')

    def test_the_lifetime_names_no_unit(self):
        """Ruling U58: the key is the record's own word, `lifetime`, on every entry and every same_name row; no key
        `hours` anywhere in the table; the lookup says the unit is not named, and nothing calls the figure hours."""
        def keys(v):
            if isinstance(v, dict):
                for k, x in v.items():
                    yield k
                    yield from keys(x)
            elif isinstance(v, list):
                for x in v:
                    yield from keys(x)
        self.assertNotIn('hours', set(keys(self.doc)))
        for k, e in self.inf.items():
            with self.subTest(crime=k):
                self.assertIn('lifetime', e)
                for r in e.get('same_name') or []:
                    self.assertEqual(set(r), {'record', 'felony', 'fine_x', 'lifetime'})
        lk = self.doc['_meta']['lookup']
        self.assertIn("in a unit neither the records nor the game's text name", lk)
        self.assertNotIn('read as hours', lk)
        self.assertIn('{record, felony, fine_x, lifetime}', lk)
        self.assertIn('by that name the multiplier of an escalated fine', lk)
        self.assertIn('only counted by field in `_meta.counts.overrides`', lk)

    def test_every_enforced_crime_is_in_the_table(self):
        for k, e in self.jur.items():
            with self.subTest(jurisdiction=k):
                self.assertEqual(e['enforces'], sorted(e['enforces'], key=str.casefold))
                self.assertEqual(len(e['enforces']), len(set(e['enforces'])))
                for c in e['enforces']:
                    self.assertIn(c, self.inf)
                self.assertTrue(e['parent'] is None or e['parent'] in self.jur)
                self.assertIs(type(e['respects_parent']), bool)

    def test_pinned_crimes(self):
        if not self.on_build():
            self.skipTest('pinned on build %s' % BUILD[0])
        for k, want in LAW_PINNED.items():
            with self.subTest(crime=k):
                self.assertEqual(self.inf[k], want)

    def test_the_dashboard_reads_it(self):
        """RefData.infraction (stage FW3) finds a crime by the name a notice prints, a shared name too, and gives
        `lifetime`, never `hours` (ruling U58)."""
        sys.path.insert(0, str(REF.parent))
        from scdash.refdata import RefData
        ref = RefData(folder=REF, prices=Path(tempfile.gettempdir()) / 'scdash-no-such-prices.json')
        got = ref.infraction('Homicide')
        self.assertEqual(got, {'name': 'Homicide', 'felony': True, 'fine_x': None, 'lifetime': 168})
        self.assertNotIn('hours', got)
        self.assertEqual(ref.infraction('Trespassing (First Degree)')['fine_x'], None)


class LawGenerator(unittest.TestCase):
    """build_law on invented records: a shared name, an unset flag, a jurisdiction and its parent."""

    @staticmethod
    def game(recs, labels):
        return types.SimpleNamespace(
            dc=types.SimpleNamespace(records=[{'name': n, 'struct': n.split('.')[0]} for n in recs],
                                     record=lambda r, depth=8: recs[r['name']]),
            label=lambda key: labels.get(key[1:], '') if key and key.startswith('@') else key)

    def test_build_law(self):
        """`Top` lists its crimes in an order that is not the sorted one, with a repeat (C, B1, A, B2 and the
        nameless one): `enforces` is exactly ['Assault', 'Homicide', 'Trespassing'] in every process, since
        build_law gathers the names in a list, not a set (ruling U62); with the sort taken out it would be
        ['Homicide', 'Trespassing', 'Assault'] every time."""
        br = import_generator()
        P = {'isFelony': 0, 'escalatedPaymentFineMultiplier': 2.0, 'lifetime': 168.0}
        recs = {'InfractionDefinition.A': {'name': '@crime_a', 'defaultParameters': dict(P, isFelony=-1)},
                'InfractionDefinition.B1': {'name': '@crime_b', 'defaultParameters': P},
                'InfractionDefinition.B2': {'name': '@crime_b', 'defaultParameters': dict(P, escalatedPaymentFineMultiplier=4.0)},
                'InfractionDefinition.C': {'name': '@crime_c', 'defaultParameters': dict(P, isFelony=1, lifetime=-1.0)},
                'InfractionDefinition.Nameless': {'name': '@no_text', 'defaultParameters': P},
                'Jurisdiction.Top': {'name': '@jur_top', 'parentJurisdiction': None, 'respectsParentJurisdictionLaws': False,
                                     'infractions': [{'definition': 'InfractionDefinition.C'},
                                                     {'definition': 'InfractionDefinition.B1'},
                                                     {'definition': 'InfractionDefinition.A'},
                                                     {'definition': 'InfractionDefinition.B2'},
                                                     {'definition': 'InfractionDefinition.Nameless'}]},
                'Jurisdiction.Sub': {'name': '@jur_sub', 'parentJurisdiction': 'Jurisdiction.Top',
                                     'respectsParentJurisdictionLaws': True, 'infractions': []}}
        labels = {'crime_a': 'Assault', 'crime_b': 'Trespassing', 'crime_c': 'Homicide', 'jur_top': 'UEE',
                  'jur_sub': 'Example Corp'}
        inf, jur, counts = br.build_law(self.game(recs, labels))
        self.assertEqual(inf['Assault'], {'name': 'Assault', 'felony': None, 'fine_x': 2, 'lifetime': 168, 'record': 'A',
                                          'src': 'game'})
        self.assertEqual(inf['Homicide']['lifetime'], None)
        self.assertEqual(inf['Trespassing'], {'name': 'Trespassing', 'felony': False, 'fine_x': None, 'lifetime': 168,
                                              'record': None, 'src': 'game', 'same_name': [
                                                  {'record': 'B1', 'felony': False, 'fine_x': 2, 'lifetime': 168},
                                                  {'record': 'B2', 'felony': False, 'fine_x': 4, 'lifetime': 168}]})
        self.assertEqual(jur['UEE']['enforces'], ['Assault', 'Homicide', 'Trespassing'])
        self.assertEqual(jur['Example Corp'], {'name': 'Example Corp', 'enforces': [], 'parent': 'UEE',
                                               'respects_parent': True, 'record': 'Sub', 'src': 'game'})
        self.assertEqual((counts['records'], counts['no_name'], counts['same_name'], counts['felony_unset'],
                          counts['enforced_unnamed'], counts['overrides'], counts['infraction_sets']),
                         (5, 1, 1, 1, 1, {}, 0))
        for v, want in ((-1.0, None), (512.0, 512), (0.5, 0.5), (float('nan'), None), (True, None), (None, None)):
            self.assertEqual(br.law_figure(v), want, v)

    def test_the_overrides_and_the_sets_are_counted(self):
        """Ruling U59 row 4: an entry that overrides isFelony to 1 and leaves the other fields at -1 (or an empty
        list) gives {'isFelony': 1}; a set fine multiplier counts by its own name; a jurisdiction with two entries in
        infractionSets gives infraction_sets 2. The overrides themselves are not kept."""
        br = import_generator()
        unset = {'_type': 'InfractionParameters', 'isFelony': -1, 'graceWarnings': [], 'escalatedPaymentFineMultiplier': -1.0,
                 'lifetime': -1.0, 'felonyMerits': -1}
        P = {'isFelony': 0, 'escalatedPaymentFineMultiplier': 2.0, 'lifetime': 168.0}
        recs = {'InfractionDefinition.A': {'name': '@crime_a', 'defaultParameters': P},
                'Jurisdiction.Felony': {'name': '@jur_f', 'parentJurisdiction': None, 'respectsParentJurisdictionLaws': False,
                                        'infractions': [{'definition': 'InfractionDefinition.A',
                                                         'parameterOverrides': dict(unset, isFelony=1)},
                                                        {'definition': 'InfractionDefinition.A', 'parameterOverrides': unset}],
                                        'infractionSets': []},
                'Jurisdiction.Sets': {'name': '@jur_s', 'parentJurisdiction': None, 'respectsParentJurisdictionLaws': False,
                                      'infractions': [], 'infractionSets': [{'_type': 'x'}, {'_type': 'y'}]}}
        labels = {'crime_a': 'Assault', 'jur_f': 'Example Prison', 'jur_s': 'Example Corp'}
        inf, jur, counts = br.build_law(self.game(recs, labels))
        self.assertEqual(counts['overrides'], {'isFelony': 1})
        self.assertEqual(counts['infraction_sets'], 2)
        self.assertEqual(jur['Example Prison']['enforces'], ['Assault'])
        self.assertNotIn('parameterOverrides', json.dumps(jur))
        recs['Jurisdiction.Felony']['infractions'][1]['parameterOverrides'] = dict(
            unset, escalatedPaymentFineMultiplier=64.0, graceWarnings=[{'_type': 'GraceWarning'}])
        _inf, _jur, counts = br.build_law(self.game(recs, labels))
        self.assertEqual(counts['overrides'], {'escalatedPaymentFineMultiplier': 1, 'graceWarnings': 1, 'isFelony': 1})
        self.assertEqual(br.law_overrides({'_type': 'InfractionParameters', 'isFelony': True, 'lifetime': -1}), [],
                         'a bool is no number set')

    def test_an_override_of_the_felony_flag_to_0_is_counted(self):
        """Review T418, F1 (mutants M17 and M26): a jurisdiction that overrides isFelony to 0 (a felony counted as a
        misdemeanor there), the other fields left at -1, gives {'isFelony': 1}: 0 is a number set, only -1 is unset.
        The likeliest case the every-build check of the overrides exists for."""
        br = import_generator()
        unset = {'_type': 'InfractionParameters', 'isFelony': -1, 'graceWarnings': [], 'escalatedPaymentFineMultiplier': -1.0,
                 'lifetime': -1.0, 'felonyMerits': -1}
        recs = {'InfractionDefinition.A': {'name': '@crime_a',
                                           'defaultParameters': {'isFelony': 1, 'escalatedPaymentFineMultiplier': -1.0,
                                                                 'lifetime': 168.0}},
                'Jurisdiction.Mild': {'name': '@jur_m', 'parentJurisdiction': None, 'respectsParentJurisdictionLaws': False,
                                      'infractions': [{'definition': 'InfractionDefinition.A',
                                                       'parameterOverrides': dict(unset, isFelony=0)}],
                                      'infractionSets': []}}
        inf, jur, counts = br.build_law(self.game(recs, {'crime_a': 'Homicide', 'jur_m': 'Example Corp'}))
        self.assertEqual(counts['overrides'], {'isFelony': 1})
        self.assertEqual(inf['Homicide']['felony'], True, 'the crime keeps its own flag: overrides are only counted')
        self.assertEqual(jur['Example Corp']['enforces'], ['Homicide'])
        self.assertEqual(br.law_overrides(dict(unset, isFelony=0)), [('isFelony', 0)])
        self.assertEqual(br.law_overrides(dict(unset, lifetime=0.0)), [('lifetime', 0.0)], 'any field set to 0')


# ====================================================================== contract kinds
# ====================================================================== the ship weapons' names (stage EN, T1053)
WEAPON_COUNTS = {'weapons': 425, 'left_out': 21, 'kinds': {
    'gun': 193, 'missile rack': 151, 'mining laser': 23, 'tractor beam': 18, 'bomb rack': 16, 'rocket pod': 9, 'EMP': 7,
    'quantum interdiction': 5, 'salvage head': 2, 'towing beam': 1}}     # on BUILD
WEAPON_PINNED = {     # on BUILD, each read in its own record and in global.ini: the weapons of the player's ships first
    'KLWE_LaserRepeater_S1': ('CF-117 Bulldog Repeater', 1, 'gun'),             # the two guns of the capture of Dec 19
    'KLWE_LaserRepeater_S4': ('CF-447 Rhino Repeater', 4, 'gun'),
    'KLWE_LaserRepeater_S5': ('CF-557 Galdereen Repeater', 5, 'gun'),
    'KLWE_LaserRepeater_S5_Turret': ('CF-557 Galdereen Repeater', 5, 'gun'),
    'KLWE_LaserRepeater_S3': ('CF-337 Panther Repeater', 3, 'gun'),
    'BEHR_LaserRepeater_PDC_S1': ('M2C "Swarm"', 1, 'gun'),
    'AMRS_LaserCannon_S2': ('Omnisky VI Cannon', 2, 'gun'),
    'MRCK_S01_BEHR_Single_S01': ('MSD-111 Missile Rack', 1, 'missile rack'),
    'MRCK_S02_BEHR_Dual_S01': ('MSD-221 Missile Rack', 2, 'missile rack'),
    'MRCK_S04_BEHR_Dual_S03': ('MSD-423 Missile Rack', 4, 'missile rack'),
    'MRCK_S04_Octo_S01_orig_m80_left': ('MSD-481 Missile Rack', 4, 'missile rack'),
    'Mining_Laser_DRAK_Golem_S1': ('Pitman Mining Laser', 1, 'mining laser'),
    'Salvage_Head_Salvation': ('Salvation Salvage Head', 2, 'salvage head'),
    'GRIN_TractorBeam_S1': ('SureGrip S1 Tractor Beam', 1, 'tractor beam'),
    'GRIN_TractorBeam_S3': ('SureGrip S3 Tractor Beam', 3, 'tractor beam'),     # typed SalvageHead, salvages nothing
    'BEHR_BallisticRepeater_S1': ('SW16BR1 \u201cBuzzsaw\u201d Repeater', 1, 'gun'),
    'RPOD_S1_HRST_6x_S1': ('Jericho', 1, 'rocket pod'),
    'BMBRCK_S03_BEHR_Single_S03': ('CST-313 "Castillo"', 3, 'bomb rack'),
    'GMRCK_S07_ANVL_Ballista_Duel': ('Anvil Ballista S07 Missile Rack', 7, 'missile rack'),
    'ARGO_TowingBeam_S3': ('SafeTow S3 Towing Beam', 3, 'towing beam'),
    'RSI_Mantis_EMP_Device': ('TroMag Burst Generator', 2, 'EMP'),
    'QED_WETK_S03_Reynie': ('Reynie QED', 1, 'quantum interdiction'),
}


class ShipWeapons(unittest.TestCase):
    """reference/ship_weapons.json: a ship weapon's class -> the name the game shows, its size and kind."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('ship_weapons.json')
        cls.meta, cls.weapons = cls.doc['_meta'], cls.doc['weapons']

    def on_build(self):
        return (self.meta['build'], self.meta['change']) == BUILD

    def test_every_entry(self):
        br = import_generator()
        kinds = {k for k, _ in br.WEAPON_KINDS.values()}
        for cls, e in self.weapons.items():
            with self.subTest(weapon=cls):
                self.assertEqual(set(e), {'name', 'size', 'kind', 'src'})
                self.assertRegex(cls, r'\A[A-Za-z0-9_]+\Z')
                self.assertNotRegex(cls, r'_[0-9]{6,}\Z', 'no class ends as an entity id does')
                self.assertTrue(br.valid_name(e['name']))
                self.assertEqual(e['name'], ' '.join(e['name'].split()), 'no outer, double or no-break space')
                self.assertNotIn('\ufffd', e['name'])
                self.assertTrue(type(e['size']) is int and 0 <= e['size'] <= 12)
                self.assertIn(e['kind'], kinds)
                self.assertEqual(e['src'], 'game')

    def test_counts_and_left_out(self):
        by_kind = defaultdict(int)
        for e in self.weapons.values():
            by_kind[e['kind']] += 1
        got = {'weapons': len(self.weapons), 'left_out': len(self.meta['left_out']), 'kinds': dict(by_kind)}
        self.assertEqual(self.meta['counts'], got)
        self.assertEqual(set(self.meta['left_out']) & set(self.weapons), set())
        self.assertLessEqual(set(self.meta['left_out'].values()), set(self.meta['left_out_means']))
        if self.on_build():
            self.assertEqual(got, WEAPON_COUNTS)
            self.assertEqual({k for k, v in self.meta['left_out'].items() if v == 'not a weapon'}, {
                'MISC_Reliant_Missile_Cap_Left', 'MISC_Reliant_Missile_Cap_Right', 'MRCK_S04_ESPR_Talon_CAP',
                'MRCK_S04_ESPR_Talon_CAP_R', 'RSI_Constellation_Taurus_Tractor_Beam', 'test_gats_gattlings_s3'})
            self.assertEqual(self.meta['left_out'].get('Mining_Laser_GAMA_Hyun_S1'), 'no name')

    def test_pinned_weapons(self):
        if not self.on_build():
            self.skipTest('pinned on build %s' % BUILD[0])
        for cls, want in WEAPON_PINNED.items():
            with self.subTest(weapon=cls):
                e = self.weapons[cls]
                self.assertEqual((e['name'], e['size'], e['kind']), want)

    def test_it_agrees_with_the_other_tables(self):
        """Two tables made another way: every ship weapon blueprint (tools/guide_catalog.py) names a class of this one,
        with the same name (spaces aside) and size, and so does the laser of mining.json. A table of another build than
        this one is not compared."""
        bp, mining = load('blueprints.json'), load('mining.json')
        if not bp['_meta']['build'] == mining['_meta']['build'] == self.meta['build']:
            self.skipTest('the tables are of different builds')
        rows = [r for r in bp['rows'] if r['kind'] == 'ship weapons']
        self.assertGreater(len(rows), 50)
        for r in rows:
            with self.subTest(blueprint=r['key']):
                e = self.weapons[re.sub(r'\ABP_(CRAFT_)?', '', r['key'])]
                self.assertEqual((e['name'], e['size']), (' '.join(r['name'].split()), r['size']))
        laser = self.weapons[mining['laser']['record']]
        self.assertEqual((laser['name'], laser['kind']), (mining['laser']['name'], 'mining laser'))

    def test_the_dashboard_reads_it(self):
        """RefData.ship_weapon answers every class of the committed table, with an entity id behind it and without."""
        sys.path.insert(0, str(REF.parent))
        from scdash.refdata import RefData
        ref = RefData(folder=REF, prices=Path(tempfile.gettempdir()) / 'scdash-no-such-prices.json')
        for cls, e in self.weapons.items():
            want = {'class': cls, 'name': e['name'], 'size': e['size'], 'kind': e['kind']}
            self.assertEqual(ref.ship_weapon(cls), want)
            self.assertEqual(ref.ship_weapon(cls + '_100000000001'), want)
        self.assertEqual(ref.loaded, ['ship_weapons'], 'one read, and no other table')


class ShipWeaponsGenerator(unittest.TestCase):
    """build_ship_weapons on invented records."""

    ITEM = 'libs/foundry/records/entities/scitem/ships/weapons/x.xml'

    @staticmethod
    def item(typ, sub='UNDEFINED', size=1, key='@gun', *comps):
        return {'Components': [{'_type': 'SAttachableComponentParams', 'AttachDef': {
            'Type': typ, 'SubType': sub, 'Size': size, 'Localization': {'Name': key}}}, None] + list(comps)}

    def build(self, recs, files=None, structs=None):
        br = import_generator()
        labels = {'gun': 'Example  Cannon\u00a0One ', 'rack': 'Example Rack', 'ph': '<= PLACEHOLDER =>', 'beam': 'Example Beam'}
        game = types.SimpleNamespace(
            dc=types.SimpleNamespace(
                records=[{'name': 'EntityClassDefinition.' + n, 'struct': (structs or {}).get(n, 'EntityClassDefinition'),
                          'file': (files or {}).get(n, self.ITEM)} for n in recs],
                record=lambda r, depth=8: recs[r['name'].partition('.')[2]]),
            label=lambda key: labels.get(key[1:], '') if key and key.startswith('@') else key)
        return br.build_ship_weapons(game)

    WPN = {'_type': 'SCItemWeaponComponentParams', 'fireActions': []}
    RACK = {'_type': 'SCItemMissileRackParams'}

    def test_kinds(self):
        salvages = {'_type': 'SCItemWeaponComponentParams', 'fireActions': [None, {'_type': 'SWeaponActionSequenceParams', 'steps': [
            {'action': {'_type': 'SWeaponActionFireSalvageRepairParams'}}]}]}
        pulls = {'_type': 'SCItemWeaponComponentParams', 'fireActions': [{'_type': 'SWeaponActionFireTractorBeamParams'}]}
        out, left = self.build({
            'EX_Gun': self.item('WeaponGun', 'Gun', 5, '@gun', self.WPN),
            'EX_Pod': self.item('WeaponGun', 'Rocket', 2, '@gun', self.WPN),
            'EX_Light': self.item('WeaponGun', 'UNDEFINED', 1, '@gun', self.WPN),
            'EX_Rack': self.item('MissileLauncher', 'MissileRack', 3, '@rack', self.RACK),
            'EX_Ground': self.item('GroundVehicleMissileLauncher', 'GroundVehicleMissileRack', 7, '@rack', self.RACK),
            'EX_Bombs': self.item('BombLauncher', 'BombRack', 10, '@rack', self.RACK),
            'EX_Laser': self.item('WeaponMining', 'Gun', 0, '@beam', self.WPN),
            'EX_Scraper': self.item('SalvageHead', 'UNDEFINED', 2, '@beam', salvages),
            'EX_Puller': self.item('SalvageHead', 'UNDEFINED', 3, '@beam', pulls),
            'EX_Tractor': self.item('TractorBeam', 'UNDEFINED', 1, '@beam', pulls),
            'EX_Tow': self.item('TowingBeam', 'UNDEFINED', 3, '@beam', pulls),
            'EX_Emp': self.item('EMP', 'UNDEFINED', 4, '@gun', {'_type': 'SCItemEMPParams'}),
            'EX_Qed': self.item('QuantumInterdictionGenerator', 'UNDEFINED', 1, '@gun',
                                {'_type': 'SCItemQuantumInterdictionGeneratorParams'}),
            'EX_Arm': self.item('ToolArm', 'UNDEFINED', 1, '@gun'),
            'EX_Shield': self.item('Shield', 'UNDEFINED', 1, '@gun'),
            'EX_Bare': {'Components': []},
        })
        self.assertEqual({k: (v['kind'], v['size']) for k, v in out.items()}, {
            'EX_Gun': ('gun', 5), 'EX_Pod': ('rocket pod', 2), 'EX_Rack': ('missile rack', 3), 'EX_Ground': ('missile rack', 7),
            'EX_Bombs': ('bomb rack', 10), 'EX_Laser': ('mining laser', 0), 'EX_Scraper': ('salvage head', 2),
            'EX_Puller': ('tractor beam', 3), 'EX_Tractor': ('tractor beam', 1), 'EX_Tow': ('towing beam', 3),
            'EX_Emp': ('EMP', 4), 'EX_Qed': ('quantum interdiction', 1)})
        self.assertEqual(left, {})
        self.assertEqual(out['EX_Gun'], {'name': 'Example Cannon One', 'size': 5, 'kind': 'gun', 'src': 'game'})
        self.assertEqual(list(out), sorted(out, key=str.lower))

    def test_what_is_left_out(self):
        gun = self.item('WeaponGun', 'Gun', 1, '@gun', self.WPN)
        out, left = self.build({
            'EX_Gun': gun, 'EX_Placeholder': self.item('WeaponGun', 'Gun', 1, '@ph', self.WPN),
            'EX_NoText': self.item('MissileLauncher', 'MissileRack', 1, '@nowhere', self.RACK),
            'EX_NoKey': self.item('EMP', 'UNDEFINED', 1, None, {'_type': 'SCItemEMPParams'}),
            'EX_Cap': self.item('MissileLauncher', 'MissileRack', 5, '@rack'),
            'EX_Person': gun, 'EX_Other': gun,
        }, files={'EX_Person': 'libs/foundry/records/entities/spaceships/x.xml'}, structs={'EX_Other': 'Faction'})
        self.assertEqual(list(out), ['EX_Gun'])
        self.assertEqual(left, {'EX_Placeholder': 'no name', 'EX_NoText': 'no name', 'EX_NoKey': 'no name', 'EX_Cap': 'not a weapon'})

    def test_a_size_that_is_none_is_null(self):
        out, _ = self.build({'EX_%d' % i: self.item('WeaponGun', 'Gun', v, '@gun', self.WPN)
                             for i, v in enumerate((None, -1, True, 1.5, '3', 0))})
        self.assertEqual([out['EX_%d' % i]['size'] for i in range(6)], [None, None, None, None, None, 0])

    def test_no_weapon_at_all_stops_the_run(self):
        with self.assertRaises(SystemExit):
            self.build({'EX_Shield': self.item('Shield')})


class ShipWeaponLookup(unittest.TestCase):
    """RefData.ship_weapon on an invented table."""

    TABLE = {'_meta': {'build': '0.0.0.1', 'lookup': 'invented', 'counts': {'kinds': {'gun': 2}}}, 'weapons': {
        'EXMP_Cannon_S2': {'name': 'Example II Cannon', 'kind': 'gun', 'src': 'game', 'size': 2},
        'EXMP_Beam_S3_Utility_1': {'name': 'Example Beam', 'kind': 'tractor beam', 'src': 'game', 'size': 3},
        'EXMP_Beam_S3_Utility': {'name': 'Another Beam', 'kind': 'tractor beam', 'src': 'game', 'size': 3},
        'EXMP_Old': {'name': 'Old Gun', 'kind': 'gun', 'src': 'game', 'size': 1},
        'EXMP_Old_200000': {'name': 'Older Gun', 'kind': 'gun', 'src': 'game', 'size': 1},
        'EXMP_Odd': {'name': 'Odd Gun', 'kind': 'gun', 'src': 'game', 'size': None},
        'EXMP_TextSize': {'name': 'Text Gun', 'kind': 7, 'src': 'game', 'size': '2'},
        'EXMP_Nameless': {'name': '', 'kind': 'gun', 'src': 'game', 'size': 1},
        'EXMP_Number': {'name': 5, 'kind': 'gun', 'src': 'game', 'size': 1},
        'EXMP_List': ['Example'], 'EXMP_Text': 'Example'}}

    def ref(self, text):
        sys.path.insert(0, str(REF.parent))
        from scdash.refdata import RefData
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        if text is not None:
            (Path(tmp.name) / 'ship_weapons.json').write_text(text, encoding='utf-8')
        return RefData(folder=tmp.name, prices=Path(tmp.name) / 'none.json')

    def test_by_the_class_and_by_the_class_with_an_id(self):
        r = self.ref(json.dumps(self.TABLE))
        want = {'class': 'EXMP_Cannon_S2', 'name': 'Example II Cannon', 'size': 2, 'kind': 'gun'}
        self.assertEqual(r.ship_weapon('EXMP_Cannon_S2'), want)
        self.assertEqual(r.ship_weapon('EXMP_Cannon_S2_100000000001'), want)
        self.assertEqual(r.ship_weapon('EXMP_Beam_S3_Utility_1')['name'], 'Example Beam', "a class's own number is no id")
        self.assertEqual(r.ship_weapon('EXMP_Beam_S3_Utility_1_100000000001')['name'], 'Example Beam', 'one id is cut, not two')
        self.assertEqual(r.ship_weapon('EXMP_Old_200000')['name'], 'Older Gun', 'the exact class comes before any cut')
        self.assertEqual(r.loaded, ['ship_weapons'], 'read once')
        got = r.ship_weapon('EXMP_Cannon_S2')
        got['name'] = 'changed'
        self.assertEqual(r.ship_weapon('EXMP_Cannon_S2'), want, 'a new answer each call')

    def test_nothing_is_guessed(self):
        r = self.ref(json.dumps(self.TABLE))
        for name in ('EXMP_Cannon_S3', 'EXMP_Cannon_S3_100000000001', 'EXMP_Cannon', 'exmp_cannon_s2', 'EXMP Cannon S2',
                     'EXMP_Beam_S3_Utility_2', 'EXMP_Cannon_S2_', 'EXMP_Cannon_S2_12', 'EXMP_Cannon_S2_100000000001_100000000002',
                     'EXMP_Cannon_S2_100000000001\n', 'EXMP_Cannon_S2_' + '\u0661' * 12, '_100000000001', 'Example II Cannon',
                     'EXMP_Cannon_S2_' + '1' * 400, '', None, 7, ['EXMP_Cannon_S2'], {'name': 'EXMP_Cannon_S2'}):
            with self.subTest(name=str(name)[:60]):
                self.assertIsNone(r.ship_weapon(name))

    def test_a_row_that_is_not_well_formed(self):
        r = self.ref(json.dumps(self.TABLE))
        self.assertEqual(r.ship_weapon('EXMP_Odd'), {'class': 'EXMP_Odd', 'name': 'Odd Gun', 'size': None, 'kind': 'gun'})
        self.assertEqual(r.ship_weapon('EXMP_TextSize'), {'class': 'EXMP_TextSize', 'name': 'Text Gun', 'size': None, 'kind': None})
        for cls in ('EXMP_Nameless', 'EXMP_Number', 'EXMP_List', 'EXMP_Text'):
            with self.subTest(weapon=cls):
                self.assertIsNone(r.ship_weapon(cls))

    def test_no_table(self):
        for what, text in (('missing', None), ('not JSON', '{"weapons": {'), ('a list', '[]'), ('no map', '{"_meta": {}}'),
                           ('a list for the map', '{"weapons": ["EXMP_Cannon_S2"]}'), ('null', 'null')):
            with self.subTest(table=what):
                r = self.ref(text)
                self.assertIsNone(r.ship_weapon('EXMP_Cannon_S2'))
                self.assertIsNone(r.ship_weapon('EXMP_Cannon_S2_100000000001'))
                self.assertEqual(r.loaded, ['ship_weapons (missing)'], 'read once, and said')


class Contracts(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = load('contracts.json')
        cls.hand = load('contracts.hand.json')

    def test_shape(self):
        cs, gens = self.doc['contracts'], self.doc['generators']
        self.assertGreater(len(cs), 1500)
        for name, e in cs.items():
            with self.subTest(contract=name):
                self.assertIn(e['generator'], gens)
                self.assertIn(e['view'], VIEWS)
                self.assertIn(e['setting'], SETTINGS)
                self.assertTrue(e['kind'])
                self.assertEqual(e['src'], 'game')
                self.assertTrue(e['type'] is None or e['type'] in self.doc['types'])
                if 'subs' in e:
                    self.assertGreater(e['subs'], 0)
                if 'sub_of' in e:
                    self.assertIn(e['sub_of'], cs)
        for g, e in gens.items():
            with self.subTest(generator=g):
                self.assertEqual(sum(e['views'].values()), e['contracts'])
                self.assertEqual('view' in e, len(e['views']) == 1)
        for t, e in self.doc['titles'].items():
            self.assertIn(e['view'], VIEWS)
        for p in self.doc['title_patterns']:
            re.compile(p['pattern'])
            self.assertIn(p['view'], VIEWS)

    def test_every_game_type_has_a_rule(self):
        types = set(self.hand['types'])
        for t in self.doc['types']:
            self.assertIn(t, types, 'mission type %s has no row in contracts.hand.json' % t)

    def test_rules(self):
        self.assertEqual(self.doc['rules'], self.hand['rules'])
        for r in self.hand['rules'] + self.hand['templates'] + self.hand['setting_rules']:
            re.compile(r['pattern'])
            if 'view' in r:
                self.assertIn(r['view'], VIEWS)
            self.assertIn(r.get('setting'), SETTINGS)
        chk = self.doc['_meta']['rules_check']
        self.assertGreaterEqual(chk['same_view'] / chk['contracts'], 0.9,
                                'the fallback rules should agree with the game on most contracts')

    def test_example_is_combat_on_foot(self):
        """The marker line seen in the old logs: generator name [CitizensForProsperity_Mercenary_FPS],
        contract [CFP_Pyro_E_DerelictOutpostsCaves_EliminateAll]."""
        got = contract_kind(self.doc, 'CitizensForProsperity_Mercenary_FPS',
                            'CFP_Pyro_E_DerelictOutpostsCaves_EliminateAll')
        self.assertEqual(got, ('contract', 'combat', 'combat', 'foot'))
        self.assertEqual(self.doc['contracts']['CFP_Pyro_E_DerelictOutpostsCaves_EliminateAll']['giver'],
                         'Citizens for Prosperity')
        # a contract of that generator the table does not know still lands on combat, on foot
        self.assertEqual(contract_kind(self.doc, 'CitizensForProsperity_Mercenary_FPS', 'CFP_NotYetMade'),
                         ('generator', 'combat', 'combat', 'foot'))

    def test_marker_lines_in_the_samples(self):
        """Every marker line in the samples resolves to a game record of the same generator; the
        `_<n>` endings the log prints are sub-contract indexes the record has."""
        pairs = set(MARKER_RE.findall(sample_text()))
        self.assertTrue(pairs)
        subs = 0
        for gen, con in sorted(pairs):
            with self.subTest(contract=con):
                how, kind, view, _setting = contract_kind(self.doc, gen, con)
                self.assertEqual(how, 'contract')
                base = con if con in self.doc['contracts'] else SUB_RE.match(con).group(1)
                subs += base != con
                self.assertEqual(self.doc['contracts'][base]['generator'], gen)
                self.assertEqual(view, 'cargo')
        self.assertGreater(subs, 0, 'the samples include sub-contract names')

    def test_titles_in_the_samples(self):
        titles = set(ACCEPTED_RE.findall(sample_text()))
        self.assertTrue(titles)
        for t in sorted(titles):
            with self.subTest(title=t):
                self.assertEqual(contract_kind(self.doc, title=t)[:3], ('title', 'delivery', 'cargo'))

    def test_unknown_lands_on_mission(self):
        self.assertEqual(contract_kind(self.doc, 'Zzz_NewGiver_Generator', 'Zzz_Unheard_Of_Thing'),
                         ('none', 'unknown', 'mission', None))
        self.assertEqual(contract_kind(self.doc), ('none', 'unknown', 'mission', None))

    def test_bounty_hunters_guild(self):
        """5.0's guild missions come from a contractor this build already has generators for; a new
        contract name under a new generator still lands on combat by the rules (names invented)."""
        gens = self.doc['generators']
        bhg = sorted(g for g in gens if g.startswith('BountyHuntersGuild_'))
        self.assertTrue(bhg)
        for g in bhg:
            self.assertEqual(gens[g]['view'], 'combat')
        self.assertEqual(contract_kind(self.doc, 'BountyHuntersGuild_FPS', 'Zzz_New')[2:], ('combat', 'foot'))
        self.assertEqual(contract_kind(self.doc, 'Zzz_BountyHuntersGuild_Board', 'Zzz_BHG_Bounty_Easy')[2:],
                         ('combat', 'ship'))

    def test_filled_titles(self):
        """`filled` (plan T1170, C1): only beside a title with a token, never that title itself, each A to Z and once;
        and what stays in it is what the server fills."""
        cs, left = self.doc['contracts'], set()
        for name, e in cs.items():
            with self.subTest(contract=name):
                if 'filled' in e:
                    self.assertIn('~mission(', e['title'])
                    self.assertTrue(e['filled'] and e['filled'] == sorted(set(e['filled'])))
                    self.assertNotEqual(e['filled'], [e['title']])
                for t in e.get('filled') or [e['title'] or '']:
                    left |= set(re.findall(r'~mission\(([^)|]*)', t))
        self.assertLessEqual(left, {'TargetName', 'Location', 'Destination', 'Ship', 'Objects', 'ClaimNumber'})
        self.assertEqual(self.doc['_meta']['counts']['filled'], sum('filled' in e for e in cs.values()))
        if (self.doc['_meta']['build'], self.doc['_meta']['change']) == BUILD:
            self.assertEqual(self.doc['_meta']['counts']['filled'], 874)
            self.assertEqual(len({t for e in cs.values() for t in e.get('filled') or ()}), 192)
        self.assertLessEqual(max(len(e.get('filled') or ()) for e in cs.values()), import_generator().TITLES_MOST)

    def test_offered(self):
        """`offered` (plan T1170, C1): the places of each contract that has any, beside the rows and in none, neither here
        nor in briefs.json (the dashboard's state takes a row of that one whole); a sub row's are its parent's; and a
        family's list in briefs.json is what its contracts have together."""
        off, cs, briefs = self.doc['offered'], self.doc['contracts'], load('briefs.json')
        self.assertLessEqual(set(off), set(cs))
        if (self.doc['_meta']['build'], self.doc['_meta']['change']) == BUILD:
            self.assertEqual(len(off), 1895)
            self.assertEqual(off['CFP_Pyro_E_DerelictOutpostsCaves_EliminateAll'],
                             ["Pyro A: Pyro 1, Pyro 2, their L-points and Pyro 3's L3 to L5"])
        for rows in (cs, briefs['contracts']):
            self.assertEqual([k for k, e in rows.items() if 'offered' in e], [])
        self.assertNotIn('offered', briefs)
        together = {}
        for name, b in briefs['contracts'].items():
            self.assertTrue(off.get(name, ['?']) and all(isinstance(w, str) and w for w in off.get(name, ())), name)
            if 'sub_of' in b:
                self.assertEqual(off.get(name), off.get(b['sub_of']), name)
            together.setdefault(b['family'], set()).update(off.get(name, ()))
        self.assertEqual({k: sorted(v) for k, v in together.items()},
                         {k: f['offered'] for k, f in briefs['families'].items()})

    def test_the_dashboard_keeps_neither(self):
        """The service holds of contracts.json what it held before `filled` and `offered` (its memory is bounded): its
        loader makes the same of the table with them and without."""
        from scdash.refdata import RefData
        bare = {k: v for k, v in self.doc.items() if k != 'offered'}
        bare['contracts'] = {k: {f: v for f, v in e.items() if f != 'filled'} for k, e in self.doc['contracts'].items()}
        kept = []
        with tempfile.TemporaryDirectory() as tmp:
            for i, doc in enumerate((self.doc, bare)):
                folder = Path(tmp) / str(i)
                folder.mkdir()
                (folder / 'contracts.json').write_text(json.dumps(doc), encoding='utf-8')
                kept.append(vars(RefData(folder)._contract_table()))
        self.assertGreater(len(kept[0]['contracts']), 1500)
        self.assertEqual(kept[0], kept[1])


class FilledTitles(unittest.TestCase):
    """The words behind a title's tokens, on invented records (plan T1170, C1)."""
    LABELS = {'@t_plain': 'Plain Job', '@t_org': '~mission(Contractor|JobTitle)', '@t_hunt': 'Hunt ~mission(TargetName)',
              '@t_two': '~mission(Danger): ~mission(Size) Haul to ~mission(Destination)', '@t_sub': 'Night ~mission(Size) Haul',
              '@w_job': 'Red Lines: Easy Run', '@w_job2': 'Red Lines: Quiet ~mission(Size) Run', '@w_other': 'Blue Sky: Easy Run',
              '@high': 'High', '@low': 'Low', '@big': 'Big'}

    def game(self, contracts=(), overrides=()):
        orgs = {'Org.Red': [('Tag.Job', '@w_job'), ('Tag.Quiet', '@w_job2')], 'Org.Blue': [('Tag.Job', '@w_other')]}
        recs = {'Tag.Job': {'tagName': 'JobTitle'}, 'Tag.Quiet': {'tagName': 'QuietTitle'}, 'Template.A': {
            'contractDisplayInfo': {'type': None}, 'contractProperties': [self.words('Danger', '@low')]}}
        recs.update({n: {'stringVariants': {'variants': [{'tag': t, 'string': w} for t, w in v] + [None]}}
                     for n, v in orgs.items()})
        recs['Gen.A'] = {'generators': [{'contractParams': {'propertyOverrides': list(overrides)},
                                         'contracts': list(contracts)}]}
        structs = {'Tag': 'Tag', 'Org': 'MissionOrganization', 'Gen': 'ContractGenerator', 'Template': 'ContractTemplate'}
        dc = types.SimpleNamespace(records=[{'name': n, 'struct': structs[n.split('.')[0]]} for n in recs],
                                   record=lambda r, depth=8: recs.get(r['name'] if isinstance(r, dict) else r))
        return types.SimpleNamespace(dc=dc, label=lambda k: self.LABELS.get(k, '') if k and k.startswith('@') else k or '')

    @staticmethod
    def words(name, *texts):
        return {'missionVariableName': name, 'extendedTextToken': '', 'value': {
            '_type': 'MissionPropertyValue_StringHash', 'options': [{'textId': t} for t in texts] + [None]}}

    @staticmethod
    def contractor(*orgs):
        return {'missionVariableName': 'Contractor_BP', 'extendedTextToken': 'Contractor', 'value': {
            '_type': 'MissionPropertyValue_Organization', 'matchConditions': [{'organizations': list(orgs)}]}}

    @staticmethod
    def contract(name, title, props=(), **more):
        return dict({'debugName': name, 'template': 'Template.A', 'paramOverrides': {
            'stringParamOverrides': [{'param': 'Title', 'value': title}], 'propertyOverrides': list(props)}}, **more)

    def built(self, *contracts, overrides=()):
        return import_generator().build_contracts(self.game(contracts, overrides), {})[0]

    def test_where_the_words_stand(self):
        """An organization's string by the token's variant; a StringHash's texts, the contract's own before its
        handler's before its template's; a token without words stays; no field where no token has one."""
        got = self.built(self.contract('Org', '@t_org', [self.contractor('Org.Red')]),
                         self.contract('Either', '@t_org', [self.contractor('Org.Red', 'Org.Blue')]),
                         self.contract('Two', '@t_two', [self.words('Size', '@big', '@low')]),
                         self.contract('Own', '@t_two', [self.words('danger', '@high')]),
                         self.contract('Hunt', '@t_hunt'), self.contract('Plain', '@t_plain'),
                         self.contract('NoOrg', '@t_org', [self.contractor('Org.Gone')]),
                         overrides=[self.words('Size', '@big')])
        self.assertEqual({k: e.get('filled') for k, e in got.items()}, {
            'Org': ['Red Lines: Easy Run'], 'Either': ['Blue Sky: Easy Run', 'Red Lines: Easy Run'],
            'Two': ['Low: Big Haul to ~mission(Destination)', 'Low: Low Haul to ~mission(Destination)'],
            'Own': ['High: Big Haul to ~mission(Destination)'], 'Hunt': None, 'Plain': None, 'NoOrg': None})
        self.assertEqual(got['Two']['title'], '~mission(Danger): ~mission(Size) Haul to ~mission(Destination)')
        self.assertNotIn('filled', got['Hunt'])

    def test_a_word_with_a_token_of_its_own(self):
        br, game = import_generator(), self.game()
        props = br._props([self.contractor('Org.Red'), self.words('Size', '@big')])
        self.assertEqual(br.filled_titles(game, '~mission(Contractor|QuietTitle)', props, br.title_words(game)),
                         ['Red Lines: Quiet Big Run'])

    def test_a_sub_contract_is_filled_from_its_own_title(self):
        sub = {'missionTypeOverride': None, 'stringParamOverrides': [{'param': 'Title', 'value': '@t_sub'}],
               'propertyOverrides': [self.words('Size', '@low')]}
        plain = dict(sub, stringParamOverrides=[{'param': 'Title', 'value': '@t_plain'}])
        got = self.built(self.contract('Run', '@t_two', [self.words('Size', '@big')], subContracts=[sub, plain]))
        self.assertEqual(got['Run']['filled'], ['Low: Big Haul to ~mission(Destination)'])
        self.assertEqual(got['Run_0']['filled'], ['Night Low Haul'])
        self.assertEqual(got['Run_1']['title'], 'Plain Job')
        self.assertNotIn('filled', got['Run_1'], "its parent's titles are not its own")

    def test_too_many_words(self):
        """More titles than TITLES_MOST is a mistake in the records or in the reading: the tokens stay."""
        br, game = import_generator(), self.game()
        many = self.words('Size', *('Word %d' % i for i in range(6)))
        props = br._props([many, dict(many, missionVariableName='Danger')])
        self.assertIsNone(br.filled_titles(game, self.LABELS['@t_two'], props, {}))
        self.assertEqual(len(br.filled_titles(game, '~mission(Size) Haul', props, {})), 6)


# ====================================================================== shops
# ====================================================================== briefs (stage FW2a)
SHAPE_COUNTS = {        # each shape's count, build 5.0.205.33738 (legacy rows included)
    'bombing-run': 9, 'destroy': 50, 'courier-fight': 68, 'courier-goto': 17, 'courier': 144, 'haul-many-one': 114,
    'haul-one-many': 226, 'haul-a-b': 364, 'delivery-run': 71, 'gather': 396, 'recover-cargo': 109,
    'ship-bounty': 129, 'defend-ship': 116, 'defend-place': 86, 'ambush': 55, 'patrol': 54, 'wave-attack': 43,
    'heist': 25, 'destroy-ships': 4, 'eliminate-boss': 16, 'eliminate-target': 65, 'eliminate-all': 64,
    'board-ship': 3, 'hunt': 5, 'missing-person': 15, 'refuel': 61, 'maintenance': 57, 'salvage': 46, 'scan': 10,
    'pvp': 4, 'revive': 1, 'story': 37, 'sabotage': 17, 'recover-component': 12, 'recover-vehicle': 1,
    'locate-eliminate': 9, 'retrieve-data': 10, 'upload-data': 3}
BRIEF_ROW_KEYS = {'family', 'shape', 'system', 'rank', 'crimestat', 'skill', 'mental', 'risk', 'knowledge', 'tier',
                  'expected', 'deadline', 'buy_in', 'rep', 'pay', 'pay_kind', 'blueprints', 'items', 'marks',
                  'do_not_harm', 'waves', 'escape', 'partial_pay', 'haul', 'encounter', 'sites'}
# bytes (ruling U37): 2,088,118 at FW2c-b's (2,083,515 at FW2c's, 1,898,886 at FW2b's fix round 2, 1,755,713 at
# FW2a's), plus 15 %, rounded up to the next 50,000. Ceiling 2,500,000: an Architect rules before any stage passes it.
BRIEF_SIZE_MAX = 2450000
SITE_KEYS = {'name', 'system', 'setting', 'types', 'where', 'where_src', 'own'}


class Briefs(unittest.TestCase):
    """briefs.json against contracts.json, briefs.hand.json and values read from the records by hand (no game)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('briefs.json')
        cls.hand = load('briefs.hand.json')
        cls.con = load('contracts.json')['contracts']
        cls.rows, cls.fams = cls.doc['contracts'], cls.doc['families']

    def test_shape(self):
        """The same keys as contracts.json; each row's family exists and counts it; a sub row is its
        parent's row but for `sub_of`. And the parts of section 5.3.1."""
        d = self.doc
        self.assertEqual(list(d), ['_meta', 'scales', 'tiers', 'shapes', 'ladders', 'families', 'contracts', 'sites',
                                   'encounters', 'boards', 'guilds'])
        self.assertEqual(set(self.rows), set(self.con))
        self.assertEqual(set(d['sites']), set(k for b in self.rows.values() for k in b['sites'] or []))   # FW2b
        self.assertEqual(list(d['encounters']), sorted(d['encounters']))   # ruling U36: each encounter once, by key
        self.assertEqual(d['tiers'], ['Intro', 'VeryEasy', 'Easy', 'Medium', 'Hard', 'VeryHard', 'Super'])
        self.assertEqual(set(d['scales']), {'skill', 'mental', 'risk', 'knowledge'})
        self.assertEqual(d['shapes'], dict([(s['id'], s['word']) for s in self.hand['shapes']] + [('other', 'Other')]))
        c = d['_meta']['counts']
        self.assertEqual(set(c), {'rows', 'top_level', 'legacy', 'sub_rows', 'also', 'families', 'lawful_disagree',
                                  'other_shapes', 'localities_left_out', 'no_site_list'})
        self.assertEqual(c['no_site_list'], d['_meta']['read']['no_site_list'])
        self.assertEqual(c['rows'], len(self.rows))
        self.assertEqual(c['families'], len(self.fams))
        self.assertEqual(c['sub_rows'], sum(1 for e in self.con.values() if e.get('sub_of')))
        self.assertEqual(c['also'], sum(1 for e in self.con.values() if e.get('also')))
        named = {}
        for name, b in self.rows.items():
            with self.subTest(contract=name):
                self.assertEqual(set(b) - {'legacy', 'sub_of', 'board', 'guild'}, BRIEF_ROW_KEYS)
                self.assertIn(b['family'], self.fams)
                self.assertIn(b['shape'], d['shapes'])
                self.assertTrue(b['encounter'] is None or b['encounter'] in d['encounters'])
                self.assertTrue(b['sites'] is None or (b['sites'] and b['sites'] == sorted(set(b['sites']))
                                                       and all(k in d['sites'] for k in b['sites'])))
                self.assertTrue(b['tier'] is None or b['tier'] in d['tiers'])
                for s in ('skill', 'mental', 'risk', 'knowledge'):
                    self.assertTrue(b[s] is None or 1 <= b[s] <= len(d['scales'][s]))
                if 'sub_of' in b:
                    self.assertEqual(self.con[name]['sub_of'], b['sub_of'])
                    self.assertEqual({k: v for k, v in b.items() if k != 'sub_of'}, self.rows[b['sub_of']])
                else:
                    self.assertNotIn('sub_of', self.con[name])
                named[b['family']] = named.get(b['family'], 0) + 1
        for key, f in self.fams.items():
            with self.subTest(family=key):
                self.assertEqual(f['contracts'], named.get(key, 0))
                self.assertEqual(key.split('/')[1], f['shape'])
                self.assertTrue(f['site'] is None or set(f['site']) == {'sites', 'indoors', 'mixed', 'open',
                                                                         'own_not_hostile', 'no_list'})
                self.assertTrue(f['ladder'] is None or f['ladder'] in d['ladders'])
                self.assertEqual(sum(f['tiers'].values()), sum(1 for b in self.rows.values()
                                                               if b['family'] == key and b['tier']))

    def test_pinned_rows(self):
        """Rows against values read from the records with DataCore.record, apart from build_briefs
        (ruling U22; scratch dump of 2026-12-05, build 4.10.201.48085)."""
        haul = self.rows['HaulCargo_SingleToMulti_Interstellar_Bulk_AltUnpro_Trit']
        # c.minStanding ReputationStanding_Hauling_Rank1, c.maxStanding ..._Rank6; the Hauling ladder in rising
        # standing (minReputation): NotEligible -1000 is step 0, Rank0 step 1, so Rank1 to Rank6 are steps 2 to 7
        self.assertEqual(haul['rank'], [2, 7])
        lad = self.doc['ladders'][self.fams[haul['family']]['ladder']]
        self.assertEqual((lad['ranks'][2], lad['ranks'][7]), ('Rookie', 'Master'))
        self.assertEqual(haul['expected'], 42)          # c.contractResults.timeToComplete 42.0
        self.assertEqual(haul['risk'], 5)               # riskOfLoss Player_might_die_Ship_could_explode_5
        self.assertEqual(haul['haul']['route'], 'Interstellar')    # c prop CargoRouteToken @HaulCargo_CargoRoute_Interstellar
        # HaulingOrderForDropoff1 and HaulingOrderForDropoff2 each hold the same two orders:
        # minSCU 48, maxContainerSize 16, maxSCU 0 and minSCU 8, maxContainerSize 2, maxSCU 0
        orders = haul['haul']['orders']
        self.assertEqual(len(orders), 4)
        self.assertEqual({(o['min_scu'], o['max_box_scu']) for o in orders}, {(48, 16), (8, 2)})
        self.assertTrue(all(o['max_scu'] is None for o in orders))
        # resource ResourceType.AltruciaToxin_unprocessed and ResourceType.Tritium, named as resources.json names them
        self.assertEqual({o['what'] for o in orders}, {'Revenant Tree Pollen', 'Tritium'})
        records = {e['record']: e['name'] for e in load('resources.json')['resources'].values()}
        for name, row in self.rows.items():         # an order names its resource, never the bare record
            for o in (row['haul'] or {}).get('orders') or []:
                self.assertFalse(o['what'] in records and records[o['what']] != o['what'], (name, o['what']))
        # tpl.contractClass.autoFinishSettings.contractDeadline: missionCompletionTime 7200.0, missionAutoEnd true
        self.assertEqual(self.rows['Foxwell_Legal_DestroySatellite']['deadline'], 7200)
        # a ship bounty: generator BountyHuntersGuild_KIllShip, template Bounty
        b = self.rows['BountyHuntersGuild_Bounty_Nyx_Hard']
        self.assertEqual(b['family'], 'bounty-hunters-guild/ship-bounty/ship/lawful')  # h.factionReputation _Lawful_
        self.assertEqual(b['rank'], [2, 7])             # Bounty_Probation (step 2) to Bounty_MasterAgent (step 7)
        self.assertEqual((b['skill'], b['mental'], b['risk'], b['knowledge']), (5, 5, 5, 5))  # the four enum words
        self.assertEqual(b['expected'], 9)              # timeToComplete 9.0
        self.assertEqual(b['rep'], 4000)                # RepuationRewardAmount ..._Positive_L: reputationAmount 4000
        # BlueprintRewards.blueprintPool, chance 1.0; the pool record (libs/foundry/records/crafting/blueprintrewards/
        # blueprintmissionpools/bp_missionreward_rdc_generic.xml) holds 10 blueprintRewards, each naming a blueprint
        self.assertEqual(b['blueprints'], [{'pool': 'BP_MISSIONREWARD_RDC_Generic', 'size': 10, 'chance': 1}])
        self.assertEqual(b['pay_kind'], 'calculated')   # ContractResult_CalculatedReward
        self.assertIs(b['marks']['from_start'], True)   # template prop MarkTargets_BP true
        self.assertIsNone(b['escape'])                  # template prop TimeBeforeTargetEscape_BP 0.0
        self.assertEqual(b['system'], 'Nyx')            # prerequisite MissionLocality.Nyx
        self.assertEqual(b['tier'], 'Hard')
        # an on-foot eliminate: generator VisitingIasi, template EliminateAll
        e = self.rows['Iasi_EliminateAll_Medium']
        self.assertEqual(self.con['Iasi_EliminateAll_Medium']['setting'], 'foot')
        self.assertTrue(e['family'].endswith('/eliminate-all/foot/-'))    # no factionReputation on the handler
        self.assertIsNone(e['rank'])                    # no minStanding, no maxStanding
        self.assertEqual((e['skill'], e['mental'], e['risk'], e['knowledge']), (4, 4, 5, 4))
        self.assertEqual(e['expected'], 12.8)           # timeToComplete 12.8
        # BP_DontHarmAllies and BP_DontHarmCivs: template 1, the contract's override 0, so false
        self.assertIs(e['do_not_harm']['allies'], False)
        self.assertIs(e['do_not_harm']['civilians'], False)
        for name, row in self.rows.items():         # a flag, never the record's integer 0 / 1
            for v in (row['do_not_harm'] or {}).values():
                self.assertIn(v, (None, True, False))
                self.assertTrue(v is None or isinstance(v, bool), name)
        self.assertEqual(e['marks']['at_percent_left'], 34)    # template prop PercentageRemainingToMark_BP 34
        self.assertIsNone(e['rep'])                     # no ContractResult_LegacyReputation
        self.assertEqual(e['system'], 'Stanton')        # prerequisite MissionLocality.Stanton1

    def test_shapes(self):
        """On the pinned build each shape's count is SHAPE_COUNTS', 2,516 in all, none in `other`."""
        br = import_generator()
        if (self.doc['_meta']['build'], self.doc['_meta']['change']) == BUILD:
            self.assertEqual(self.doc['_meta']['read']['shapes'], SHAPE_COUNTS)
            self.assertEqual(sum(SHAPE_COUNTS.values()), 2516)
            self.assertEqual(self.doc['_meta']['counts']['top_level'], 2516)
        self.assertEqual(self.doc['_meta']['counts']['other_shapes'], 0)
        self.assertFalse([n for n, b in self.rows.items() if b['shape'] == 'other'])
        shapes = self.hand['shapes']
        self.assertEqual(br.shape_of('HaulCargo_SingleToMulti_Interstellar_Bulk_AltUnpro_Trit', False, shapes),
                         'haul-one-many')
        self.assertEqual(br.shape_of('VeryHard_NoSuchTemplate', False, shapes), 'other')     # invented
        self.assertEqual(br.shape_of('@Covalex_HaulCargo_AToB_title', True, shapes), 'haul-a-b')
        self.assertEqual(br.shape_of('@Covalex_HaulCargo_AToB_title', False, shapes), 'other')
        counts = {'shapes': {'other': 46, 'courier': 2230}}            # 46 of 2,276 is over 2 %
        fails, _notes = br.check_brief_counts(counts, None, 'any', 2276)
        self.assertEqual(len(fails), 1)
        self.assertIn('shapes.other', fails[0])
        self.assertEqual(br.check_brief_counts({'shapes': {'other': 45}}, None, 'any', 2276), ([], []))

    # The 35 templates 5.0 brings that no 4.10 row fitted: 62 top-level contracts, over the 2 % gate without these
    # rows. Read from the PTU build 5.0.205.26720 (change 13461600) on 2026-12-18 [PTU 5.0 build 13461600,
    # provisional] (task T982); no 4.10 contract has one of them.
    SHAPES_5_0 = {
        'courier-fight': ['DeliveryUnderAttack'],
        'locate-eliminate': ['Chain_Locate-Eliminate_Single', 'Locate-Eliminate-InteriorOnly_Single',
                             'Locate-Eliminate_Single', 'Locate-Eliminate_Single-LockedTarget',
                             'Locate-Eliminate_Single-LockedTerminal', 'LocateMulti-Eliminate_Single',
                             'MultiLocate-Eliminate_Multi'],
        'maintenance': ['PowerOnEquipment_Antenna', 'PowerOnEquipment_Antenna_3Location', 'PowerOnEquipment_Antenna_Multi',
                        'PowerOnEquipment_Sprinkle', 'PowerOnEquipment_Sprinkle_Multi',
                        'PowerOn_MiningExtractor_WithBattery', 'PowerOn_MiningExtractor_WithBattery_Multix3',
                        'PowerOn_Relay_WithBattery', 'PowerOn_Relay_WithBattery_3Location'],
        'recover-component': ['RecoverComponent'],
        'recover-vehicle': ['Deliver_Vehicle'],
        'retrieve-data': ['FindAndDeliverIntel', 'FindAndDeliverIntel_Diagnostics', 'FindAndDeliverIntel_MultipleLocations',
                          'FindAndDeliverIntel_locked'],
        'sabotage': ['AttackDestructibleEntitiesMulti_ServerRacks_Locked_01',
                     'AttackDestructibleEntitiesMulti_ServerRacks_Locked_02',
                     'AttackDestructibleEntities_EliminateAll_ServerRacks_Locked_01',
                     'AttackDestructibleEntities_EliminateAll_ServerRacks_Locked_02',
                     'AttackDestructibleEntities_EliminateAll_ServerRacks_Unlocked_01',
                     'AttackDestructibleEntities_EliminateAll_Supplies', 'AttackDestructibleEntities_ServerRacks_Locked_01',
                     'AttackDestructibleEntities_ServerRacks_Locked_03', 'AttackDestructibleEntities_ServerRacks_Unlocked_01',
                     'AttackDestructibleEntities_Supplies'],
        'upload-data': ['UploadData', 'UploadData_locked'],
    }
    SHAPES_NEW_IN_5_0 = ('sabotage', 'recover-component', 'recover-vehicle', 'locate-eliminate', 'retrieve-data',
                         'upload-data')

    def test_shapes_of_the_5_0_templates(self):
        """Each template 5.0 brings has the shape its row gives it (SHAPES_5_0), so a row narrowed or moved
        so that the 5.0 build would fall back under `other` fails here, without the game. On the pinned build,
        5.0's, the contracts the 5.0 rows and alternatives fit are of these 35 templates and no other."""
        br = import_generator()
        shapes = self.hand['shapes']
        self.assertEqual(sum(len(v) for v in self.SHAPES_5_0.values()), 35)
        for want, templates in self.SHAPES_5_0.items():
            for t in templates:
                with self.subTest(template=t):
                    self.assertEqual(br.shape_of(t, False, shapes), want)
        ids = [s['id'] for s in shapes]
        for i in self.SHAPES_NEW_IN_5_0:
            self.assertEqual(ids.count(i), 1, i)
        self.assertEqual(len(ids), len(set(ids)), 'shape ids are unique')
        if (self.doc['_meta']['build'], self.doc['_meta']['change']) == BUILD:
            pats = [s['match'] for s in shapes if s['id'] in self.SHAPES_NEW_IN_5_0] \
                + ['^DeliveryUnderAttack', '^PowerOn']
            hits = sorted({c.get('template') for c in self.con.values()
                           if c.get('template') and any(re.search(p, c['template']) for p in pats)})
            self.assertEqual(hits, sorted(t for v in self.SHAPES_5_0.values() for t in v))
            self.assertLessEqual(set(self.SHAPES_NEW_IN_5_0), set(self.doc['_meta']['read']['shapes']))

    def test_nothing_invented(self):
        """No 0 where the record lacks a figure; units null; `classes` nowhere but in an encounter beside
        `classes_src`."""
        self.assertEqual(self.doc['_meta']['units'], {'expected': None, 'deadline': None})
        self.assertEqual(self.hand['units'], {'expected': None, 'deadline': None})
        text = (REF / 'briefs.json').read_text(encoding='utf-8')
        beside = sum(1 for e in self.doc['encounters'].values() if 'classes' in e and 'classes_src' in e)
        self.assertEqual((text.count('"classes": '), text.count('"classes_src": ')), (beside, beside))
        for name, b in self.rows.items():
            with self.subTest(contract=name):
                self.assertTrue(b['expected'] is None or b['expected'] > 0)
                for k in ('deadline', 'buy_in', 'waves', 'escape'):
                    self.assertNotEqual(b[k], 0)
                if b['pay_kind'] == 'calculated':
                    self.assertIsNone(b['pay'])
                for o in (b['haul'] or {}).get('orders') or []:
                    self.assertNotEqual(o.get('max_scu'), 0)
                    self.assertTrue(o.get('max_box_scu') is None or o['max_box_scu'] > 0)
                    for k in ('min_count', 'max_count'):
                        self.assertTrue(o.get(k) is None or o[k] >= 1)

    def test_legacy_rows(self):
        """Every legacy row, as the broker entry gives it."""
        leg = {n: b for n, b in self.rows.items() if b.get('legacy')}
        self.assertEqual(len(leg), 402)
        self.assertEqual(self.doc['_meta']['counts']['legacy'], 402)
        for name, b in leg.items():
            with self.subTest(contract=name):
                self.assertEqual(b['pay_kind'], 'fixed')
                self.assertTrue(33250 <= b['pay'] <= 711750)
                self.assertIn(b['deadline'], (300, 360, 420, 480, 540))
                self.assertTrue(b['family'].endswith('/lawful'))
                self.assertGreaterEqual(len(b['haul']['orders']), 1)
                for k in ('skill', 'mental', 'risk', 'knowledge', 'tier', 'expected'):
                    self.assertIsNone(b[k])
        self.assertEqual(min(b['pay'] for b in leg.values()), 33250)
        self.assertEqual(max(b['pay'] for b in leg.values()), 711750)

    def test_counts(self):
        """The counts of briefs.hand.json `expect` hold on its build; one changed by hand fails there
        and names it, and on another build is only a note."""
        br = import_generator()
        exp, m = self.hand['expect'], self.doc['_meta']
        self.assertEqual(exp['build'], BUILD[0])
        if m['build'] == exp['build']:
            self.assertEqual(br.check_brief_counts(m['read'], exp, m['build'], m['counts']['top_level']), ([], []))
            self.assertEqual(m['counts']['lawful_disagree'], 58)
        bad = json.loads(json.dumps(exp))
        bad['counts']['deadline'] += 1
        fails, notes = br.check_brief_counts(m['read'], bad, exp['build'], m['counts']['top_level'])
        self.assertEqual((len(fails), notes), (1, []))
        self.assertIn('deadline', fails[0])
        fails, notes = br.check_brief_counts(m['read'], bad, '9.99.0.0', m['counts']['top_level'])
        self.assertEqual((fails, len(notes)), ([], 1))

    def test_family_key_span_and_flag(self):
        """Section 10 item 11: a key holds the shape's id and the giver word by word through names.norm()."""
        br = import_generator()
        self.assertEqual(br.family_key('Bounty Hunters Guild', 'ship-bounty', 'ship', True),
                         'bounty-hunters-guild/ship-bounty/ship/lawful')
        self.assertEqual(br.family_key("Rough & Ready", 'heist', None, False), 'rough-ready/heist/-/unlawful')
        self.assertEqual(br.family_key("Vaughn's Crew, Inc.", 'courier', 'foot', None), 'vaughns-crew-inc/courier/foot/-')
        self.assertEqual(br.family_key(None, 'story', None, None), '-/story/-/-')
        self.assertEqual(br.family_key('  ', 'story', None, None), '-/story/-/-')
        self.assertEqual(br.span([None, 5, None]), [5, 5])               # one contract's figure
        self.assertEqual(br.span([[0, 2], [1, 5], None]), [0, 5])
        self.assertEqual(br.span([5, None, 3, 4]), [3, 5])              # the lowest is not the first
        self.assertEqual(br.span([[2, 4], [1, 9], [3, 3]]), [1, 9])
        self.assertEqual(br.span([None, None]), None)
        self.assertEqual(br.flag([True, None, False]), 'some')
        self.assertEqual((br.flag([True, True]), br.flag([False]), br.flag([None])), ('all', 'none', None))
        for key in self.fams:
            giver = self.fams[key]['giver']
            self.assertEqual(key.split('/')[0], br.family_key(giver, 'x', None, None).split('/')[0])

    def test_pools(self):
        """Ruling U27: a row's `blueprints` is every counted pool in the records' order; a family's `pools` is the
        number of different names over its rows' lists. (Scratch dump of 2026-12-05, apart from build_briefs.)"""
        armour = self.rows['TheCollector_GreyHeavyCombatArmour']['blueprints']
        self.assertEqual([p['pool'] for p in armour], ['BP_REWARD_kap_combat_heavy_%s_01_04_01' % part
                                                       for part in ('arms', 'legs', 'helmet', 'core', 'backpack')])
        self.assertEqual([p['chance'] for p in armour], [1] * 5)
        # its one BlueprintRewards result pays on InProgress (missionResults [false, true, false, false, false])
        self.assertEqual([p['pool'] for p in self.rows['TheCollector_Vehicle_L22_Wolf']['blueprints']],
                         ['BP_REWARD_CollectorMaterial_002'])       # _001 on 4.10
        names = defaultdict(set)
        for name, b in self.rows.items():
            with self.subTest(contract=name):
                self.assertTrue(b['blueprints'] is None or (isinstance(b['blueprints'], list) and b['blueprints']))
                for p in b['blueprints'] or []:
                    self.assertEqual(set(p), {'pool', 'size', 'chance'})
                    names[b['family']].add(p['pool'])
        for key, f in self.fams.items():
            with self.subTest(family=key):
                if names[key]:
                    self.assertEqual(f['blueprints']['pools'], len(names[key]))
                else:
                    self.assertIsNone(f['blueprints'])
        read = self.doc['_meta']['read']
        self.assertEqual(read['blueprint_pools'], sum(read['blueprint_outcome'].values()))

    def test_reputation(self):
        """Ruling U28: `rep` is what the contract pays on Completed on its handler's own faction and scope, added;
        ruling U26: a result that pays on another outcome counts for nothing. (Scratch dump, apart from the
        builder.)"""
        # two results on Completed, FactionReputation_Lawful_CitizensForProsperity / FactionReputationScope (the
        # handler's own): RepuationRewardAmount_Positive_200 and _Positive_50
        self.assertEqual(self.rows['CFP_Pyro_VeryHard_RecoverCargo']['rep'], 250)
        # its one result is on FactionReputationScope; the handler's scope is ReputationScope_Hauling
        self.assertIsNone(self.rows['Ling_Stanton_VeryEasy_RecoverCargo']['rep'])
        # its one result pays on Failed (missionResults [false, false, true, false, false])
        self.assertIsNone(self.rows['Vaughn_Stanton1_EliminateSpecific_Standard']['rep'])
        # 200 on the handler's scope, 50 on ReputationScope_Affinity: only the first is this ladder's
        self.assertEqual(self.rows['CFP_Pyro_RegionC_XSOutpost_XTEliminateAll']['rep'], 200)

    def test_pay(self):
        """Ruling U26: pay is read from a result that pays on Completed; ruling U29: a family's kinds are a list."""
        # its one ContractResult_CalculatedReward has missionResults all false
        self.assertIsNone(self.rows['CFP_Pyro_RegionC_XSOutpost_XTEliminateAll']['pay_kind'])
        # (4.10 also had contracts with two calculated rewards, one on Completed and one on no outcome, pinned here;
        # no 5.0 contract has both [game, read with the generator's `paid` on 2026-12-18])
        kinds = defaultdict(set)
        for b in self.rows.values():
            self.assertIn(b['pay_kind'], (None, 'calculated', 'fixed'))
            if b['pay_kind']:
                kinds[b['family']].add(b['pay_kind'])
        mixed = 0
        for key, f in self.fams.items():
            with self.subTest(family=key):
                self.assertTrue(f['pay_kind'] is None or f['pay_kind'] in (['calculated'], ['fixed'],
                                                                           ['calculated', 'fixed']))
                self.assertEqual(f['pay_kind'], sorted(kinds[key]) or None)
                mixed += f['pay_kind'] == ['calculated', 'fixed']
        self.assertGreater(mixed, 0)

    def test_ladder(self):
        """Ruling U30: a standing is a step on the contract's own ladder; the Covalex legacy hauls are on Hauling."""
        for shape in ('haul-a-b', 'haul-many-one', 'haul-one-many'):
            self.assertEqual(self.fams['covalex-independent-contractors/%s/-/lawful' % shape]['ladder'], 'hauling')
        # broker entry: reputationRequirements.expression[0] = {reputationScope ReputationScope_Hauling, comparison
        # GreaterThanOrEqualTo, standing ReputationStanding_Hauling_Rank3}; the Hauling ladder in rising
        # minReputation: NotEligible -1000, Rank0 0, Rank1 50, Rank2 250, Rank3 5250, ... Rank6 237750, so Rank3 is
        # step 4 and the top step 7. The Rank2 and higher standings also sit in ReputationScope_Delivery_RoughAndReady
        # and ReputationScope_Delivery_CitizensForPyro (8 standings each).
        row = self.rows['HaulCargo_AToB_Processed_Stims_Interstellar_SupplyGrade']
        self.assertTrue(row.get('legacy'))
        self.assertEqual(row['rank'], [4, 7])
        self.assertEqual(self.fams[row['family']]['ladder'], 'hauling')
        read = self.doc['_meta']['read']
        self.assertEqual((read['rank_off_ladder'], read['ladder_legacy']), (0, 402))

    def test_tiers(self):
        """Ruling U32: a tier word is a whole part of the name, digits allowed after it."""
        br = import_generator()
        for name in ('A_MediumQuantity_B', 'A_RMCMedium', 'A_SuperHeavyCombat', 'A_HaulingMedium', '', None):
            self.assertIsNone(br.tier_of(name), name)
        for name, tier in (('A_Intro01', 'Intro'), ('A_VeryHard_B', 'VeryHard'), ('Hard_A', 'Hard'), ('A_Easy', 'Easy'),
                           ('A_VeryEasy2_B', 'VeryEasy'), ('Super', 'Super')):
            self.assertEqual(br.tier_of(name), tier, name)
        self.assertIsNone(self.rows['TheCollector_SuperHeavyCombat']['tier'])

    def test_drops(self):
        """Ruling U33: property names are compared without case, the higher layer standing; drops and pickups are
        counted by the property's name alone."""
        br = import_generator()
        tpl = [{'missionVariableName': 'DropoffLocation_BP', 'extendedTextToken': 'DropoffLocation_BP', 'value': {'v': 1}}]
        over = [{'missionVariableName': 'DropOffLocation_BP', 'extendedTextToken': 'DropOffLocation_BP', 'value': {'v': 2}}]
        props = br._props(tpl, None, over)
        self.assertEqual(len(props), 1)
        self.assertEqual(br._prop(props, 'DropoffLocation_BP'), {'v': 2})
        self.assertEqual(br._prop(props, 'DROPOFFLOCATION_BP'), {'v': 2})
        self.assertEqual(sum(1 for n in props if br.DROP_RE.match(n)), 1)
        self.assertTrue(br._case_variants(tpl, None, over))
        self.assertFalse(br._case_variants(tpl, tpl))
        self.assertEqual(br._stops(props, False), (1, 0))
        # by the name alone: a property whose text token reads like a destination is no drop
        other = br._props([{'missionVariableName': 'Other', 'extendedTextToken': 'Destination1', 'value': {}},
                           {'missionVariableName': 'pickuplocation2_bp', 'value': {}}])
        self.assertEqual(br._stops(other, True), (0, 1))
        orders = br._props([{'missionVariableName': 'HaulingOrderForDropoff1'}, {'missionVariableName': 'haulingorderfordropoff2'}])
        self.assertEqual((br._stops(orders, False), br._stops(orders, True)), ((2, 0), (0, 0)))
        self.assertEqual(self.rows['CleanAir_Small_MoldTreatment']['haul']['drops'], 1)
        want = {'haul-a-b': ({1}, {1}), 'haul-one-many': ({2, 3, 4}, {1}), 'haul-many-one': ({1}, {2, 3, 4})}
        seen = defaultdict(int)
        for name, b in self.rows.items():
            if b['shape'] in want and b['haul']:
                with self.subTest(contract=name):
                    drops, pickups = want[b['shape']]
                    self.assertIn(b['haul']['drops'], drops)
                    self.assertIn(b['haul']['pickups'], pickups)
                    seen[(b['shape'], bool(b.get('legacy')))] += 1
        self.assertEqual(set(seen), {(s, leg) for s in want for leg in (False, True)})    # legacy rows included

    def test_orders(self):
        """Ruling U34: an order carries its own kind's keys only."""
        kinds = defaultdict(int)
        for name, b in self.rows.items():
            for o in (b['haul'] or {}).get('orders') or []:
                keys = frozenset(o)
                self.assertIn(keys, ({'what', 'min_scu', 'max_scu', 'max_box_scu'}, {'what', 'min_count', 'max_count'},
                                     {'what'}), name)
                kinds[len(keys)] += 1
        self.assertGreater(kinds[4], 0)
        self.assertGreater(kinds[3], 0)
        self.assertEqual(self.doc['_meta']['read']['orders_unknown'], 0)

    def test_null_objects(self):
        """Ruling U35: `marks` and `do_not_harm` are null, never an object of nulls; every key of a row stays."""
        for where, items in (('row', self.rows.items()), ('family', self.fams.items())):
            for name, b in items:
                for k in ('marks', 'do_not_harm'):
                    self.assertIn(k, b)
                    v = b[k]
                    self.assertTrue(v is None or any(x is not None for x in v.values()), (where, name, k))
        some = [b for b in self.rows.values() if b['marks'] is None]
        self.assertTrue(some and len(some) < len(self.rows))
        for name, b in self.rows.items():
            if not b.get('legacy') and 'sub_of' not in b:
                self.assertEqual(set(b) - {'board', 'guild'}, BRIEF_ROW_KEYS, name)

    def test_outcome_enum(self):
        """Ruling U26: the run stops when EMissionResult is missing or moved, or a result's flags do not fit it."""
        br = import_generator()

        def reader(opts):
            dc = types.SimpleNamespace(records=[], enum=lambda name: opts if name == 'EMissionResult' else None)
            return br.BriefReader(types.SimpleNamespace(dc=dc), {}, {}, {})
        good = ['Completed', 'InProgress', 'Failed', 'Abandoned', 'Withdrawn']
        for opts in (None, [], ['InProgress', 'Completed', 'Failed'], ['Completed']):
            with self.assertRaises(SystemExit):
                reader(opts)
        r = reader(good)
        res = lambda flags: {'contractResults': {'contractResults': [{'_type': 'X', 'missionResults': flags}]}}  # noqa: E731
        self.assertEqual(len(r.paid(res([True, False, False, False, False]), 'X')[0]), 1)
        self.assertEqual(r.paid(res([False, True, False, False, False]), 'X')[1], 1)
        self.assertEqual(r.paid(res([False, True, False, False, False]), 'X', pool=True)[0][0][1], 'InProgress')
        self.assertEqual(r.paid(res([False, False, True, True, False]), 'X'), ([], 1))
        for flags in ([True, False, False, False], None):
            with self.assertRaises(SystemExit):
                r.paid(res(flags), 'X')

    def test_size(self):
        """T6 (rulings U15, U37): the file's size, under the bound set from stage FW2a's measurement."""
        self.assertLess((REF / 'briefs.json').stat().st_size, BRIEF_SIZE_MAX)
        self.assertLessEqual(BRIEF_SIZE_MAX, 2500000)      # the ceiling no stage passes



class Boards(unittest.TestCase):
    """The contract boards and the guilds in briefs.json (T1071): where a contract is taken, and what the guild's own
    standing asks and gives. Against contracts.json, the hand file and figures read from the records by hand."""

    @classmethod
    def setUpClass(cls):
        cls.doc, cls.hand = load('briefs.json'), load('briefs.hand.json')['boards']
        cls.con = load('contracts.json')['contracts']
        cls.rows, cls.guilds = cls.doc['contracts'], cls.doc['guilds']

    def test_rows(self):
        """Every contract of a board generator has a `board`, every one with a `board` is in a system, and its parts are
        of the known words; a career board names its guild, a notice board none; a sub row is its parent's."""
        for name, e in self.con.items():
            if e['generator'].endswith('_CareerBoard') or e['generator'].startswith('NoticeBoard'):
                self.assertIn('board', self.rows[name], name)
        n = {'career': 0, 'notice': 0}
        for name, b in self.rows.items():
            g = b.get('guild')
            if g:
                self.assertEqual(set(g), {'key', 'rank', 'rep'}, name)
                self.assertIn(g['key'], self.guilds)
                self.assertTrue(g['rank'] is not None or g['rep'] is not None, name)
                self.assertTrue(g['rank'] is None or 0 < g['rank'] < len(self.guilds[g['key']]['ranks']), name)
            x = b.get('board')
            if not x:
                continue
            with self.subTest(contract=name):
                self.assertEqual(set(x), {'kind', 'guild', 'reach', 'mobiglas', 'people', 'size', 'where'})
                self.assertIn(x['reach'], ('town', 'region', 'planet', 'system'))
                self.assertIn(x['where'], ('open', 'indoors', 'mixed', None))
                self.assertIsInstance(x['mobiglas'], bool)
                self.assertTrue(x['people'] is None or set(x['people']) <= {'outlaws', 'not outlaws', 'neutral'})
                self.assertTrue(b['system'])
                self.assertEqual(x['guild'] is None, x['kind'] == 'notice')
                if x['guild'] and g:
                    self.assertEqual(g['key'], x['guild'])
                if b.get('sub_of'):
                    self.assertEqual(x, self.rows[b['sub_of']]['board'])
                else:
                    n[x['kind']] += 1
                if self.con[name]['generator'].endswith('_CareerBoard'):
                    self.assertTrue(self.con[name]['giver'])
        self.assertEqual(n, self.doc['boards']['contracts'])
        self.assertTrue(n['career'] and n['notice'])

    def test_guilds(self):
        """Each guild's ranks rise from 0, its company list holds each giver its board's contracts come from, and its
        totals are the rows'."""
        self.assertEqual({g['name'] for g in self.guilds.values()},
                         {'Mercenary Guild', 'Interstellar Transport Guild', 'United Resource Workers', 'Academy of Science'})
        for key, g in self.guilds.items():
            with self.subTest(guild=key):
                self.assertEqual(len(g['ranks']), len(g['from']))
                self.assertEqual(g['from'], sorted(set(g['from'])))
                self.assertEqual(g['from'][0], 0)
                mine = [(n, b) for n, b in self.rows.items() if not b.get('sub_of')
                        and ((b.get('guild') or {}).get('key') or (b.get('board') or {}).get('guild')) == key]
                self.assertEqual(g['on_board'], sum(1 for _n, b in mine if b.get('board')))
                self.assertEqual(g['in_mobiglas'], sum(1 for _n, b in mine if not b.get('board')))
                self.assertEqual(sum(g['opens']), len(mine))
                givers = set(self.con[n]['giver'].split()[0] for n, b in mine if b.get('board'))
                self.assertLessEqual(givers, set(c.split()[0] for c in g['companies']))
        for lad in self.doc['ladders'].values():
            self.assertEqual(len(lad['ranks']), len(lad['from']))
            self.assertEqual(lad['from'], sorted(lad['from']))

    def test_halls(self):
        """25 guild halls, each town once, each with its region and the site that holds the hall; and where the place
        table knows Nyx I's towns, every hall's place is one of them."""
        halls = self.doc['boards']['halls']
        self.assertEqual(halls, self.hand['halls'])
        self.assertEqual(len(halls), 25)
        self.assertEqual(len(set(h['town'] for h in halls)), 25)
        self.assertTrue(all(h['region'] and h['site'] and h['place'] for h in halls))
        places = set(v.get('place') for v in load('locations.json')['locations'].values())
        known = [h for h in halls if h['place'] in places]
        self.assertIn(len(known), (0, 25))

    def test_families(self):
        """A family's `board` and `guild` sum its rows up, null with none."""
        for key, f in self.doc['families'].items():
            ms = [b for b in self.rows.values() if b['family'] == key]
            bs = [b['board'] for b in ms if b.get('board')]
            with self.subTest(family=key):
                self.assertEqual(f['board'] is None, not bs)
                self.assertEqual(f['guild'] is None, not any(b.get('guild') for b in ms))
                if bs:
                    self.assertEqual((f['board']['board'], f['board']['of']), (len(bs), f['contracts']))
                    self.assertEqual(f['board']['only_board'], sum(1 for x in bs if not x['mobiglas']))
                    self.assertIn('Nyx', f['systems'])

    def test_pinned(self):
        """Read from the records by hand (T1071, build 5.0.205.33738): Eckhart's "Put a Stop to" at medium sites
        (EckhartSecurity_CareerBoard, the Regional handler: Sector, hidden in the mobiGlas; required hostility Hostile;
        GuildRepReward_Medium 150, FactionRepReward_Medium 175), and Shubin's system-wide ice order (not hidden in the
        mobiGlas, the delivery's Hostile sites excluded)."""
        b = self.rows['CB_MG_R_Eckhart_KillHVT_M']
        self.assertEqual(b['board'], {'kind': 'career', 'guild': 'mercenary-guild', 'reach': 'region', 'mobiglas': False,
                                      'people': ['outlaws'], 'size': ['Medium'], 'where': 'indoors'})
        self.assertEqual((b['guild']['rep'], b['rep'], b['system']), (150, 175, 'Nyx'))
        s = self.rows['CB_URW_S_Shubin_RG_SMine_Nyx_MediumQuantity_Ice_Hub']['board']
        self.assertEqual((s['reach'], s['mobiglas'], s['people']), ('system', True, ['not outlaws']))
        self.assertEqual(self.guilds['mercenary-guild']['from'], [0, 650, 1550, 2600, 3750, 5050])

    def test_reader(self):
        """The builder on invented records: a notice board has no guild; a required and an excluded faction filter read
        apart; a drop-off's filter counts only when the job picks no other site; the highest asked guild rank wins; a
        contract off every board with a guild reward has a `guild` and no `board`."""
        br = import_generator()
        r = object.__new__(br.BoardReader)
        r.by_company, r.keys, r.no_company = {'F.A': 'g'}, {'G.X': 'g'}, set()
        r.where = [(re.compile('_Racks_'), 'indoors')]

        class Brief:
            def rank_step(self, scope, rec):
                return {'S.2': 2, 'S.4': 4}.get(rec)

            def rep_amount(self, rec):
                return {'R.M': 150}.get(rec)

            def paid(self, c, _t):
                return [(x, 'Completed') for x in c.get('paid') or []], 0
        r.br = Brief()

        def spot(name, kind, hostility, sizes=()):
            return (name, {'value': {'_type': 'MissionPropertyValue_ScopedLocation',
                                     'factionFilter': {'_type': 'LocationCondition_%sFactionHostility' % kind,
                                                       'hostility': hostility},
                                     'locationSizeFilter': {'_type': 'LocationCondition_RequiredLocationSizes',
                                                            'locationSizes': ['Z.' + x for x in sizes]}}})

        def need(rec):
            return {'_type': 'ContractPrerequisite_Reputation', 'scope': br.GUILD_SCOPE, 'factionReputation': 'G.X',
                    'minStanding': rec}
        h = {'factionReputation': 'F.A', 'localGeneratorParams': {'scope': 'Sector'},
             'defaultAvailability': {'missionBoardAvailability': 'Career', 'hideInMobiGlas': True,
                                     'prerequisites': [need('S.2')]}}
        pay = {'contractResultReputationAmounts': {'reputationScope': br.GUILD_SCOPE, 'factionReputation': 'G.X',
                                                   'reward': 'R.M'}}
        props = dict([spot('missionlocation_bp', 'Required', 'Hostile', ['Medium']),
                      spot('dropofflocation_bp', 'Excluded', 'Hostile')])
        board, guild = r.read(h, {'additionalPrerequisites': [need('S.4')], 'paid': [pay]}, props, 'Attack_Racks_01')
        self.assertEqual(board, {'kind': 'career', 'guild': 'g', 'reach': 'region', 'mobiglas': False,
                                 'people': ['outlaws'], 'size': ['Medium'], 'where': 'indoors'})
        self.assertEqual(guild, {'key': 'g', 'rank': 4, 'rep': 150})
        n = {'localGeneratorParams': {'scope': 'Cluster'}, 'defaultAvailability': {'missionBoardAvailability': 'Notice'}}
        board, guild = r.read(n, {}, dict([spot('dropofflocation_bp', 'Excluded', 'Hostile')]), None)
        self.assertEqual((board['kind'], board['guild'], board['mobiglas'], board['people'], board['where'], guild),
                         ('notice', None, True, ['not outlaws'], None, None))
        board, guild = r.read({'defaultAvailability': {'missionBoardAvailability': 'None'}}, {'paid': [pay]}, {}, None)
        self.assertEqual((board, guild), (None, {'key': 'g', 'rank': None, 'rep': 150}))
        self.assertFalse(r.no_company)
        r.read(dict(h, factionReputation='F.B'), {}, {}, None)
        self.assertEqual(r.no_company, {'B'})

class Sites(unittest.TestCase):
    """Stage FW2b: the sites on-foot contracts can pick, each contract's
    list and each family's summary, against briefs.hand.json and records dumped apart from the builder."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('briefs.json')
        cls.hand = load('briefs.hand.json')
        cls.sites, cls.rows, cls.fams = cls.doc['sites'], cls.doc['contracts'], cls.doc['families']

    def test_up_r51_counts(self):
        """On this build: 219 sites (38 with an interior tag and own people, 161 with own people and no such tag,
        20 with none: rulings U47 and U49), 138 contracts searched, 32 with no list, 21 with one site, 56 with 10 to
        49 (U48's union); the faction records read (stage FW2b's first step: Faction.defaultReaction, 92 records, 17
        Hostile); U49's new counts."""
        r = self.doc['_meta']['read']
        if self.doc['_meta']['build'] != BUILD[0]:
            self.skipTest('another build')
        self.assertEqual((r['sites'], r['sites_interior_own'], r['sites_own_no_interior'], r['sites_no_own']),
                         (219, 38, 161, 20))
        self.assertEqual((r['site_contracts'], r['no_site_list'], r['site_lists']), (138, 32, {'1': 21, '2': 4, '3': 1,
                                                                                        '4-9': 23, '10-49': 56,
                                                                                        '50+': 1}))
        self.assertEqual((r['sites_indoors'], r['site_slots_no_search'], r['site_search_partial'],
                          r['site_no_mission_location']), (41, 9, 0, 3))   # 38 by type tag, 3 by hand (T468)
        self.assertEqual((r['sites_mixed'], r['sites_open'], r['sites_hand']), (40, 131, 174))   # T988: SiteEntries
        self.assertEqual(r['sites_by_interior_tag'], {'Bunker': 20, 'DrugBunker': 9, 'Cave': 0, 'Station': 0,
                                                      'DistributionCentres/Sublocations/Interior_SurfaceRooms': 13,
                                                      'RockcrackerDungeon/Sublocations': 5})
        self.assertEqual((r['factions'], r['factions_hostile']), (92, 17))
        self.assertEqual(len(self.sites), r['sites'])
        for k in ('site_contracts', 'no_site_list', 'site_lists', 'factions', 'factions_hostile', 'sites',
                  'sites_interior_own', 'sites_own_no_interior', 'sites_no_own', 'sites_indoors', 'sites_mixed',
                  'sites_open', 'sites_hand', 'sites_by_interior_tag', 'site_slots_no_search', 'site_search_partial', 'site_no_mission_location'):
            self.assertIn(k, self.hand['expect']['counts'])           # held by --check, not only here

    def test_rows(self):
        """Each site row in section 5.3.7's shape; `where` from a type tag of interior_tags or a hand entry; `own`
        sums its factions to its groups; nothing says allies."""
        br = import_generator()
        interior = self.hand['interior_tags']
        self.assertTrue(interior)
        for key, s in self.sites.items():
            with self.subTest(site=key):
                self.assertEqual(set(s), SITE_KEYS)
                self.assertIn(s['setting'], ('surface', 'space', None))
                self.assertEqual(s['types'], sorted(s['types']))
                self.assertEqual((s['where'], s['where_src']),
                                 br.site_where(s['types'], interior, self.hand['sites'], key))
                own = s['own']
                if own is not None:
                    self.assertEqual(set(own), {'groups', 'factions', 'not_hostile'})
                    self.assertEqual(sum(own['factions'].values()), own['groups'])
                    self.assertIn(own['not_hostile'], (True, False, None))
        self.assertNotIn('allies', json.dumps(self.sites).lower())

    def test_open_only_from_a_hand_entry_with_its_src(self):
        """Every hand entry carries a non-empty src and one of the three words; no site is "open" or
        "mixed" unless a hand entry with a src matches its key. An entry without a src stops the run."""
        br = import_generator()
        for e in self.hand['sites']:
            with self.subTest(entry=e):
                self.assertTrue(str(e.get('src') or '').strip())
                self.assertIn(e['where'], ('open', 'indoors', 'mixed'))
        for key, s in self.sites.items():
            if s['where'] in ('open', 'mixed'):
                self.assertEqual(s['where_src'], 'hand')
                self.assertTrue(any(re.search(e['match'], key) and e['src'].strip() for e in self.hand['sites']))
        for bad in ({'match': '^X', 'where': 'open', 'src': ''}, {'match': '^X', 'where': 'open'},
                    {'match': '^X', 'where': 'outdoors', 'src': 'a page'}):
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                br.hand_where([bad], 'X_site')

    def test_hand_entry_wins_over_the_type_tag(self):
        """An invented site with an interior tag and a hand entry "open" comes out "open" from the hand entry; the
        tag alone gives indoors; "surface" or no interior tag gives null, never open."""
        br = import_generator()
        hand = [{'match': '^Invented_Site_', 'where': 'open', 'src': 'an invented source for the test'}]
        self.assertEqual(br.site_where(['Bunker', 'Outpost'], ['Bunker'], hand, 'Invented_Site_001'), ('open', 'hand'))
        self.assertEqual(br.site_where(['Bunker', 'Outpost'], ['Bunker'], hand, 'Other_Site'), ('indoors', 'type tag'))
        self.assertEqual(br.site_where(['Bunker/Small'], ['Bunker'], [], 'Other_Site'), ('indoors', 'type tag'))
        self.assertEqual(br.site_where(['Outpost', 'BunkerLike'], ['Bunker'], [], 'Other_Site'), (None, None))
        surface = [k for k, s in self.sites.items() if s['setting'] == 'surface' and s['where'] is None]
        self.assertTrue(surface)                     # surface sites with no interior tag and no hand entry: null

    def test_three_words(self):
        """MX-R1 (T468 stage MIX): a hand entry's `where` is "open", "indoors" or "mixed", each returned with its
        src; any other word ("both", "partly", "Mixed", an empty one) stops the run with a message naming the three."""
        br = import_generator()
        self.assertEqual(br.SITE_WORDS, ('open', 'indoors', 'mixed'))
        for word in ('open', 'indoors', 'mixed'):
            with self.subTest(word=word):
                hand = [{'match': '^Invented_', 'where': word, 'src': 'an invented source for the test'}]
                self.assertEqual(br.hand_where(hand, 'Invented_Site_001'), (word, 'an invented source for the test'))
                self.assertIsNone(br.hand_where(hand, 'Other_Site'))
        for word in ('both', 'partly', 'Mixed', ''):
            with self.subTest(word=word), self.assertRaises(SystemExit) as stop:
                br.hand_where([{'match': '^Invented_', 'where': word, 'src': 'a page'}], 'Invented_Site_001')
            self.assertIn('a `where` of "open", "indoors" or "mixed" and a non-empty `src`', str(stop.exception.code))

    def test_mixed_from_a_hand_entry_wins_over_the_type_tag(self):
        """MX-R1: a hand entry "mixed" gives ("mixed", "hand"), also for a site with an interior tag; the first
        entry that matches wins."""
        br = import_generator()
        hand = [{'match': '^Invented_Site_', 'where': 'mixed', 'src': 'an invented source for the test'},
                {'match': '^Invented_', 'where': 'open', 'src': 'another invented source'}]
        self.assertEqual(br.site_where(['Outpost'], ['Bunker'], hand, 'Invented_Site_001'), ('mixed', 'hand'))
        self.assertEqual(br.site_where(['Bunker', 'Outpost'], ['Bunker'], hand, 'Invented_Site_001'), ('mixed', 'hand'))
        self.assertEqual(br.site_where(['Bunker/Small'], ['Bunker'], hand, 'Invented_Site_001'), ('mixed', 'hand'))
        self.assertEqual(br.site_where(['Bunker'], ['Bunker'], hand, 'Invented_Other'), ('open', 'hand'))
        self.assertEqual(br.site_where(['Bunker'], ['Bunker'], hand, 'Other_Site'), ('indoors', 'type tag'))

    def test_counts_over_an_invented_table(self):
        """MX-R2: over an invented table with all three words, a family's `site.mixed` counts the different sites
        of its on-foot rows' lists that read "mixed" (beside indoors and open; a null word counts in `sites` only),
        and `_meta.read.sites_mixed` the sites that do."""
        br = import_generator()

        def site(where, nh=None):
            return {'where': where, 'where_src': None if where is None else ('type tag' if where == 'indoors' else 'hand'),
                    'types': [], 'own': None if nh is None else {'groups': 1, 'factions': {'A': 1}, 'not_hostile': nh}}
        sites = {'I1': site('indoors', False), 'I2': site('indoors'), 'M1': site('mixed', True), 'M2': site('mixed'),
                 'M3': site('mixed'), 'O1': site('open', True), 'N1': site(None)}
        members = [{'_foot': True, 'sites': ['I1', 'M1', 'O1']}, {'_foot': True, 'sites': ['M1', 'M2', 'N1']},
                   {'_foot': True, 'sites': None}, {'_foot': False, 'sites': ['M3', 'I2']}]
        self.assertEqual(br.family_site(members, sites),
                         {'sites': 5, 'indoors': 1, 'mixed': 2, 'open': 1, 'own_not_hostile': 2, 'no_list': 1})
        self.assertEqual(list(br.family_site(members, sites)),
                         ['sites', 'indoors', 'mixed', 'open', 'own_not_hostile', 'no_list'])
        self.assertEqual(br.family_site([{'_foot': True, 'sites': ['M2', 'M3']}], sites)['mixed'], 2)
        self.assertEqual(br.family_site([{'_foot': True, 'sites': ['I1', 'O1']}], sites)['mixed'], 0)
        self.assertIsNone(br.family_site([{'_foot': False, 'sites': ['M1']}], sites))

        class Reader:
            interior = ['Bunker']

            def counts(self):
                return {}
        got = br.site_counts(Reader(), sites)
        self.assertEqual((got['sites'], got['sites_indoors'], got['sites_mixed'], got['sites_open'], got['sites_hand']),
                         (7, 2, 3, 1, 4))

    def test_own_people_rule(self):
        """not_hostile: true when any group's faction is not Hostile by default, false when every one is, null
        when one does not resolve and none is not hostile; no group gives null own."""
        br = import_generator()
        self.assertIsNone(br.own_people([], {}))
        self.assertIs(br.own_people(['Hostile', 'Hostile'], {'A': 2})['not_hostile'], False)
        self.assertIs(br.own_people(['Hostile', 'Neutral'], {'A': 1, 'B': 1})['not_hostile'], True)
        self.assertIs(br.own_people(['Hostile', None], {'A': 1, '?': 1})['not_hostile'], None)
        self.assertIs(br.own_people([None, 'Friendly'], {'?': 1, 'C': 1})['not_hostile'], True)

    def test_tag_search(self):
        """A term matches its tag or a tag below it; every positive term, no negative one; no positive term
        answers nothing."""
        br = import_generator()
        tags = {'Missions/LocationType/Outpost/Colonial', 'Missions/Organization/Dusters'}
        self.assertTrue(br.tag_search_hits([(('Missions/LocationType/Outpost',), ())], tags))
        self.assertFalse(br.tag_search_hits([(('Missions/LocationType/Outpost',), ('Missions/Organization',))], tags))
        self.assertFalse(br.tag_search_hits([(('Missions/LocationType/Out',), ())], tags))
        self.assertFalse(br.tag_search_hits([((), ())], tags))
        self.assertTrue(br.tag_search_hits([(('X',), ()), (('Missions/Organization/Dusters',), ())], tags))

    def test_pinned_sites(self):
        """Two sites against their records, dumped with DataCore.record apart from the builder (scratch dump of
        2026-12-06, build 4.10.201.48085)."""
        if self.doc['_meta']['build'] != BUILD[0]:
            self.skipTest('another build')
        # MissionLocationTemplate.DC_Stan_Aban_S1_Dupree_ManuF_Lobby: locationData.autoSpawnSettings holds 5 groups,
        # each with factionOverride Faction.Faction_Unlawful_GenericOutlaws (Unlawful_Outlaws on 4.10), whose defaultReaction is Hostile; its
        # generalTags hold Missions/LocationType/DistributionCentres/Sublocations/Interior_SurfaceRooms/Lobby
        s = self.sites['DC_Stan_Aban_S1_Dupree_ManuF_Lobby']
        self.assertEqual(s['own'], {'groups': 5, 'factions': {'Unlawful_GenericOutlaws': 5}, 'not_hostile': False})
        self.assertEqual((s['where'], s['where_src']), ('indoors', 'type tag'))
        # MissionLocationTemplate.Outpost_Col_Bunker_Layout001_CFP: 4 groups, no factionOverride, each with
        # AI/Race/Human, an archetype and AI/Faction/CitizensForProsperity; the CQC, Soldier and Techie tags pick
        # only entity classes whose SEntityComponentHostilityParams.factionSC is
        # Faction.Faction_Reputation_Lawful_CitizensForProsperity (Neutral); the Engineer's pick none
        s = self.sites['Outpost_Col_Bunker_Layout001_CFP']
        self.assertEqual(s['own'], {'groups': 4, 'factions': {'?': 1, 'Reputation_Lawful_CitizensForProsperity': 3},
                                    'not_hostile': True})
        self.assertEqual((s['name'], s['setting']), ('Remote Outpost near ~mission(NearbyLocation)', 'surface'))

    def test_u49_pins(self):
        """Ruling U49's pins, from the Architect's read apart from the builder: only a distribution centre's
        Interior_SurfaceRooms count as indoors (U47); a contract's list is the union of its mission-location
        searches (U48)."""
        if self.doc['_meta']['build'] != BUILD[0]:
            self.skipTest('another build')
        self.assertEqual(self.hand['interior_tags'], ['Bunker', 'DrugBunker', 'Cave', 'Station',
                                                      'DistributionCentres/Sublocations/Interior_SurfaceRooms',
                                                      'RockcrackerDungeon/Sublocations'])
        s = self.sites['DC_Stan_Greycat_S1_ComplexB_Lobby']
        self.assertEqual((s['where'], s['where_src']), ('indoors', 'type tag'))
        s = self.sites['DC_Stan_SakuraSun_S1_Magnolia_RefineryWing']            # a ShippingWing until 5.0 took them out
        self.assertEqual((s['where'], s['where_src']), ('mixed', 'hand'))     # not by its tag; T468's hand entry
        self.assertIn('DistributionCentres/Sublocations/Exterior_Wings/RefineryWing', s['types'])
        s = self.sites['DC_Stan_SakuraSun_S1_Magnolia_FOB']
        self.assertEqual((s['where'], s['where_src']), ('open', 'hand'))      # not by its tag; T468's hand entry
        for name, n, member in (('CFP_Pyro_RegionD_HHXSOutpost_Sabotage-EliminateSpecific', 18,
                                 'Outpost_Col_XS_Central001_HH'),
                                ('CFP_Pyro_RegionA_H_CFPOutposts_MultiEliminateAllAndBoss', 22,
                                 'Outpost_Col_S_Pyro_CFP_mng_Pyro2_YangsPlace'),
                                ('HH_Pyro_RegionB_M_ChainElimAll_1Cluster_ElimSpec_AttackCFP', 19,
                                 'Outpost_Col_M_Pyro_CFP_frm_Pyro3_ShepherdsRest'),
                                ('HH_Pyro_RegionC_CFPXSOutposts_ChainEliminateAll', 18, None)):
            with self.subTest(contract=name):
                self.assertEqual(len(self.rows[name]['sites']), n)
                if member:
                    self.assertIn(member, self.rows[name]['sites'])

    def test_invented_contracts(self):
        """U48 on the builder's functions without the game: two searched mission-location properties, one picking
        none, give null; a contract whose only searched location property is NearbyLocation gives null; a
        mission-location property with no search adds nothing and nulls nothing; two that pick give the union."""
        br = import_generator()
        r = object.__new__(br.SiteReader)
        r.paths = {}
        r.records = {'S1': {'tags': frozenset({'A/B'})}, 'S2': {'tags': frozenset({'C'})}}

        def loc(name, *pos):
            ts = [{'positiveTags': list(pos), 'negativeTags': []}] if pos else []
            return {'missionVariableName': name, 'value': {'_type': 'MissionPropertyValue_Location',
                                                           'matchConditions': [{'tagSearch': ts}]}}
        sites, notes = r.contract_sites(br._props([loc('MissionLocation_BP', 'A'), loc('MissionLocation2_BP', 'Z')]))
        self.assertEqual((sites, notes['partial']), (None, True))
        sites, notes = r.contract_sites(br._props([loc('NearbyLocation', 'A')]))
        self.assertEqual((sites, notes['no_mission_location']), (None, True))
        sites, notes = r.contract_sites(br._props([loc('MissionLocation_BP', 'A'), loc('MissionLocation2_BP', 'C'),
                                                   loc('MissionLocationClusterClearance')]))
        self.assertEqual((sites, notes['no_search'], notes['partial']), (['S1', 'S2'], True, False))
        sites, notes = r.contract_sites(br._props([loc('Location', 'C'), loc('NearbyLocation', 'A')]))
        self.assertEqual(sites, ['S2'])

    def test_families(self):
        """A family's `site` counts the different sites of its rows' lists, and no_list every row of the family
        with a null list (brief item 4, section 5.3.7); null for a family with no contract that spawns people and
        no ships."""
        for key, f in self.fams.items():
            ms = [b for b in self.rows.values() if b['family'] == key]
            keys = sorted(set(k for b in ms for k in b['sites'] or []))
            with self.subTest(family=key):
                if f['site'] is None:
                    self.assertEqual(keys, [])
                    continue
                st = f['site']
                self.assertEqual(st['sites'], len(keys))
                self.assertEqual(st['indoors'], sum(1 for k in keys if self.sites[k]['where'] == 'indoors'))
                self.assertEqual(st['mixed'], sum(1 for k in keys if self.sites[k]['where'] == 'mixed'))
                self.assertEqual(st['open'], sum(1 for k in keys if self.sites[k]['where'] == 'open'))
                self.assertEqual(st['own_not_hostile'],
                                 sum(1 for k in keys if (self.sites[k]['own'] or {}).get('not_hostile') is True))
                self.assertEqual(st['no_list'], sum(1 for b in ms if b['sites'] is None))   # every row, sub rows too
                self.assertTrue(keys or st['no_list'])
        self.assertTrue(any(f['site'] and f['site']['no_list'] for f in self.fams.values()))


SITE_LABEL_RE = re.compile(r'^\[(?:game\]|(?:seen|told) \d{4}-\d{2}-\d{2}\]|ref [^\]]+\])')   # an entry's first label
SITE_ENTRY_KEYS = {'match', 'where', 'src', 'n'}
SITE_COUNTS = {'sites_open': 131, 'sites_mixed': 40, 'sites_hand': 174, 'sites_indoors': 41}   # on BUILD (T988)


class SiteEntries(unittest.TestCase):
    """T468 (the plan's OS-R1 to OS-R4 and OS-R6): the hand file's `sites` entries, each
    reading a class of sites "open", "mixed" or "indoors" from the place's containers in the level data
    (reference/site_places.py), checked over the real hand file and briefs.json's sites. A hand entry wins over the
    interior type tag, so a pattern one token too short reads a tagged bunker "open": these tests are what stop it."""

    @classmethod
    def setUpClass(cls):
        cls.hand = load('briefs.hand.json')
        cls.doc = load('briefs.json')
        cls.sites = cls.doc['sites']

    def matched(self, e):
        return [k for k in self.sites if re.search(e['match'], k)]

    def test_os_r1_shape(self):
        """OS-R1: every entry is an object of exactly `match`, `where`, `src` and a whole `n` of at least 1;
        `match` is closed (starts with ^, ends with an unescaped $) and compiles; `where` is one of the three
        words; `src` starts with a label ([game], [seen <date>], [told <date>], [ref <source>]); the builder's
        hand_where accepts it."""
        br = import_generator()
        self.assertTrue(self.hand['sites'])
        for i, e in enumerate(self.hand['sites']):
            with self.subTest(entry=i):
                self.assertIsInstance(e, dict)
                self.assertEqual(set(e), SITE_ENTRY_KEYS)
                self.assertTrue(type(e['n']) is int and e['n'] >= 1, 'n must be a whole number of at least 1')
                m = e['match']
                self.assertTrue(m.startswith('^') and m.endswith('$') and not m.endswith('\\$'), 'not closed: ' + m)
                re.compile(m)
                self.assertIn(e['where'], ('open', 'mixed', 'indoors'))
                self.assertRegex(e['src'], SITE_LABEL_RE)
                try:
                    br.hand_where([e], '')
                except SystemExit as stop:
                    self.fail(stop.code)

    def test_os_r2_one_entry_per_key_and_its_n(self):
        """OS-R2: no site key is matched by two entries, and each entry matches exactly its `n` keys (the reader
        ignores `n`; a patch that adds or renames sites fails here)."""
        by_key = defaultdict(list)
        for i, e in enumerate(self.hand['sites']):
            keys = self.matched(e)
            with self.subTest(entry=i, match=e['match']):
                self.assertEqual(len(keys), e.get('n'), 'the entry matches %d keys' % len(keys))
            for k in keys:
                by_key[k].append(i)
        self.assertEqual({k: v for k, v in by_key.items() if len(v) > 1}, {}, 'keys matched by two entries')

    def test_os_r2_order_never_matters(self):
        """OS-R2: every key's (where, where_src) is the same under 20 seeded shuffles of the list, so no word hangs
        on which entry comes first."""
        br = import_generator()
        interior = self.hand['interior_tags']

        def words(entries):
            return {k: br.site_where(s['types'], interior, entries, k) for k, s in self.sites.items()}
        base = words(self.hand['sites'])
        for seed in range(20):
            es = list(self.hand['sites'])
            random.Random(seed).shuffle(es)
            got = words(es)
            with self.subTest(seed=seed):
                self.assertEqual({k: (base[k], v) for k, v in got.items() if v != base[k]}, {})

    def test_os_r3_no_tagged_site_matched(self):
        """OS-R3: no site whose types carry an interior tag (`interior_tags`, a tag below one counting) is matched
        by an entry."""
        br = import_generator()
        interior = self.hand['interior_tags']
        tagged = [k for k, s in self.sites.items() if any(br.tag_has(s['types'], t) for t in interior)]
        self.assertTrue(tagged)
        self.assertEqual(sorted((k, e['match']) for k in tagged for e in self.hand['sites'] if re.search(e['match'], k)),
                         [])

    def test_os_r4_open_is_read_or_seen(self):
        """OS-R4: an "open" entry's src starts with [game] or [seen <date>]; [ref ...] and [told ...] may follow
        that label, never stand alone."""
        for i, e in enumerate(self.hand['sites']):
            if e.get('where') == 'open':
                with self.subTest(entry=i, match=e['match']):
                    self.assertRegex(e['src'], r'^\[(?:game\]|seen \d{4}-\d{2}-\d{2}\])')

    def test_os_r6_counts_follow_from_the_entries(self):
        """OS-R6: `_meta.read` and the hand file's `expect.counts` hold what the entries' `n` imply: sites_open,
        sites_mixed and sites_hand their sums, sites_indoors the "indoors" entries' and the tagged sites'. On BUILD
        pinned: 131, 40, 174 and 41 (3 by hand, 38 by type tag)."""
        r, want = self.doc['_meta']['read'], self.hand['expect']['counts']
        n = defaultdict(int)
        for e in self.hand['sites']:
            n[e.get('where')] += e.get('n') or 0
        tagged = sum(1 for s in self.sites.values() if s['where_src'] == 'type tag')
        implied = {'sites_open': n['open'], 'sites_mixed': n['mixed'], 'sites_hand': sum(n.values()),
                   'sites_indoors': n['indoors'] + tagged}
        self.assertEqual({k: r[k] for k in implied}, implied)
        self.assertEqual({k: want[k] for k in implied}, implied)
        if self.doc['_meta']['build'] == BUILD[0]:
            self.assertEqual(implied, SITE_COUNTS)
            self.assertEqual(tagged, 38)


class Encounters(unittest.TestCase):
    """Stage FW2c (M15; rulings U33, U36, U37): who a contract brings, as the
    records' tags, each different encounter written once in `encounters` and named by key from the rows; the ship
    classes the tags may select kept only beside `classes_src`, an unverified method for check K14."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('briefs.json')
        cls.hand = load('briefs.hand.json')
        cls.ships = load('ships.json')['ships']
        cls.rows, cls.enc = cls.doc['contracts'], cls.doc['encounters']

    # ruling U53's counts on this build, from the Architect's read apart from the builder (T394); briefs.hand.json
    # `expect` holds the same, so --check fails on another value too
    U53_COUNTS = {'encounter_ships': 836, 'encounter_people': 166, 'encounter_both': 28, 'encounter_groups': 2244,
                  'encounter_groups_more': 130, 'encounter_no_classes': 253, 'encounter_groups_null_classes': 996,
                  'encounter_groups_unresolved': 69, 'encounter_class_off_scale': 0, 'encounter_tag_sets': 596,
                  'encounter_tag_sets_no_class': 16, 'encounter_tag_sets_uncarried': 2,
                  'encounter_tag_sets_no_selecting': 0, 'encounter_vehicle_classes': 1111,
                  'encounter_people_no_most': 15, 'encounter_people_no_at_once': 14, 'encounters': 360}

    def test_up_r52_counts(self):
        """Ruling U53 on this build, over every released top-level contract as `_meta.read` counts: ship
        groups on 836 contracts, people on 166 (28 with both); of 596 different option tag sets 16 fit no class, 2 name
        a selecting tag no class carries and none is without a selecting tag (U51); 253 contracts with ship groups and
        no `classes`; 996 null groups, 69 of them with an option that does not resolve; `most` null on 15 contracts
        with people and `at_once` on 14 (U52); 360 encounters. Each is in briefs.hand.json `expect`, so --check holds
        it too, and the count FW2c had for empty lists is gone from both."""
        r = self.doc['_meta']['read']
        if self.doc['_meta']['build'] != BUILD[0]:
            self.skipTest('another build')
        exp = self.hand['expect']['counts']
        for k, want in self.U53_COUNTS.items():
            self.assertEqual(r[k], want, k)
            self.assertEqual(exp[k], want, k)                # held by --check, not only here
        self.assertEqual(r['encounters'], len(self.enc))
        self.assertNotIn('encounter_groups_no_class', r)
        self.assertNotIn('encounter_groups_no_class', exp)
        self.assertEqual(set(k for k in exp if k.startswith('encounter')), set(self.U53_COUNTS))

    def test_keys(self):
        """Ruling U36 on the committed table: every row's `encounter` is null or a key of `encounters`; every key is
        named by a row; each key is "e" and the first 10 hex digits of the SHA-1 of its own content (JSON, sorted keys,
        separators "," and ":", ensure_ascii off, UTF-8), so a hand edit shows; a sub row carries its parent's key."""
        named = set()
        for name, b in self.rows.items():
            k = b['encounter']
            self.assertTrue(k is None or k in self.enc, name)
            if k is not None:
                named.add(k)
            if 'sub_of' in b:
                self.assertEqual(k, self.rows[b['sub_of']]['encounter'])
        self.assertEqual(named, set(self.enc))
        for k, e in self.enc.items():
            text = json.dumps(e, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
            self.assertEqual(k, 'e' + hashlib.sha1(text.encode('utf-8')).hexdigest()[:10])
        self.assertTrue(len(self.enc) < sum(1 for b in self.rows.values() if b['encounter']))   # written once each

    def test_shape(self):
        """The encounter's shape on every encounter; `classes` only beside `classes_src` "tags, unverified",
        a list beside `groups` with one entry per kept group, each entry null or a sorted list of 1 to 12 different
        ships.json classes, never an empty list, and at least one a list (ruling U51); a span is [least, most]; no
        figure is 0 for a missing one; where both people figures stand, `at_once` is not above `most` (U52)."""
        scale = ['VeryEasy', 'Easy', 'Medium', 'Hard', 'VeryHard', 'Super', 'EndGame']
        for k, e in self.enc.items():
            with self.subTest(encounter=k):
                self.assertTrue(e)
                self.assertLessEqual(set(e), {'groups', 'groups_more', 'classes', 'classes_src', 'people'})
                self.assertEqual('classes' in e, 'classes_src' in e)
                self.assertEqual('groups' in e, 'groups_more' in e)
                self.assertTrue('groups' in e or 'people' in e)
                self.assertTrue('classes' not in e or 'groups' in e)
                if 'classes' in e:
                    self.assertEqual(e['classes_src'], 'tags, unverified')
                    self.assertEqual(len(e['classes']), len(e['groups']))
                    self.assertTrue(any(isinstance(c, list) for c in e['classes']))
                    for c in e['classes']:
                        self.assertNotEqual(c, [])                  # never an empty list (U51)
                        self.assertTrue(c is None or (isinstance(c, list) and 1 <= len(c) <= 12
                                                      and c == sorted(set(c)) and all(x in self.ships for x in c)), c)
                if 'groups' in e:
                    self.assertTrue(1 <= len(e['groups']) <= 6)
                    self.assertTrue(e['groups_more'] >= 0 and (e['groups_more'] == 0 or len(e['groups']) == 6))
                    for g in e['groups']:
                        self.assertEqual(set(g), {'name', 'ships', 'faction', 'class', 'skill'})
                        self.assertTrue(g['name'] is None or (isinstance(g['name'], str) and g['name']))
                        for fld in ('ships', 'skill'):
                            v = g[fld]
                            self.assertTrue(v is None or (len(v) == 2 and 0 <= v[0] <= v[1]), (fld, v))
                        self.assertTrue(g['faction'] is None or (g['faction'] and g['faction'] == sorted(set(g['faction']))))
                        self.assertTrue(g['class'] is None or (g['class'] and g['class'] == sorted(set(g['class']),
                                                                                                   key=scale.index)))
                if 'people' in e:
                    p = e['people']
                    self.assertEqual(set(p), {'groups', 'most', 'at_once', 'factions'})
                    self.assertGreaterEqual(p['groups'], 1)
                    for fld in ('most', 'at_once'):
                        self.assertTrue(p[fld] is None or (isinstance(p[fld], int) and p[fld] >= 0))
                    if p['most'] is not None and p['at_once'] is not None:
                        self.assertLessEqual(p['at_once'], p['most'])    # an option that says otherwise gives none
                    self.assertTrue(p['factions'] is None or (p['factions'] and p['factions'] == sorted(p['factions'])))

    def test_pinned_contracts(self):
        """Two contracts against my read of their records with DataCore.record in a scratch script, apart
        from the builder's encounter code (T388, 2026-12-06, build 4.10.201.48085; tag records resolved to paths).

        BountyHuntersGuild_Certification_VeryEasy: ContractGenerator.BountyHuntersGuild_KIllShip generators[0].
        contracts[0], template ContractTemplate.Bounty; the contract's MissionTargets_BP (overriding the template's)
        holds group "Target" with one slot of one option, concurrentAmount 1, tags AI/Spawning/Identifier/Target,
        AI/Faction/Criminal, AI/Ship/SpawnFlags/ArriveViaQT, AI/Ship/CombatRaiting/CombatRaiting1 (no combat class, no
        pilot skill), and group "Defenders" with no slot, left out.

        HeadHunters_ShipAmbush_Stanton_Intro: ContractGenerator.HeadHunters_ShipAmbush generators[0].contracts[0],
        template ContractTemplate.ShipAmbush, whose properties run ScoutsSpawnDescriptions_BP,
        TargetSpawnDescriptions_BP, AlliedSpawnDescriptions_BP, AcePilot_BP, each overridden by the contract:
        "Wave1" one slot of three options (concurrentAmount 1, 2, 3; each AI/Ship/CombatClass/VeryEasy,
        AI/Faction/Criminal; HumanPilot30, 20, 10); a group with an empty Name, one slot of two options (1 each,
        Criminal, HumanPilot30); "Allies" one option (1, AI/Faction/Civilians, VeryEasy); "AcePilotShip" one option
        (1, Criminal, HumanPilot100). No NPCSpawnDescriptions on either."""
        bhg = self.enc[self.rows['BountyHuntersGuild_Certification_VeryEasy']['encounter']]
        self.assertEqual(bhg['groups'], [{'name': 'Target', 'ships': [1, 1], 'faction': ['Criminal'], 'class': None,
                                          'skill': None}])
        self.assertEqual(bhg['groups_more'], 0)
        self.assertNotIn('people', bhg)
        hh = self.enc[self.rows['HeadHunters_ShipAmbush_Stanton_Intro']['encounter']]
        self.assertEqual(hh['groups'], [
            {'name': 'Wave1', 'ships': [1, 3], 'faction': ['Criminal'], 'class': ['VeryEasy'], 'skill': [10, 30]},
            {'name': None, 'ships': [1, 1], 'faction': ['Criminal'], 'class': None, 'skill': [30, 30]},
            {'name': 'Allies', 'ships': [1, 1], 'faction': ['Civilians'], 'class': ['VeryEasy'], 'skill': None},
            {'name': 'AcePilotShip', 'ships': [1, 1], 'faction': ['Criminal'], 'class': None, 'skill': [100, 100]}])
        self.assertEqual(hh['groups_more'], 0)
        self.assertNotIn('people', hh)
        self.assertEqual(hh.get('classes_src'), 'tags, unverified')
        self.assertNotIn('classes', bhg)       # on 4.10 the Fury and three Razors; on 5.0 no class carries its tags

    def test_pinned_u53(self):
        """Ruling U53's six contracts, as the Architect read them apart from the builder (T394, 2026-12-06, build
        4.10.201.48085), value for value. CFP_Pyro_VeryEasy_RecoverCargo: its first group's option carries the spawn
        flags IgnoreCrimes and IgnoreHostility, which select nothing (U51), so it resolves to the unmanned salvage
        Cutlass. GillysPilotSchool_Mission06: one option names Ship/Model/Constellation_Andromeda, which no class
        carries, so its one group is null and there is no `classes`. FTL_RecoverItem_Space_Stanton_Intro: Ninetails
        with VeryEasy fits no class. SOO2: two null groups, three Freelancers; one people option's maxSpawns is -1.
        HH_Pyro_RegionA_M_2AsteroidBase_Criminals_EliminateBoss: an option contradicts itself (U52), both totals null.
        Vaughn_Stanton1_EliminateSpecific_Standard: options of 1 / 1 (group size -1) and 9 / 9 in threes: 10 and 10."""
        def enc(name):
            return self.enc[self.rows[name]['encounter']]
        e = enc('CFP_Pyro_VeryEasy_RecoverCargo')
        self.assertEqual(len(e['groups']), 3)
        self.assertEqual(e['classes'], [['DRAK_Cutlass_Black_Unmanned_Salvage'],
                                        ['ANVL_C8R_Pisces_PU_AI_CRIM', 'ANVL_C8X_Pisces_Expedition_PU_AI_CRIM',
                                         'ANVL_C8_Pisces_PU_AI_CRIM', 'MISC_Hull_A_PU_AI_CRIM', 'ORIG_85X_PU_AI_CRIM',
                                         'RSI_Aurora_LN_PU_AI_CRIM'], None])
        self.assertEqual(e['classes_src'], 'tags, unverified')
        e = enc('GillysPilotSchool_Mission06')       # on 4.10 its Constellation tag was on no class; 5.0 carries it
        self.assertEqual(e['classes'], [['AEGS_Gladius_AI_Super_CRIM', 'AEGS_Gladius_PU_AI_CRIM',
                                         'AEGS_Gladius_PU_AI_CRIM_IK', 'RSI_Constellation_Andromeda_GS_PU_AI_CRIM']])
        for name, group in (('FTL_RecoverItem_Space_Stanton_Intro', 'Enemy Ships'),):
            e = enc(name)
            self.assertEqual([g['name'] for g in e['groups']], [group], name)
            self.assertNotIn('classes', e, name)
            self.assertNotIn('classes_src', e, name)
        e = enc('SOO2')
        self.assertEqual(e['classes'], [None, None] + [['MISC_Freelancer_PU_AI_CRIM']] * 3)
        self.assertEqual(e['people'], {'groups': 32, 'most': None, 'at_once': 34, 'factions': ['Ninetails']})
        self.assertEqual(enc('HH_Pyro_RegionA_M_2AsteroidBase_Criminals_EliminateBoss')['people'],
                         {'groups': 11, 'most': None, 'at_once': None, 'factions': ['ContestedZone', 'Pyro_Outlaw']})
        self.assertEqual(enc('Vaughn_Stanton1_EliminateSpecific_Standard')['people'],
                         {'groups': 2, 'most': 10, 'at_once': 10, 'factions': ['PrivateSecurity']})

    # ruling U52: the contracts whose people totals go null with an option that contradicts itself (17 on 4.10; 14 on
    # 5.0, where the two MarkupWing jobs are gone and IDS_RecoverEncryptedData_Intro's options agree)
    U52_NULL = (['HH_Pyro_Region%s_M_2AsteroidBase_Criminals_EliminateBoss' % r for r in 'ABCD']
                + ['Unafilliated%s_Pyro_Region%s_H_3AsteroidBase_XenoThreat_ShipHeist' % (g, r)
                   for g in ('HH', 'CFP') for r in 'ABCD']
                + ['EckhartSecurity_DC_Stanton1_Dupree_Lobby_EliminateSpecific',
                   'EckhartSecurity_DC_Stanton1_Greycat_Lobby_EliminateSpecific'])

    def test_people_null(self):
        """Ruling U52 on this build: among the rows that are no sub row, `at_once` is null on exactly the 14
        contracts the ruling names and `most` on those and SOO2 (whose one maxSpawns of -1 is no figure); where both
        stand they are equal."""
        if self.doc['_meta']['build'] != BUILD[0]:
            self.skipTest('another build')
        people = {n: self.enc[b['encounter']]['people'] for n, b in self.rows.items()
                  if 'sub_of' not in b and b['encounter'] and 'people' in self.enc[b['encounter']]}
        self.assertEqual(sorted(n for n, p in people.items() if p['at_once'] is None), sorted(self.U52_NULL))
        self.assertEqual(sorted(n for n, p in people.items() if p['most'] is None), sorted(self.U52_NULL + ['SOO2']))
        self.assertTrue(all(p['most'] == p['at_once'] for p in people.values()
                            if p['most'] is not None and p['at_once'] is not None))

    def test_invented(self):
        """Section 5.3.8 on the builder's functions without the game: two slots whose options count 1 to 2 and 2 to
        4 give `ships` [3, 6]; a seventh group goes to `groups_more`; a group whose options select 13 classes gives
        null; an option whose only tag no class carries does not resolve; an empty group name is null; no `classes`
        without `classes_src`; people add the most of each group's options, a negative figure is null; two contracts
        with the same groups share one key and one entry; two objects under one key stop."""
        br = import_generator()

        def opt(n, *tags, neg=()):
            return {'tags': {'tags': list(tags)}, 'negativeTags': {'tags': list(neg)}, 'concurrentAmount': n}

        def group(name, *slots):
            return {'Name': name, 'ships': [{'options': list(s)} for s in slots]}

        two = group('Target', [opt(1, 'AI/Faction/Criminal', 'AI/Ship/CombatClass/Hard'),
                               opt(2, 'AI/Faction/Criminal', 'AI/Ship/CombatClass/VeryEasy',
                                   'AI/SkillDefinitions/Description/HumanPilot40')],
                    [opt(2, 'AI/Faction/Vanduul'), opt(4, 'AI/Faction/Criminal',
                                                       'AI/SkillDefinitions/Description/HumanPilot70')])
        e = br.encounter_of([{'spawnDescriptions': [two, group('Empty'), group('NoOption', [])]}], [], {})
        self.assertEqual(e, {'groups': [{'name': 'Target', 'ships': [3, 6], 'faction': ['Criminal', 'Vanduul'],
                                         'class': ['VeryEasy', 'Hard'], 'skill': [40, 70]}], 'groups_more': 0})
        self.assertIsNone(br.ship_group(group('', [opt(1, 'X')]), {})[0]['name'])     # an empty Name is null
        seven = [group('G%d' % i, [opt(1, 'X')]) for i in range(7)]
        e = br.encounter_of([{'spawnDescriptions': seven[:3]}, {'spawnDescriptions': seven[3:]}], [], {})
        self.assertEqual(([g['name'] for g in e['groups']], e['groups_more']), (['G0', 'G1', 'G2', 'G3', 'G4', 'G5'], 1))
        # the classes: the five families select nothing, negative tags exclude, more than 12 is null (ruling U51)
        veh = {'C%02d' % i: frozenset({'AI/Faction/Criminal', 'Ship/Model/M%d' % (i % 2)}) for i in range(13)}
        carried = frozenset(t for v in veh.values() for t in v)
        self.assertEqual(len(br.option_classes(('AI/Faction/Criminal', 'AI/CargoManifest/Bounty'), (), veh, carried)), 13)
        self.assertEqual(br.option_classes(('AI/Faction/Criminal',), ('Ship/Model/M0',), veh, carried),
                         ['C%02d' % i for i in range(1, 13, 2)])
        self.assertIsNone(br.option_classes(('Nothing/Carried',), (), veh, carried))

        def classes_of(opts):
            sets = [br.option_classes(p, n, veh, carried) for p, n in opts]
            names = sorted(set(c for s in sets for c in s or ()))
            return names if None not in sets and len(names) <= br.ENCOUNTER_CLASSES_MAX else None
        wide = group('Wide', [opt(1, 'AI/Faction/Criminal')])
        narrow = group('Narrow', [opt(1, 'AI/Faction/Criminal', 'Ship/Model/M1')])
        e = br.encounter_of([{'spawnDescriptions': [wide, narrow]}], [], {}, classes_of)
        self.assertEqual(e['classes'], [None, ['C%02d' % i for i in range(1, 13, 2)]])
        self.assertEqual(e['classes_src'], 'tags, unverified')
        e = br.encounter_of([{'spawnDescriptions': [wide]}], [], {}, classes_of)
        self.assertNotIn('classes', e)
        self.assertNotIn('classes_src', e)
        # people
        def npc(spawns, at_once, *tags):
            return {'autoSpawnSettings': {'maxSpawns': spawns, 'maxConcurrentSpawns': at_once,
                                          'positiveCharacterTags': {'tags': list(tags)}}}
        vals = [{'spawnDescriptions': [{'Name': 'A', 'options': [npc(3, 2, 'AI/Faction/Pyro_Outlaw', 'AI/Archetype/X')]},
                                       {'Name': 'B', 'options': [npc(1, 1, 'AI/Faction/HeadHunters'),
                                                                 npc(4, 2, 'AI/Faction/Pyro_Outlaw')]},
                                       {'Name': 'C', 'options': []}]}]
        self.assertEqual(br.encounter_of([], vals, {}), {'people': {'groups': 2, 'most': 7, 'at_once': 4,
                                                                    'factions': ['HeadHunters', 'Pyro_Outlaw']}})
        vals[0]['spawnDescriptions'][1]['options'][0]['autoSpawnSettings']['maxSpawns'] = -1
        self.assertEqual(br.encounter_of([], vals, {})['people']['most'], None)
        self.assertIsNone(br.encounter_of([{'spawnDescriptions': [group('Empty')]}], [{'spawnDescriptions': []}], {}))
        # one key for the same encounter from two contracts; two objects under one key stop the run
        encs = {}
        a = br.encounter_of([{'spawnDescriptions': [two]}], [], {})
        b = br.encounter_of([{'spawnDescriptions': [json.loads(json.dumps(two))]}], [], {})
        ka, kb = br.keep_encounter(encs, a), br.keep_encounter(encs, b)
        self.assertEqual(ka, kb)
        self.assertEqual(len(encs), 1)
        self.assertRegex(ka, r'^e[0-9a-f]{10}$')
        self.assertIsNone(br.keep_encounter(encs, None))
        with mock.patch.object(br, 'encounter_key', lambda enc: ka):
            with self.assertRaises(SystemExit):
                br.keep_encounter(encs, br.encounter_of([{'spawnDescriptions': seven}], [], {}))

    # ruling U53's invented cases: A, B, C are invented classes; F and M invented model tags; FLAG a spawn flag
    F, M, FLAG = 'Ship/Model/F', 'Ship/Model/M', 'AI/Ship/SpawnFlags/IgnoreCrimes'

    @staticmethod
    def reader(classes):
        """(the builder, an EncounterReader over `classes`, a class code to its entity tags), through a stand-in for
        the game's records: one EntityClassDefinition per class in a spaceships folder, tag names as paths."""
        br = import_generator()
        recs = [{'struct': 'EntityClassDefinition', 'file': 'libs/foundry/records/entities/spaceships/%s.xml' % k,
                 'name': 'EntityClassDefinition.' + k} for k in classes]
        dc = types.SimpleNamespace(records=recs,
                                   record=lambda r, depth: {'tags': sorted(classes[r['name'].split('.', 1)[1]])})
        return br, br.EncounterReader(types.SimpleNamespace(dc=dc), {}, set(classes))

    def assertCause(self, rd, cause):
        """The reader's counts after one option: the tag set counted under `cause` (a key of counts(), or None when
        it resolves) and under no other of the three."""
        c = rd.counts()
        self.assertEqual(c['encounter_tag_sets'], 1)
        for k in ('encounter_tag_sets_no_class', 'encounter_tag_sets_uncarried', 'encounter_tag_sets_no_selecting'):
            self.assertEqual(c[k], int(k == cause), k)

    def test_u51_case1_family_tag_carried(self):
        """U53 case 1: a carried family tag does not select: classes A {F}, B {F, flag}; the option [F, flag] gives
        [A, B] (the literal rule gave [B])."""
        br, rd = self.reader({'A': {self.F}, 'B': {self.F, self.FLAG}})
        self.assertEqual(rd.option((self.F, self.FLAG), ()), ['A', 'B'])
        self.assertEqual(br.option_classes((self.F, self.FLAG), (), rd.vehicles, rd.carried), ['A', 'B'])
        self.assertCause(rd, None)

    def test_u51_case2_family_tag_negative(self):
        """U53 case 2: a family tag among the negatives excludes nothing: class B {F, flag}; the option [F] with the
        negative [flag] gives [B]."""
        _br, rd = self.reader({'B': {self.F, self.FLAG}})
        self.assertEqual(rd.option((self.F,), (self.FLAG,)), ['B'])
        self.assertCause(rd, None)

    def test_u51_case3_uncarried(self):
        """U53 case 3: a selecting tag no class carries: class A {F}; the option [F, M] does not resolve (the review's
        rule gave [A]), counted under encounter_tag_sets_uncarried."""
        br, rd = self.reader({'A': {self.F}})
        self.assertIsNone(rd.option((self.F, self.M), ()))
        self.assertIsNone(br.option_classes((self.F, self.M), (), rd.vehicles, rd.carried))
        self.assertCause(rd, 'encounter_tag_sets_uncarried')

    def test_u51_case4_no_class(self):
        """U53 case 4: every tag carried, no class with all: classes A {F}, C {M}; the option [F, M] does not resolve,
        counted under encounter_tag_sets_no_class."""
        br, rd = self.reader({'A': {self.F}, 'C': {self.M}})
        self.assertIsNone(rd.option((self.F, self.M), ()))
        self.assertIsNone(br.option_classes((self.F, self.M), (), rd.vehicles, rd.carried))
        self.assertCause(rd, 'encounter_tag_sets_no_class')

    def test_u51_case5_no_selecting(self):
        """U53 case 5: only family tags: the option [flag] does not resolve (as landed it selected every class),
        counted under encounter_tag_sets_no_selecting."""
        br, rd = self.reader({'A': {self.F}, 'C': {self.M}})
        self.assertIsNone(rd.option((self.FLAG,), ()))
        self.assertIsNone(br.option_classes((self.FLAG,), (), rd.vehicles, rd.carried))
        self.assertCause(rd, 'encounter_tag_sets_no_selecting')

    def test_u51_case6_group_with_unresolved_option(self):
        """U53 case 6: a group of two options, one giving [A] and one that does not resolve, has the entry null, not
        [A], and is counted as unresolved; an encounter whose every group is null has neither `classes` nor
        `classes_src`. A group of more than 12 classes is null and not unresolved."""
        def group(name, *opts):
            return {'Name': name, 'ships': [{'options': [{'tags': {'tags': list(o)}, 'concurrentAmount': 1}
                                                         for o in opts]}]}
        _br, rd = self.reader({'A': {self.F}})
        mixed, good = group('Mixed', (self.F,), (self.F, self.M)), group('Good', (self.F,))
        notes = {}
        e = rd.encounter([{'spawnDescriptions': [mixed, good]}], [], notes)
        self.assertEqual(e['classes'], [None, ['A']])
        self.assertEqual(e['classes_src'], 'tags, unverified')
        self.assertEqual((notes['classes'], notes['unresolved']), ([None, ['A']], 1))
        notes = {}
        e = rd.encounter([{'spawnDescriptions': [mixed]}], [], notes)
        self.assertEqual(set(e), {'groups', 'groups_more'})
        self.assertEqual((notes['classes'], notes['unresolved']), ([None], 1))
        _br, rd = self.reader({'C%02d' % i: {self.F} for i in range(13)})
        notes = {}
        e = rd.encounter([{'spawnDescriptions': [good]}], [], notes)
        self.assertEqual(set(e), {'groups', 'groups_more'})
        self.assertEqual((notes['classes'], notes['unresolved']), ([None], 0))

    @staticmethod
    def people(*groups):
        """NPCSpawnDescriptions values of invented groups, each a list of options (maxSpawns, maxConcurrentSpawns,
        minGroupSize, maxGroupSize)."""
        return [{'spawnDescriptions': [{'Name': 'G%d' % i, 'options': [
            {'autoSpawnSettings': {'maxSpawns': a, 'maxConcurrentSpawns': b, 'minGroupSize': c, 'maxGroupSize': d,
                                   'positiveCharacterTags': {'tags': []}}} for a, b, c, d in g]}
            for i, g in enumerate(groups)]}]

    def figures(self, *groups):
        p = import_generator().people_of(self.people(*groups), {})
        return p['most'], p['at_once']

    def test_u52_case7_figures(self):
        """U53 case 7, the options that do not contradict themselves: (3, 3, 1, 3) and (2, 2, 2, 2) in two groups give
        5 and 5 (no group size multiplied in); (7, 4, 1, 1) gives 7 and 4; (-1, 1, 1, 1) leaves `most` null and
        `at_once` 1; a group of two options (2, 2, 1, 1) and (5, 5, 1, 1) counts 5."""
        self.assertEqual(self.figures([(3, 3, 1, 3)], [(2, 2, 2, 2)]), (5, 5))
        self.assertEqual(self.figures([(7, 4, 1, 1)]), (7, 4))
        self.assertEqual(self.figures([(-1, 1, 1, 1)]), (None, 1))
        self.assertEqual(self.figures([(2, 2, 1, 1), (5, 5, 1, 1)]), (5, 5))
        # minGroupSize is compared only with a figure: beside a maxSpawns of -1 it is held against at_once alone
        self.assertEqual(self.figures([(-1, 3, 2, 2)]), (None, 3))

    def test_u52_case7_contradictions(self):
        """U53 case 7, the options that contradict themselves (ruling U52 point 5): a group with (1, 2, 1, 2),
        maxConcurrentSpawns above maxSpawns, makes both totals null; a group with (1, 1, 2, 2), minGroupSize above
        both, makes both null; each beside a group that gives figures, and as one option of a group."""
        for bad in ((1, 2, 1, 2), (1, 1, 2, 2)):
            with self.subTest(option=bad):
                self.assertEqual(self.figures([bad], [(3, 3, 1, 3)]), (None, None))
                self.assertEqual(self.figures([(5, 5, 1, 1), bad]), (None, None))
        # minGroupSize above maxSpawns when maxConcurrentSpawns is not a figure (review FW2c-b-review
        # finding 1, its mutant m07): still a contradiction, both totals null.
        self.assertEqual(self.figures([(2, -1, 3, 3)]), (None, None))

    def test_props_layered(self):
        """Ruling U33: a contract's spawn properties are read through _props, the contract's override standing over
        the template's whatever the spelling, and kept in the template's order."""
        br = import_generator()

        def prop(name, group_name):
            return {'missionVariableName': name, 'value': {'_type': br.SPAWN_SHIP, 'spawnDescriptions': [
                {'Name': group_name, 'ships': [{'options': [{'tags': {'tags': []}, 'concurrentAmount': 1}]}]}]}}
        props = br._props([prop('TargetSpawnDescriptions_BP', 'T'), prop('AcePilot_BP', 'A')], [],
                          [prop('targetspawndescriptions_bp', 'Override')])
        vals = [p['value'] for p in props.values() if p['value']['_type'] == br.SPAWN_SHIP]
        self.assertEqual([g['name'] for g in br.encounter_of(vals, [], {})['groups']], ['Override', 'A'])


class Shops(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = load('shops.json')
        cls.shops = cls.doc['shops']
        places = set(v['place'] for v in load('locations.json')['locations'].values() if v.get('place'))
        cls.place_ids = places

    def test_shape(self):
        kinds = {'commodity terminal', 'item shop', 'refinery', 'rental', 'landing services', 'ship dealer', 'other'}
        for name, s in self.shops.items():
            with self.subTest(shop=name):
                self.assertTrue(name.startswith('SCShop_'))
                self.assertIn(s['kind'], kinds)
                self.assertTrue(s['name'])
                self.assertEqual(s['place'] is not None, len(s['places']) == 1)
                if s['place']:
                    self.assertEqual(s['places'], [s['place']])
                for p in s['places']:
                    self.assertIn(p, self.place_ids)
                self.assertIn(s['src'], SRC)
        c = self.doc['_meta']['counts']
        self.assertEqual(c['one_place'] + c['shared'] + c['unplaced'], len(self.shops))

    def test_names_seen_in_logs(self):
        """The nine shop names in the old logs (data/handoff/activity_survey.md) and those in the samples."""
        seen = {'SCShop_CommEx_TDD_NewBabbage', 'SCShop_Admin_lt_base_g', 'SCShop_AdminOffice_GrimHex',
                'SCShop_Levski_CargoOffice_Commodities', 'SCShop_Pyro_RestStop_Rund_Admin',
                'SCShop_ht_delta_rayari_m_store', 'SCShop_ht_delta_shubin_m_store', 'SCShop_RefineryAdmin_ORE',
                'SCShop_Refinery_Rentals'}
        seen |= set(SHOP_RE.findall(sample_text()))
        for n in sorted(seen):
            with self.subTest(shop=n):
                self.assertIn(n, self.shops)
        tdd = self.shops['SCShop_CommEx_TDD_NewBabbage']
        self.assertEqual((tdd['kind'], tdd['place']), ('commodity terminal', 'new-babbage'))
        ore = self.shops['SCShop_RefineryAdmin_ORE']
        self.assertEqual(ore['kind'], 'refinery')
        self.assertIsNone(ore['place'])
        self.assertIn('mic-l2', ore['places'])
        self.assertEqual(self.shops['SCShop_Refinery_Rentals']['kind'], 'rental')
        self.assertGreater(len(self.shops['SCShop_Admin_lt_base_g']['places']), 10, 'a chain template is shared')


# ====================================================================== salvage
READING_KEYS = {'kind', 'signature', 'min', 'max', 'scan_min', 'scan_max'}


class Salvage(unittest.TestCase):
    """reference/salvage.json: its shape on any build, and the
    figures of build 4.10.201.48085 ("Done when" 2), which skip on another."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('salvage.json')
        cls.ore_spots = load('ores.json')['spots']
        m = cls.doc['_meta']
        cls.this_build = (m['build'], m['change']) == BUILD

    def check_readings(self, rows):
        self.assertTrue(rows)
        for r in rows:
            self.assertIn(r['kind'], ('derelict', 'hull piece', 'scrap'))
            self.assertTrue(READING_KEYS <= set(r))
            self.assertTrue(isinstance(r['signature'], int) and r['signature'] > 0)
            self.assertLessEqual(1, r['min'])
            self.assertLessEqual(r['min'], r['max'])
            self.assertEqual((r['scan_min'], r['scan_max']), (r['signature'] * r['min'], r['signature'] * r['max']))
            if r['kind'] == 'derelict':
                self.assertEqual((r['min'], r['max']), (1, 1))
                self.assertIn(r['piece'], self.doc['pieces'])
                self.assertEqual(r['name'], self.doc['pieces'][r['piece']]['name'])
        keys = [(r['scan_min'], r['scan_max'], r['kind'], r.get('name') or '') for r in rows]
        self.assertEqual(keys, sorted(keys), 'sorted by scan_min, scan_max, kind, name (numbers, not text)')

    def test_shape(self):
        d = self.doc
        self.assertEqual(set(d), {'_meta', 'pieces', 'clusters', 'spots', 'any', 'others'})
        for k, p in d['pieces'].items():
            with self.subTest(piece=k):
                self.assertIn(p['kind'], ('derelict', 'hull piece', 'scrap'))
                self.assertTrue(isinstance(p['signature'], int) and p['signature'] > 0)
                self.assertEqual(p['src'], 'game')
                self.assertEqual(p['name'] is not None, p['kind'] == 'derelict')
        for sid, s in d['spots'].items():
            with self.subTest(spot=sid):
                self.assertIn(sid, self.ore_spots)
                self.assertEqual(s['mixes'], self.ore_spots[sid]['mixes'])
                self.assertEqual(s['src'], self.ore_spots[sid]['src'])
                self.assertEqual(s['name'], self.ore_spots[sid]['name'])
                self.check_readings(s['readings'])
        self.check_readings(d['any']['readings'])
        for k, c in d['clusters'].items():
            self.assertEqual(c['sizes'], sorted(c['sizes']))
            self.assertIn('clustering', c)
        m = d['_meta']
        self.assertEqual(m['counts']['pieces'], len(d['pieces']))
        self.assertEqual(m['counts']['spots'], len(d['spots']))

    def test_lone_rows_follow_the_chance_of_clustering(self):
        """A hull piece whose cluster preset is under 100 has its row at 1 (the one test is
        "under 100"): the `any` list holds a hull piece at 1 exactly when some hull cluster is."""
        d = self.doc
        hull_presets = [k for k in d['clusters'] if k.startswith('Salvage_Cluster_')]
        lone = any(d['clusters'][k]['clustering'] < 100 for k in hull_presets)
        rows = [(r['min'], r['max']) for r in d['any']['readings'] if r['kind'] == 'hull piece']
        self.assertEqual((1, 1) in rows, lone)

    def test_this_build(self):
        if not self.this_build:
            self.skipTest('the figures are of build %s' % BUILD[0])
        d = self.doc
        self.assertEqual(len(d['spots']), 56)
        self.assertEqual(d['_meta']['unknown_groups'], [])
        self.assertEqual(d['_meta']['counts'], {'pieces': 25, 'presets': 22, 'spots': 56, 'no_signature': 0})
        sigs = set()
        for sid, s in d['spots'].items():
            with self.subTest(spot=sid):
                hull = {(r['min'], r['max']) for r in s['readings'] if r['kind'] == 'hull piece'}
                self.assertEqual(hull, {(1, 1), (2, 2), (3, 3)})
                sigs |= {r['signature'] for r in s['readings'] if r['kind'] == 'derelict'}
                self.assertEqual(len([r for r in s['readings'] if r['kind'] == 'scrap']), 1)
        any_der = {r['signature'] for r in d['any']['readings'] if r['kind'] == 'derelict'}
        self.assertEqual(any_der, {1700, 1850, 2000, 2400, 3000})
        self.assertLessEqual(sigs, any_der)
        scrap = {sid: [(r['min'], r['max']) for r in s['readings'] if r['kind'] == 'scrap'][0]
                 for sid, s in d['spots'].items()}
        self.assertEqual(scrap['arc-l4-field'], (3, 15))
        self.assertEqual(scrap['pyr1-l1-field'], (5, 15))
        hull_cl = {k: c['clustering'] for k, c in d['clusters'].items() if k.startswith('Salvage_Cluster_')}
        self.assertEqual(len(hull_cl), 9)
        self.assertTrue(all(0.1 <= v <= 0.8 for v in hull_cl.values()), hull_cl)
        self.assertEqual({k: c['clustering'] for k, c in d['clusters'].items() if k.startswith('SalvageScrap')},
                         {'SalvageScrap': 100.0, 'SalvageScrap_Pyro': 100.0})
        self.assertEqual(d['others']['cargo_container'], {'signature': 1700, 'classes': 1357, 'src': 'game'})
        self.assertEqual([(r['scan_min'], r['kind'], r.get('name')) for r in d['any']['readings']],
                         [(1700, 'derelict', 'Avenger Titan'), (1850, 'derelict', 'Ares Inferno'),
                          (2000, 'derelict', 'Redeemer'), (2000, 'hull piece', None), (2400, 'derelict', 'C2'),
                          (3000, 'derelict', '890'), (4000, 'hull piece', None), (6000, 'hull piece', None),
                          (6000, 'scrap', None)])
        # 30 since T655: the seven spots of the breaker stations' own slots have no salvage group; 31 since
        # T1067: nor has Nyx I, whose planet file lists its ores
        self.assertEqual(len([s for s in self.ore_spots if s not in d['spots']]), 31)


class _FakeDC:
    """Just enough of the generator's DataCore for build_salvage: records and slot 4."""

    def __init__(self, sigs, files=()):
        self.sigs = sigs
        self.records = [{'name': n, 'struct': 'EntityClassDefinition', 'file': f} for n, f in files]

    def record(self, name, depth=8):
        v = self.sigs.get(name)
        if v is None:
            return {'Components': []}
        return {'Components': [{'_type': 'SSCSignatureSystemParams', 'radarProperties': {
            'baseSignatureParams': {'signatures': [0.0, 0.0, 0.0, 0.0, float(v), 0.0, 0.0, 0.0]}}}]}


class PlanetOrder(unittest.TestCase):
    """build_reference's orbit order (stage PG; the lead's ruling of Dec 5): the number in the planet's
    star-map record, refused when it disagrees with the distances of the planets around the star."""

    def row(self, name, code, dist, around=True):
        return {'name': name, 'code': code, 'around_star': around, 'dist': dist}

    def test_by_the_record_number_not_by_name_or_by_input_order(self):
        br = import_generator()
        rows = [self.row('Zed', 'Sol3', 30.0), self.row('Alpha', 'Sol1', 10.0), self.row('Mid', 'Sol2', 20.0)]
        self.assertEqual(br.planet_order(rows), ['Alpha', 'Mid', 'Zed'])
        rows = [self.row('Alpha', 'Sol3', 30.0), self.row('Zed', 'Sol1', 10.0)]
        self.assertEqual(br.planet_order(rows), ['Zed', 'Alpha'])
        self.assertEqual(br.planet_order([self.row('B', 'Sol10', 100.0), self.row('A', 'Sol9', 90.0)]), ['A', 'B'],
                         'numbers, not text')
        self.assertEqual(br.planet_order([]), [])

    def test_a_planet_around_another_planet_is_not_compared(self):
        """Pyro4 (Pyro IV) has parent Pyro5 (Pyro V) and lies farther from the star (43.23 to 42.94
        million km): it keeps its number's place."""
        br = import_generator()
        rows = [self.row('Pyro V', 'Pyro5', 42.94e9), self.row('Pyro IV', 'Pyro4', 43.23e9, around=False),
                self.row('Bloom', 'Pyro3', 17.80e9), self.row('Terminus', 'Pyro6', 68.3e9)]
        self.assertEqual(br.planet_order(rows), ['Bloom', 'Pyro IV', 'Pyro V', 'Terminus'])
        self.assertEqual(br.planet_order([dict(r, dist=None) if not r['around_star'] else r for r in rows]),
                         ['Bloom', 'Pyro IV', 'Pyro V', 'Terminus'], 'no position needed for it')

    def test_refused(self):
        br = import_generator()
        cases = {'disagrees with the distances': [self.row('A', 'Sol1', 20.0), self.row('B', 'Sol2', 10.0)],
                 'carries no number': [self.row('A', 'SolPrime', 1.0)],
                 'share a number': [self.row('A', 'Sol1', 1.0), self.row('B', 'Moon1', 2.0)],
                 'has no position': [self.row('A', 'Sol1', None)]}
        for words, rows in cases.items():
            with self.subTest(words), self.assertRaises(br.PlanetOrderError) as cm:
                br.planet_order(rows)
            self.assertIn(words, str(cm.exception))
        self.assertTrue(issubclass(br.PlanetOrderError, ValueError))

    def test_the_moons_by_their_record_letter(self):
        """The lead's ruling of Dec 5: a planet's moons in orbit order, by the letter in the record (Pyro5a
        .. Pyro5f), refused when it disagrees with their distances from the planet."""
        br = import_generator()
        rows = [{'name': n, 'code': c, 'dist': d} for n, c, d in (
            ('Vuur', 'Pyro5f', 176e6), ('Adir', 'Pyro5c', 101e6), ('Ignis', 'Pyro5a', 55e6), ('Fuego', 'Pyro5e', 149e6),
            ('Vatra', 'Pyro5b', 74e6), ('Fairo', 'Pyro5d', 126e6))]
        self.assertEqual(br.moon_order(rows), ['Ignis', 'Vatra', 'Adir', 'Fairo', 'Fuego', 'Vuur'])
        self.assertEqual(br.moon_order([]), [])
        cases = {'disagree with their distances': [{'name': 'A', 'code': 'Sol1a', 'dist': 2.0},
                                                   {'name': 'B', 'code': 'Sol1b', 'dist': 1.0}],
                 'carries no letter': [{'name': 'A', 'code': 'Sol1', 'dist': 1.0}],
                 'share a letter': [{'name': 'A', 'code': 'Sol1a', 'dist': 1.0}, {'name': 'B', 'code': 'Sol2a', 'dist': 2.0}],
                 'has no position': [{'name': 'A', 'code': 'Sol1a', 'dist': None}]}
        for words, rows in cases.items():
            with self.subTest(words), self.assertRaises(br.PlanetOrderError) as cm:
                br.moon_order(rows)
            self.assertIn(words, str(cm.exception))

    def test_build_systems_decides_which_planets_circle_the_star(self):
        """U10 (review T339): only a planet whose record's parent is the star is compared with the
        distances. Sat (Sol3) circles Outer (Sol2), nearer the star than Outer: compared, it would break
        the order."""
        br = import_generator()

        class Locs:
            smo = {'Sol1': {'name': 'Inner', 'parent': 'SolStar'}, 'Sol2': {'name': 'Outer', 'parent': 'SolStar'},
                   'Sol3': {'name': 'Sat', 'parent': 'Sol2'}}
            places = {'SolStar': {'pos': [0, 0, 0]}, 'Sol1': {'pos': [3, 4, 0]}, 'Sol2': {'pos': [0, 9, 0]},
                      'Sol3': {'pos': [0, 6, 0]}}

            def planet_named(self, name, system):
                return {'Inner': 'Sol1', 'Outer': 'Sol2', 'Sat': 'Sol3'}.get(name)
        spots = {k: {'system': 'Sol', 'planet': v, 'kind': 'planet', 'name': v} for k, v in
                 (('a', 'Inner'), ('b', 'Outer'), ('c', 'Sat'))}
        with mock.patch.object(br, 'STAR_SYSTEM', {'SolStar': 'Sol'}):
            self.assertEqual(br.build_systems(Locs(), spots), {'Sol': {'planets': ['Inner', 'Outer', 'Sat'], 'moons': {}}})
            Locs.smo['Sol3'] = {'name': 'Sat', 'parent': 'SolStar'}
            with self.assertRaisesRegex(br.PlanetOrderError, 'disagrees with the distances'):
                br.build_systems(Locs(), spots)

    def test_the_run_ends_and_writes_nothing_when_an_order_cannot_be_read(self):
        """U9 (review T339): main() exits with the reason, and no table is written, when build_systems
        refuses."""
        br = import_generator()
        game = mock.MagicMock()
        game.dc.records = []
        locs = mock.MagicMock()
        locs.build.return_value = ({}, [], {})
        spots = {'s': {'name': 'S', 'kind': 'planet', 'body': 'S', 'planet': 'S', 'system': 'Sol'}}
        patches = {'Game': mock.Mock(return_value=game), 'walk_hierarchy': mock.Mock(return_value=[]),
                   'find_provider_presets': mock.Mock(return_value={}), 'Locations': mock.Mock(return_value=locs),
                   'build_ores': mock.Mock(return_value=(None, {}, {}, {}, {}, [], {'clustering': {}})),
                   'load_hand': mock.Mock(return_value={}), 'build_resources': mock.Mock(return_value={}),
                   'meta': mock.Mock(side_effect=lambda g, n, e: dict(e)),
                   'assemble_ores': mock.Mock(return_value=({}, spots)),
                   'build_systems': mock.Mock(side_effect=br.PlanetOrderError('the numbering disagrees')),
                   'build_surface': mock.Mock(return_value=({}, [], {}, {})),
                   'write_outputs': mock.Mock()}
        with mock.patch.multiple(br, **patches), mock.patch('builtins.print'):
            for argv in ([], ['--check']):
                with self.subTest(argv=argv), self.assertRaises(SystemExit) as cm:
                    br.main(['--p4k', str(Path(__file__))] + argv)
                self.assertIn("orbit order: the numbering disagrees", str(cm.exception.code))
            patches['write_outputs'].assert_not_called()
            self.assertEqual(patches['build_systems'].call_count, 2)

    def test_build_systems(self):
        """Every system a spot is in, its planets those the spots name, in order; a planet that is not
        one Planet record of its system is refused."""
        br = import_generator()

        class Locs:
            smo = {'Sol1': {'name': 'Inner', 'parent': 'SolStar'}, 'Sol2': {'name': 'Outer', 'parent': 'SolStar'},
                   'Sol3': {'name': 'Unused', 'parent': 'SolStar'}}
            places = {'SolStar': {'pos': [0, 0, 0]}, 'Sol1': {'pos': [3, 4, 0]}, 'Sol2': {'pos': [0, 9, 0]},
                      'Sol2a': {'pos': [0, 10, 0]}, 'Sol2b': {'pos': [0, 12, 0]}}

            def planet_named(self, name, system):
                return {'Inner': 'Sol1', 'Outer': 'Sol2'}.get(name) if system == 'Sol' else None

            def moon_named(self, name, planet_code):
                return {('Near', 'Sol2'): 'Sol2a', ('Afar', 'Sol2'): 'Sol2b'}.get((name, planet_code))
        spots = {'a': {'system': 'Sol', 'planet': 'Outer'}, 'b': {'system': 'Sol', 'planet': 'Inner'},
                 'c': {'system': 'Sol', 'planet': None}, 'd': {'system': 'Far', 'planet': None},
                 'e': {'system': 'Sol', 'planet': 'Outer'},
                 'm1': {'system': 'Sol', 'planet': 'Outer', 'kind': 'moon', 'name': 'Afar'},
                 'm2': {'system': 'Sol', 'planet': 'Outer', 'kind': 'moon', 'name': 'Near'}}
        with mock.patch.object(br, 'STAR_SYSTEM', {'SolStar': 'Sol', 'FarStar': 'Far'}):
            self.assertEqual(br.build_systems(Locs(), spots), {
                'Far': {'planets': [], 'moons': {}},
                'Sol': {'planets': ['Inner', 'Outer'], 'moons': {'Outer': ['Near', 'Afar']}}})
            Locs.places['Sol2b'] = {'pos': [0, 9.5, 0]}
            with self.assertRaisesRegex(br.PlanetOrderError, 'disagree with their distances'):
                br.build_systems(Locs(), spots)
            Locs.places['Sol2b'] = {'pos': [0, 12, 0]}
            spots['m3'] = {'system': 'Sol', 'planet': 'Inner', 'kind': 'moon', 'name': 'Near'}
            with self.assertRaisesRegex(br.PlanetOrderError, "moon 'Near' is not one star-map record of Inner"):
                br.build_systems(Locs(), spots)
            del spots['m3']
            Locs.places['Sol2'] = {'pos': [0, 1, 0]}
            with self.assertRaises(br.PlanetOrderError):
                br.build_systems(Locs(), spots)
            spots['f'] = {'system': 'Sol', 'planet': 'Nowhere'}
            with self.assertRaisesRegex(br.PlanetOrderError, 'not one star-map record'):
                br.build_systems(Locs(), spots)


class SalvageGenerator(unittest.TestCase):
    """build_salvage on made-up records: the kinds, an unknown group, the lone rows, the order."""

    def build(self, salvage, clusters, spots, sigs, files=()):
        br = import_generator()
        game = mock.Mock()
        game.dc = _FakeDC(sigs, files)
        with mock.patch('builtins.print') as p:
            out = br.build_salvage(game, salvage, clusters, spots)
        return out, p

    def test_kinds_unknown_groups_and_lone_rows(self):
        E = 'EntityClassDefinition.'
        salvage = {'P1': [('Salvage_BrokenShips_Poor', E + 'Hull_A', 'HC'),
                          ('Salvage_FreshDerelicts', E + 'SalvageableDebris_AresInferno', None),
                          ('Salvage_FreshDerelicts', E + 'Scrap_X', 'SC'),
                          ('Salvage_Mystery', E + 'Thing', None),
                          ('Salvage_BrokenShips_Elite', E + 'Hull_NoValue', 'HC')],
                   'P2': [('Salvage_FreshDerelicts', E + 'SalvageableDebris_Redeemer', None),
                          ('Salvage_BrokenShips_Normal', E + 'Hull_A', 'HC100')]}
        clusters = {'HC': {'sizes': [[2, 2]], 'clustering': 0.5}, 'HC100': {'sizes': [[3, 3]], 'clustering': 100.0},
                    'SC': {'sizes': [[3, 15], [3, 5]], 'clustering': 40.0}}
        spots = {'a': {'name': 'A', 'mixes': ['P1'], 'src': 'game'}, 'b': {'name': 'B', 'mixes': ['P2'], 'src': 'ref'},
                 'c': {'name': 'C', 'mixes': ['P9'], 'src': 'game'}}
        sigs = {E + 'Hull_A': 2000, E + 'SalvageableDebris_AresInferno': 1850, E + 'Scrap_X': 2000,
                E + 'Thing': 999, E + 'SalvageableDebris_Redeemer': 2000}
        files = [(E + 'Box1', 'libs/foundry/records/entities/scitem/carryables/tractorbeamonly/box1.xml'),
                 (E + 'Box2', 'Libs\\Foundry\\Records\\Entities\\SCItem\\Carryables\\TractorBeamOnly\\box2.xml')]
        sigs.update({E + 'Box1': 1700, E + 'Box2': 1700})
        (out, unknown, counts), printed = self.build(salvage, clusters, spots, sigs, files)
        self.assertEqual(unknown, ['Salvage_Mystery'])
        self.assertTrue(any('Salvage_Mystery' in str(c) for c in printed.call_args_list), 'an unknown group is printed')
        self.assertEqual(counts, {'pieces': 4, 'presets': 2, 'spots': 2, 'no_signature': 1})
        self.assertEqual(out['pieces']['SalvageableDebris_AresInferno']['name'], 'Ares Inferno')
        self.assertEqual(out['pieces']['Scrap_X']['kind'], 'scrap')
        self.assertNotIn('Thing', out['pieces'])
        a = [(r['kind'], r['min'], r['max'], r['scan_min']) for r in out['spots']['a']['readings']]
        # the hull piece's preset is under 100 (0.5): a row at 1; the scrap's (40) is under 100 too: its min is 1
        self.assertEqual(a, [('derelict', 1, 1, 1850), ('hull piece', 1, 1, 2000), ('scrap', 1, 15, 2000),
                             ('hull piece', 2, 2, 4000)])
        b = [(r['kind'], r.get('name'), r['min']) for r in out['spots']['b']['readings']]
        self.assertEqual(b, [('derelict', 'Redeemer', 1), ('hull piece', None, 3)], 'at 100 no lone row')
        self.assertEqual(out['spots']['b']['src'], 'ref')
        self.assertNotIn('c', out['spots'], 'a spot with no salvage is left out')
        self.assertEqual(out['others'], {'cargo_container': {'signature': 1700, 'classes': 2, 'src': 'game'}})
        self.assertEqual(sorted(out['clusters']), ['HC', 'HC100', 'SC'])
        anyr = [(r['scan_min'], r['kind']) for r in out['any']['readings']]
        self.assertEqual(anyr[:3], [(1850, 'derelict'), (2000, 'derelict'), (2000, 'hull piece')],
                         'two rows at 2,000: the derelict first (kind, then name)')

    def test_cargo_containers_of_two_values_give_no_key(self):
        E = 'EntityClassDefinition.'
        files = [(E + 'Box1', 'libs/foundry/records/entities/scitem/carryables/tractorbeamonly/a.xml'),
                 (E + 'Box2', 'libs/foundry/records/entities/scitem/carryables/tractorbeamonly/b.xml')]
        (out, _u, _c), _p = self.build({}, {}, {}, {E + 'Box1': 1700, E + 'Box2': 1800}, files)
        self.assertEqual(out['others'], {})

    def test_not_always_is_the_one_test(self):
        br = import_generator()
        for v, want in ((0.1, True), (0.8, True), (25.0, True), (99.9, True), (100.0, False), (100, False),
                        (None, False), (True, False), ('25', False)):
            with self.subTest(value=v):
                self.assertEqual(br.not_always(v), want)


# ====================================================================== prices, and staying offline
def _uex_fixture(folder):
    """A tiny made-up UEX snapshot in the API's own envelope (invented figures)."""
    prices = {'status': 'ok', 'data': [
        {'commodity_name': 'Tungsten', 'id_terminal': 7, 'price_buy': 0, 'price_sell': 3000,
         'date_modified': 1795000000},
        {'commodity_name': 'Agricium', 'id_terminal': 7, 'price_buy': 2500, 'price_sell': 0,
         'date_modified': 1795000000},
        {'commodity_name': 'Made Up Goods', 'id_terminal': 8, 'price_buy': 10, 'price_sell': 9,
         'date_modified': 'not a time'},
        {'commodity_name': 'Tungsten', 'id_terminal': 99, 'price_buy': 1, 'price_sell': 1}]}
    terms = {'status': 'ok', 'data': [
        {'id': 7, 'name': 'Admin - Test', 'type': 'commodity', 'space_station_name': 'ARC-L1 Wide Forest Station',
         'star_system_name': 'Stanton'},
        {'id': 8, 'name': 'Nowhere', 'type': 'commodity', 'city_name': 'No Such City'}, 'junk']}
    (Path(folder) / 'commodities_prices_all.json').write_text(json.dumps(prices), encoding='utf-8')
    (Path(folder) / 'terminals.json').write_text(json.dumps(terms), encoding='utf-8')


class Prices(unittest.TestCase):

    def test_prices_are_not_committed(self):
        self.assertFalse((REF / 'prices.json').exists(), 'prices.json belongs in dashboard/data/reference/')
        self.assertFalse(list(REF.glob('*uex*')) + list(REF.glob('*scmdb*')))
        ignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
        self.assertIn('dashboard/data/', ignore)

    def test_builder_offline(self):
        """The normal-run prices path (load_uex + build_prices) works with every socket refused."""
        br = import_generator()
        locs = load('locations.json')['locations']
        res = load('resources.json')['resources']
        shops = load('shops.json')['shops']

        def refuse(*a, **k):
            raise AssertionError('network use')
        with tempfile.TemporaryDirectory() as d, \
                mock.patch('socket.socket.connect', refuse), mock.patch('socket.create_connection', refuse), \
                mock.patch.object(br, '_get_json', refuse):
            _uex_fixture(d)
            snap = br.load_uex([Path(d) / 'missing', d])
            self.assertIsNotNone(snap)
            com, terms, counts = br.build_prices(locs, res, shops, snap)
        self.assertEqual(set(terms), {'7', '8'})
        self.assertEqual(terms['7']['place'], 'arc-l1')
        self.assertEqual(terms['7']['shop'], 'SCShop_Admin_lt_base_g')
        self.assertIsNone(terms['8']['place'])
        self.assertEqual(com['Tungsten']['rows'], [{'terminal': 7, 'place': 'arc-l1', 'buy': None, 'sell': 3000,
                                                    'date': '2026-11-18'}])
        self.assertIsNotNone(com['Tungsten']['resource'])
        self.assertIsNone(com['Made Up Goods']['resource'])
        self.assertIsNone(com['Made Up Goods']['rows'][0]['date'])
        self.assertEqual(counts['terminals_without_place'], 1)

    def test_prices_file_shape(self):
        if not PRICES.exists():
            self.skipTest('no prices.json (git-ignored; built when a UEX snapshot is on disk)')
        p = json.loads(PRICES.read_text(encoding='utf-8'))
        shops = load('shops.json')['shops']
        places = set(v['place'] for v in load('locations.json')['locations'].values() if v.get('place'))
        self.assertIn('why_not_in_git', p['_meta'])
        for tid, t in p['terminals'].items():
            self.assertTrue(t['place'] is None or t['place'] in places)
            self.assertTrue(t['shop'] is None or t['shop'] in shops)
            self.assertEqual(t['src'], 'ref')
        for c, e in p['commodities'].items():
            for r in e['rows']:
                self.assertIn(str(r['terminal']), p['terminals'])
                self.assertTrue(r['buy'] is not None or r['sell'] is not None)
                self.assertTrue(r['date'] is None or DATE_RE.match(r['date']))


class StaysOffline(unittest.TestCase):

    def test_import_loads_no_network_module(self):
        code = ('import sys; sys.path.insert(0, %r); import build_reference; '
                'print("urllib.request" in sys.modules, "http.client" in sys.modules)' % str(REF))
        out = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.split(), ['False', 'False'], out.stderr)

    def test_check_and_fetch_exclude_each_other(self):
        """--check, --fetch and --fetch-pay: any two together are refused."""
        br = import_generator()
        a = br.parse_args(['--check'])
        self.assertFalse(a.fetch or a.fetch_pay)
        self.assertTrue(br.parse_args(['--fetch-pay']).fetch_pay)
        for pair in (['--check', '--fetch'], ['--check', '--fetch-pay'], ['--fetch', '--fetch-pay']):
            with self.subTest(pair=pair), mock.patch('sys.stderr'), self.assertRaises(SystemExit):
                br.parse_args(pair)

    def test_only_fetch_goes_online(self):
        """In the generator's source, urlopen is reached only through _get_json and _get_scmdb;
        _get_json only from fetch_snapshots, which main calls only under `if args.fetch:`; _get_scmdb
        only from fetch_pay, which main calls only under `if args.fetch_pay:`. SCMDB's host is named
        once (SCMDB), and only fetch_pay uses that name: no other code requests SCMDB."""
        src = (REF / 'build_reference.py').read_text(encoding='utf-8')
        tree = ast.parse(src)
        calls, names = {}, {}
        guarded = {}
        for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
            for node in ast.walk(fn):
                if isinstance(node, ast.Call):
                    f = node.func
                    name = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', None)
                    calls.setdefault(name, set()).add(fn.name)
                if isinstance(node, ast.Name):
                    names.setdefault(node.id, set()).add(fn.name)
            if fn.name == 'main':
                for node in ast.walk(fn):
                    if isinstance(node, ast.If) and ast.unparse(node.test) in ('args.fetch', 'args.fetch_pay'):
                        guarded.setdefault(ast.unparse(node.test), []).extend(ast.unparse(s) for s in node.body)
        self.assertEqual(calls.get('urlopen'), {'_get_json', '_get_scmdb'})
        self.assertEqual(calls.get('_get_json'), {'fetch_snapshots'})
        self.assertEqual(calls.get('fetch_snapshots'), {'main'})
        self.assertEqual(calls.get('_get_scmdb'), {'fetch_pay'})
        self.assertEqual(calls.get('fetch_pay'), {'main'})
        self.assertIn('fetch_snapshots()', guarded.get('args.fetch', []))
        self.assertIn('return fetch_pay(args.p4k)', guarded.get('args.fetch_pay', []))
        main_src = ast.unparse(next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'main'))
        self.assertEqual(main_src.count('fetch_snapshots('), 1)
        self.assertEqual(main_src.count('fetch_pay('), 1)
        self.assertEqual(src.count('scmdb.net'), 1)
        self.assertIn("SCMDB = 'https://scmdb.net/data/'", src)
        self.assertEqual(names.get('SCMDB'), {'fetch_pay'})
        self.assertEqual(names.get('UEX'), {'fetch_snapshots'})

    def test_plain_run_and_check_leave_pay_alone(self):
        """No function but fetch_pay names the pay file or SCMDB's folder (ruling U23: a plain run and
        --check neither read nor write pay.json), and pay is no output of a plain run."""
        br = import_generator()
        tree = ast.parse((REF / 'build_reference.py').read_text(encoding='utf-8'))
        users = defaultdict(set)
        for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
            for node in ast.walk(fn):
                if isinstance(node, ast.Name) and node.id in ('PAY_FILE', 'SCMDB_DIR', 'SCMDB_VERSIONS', 'build_pay',
                                                               'pay_text', 'scmdb_dataset'):
                    users[node.id].add(fn.name)
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and fn.name == 'main':
                    self.assertNotIn('pay.json', node.value)
                    self.assertNotIn('scmdb', node.value.lower())
        self.assertEqual(set(users), {'PAY_FILE', 'SCMDB_DIR', 'SCMDB_VERSIONS', 'build_pay', 'pay_text',
                                      'scmdb_dataset'})
        for name, fns in users.items():
            self.assertEqual(fns, {'fetch_pay'}, name)
        self.assertNotIn('pay', br.OUTPUTS)
        self.assertEqual(br.out_path('prices'), br.DATA_REF / 'prices.json')

    def test_check_never_reaches_the_network(self):
        """`main([mode, ...])` with no game stops before anything else, and never opens a socket nor
        reaches UEX or SCMDB: --check, --fetch and a plain run alike."""
        br = import_generator()

        def refuse(*a, **k):
            raise AssertionError('network use')
        missing = os.path.join(tempfile.gettempdir(), 'no-such-Data.p4k')
        for mode in (['--check'], ['--fetch'], []):
            with self.subTest(mode=mode), mock.patch('socket.socket.connect', refuse), \
                    mock.patch.object(br, '_get_json', refuse), mock.patch.object(br, 'fetch_snapshots', refuse), \
                    mock.patch.object(br, '_get_scmdb', refuse), mock.patch.object(br, 'fetch_pay', refuse), \
                    mock.patch('sys.stdout'), self.assertRaises(SystemExit):
                br.main(mode + ['--p4k', missing])


# ====================================================================== pay estimates (SCMDB, --fetch-pay)
PAY = REF.parent / 'data' / 'reference' / 'pay.json'
# The check's floor for the local pay.json: the share of calculated-reward contracts that must get a
# figure. Set from the one real run (Dec 6 2026, build 4.10.201.48085, change 13220821): 1,759 of 1,763
# joined by internal name (2 named by no SCMDB row, 2 on SCMDB rows that disagree); 0.95 of 1,763 is
# 1,675.
PAY_FLOOR = 0.95
PAY_CHANGE = '13220821'
PAY_FILE_NAME = 'merged-9.9.9-live.%s.json' % PAY_CHANGE     # invented, in SCMDB's naming


def _pay_tables(d, change=PAY_CHANGE):
    """Invented contracts.json and briefs.json (names and figures made up) and a build_manifest.id;
    returns (p4k path, tables folder, output folder)."""
    d = Path(d)
    live, tables, out = d / 'live', d / 'tables', d / 'out'
    for p in (live, tables, out):
        p.mkdir()
    (live / 'build_manifest.id').write_text(json.dumps({'Data': {
        'Version': '9.9.9.1', 'RequestedP4ChangeNum': PAY_CHANGE, 'Branch': 'sc-alpha-9.9.0'}}), encoding='utf-8')
    kinds = {'Test_Alpha_Calc': 'calculated', 'Test_Beta_Calc_1': 'calculated', 'Test_Beta_Calc_2': 'calculated',
             'Test_Gamma_Calc': 'calculated', 'Test_Delta_Calc': 'calculated', 'Test_Eps_Calc': 'calculated',
             'Test_Zeta_Calc': 'calculated', 'Test_Eta_Calc': 'calculated', 'Test_Old_Haul': 'calculated',
             'Test_Fixed': 'fixed', 'Test_None': None}
    meta = {'build': '9.9.9.1', 'change': change}
    (tables / 'contracts.json').write_text(json.dumps({'_meta': meta, 'contracts': {
        k: {'title': 'Same Title'} for k in kinds}}), encoding='utf-8')
    (tables / 'briefs.json').write_text(json.dumps({'_meta': meta, 'contracts': {
        k: {'pay_kind': v} for k, v in kinds.items()}}), encoding='utf-8')
    return live / 'Data.p4k', tables, out


def _pay_dataset(version='9.9.9-live.' + PAY_CHANGE):
    """An invented dataset in the shape SCMDB's merged file has (Dec 2026)."""
    return {'version': version, 'contracts': [
        {'id': 'a1', 'debugName': 'Test_Alpha_Calc', 'title': 'Same Title', 'rewardUEC': 15000},
        {'id': 'b1', 'debugName': 'Test_Beta_Calc_1', 'debugNames': ['Test_Beta_Calc_1', 'Test_Beta_Calc_2'],
         'contractDefinitionIds': ['b1', 'b2'], 'title': 'Same Title', 'rewardUEC': 22000},
        {'id': 'g1', 'debugName': 'Test_Gamma_Other', 'title': 'Same Title', 'rewardUEC': 9000},
        {'id': 'd1', 'debugName': 'Test_Delta_Calc', 'rewardUEC': 4000},
        {'id': 'd2', 'debugName': 'Test_Delta_Calc', 'rewardUEC': 4500},
        {'id': 'e1', 'debugName': 'Test_Eps_Calc', 'rewardUEC': None},
        {'id': 'z1', 'debugName': 'Test_Zeta_Calc', 'rewardUEC': 7000.0},
        {'id': 'h1', 'debugName': 'Test_Eta_Calc', 'rewardUEC': 5000},
        {'id': 'h2', 'debugName': 'Test_Eta_Calc', 'rewardUEC': None},
        {'id': 'f1', 'debugName': 'Test_Fixed', 'rewardUEC': 50000},
        {'id': 'n1', 'debugName': 'Test_None', 'rewardUEC': 100}],
        'legacyContracts': [{'id': 'o1', 'debugName': 'Test_Old_Haul', 'rewardUEC': 31000, 'rewardIsDynamic': True}]}


class _FakeScmdb:
    """Serves invented files by URL and records each request."""

    def __init__(self, br, versions, dataset):
        self.files = {br.SCMDB + br.SCMDB_VERSIONS: json.dumps(versions).encode('utf-8')}
        if dataset is not None:
            self.files[br.SCMDB + PAY_FILE_NAME] = json.dumps(dataset, indent=1).encode('utf-8')
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        if url not in self.files:
            raise OSError('HTTP Error 404: %s' % url)
        return self.files[url]


class PayEstimates(unittest.TestCase):
    """`--fetch-pay` (stage FW2e): on invented files, never SCMDB's."""

    VERSIONS = [{'version': '9.9.8-live.11111111', 'file': 'merged-9.9.8-live.11111111.json'},
                {'version': '9.9.9-live.' + PAY_CHANGE, 'file': PAY_FILE_NAME}]

    def run_pay(self, d, versions=None, dataset=None, change=PAY_CHANGE, today='2026-12-06', floor=0.0,
                tables=None, raw=None):
        """fetch_pay on invented files. `floor` stands in for PAY_FLOOR (0: the join tests' fixture joins
        5 of 9 on purpose); `raw` serves the dataset's bytes as given; `tables` reuses a folder."""
        br = import_generator()
        if tables is None:
            p4k, tables, out = _pay_tables(d, change)
        else:
            p4k, tables, out = tables
        fake = _FakeScmdb(br, self.VERSIONS if versions is None else versions,
                          _pay_dataset() if dataset is None else dataset)
        if raw is not None:
            fake.files[br.SCMDB + PAY_FILE_NAME] = raw
        with mock.patch.object(br, '_get_scmdb', fake), mock.patch.object(br, 'TODAY', today), \
                mock.patch.object(br, 'PAY_FLOOR', floor), mock.patch.object(br, 'REPLACE_WAIT', 0), \
                mock.patch('sys.stdout'), mock.patch('socket.socket.connect', side_effect=AssertionError('network')):
            rc = br.fetch_pay(p4k, tables, out)
        return rc, out, fake

    def written(self, out):
        return sorted(str(p.relative_to(out)).replace('\\', '/') for p in Path(out).rglob('*') if p.is_file())

    def test_pay_files_are_ignored_by_git(self):
        """Git ignores pay.json and the saved SCMDB files, at the paths the step writes."""
        br = import_generator()
        self.assertEqual(br.PAY_FILE, REF.parent / 'data' / 'reference' / 'pay.json')
        self.assertEqual(br.SCMDB_DIR, REF.parent / 'data' / 'reference' / 'scmdb')
        if shutil.which('git') is None:
            self.skipTest('no git')
        for p in (br.PAY_FILE, br.SCMDB_DIR / PAY_FILE_NAME, br.SCMDB_DIR / br.SCMDB_VERSIONS):
            rel = p.relative_to(ROOT).as_posix()
            out = subprocess.run(['git', 'check-ignore', '-q', rel], cwd=str(ROOT), capture_output=True,
                                 timeout=60)
            if out.returncode == 128:
                # git answers 128 when this copy is not a checkout (an export, a zip): nothing here can
                # be committed, and there is no ignore rule to ask about (as test_open.py does)
                self.skipTest('not a git checkout')
            self.assertEqual(out.returncode, 0, '%s is not ignored by git' % rel)

    def test_join_by_internal_name(self):
        with tempfile.TemporaryDirectory() as d:
            rc, out, fake = self.run_pay(d)
            self.assertEqual(rc, 0)
            doc = json.loads((out / 'pay.json').read_text(encoding='utf-8'))
        # Alpha by its debugName; Beta 1 and 2 by the merged row's debugNames; the legacy row joins too;
        # 7000.0 is a whole figure. Gamma: only a row with the same title and another name: no figure.
        # Delta: two rows that disagree: none. Eps: its row gives no figure. Eta: one row gives a figure
        # and another none, and a null counts as a value: none. Fixed and None: not calculated, so no
        # estimate.
        self.assertEqual(doc['pay'], {'Test_Alpha_Calc': 15000, 'Test_Beta_Calc_1': 22000, 'Test_Beta_Calc_2': 22000,
                                      'Test_Old_Haul': 31000, 'Test_Zeta_Calc': 7000})
        self.assertEqual(doc['_meta'], {'source': 'SCMDB', 'fetched': '2026-12-06', 'build': '9.9.9.1',
                                        'change': PAY_CHANGE, 'file': PAY_FILE_NAME, 'join': 'internal name',
                                        'joined': 5, 'of': 9})
        self.assertEqual(fake.asked, [fake_url for fake_url in fake.files])     # each file once, versions first

    def test_saved_as_received_and_a_second_run_is_the_same(self):
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            _rc, out1, fake = self.run_pay(d1, today='2026-12-06')
            _rc, out2, _ = self.run_pay(d2, today='2027-01-02')
            self.assertEqual(self.written(out1), sorted(['pay.json', 'scmdb/' + PAY_FILE_NAME, 'scmdb/game-versions.json']))
            for url, raw in fake.files.items():
                self.assertEqual((out1 / 'scmdb' / url.rsplit('/', 1)[-1]).read_bytes(), raw)
            a = (out1 / 'pay.json').read_bytes()
            b = (out2 / 'pay.json').read_bytes()
        self.assertNotEqual(a, b)
        self.assertEqual(a.replace(b'"2026-12-06"', b'"X"'), b.replace(b'"2027-01-02"', b'"X"'))
        self.assertEqual(a.count(b'"2026-12-06"'), 1)

    def test_no_dataset_for_the_build_writes_nothing(self):
        """A game-versions.json without the installed build's change: nothing written, nothing else
        fetched; another build's dataset is never taken, nor a change number found elsewhere in a
        version string."""
        for versions in ([{'version': '9.9.8-live.11111111', 'file': 'merged-9.9.8-live.11111111.json'}],
                         [{'version': '9.9.9-live.%s.1' % PAY_CHANGE, 'file': PAY_FILE_NAME}],
                         [], {'not': 'a list'}):
            with self.subTest(versions=versions), tempfile.TemporaryDirectory() as d:
                rc, out, fake = self.run_pay(d, versions=versions)
                self.assertEqual(rc, 1)
                self.assertEqual(self.written(out), [])
                self.assertEqual(len(fake.asked), 1)

    def test_doubtful_datasets_write_nothing(self):
        """Two different files for one change, a file name that is not a bare name, a dataset whose own
        version names another change, and an unreadable dataset: nothing written."""
        two = self.VERSIONS + [{'version': '9.9.9-ptu.' + PAY_CHANGE, 'file': 'other.json'}]
        bad_name = [{'version': '9.9.9-live.' + PAY_CHANGE, 'file': '../' + PAY_FILE_NAME}]
        cases = ((two, None), (bad_name, None), (None, _pay_dataset('9.9.9-live.11111111')), (None, ['a list']))
        for versions, dataset in cases:
            with self.subTest(versions=versions, dataset=dataset), tempfile.TemporaryDirectory() as d:
                rc, out, _fake = self.run_pay(d, versions=versions, dataset=dataset)
                self.assertEqual(rc, 1)
                self.assertEqual(self.written(out), [])

    def test_dataset_choice(self):
        """The dataset is the one entry whose version ends in the change number, and its file must be a
        bare file name and no Windows device name: a path, an empty name, a trailing newline (review F2),
        NUL.json or two files for one change give none."""
        br = import_generator()
        ok = {'version': '9.9.9-live.' + PAY_CHANGE, 'file': PAY_FILE_NAME}
        self.assertEqual(br.scmdb_dataset([ok, ok], PAY_CHANGE), PAY_FILE_NAME)
        for bad in ('../' + PAY_FILE_NAME, 'sub/' + PAY_FILE_NAME, 'C:x.json', 'a\\x.json', '', '.json', 'x.txt',
                    'x.json\n', PAY_FILE_NAME + '\n', 'NUL.json', 'con.json', 'COM1.json', 'lpt9.x.json'):
            with self.subTest(file=bad):
                self.assertIsNone(br.scmdb_dataset([dict(ok, file=bad)], PAY_CHANGE))
        self.assertIsNone(br.scmdb_dataset([ok, dict(ok, file='other.json')], PAY_CHANGE))
        self.assertIsNone(br.scmdb_dataset([dict(ok, version=1)], PAY_CHANGE))

    def test_hostile_names_and_nesting_give_a_reason_not_a_traceback(self):
        """A list as a row's debugName or inside its debugNames is no name (the row's other names still
        join); a dataset nested too deep to read writes nothing and says so."""
        ds = _pay_dataset()
        ds['contracts'] += [{'id': 'x1', 'debugName': ['Test_Gamma_Calc'], 'rewardUEC': 1},
                            {'id': 'x2', 'debugName': 'Test_Unknown', 'debugNames': [['Test_Gamma_Calc'], 7,
                                                                                    'Test_Gamma_Calc'],
                             'rewardUEC': 9100}]
        with tempfile.TemporaryDirectory() as d:
            rc, out, _fake = self.run_pay(d, dataset=ds)
            self.assertEqual(rc, 0)
            pay = json.loads((out / 'pay.json').read_text(encoding='utf-8'))['pay']
        self.assertEqual(pay.get('Test_Gamma_Calc'), 9100)
        version = ('{"version": "9.9.9-live.%s", "contracts": ' % PAY_CHANGE).encode()
        for raw in (b'[' * 100000 + b']' * 100000, version + b'[' * 100000 + b']' * 100000 + b'}'):
            with self.subTest(raw=raw[:60]), tempfile.TemporaryDirectory() as d:
                rc, out, _fake = self.run_pay(d, raw=raw)
                self.assertEqual(rc, 1)
                self.assertEqual(self.written(out), [])

    def test_under_the_floor_writes_nothing(self):
        """Ruling S1: a join under PAY_FLOOR of `of` is taken as broken: nothing is written, the earlier
        pay.json stays, and the step answers 1. At the floor or above it writes."""
        br = import_generator()
        self.assertEqual(br.PAY_FLOOR, PAY_FLOOR)
        with tempfile.TemporaryDirectory() as d:
            rc, out, _fake = self.run_pay(d)                      # the fixture joins 5 of 9
            self.assertEqual(rc, 0)
            before = {f: (out / f).read_bytes() for f in self.written(out)}
            tables = (Path(d) / 'live' / 'Data.p4k', Path(d) / 'tables', out)
            for floor in (0.95, 6 / 9):
                with self.subTest(floor=floor):
                    rc, _out, _fake = self.run_pay(d, tables=tables, floor=floor, today='2027-01-02')
                    self.assertEqual(rc, 1)
                    self.assertEqual({f: (out / f).read_bytes() for f in self.written(out)}, before)
            rc, _out, _fake = self.run_pay(d, tables=tables, floor=5 / 9, today='2027-01-02')
            self.assertEqual(rc, 0)
            self.assertIn(b'"2027-01-02"', (out / 'pay.json').read_bytes())

    def _two_runs(self, d, replace):
        """A first run, then a second with other figures and os.replace swapped for `replace`; returns
        (rc, out, the files before the second run)."""
        rc, out, _fake = self.run_pay(d)
        self.assertEqual(rc, 0)
        before = {f: (out / f).read_bytes() for f in self.written(out)}
        ds = _pay_dataset()
        ds['contracts'][0]['rewardUEC'] = 16000
        tables = (Path(d) / 'live' / 'Data.p4k', Path(d) / 'tables', out)
        with mock.patch('os.replace', replace):     # the builder imports os where it renames
            rc, _out, _fake = self.run_pay(d, tables=tables, dataset=ds)
        return rc, out, before

    def test_a_held_pay_file_changes_nothing(self):
        """Review F3 and mutation M13: every file is staged and renamed into place, pay.json first. When
        pay.json stays held (its rename refused every time), nothing changes and no staged file is left;
        a file written in place instead would show the new figures."""
        real = os.replace
        calls = []

        def held(src, dst):
            calls.append(Path(dst).name)
            if Path(dst).name == 'pay.json':
                raise PermissionError(5, 'Access is denied', str(dst))
            return real(src, dst)
        with tempfile.TemporaryDirectory() as d:
            rc, out, before = self._two_runs(d, held)
            self.assertEqual(rc, 1)
            self.assertEqual({f: (out / f).read_bytes() for f in self.written(out)}, before)
        br = import_generator()
        self.assertEqual(calls, ['pay.json'] * br.REPLACE_TRIES)      # retried, and nothing renamed after it

    def test_a_held_file_is_retried(self):
        real = os.replace
        refused = []

        def busy(src, dst):
            if Path(dst).name == 'pay.json' and len(refused) < 3:
                refused.append(dst)
                raise PermissionError(5, 'Access is denied', str(dst))
            return real(src, dst)
        with tempfile.TemporaryDirectory() as d:
            rc, out, _before = self._two_runs(d, busy)
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads((out / 'pay.json').read_text(encoding='utf-8'))['pay']['Test_Alpha_Calc'],
                             16000)
            self.assertEqual(len(refused), 3)
            self.assertFalse([f for f in self.written(out) if f.endswith('.part')])

    def test_a_held_saved_copy_is_said_and_leaves_no_staged_file(self):
        """pay.json renamed, then the dataset's copy refused: the step answers 1, pay.json is new, the
        copy is the earlier one, and no staged file is left."""
        real = os.replace

        def held(src, dst):
            if Path(dst).name == PAY_FILE_NAME:
                raise PermissionError(5, 'Access is denied', str(dst))
            return real(src, dst)
        with tempfile.TemporaryDirectory() as d:
            rc, out, before = self._two_runs(d, held)
            self.assertEqual(rc, 1)
            now = {f: (out / f).read_bytes() for f in self.written(out)}
        self.assertEqual(set(now), set(before))
        self.assertNotEqual(now['pay.json'], before['pay.json'])
        self.assertEqual(now['scmdb/' + PAY_FILE_NAME], before['scmdb/' + PAY_FILE_NAME])

    @unittest.skipUnless(sys.platform == 'win32', 'a reader blocks a rename only on Windows')
    def test_a_real_reader_holding_pay_json(self):
        """On Windows a program reading pay.json (Python opens without delete sharing) blocks the
        rename: after the retries the step answers 1, and the old files stay whole with nothing left."""
        br = import_generator()
        with tempfile.TemporaryDirectory() as d:
            rc, out, _fake = self.run_pay(d)
            before = {f: (out / f).read_bytes() for f in self.written(out)}
            ds = _pay_dataset()
            ds['contracts'][0]['rewardUEC'] = 16000
            tables = (Path(d) / 'live' / 'Data.p4k', Path(d) / 'tables', out)
            with open(out / 'pay.json', 'rb'), mock.patch.object(br, 'REPLACE_TRIES', 3):
                rc, _out, _fake = self.run_pay(d, tables=tables, dataset=ds)
            self.assertEqual(rc, 1)
            self.assertEqual({f: (out / f).read_bytes() for f in self.written(out)}, before)

    def test_tables_of_another_change_write_and_fetch_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            rc, out, fake = self.run_pay(d, change='12345678')
        self.assertEqual(rc, 1)
        self.assertEqual(self.written(out), [])
        self.assertEqual(fake.asked, [])

    def test_a_failed_request_writes_nothing(self):
        br = import_generator()
        with tempfile.TemporaryDirectory() as d:
            p4k, tables, out = _pay_tables(d)
            fake = _FakeScmdb(br, self.VERSIONS, None)          # the dataset answers 404
            with mock.patch.object(br, '_get_scmdb', fake), mock.patch('sys.stdout'):
                self.assertEqual(br.fetch_pay(p4k, tables, out), 1)
            self.assertEqual(self.written(out), [])

    def test_figures_are_whole_and_untrusted(self):
        br = import_generator()
        for v, want in ((15000, 15000), (0, 0), (7000.0, 7000), (True, None), (-5, None), (12.5, None),
                        ('15000', None), (None, None), (float('nan'), None), (float('inf'), None),
                        (100000000, 100000000), (100000001, None), (1e9, None), (10 ** 30, None)):
            self.assertEqual(br._figure(v), want, v)

    def test_request_names_only_scmdb_and_the_generic_client(self):
        """_get_scmdb sends the builder's generic client name and nothing else of the user's, and
        refuses a file over the size limit; no socket is opened (urlopen is replaced)."""
        br = import_generator()
        import urllib.request
        seen = []

        class Resp:
            def __init__(self, body):
                self.body = body

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return self.body[:n]

        def fake_urlopen(req, timeout=None):
            seen.append(req)
            return Resp(b'[]')
        with mock.patch.object(urllib.request, 'urlopen', fake_urlopen):
            self.assertEqual(br._get_scmdb(br.SCMDB + br.SCMDB_VERSIONS), b'[]')
        self.assertEqual(seen[0].full_url, 'https://scmdb.net/data/game-versions.json')
        self.assertEqual(dict(seen[0].header_items()), {'User-agent': 'reference-builder', 'Accept': 'application/json'})
        with mock.patch.object(urllib.request, 'urlopen', lambda req, timeout=None: Resp(b'x' * 10)), \
                mock.patch.object(br, 'SCMDB_MAX', 4), self.assertRaises(ValueError):
            br._get_scmdb(br.SCMDB + 'big.json')

    def test_main_sends_fetch_pay_to_its_step_alone(self):
        """main(['--fetch-pay']) runs fetch_pay and nothing else: no Data.p4k needed, no table built."""
        br = import_generator()

        def refuse(*a, **k):
            raise AssertionError('a table build started')
        got = []
        with mock.patch.object(br, 'fetch_pay', lambda p4k: got.append(p4k) or 0), \
                mock.patch.object(br, 'Game', refuse), mock.patch.object(br, 'fetch_snapshots', refuse):
            rc = br.main(['--fetch-pay', '--p4k', os.path.join(tempfile.gettempdir(), 'no-such-Data.p4k')])
        self.assertEqual(rc, 0)
        self.assertEqual(len(got), 1)

    def test_local_pay_file(self):
        """The real pay.json on this PC, when there is one for contracts.json's build: joined by
        internal name, `of` is briefs.json's count of calculated-reward contracts, every figure is for
        one of them, and `joined` is at least PAY_FLOOR of `of`."""
        if not PAY.exists():
            self.skipTest('no pay.json (git-ignored; written by build_reference.py --fetch-pay)')
        p = json.loads(PAY.read_text(encoding='utf-8'))
        self.assertIn('change', p.get('_meta') or {}, 'pay.json has no _meta.change: it cannot be matched to a build')
        if p['_meta'].get('change') != load('contracts.json')['_meta']['change']:
            self.skipTest('pay.json is for another build (change %s)' % p['_meta'].get('change'))
        calc = {k for k, b in load('briefs.json')['contracts'].items() if b.get('pay_kind') == 'calculated'}
        m = p['_meta']
        self.assertEqual(set(m), {'source', 'fetched', 'build', 'change', 'file', 'join', 'joined', 'of'})
        self.assertEqual((m['source'], m['join']), ('SCMDB', 'internal name'))
        self.assertRegex(m['fetched'], DATE_RE)
        self.assertEqual(m['of'], len(calc))
        self.assertEqual(m['joined'], len(p['pay']))
        self.assertLessEqual(set(p['pay']), calc)
        for k, v in p['pay'].items():
            self.assertTrue(isinstance(v, int) and not isinstance(v, bool) and v >= 0, k)
        sys.stderr.write('\n  pay.json: %d of %d calculated-reward contracts have an estimate; %d without one\n'
                         % (m['joined'], m['of'], m['of'] - m['joined']))
        self.assertGreaterEqual(m['joined'], math.ceil(PAY_FLOOR * m['of']),
                                'pay.json joins %d of %d: under the floor (%d without a figure)'
                                % (m['joined'], m['of'], m['of'] - m['joined']))


# ====================================================================== generated and hand files apart
class HandAndGenerated(unittest.TestCase):

    def test_hand_files_hold_only_hand_data(self):
        self.assertEqual(set(load('ships.hand.json')), {'_doc', 'fleet', 'ships'})
        self.assertEqual(set(load('shops.hand.json')), {'_doc', 'kinds', 'labels', 'services', 'shops'})
        self.assertEqual(set(load('contracts.hand.json')),
                         {'_doc', 'types', 'templates', 'template_settings', 'setting_rules', 'rules'})
        self.assertEqual(set(load('briefs.hand.json')), {'_doc', 'shapes', 'localities', 'units', 'interior_tags', 'sites',
                                                         'expect', 'boards'})
        self.assertEqual(set(load('mining.hand.json')), {'_doc', 'laser', 'rules', 'gadget', 'gadget_under',
                                                         'target_mass', 'mass_proven', 'tools', 'flown'})
        self.assertEqual(set(load('daylight.hand.json')), {'_doc', 'starts'})
        self.assertEqual(set(load('guild_jobs.hand.json')), {'_doc', 'fire_s', 'late_s', 'fire_from', 'halls', 'way_in', 'opening', 'tip',
                                                             'drop', 'standing', 'jobs', 'sites'})

    def test_outputs_say_they_are_generated(self):
        for name in ('ships', 'contracts', 'shops', 'refineries', 'briefs', 'mining', 'daylight', 'guild_jobs'):
            with self.subTest(table=name):
                m = load('%s.json' % name)['_meta']
                self.assertIn('%s.hand.json' % name, m['generated_by'])
                self.assertIn('inputs', m)
                self.assertRegex(m['inputs'], r'^[0-9a-f]{12}$')

    def test_hashes_ignore_line_endings(self):
        """_meta.generator and _meta.inputs are taken over the files' text with CRLF read as LF, so a
        CRLF checkout (core.autocrlf) and an LF one of the same commit give the same hashes, and
        --check the same answer. A change to the text still moves them."""
        br = import_generator()
        lf = (REF / 'build_reference.py').read_bytes().replace(b'\r\n', b'\n')
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / 'lf', Path(d) / 'crlf'
            a.mkdir()
            b.mkdir()
            (a / 'gen.py').write_bytes(lf)
            (b / 'gen.py').write_bytes(lf.replace(b'\n', b'\r\n'))
            for p in (a / 'gen.py', b / 'gen.py'):
                self.assertEqual(hashlib.sha256(br.text_bytes(p)).hexdigest()[:12], br.GENERATOR_HASH)
            (a / 'snap.json').write_bytes(b'{\n "x": 1\n}\n')
            (b / 'snap.json').write_bytes(b'{\r\n "x": 1\r\n}\r\n')
            self.assertEqual(br.inputs_hash([a / 'snap.json']), br.inputs_hash([b / 'snap.json']))
            (b / 'snap.json').write_bytes(b'{\r\n "x": 2\r\n}\r\n')
            self.assertNotEqual(br.inputs_hash([a / 'snap.json']), br.inputs_hash([b / 'snap.json']))

    def test_the_committed_tables_are_built_from_todays_inputs(self):
        """Every committed table's `_meta.inputs` is the hash of the inputs as they are now (the hand
        files and the card tables of tools/regen_cards.py; for controls.json also the rig rows' actions
        in dashboard/web/rig/rig.json, plan T781 stage K2), so a hand file, a card cell or a rig row's
        actions changed without rebuilding fails here, with no run of the generator (about 80 s,
        520 MB, Data.p4k)."""
        br = import_generator()
        want = {name: br.table_inputs(name) for name in TABLES}
        stale = {name: load('%s.json' % name)['_meta'].get('inputs') for name in TABLES}
        stale = {k: v for k, v in stale.items() if v != want[k]}
        self.assertEqual(stale, {}, 'these tables were built from other inputs (a hand file, a card table or, for '
                                    'controls.json, a rig row\'s actions changed; today they hash to %s): run python '
                                    'dashboard/reference/build_reference.py and commit the tables'
                                    % {k: want[k] for k in stale})

    def test_generated_entries_come_from_the_game(self):
        """Only the hand file's keys may carry another source; the rest of each table is the game's."""
        for name, main in (('ships', 'ships'), ('contracts', 'contracts'), ('shops', 'shops')):
            doc = load('%s.json' % name)
            hk = set(doc['_meta']['hand_keys'])
            for k, v in doc[main].items():
                if k not in hk:
                    self.assertEqual(v.get('src'), 'game', '%s: %s' % (name, k))


class CardTablesInTheHash(unittest.TestCase):
    """Of tools/regen_cards.py only what controls.json is made from counts for `_meta.inputs`: the
    card rows' CARD_FIELDS, as Python parses them (build_reference.card_bytes). A comment, other code
    or another field of a row needs no rebuild of the tables; a changed cell of those fields does."""

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()
        cls.text = CARDS.read_text(encoding='utf-8')
        cls.tree = ast.parse(cls.text)

    def hash_of(self, text, newline='\n'):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / CARDS.name                  # the same name, so only the content can differ
            p.write_text(text, encoding='utf-8', newline=newline)
            return self.br.inputs_hash(card_file=p)

    def table_lines(self, name):
        node = next(n for n in self.tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1
                    and getattr(n.targets[0], 'id', None) == name)
        return node.lineno, node.end_lineno

    def test_a_copy_hashes_the_same(self):
        self.assertEqual(self.hash_of(self.text), self.br.inputs_hash())
        self.assertEqual(self.hash_of(self.text, newline='\r\n'), self.br.inputs_hash(), 'line endings count for nothing')

    def test_comments_blank_lines_and_other_code_do_not_move_it(self):
        lines = self.text.split('\n')
        first, last = self.table_lines('MHG_L')
        lines.insert(first, '    # a comment inside a card table')
        lines.insert(first + 1, '')
        lines.insert(0, '# a comment at the top')
        text = '\n'.join(lines) + '\n\ndef _not_a_table():\n    return {"Label": "1", "Primary": "nothing"}\n'
        self.assertEqual(self.hash_of(text), self.br.inputs_hash())

    def test_a_changed_cell_moves_it(self):
        first, last = self.table_lines('MTQ_R')
        lines = self.text.split('\n')
        body = '\n'.join(lines[first - 1:last])
        m = re.search(r"'Primary': '([^'\\]+)'", body)
        self.assertIsNotNone(m, 'a Primary cell in MTQ_R')
        edited = body[:m.start(1)] + m.group(1) + ' (edited)' + body[m.end(1):]
        text = '\n'.join(lines[:first - 1] + [edited] + lines[last:])
        self.assertNotEqual(self.hash_of(text), self.br.inputs_hash())

    def edit_in(self, table, pattern, change):
        """The card tool's text with the first match of `pattern` (group 1) inside `table` changed."""
        first, last = self.table_lines(table)
        lines = self.text.split('\n')
        body = '\n'.join(lines[first - 1:last])
        m = re.search(pattern, body)
        self.assertIsNotNone(m, '%s in %s' % (pattern, table))
        body = body[:m.start(1)] + change(m.group(1)) + body[m.end(1):]
        return '\n'.join(lines[:first - 1] + [body] + lines[last:])

    def test_a_changed_variant_text_moves_it(self):
        text = self.edit_in('MHG_R', r"V\('(?:Mine|Salv):', '([^'\\]+)'", lambda s: s + ' (edited)')
        self.assertNotEqual(self.hash_of(text), self.br.inputs_hash())

    def test_a_changed_job_moves_it(self):
        """A key's job wording is what its press rows in controls.json say (T221). No row has a job
        since 2026-12-08 (root reference/ISSUES.md item 35), so a hold job is added to the AP key's row."""
        text = self.edit_in('MTQ_L', r"'Actions': \['v_autoland'\]()",
                            lambda s: ", 'Jobs': [{'Press': 'hold', 'Screen': 'Autoland', 'Actions': ['v_autoland']}]")
        self.assertIn("'Jobs': [{'Press': 'hold'", text)
        self.assertNotEqual(self.hash_of(text), self.br.inputs_hash())

    def test_fields_controls_json_does_not_read_do_not_move_it(self):
        """Only CARD_FIELDS (and the variants' VARIANT_FIELDS) count: a row's screen wording, place or
        actions, or a variant's color, is not what controls.json is made from."""
        text = self.edit_in('MTQ_L', r"'Screen': '([^'\\]+)'", lambda s: s + ' (edited)')
        text = text.replace("'Where': '", "'Where': 'Somewhere: ", 1)
        old = "C_MINE = '%s'" % next(n.value.value for n in self.tree.body if isinstance(n, ast.Assign)
                                     and getattr(n.targets[0], 'id', None) == 'C_MINE')
        self.assertEqual(text.count(old), 1, old)
        text = text.replace(old, "C_MINE = '#000000'")
        self.assertNotEqual(text, self.text)
        self.assertEqual(self.hash_of(text), self.br.inputs_hash())

    def test_build_controls_reads_only_the_shared_fields(self):
        """build_controls, card_text and the knob read a card row's keys only from CARD_FIELDS and a
        variant's only from VARIANT_FIELDS, the lists read_card_tables cuts rows to and card_bytes
        hashes: a new key read there must be added to them, or the hash would miss its edits."""
        tree = ast.parse((REF / 'build_reference.py').read_text(encoding='utf-8'))
        read = {'row': set(), 'v': set(), 'j': set()}
        for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ('build_controls', 'card_text')]:
            for node in ast.walk(fn):
                if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in read \
                        and isinstance(node.slice, ast.Constant):
                    read[node.value.id].add(node.slice.value)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'get' \
                        and isinstance(node.func.value, ast.Name) and node.func.value.id in read and node.args \
                        and isinstance(node.args[0], ast.Constant):
                    read[node.func.value.id].add(node.args[0].value)
        self.assertTrue({'Primary', 'Hint', 'Variants', 'Jobs'} <= read['row'], read)     # the walk found the reads
        self.assertTrue({'Press', 'Screen'} <= read['j'], read)
        self.assertLessEqual(read['row'], set(self.br.CARD_FIELDS))
        self.assertLessEqual(read['v'], set(self.br.VARIANT_FIELDS))
        self.assertLessEqual(read['j'], set(self.br.JOB_FIELDS))
        rows = [r for d in self.br.read_card_tables().values() for r in d.values()]
        self.assertLessEqual({k for r in rows for k in r}, set(self.br.CARD_FIELDS))
        self.assertLessEqual({k for r in rows for v in r.get('Variants') or [] for k in v}, set(self.br.VARIANT_FIELDS))
        self.assertLessEqual({k for r in rows for j in r.get('Jobs') or [] for k in j}, set(self.br.JOB_FIELDS))


# ====================================================================== crafting (plan T277 §4.10)
class RigInTheHash(unittest.TestCase):
    """Plan T781 stage K2: of dashboard/web/rig/rig.json only what controls.json reads counts for its
    `_meta.inputs` (build_reference.rig_bytes: each row's id, its actions' part, map and action, its
    jobs' press and actions), and for no other table's (table_inputs). A moved action makes
    controls.json stale; a status, a wording, a disc or the file's own _meta needs no rebuild."""

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()
        cls.doc = json.loads(RIG.read_text(encoding='utf-8'))

    def hash_of(self, doc, newline='\n'):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / RIG.name                    # the same name, so only the content can differ
            p.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8', newline=newline)
            return self.br.table_inputs('controls', rig_file=p)

    def edited(self, change):
        doc = json.loads(json.dumps(self.doc))
        change(doc)
        return doc

    @staticmethod
    def row(doc, rid):
        return next(r for r in doc['rows'] if r['id'] == rid)

    def test_a_copy_hashes_the_same(self):
        want = self.br.table_inputs('controls')
        self.assertEqual(self.hash_of(self.doc), want)
        self.assertEqual(self.hash_of(self.doc, newline='\r\n'), want, 'line endings and layout count for nothing')

    def test_only_controls_json_takes_it_in(self):
        self.assertNotEqual(self.br.table_inputs('controls'), self.br.inputs_hash())
        for name in TABLES:
            if name != 'controls':
                with self.subTest(table=name):
                    # T1074: a planet's own places come through tools/scguide/kb/surface.py, so only
                    # locations.json and guild_jobs.json are stale when that reader changes; T1108, T1130:
                    # daylight.hand.json is daylight.json's alone, guild_jobs.hand.json guild_jobs.json's
                    extra = {'locations': (self.br.SURFACE_FILE,), 'daylight': (self.br.DAYLIGHT_HAND,),
                             'guild_jobs': (self.br.SURFACE_FILE, self.br.GUILD_HAND)}.get(name, ())
                    self.assertEqual(self.br.table_inputs(name), self.br.inputs_hash(extra))
        self.assertNotEqual(self.br.table_inputs('locations'), self.br.inputs_hash())
        self.assertNotEqual(self.br.table_inputs('daylight'), self.br.inputs_hash())

    def test_what_controls_json_does_not_read_does_not_move_it(self):
        def change(doc):
            doc['_meta']['generated'] = '1999-01-01'
            r = self.row(doc, 'js1-12')
            r['status'] = 'trial'
            r['text'] += ' (edited)'
            r['discs'] = []
            r['modes']['combat'] = 'none'
            r['actions'][0]['label'] += ' (edited)'
            r['actions'][0]['activation'] = 'hold'
            self.row(doc, 'js1-1')['actions'][-1]['stock'] = False
        self.assertEqual(self.hash_of(self.edited(change)), self.br.table_inputs('controls'))

    def test_a_moved_action_moves_it(self):
        want = self.br.table_inputs('controls')
        cases = {
            'part': lambda doc: self.row(doc, 'js1-12')['actions'][1].__setitem__('part', 'primary'),
            'map': lambda doc: self.row(doc, 'js1-12')['actions'][1].__setitem__('map', 'spaceship_salvage'),
            'action': lambda doc: self.row(doc, 'js1-22')['actions'].pop(),
            'order': lambda doc: self.row(doc, 'js1-1')['actions'].reverse(),
            'job': lambda doc: self.row(doc, 'js2-10').__setitem__('jobs', [{'press': 'hold', 'actions': ['v_autoland']}]),
        }
        for name, change in cases.items():
            with self.subTest(change=name):
                self.assertNotEqual(self.hash_of(self.edited(change)), want)


CRAFTING_META = ['build', 'change', 'generated', 'generator', 'inputs', 'generated_by', 'lookup', 'counts',
                 'unmapped_kinds', 'not_ores']
BLUEPRINTS = ROOT / 'guide' / 'data' / 'game' / 'live' / 'blueprints.json'     # git-ignored: on this PC only


def import_catalog():
    """tools/guide_catalog.py, the table's writer (standard library only; its game reader loads on use)."""
    tools = str(ROOT / 'tools')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import guide_catalog
    return guide_catalog


class Crafting(unittest.TestCase):
    """crafting.json, written by python tools/guide_catalog.py dashboard (Data.p4k, about 25 s): its
    shape, and that it was built from today's ore names and the same build as the other tables, checked
    with no run of the writer."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('crafting.json')                     # raises on duplicate or empty keys
        cls.ores = load('ores.json')

    def test_meta(self):
        m = self.doc['_meta']
        self.assertEqual(list(m), CRAFTING_META)
        self.assertEqual(list(self.doc), ['_meta', 'ores'])
        self.assertRegex(m['generated'], DATE_RE)
        self.assertRegex(m['generator'], r'^[0-9a-f]{12}$')
        self.assertIn('tools/guide_catalog.py dashboard', m['generated_by'])
        self.assertEqual(m['counts']['ores'], len(self.doc['ores']))
        self.assertGreaterEqual(m['counts']['uses'], sum(e['blueprints'] for e in self.doc['ores'].values()))

    def test_same_build_as_the_ore_table(self):
        """After a patch, ores.json is rebuilt first; this fails until the crafting table follows it."""
        om, cm = self.ores['_meta'], self.doc['_meta']
        self.assertEqual((cm['build'], cm['change']), (om['build'], om['change']),
                         'run python tools/guide_catalog.py dashboard (game closed) and commit crafting.json')

    def test_built_from_todays_ore_names(self):
        want = import_catalog().ore_names_hash(self.ores['ores'])
        self.assertEqual(self.doc['_meta']['inputs'], want,
                         "ores.json's ore names or resources changed: run python tools/guide_catalog.py dashboard")

    def test_every_category_has_a_word(self):
        """A category record with no word in KIND_WORDS (tools/guide_catalog.py) shows its record name
        on the page: add the word, then rebuild the table."""
        self.assertEqual(self.doc['_meta']['unmapped_kinds'], [])

    def test_entries(self):
        for ore, e in self.doc['ores'].items():
            with self.subTest(ore=ore):
                self.assertIn(ore, self.ores['ores'], 'keyed by the ore names of ores.json')
                self.assertEqual(list(e), ['blueprints', 'kinds', 'stats', 'no_effect', 'top'])
                self.assertIsInstance(e['blueprints'], int)
                self.assertGreater(e['blueprints'], 0)
                counts = [k['count'] for k in e['kinds']]
                self.assertEqual(sum(counts), e['blueprints'], 'each blueprint has one kind')
                self.assertEqual(counts, sorted(counts, reverse=True))
                self.assertTrue(all(set(k) == {'kind', 'count'} and k['kind'] for k in e['kinds']))
                self.assertLessEqual(len(e['stats']), 4)
                self.assertEqual(len(e['stats']), len(set(e['stats'])))
                self.assertTrue(0 <= e['no_effect'] <= e['blueprints'])
                self.assertLessEqual(len(e['top']), 3)
                items = [t['item'] for t in e['top']]
                self.assertEqual(len(items), len(set(items)), 'top never names an item twice')
                self.assertEqual(e['top'], sorted(e['top'], key=lambda t: (-t['amount'], t['item'])))
                for t in e['top']:
                    self.assertEqual(set(t), {'item', 'slot', 'amount', 'unit'})
                    self.assertIn(t['unit'], ('SCU', 'count'))
                    self.assertGreater(t['amount'], 0)
        self.assertFalse(set(self.doc['_meta']['not_ores']) & set(self.doc['ores']))

    def test_this_build(self):
        """Figures of build 5.0.205.33738, read on 2026-12-18 (T1038) [game, through the writer]."""
        if (self.doc['_meta']['build'], self.doc['_meta']['change']) != BUILD:
            self.skipTest('the figures are of build %s' % BUILD[0])
        o = self.doc['ores']
        self.assertEqual(self.doc['_meta']['counts'], {'ores': 36, 'uses': 4523})
        self.assertEqual(self.doc['_meta']['not_ores'], ['DegnousRoot', 'Elespo', 'Pouchweed', 'RMC', 'Vlk_Fang', 'Widow',
                                                         'YormandiEye'])
        self.assertEqual((o['Aslarite']['blueprints'], o['Quantainium']['blueprints']), (876, 3))
        self.assertEqual(sorted(set(self.ores['ores']) - set(o)), ['Carinite (Pure)', 'Jaclium', 'Vlk Limpet'])

    def test_blueprints_match_the_catalog(self):
        """Each ore's count agrees with its resources' player_blueprints in SC Guide's blueprints table,
        guide/data/game/live/blueprints.json (written by python tools/guide.py kb build, with the same
        builder as this table), when that git-ignored file is on this PC and of the same build (equal
        for one resource; see catalog_disagreements for several). Its `_meta.build` is a mapping:
        {"version", "change", "branch"}; any other value counts as another build."""
        try:
            with open(BLUEPRINTS, encoding='utf-8') as f:
                cat = json.load(f)
        except (OSError, ValueError):
            self.skipTest('no readable guide/data/game/live/blueprints.json (git-ignored)')
        cm = cat.get('_meta') or {}
        b = cm.get('build') if isinstance(cm.get('build'), dict) else {}
        if (b.get('version'), b.get('change')) != (self.doc['_meta']['build'], self.doc['_meta']['change']):
            self.skipTest('guide/data/game/live/blueprints.json is of another build')
        self.assertEqual(catalog_disagreements(self.doc['ores'], cat), {})

    def test_the_catalog_comparison_counts_an_ore_with_two_resources_once(self):
        """Plan T277 §4.10 round 4: the table merges an ore's resources and counts each blueprint once, so
        for an ore with several resources its count lies between the largest per-resource count and
        their sum (the catalog does not give the distinct count); for one resource it is equal."""
        cat = {'resources': {'R1': {'ore': 'Twoite', 'player_blueprints': 4}, 'R2': {'ore': 'Twoite', 'player_blueprints': 1},
                             'R3': {'ore': 'Oneite', 'player_blueprints': 2}, 'R4': {'ore': None, 'player_blueprints': 9}}}
        self.assertEqual(catalog_disagreements({'Twoite': {'blueprints': 4}, 'Oneite': {'blueprints': 2}}, cat), {})
        self.assertEqual(catalog_disagreements({'Twoite': {'blueprints': 5}, 'Oneite': {'blueprints': 2}}, cat), {})
        self.assertEqual(catalog_disagreements({'Twoite': {'blueprints': 3}, 'Oneite': {'blueprints': 3}}, cat),
                         {'Twoite': (3, [4, 1]), 'Oneite': (3, [2])})
        self.assertEqual(catalog_disagreements({'Twoite': {'blueprints': 6}}, cat), {'Twoite': (6, [4, 1]), 'Oneite': (None, [2])})
        self.assertEqual(catalog_disagreements({'Twoite': {'blueprints': 4}, 'Oneite': {'blueprints': 2},
                                                'Extraite': {'blueprints': 1}}, cat), {'Extraite': (1, [])})


BLUEPRINTS_META = ['build', 'change', 'generated', 'generator', 'inputs', 'generated_by', 'lookup', 'counts',
                   'unmapped_kinds']
BLUEPRINT_ROW = ['key', 'name', 'name_src', 'kind', 'slot', 'size', 'time_s', 'needs', 'stats', 'pools', 'start']
BLUEPRINT_NEED = ['resource', 'ore', 'amount', 'unit', 'min_quality', 'slot', 'alt']


class Blueprints(unittest.TestCase):
    """blueprints.json, written by python tools/guide_catalog.py blueprints (Data.p4k, about 20 s; stage AC1):
    its shape, and that it was built from today's ore names and the same build as the other tables, as
    crafting.json's check (Crafting) does, with no run of the writer."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load('blueprints.json')                   # raises on duplicate or empty keys
        cls.ores = load('ores.json')
        cls.rows = cls.doc['rows']

    def test_meta(self):
        m = self.doc['_meta']
        self.assertEqual(list(m), BLUEPRINTS_META)
        self.assertEqual(list(self.doc), ['_meta', 'rows'])
        self.assertRegex(m['generated'], DATE_RE)
        self.assertRegex(m['generator'], r'^[0-9a-f]{12}$')
        self.assertIn('tools/guide_catalog.py blueprints', m['generated_by'])
        c = m['counts']
        self.assertEqual(list(c), ['blueprints', 'with_pools', 'pools', 'multi_tier', 'with_alternatives',
                                   'named_by_record'])
        self.assertEqual(c['blueprints'], len(self.rows))
        self.assertEqual(c['with_pools'], sum(1 for r in self.rows if r['pools']))
        self.assertEqual(c['pools'], len({p for r in self.rows for p in r['pools']}))
        self.assertEqual(c['with_alternatives'], sum(1 for r in self.rows if any(n['alt'] for n in r['needs'])))
        self.assertEqual(c['named_by_record'], sum(1 for r in self.rows if r['name_src'] == 'record'))
        self.assertLessEqual(c['multi_tier'], c['blueprints'])

    def test_same_build_as_the_ore_table(self):
        om, bm = self.ores['_meta'], self.doc['_meta']
        self.assertEqual((bm['build'], bm['change']), (om['build'], om['change']),
                         'run python tools/guide_catalog.py blueprints and commit blueprints.json')

    def test_built_from_todays_ore_names(self):
        self.assertEqual(self.doc['_meta']['inputs'], import_catalog().ore_names_hash(self.ores['ores']),
                         "ores.json's ore names or resources changed: run python tools/guide_catalog.py blueprints")

    def test_same_build_and_tool_as_the_crafting_table(self):
        cm, bm = load('crafting.json')['_meta'], self.doc['_meta']
        self.assertEqual((bm['build'], bm['change'], bm['generator']), (cm['build'], cm['change'], cm['generator']),
                         'both tables come from one run of one tool: run blueprints and dashboard')

    def test_every_category_has_a_word(self):
        self.assertEqual(self.doc['_meta']['unmapped_kinds'], [])

    def test_rows(self):
        keys = [r['key'] for r in self.rows]
        self.assertEqual(len(keys), len(set(keys)), 'keys are unique')
        self.assertEqual(keys, sorted(keys, key=lambda k: (k.lower(), k)), 'sorted by key, lower case first')
        kinds = set(import_catalog().KIND_WORDS.values()) | {'ship weapons', 'ship components'}
        num = (int, float)
        for r in self.rows:
            with self.subTest(key=r['key']):
                self.assertEqual(list(r), BLUEPRINT_ROW)
                self.assertTrue(isinstance(r['key'], str) and 1 <= len(r['key']) <= 120)
                self.assertTrue(isinstance(r['name'], str) and r['name'])
                self.assertIn(r['name_src'], ('game', 'record'))
                self.assertIn(r['kind'], kinds)
                self.assertTrue(r['slot'] is None or (isinstance(r['slot'], str) and r['slot']))
                for f in ('size', 'time_s'):
                    self.assertTrue(r[f] is None or (isinstance(r[f], num) and not isinstance(r[f], bool) and r[f] >= 0), f)
                self.assertLessEqual(len(r['needs']), 20)
                for n in r['needs']:
                    self.assertEqual(list(n), BLUEPRINT_NEED)
                    self.assertTrue(isinstance(n['resource'], str) and n['resource'])
                    self.assertTrue(n['ore'] is None or n['ore'] in self.ores['ores'], n['ore'])
                    self.assertTrue(isinstance(n['amount'], num) and not isinstance(n['amount'], bool) and n['amount'] > 0)
                    self.assertIn(n['unit'], ('SCU', 'count'))
                    self.assertTrue(n['min_quality'] is None or isinstance(n['min_quality'], num))
                    self.assertTrue(n['slot'] is None or isinstance(n['slot'], str))
                    self.assertIsInstance(n['alt'], bool)
                for f, most in (('stats', 16), ('pools', 32)):
                    self.assertTrue(all(isinstance(x, str) and x for x in r[f]), f)
                    self.assertEqual(r[f], sorted(set(r[f])), f)
                    self.assertLessEqual(len(r[f]), most)
                self.assertIsInstance(r['start'], bool)

    def test_game_data_alone(self):
        """Nothing of SCMDB's and nothing of the user's private data: the table is the game's records."""
        text = (REF / 'blueprints.json').read_text(encoding='utf-8')
        self.assertNotRegex(text.lower(), r'scmdb|uex|guide/data')

    def test_this_build(self):
        """Figures of build 5.0.205.33738, read on 2026-12-18 (T1038) [game, through the writer]."""
        if (self.doc['_meta']['build'], self.doc['_meta']['change']) != BUILD:
            self.skipTest('the figures are of build %s' % BUILD[0])
        self.assertEqual(self.doc['_meta']['counts'], {'blueprints': 1708, 'with_pools': 847, 'pools': 211,
                                                       'multi_tier': 0, 'with_alternatives': 3, 'named_by_record': 3})


def catalog_disagreements(table_ores, catalog):
    """The ores whose count in the crafting table disagrees with SC Guide's blueprints table, as
    {ore: (the table's count, the catalog's per-resource player_blueprints)}: equal for an ore with one
    resource; between the largest and the sum for an ore with several (merged in the table)."""
    per_ore = {}
    for r in catalog['resources'].values():
        if r.get('ore') and r['player_blueprints']:
            per_ore.setdefault(r['ore'], []).append(r['player_blueprints'])
    bad = {}
    for ore in sorted(set(per_ore) | set(table_ores)):
        n, counts = (table_ores.get(ore) or {}).get('blueprints'), per_ore.get(ore, [])
        if not counts or not isinstance(n, int):
            ok = False
        elif len(counts) == 1:
            ok = n == counts[0]
        else:
            ok = max(counts) <= n <= sum(counts)
        if not ok:
            bad[ore] = (n, counts)
    return bad


class CraftingLookup(unittest.TestCase):
    """NP-R30: RefData.crafts words the table as plan T277 §4.10 says, on an invented table."""

    TABLE = {
        '_meta': {'build': '0.0.0.1', 'lookup': 'invented'},
        'ores': {
            'Laranite': {'blueprints': 41, 'kinds': [{'kind': 'ship components', 'count': 22}, {'kind': 'armor', 'count': 12},
                                                     {'kind': 'ship weapons', 'count': 7}],
                         'stats': ['Integrity', 'Cooling'], 'no_effect': 3,
                         'top': [{'item': 'Omnisky XII Cannon', 'slot': 'Frame', 'amount': 2.08, 'unit': 'SCU'},
                                 {'item': 'Other Thing', 'slot': 'Frame', 'amount': 1, 'unit': 'SCU'}]},
            'Gemite': {'blueprints': 2, 'kinds': [{'kind': 'personal weapons', 'count': 2}], 'stats': ['Impact Force'],
                       'no_effect': 0, 'top': [{'item': 'Gem Rifle', 'slot': 'Stone', 'amount': 7, 'unit': 'count'}]},
            'Onegem': {'blueprints': 1, 'kinds': [{'kind': 'armor', 'count': 1}], 'stats': [], 'no_effect': 1,
                       'top': [{'item': 'Gem Hat', 'slot': 'Stone', 'amount': 1, 'unit': 'count'}]},
            'Manykind': {'blueprints': 10, 'kinds': [{'kind': 'kind with a rather long name number %d' % i, 'count': 5 - i}
                                                    for i in range(1, 5)] + [{'kind': 'armor', 'count': 0}],
                         'stats': ['Stat %02d with a long label' % i for i in range(4)], 'no_effect': 0,
                         'top': [{'item': 'Very long item name ' * 6, 'slot': 'S', 'amount': 15.0, 'unit': 'SCU'}]},
            'Bare': {'blueprints': 3, 'kinds': [{'kind': 'armor', 'count': 3}], 'stats': [], 'no_effect': 3, 'top': []},
            'Fourkind': {'blueprints': 10, 'kinds': [{'kind': k, 'count': n} for k, n in (('a', 4), ('b', 3), ('c', 2), ('d', 1))],
                         'stats': ['S'], 'no_effect': 0, 'top': []},
        }}

    def setUp(self):
        sys.path.insert(0, str(REF.parent))
        from scdash import refdata
        self.refdata = refdata
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / 'crafting.json').write_text(json.dumps(self.TABLE), encoding='utf-8')
        self.r = refdata.RefData(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_catalog_row(self):
        self.assertEqual(self.r.crafts('Laranite'), {'count': '41', 'kinds': 'ship components 22, armor 12, ship weapons 7',
                                                     'value': 41})

    def test_the_card(self):
        self.assertEqual(self.r.crafts('Laranite', card=True),
                         {'count': '41', 'kinds': 'ship components 22, armor 12, ship weapons 7',
                          'stats': 'Quality moves Integrity, Cooling', 'top': 'Most: Omnisky XII Cannon, 2.08 SCU'})
        self.assertEqual(self.r.crafts('Gemite', card=True)['top'], 'Most: Gem Rifle, 7 pieces')
        self.assertEqual(self.r.crafts('Onegem', card=True)['top'], 'Most: Gem Hat, 1 piece')
        self.assertIsNone(self.r.crafts('Onegem', card=True)['stats'], 'no stat moved: no line')
        bare = self.r.crafts('Bare', card=True)
        self.assertEqual((bare['count'], bare['stats'], bare['top']), ('3', None, None))

    def test_bounds(self):
        c = self.r.crafts('Manykind', card=True)
        self.assertLessEqual(len(c['kinds']), 80)
        self.assertTrue(c['kinds'].endswith('…'))
        self.assertTrue(c['kinds'].startswith('kind with a rather long name number 1 4, kind with'))
        self.assertNotIn('number 4', c['kinds'], 'three kinds at most')
        self.assertEqual(self.r.crafts('Laranite')['kinds'].count(','), 2)
        self.assertEqual(self.r.crafts('Fourkind')['kinds'], 'a 4, b 3, c 2', 'three kinds at most')
        for k in ('stats', 'top'):
            self.assertLessEqual(len(c[k]), 80, k)
        self.assertTrue(c['top'].startswith('Most: Very long item name'))
        self.assertTrue(c['top'].endswith('…, 15 SCU'), c['top'])

    def test_amounts(self):
        a = self.refdata._amount_text
        self.assertEqual([a(2.08, 'SCU'), a(15.0, 'SCU'), a(0.04, 'SCU'), a(495, 'count'), a(1, 'count'),
                          a(0.00005, 'SCU'), a(1234.5, 'SCU')],
                         ['2.08 SCU', '15 SCU', '0.04 SCU', '495 pieces', '1 piece', '0.00005 SCU', '1234.5 SCU'])

    def test_null_for_an_ore_the_table_lacks_and_names_as_the_plan_writes_them(self):
        self.assertIsNone(self.r.crafts('Jaclium'))
        self.assertIsNone(self.r.crafts(''))
        self.assertIsNone(self.r.crafts(None))
        self.assertEqual(self.r.crafts('laranite'), self.r.crafts('Laranite'))
        self.assertEqual(self.r.loaded, ['crafting'])

    def test_null_for_a_missing_or_unreadable_table(self):
        missing = self.refdata.RefData(self.dir / 'no such folder')
        self.assertIsNone(missing.crafts('Laranite'))
        self.assertIsNone(missing.crafts('Laranite', card=True))
        self.assertEqual(missing.loaded, ['crafting (missing)'])
        (self.dir / 'crafting.json').write_text('{"ores": {"Laranite": ', encoding='utf-8')
        broken = self.refdata.RefData(self.dir)
        self.assertIsNone(broken.crafts('Laranite'))
        self.assertEqual(broken.loaded, ['crafting (missing)'])
        (self.dir / 'crafting.json').write_text('[1, 2]', encoding='utf-8')
        self.assertIsNone(self.refdata.RefData(self.dir).crafts('Laranite'))

    def test_read_once_and_a_new_dict_each_call(self):
        for card in (False, True):
            with self.subTest(card=card):
                a = self.r.crafts('Laranite', card=card)
                a['count'] = 'changed'
                b = self.r.crafts('Laranite', card=card)
                self.assertIsNot(b, a)
                self.assertEqual(b['count'], '41')
        self.r.crafts('Gemite')
        self.assertEqual(self.r.loaded, ['crafting'])

    # -- review T288 F1, F2 and plan T277 §4.10 round 4: a malformed table gives null, never an error
    @staticmethod
    def _row(**kw):
        d = {'blueprints': 5, 'kinds': [{'kind': 'armor', 'count': 5}], 'stats': ['Integrity'], 'no_effect': 0,
             'top': [{'item': 'Thing', 'slot': 'S', 'amount': 2.08, 'unit': 'SCU'}]}
        d.update(kw)
        return d

    @staticmethod
    def _top(item='Thing', amount=2.08, unit='SCU'):
        return [{'item': item, 'slot': 'S', 'amount': amount, 'unit': unit}]

    def _answers(self, entries):
        """Each entry's (catalog row, card) from a table of these entries; asserts nothing raises."""
        (self.dir / 'crafting.json').write_text(json.dumps({'_meta': {}, 'ores': entries}), encoding='utf-8')
        r = self.refdata.RefData(self.dir)
        return {name: (r.crafts(name), r.crafts(name, card=True)) for name in entries}

    def _assert_top_null(self, entries):
        for name, (row, card) in self._answers(entries).items():
            with self.subTest(entry=name):
                self.assertEqual(row, {'count': '5', 'kinds': 'armor 5', 'value': 5}, 'the rest stands')
                self.assertIsNone(card['top'])
                self.assertEqual(card['stats'], 'Quality moves Integrity')

    def test_a_top_item_that_is_no_name_makes_top_null(self):
        self._assert_top_null({'number': self._row(top=self._top(item=7)), 'bool': self._row(top=self._top(item=True)),
                               'list': self._row(top=self._top(item=['a'])), 'empty': self._row(top=self._top(item='')),
                               'second_row_bad': self._row(top=self._top() + self._top(item=None))})

    def test_an_amount_that_is_no_finite_number_above_0_makes_top_null(self):
        self._assert_top_null({'inf': self._row(top=self._top(amount=float('inf'))),
                               'nan': self._row(top=self._top(amount=float('nan'))),
                               'zero': self._row(top=self._top(amount=0)), 'negative': self._row(top=self._top(amount=-3)),
                               'bool': self._row(top=self._top(amount=True)), 'text': self._row(top=self._top(amount='2'))})

    def test_a_unit_other_than_scu_or_count_makes_top_null(self):
        self._assert_top_null({'hundred': self._row(top=self._top(unit='u' * 100)), 'kg': self._row(top=self._top(unit='kg')),
                               'number': self._row(top=self._top(unit=1)),
                               'no_unit': self._row(top=[{'item': 'Thing', 'slot': 'S', 'amount': 2}]),
                               'not_a_list': self._row(top='Thing')})

    def test_a_huge_amount_is_worded_inside_its_bound(self):
        a = self._answers({'big': self._row(top=self._top(item='i' * 200, amount=1e300)),
                           'big_int': self._row(top=self._top(amount=10 ** 200, unit='count'))})
        self.assertTrue(a['big'][1]['top'].endswith('…, 1e+300 SCU'), a['big'][1]['top'])
        self.assertLessEqual(len(a['big'][1]['top']), 80)
        self.assertEqual(a['big_int'][1]['top'], 'Most: Thing, 1e+200 pieces')

    def test_a_count_that_is_no_whole_number_from_0_to_99999_makes_the_ore_null(self):
        entries = {'huge': self._row(blueprints=10 ** 200), 'over': self._row(blueprints=100000),
                   'negative': self._row(blueprints=-4), 'bool': self._row(blueprints=True),
                   'float': self._row(blueprints=5.0), 'kind_huge': self._row(kinds=[{'kind': 'armor', 'count': 10 ** 200}]),
                   'kind_negative': self._row(kinds=[{'kind': 'armor', 'count': -5}]),
                   'kind_unnamed': self._row(kinds=[{'kind': '', 'count': 5}]), 'kinds_text': self._row(kinds='armor'),
                   'kinds_dict': self._row(kinds={'kind': 'armor', 'count': 5}), 'row_is_list': [1, 2]}
        for name, (row, card) in self._answers(entries).items():
            with self.subTest(entry=name):
                self.assertIsNone(row)
                self.assertIsNone(card)
        edge = self._answers({'zero': self._row(blueprints=0), 'max': self._row(blueprints=99999)})
        self.assertEqual((edge['zero'][0]['count'], edge['max'][0]['count']), ('0', '99999'))

    def test_stats_of_the_wrong_shape_make_stats_null(self):
        a = self._answers({'text': self._row(stats='Integrity'), 'number': self._row(stats=[3]),
                           'missing': {k: v for k, v in self._row().items() if k != 'stats'}})
        for name, (row, card) in a.items():
            with self.subTest(entry=name):
                self.assertIsNone(card['stats'])
                self.assertEqual(card['top'], 'Most: Thing, 2.08 SCU')

    def test_every_worded_line_stays_inside_its_bound(self):
        """kinds and top within 80 characters whatever the names, and when the room for the item is 0 or
        less; the cut itself gives nothing at a width under 1."""
        big = {'blueprints': 99999, 'kinds': [{'kind': 'k' * 10000, 'count': 99999}] * 3,
               'stats': ['s' * 10000] * 4, 'no_effect': 0,
               'top': [{'item': 'i' * 10000, 'slot': 'S', 'amount': 9999999.5, 'unit': 'SCU'}]}
        row, card = self._answers({'Big': big})['Big']
        for k, v in list(row.items()) + list(card.items()):
            if isinstance(v, str):
                self.assertLessEqual(len(v), 80, k)
        self.assertTrue(card['top'].endswith('…, 9999999.5 SCU'), card['top'])
        cut = self.refdata._cut_line
        self.assertEqual((cut('abc', 0), cut('abc', -5), cut('abc', 1), cut('abc', 3)), ('', '', '…', 'abc'))
        with mock.patch.object(self.refdata, 'CRAFT_TEXT', 10):            # no room left for the item at all
            c = self.refdata.RefData(self.dir).crafts('Big', card=True)
        self.assertLessEqual(len(c['top']), 10)
        self.assertLessEqual(len(c['kinds']), 10)
        self.assertEqual(self.refdata._amount_text(1e-7, 'SCU'), '0.0000001 SCU')
        self.assertEqual(self.refdata._amount_text(1e-12, 'SCU'), '1e-12 SCU')

    def test_the_committed_table(self):
        doc = load('crafting.json')
        r = self.refdata.RefData(REF)
        for ore, e in doc['ores'].items():
            with self.subTest(ore=ore):
                c = r.crafts(ore, card=True)
                self.assertEqual((c['count'], r.crafts(ore)['value']), (str(e['blueprints']), e['blueprints']))
                for k in ('kinds', 'stats', 'top'):
                    self.assertTrue(c[k] is None or len(c[k]) <= 80, k)


# ====================================================================== mining modules (plan T544)
MINING_EXPECTED = {   # The table of T1073 (DECISIONS PG-36, the user's default of Dec 19), each entry whole as the
    # second calculation gives it: PLAN T544 3.2's formulas coded apart from build_reference.py (T1073's notes,
    # indep.py, T689's carried on with the Focus III's record figures, power x0.95 and window +40 %), on ores.json's
    # compositions. The same code with the rule of Dec 13 gave all 26 entries of the table before (T689, T660). The
    # Golem Teach's Special's Pitman: Rieger-C3 + Focus III; two Rieger-C3 (1.25 / 0.95 = 1.32 times on every ore);
    # one Overrun and one Deluge (crafted, always on) where they reach at least 1.05 times as far as those (8 ores);
    # two Surge, fired; on the four hardest ores the Overrun + Deluge fitted for the trip, two Surge, fired, and the
    # Sabir on top of them, as before. Since T1089 (DECISIONS PG-38, the user's sets of Dec 21) Taranite starts from two
    # Rieger-C3 and Hephaestanite from two Focus III (the rule's `by_ore`), their rungs measured against those; their
    # two entries from the same code with `by_ore` added (T1089's notes, indep.py), which agrees with all 26 entries.
    # Copper and Corundum start from two Focus III since Dec 24 (the lead's recommendation on the user's ask), worked out by hand.
    'Agricium': '{"rock":"MineableRock_AsteroidUncommon_Agricium","resistance":0.47,"instability":242,"window_pct":3.5,"bare_reach":8036,"setup":{"modules":["Rieger-C3","Focus III"],"reach":9543,"reach_active":null,"seconds":33,"window_pct":4.9,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Overrun","Deluge"],"ratio":1.5,"fire":null},{"modules":["Surge","Surge"],"ratio":2.67,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Rieger-C3"]}}',
    'Aluminum': '{"rock":"MineableRock_AsteroidCommon_Aluminum","resistance":0.021,"instability":4,"window_pct":14.0,"bare_reach":18985,"setup":{"modules":["Rieger-C3","Focus III"],"reach":22544,"reach_active":null,"seconds":33,"window_pct":19.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":1.91,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Aslarite': '{"rock":"MineableRock_AsteroidUncommon_Aslarite","resistance":0.469,"instability":474,"window_pct":7.5,"bare_reach":8068,"setup":{"modules":["Rieger-C3","Focus III"],"reach":9581,"reach_active":null,"seconds":33,"window_pct":10.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Overrun","Deluge"],"ratio":1.5,"fire":null},{"modules":["Surge","Surge"],"ratio":2.66,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Rieger-C3"]}}',
    'Beryl': '{"rock":"MineableRock_AsteroidRare_Beryl","resistance":0.57,"instability":252,"window_pct":3.5,"bare_reach":5606,"setup":{"modules":["Rieger-C3","Focus III"],"reach":6657,"reach_active":null,"seconds":33,"window_pct":4.9,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Overrun","Deluge"],"ratio":1.88,"fire":null},{"modules":["Surge","Surge"],"ratio":3.24,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Overrun","Deluge"]}}',
    'Bexalite': '{"rock":"MineableRock_AsteroidRare_Bexalite","resistance":0.546,"instability":393,"window_pct":7.9,"bare_reach":6195,"setup":{"modules":["Rieger-C3","Focus III"],"reach":7356,"reach_active":null,"seconds":33,"window_pct":11.0,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Overrun","Deluge"],"ratio":1.76,"fire":null},{"modules":["Surge","Surge"],"ratio":3.06,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Overrun","Deluge"]}}',
    'Borase': '{"rock":"MineableRock_AsteroidRare_Borase","resistance":0.37,"instability":65,"window_pct":7.0,"bare_reach":10476,"setup":{"modules":["Rieger-C3","Focus III"],"reach":12440,"reach_active":null,"seconds":33,"window_pct":9.8,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":2.36,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Copper': '{"rock":"MineableRock_AsteroidCommon_Copper","resistance":0,"instability":31,"window_pct":14.0,"bare_reach":19500,"setup":{"modules":["Focus III","Focus III"],"reach":17599,"reach_active":null,"seconds":33,"window_pct":27.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.73,"fire":null},{"modules":["Surge","Surge"],"ratio":2.49,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Focus III","Focus III"]}}',
    'Corundum': '{"rock":"MineableRock_AsteroidCommon_Corundum","resistance":0.082,"instability":31,"window_pct":10.5,"bare_reach":17490,"setup":{"modules":["Focus III","Focus III"],"reach":15785,"reach_active":null,"seconds":33,"window_pct":20.6,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.73,"fire":null},{"modules":["Surge","Surge"],"ratio":2.57,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Focus III","Focus III"]}}',
    'Gold': '{"rock":"MineableRock_AsteroidRare_Gold","resistance":0.487,"instability":363,"window_pct":3.5,"bare_reach":7634,"setup":{"modules":["Rieger-C3","Focus III"],"reach":9065,"reach_active":null,"seconds":33,"window_pct":4.9,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Overrun","Deluge"],"ratio":1.55,"fire":null},{"modules":["Surge","Surge"],"ratio":2.74,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Overrun","Deluge"]}}',
    'Hephaestanite': '{"rock":"MineableRock_AsteroidCommon_Hephaestanite","resistance":0,"instability":268,"window_pct":8.6,"bare_reach":19500,"setup":{"modules":["Focus III","Focus III"],"reach":17599,"reach_active":null,"seconds":33,"window_pct":16.9,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.73,"fire":null},{"modules":["Surge","Surge"],"ratio":2.49,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Focus III","Focus III"]}}',
    'Ice': '{"rock":"MineableRock_AsteroidCommon_Ice","resistance":0,"instability":0,"window_pct":9.1,"bare_reach":19500,"setup":{"modules":["Rieger-C3","Focus III"],"reach":23156,"reach_active":null,"seconds":33,"window_pct":12.6,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":1.89,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Iron': '{"rock":"MineableRock_AsteroidCommon_Iron","resistance":0,"instability":36,"window_pct":14.0,"bare_reach":19500,"setup":{"modules":["Rieger-C3","Focus III"],"reach":23156,"reach_active":null,"seconds":33,"window_pct":19.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":1.89,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Laranite': '{"rock":"MineableRock_AsteroidUncommon_Laranite","resistance":0.383,"instability":248,"window_pct":10.9,"bare_reach":10157,"setup":{"modules":["Rieger-C3","Focus III"],"reach":12062,"reach_active":null,"seconds":33,"window_pct":15.1,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":2.39,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Lindinium': '{"rock":"MineableRock_AsteroidEpic_Lindinium","resistance":0.664,"instability":620,"window_pct":13.2,"bare_reach":3306,"setup":{"modules":["Overrun","Deluge"],"reach":10803,"reach_active":null,"seconds":33,"window_pct":13.2,"fire":null},"trip":true,"harder":[{"modules":["Surge","Surge"],"ratio":1.65,"fire":["Surge","Surge"]}],"gadget":{"name":"Sabir","ratio":2.86,"with":["Surge","Surge"]},"computed":{"target_mass":12000,"modules":["Surge","Surge"]}}',
    'Ouratite': '{"rock":"MineableRock_AsteroidEpic_Ouratite","resistance":0.553,"instability":422,"window_pct":5.4,"bare_reach":6011,"setup":{"modules":["Rieger-C3","Focus III"],"reach":7138,"reach_active":null,"seconds":33,"window_pct":7.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Overrun","Deluge"],"ratio":1.8,"fire":null},{"modules":["Surge","Surge"],"ratio":3.11,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Overrun","Deluge"]}}',
    'Quantainium': '{"rock":"MineableRock_AsteroidLegendary_Quantainium","resistance":0.765,"instability":646,"window_pct":3.5,"bare_reach":848,"setup":{"modules":["Overrun","Deluge"],"reach":8971,"reach_active":null,"seconds":33,"window_pct":3.5,"fire":null},"trip":true,"harder":[{"modules":["Surge","Surge"],"ratio":1.55,"fire":["Surge","Surge"]}],"gadget":{"name":"Sabir","ratio":3.22,"with":["Surge","Surge"]},"computed":{"target_mass":12000,"modules":["Surge","Surge"]}}',
    'Quartz': '{"rock":"MineableRock_AsteroidCommon_Quartz","resistance":0,"instability":47,"window_pct":8.7,"bare_reach":19500,"setup":{"modules":["Rieger-C3","Focus III"],"reach":23156,"reach_active":null,"seconds":33,"window_pct":12.0,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":1.89,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Riccite': '{"rock":"MineableRock_AsteroidEpic_Riccite","resistance":0.755,"instability":557,"window_pct":3.5,"bare_reach":1104,"setup":{"modules":["Overrun","Deluge"],"reach":9161,"reach_active":null,"seconds":33,"window_pct":3.5,"fire":null},"trip":true,"harder":[{"modules":["Surge","Surge"],"ratio":1.56,"fire":["Surge","Surge"]}],"gadget":{"name":"Sabir","ratio":3.18,"with":["Surge","Surge"]},"computed":{"target_mass":12000,"modules":["Surge","Surge"]}}',
    'Savrilium': '{"rock":"MineableRock_AsteroidLegendary_Savrilium_RCD_large","resistance":0.766,"instability":701,"window_pct":3.5,"bare_reach":839,"setup":{"modules":["Overrun","Deluge"],"reach":8964,"reach_active":null,"seconds":33,"window_pct":3.5,"fire":null},"trip":true,"harder":[{"modules":["Surge","Surge"],"ratio":1.55,"fire":["Surge","Surge"]}],"gadget":{"name":"Sabir","ratio":3.22,"with":["Surge","Surge"]},"computed":{"target_mass":12000,"modules":["Surge","Surge"]}}',
    'Silicon': '{"rock":"MineableRock_AsteroidCommon_Silicon","resistance":0,"instability":59,"window_pct":8.7,"bare_reach":19500,"setup":{"modules":["Rieger-C3","Focus III"],"reach":23156,"reach_active":null,"seconds":33,"window_pct":12.0,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":1.89,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Stileron': '{"rock":"MineableRock_AsteroidLegendary_Stileron","resistance":0.551,"instability":592,"window_pct":7.6,"bare_reach":6064,"setup":{"modules":["Rieger-C3","Focus III"],"reach":7201,"reach_active":null,"seconds":33,"window_pct":10.6,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Overrun","Deluge"],"ratio":1.79,"fire":null},{"modules":["Surge","Surge"],"ratio":3.1,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Overrun","Deluge"]}}',
    'Taranite': '{"rock":"MineableRock_AsteroidRare_Taranite","resistance":0.452,"instability":504,"window_pct":8.3,"bare_reach":8491,"setup":{"modules":["Rieger-C3","Rieger-C3"],"reach":13267,"reach_active":null,"seconds":33,"window_pct":8.1,"fire":null},"trip":false,"harder":[{"modules":["Overrun","Deluge"],"ratio":1.11,"fire":null},{"modules":["Surge","Surge"],"ratio":1.97,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Rieger-C3"]}}',
    'Tin': '{"rock":"MineableRock_AsteroidCommon_Tin","resistance":0,"instability":4,"window_pct":11.1,"bare_reach":19500,"setup":{"modules":["Rieger-C3","Focus III"],"reach":23156,"reach_active":null,"seconds":33,"window_pct":15.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":1.89,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Titanium': '{"rock":"MineableRock_AsteroidUncommon_Titanium","resistance":0.21,"instability":37,"window_pct":14.0,"bare_reach":14384,"setup":{"modules":["Rieger-C3","Focus III"],"reach":17081,"reach_active":null,"seconds":33,"window_pct":19.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":2.09,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Torite': '{"rock":"MineableRock_AsteroidUncommon_Torite","resistance":0.242,"instability":396,"window_pct":3.5,"bare_reach":13602,"setup":{"modules":["Rieger-C3","Focus III"],"reach":16153,"reach_active":null,"seconds":33,"window_pct":4.9,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":2.13,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
    'Tungsten': '{"rock":"MineableRock_AsteroidUncommon_Tungsten","resistance":0.106,"instability":30,"window_pct":14.0,"bare_reach":16924,"setup":{"modules":["Rieger-C3","Focus III"],"reach":20097,"reach_active":null,"seconds":33,"window_pct":19.4,"fire":null},"trip":false,"harder":[{"modules":["Rieger-C3","Rieger-C3"],"ratio":1.32,"fire":null},{"modules":["Surge","Surge"],"ratio":1.98,"fire":["Surge","Surge"]}],"gadget":null,"computed":{"target_mass":12000,"modules":["Rieger-C3","Focus III"]}}',
}
MINING_NOT_SHIP = {   # every listed ore with no ship rock, and its rocks' classes (plan T657 3.3) [game]
    'Aphorite': ['hand'], 'Beradom': ['vehicle'], 'Carinite': ['hand', 'vehicle'], 'Carinite (Pure)': ['hand', 'ship'],
    'Dolivine': ['hand'], 'Feynmaline': ['vehicle'], 'Glacosite': ['vehicle'], 'Hadanite': ['hand'],
    'Jaclium': ['hand'], 'Janalite': ['hand'], 'Sadaryx': ['hand'], 'Saldynium': ['hand']}
MINING_HARDEST = ('Lindinium', 'Quantainium', 'Riccite', 'Savrilium')   # the trip pair and the Sabir (PG-28)
MINING_BY_ORE = {'Taranite': ['Rieger-C3', 'Rieger-C3'], 'Hephaestanite': ['Focus III', 'Focus III'],   # PG-38, Dec 21
                 'Copper': ['Focus III', 'Focus III'], 'Corundum': ['Focus III', 'Focus III']}         # and Dec 24
# The tools' figures as the records give them (plan T657 NOTES 3, read again by T660) [game].
MINING_TOOLS = {
    'ship': {'name': "Golem Teach's Special", 'record': 'DRAK_Golem_Teach', 'laser': 'Mining_Laser_DRAK_Golem_S1',
             'laser_name': 'Pitman Mining Laser'},
    'vehicle': {'name': 'ATLS GEO', 'record': 'ARGO_ATLS_GEO', 'laser': 'Mining_Laser_SHIN_Klein_S0',
                'laser_name': 'Lawson Mining Laser', 'power': 0.8, 'resistance': -40, 'instability': 30, 'window': 40,
                'rate': 0, 'slots': 0, 'low_power': {'record': 'Mining_Modules_VehicleMod_ARGOGeo', 'factor': 0.15}},
    'hand': {'name': 'Pyro RYT Multi-Tool with the OreBit Mining Attachment', 'record': 'grin_multitool_01',
             'head': 'grin_multitool_01_mining', 'power': 0.1},
    'hand_first': 'hand'}


def mining_tool_records():
    """Stand-in records for read_mining_tools, shaped as the game's (T660 read them on Dec 12): {full name: (struct,
    data)} for _SlotDC. The ATLS GEO holds the Lawson one loadout level down; the multi-tool's port takes a Utility
    attachment tagged grin_multitool_01."""
    def ecd(**comps):
        return ('EntityClassDefinition', {'Components': [dict(v, _type=k) for k, v in comps.items()]})

    def mods(*pairs):
        return {'modifiers': [{'_type': 'ItemWeaponModifiersParams', 'fireActionIndex': i,
                               'weaponModifier': {'weaponStats': {'damageMultiplier': m}}} for i, m in pairs]}

    def pct(v):
        return {'value': v}

    laser_mods = {'resistanceModifier': pct(-40), 'laserInstability': pct(30),
                  'optimalChargeWindowSizeModifier': pct(40), 'optimalChargeWindowRateModifier': pct(0)}
    recs = {
        'DRAK_Golem_Teach': ecd(),
        'ARGO_ATLS_GEO': ecd(SEntityComponentDefaultLoadoutParams={'loadout': {'entries': [
            {'itemPortName': 'Seat_ItemPort', 'entityClassReference': 'EntityClassDefinition.Seat'},
            {'itemPortName': 'arm', 'entityClassReference': None, 'loadout': {'entries': [
                {'itemPortName': 'RightHandWeapon_ItemPort',
                 'entityClassReference': 'EntityClassDefinition.Mining_Laser_SHIN_Klein_S0'}]}}]}}),
        'Mining_Laser_SHIN_Klein_S0': ecd(
            SAttachableComponentParams={'AttachDef': {'Localization': {'Name': '@laser_lawson'}}},
            SEntityComponentMiningLaserParams={'throttleMinimum': 0.2, 'miningLaserModifiers': laser_mods,
                                               'filterParams': {}},
            SCItemWeaponComponentParams={'fireActions': [
                {'damagePerSecond': {'DamageEnergy': 0.8}, 'hitType': 'ElectricArc'},
                {'_type': 'SWeaponActionGatheringBeamParams'}]},
            SItemPortContainerComponentParams={'Ports': [{'Flags': 'invisible uneditable',
                                                          'Types': [{'Type': 'UNDEFINED', 'SubTypes': ['Gun']}]}]}),
        'Mining_Modules_VehicleMod_ARGOGeo': ecd(EntityComponentAttachableModifierParams=mods((0, 0.15), (1, 1.0))),
        'Mining_Module_Extract_Only': ecd(
            SAttachableComponentParams={'AttachDef': {'Type': 'MiningModifier', 'Tags': 'grin_multitool_01'}},
            EntityComponentAttachableModifierParams=mods((1, 0.5))),
        'grin_multitool_01': ecd(
            SCItemWeaponComponentParams={'fireActions': [
                {'name': 'Heal'},
                {'name': 'Mining beam and scanning', 'weaponActions': [{'damagePerSecond': {'DamageEnergy': 0.1}}]}]},
            SItemPortContainerComponentParams={'Ports': [
                {'Name': 'magazine_attach', 'RequiredPortTags': 'grin_multitool_energy_01',
                 'Types': [{'Type': 'WeaponAttachment', 'SubTypes': ['Magazine']}]},
                {'Name': 'module_attach', 'RequiredPortTags': 'grin_multitool_01',
                 'Types': [{'Type': 'WeaponAttachment', 'SubTypes': ['Utility']}]}]}),
        'grin_multitool_01_mining': ecd(SAttachableComponentParams={'AttachDef': {
            'Type': 'WeaponAttachment', 'SubType': 'Utility', 'Tags': 'grin_multitool_01'}}),
        'grin_other_tool_head': ecd(SAttachableComponentParams={'AttachDef': {
            'Type': 'WeaponAttachment', 'SubType': 'Utility', 'Tags': 'grin_multitool_02'}}),
    }
    return {'EntityClassDefinition.' + k: v for k, v in recs.items()}
# PLAN.md 3.1's table, the figures of the record [game]: kind, seconds, charges, fracture power, extraction power,
# resistance, instability, window, optimal rate, overcharge rate, shatter, inert filter (percents as the record).
MINING_MODULES = {
    'Rieger-C3': ('Mining_Modules_Passive_Rieger_MK3', 'passive', None, None, 1.25, 1, 0, 0, -1, 0, 0, 0, 0),
    'Torrent III': ('Mining_Modules_Passive_Torrent_MK3', 'passive', None, None, 1, 1, 0, 0, -1, 45, 0, 0, 0),
    'Focus III': ('Mining_Modules_Passive_Focus_MK3', 'passive', None, None, 0.95, 1, 0, 0, 40, 0, 0, 0, 0),
    'Surge': ('Mining_Modules_Active_Surge', 'active', 15, 7, 1.5, 1, -15.5, 10, 0, 0, 0, 0, 0),
    'Overrun': ('Mining_Modules_Passive_Overrun', 'passive', None, None, 1.02, 0.85, -24.8, 0, 0, 0, 0, 0, 0),
    'Stampede': ('Mining_Modules_Active_Stampede', 'active', 30, 6, 1.35, 0.85, 0, -10, 0, 0, 0, -10, 0),
}
MINING_MODULE_KEYS = ('record', 'kind', 'seconds', 'charges', 'power', 'extraction', 'resistance', 'instability',
                      'window', 'rate', 'overcharge', 'shatter', 'filter')
# The Golem Teach's Special's laser (DECISIONS PG-26), the Golem's Pitman, as its record gives it [game] (the same
# figures as the table of before T564).
MINING_LASER = {'record': 'Mining_Laser_DRAK_Golem_S1', 'name': 'Pitman Mining Laser', 'power': 3900,
                'extraction': 1295, 'throttle_min': 0.2, 'slots': 2, 'resistance': 25, 'instability': 35,
                'window': 40, 'rate': -40, 'filter': 40}
# A head of one slot no ship the user keeps can fit (the Prospector's, DECISIONS PG-24, superseded by PG-26), as T570
# read its record [game]. The tests put a rule for it beside the Pitman's (S1_RULE) to check the mechanism of
# PG-25 that stays: a rule kept for a head that is not fitted is checked at each build, and a switch of head is
# one field.
MINING_LASER_S1 = {'record': 'Mining_Laser_SHIN_Hofstede_S1', 'name': 'Hofstede-S1 Mining Laser', 'power': 2600,
                   'extraction': 1295, 'throttle_min': 0.05, 'slots': 1, 'resistance': -30, 'instability': 10,
                   'window': 60, 'rate': 20, 'filter': 30}
S1_RULE = {'default': ['Rieger-C3'], 'harder': [['Surge']]}


class _MiningBase(unittest.TestCase):
    """The committed mining.json and its inputs; the rule is run with no Data.p4k."""

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()
        cls.doc = load('mining.json')
        cls.raw = load('mining.hand.json')                     # the file: `laser` and a rule for each owned head
        cls.hand = cls.br.fitted_mining_hand(cls.raw)          # the fitted head's rule, as mining_table takes it
        cls.ores = load('ores.json')['ores']
        g = cls.doc['rule']['gadget']
        cls.gadgets = {g['name']: {k: v for k, v in g.items() if k != 'under'}} if g else {}

    def table(self, **hand):
        return self.body(**hand)['ores']

    def body(self, **hand):
        h = dict(self.hand, **hand)
        return self.br.mining_table(self.ores, self.doc['laser'], self.doc['modules'], self.gadgets,
                                    self.doc['params'], h, self.doc['tools'])

    def ship(self, ores):
        return {n: v for n, v in ores.items() if v['mode'] == 'ship'}

    def two_heads(self):
        """The committed hand file with a rule for the Hofstede-S1 beside the Pitman's: a file that keeps two
        heads (DECISIONS PG-25's mechanism)."""
        return dict(self.raw, rules=dict(self.raw['rules'], **{MINING_LASER_S1['record']: S1_RULE}))

    def s1_table(self, **changes):
        """The ores with the Hofstede-S1 fitted from a file that keeps two heads: S1_RULE on its record's
        figures."""
        h = dict(self.br.fitted_mining_hand(self.two_heads(), MINING_LASER_S1['record']), **changes)
        return self.br.mining_table(self.ores, MINING_LASER_S1, self.doc['modules'], self.gadgets, self.doc['params'],
                                    h)['ores']

    def build(self, hand):
        """build_mining over a whole hand file, with the readers of Data.p4k replaced by the committed figures (each
        laser's by its record: the Pitman's and the Hofstede-S1's)."""
        lasers = {MINING_LASER['record']: MINING_LASER, MINING_LASER_S1['record']: MINING_LASER_S1}

        def laser(game, short):
            if short not in lasers:
                raise self.br.MiningHandError('laser %r is no mining laser record' % (short,))
            return lasers[short]

        with mock.patch.object(self.br, 'read_mining_laser', laser), \
                mock.patch.object(self.br, 'read_mining_modules', lambda game: self.doc['modules']), \
                mock.patch.object(self.br, 'read_mining_gadgets', lambda game: self.gadgets), \
                mock.patch.object(self.br, 'read_mining_params', lambda game: self.doc['params']), \
                mock.patch.object(self.br, 'read_mining_tools',
                                  lambda game, hand, laser: dict(self.doc['tools'], ship=dict(
                                      self.doc['tools']['ship'], laser=laser['record'], laser_name=laser['name']))):
            return self.br.build_mining(None, self.ores, hand)


class MiningTable(_MiningBase):

    def test_shape(self):
        self.assertEqual(set(self.doc), {'_meta', 'params', 'laser', 'modules', 'rule', 'tools', 'flown',
                                         'target_mass', 'mass_proven', 'ores'})
        self.assertEqual(len(self.doc['modules']), 29)
        self.assertEqual(sorted(self.doc['ores']), sorted(n for n, o in self.ores.items() if o.get('found')))
        self.assertEqual(len(self.doc['ores']), 38)   # 38 since T655: five ores placed only by slot presets
        self.assertEqual(self.doc['target_mass'], self.hand['target_mass'])
        self.assertIs(self.doc['mass_proven'], self.hand['mass_proven'])
        self.assertIn('mining.hand.json', self.doc['_meta']['generated_by'])
        self.assertIn('UNPROVEN', self.doc['_meta']['lookup'])

    def test_every_ship_ore_has_the_plans_figures(self):
        ores = self.doc['ores']
        self.assertEqual(sorted(self.ship(ores)), sorted(MINING_EXPECTED))
        for name, text in MINING_EXPECTED.items():
            want, got = json.loads(text), ores[name]
            with self.subTest(ore=name):
                self.assertAlmostEqual(got['resistance'], want['resistance'], places=3)
                for k in ('rock', 'instability', 'window_pct', 'bare_reach', 'setup', 'trip', 'gadget', 'computed'):
                    self.assertEqual(got[k], want[k], k)
                self.assertEqual([h['modules'] for h in got['harder']], [h['modules'] for h in want['harder']])
                self.assertEqual([h['fire'] for h in got['harder']], [h['fire'] for h in want['harder']])
                for a, b in zip(got['harder'], want['harder']):
                    self.assertAlmostEqual(a['ratio'], b['ratio'], delta=0.0051)

    def test_hand_and_vehicle_ores_take_no_module(self):
        """Plan T657 5.3: every listed ore with no ship rock is "hand" or "vehicle" with no setup, and `modes` names
        every class of its rocks (Carinite both; Carinite (Pure) a ship rock 5.0 places nowhere)."""
        self.assertEqual(sorted(n for n, v in self.doc['ores'].items() if v['mode'] != 'ship'), sorted(MINING_NOT_SHIP))
        for name, modes in MINING_NOT_SHIP.items():
            with self.subTest(ore=name):
                self.assertIn(self.doc['ores'][name]['mode'], ('hand', 'vehicle'))
                self.assertEqual(self.doc['ores'][name]['modes'], modes)
                self.assertIsNone(self.doc['ores'][name]['setup'])
                self.assertIsNone(self.doc['ores'][name]['gadget'])
        self.assertEqual(self.doc['ores']['Carinite']['mode'], 'hand')       # its first found row's

    def test_the_tools_are_the_records(self):
        """Plan T657 5.3 (L2): the tools' figures as the records give them: the Lawson's beam 0.8, resistance -40 %,
        instability +30 %, window +40 %, no module port a player can use, the ATLS GEO Module's 0.15 on the fracture
        beam, the multi-tool's mining beam 0.1; the user's answer of Dec 12: the multi-tool first."""
        self.assertEqual(self.doc['tools'], MINING_TOOLS)
        self.assertEqual(self.doc['tools']['ship']['laser'], self.doc['laser']['record'])
        self.assertEqual(self.doc['tools']['ship']['laser_name'], self.doc['laser']['name'])
        self.assertEqual(self.doc['flown'], self.raw['flown'])
        self.assertEqual(self.doc['flown']['Iron']['when'], '2026-12-12')

    def test_module_figures_are_the_records(self):
        for name, row in MINING_MODULES.items():
            with self.subTest(module=name):
                self.assertEqual(dict(zip(MINING_MODULE_KEYS, row)), self.doc['modules'][name])
        for name, m in self.doc['modules'].items():
            with self.subTest(module=name):
                self.assertNotIn(' Module', name)
                self.assertEqual(m['kind'] == 'passive', m['seconds'] is None and m['charges'] is None)

    def test_laser_figures_are_the_records(self):
        self.assertEqual(self.doc['laser'], MINING_LASER)

    def test_the_plans_review_cases(self):
        """PLAN.md 9: the walk's order and sign, the clamp, a rung only when it beats the rungs before, the
        least-reach rock."""
        ores = self.doc['ores']
        self.assertAlmostEqual(ores['Tungsten']['resistance'], 0.11, places=2)     # 0.106, not 0
        self.assertEqual(ores['Quantainium']['bare_reach'], 848)
        self.assertNotIn(['Overrun', 'Overrun'], [h['modules'] for h in ores['Iron']['harder']])
        self.assertEqual(ores['Savrilium']['bare_reach'], 839)

    def test_the_rule_of_pg_36(self):
        """DECISIONS PG-36 (the user, Dec 19), which keeps PG-28's ladder (plan T657 L3, Dec 12; amended Dec 13) past its
        first rung: the Golem Teach's Special's Pitman, two slots: Rieger-C3 + Focus III by default; two Rieger-C3, the
        spare in the Focus III's place, 1.32 times as far (1.25 / 0.95) on the 20 ores that start from the default (22
        until Taranite and Hephaestanite took sets of their own, PG-38: test_the_rule_of_pg_38); one Overrun and one
        Deluge, the pair the user crafts, where they reach at least 1.05 times as far as the two Rieger-C3 (7 of those
        ores; Laranite's x1.0025 is under it) and fitted for the trip to the four hardest, where the laser alone keeps
        under a quarter of its power; two Surge, fired, on all 24; the Sabir on the four hardest, last, on top of the
        Surges."""
        self.assertEqual(self.raw['laser'], 'Mining_Laser_DRAK_Golem_S1')
        self.assertEqual(self.raw['rules'], {'Mining_Laser_DRAK_Golem_S1': {
            'default': ['Rieger-C3', 'Focus III'],
            'harder': [['Rieger-C3', 'Rieger-C3'], ['Overrun', 'Deluge'], ['Surge', 'Surge']],
            'trip': {'modules': ['Overrun', 'Deluge'], 'under': 0.25},
            'by_ore': MINING_BY_ORE}})
        self.assertEqual(self.doc['laser']['slots'], 2)
        pair, riegers = ['Overrun', 'Deluge'], ['Rieger-C3', 'Rieger-C3']
        crafted = {'Taranite', 'Aslarite', 'Agricium', 'Gold', 'Bexalite', 'Stileron', 'Ouratite', 'Beryl'}
        ships = self.ship(self.doc['ores'])
        self.assertEqual(len(ships), 26)
        for name, v in ships.items():
            if name in MINING_BY_ORE:
                continue                                                          # their own sets (PG-38)
            with self.subTest(ore=name):
                hardest = name in MINING_HARDEST
                self.assertIs(v['trip'], hardest)
                self.assertEqual(v['setup']['modules'], pair if hardest else ['Rieger-C3', 'Focus III'])
                rungs = [(h['modules'], h['fire']) for h in v['harder']]
                self.assertEqual(rungs, ([] if hardest else [(riegers, None)]) + ([(pair, None)] if name in crafted else [])
                                 + [(['Surge', 'Surge'], ['Surge', 'Surge'])])
                if not hardest:
                    self.assertEqual(v['harder'][0]['ratio'], 1.32)                       # 1.25 / 0.95
                kept = 1 - min(1.0, v['resistance'] * (1 + self.doc['laser']['resistance'] / 100.0))
                self.assertEqual(kept < self.hand['gadget_under'], hardest)
                self.assertEqual(kept < self.hand['trip']['under'], hardest)
                self.assertEqual(v['gadget'] is not None, hardest)
                if v['gadget']:
                    self.assertEqual((v['gadget']['name'], v['gadget']['with']), ('Sabir', ['Surge', 'Surge']))
                    self.assertGreater(v['gadget']['ratio'], v['harder'][-1]['ratio'])
        self.assertNotIn(pair, [h['modules'] for h in ships['Laranite']['harder']])   # x1.0025, under MINING_RUNG_MIN
        self.assertEqual((ships['Iron']['setup']['modules'], [h['ratio'] for h in ships['Iron']['harder']]),
                         (['Rieger-C3', 'Focus III'], [1.32, 1.89]))
        self.assertEqual((ships['Iron']['window_pct'], ships['Iron']['setup']['window_pct']), (14.0, 19.4))  # x0.99 x1.4

    def test_a_trip_pair_takes_the_defaults_place_on_the_hardest_ores_only(self):
        """The rule's `trip` (PG-28; Overrun + Deluge since Dec 13): with no trip the four hardest start from the
        default (Rieger-C3 + Focus III since Dec 19, PG-36) and keep the crafted pair's rung, after the two Rieger-C3; a trip
        with `under` 0 is fitted nowhere; the rungs and the gadget are measured against the fitted set; a gadget with no
        rung listed rides on the fitted set."""
        none = self.ship(self.table(trip=None))
        for name in MINING_HARDEST:
            with self.subTest(ore=name):
                self.assertEqual(none[name]['setup']['modules'], ['Rieger-C3', 'Focus III'])
                self.assertIs(none[name]['trip'], False)
                self.assertEqual([h['modules'] for h in none[name]['harder']],
                                 [['Rieger-C3', 'Rieger-C3'], ['Overrun', 'Deluge'], ['Surge', 'Surge']])
                ratio = self.doc['ores'][name]['harder'][0]['ratio']          # the Surges against the pair
                self.assertAlmostEqual(ratio, none[name]['harder'][2]['ratio'] / none[name]['harder'][1]['ratio'],
                                       delta=0.02)
        self.assertEqual([n for n, v in self.table(trip={'modules': ['Overrun', 'Deluge'], 'under': 0.01}).items()
                          if v.get('trip')], [])
        bare = self.ship(self.table(harder=[]))
        for name in MINING_HARDEST:
            self.assertEqual(bare[name]['gadget']['with'], ['Overrun', 'Deluge'])

    def test_the_rule_of_pg_38(self):
        """DECISIONS PG-38 (the user, Dec 21, 2026: Rieger-C3 + Focus III is too much for Hephaestanite and too little
        for Taranite): the Pitman's rule names a set of its own for two ores (`by_ore`): two Rieger-C3 on Taranite, two
        Focus III on Hephaestanite. Each takes the default's place there, the rungs are measured against it (Taranite's
        two Rieger-C3 rung is the fitted set, so it is not listed), and every other ship ore reads as with no `by_ore`;
        with none the two read as the table of PG-36 did."""
        riegers, focus = ['Rieger-C3', 'Rieger-C3'], ['Focus III', 'Focus III']
        self.assertEqual(self.raw['rules']['Mining_Laser_DRAK_Golem_S1']['by_ore'], MINING_BY_ORE)
        self.assertEqual(self.doc['rule']['by_ore'], MINING_BY_ORE)
        before = self.ship(self.table(by_ore={}))
        for ships in (self.ship(self.doc['ores']), self.ship(self.table())):   # the committed table and the rule now
            tar, hep = ships['Taranite'], ships['Hephaestanite']
            self.assertEqual((tar['setup']['modules'], hep['setup']['modules']), (riegers, focus))
            self.assertEqual((tar['trip'], hep['trip']), (False, False))
            self.assertEqual((tar['setup']['reach'], tar['setup']['window_pct']), (13267, 8.1))    # x1.3158, window x0.98
            self.assertEqual((hep['setup']['reach'], hep['setup']['window_pct']), (17599, 16.9))   # x0.76, window x1.4
            self.assertEqual([(h['modules'], h['ratio'], h['fire']) for h in tar['harder']],
                             [(['Overrun', 'Deluge'], 1.11, None), (['Surge', 'Surge'], 1.97, ['Surge', 'Surge'])])
            self.assertEqual([(h['modules'], h['ratio'], h['fire']) for h in hep['harder']],
                             [(riegers, 1.73, None), (['Surge', 'Surge'], 2.49, ['Surge', 'Surge'])])
            self.assertEqual((tar['computed']['modules'], hep['computed']['modules']), (riegers, focus))
            self.assertEqual((tar['gadget'], hep['gadget']), (None, None))
            for name, v in ships.items():
                if name not in MINING_BY_ORE:
                    self.assertEqual(v, before[name], name)
        for name in MINING_BY_ORE:                                              # with no `by_ore`: PG-36's table
            self.assertEqual(before[name]['setup']['modules'], ['Rieger-C3', 'Focus III'])
            self.assertEqual(before[name]['harder'][0], {'modules': riegers, 'ratio': 1.32, 'fire': None})
        self.assertEqual(before['Taranite']['harder'][1]['ratio'], 1.45)
        self.assertEqual(before['Hephaestanite']['setup']['reach'], 23156)
        self.assertEqual(self.ship(self.table(by_ore=None)), before)             # null: no set of its own

    def test_an_ores_own_set_takes_the_trips_place_too(self):
        """T1089: on an ore `by_ore` names, its set is fitted whatever the trip rule says (`trip` false): the user's word
        for one ore is the most particular rule. The rungs and the gadget are measured against it."""
        riegers = ['Rieger-C3', 'Rieger-C3']
        ships = self.ship(self.table(by_ore={'Lindinium': riegers}))
        lin = ships['Lindinium']
        self.assertEqual((lin['setup']['modules'], lin['trip']), (riegers, False))
        self.assertEqual([h['modules'] for h in lin['harder']], [['Overrun', 'Deluge'], ['Surge', 'Surge']])
        self.assertEqual(lin['gadget']['with'], ['Surge', 'Surge'])
        for name in MINING_HARDEST:
            if name != 'Lindinium':
                self.assertEqual((ships[name]['setup']['modules'], ships[name]['trip']), (['Overrun', 'Deluge'], True))
        self.assertEqual(ships['Taranite']['setup']['modules'], ['Rieger-C3', 'Focus III'])   # by_ore replaced whole

    def test_a_switch_of_head_is_one_field(self):
        """DECISIONS PG-25's mechanism, kept by PG-26: build_mining over the committed hand file, and over the same
        file with a second head's rule beside the Pitman's, gives the committed table; the second file with `laser`
        set to that head, every other field unchanged, gives its rule on that laser."""
        body = {k: v for k, v in self.doc.items() if k != '_meta'}
        self.assertEqual(json.loads(json.dumps(self.build(self.raw))), body)
        self.assertEqual(json.loads(json.dumps(self.build(self.two_heads()))), body)
        s1 = self.build(dict(self.two_heads(), laser=MINING_LASER_S1['record']))
        self.assertEqual(s1['laser'], MINING_LASER_S1)
        self.assertEqual((s1['rule']['default'], s1['rule']['harder']), (['Rieger-C3'], [['Surge']]))
        self.assertEqual(s1['ores'], self.s1_table())

    def test_every_owned_heads_rule_is_checked_at_each_build(self):
        """DECISIONS PG-25's mechanism, kept by PG-26: the rule kept for a head that is not fitted is checked against
        that head's own record (its slots) at each build, so a stale one stops the build naming the head, and a
        switch is always to a rule a build has taken."""
        s1 = MINING_LASER_S1['record']
        for rule, word in (({'default': ['Rieger-C3', 'Focus III'], 'harder': []}, 'is not 1 module names'),
                           ({'default': ['Rieger-C3'], 'harder': [['Surge', 'Surge']]}, '["Surge", "Surge"]'),
                           ({'default': ['Rieger-C9'], 'harder': []}, 'Rieger-C9')):
            with self.subTest(rule=rule):
                with self.assertRaises(self.br.MiningHandError) as cm:
                    self.build(dict(self.raw, rules=dict(self.raw['rules'], **{s1: rule})))
                self.assertIn('rules[%s]' % s1, str(cm.exception))
                self.assertIn(word, str(cm.exception))
        with self.assertRaises(self.br.MiningHandError) as cm:                   # a head with no laser record
            self.build(dict(self.raw, rules=dict(self.raw['rules'],
                                                 Mining_Laser_Nope={'default': ['Surge'], 'harder': []})))
        self.assertIn('rules[Mining_Laser_Nope]', str(cm.exception))

    def test_the_committed_table_is_the_rule_of_todays_inputs(self):
        """mining_table over the committed ores.json, figures and hand file gives the committed table's body: the
        table was rebuilt after the last change to the rule, the hand file or ores.json."""
        body = {k: v for k, v in self.doc.items() if k != '_meta'}
        self.assertEqual(json.loads(json.dumps(self.body())), body)


class MiningRule(_MiningBase):

    def test_one_rung_given_one_rung_out(self):
        for name, v in self.ship(self.table(harder=[['Stampede', 'Stampede']], trip=None)).items():   # not the hand file's;
            # with no trip pair: against two Overrun the Stampedes reach no further on the four hardest
            with self.subTest(ore=name):
                self.assertEqual([h['modules'] for h in v['harder']], [['Stampede', 'Stampede']])
                self.assertEqual(v['harder'][0]['fire'], ['Stampede', 'Stampede'])

    def test_no_rungs(self):
        for name, v in self.ship(self.table(harder=[])).items():
            with self.subTest(ore=name):
                self.assertEqual(v['harder'], [])
                self.assertEqual(v['computed']['modules'], v['setup']['modules'])     # the fitted set (PG-28)
                self.assertEqual(v['setup']['modules'], self.hand['by_ore'].get(name) or (
                    self.hand['trip']['modules'] if name in MINING_HARDEST else self.hand['default']))

    def test_a_rung_is_listed_only_at_1_05_or_more(self):
        """T689 (Dec 13, PG-28's amendment) and T1073 (Dec 19, PG-36): a rung is listed only when its reach over the
        set before it on the ladder (the fitted set, or the rung listed last), as the table rounds a ratio, is
        MINING_RUNG_MIN (1.05) or more: Laranite's Overrun + Deluge would stand after the two Rieger-C3 at the same x1.32
        (x1.0025 of theirs). With no resistance the reach is in proportion to the power, so a set whose power is x1.04
        the fitted set's is a rung at 1.04, and x1.05 one at 1.05. A rung left out moves neither the next rung's bar
        nor the gadget's `with`; with the fitted set's reach 0 (ratio null) a rung that reaches further is still
        listed."""
        self.assertEqual(self.br.MINING_RUNG_MIN, 1.05)
        mods = dict(self.doc['modules'])
        one = dict(mods['Rieger-C3'], power=1.0, window=0)
        mods.update({'One': one, 'P104': dict(one, power=1.04), 'P105': dict(one, power=1.05), 'P103': dict(one, power=1.03)})
        hand = dict(self.hand, default=['One', 'One'], trip=None, gadget=None)

        def rungs(*harder, R=0.0):
            h = dict(hand, harder=[list(p) for p in harder])
            _, listed, _, _, _ = self.br.mining_rule(R, 0.0, self.doc['laser'], mods, self.doc['params'], h)
            return [(r['modules'], r['ratio']) for r in listed]
        self.assertEqual(rungs(['One', 'P104']), [])
        self.assertEqual(rungs(['One', 'P105']), [(['One', 'P105'], 1.05)])
        self.assertEqual(rungs(['One', 'P103'], ['One', 'P104'], ['One', 'P105']), [(['One', 'P105'], 1.05)])
        self.assertEqual(rungs(['One', 'P104'], ['P104', 'P104']), [(['P104', 'P104'], 1.08)])   # 1.04 x 1.04
        self.assertEqual(rungs(['One', 'P104'], R=1.0), [])                       # no reach: none further
        self.assertEqual(rungs(['Overrun', 'Deluge'], R=1.0), [(['Overrun', 'Deluge'], None)])   # the fitted set's is 0
        # over the rung listed before it: x1.248 and x1.26 the fitted set's power are x1.04 and x1.05 that rung's
        mods.update({'P120': dict(one, power=1.2), 'P125': dict(one, power=1.248), 'P126': dict(one, power=1.26)})
        self.assertEqual(rungs(['One', 'P120'], ['One', 'P125']), [(['One', 'P120'], 1.2)])
        for between in ([], [['One', 'P125']]):
            self.assertEqual(rungs(['One', 'P120'], *between, ['One', 'P126']),
                             [(['One', 'P120'], 1.2), (['One', 'P126'], 1.26)])
        riegers, pair, surges = ['Rieger-C3', 'Rieger-C3'], ['Overrun', 'Deluge'], ['Surge', 'Surge']
        self.assertEqual([h['modules'] for h in self.doc['ores']['Laranite']['harder']], [riegers, surges])
        laranite = self.ship(self.table(harder=[pair, surges]))['Laranite']       # straight after the fitted set it is one
        self.assertEqual([(h['modules'], h['ratio']) for h in laranite['harder']], [(pair, 1.32), (surges, 2.39)])

    def test_gadget_under(self):
        self.assertEqual([n for n, v in self.table(gadget_under=0).items() if v['gadget']], [])
        every = self.ship(self.table(gadget_under=1))
        self.assertEqual(sorted(n for n, v in every.items() if v['gadget']),
                         sorted(n for n, v in every.items() if v['resistance'] > 0))
        self.assertEqual([n for n, v in self.table(gadget=None).items() if v['gadget']], [])

    def test_target_mass(self):
        self.assertEqual(self.table(target_mass=12000)['Agricium']['computed'],
                         {'target_mass': 12000, 'modules': ['Rieger-C3', 'Rieger-C3']}, 'the first rung: 12,556')
        self.assertEqual(self.table(target_mass=9500)['Agricium']['computed'],
                         {'target_mass': 9500, 'modules': ['Rieger-C3', 'Focus III']}, 'the default reaches 9,543')
        self.assertEqual(self.table(target_mass=13000)['Agricium']['computed'],
                         {'target_mass': 13000, 'modules': ['Overrun', 'Deluge']}, 'always on, before any fired')
        self.assertEqual(self.table(target_mass=20000)['Agricium']['computed'],
                         {'target_mass': 20000, 'modules': ['Surge', 'Surge']}, 'past both: two Surge, fired')
        self.assertEqual(self.table(target_mass=40000)['Agricium']['computed'],
                         {'target_mass': 40000, 'modules': ['Surge', 'Surge']}, 'none reaches it: the most reach')
        self.assertEqual(self.s1_table(target_mass=10000)['Agricium']['computed'],
                         {'target_mass': 10000, 'modules': ['Rieger-C3']}, 'a head of one slot: the Rieger-C3, 10,900')
        self.assertEqual(self.s1_table(target_mass=12000)['Agricium']['computed'],
                         {'target_mass': 12000, 'modules': ['Surge']}, 'a head of one slot: the Surge, fired')

    def test_two_surge_reach_furthest_of_the_old_pairs(self):
        """DECISIONS PG-26: on the Pitman the user's last rung, two Surge, fired, reaches further than the other
        pairs of the rule of before T564 (Rieger-C3 + Surge, two Overrun, two Rieger-C3) on every ore."""
        surge = {n: v['harder'][0]['ratio'] for n, v in self.ship(self.table(harder=[['Surge', 'Surge']])).items()}
        for pair in (['Rieger-C3', 'Surge'], ['Overrun', 'Overrun'], ['Rieger-C3', 'Rieger-C3']):
            for name, v in self.ship(self.table(harder=[pair])).items():
                with self.subTest(pair=pair, ore=name):
                    if v['harder']:
                        self.assertGreater(surge[name], v['harder'][0]['ratio'])

    def test_an_active_module_counts_only_when_fired(self):
        laser, mods, params = self.doc['laser'], self.doc['modules'], self.doc['params']
        bare = self.br.mining_setup(0.5, 0.2, [], laser, mods, params)
        fired = self.br.mining_setup(0.5, 0.2, ['Surge', 'Surge'], laser, mods, params)
        self.assertEqual((fired['reach'], fired['seconds'], fired['window_pct']),
                         (bare['reach'], bare['seconds'], bare['window_pct']))
        self.assertGreater(fired['reach_active'], 2 * bare['reach'])
        self.assertEqual(fired['fire'], ['Surge', 'Surge'])
        self.assertIsNone(bare['reach_active'])

    def test_the_walk_order_and_the_clamp(self):
        params = self.doc['params']
        els = {'Neg': {'resistance': -1, 'instability': 0, 'window_thinness': 0},
               'Pos': {'resistance': 1, 'instability': 0, 'window_thinness': 0}}
        neg, pos = {'ore': 'Neg', 'min': 50, 'max': 50}, {'ore': 'Pos', 'min': 50, 'max': 50}
        r_first = self.br.mining_rock([neg, pos], els, params)[0]
        r_last = self.br.mining_rock([pos, neg], els, params)[0]
        self.assertAlmostEqual(r_first, 0.5 ** 0.6, places=9)        # a negative part first does nothing
        self.assertAlmostEqual(r_last, 0.5 ** 0.6 * (1 - 0.5 ** 0.6), places=9)
        self.assertEqual(self.br.mining_reach(0.9, 1000, 2.0, params), 0)    # Rmod 1.8 clamps to 1, not below 0

    def test_a_bad_hand_file_stops_with_the_name(self):
        cases = ((dict(harder=[['Overrun', 'Rieger-C9']]), 'Rieger-C9'), (dict(harder=[['Surge']]), '["Surge"]'),
                 (dict(default=[]), 'default'), (dict(default=['Surge', 'Torrent 3']), 'Torrent 3'),
                 (dict(gadget='Sabre'), 'Sabre'), (dict(target_mass='12000'), 'target_mass'),
                 (dict(mass_proven='no'), 'mass_proven'), (dict(extra=1), 'extra'))
        for change, word in cases:
            with self.subTest(change=change):
                with self.assertRaises(self.br.MiningHandError) as cm:
                    self.table(**change)
                self.assertIn(word, str(cm.exception))

    def test_a_bad_trip_tools_or_flown_stops_with_the_name(self):
        """Plan T657 5.2 (L1): each fault of `trip`, `tools` and `flown` stops the rule naming it."""
        tools = self.hand['tools']

        def tool(cls, **change):
            return dict(tools, **{cls: dict(tools[cls], **change)})

        no_name = {k: v for k, v in tools['vehicle'].items() if k != 'name'}
        cases = ((dict(trip={'modules': ['Overrun']}), 'trip'), (dict(trip={'modules': ['Overrun', 'Nope'], 'under': 0.25}), 'Nope'),
                 (dict(trip={'modules': ['Overrun', 'Overrun'], 'under': 0}), 'trip.under'),
                 (dict(trip=['Overrun', 'Overrun']), 'trip'),
                 (dict(tools=None), 'tools null'), (dict(tools=dict(tools, boat={'name': 'X', 'record': 'Y'})), 'boat'),
                 (dict(tools={k: v for k, v in tools.items() if k != 'hand'}), 'tools.hand is missing'),
                 (dict(tools=dict(tools, vehicle=no_name)), 'tools.vehicle has no name'),
                 (dict(tools=tool('ship', record=None)), 'tools.ship.record null'),
                 (dict(tools=tool('hand', head='grin multitool')), 'tools.hand.head'),
                 (dict(tools=tool('ship', name='')), 'tools.ship.name'),
                 (dict(tools=tool('ship', name='x' * 61)), '1 to 60 characters'),
                 (dict(tools=tool('ship', extra=1)), 'tools.ship has unknown key(s) extra'),
                 (dict(tools=dict(tools, hand_first='suit')), 'hand_first "suit"'),
                 (dict(flown=[]), 'flown []'), (dict(flown={'Hadanite': {'when': '2026-12-12', 'text': 'x'}}), 'Hadanite'),
                 (dict(flown={'Iron': {'when': '2026-12-12'}}), 'flown[Iron]'),
                 (dict(flown={'Iron': {'when': '2026-13-12', 'text': 'x'}}), 'flown[Iron].when'),
                 (dict(flown={'Iron': {'when': 'Dec 12', 'text': 'x'}}), 'flown[Iron].when'),
                 (dict(flown={'Iron': {'when': '2026-12-12', 'text': ' '}}), 'flown[Iron].text'),
                 (dict(flown={'Iron': {'when': '2026-12-12', 'text': 'x' * 161}}), 'flown[Iron].text'))
        for change, word in cases:
            with self.subTest(change=change):
                with self.assertRaises(self.br.MiningHandError) as cm:
                    self.table(**change)
                self.assertIn(word, str(cm.exception))
        ok = self.table(flown={'Iron': {'when': '2026-12-12', 'text': 'x' * 160}}, tools=tool('ship', name='x' * 60))
        self.assertEqual(ok['Iron']['setup']['modules'], ['Rieger-C3', 'Focus III'])
        with self.assertRaises(self.br.MiningHandError) as cm:          # a file with no `tools` key at all
            self.br.check_mining_hand({k: v for k, v in self.hand.items() if k != 'tools'}, self.doc['modules'],
                                      self.gadgets, 2)
        self.assertIn('missing key(s) tools', str(cm.exception))

    def test_a_bad_by_ore_stops_with_the_name(self):
        """T1089: each fault of the rule's `by_ore` stops the build naming it: an ore ores.json does not have, an ore no
        ship mines (by hand, or Carinite (Pure), a ship rock no spawn row places), a set of the wrong size for the laser's
        slots, a name that is no module, a `by_ore` that is not a map; and a rule that keeps one for a head that is not
        fitted is checked against that head's slots and ores.json at each build."""
        cases = ((dict(by_ore={'Nopeite': ['Rieger-C3', 'Rieger-C3']}), "'Nopeite', which is no ore of ores.json"),
                 (dict(by_ore={'Hadanite': ['Rieger-C3', 'Rieger-C3']}), "'Hadanite', which no ship mines"),
                 (dict(by_ore={'Carinite (Pure)': ['Rieger-C3', 'Rieger-C3']}), "'Carinite (Pure)', which no ship mines"),
                 (dict(by_ore={'Taranite': ['Rieger-C3']}), 'by_ore[Taranite] ["Rieger-C3"] is not 2 module names'),
                 (dict(by_ore={'Taranite': ['Rieger-C3', 'Rieger-C3', 'Surge']}), 'by_ore[Taranite]'),
                 (dict(by_ore={'Taranite': []}), 'by_ore[Taranite] [] is not 2'),
                 (dict(by_ore={'Taranite': 'Rieger-C3'}), 'by_ore[Taranite] "Rieger-C3"'),
                 (dict(by_ore={'Taranite': ['Rieger-C3', 'Rieger-C9']}), "by_ore[Taranite] names 'Rieger-C9'"),
                 (dict(by_ore=[['Rieger-C3', 'Rieger-C3']]), 'by_ore [["Rieger-C3", "Rieger-C3"]] is not a map'))
        for change, word in cases:
            with self.subTest(change=change):
                with self.assertRaises(self.br.MiningHandError) as cm:
                    self.table(**change)
                self.assertIn(word, str(cm.exception))
        self.assertEqual(self.br.mining_ship_ore(self.ores['Taranite']), True)
        self.assertEqual([self.br.mining_ship_ore(self.ores.get(n)) for n in ('Hadanite', 'Carinite (Pure)', 'Nope')],
                         [False, False, False])
        s1 = MINING_LASER_S1['record']
        for by_ore, word in (({'Nopeite': ['Surge']}, 'Nopeite'), ({'Taranite': ['Surge', 'Surge']}, 'is not 1 module')):
            with self.subTest(head=s1, by_ore=by_ore):
                with self.assertRaises(self.br.MiningHandError) as cm:
                    self.build(dict(self.raw, rules=dict(self.raw['rules'], **{s1: dict(S1_RULE, by_ore=by_ore)})))
                self.assertIn('rules[%s]' % s1, str(cm.exception))
                self.assertIn(word, str(cm.exception))
        ok = self.build(dict(self.raw, rules=dict(self.raw['rules'], **{s1: dict(S1_RULE, by_ore={'Taranite': ['Surge']})})))
        self.assertEqual(ok['rule']['by_ore'], self.doc['rule']['by_ore'])   # the fitted head's
        s1_own = self.build(dict(self.raw, laser=s1, rules=dict(self.raw['rules'],
                                                                **{s1: dict(S1_RULE, by_ore={'Taranite': ['Surge']})})))
        self.assertEqual((s1_own['ores']['Taranite']['setup']['modules'], s1_own['rule']['by_ore']),
                         (['Surge'], {'Taranite': ['Surge']}))
        with self.assertRaises(self.br.MiningHandError) as cm:                  # a key the rule does not know
            self.br.fitted_mining_hand(dict(self.raw, rules={'Mining_Laser_DRAK_Golem_S1': dict(
                self.raw['rules']['Mining_Laser_DRAK_Golem_S1'], by_rock={})}))
        self.assertIn('with an optional "trip" and "by_ore"', str(cm.exception))
        self.assertEqual(self.br.fitted_mining_hand(self.two_heads(), s1)['by_ore'], {})   # a rule with none

    def test_the_tools_are_read_and_checked_against_the_records(self):
        """read_mining_tools over stand-in records (plan T657 5.2, L1, L2): the figures it writes, and each record
        fault named: a record the game lacks, a vehicle laser not in its loadout, a low-power module with no fracture
        multiplier, a hand tool with no mining beam, a head that fits no port of it."""
        dc = _SlotDC(mining_tool_records())

        class FakeGame:
            def __init__(self):
                self.dc = dc

            def label(self, key):
                return {'@laser_lawson': 'Lawson Mining Laser'}.get(key, '')

        laser = {'record': 'Mining_Laser_DRAK_Golem_S1', 'name': 'Pitman Mining Laser'}
        got = self.br.read_mining_tools(FakeGame(), self.hand, laser)
        self.assertEqual(got, MINING_TOOLS)
        tools = self.hand['tools']

        def tool(cls, **change):
            return dict(self.hand, tools=dict(tools, **{cls: dict(tools[cls], **change)}))

        cases = ((tool('ship', record='DRAK_Golem_Nope'), 'tools.ship.record'),
                 (tool('vehicle', laser='Mining_Laser_Elsewhere'), 'not in the default loadout of ARGO_ATLS_GEO'),
                 (tool('vehicle', low_power='DRAK_Golem_Teach'), 'no multiplier for the fracture beam'),
                 (tool('vehicle', low_power='Mining_Module_Extract_Only'), 'no multiplier for the fracture beam'),
                 (tool('hand', record='grin_multitool_01_mining'), 'has no mining beam'),
                 (tool('hand', head='Mining_Module_Extract_Only'), 'fits no port of grin_multitool_01'),
                 (tool('hand', head='grin_other_tool_head'), 'fits no port of grin_multitool_01'))
        for hand, word in cases:
            with self.subTest(word=word):
                with self.assertRaises(self.br.MiningHandError) as cm:
                    self.br.read_mining_tools(FakeGame(), hand, laser)
                self.assertIn(word, str(cm.exception))

    def test_a_bad_hand_file_shape_stops_with_the_name(self):
        """The file's own shape (DECISIONS PG-25, kept by PG-26): `laser` must have a rule in `rules`, and a rule is exactly
        `default` and `harder`; the flat shape of before PG-25 is refused by name."""
        raw, fit = self.raw, self.br.fitted_mining_hand
        cases = ((dict(raw, laser='Mining_Laser_Nope'), 'Mining_Laser_Nope'),
                 (dict(raw, rules=[]), 'rules []'), (dict(raw, rules={}), 'rules {}'),
                 (dict(raw, rules=dict(raw['rules'], X={'default': ['Surge']})), 'rules[X]'),
                 (dict(raw, rules=dict(raw['rules'], X=['Surge'])), 'rules[X]'),
                 (dict(raw, default=['Rieger-C3', 'Focus III']), 'unknown key(s) default'),
                 ({k: v for k, v in raw.items() if k != 'rules'}, 'missing key(s) rules'),
                 ({k: v for k, v in raw.items() if k != 'laser'}, 'missing key(s) laser'),
                 (dict(raw, laser=['Mining_Laser_DRAK_Golem_S1']), 'laser ["Mining_Laser_DRAK_Golem_S1"]'),
                 ({}, 'missing or empty'), (None, 'missing or empty'))
        for hand, word in cases:
            with self.subTest(word=word):
                with self.assertRaises(self.br.MiningHandError) as cm:
                    fit(hand)
                self.assertIn(word, str(cm.exception))
        with self.assertRaises(self.br.MiningHandError) as cm:
            fit(raw, 'Mining_Laser_Nope')
        self.assertIn('Mining_Laser_Nope', str(cm.exception))
        self.assertEqual(set(fit(raw)), set(self.br.MINING_HAND_KEYS))
        self.assertEqual(fit(self.two_heads(), MINING_LASER_S1['record'])['laser'], MINING_LASER_S1['record'])
        with self.assertRaises(self.br.MiningHandError) as cm:        # the committed file keeps the Pitman's alone
            fit(raw, MINING_LASER_S1['record'])
        self.assertIn('Mining_Laser_SHIN_Hofstede_S1', str(cm.exception))

    def test_a_bad_hand_file_ends_the_run_before_any_write(self):
        """mining_or_exit runs in main before write_outputs; a hand file naming no laser stops it there."""

        class FakeDC:
            records = []

            def record(self, rec, depth=8):
                return None

        class FakeGame:
            dc = FakeDC()
            closed = False

            def label(self, key):
                return ''

            def close(self):
                FakeGame.closed = True

        with self.assertRaises(SystemExit) as cm:
            self.br.mining_or_exit(FakeGame(), self.ores, dict(self.raw, laser='Mining_Laser_Nope'))
        self.assertIn('Mining_Laser_Nope', str(cm.exception.code))
        self.assertTrue(FakeGame.closed)
        FakeGame.closed = False                     # a laser with a rule but no record stops it the same way
        with self.assertRaises(SystemExit) as cm:
            self.br.mining_or_exit(FakeGame(), self.ores, dict(self.raw, laser='Mining_Laser_Nope', rules=dict(
                self.raw['rules'], Mining_Laser_Nope=self.raw['rules'][self.raw['laser']])))
        self.assertIn('is no mining laser record', str(cm.exception.code))
        self.assertTrue(FakeGame.closed)
        src = (REF / 'build_reference.py').read_text(encoding='utf-8')
        main = src[src.index('\ndef main('):]
        self.assertLess(main.index('mining_or_exit('), main.index('write_outputs('))


# ====================================================================== slot presets (T655)
class _SlotDC:
    """A DataCore stand-in: `recs` maps a full record name to (struct, data)."""
    def __init__(self, recs):
        self.recs = recs
        self.records = [{'name': n, 'struct': s} for n, (s, _d) in recs.items()]

    def record(self, rec, depth=8):
        name = rec if isinstance(rec, str) else rec['name']
        return self.recs.get(name, (None, None))[1]


class SlotPresets(unittest.TestCase):
    """The places whose own harvestable slots hold a rock (T655): the slot presets' mixes, the filter to ores no
    spawn table places, the spots made for them, and what the committed ores.json says of Sadaryx."""

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()

    def rocks(self):
        return {'Rock_S': {'ore': 'Sadarite', 'mode': 'hand'}, 'Rock_A': {'ore': 'Aphite', 'mode': 'hand'},
                'Rock_V': {'ore': 'Sadarite', 'mode': 'vehicle'}}

    def test_a_config_shares_its_slots_with_everything_it_holds(self):
        cfg = {'subHarvestables': [
            {'harvestableEntityClass': 'EntityClassDefinition.Rock_S', 'relativeProbability': 1.0},
            {'harvestableEntityClass': 'EntityClassDefinition.Crate', 'relativeProbability': 3.0},   # not a rock
            {'harvestable': 'HarvestablePreset.HP_A', 'relativeProbability': 4.0},
            {'harvestableEntityClass': 'EntityClassDefinition.Rock_A', 'relativeProbability': 0.0},   # never
            {'harvestableEntityClass': 'EntityClassDefinition.Rock_V', 'relativeProbability': True}]}  # not a weight
        got = self.br.slot_config_items(cfg, self.rocks(), {'HarvestablePreset.HP_A': 'Rock_A'})
        self.assertEqual(got, [('Rock_S', 1 / 8), ('Rock_A', 4 / 8)])

    def test_a_preset_reads_its_own_configs_and_the_records_they_name(self):
        manual = {'_type': 'SubHarvestableConfigSingleManual', 'subConfigManual': {'subHarvestables': [
            {'harvestableEntityClass': 'EntityClassDefinition.Rock_S', 'relativeProbability': 1.0}]}}
        ref = {'_type': 'SubHarvestableConfigSingleRef', 'subConfigRef': 'SubHarvestableConfigRecord.Common'}
        dc = _SlotDC({
            'SubHarvestableMultiConfigRecord.Slot_X': ('SubHarvestableMultiConfigRecord', {'multiConfig': {
                'defaultConfig': None, 'taggedConfigs': [{'name': 'S minable', 'subConfig': manual},
                                                         {'name': 'Common', 'subConfig': ref}, None]}}),
            'SubHarvestableMultiConfigRecord.Slot_Test': ('SubHarvestableMultiConfigRecord', {'multiConfig': {
                'taggedConfigs': [{'name': 'S minable', 'subConfig': manual}]}}),
            'SubHarvestableMultiConfigRecord.Slot_Empty': ('SubHarvestableMultiConfigRecord', {'multiConfig': {
                'taggedConfigs': [{'name': 'Loot', 'subConfig': {'_type': 'Other'}}]}}),
            'SubHarvestableConfigRecord.Common': ('SubHarvestableConfigRecord', {'subConfig': {'subHarvestables': [
                {'harvestableEntityClass': 'EntityClassDefinition.Rock_S', 'relativeProbability': 1.0},
                {'harvestableEntityClass': 'EntityClassDefinition.Rock_V', 'relativeProbability': 1.0}]}})})
        got = self.br.slot_preset_mixes(dc, self.rocks(), {})
        self.assertEqual(sorted(got), ['Slot_X'])           # a test record and one with no rock are left out
        self.assertEqual(got['Slot_X']['hand'], [{'ore': 'Sadarite', 'rock': 'Rock_S', 'share': 1,
                                                 'slots': ['Common', 'S minable']}])   # the largest share
        self.assertEqual(got['Slot_X']['vehicle'], [{'ore': 'Sadarite', 'rock': 'Rock_V', 'share': 0.5,
                                                    'slots': ['Common']}])

    def test_only_ores_no_spawn_table_places_keep_their_slots(self):
        slot = {'Slot_X': {'hand': [{'ore': 'Sadarite', 'rock': 'Rock_S'}, {'ore': 'Aphite', 'rock': 'Rock_A'}]},
                'Slot_A': {'hand': [{'ore': 'Aphite', 'rock': 'Rock_A'}]}}
        provider = {'HPP_1': {'ship': [{'ore': 'Iron'}], 'hand': [{'ore': 'Aphite'}]}}
        self.assertEqual(self.br.only_unplaced(slot, provider),
                         {'Slot_X': {'hand': [{'ore': 'Sadarite', 'rock': 'Rock_S'}]}})

    def test_the_folder_says_what_holds_the_slots(self):
        self.assertEqual(self.br.slot_inside('data\\objectcontainers\\pu\\loc\\mod\\cave\\sand01\\a.socpak'), 'cave')
        self.assertEqual(self.br.slot_inside('data\\objectcontainers\\pu\\loc\\mod\\nyx\\station\\b.socpak'), 'station')
        self.assertEqual(self.br.slot_inside('data\\objectcontainers\\pu\\loc\\mod\\outpost\\c.socpak'), 'location')
        self.assertEqual(self.br.slot_inside('data\\objectcontainers\\pu\\loc\\mod\\cavern\\d.socpak'), 'location')

    def test_places_on_the_map_stand_alone_and_hidden_ones_are_grouped(self):
        def place(name, kind='station', place_id=None, body='Belt K'):
            return {'name': name, 'kind': kind, 'body': body, 'system': 'Nyx', 'place': place_id or name.lower()}
        places = {'S1': place('QV Station BRK-1', place_id='brk-1'), 'S2': place('QV Station BRK-2', place_id='brk-2'),
                  'H1': place('QV Station BRK-9'), 'H2': place('QV Station'), 'H3': place('QV Station'),
                  'M': place('Moon M', 'moon', 'moon-m', 'Moon M')}
        spots = {'moon-m': {'name': 'Moon M', 'mixes': ['HPP_M'], 'src': 'game'},
                 'qv-stations-in-nyx-off-the-star-map-3': {'name': 'taken'}}
        members = {'S1': {'Slot_X': {'station'}}, 'S2': {'Slot_X': {'station'}, 'Slot_Y': {'station'}},
                   'H1': {'Slot_X': {'station'}}, 'H2': {'Slot_X': {'station'}}, 'H3': {'Slot_X': {'station'}},
                   'M': {'Slot_C': {'cave'}}}
        self.br.add_slot_spots(spots, places, members, lambda code: code not in ('H1', 'H2', 'H3'))
        self.assertEqual(spots['brk-1'], {'name': 'QV Station BRK-1', 'kind': 'station', 'body': 'Belt K',
                                          'planet': None, 'system': 'Nyx', 'places': ['brk-1'], 'mixes': ['Slot_X'],
                                          'src': 'game', 'placed': 'slots', 'on_starmap': True,
                                          'slot_inside': {'Slot_X': ['station']}})
        self.assertEqual(spots['brk-2']['mixes'], ['Slot_X', 'Slot_Y'])
        # a spot the spawn tables made takes the slot preset into its mixes, and is not `placed` for its slots
        self.assertEqual(spots['moon-m']['mixes'], ['HPP_M', 'Slot_C'])
        self.assertEqual(spots['moon-m']['slot_inside'], {'Slot_C': ['cave']})
        self.assertNotIn('placed', spots['moon-m'])
        self.assertIs(spots['moon-m']['on_starmap'], True)
        hid = spots['qv-stations-in-nyx-off-the-star-map-3-2']      # the key taken by another spot gets a number
        self.assertEqual(hid['name'], 'QV Stations in Nyx, off the star map (3)')
        self.assertEqual(hid['places'], ['qv station', 'qv station', 'qv station brk-9'])
        self.assertEqual((hid['on_starmap'], hid['placed'], hid['kind'], hid['body']), (False, 'slots', 'station', 'Belt K'))

    def test_the_table_places_sadaryx_at_its_breaker_stations_each_once(self):
        doc = json.loads((REF / 'ores.json').read_text(encoding='utf-8'))
        found = doc['ores']['Sadaryx']['found']
        spots = [f['spot'] for f in found]
        self.assertEqual(len(spots), len(set(spots)))                # two slot presets of one place: one row
        public = sorted(f['name'] for f in found if f.get('on_starmap'))
        self.assertEqual(public, ['QV Breaker Station BRK-%s' % n for n in ('127', '204', '320', '425', '546')])
        self.assertTrue(any(f.get('on_starmap') is False for f in found))
        self.assertEqual([f['spot'] for f in found if not f.get('slots')], ['nyx-i'])    # T1067: by its ground
        for f in found:
            if f['spot'] != 'nyx-i':
                self.assertEqual((f['mode'], f['slots'], f['inside']), ('hand', ['Sadaryx minable'], ['station']))
        for s in doc['spots'].values():                               # no slot rock beside a spawn-table place of it
            for items in s['rocks'].values():
                rocks = [(it['rock'], bool(it.get('slots'))) for it in items if it.get('slots')]
                self.assertEqual(len(rocks), len(set(rocks)))


class LocationNumbers(unittest.TestCase):
    def test_a_places_number_is_worked_out_of_its_record(self):
        """The number Game.log prints for Levski [seen, Dec 19, 2026], and Nyx I's in the table (T1074)."""
        br = import_generator()
        self.assertEqual(br.location_id('468d4102-a210-47b5-8bc3-084f791a173c'), 3723364946)
        self.assertEqual(br.crc32c(b'123456789'), 0xE3069283)                    # the checksum's own test value
        self.assertEqual(load('locations.json')['locations']['nyx1']['log_id'], 2452734346)


class GroundPlanets(unittest.TestCase):
    """Nyx I (T1067, 5.0): a planet that lists its ores by the ground they stand on, in its own planet file, and
    has no spawn table. The table, and the step of build_reference.py that makes it, on invented data."""

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()
        cls.doc = load('ores.json')
        cls.spot = cls.doc['spots']['nyx-i']

    def test_the_planet_in_the_table(self):
        s = self.spot
        self.assertEqual((s['name'], s['kind'], s['system'], s['planet'], s['placed'], s['mixes'], s['places']),
                         ('Nyx I', 'planet', 'Nyx', 'Nyx I', 'ground', ['nyx1.ale resourceDistributions'], ['nyx-i']))
        self.assertEqual([k for k, v in self.doc['spots'].items() if v.get('placed') == 'ground'], ['nyx-i'])
        ores = {m: {r['ore']: r for r in rows} for m, rows in s['rocks'].items()}
        self.assertEqual({m: sorted(v) for m, v in ores.items()}, {
            'ship': ['Agricium', 'Aluminum', 'Aslarite', 'Beryl', 'Bexalite', 'Copper', 'Gold', 'Hephaestanite',
                     'Laranite', 'Quartz', 'Savrilium', 'Tin', 'Titanium', 'Torite'],
            'vehicle': ['Feynmaline', 'Glacosite'], 'hand': ['Aphorite', 'Dolivine', 'Sadaryx']})
        # the planet file's own figures, read by eye on Dec 19, 2026 (build 5.0.205.33738)
        self.assertEqual({o: (r['per_km2'], r['grounds']) for o, r in ores['ship'].items() if o in (
            'Copper', 'Aluminum', 'Gold', 'Savrilium', 'Beryl')}, {
            'Copper': (0.145, ['arid_01']), 'Aluminum': (0.141, ['arid_01']),
            'Gold': (0.0351, ['granite_01', 'granite_02']), 'Savrilium': (0.00832, ['balanced_01']),
            'Beryl': (0.00637, ['LooseRock'])})
        self.assertEqual({o for o, r in ores['ship'].items() if r['share_is'] != 'worked out'}, {'Beryl'})
        self.assertEqual({r['share_is'] for r in ores['vehicle'].values()}, {'worked out'})
        self.assertEqual({r['share_is'] for r in ores['hand'].values()}, {'by density only'})
        for rows in s['rocks'].values():
            self.assertAlmostEqual(sum(r['share'] for r in rows), 1.0, places=2)
            self.assertEqual([r['share'] for r in rows], sorted((r['share'] for r in rows), reverse=True))
        self.assertEqual(s['rocks']['ship'][0]['ore'], 'Copper')

    def test_the_rocks_stand_alone_and_read_by_their_own_signature(self):
        for mode, rows in self.spot['rocks'].items():
            for r in rows:
                with self.subTest(ore=r['ore']):
                    rock = self.doc['ores'][r['ore']]['rocks'][r['rock']]
                    self.assertTrue(r['rock'].endswith('_v5'))
                    self.assertEqual(len(rock['clusters']), 1)
                    c = rock['clusters'][0]
                    self.assertEqual((c['preset'], [z['rocks'] for z in c['sizes']] if mode == 'ship' else [1]),
                                     (self.br.GROUND_SETUP, [1]))
                    if mode == 'ship':
                        self.assertEqual(c['sizes'][0]['scan'], rock['signature'])
                    f = [x for x in self.doc['ores'][r['ore']]['found'] if x['spot'] == 'nyx-i']
                    self.assertEqual([(x['rock'], x['share'], x['grounds'], x['per_km2'], x['share_is']) for x in f],
                                     [(r['rock'], r['share'], r['grounds'], r['per_km2'], r['share_is'])])
        rocks = self.doc['ores']['Copper']['rocks']
        self.assertEqual((rocks['MineableRock_SurfaceCommon_Copper_v5']['signature'],
                          rocks['MineableRock_SurfaceCommon_Copper']['signature']), (2120, 4240))

    def test_the_grounds(self):
        g = self.spot['grounds']
        for kind in ('geology', 'soil'):
            self.assertLessEqual(sum(v['land'] for v in g.values() if v['kind'] == kind), 1.0)
        self.assertEqual({k for k, v in g.items() if v['kind'] == 'tag'},
                         {'LooseRock', 'Grass_Low', 'Grass_High', 'Water_Stagnant'})
        self.assertEqual((g['arid_01']['name'], g['semi_arid_01']['name'], g['granite_02']['name'],
                          g['LooseRock']['name']), ('arid', 'semi-arid', 'granite 2', 'loose rock'))
        # the desert region's towns stand on the arid ground: the map and the towns' places agree
        self.assertEqual(g['arid_01']['regions'][0]['name'], 'Planters Claim')
        for v in g.values():
            for t in v.get('towns', []):
                self.assertGreaterEqual(t['near'], 0.9)
                self.assertTrue(t['name'] and t['region'])
        self.assertTrue(0.3 < self.spot['sea'] < 0.5)

    def test_the_towns_a_user_can_find_stand_first(self):
        """T1081: each ground's towns by the name the star map shows, the guild halls' sites, the guesses, then none."""
        def put(towns):
            g = {'x': {'ground': {'towns': {t: {'region': 'R', 'ground': {}} for t in towns},
                                  'grounds': {'a': {'towns': [{'name': t, 'region': 'R'} for t in towns]}, 'b': {}}}}}
            self.br.put_map_names(g, {'1': {'kind': 'settlement', 'name': 'Guessed', 'region': 'R', 'map_name': 'G', 'map_guess': True},
                                      '2': {'kind': 'settlement', 'name': 'Hub', 'region': 'R', 'map_name': 'H'},
                                      '3': {'kind': 'settlement', 'name': 'Bare', 'region': 'Other', 'map_name': 'No'}})
            return g['x']['ground']
        got = put(['Bare', 'Guessed', 'Hub'] + ['T%d' % i for i in range(9)])
        self.assertEqual([t['name'] for t in got['grounds']['a']['towns']], ['Hub', 'Guessed', 'Bare', 'T0', 'T1', 'T2'])
        self.assertEqual(got['towns']['Guessed'], {'region': 'R', 'ground': {}, 'map_name': 'G', 'map_guess': True})
        self.assertNotIn('map_name', got['towns']['Bare'])                                # the same name in another region
        table = load('locations.json')['locations']
        for name, t in self.spot['towns'].items():
            e = next(v for v in table.values() if v['kind'] == 'settlement' and v['name'] == name and 'local' in v)
            self.assertEqual((t.get('map_name'), t.get('map_guess')), (e.get('map_name'), e.get('map_guess')))

    def test_the_slots_that_hold_an_ore_stay(self):
        """Nyx I's table is no spawn table: Sadaryx keeps the breaker stations, whose own slots hold it."""
        slots = [f for f in self.doc['ores']['Sadaryx']['found'] if f.get('slots')]
        self.assertGreater(len(slots), 5)

    def test_words_and_values(self):
        br = self.br
        names = ['granite_01', 'granite_02', 'arid_01', 'semi_arid_01', 'LooseRock']
        self.assertEqual([br.ground_word(n, names) for n in names],
                         ['granite 1', 'granite 2', 'arid', 'semi-arid', 'loose rock'])
        body = b'CrCh\0\0{"a": {"resourceDistributions": [ {"x": 1} ],\n"fPlanetTerrainRadius": 1000.5, "z": [' + b'9' * 50
        self.assertEqual(br.ground_value(body, br.GROUND_KEY), [{'x': 1}])
        self.assertEqual(br.ground_value(body, b'"fPlanetTerrainRadius"'), 1000.5)
        self.assertIsNone(br.ground_value(body, b'"uniqueSoilSetGUIDs"'))

    @staticmethod
    def maps(w, h, red, green, height):
        """Two invented planet maps: `red`, `green` and `height` are functions of (x, y) on a w x h map."""
        def dds(bits, w, h, data):
            head = bytearray(128)
            head[:4] = b'DDS '
            head[12:20] = h.to_bytes(4, 'little') + w.to_bytes(4, 'little')
            head[88:92] = bits.to_bytes(4, 'little')
            return bytes(head) + data
        geo = b''.join(bytes((7, green(x, y), red(x, y), 0)) for y in range(h) for x in range(w))
        elev = b''.join(height(x // 2, y // 2).to_bytes(2, 'little') for y in range(2 * h) for x in range(2 * w))
        return dds(32, w, h, geo), dds(16, 2 * w, 2 * h, elev)

    def test_the_ground_map(self):
        """A map of 16 x 8 points: geology 2 on the eastern half and 0 on the western, soil 1 in the north and 3 in
        the south, the sea over one column; the shares are of the dry land, and a place reads its own ground."""
        red = lambda x, y: 130 if x < 8 else 5
        green = lambda x, y: 10 if y < 4 else 150
        geo, elev = self.maps(16, 8, red, green, lambda x, y: 1000 if x == 15 else 40000)
        gm = self.br.GroundMap(geo, elev, 1000000.0, 0.5)
        land, sea = gm.land()
        self.assertAlmostEqual(sea, 1 / 16)
        self.assertAlmostEqual(land['geology', 2], 8 / 15)
        self.assertAlmostEqual(land['geology', 0], 7 / 15)
        self.assertAlmostEqual(land['soil', 1], 0.5)
        self.assertAlmostEqual(land['soil', 3], 0.5)
        place = lambda lon, lat: (math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat))
        self.assertEqual(gm.around(place(1.0, 0.8), 300.0), {('geology', 2): 1.0, ('soil', 1): 1.0})
        self.assertEqual(gm.around(place(4.0, -0.8), 300.0), {('geology', 0): 1.0, ('soil', 3): 1.0})
        with self.assertRaises(ValueError):
            self.br.GroundMap(elev, geo, 1000000.0, 0.5)

    def test_the_mix(self):
        """Density x land x sub portion; an ore on two grounds adds them, one on a tag counts all the land and says
        "at most"; a plant (no rock class) and a density of 0 are left out."""
        rock = {'a': ('Rock_A', 'Copper', 'ship'), 'b': ('Rock_B', 'Gold', 'ship'), 'c': ('Rock_C', 'Beryl', 'ship'),
                'd': ('Rock_D', 'Aphorite', 'hand'), 'e': ('Rock_E', 'Dolivine', 'hand')}

        def dist(cls, name, kind, density, guid='0', portion=1.0):
            return {'entityClass': cls, 'name': name, 'eDistType': kind, 'fDensity': density, 'distGUID': guid,
                    'fSubDistributionPortion': portion}
        rows = [{'distributions': [dist('a', 'arid_01', 'eSubstate', 0.2, 's1', 0.5)]},
                {'distributions': [dist('b', 'granite_01', 'eGeology', 0.1, 'g1', 0.5),
                                   dist('b', 'granite_02', 'eGeology', 0.1, 'g2', 0.5)]},
                {'distributions': [dist('c', 'LooseRock', 'eTagSet', 0.01)]},
                {'distributions': [dist('d', 'LooseRock', 'eTagSet', 0.3)]},
                {'distributions': [dist('e', 'Grass_Low', 'eTagSet', 0.1), dist('e', 'Grass_High', 'eTagSet', 0.1)]},
                {'distributions': [dist('z', 'Tree', 'eTagSet', 9.0), dist('a', 'arid_01', 'eSubstate', 0, 's1')]}]
        land = {('soil', 's1'): 0.5, ('geology', 'g1'): 0.2, ('geology', 'g2'): 0.2}
        got = self.br.ground_mix(rows, land, rock.get)
        self.assertEqual([(r['ore'], r['share'], r['share_is'], r['grounds'], r['per_km2']) for r in got['ship']], [
            ('Copper', 0.625, 'worked out', ['arid_01'], 0.2),
            ('Gold', 0.25, 'worked out', ['granite_01', 'granite_02'], 0.1),
            ('Beryl', 0.125, 'at most', ['LooseRock'], 0.01)])
        self.assertEqual([(r['ore'], r['share'], r['share_is']) for r in got['hand']],
                         [('Aphorite', 0.75, 'by density only'), ('Dolivine', 0.25, 'by density only')])
        one = self.br.ground_mix(rows[3:4], land, rock.get)
        self.assertEqual([(r['ore'], r['share'], r['share_is']) for r in one['hand']], [('Aphorite', 1, 'worked out')])

    def test_the_towns(self):
        """A named town's place is from the planet's center, turned back by the planet's own turn; one without a
        name, and one on another body, are left out."""
        turn = (math.sqrt(0.5), 0.0, 0.0, math.sqrt(0.5))          # a quarter turn about z
        ents = [{'entity': 'planet', 'parent': None, 'gpos': (100.0, 0.0, 0.0), 'grot': turn},
                {'entity': 'sector_ht_a_desert_001 (Sand Land)', 'parent': 0, 'gpos': (100.0, 5.0, 0.0), 'grot': turn},
                {'entity': 'cluster_ht_a_xs_001 (Dry Rest)', 'parent': 1, 'gpos': (100.0, 10.0, 0.0), 'grot': turn},
                {'entity': 'cluster_ht_a_meteorite_probe_m_019', 'parent': 1, 'gpos': (0.0, 0.0, 0.0), 'grot': turn},
                {'entity': 'cluster_ht_a_xs_001 (Far Away)', 'parent': None, 'gpos': (0.0, 0.0, 0.0), 'grot': turn}]
        got = self.br.ground_towns(ents, 0)
        self.assertEqual([(t, r, tuple(round(v, 6) for v in p)) for t, r, p in got],
                         [('Dry Rest', 'Sand Land', (10.0, 0.0, 0.0))])


class Daylight(unittest.TestCase):
    """daylight.json (plans T1108, T1144): how long each body turns, where its sun stands and where the places on its ground
    are, and the step of build_reference.py that reads them, on an invented system behind the generator's own walk of the
    containers."""

    HERE = 'data\\objectcontainers\\pu\\system\\%s\\%s.socpak'
    QUARTER = '0.70710678118654757,0,0,0.70710678118654757'        # a quarter turn about z, as the files write one
    HALF = '0,0,0,1'                                               # half a turn, as microTech's container has it
    START = {'start_deg': 10.5, 'err_min': 8, 'from': 'an invented source', 'checked_change': '1'}
    BODY = {'name': 'Nyx I', 'pos': '100,0,0', 'rot': '1,0,0,0', 'hours': '2.48000002', 'spots': (('camp', '3000,2000,1000'),)}
    ROW = {'name': 'Nyx I', 'system': 'Nyx', 'hours': 2.48, 'star_lon': 180.0, 'star_lat': 0.0, 'start_deg': 10.5, 'err_min': 8,
           'start_from': 'an invented source', 'checked_change': '1'}
    CAMP = {'nyx-i': {'camp': [3000, 2000, 1000]}}

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()

    def build(self, *bodies, star_rot='1,0,0,0', sun='', system='nyx', starts=None, own=(), pieces=None):
        """build_daylight on an invented system: the star's container at the center, turned by `star_rot`; in it the
        `bodies`, each what it changes of BODY (`moons`: the bodies in it; a `name` of None: one with no place in
        locations.json), and the light, with `sun` as its further attributes (None: a star with no light). `spots`: (place,
        position in the body's container, kind if not outpost), a place named twice having two containers. `starts` is the hand
        file's, by default START for every body."""
        br = self.br
        star = self.HERE % (system, system + 'star')
        child = '<Child entityName="%s" name="%s" external="%d" pos="%s" rot="%s">%s</Child>'
        inside = '<ChildObjectContainers>%s</ChildObjectContainers>'
        packs, names, kinds = {}, {}, {}

        def put(change):
            b = dict(self.BODY, **change)
            entity = '%s%d' % (system, len(names) + 1)
            names[entity] = b['name']
            pak = self.HERE % (system, entity)
            packs[pak] = {entity + '.ale': 'CrCh\0\0{"General": {"tSphere": {"r": 1.0},\n\t"fRotationSpeed": %s}}' % b['hours']}
            kinds.update((s[0], (s + ('outpost',))[2]) for s in b['spots'])
            return child % (entity, pak, 1, b['pos'], b['rot'], inside % ''.join(
                [child % (s[0], '', 0, s[1], '1,0,0,0', '') for s in b['spots']] + [put(m) for m in b.get('moons', ())]))

        tree = inside % (child % (system + 'star', star, 1, '0,0,0', star_rot, inside % ''.join(map(put, bodies or ({},)))))
        light = '' if sun is None else '<Entity EntityClass="SunLight" %s/>' % sun
        packs[self.HERE % (system, system + 'system')] = {system + 'system.xml': '<ObjectContainer>%s</ObjectContainer>' % tree}
        packs[star] = {system + 'star.ale': 'CrCh\0\0CryXmlB\0<Entities><Entity EntityClass="ParticleEffect" Pos="9,9,9"/>%s'
                                            '</Entities>' % light}
        packs = {p: {n: t.encode() for n, t in files.items()} for p, files in packs.items()}
        game = types.SimpleNamespace(arc=types.SimpleNamespace(
            socpak_files=lambda p: (0, packs[p.lower()]) if p.lower() in packs else (None, None),
            socpak_read=lambda base, blob: blob))
        plain = lambda blob: br.ET.fromstring(blob.replace(b'CryXmlB\0', b''))      # the real reader takes the binary form
        with mock.patch.object(br.gamedata, 'cryxml_to_tree', plain), mock.patch('builtins.print'):
            ents = br.walk_hierarchy(game)
            of = defaultdict(list)
            for i, e in enumerate(ents):
                of[e['entity']].append(i)
            self.assertEqual({k for k in of if k in names}, set(names))
            locs = types.SimpleNamespace(ents=ents, ents_of=of, places={k: {'name': k, 'place': k, 'kind': v}
                                                                        for k, v in kinds.items()})
            entry = lambda e: {'name': names[e['entity']], 'system': system.capitalize(), 'place': br.slug(names[e['entity']])} \
                if names.get(e['entity']) else None                                 # noqa: E731
            if starts is None:
                starts = {br.slug(n): self.START for n in names.values() if n}
            return br.build_daylight(game, locs, entry, starts, own, pieces)

    def test_the_table(self):
        doc, starts = load('daylight.json'), load('daylight.hand.json')['starts']
        bodies, places = doc['bodies'], doc['places']
        self.assertEqual(doc['_meta']['counts'], {'bodies': 27, 'places': 523})
        self.assertEqual((len(bodies), sum(map(len, places.values()))), (27, 523))
        self.assertEqual(doc['_meta']['left_out'], {'Fuego': 'it does not turn', 'Pyro V': 'no place on its ground'})
        self.assertEqual(set(bodies), set(starts), 'every start angle of the hand file is used')
        self.assertEqual(set(places), set(bodies) - {'nyx-i'}, "Nyx I's places have theirs in locations.json")
        self.assertEqual(bodies['nyx-i'], {
            'name': 'Nyx I', 'system': 'Nyx', 'hours': 2.48, 'star_lon': 149.6073, 'star_lat': 0.0,
            'start_deg': 117.481, 'err_min': starts['nyx-i']['err_min'], 'start_from': starts['nyx-i']['from'],
            'checked_change': starts['nyx-i']['checked_change']})
        known = {v['place']: v for v in load('locations.json')['locations'].values() if v.get('place')}
        for key, b in bodies.items():
            with self.subTest(body=key):
                self.assertEqual((b['name'], b['system']), (known[key]['name'], known[key]['system']))
                self.assertIn(known[key]['kind'], ('planet', 'moon'))
                self.assertEqual({k: b[k] for k in ('start_deg', 'err_min', 'checked_change')},
                                 {k: starts[key][k] for k in ('start_deg', 'err_min', 'checked_change')})
                self.assertEqual(b['start_from'], starts[key]['from'])
                self.assertTrue(0 < b['hours'] < 24)
                if b['system'] != 'Stanton':        # whose light does not stand at the center of the system
                    x, y, z = known[key]['pos']
                    self.assertAlmostEqual(b['star_lon'], math.degrees(math.atan2(-y, -x)), places=3)

    def test_the_places_on_the_ground(self):
        """Each in its own body's frame, on its ground, and named as locations.json names it."""
        known = {v['place']: v for v in load('locations.json')['locations'].values() if v.get('place')}
        doc = load('daylight.json')
        for key, spots in doc['places'].items():
            far = {k: math.hypot(*pos) for k, pos in spots.items()}
            level = statistics.median(far.values())
            for k, pos in spots.items():
                with self.subTest(body=key, place=k):
                    self.assertTrue(len(pos) == 3 and all(type(v) is int for v in pos), pos)
                    self.assertEqual((known[k]['body'], known[k]['system']), (doc['bodies'][key]['name'], doc['bodies'][key]['system']))
                    self.assertIn(known[k]['kind'], ('landing zone', 'outpost'))
                    self.assertLess(abs(far[k] - level), 5001)

    def test_the_sun_over_a_place_on_seven_bodies(self):
        """The dashboard's own math on the table for Dec 25, 2026, 3:20 AM UTC, against the figures worked out apart from it
        with VerseTime's arithmetic (T1144): microTech for the half turn of its container, Pyro for its star's turn."""
        if str(REF.parent) not in sys.path:
            sys.path.insert(0, str(REF.parent))
        from scdash import daylight
        doc, t = load('daylight.json'), 1798168800
        for key, place, lon, lat, angle, height in (
                ('microtech', 'new-babbage', 38.846, 48.042, -86.428, 5.328),
                ('hurston', 'lorville', -113.617, 34.864, -104.516, -4.188),
                ('crusader', 'orison', -9.258, 44.552, -96.635, 1.293),
                ('daymar', 'minlo-spire', -81.060, 45.710, 60.313, 26.636),
                ('lyria', 'rock-bottom', 59.713, 43.691, 108.122, -9.009),
                ('pyro-i', 'lazarus-transport-hub-phoenix-i', 114.340, 33.829, 47.537, 34.113),
                ('adir', 'prophet-s-peak', -125.456, 20.966, -175.802, -68.636)):
            with self.subTest(place=place):
                body, at = doc['bodies'][key], daylight.lonlat(doc['places'][key][place])
                got = (*at, daylight.hour_angle(body, at[0], t), daylight.height(body, *at, t))
                for a, b in zip(got, (lon, lat, angle, height)):
                    self.assertAlmostEqual(a, b, delta=0.02, msg=got)

    def test_the_hand_file(self):
        doc = load('daylight.hand.json')
        self.assertIn('github.com/dydrmr/VerseTime', doc['_doc'], 'the angles\' source is credited')
        self.assertEqual(len(doc['starts']), 27)
        for key, s in doc['starts'].items():
            with self.subTest(body=key):
                self.assertRegex(key, PLACE_RE)
                self.assertEqual(set(s), {'start_deg', 'err_min', 'from', 'checked_change'})
                self.assertTrue(0 <= s['start_deg'] < 360 and s['err_min'] > 0)
                self.assertTrue(s['from'].strip())
                if s['checked_change'] is None:
                    self.assertEqual(s['err_min'], 30, 'a body never checked')
                else:
                    self.assertRegex(s['checked_change'], r'^\d+$')
        self.assertIsNotNone(doc['starts']['nyx-i']['checked_change'])

    def test_the_direction_to_the_sun(self):
        """At Nyx I's own place. With x and y swapped it would read -59.6073, the other way round -30.3927."""
        self.assertEqual(self.build({'pos': '6469339219.7629251,-3794425469.1674671,0'}),
                         ({'nyx-i': dict(self.ROW, star_lon=149.6073)}, self.CAMP, {}))

    def test_a_turned_star_container_turns_what_is_in_it(self):
        """The star's container turned by a quarter, as Pyro's is by -85.23 degrees: the body it lists at 100,0,0 stands at
        0,100,0, so its sun is at -90 (180 when the turn is left out); a light at 0,50,30 in it stands at -50,0,30. The place on
        the body stays where the body's own container has it."""
        bodies, places, _ = self.build(star_rot=self.QUARTER)
        self.assertEqual((bodies['nyx-i']['star_lon'], bodies['nyx-i']['star_lat']), (-90.0, 0.0))
        self.assertEqual(places, self.CAMP)
        row = self.build(star_rot=self.QUARTER, sun='Pos="0,50,30"')[0]['nyx-i']
        self.assertEqual((row['star_lon'], row['star_lat']), (-116.5651, 15.0203))

    def test_a_turned_body_keeps_its_places_in_its_own_frame(self):
        """A body whose container is turned by half a turn, as microTech's is: its sun stands where the system has it, its
        places where the body has them (-3000,-2000,1000 with the turn left in); and so in a turned star's container."""
        for star_rot, lon in (('1,0,0,0', 180.0), (self.QUARTER, -90.0)):
            for rot in (self.HALF, self.QUARTER):
                with self.subTest(star=star_rot, body=rot):
                    bodies, places, _ = self.build({'rot': rot}, star_rot=star_rot)
                    self.assertEqual(bodies['nyx-i']['star_lon'], lon)
                    self.assertEqual(places, self.CAMP)

    def test_a_place_off_the_ground_is_left_out(self):
        """9 km over the others' middle height: in space, as Grim HEX is; 4 km over it: a mountain. Of a place's two containers
        the one on the ground gives its position, whichever comes first. What is neither a landing zone nor an outpost is not
        listed, on the ground or not."""
        spots = (('camp', '1000000.4,0,0'), ('post', '0,1000000,0'), ('city', '0,0,-1000000', 'landing zone'),
                 ('peak', '0,1004000,0'), ('hub', '0,0,1009000'), ('twice', '0,-1009000,0'), ('twice', '0,-1000499.6,0'),
                 ('dish', '0,0,1000000', 'comm array'))
        self.assertEqual(self.build({'spots': spots})[1], {'nyx-i': {
            'camp': [1000000, 0, 0], 'city': [0, 0, -1000000], 'peak': [0, 1004000, 0], 'post': [0, 1000000, 0],
            'twice': [0, -1000500, 0]}})

    def test_a_place_is_on_the_nearest_body_above_it(self):
        """A moon's container is in its planet's: its places are the moon's, in the moon's frame, also of a moon with no row."""
        moon = {'name': 'Moon', 'pos': '0,500,0', 'rot': self.HALF, 'spots': (('den', '30,20,10'),)}
        bodies, places, left = self.build({'moons': (moon,)})
        self.assertEqual((set(bodies), left), ({'nyx-i', 'moon'}, {}))
        self.assertEqual(places, dict(self.CAMP, moon={'den': [30, 20, 10]}))
        self.assertEqual(self.build({'moons': (dict(moon, hours='0.0'),)})[1:], (self.CAMP, {'Moon': 'it does not turn'}))

    def test_the_start_angle_goes_by_the_body(self):
        """Two bodies whose turns are as long keep a start each, and one we never checked keeps its null."""
        starts = {'nyx-i': self.START, 'twin': {'start_deg': 200, 'err_min': 30, 'from': 'another', 'checked_change': None}}
        bodies, _, left = self.build({}, {'name': 'Twin', 'pos': '0,-100,0', 'spots': (('den', '0,9,0'),)}, starts=starts)
        self.assertEqual((bodies, left), ({'nyx-i': self.ROW, 'twin': {
            'name': 'Twin', 'system': 'Nyx', 'hours': 2.48, 'star_lon': 90.0, 'star_lat': 0.0, 'start_deg': 200, 'err_min': 30,
            'start_from': 'another', 'checked_change': None}}, {}))
        self.assertEqual(self.build({'hours': '3.1099999'})[0]['nyx-i']['hours'], 3.11, 'the hours change nothing about it')

    def test_a_body_without_every_figure_gets_no_row(self):
        """The first reason that holds is the one given, and none of its places are listed."""
        nowhere, still = {'spots': ()}, {'hours': '0.0'}
        for why, name, body, case in (
                ('it does not turn', 'Nyx I', still, {}),
                ('it does not turn', 'Nyx I', dict(still, **nowhere), {'starts': {}}),
                ('no place on its ground', 'Nyx I', nowhere, {}),
                ('no place on its ground', 'Nyx I', nowhere, {'starts': {}}),
                ('daylight.hand.json has no start angle for it', 'Nyx I', {}, {'starts': {'2.48': self.START}}),
                ("no star's light found above it", 'Nyx I', {}, {'sun': None}),
                ('no place in locations.json', 'nyx1', {'name': None}, {})):
            with self.subTest(why=why, body=body):
                self.assertEqual(self.build(body, **case), ({}, {}, {name: why}))
        self.assertEqual(self.build(nowhere, own={'Nyx I'}), ({'nyx-i': self.ROW}, {}, {}),
                         'a body whose places have their position in locations.json needs none here')
        self.assertEqual(self.build(own={'Nyx I'})[1], {}, 'and gets none')

    def test_the_files_pieces_are_handed_out(self):
        """For `build_grounds`, by the body's place id, of each body with a row; the three results stay as they are."""
        pieces, two = {}, ({}, {'name': 'Still', 'pos': '0,9,0', 'hours': '0.0'}, {'name': 'Bare', 'pos': '0,99,0', 'spots': ()})
        self.assertEqual(self.build(*two, pieces=pieces), self.build(*two))
        self.assertEqual(pieces, {'nyx-i': 'a planet file of a kind this reader does not know: None'}, 'in words why it has none')
        with mock.patch.object(self.br, 'planet_pieces', lambda blob: self.br.ground_value(blob, b'"fRotationSpeed"')):
            self.build(pieces=pieces)
        self.assertEqual(pieces, {'nyx-i': 2.48000002})

    def test_the_three_systems_are_read(self):
        for system in ('nyx', 'stanton', 'pyro'):
            with self.subTest(system=system):
                self.assertEqual(self.build(system=system), ({'nyx-i': dict(self.ROW, system=system.capitalize())}, self.CAMP, {}))
        with mock.patch.object(self.br, 'DAYLIGHT_SYSTEMS', ('nyxsystem',)):
            self.assertEqual(self.build(system='stanton'), ({}, {}, {}), 'only the systems of DAYLIGHT_SYSTEMS')

    def test_the_hand_file_counts_for_daylight_alone(self):
        """A new start angle after a patch makes daylight.json stale and no other table."""
        br = self.br
        with tempfile.TemporaryDirectory() as d, mock.patch.object(br, 'HERE', Path(d)), \
                mock.patch.object(br, 'DAYLIGHT_HAND', Path(d) / 'daylight.hand.json'):
            def hashes(day, ships):
                br.DAYLIGHT_HAND.write_text(day, encoding='utf-8')
                (Path(d) / 'ships.hand.json').write_text(ships, encoding='utf-8')
                return br.table_inputs('daylight'), br.table_inputs('ships')
            first, day, ships = hashes('{}', '{}'), hashes('{"starts": {}}', '{}'), hashes('{}', '{"fleet": {}}')
        self.assertNotEqual(day[0], first[0])
        self.assertEqual(day[1], first[1])
        self.assertNotEqual(ships[1], first[1])


class Grounds(unittest.TestCase):
    """The ground of each place in daylight.json (plan T1150): build_reference.py's `build_grounds` and its parts, on invented
    planets, maps and models."""

    GUID = '%08d-0000-0000-0000-000000000000'
    CARE = {'annualRainfall': (0, 2500), 'temperature': (-20, 60), 'elevation': (-5000, 20000)}

    @classmethod
    def setUpClass(cls):
        cls.br = import_generator()

    # ---- invented files
    def blob(self, brushes=('snow_01',), at=lambda t, h: 0, presets=(), preset=lambda t, h: 0, general=None, sphere=None, **tables):
        """A planet's own file: `at` and `preset` give the ground's and the object preset's number by temperature and humidity.
        Its one ecosystem is the zero guid, its map 4 x 4 cells."""
        layers = [{'surfaceTypeName': 'sand'}, {'surfaceTypeName': 'rock_dense'}, {'surfaceTypeName': 'lava_crust'}]
        file = {'General': dict({
            'bV5Planet': 'eV4', 'tSphere': dict({'sMaterialTerrainPlanet': 'Textures/planets/global/sys/ball/ball_planet.mtl',
                                                 'fPlanetTerrainRadius': 1000000.0, 'fFractalScale': 2.0, 'bRandomOffsetsIn2D': True}, **sphere or {}),
            'textureLayers': {'groundLayers': layers, 'localHumidityInfluence': 0, 'localTemperatureInfluence': 0},
            'brushes': [{'name': n, 'surfaceBrush': {'weightedLayerTextures': [{'layerIndex': 0, 'probability': 100}]}} for n in brushes],
            'uniqueEcoSystemsGUIDs': [self.GUID % 0] * 16, 'uniqueObjectPresetsGUIDs': list(presets) or [self.GUID % 0]}, **general or {}),
            'brushIDLUT': [[at(t, h) for h in range(128)] for t in range(128)],
            'objectPresetLUT': [[preset(t, h) for h in range(128)] for t in range(128)],
            'globalSplatXY': [4, 4], 'splatMap': [9, 9, 0, 9] * 16, 'randomOffsetXY': [4, 4], 'randomOffset': [0] * 32}
        file.update(tables)
        return b'CrCh\0\0' + json.dumps(file).encode()

    def new_blob(self, plants, **general):
        return b'CrCh\0\0' + json.dumps({'General': dict({
            'bV5Planet': 'eV5', 'tSphere': {'sMaterialTerrainPlanet': 'Textures/planets/global/sys/ball/ball', 'fPlanetTerrainRadius': 1000000.0},
            'vAnnualRainfallRange': [0.0, 2500.0], 'vTemperatureRange': [-10.0, 40.0], 'uniqueClimateAssetsGUIDs': plants}, **general)}).encode()

    @staticmethod
    def level(w, h, of):
        """A BC5 level whose blocks of 4 x 4 are each one value: `of(x, y)`, the red and the green of the block's number."""
        return b''.join(bytes([r, r, 0, 0, 0, 0, 0, 0, g, g, 0, 0, 0, 0, 0, 0]) for y in range(h // 4) for x in range(w // 4)
                        for r, g in (of(x, y),))

    def texture(self, name, w, h, *levels, fourcc=b'DX10', form=83):
        head = bytearray(b'DDS ' + bytes(128))
        struct.pack_into('<II', head, 12, h, w)
        head[84:88] = fourcc
        struct.pack_into('<I', head, 128, form)
        return dict({name: bytes(head)}, **{'%s.%d' % (name, i + 1): raw for i, raw in enumerate(levels)})

    def ball(self, of=lambda x, y: (0, 0), n=8, folder='ball', name='ball_clim'):
        return self.texture('data\\textures\\planets\\global\\sys\\%s\\%s.dds' % (folder, name), n, n, self.level(n, n, of))

    @staticmethod
    def arc(files):
        files = {k: v if isinstance(v, bytes) else json.dumps(v).encode() for k, v in files.items()}
        return types.SimpleNamespace(idx=files, read=lambda name: files.get(name.lower().replace('/', '\\')))

    def grounds(self, blobs, files, places=None, own=()):
        """build_grounds on the invented bodies `blobs`: {name: file}. Without `places` each has one at 0 N 0 E."""
        br, pieces = self.br, {}
        for name, blob in blobs.items():
            try:
                pieces[name.lower()] = br.planet_pieces(blob)
            except br.NOT_READ as e:
                pieces[name.lower()] = br.why_not(e)
        bodies = {n.lower(): {'name': n, 'system': 'Sys'} for n in blobs}
        places = places or {n.lower(): {'camp': [1000000, 0, 0]} for n in blobs}
        got, left = br.build_grounds(types.SimpleNamespace(arc=self.arc(files)), bodies, places, pieces, own)
        return got, left, {k: b['land'] for k, b in bodies.items() if 'land' in b}

    # ---- the maps
    def test_a_block_by_hand(self):
        """Both kinds of a block's palette: seven steps between its ends when the first is the higher, else five, then 0 and
        255. The texels take the eight entries in their order, twice."""
        bits = sum((i % 8) << (3 * i) for i in range(16)).to_bytes(6, 'little')
        down, up = [210, 0, 180, 150, 120, 90, 60, 30], [50, 100, 60, 70, 80, 90, 0, 255]
        got = self.br.bc4(bytes([210, 0]) + bits), self.br.bc4(bytes([50, 100]) + bits), self.br.bc4(bytes([80, 80]) + bits)
        for a, b in zip(got, (down, up, [80] * 6 + [0, 255])):
            self.assertEqual([round(v * 255, 6) for v in a], b * 2)
        m = self.br.Bc5(bytes([210, 0]) + bits + bytes([50, 100]) + bits, 4, 4)
        self.assertEqual([tuple(round(v * 255) for v in m.texel(x, y)) for x, y in ((0, 0), (3, 0), (0, 1), (3, 3))],
                         [(210, 50), (150, 70), (120, 80), (30, 255)])
        for raw, w, h in ((bytes(16), 8, 4), (bytes(8), 4, 4), (b'', 0, 0), (bytes(4), 2, 2)):
            with self.assertRaises(self.br.NoGround):
                self.br.Bc5(raw, w, h)

    def test_between_four_texels(self):
        """Texel centers stand at .5. A map goes round from east to west; from north to south it ends, or goes round too when
        it is laid in tiles."""
        m = self.br.Bc5(self.level(8, 8, lambda x, y: (100 * x, 100 * y)), 8, 8)
        self.assertEqual(len(m.blocks), 0)
        for (u, v, tiled), want in (((.25, .25, False), (0, 0)), ((.5, .25, False), (50, 0)), ((.25, .5, False), (0, 50)), ((3.75 / 8, .25, False), (25, 0)),
                                    ((0, .25, False), (50, 0)), ((1, .25, False), (50, 0)), ((.25, 0, False), (0, 0)), ((.25, 1, False), (0, 100)),
                                    ((.25, 0, True), (0, 50)), ((.25, 1, True), (0, 50))):
            self.assertEqual(tuple(round(c * 255, 6) for c in m.at(u, v, tiled)), want, (u, v, tiled))
        self.assertEqual(sorted(m.blocks), [0, 1, 2], 'only the blocks that were asked for')

    def test_a_texture_in_parts(self):
        """The widest level, or the numbered one; each half as wide as the next."""
        br, low, high = self.br, self.level(4, 4, lambda x, y: (1, 1)), self.level(8, 8, lambda x, y: (2, 2))
        arc = self.arc(self.texture('t.dds', 8, 8, low, high))
        self.assertEqual([(m.w, m.h, round(m.texel(0, 0)[0] * 255)) for m in (br.bc5_map(arc, 'T.dds'), br.bc5_map(arc, 'T.dds', 1))], [(8, 8, 2), (4, 4, 1)])
        for files, level in (({}, None), (self.texture('t.dds', 8, 8), None), (self.texture('t.dds', 8, 8, high), 2), (self.texture('t.dds', 8, 8, low), None),
                             (self.texture('t.dds', 8, 8, high, form=84), None), (self.texture('t.dds', 8, 8, high, fourcc=b'DXT1'), None)):
            with self.assertRaises(br.NoGround):
                br.bc5_map(self.arc(files), 'T.dds', level)

    def test_what_the_index_lets_in(self):
        d = 'Data\\Textures\\planets\\'
        for name, want in ((d + 'global\\stanton\\stanton2b\\stanton2b_global_clim.dds.5', True), (d + 'global\\nyx\\nyx1\\nyx1_hum_temp.dds', True),
                           (d + 'terrain\\canyon_deep_01\\canyon_deep_01_clim.dds.4', True), (d + 'terrain\\canyon_deep_01\\canyon_deep_01_displ.dds.4', False),
                           (d + 'global\\stanton\\stanton1\\stanton1_global_clim_skyl.dds.6', False), ('Data\\Libs\\EcoSystems\\PU\\system\\a.eco', True),
                           ('Data\\Libs\\ObjectPresets\\baobab_trees_01.opr', True), ('Data\\Libs\\Planets\\climate_assets\\salix_01.climasset', True),
                           ('Data\\Objects\\a.opr', False), (d + 'global\\nyx\\nyx1\\nyx1_elev.dds', True), (self.br.DCB_ENTRY, True), ('Data\\Libs\\Config\\x.xml', False)):
            self.assertIs(self.br.Archive.keeps(name), want, name)

    # ---- which ground lies where
    def test_temperature_is_the_tables_first_index(self):
        """And green in the map, humidity red: a cold wet map on a planet whose wet and dry halves are the two grounds."""
        for (r, g), word in (((191, 32), 'forest'), ((32, 191), 'desert')):
            got = self.grounds({'Ball': self.blob(('desert_01', 'forest_spruce_edge_01'), at=lambda t, h: int(h >= 64))}, self.ball(lambda x, y: (r, g)))[0]
            self.assertEqual(got['lands'], {'ball': {'camp': word}})

    def test_east_west_north_and_south(self):
        """A map of four quarters: east then west of the longitude 0 from left to right, the north on top."""
        spot = lambda lon, lat: [round(1e6 * c) for c in (math.cos(math.radians(lat)) * math.cos(math.radians(lon)),        # noqa: E731
                                                          math.cos(math.radians(lat)) * math.sin(math.radians(lon)), math.sin(math.radians(lat)))]
        names = ('snow_01', 'desert_01', 'savanna_area_01', 'tundra_brown_01')
        places = {'ball': {'ne': spot(90, 60), 'nw': spot(-90, 60), 'se': spot(90, -60), 'sw': spot(-90, -60), 'edge': spot(160, 60), 'low': spot(90, 10)}}
        got = self.grounds({'Ball': self.blob(names, at=lambda t, h: t // 32)}, self.ball(lambda x, y: (0, 64 * (2 * y + x) + 32)), places)[0]
        self.assertEqual(got['lands']['ball'], {'ne': 'snow', 'nw': 'desert', 'se': 'savanna', 'sw': 'tundra',
                                                'edge': 'desert', 'low': 'savanna'}, "the last two by the half cell of the splat map (45 and 22.5 degrees)")

    def test_the_ecosystems_own_map(self):
        """It moves both figures by (local - .5) x influence / 255: here from the middle to either side. A place takes the
        tile of its cell's ecosystem, shifted by the cell's own number, and near a pole the one laid on from above."""
        br, half = self.br, self.level(8, 8, lambda x, y: (255 * x, 255 * y))
        whole, tile = br.Bc5(self.level(4, 4, lambda x, y: (128, 128)), 4, 4), br.Bc5(half, 8, 8)
        p = dict(w=4, h=4, ecos=bytes([1] * 16), shifts=bytes(16), two=True, repeat=2.0, influence=(128, 64))
        at = lambda d, tiles={1: tile}, **change: br.Climate(dict(p, **change), whole, tiles).cells(d)                      # noqa: E731
        turn = lambda u, v: (math.cos(math.pi * (.5 - v)) * math.cos(math.tau * u), math.cos(math.pi * (.5 - v)) * math.sin(math.tau * u),  # noqa: E731
                             math.sin(math.pi * (.5 - v)))
        self.assertEqual(at(turn(.0625, .375)), [(80, 32), (96, 0)], 'a quarter of the tile, then three; the second reading twice as strong')
        self.assertEqual(at(turn(.1875, .625)), [(48, 96), (32, 127)])
        self.assertEqual(at(turn(.0625, .375), {}), [(64, 64)] * 2, 'no map, no change')
        self.assertEqual(at(turn(.0625, .375), ecos=bytes([2] * 16)), [(64, 64)] * 2)
        self.assertEqual(at(turn(.0625, .375), shifts=bytes([8] * 16))[0], (80, 96), 'by its low half to the side')
        self.assertEqual(at(turn(.0625, .375), shifts=bytes([128] * 16))[0], (48, 32), 'by its high half up and down')
        self.assertEqual(at(turn(.0625, .375), shifts=bytes([128] * 16), two=False)[0], (48, 96), 'or by the whole on both')
        self.assertEqual(at(turn(.0625, .5))[0], (64, 32), 'between two tiles: half of the lower one, half of the upper')
        self.assertEqual([at((0.0, 0.0, 1.0), repeat=1.0, two=two)[0] for two in (True, False)], [(78, 92), (64, 64)], 'laid on from above: at .5 x 1.11 both ways, or .5')

    def test_the_pieces_of_a_file(self):
        """The ecosystem is the high half of each cell's third byte; the shifts are the first of `randomOffset`, and a table of
        another size than the cells means none."""
        file = dict(splatMap=[9, 9, 0x2f, 9] * 15 + [1, 2, 0x30, 4], randomOffset=list(range(32)))
        p = self.br.planet_pieces(self.blob(**file))
        self.assertEqual((p['w'], p['h'], p['ecos'], p['shifts'], p['two'], p['repeat']), (4, 4, bytes([2] * 15 + [3]), bytes(range(16)), True, 2.0))
        self.assertEqual(self.br.planet_pieces(self.blob(randomOffsetXY=[2, 2], **file))['shifts'], bytes(16))

    def test_each_ground_has_a_plain_word(self):
        """The planets' own names; a ground with a color for a name is what its surface is made of."""
        layers = [{'surfaceTypeName': n} for n in ('sand', 'rock_dense', 'snow', 'ice_dense', 'lava_crust')]
        word = lambda name, *parts: self.br.land_word({'name': name, 'surfaceBrush': {'weightedLayerTextures': [                             # noqa: E731
            {'layerIndex': i, 'probability': n} for i, n in parts or ((0, 100),)]}}, layers)
        for name, want in (('forest_spruce_core_lush_01', 'forest'), ('savanna_lush_forest_01', 'forest'), ('ice_01', 'snow'), ('heavy_snow_spruce_area_01', 'snow'),
                           ('savanna_dry_trees_01', 'savanna'), ('grassland_grass_01', 'grass'), ('tundra_brown_01', 'tundra'), ('desert_01_dunes_smooth_01', 'desert'),
                           ('01_desert_crystals', 'desert'), ('desert_rocky_01', 'rock'), ('Obsidian_dark_01', 'rock'), ('mining_area_01', 'rock'), ('12_volcanic', 'volcanic'),
                           ('acidic_red_dark_01', 'acid'), ('dark_grey_area_1', 'barren'), ('trash_01_scrapyard_01', 'scrapyard'), ('downtown_01', 'city'), ('road_painting_01', None)):
            self.assertEqual(word(name), want, name)
        self.assertEqual([word('light_grey_area', (0, 100 - n), (1, n)) for n in (50, 49)], ['rock', 'barren'])
        self.assertEqual([word('desert_white_02', (0, 100 - n), (2, n - 5), (3, 5)) for n in (45, 44)], ['snow', 'desert'], 'snow and ice together')
        self.assertEqual(word('snow_spruce_forest_01', (2, 100)), 'forest')
        with self.assertRaisesRegex(self.br.NoGround, 'lava_crust'):
            word('dark_grey_area_1', (4, 1))
        self.assertEqual(self.br.LAND_WORDS, {'forest', 'snow', 'savanna', 'grass', 'tundra', 'desert', 'rock', 'volcanic', 'acid', 'barren', 'scrapyard', 'city'})
        if str(REF.parent) not in sys.path:
            sys.path.insert(0, str(REF.parent))
        from scdash import daylight
        self.assertLessEqual(self.br.LAND_WORDS, daylight.LANDS, 'the page can say each')

    def test_the_points_around_a_place(self):
        """120 of them, 60 m to 1 km from it, on its ground, as many in a part of the ring as it has of the ring's area."""
        for pos in ([300000, -200000, 100000], [0, 0, -260000]):
            r = math.hypot(*pos)
            far = [r * 2 * math.asin(math.dist(d, [c / r for c in pos]) / 2) for d in self.br.land_points(pos)]
            self.assertTrue(len(far) == 120 and 60 < min(far) < 120 and 990 < max(far) < 1000, (min(far), max(far)))
            self.assertAlmostEqual(sum(1 for m in far if m < 500) / 120, (500 ** 2 - 60 ** 2) / (1000 ** 2 - 60 ** 2), delta=.02)

    def words(self, rows, brushes=('rock', 'desert', None), trees=0.0):
        """ground_of_place with 100 points that fall in the cells `rows`: [(row by the one reading, row by the other), times]."""
        cells = iter([((a, 0), (b, 0)) for (a, b), n in rows for _ in range(n)])
        p = {'brushes': brushes, 'brushIDLUT': [[i] for i in range(4)], 'objectPresetLUT': [[0]] * 4}
        with mock.patch.object(self.br, 'LAND_POINTS', sum(n for _, n in rows)):
            return self.br.ground_of_place(types.SimpleNamespace(p=p, cells=lambda d: next(cells)), [1000, 0, 0], {0: trees})

    def test_mixed_ground(self):
        """Under 60 % of the points that have a word, or another word by the other reading of the local maps."""
        self.assertEqual(self.words([((0, 0), 60), ((1, 1), 40)]), ('rock', False, 0.0))
        self.assertEqual(self.words([((0, 0), 59), ((1, 1), 41)]), ('rock', True, 0.0))
        self.assertEqual(self.words([((0, 1), 100)]), ('rock', True, 0.0))
        self.assertEqual(self.words([((1, 1), 30), ((0, 0), 20), ((2, 2), 25), ((3, 3), 25)]), ('desert', False, 0.0), 'paint and no ground count for nothing')
        self.assertEqual(self.words([((2, 2), 100)]), (None, False, 0.0))

    def test_a_forest_by_its_trees(self):
        self.assertEqual(self.words([((0, 0), 100)], trees=10), ('forest', False, 10.0))
        self.assertEqual(self.words([((0, 0), 100)], trees=9.9)[0], 'rock')
        self.assertEqual(self.words([((2, 2), 100)], trees=12)[0], None, 'no ground, no word')

    def test_trees_that_stand(self):
        """By the presets: each group's chance x its models of standing trees. 10 a point is a forest and stands in no
        `trees`; from .5 on they are scattered."""
        tree, stump, bush = ({'sPath': 'Objects/planets/flora/%s_01.cgf' % n} for n in ('tree/pine/pine', 'tree/pine/pine_stump', 'bush/thorn/thorn'))
        models = ({'BrushProperties': [tree] * 5 + [stump] * 3 + [bush] * 9, 'probability': 100}, {'BrushProperties': [tree] * 10, 'probability': None}, {'probability': 100})
        for chance, word, some in ((50, 'forest', False), (49, 'rock', True), (0, 'rock', True)):
            preset = {'GUID': self.GUID % 1, 'ObjectPresetGroups': [dict(g, probability=chance if g['probability'] is None else 100) for g in models]}
            got = self.grounds({'Ball': self.blob(('pole_area_01',), presets=[self.GUID % 1])}, dict(self.ball(), **{'data\\libs\\objectpresets\\a.opr': preset}))[0]
            self.assertEqual((got['lands'], got['trees']), ({'ball': {'camp': word}}, {'ball': ['camp']} if some else {}), chance)
        for chance, some in ((50, True), (40, False)):
            preset = {'GUID': self.GUID % 1, 'ObjectPresetGroups': [{'BrushProperties': [tree], 'probability': chance}]}
            got = self.grounds({'Ball': self.blob(presets=[self.GUID % 1])}, dict(self.ball(), **{'data\\libs\\objectpresets\\a.opr': preset}))[0]
            self.assertEqual(got['trees'], {'ball': ['camp']} if some else {}, chance)

    def test_one_word_for_a_whole_body(self):
        spots = {'west': [0, -1000000, 0], 'east': [0, 1000000, 0]}
        snow, desert = lambda x, y: (0, 0), lambda x, y: (0, 255 * x)
        blob = self.blob(('snow_01', 'desert_01', 'road_painting_01'), at=lambda t, h: int(t > 64))
        self.assertEqual(self.grounds({'Ball': blob}, self.ball(snow), {'ball': spots}), (
            {'lands': {'ball': {'east': 'snow', 'west': 'snow'}}, 'mixed': {}, 'trees': {}, 'trees_fit': {}}, {}, {'ball': 'snow'}))
        self.assertEqual(self.grounds({'Ball': blob}, self.ball(desert), {'ball': spots})[2], {}, 'two words')
        paint = self.blob(('snow_01', 'road_painting_01'), at=lambda t, h: int(t > 64))
        got, left, land = self.grounds({'Ball': paint}, self.ball(desert), {'ball': spots})
        self.assertEqual((got['lands'], left, land), ({'ball': {'east': 'snow'}}, {}, {}), 'one with no word: no row for it, and none for the whole')

    def test_a_body_that_cannot_be_read_is_left_out(self):
        """With its reason; the others are built."""
        good, files = self.blob(), dict(self.ball(), **self.ball(folder='far', name='far_global_clim', n=16))
        far = {'tSphere': {'sMaterialTerrainPlanet': 'Textures/planets/global/sys/far/far.mtl', 'fPlanetTerrainRadius': 1e6, 'fFractalScale': 2.0, 'bRandomOffsetsIn2D': True}}
        of = lambda path: {'tSphere': dict(far['tSphere'], sMaterialTerrainPlanet=path)}                                                 # noqa: E731
        table, eco = [[0] * 128] * 127, {'uniqueEcoSystemsGUIDs': [self.GUID % 7] * 16}
        surface = [{'name': 'snow_01', 'surfaceBrush': {'weightedLayerTextures': [{'layerIndex': n, 'probability': 1}]}} for n in (2, 5)]
        self.assertEqual(self.grounds({'Ball': good, 'Far': self.blob(general=far)}, files)[:2],
                         ({'lands': {'ball': {'camp': 'snow'}, 'far': {'camp': 'snow'}}, 'mixed': {}, 'trees': {}, 'trees_fit': {}}, {}), 'as it should be')
        for why, blob, change in (
                ('brushIDLUT is not a table of 128 x 128', self.blob(general=far, brushIDLUT=table), {}),
                ('objectPresetLUT is not a table of 128 x 128', self.blob(general=far, objectPresetLUT=[[0] * 127] * 128), {}),
                ('splatMap has 63 numbers', self.blob(general=far, splatMap=[0] * 63), {}),
                ('a surface this reader does not know: lava_crust', self.blob(general=dict(far, brushes=surface[:1])), {}),
                ('IndexError', self.blob(general=dict(far, brushes=surface[1:])), {}),
                ('KeyError', self.blob(general=dict(far, textureLayers={})), {}),
                ('no climate map of moon', self.blob(general=of('Textures/planets/global/sys/moon/moon.mtl')), {}),
                ('are no BC5 level of 16 x 16', self.blob(general=far), {'data\\textures\\planets\\global\\sys\\far\\far_global_clim.dds.1': bytes(64)}),
                ('no readable ecosystem 00000007', self.blob(general=dict(far, **eco)), {}),
                ('no odd_clim.dds in the archive', self.blob(general=dict(far, **eco)),
                 {'data\\libs\\ecosystems\\odd.eco': {'GUID': self.GUID % 7, 'Textures': {'ecoSystemClimateTexture': 'odd/odd_clim.tif'}}}),
                ('no readable object preset 00000003', self.blob(general=far, presets=[self.GUID % 3]), {}),
                ('no readable object preset 00000003', self.blob(general=far, presets=[self.GUID % 3]),
                 {'data\\libs\\objectpresets\\cut.opr': b'{"GUID": "%s", "Obj' % (self.GUID % 3).encode()}),
                ('KeyError', self.blob(general=far, presets=[self.GUID % 3]),
                 {'data\\libs\\objectpresets\\odd.opr': {'GUID': self.GUID % 3, 'ObjectPresetGroups': [{}]}}),
                ('AttributeError', self.blob(general=of(None)), {}),
                ('of a kind this reader does not know: eV6', self.blob(general=dict(far, bV5Planet='eV6')), {}),
                ('its grounds have no names', self.new_blob([]), {}),
                (self.br.GAS_GIANT, self.blob(sphere={'bGasGiant': True}, brushIDLUT=table), {})):
            with self.subTest(why=why):
                got, left, _ = self.grounds({'Far': blob, 'Ball': good}, dict(files, **change))
                self.assertEqual((got['lands'], list(left)), ({'ball': {'camp': 'snow'}}, ['Far']))
                self.assertIn(why, left['Far'])

    # ---- Nyx I: where trees can grow
    def plant(self, model='flora/tree/oak/oak_01', tall=(10, 1.5), **care):
        low = {k: dict(self.CARE, **care)[k] for k in self.CARE}
        out = {a + k[0].upper() + k[1:]: v[i] for k, v in low.items() for i, a in enumerate(('min', 'max'))}
        return dict(out, GUID=self.GUID % 5, subAssets=[{'geomPath': 'objects/planets/flora/bush/b_01.cgf', 'assetSizeY': 90, 'vRandomScale': [1, 1]},
                                                        {'geomPath': 'Objects/planets/%s.cgf' % model, 'assetSizeY': tall[0], 'vRandomScale': [1, tall[1]]}])

    def test_where_a_tree_can_live(self):
        """1,000 mm of rain and 20 degrees at the sea, on ground 1,000 m above it: 17 degrees there. In at each end of a tree's
        six, out just past it."""
        m = self.br.Bc5(self.level(8, 4, lambda x, y: (102, 153)), 8, 4)
        p = {'radius': 1000000.0, 'rain': [0, 2500], 'warmth': [-10, 40]}
        fits = lambda pos=(0, 0, 1001000), **care: self.br.trees_fit(p, m, [self.plant(**care)], pos)                                 # noqa: E731
        for care, a, b in (('annualRainfall', 999.9, 1000.1), ('temperature', 16.9, 17.1), ('elevation', 999.9, 1000.1)):
            self.assertEqual([fits(**{care: x}) for x in ((a, 9999), (b, 9999), (-9999, b), (-9999, a))], [True, False, True, False], care)
        self.assertEqual([fits((0, r, 0), temperature=(-20, 18)) for r in (1000000, 1001000)], [False, True], 'too warm at the sea')
        self.assertEqual([fits((0, r, 0), temperature=(-20, 21)) for r in (1000000, 999000)], [True, True], 'and no warmer below it')
        self.assertFalse(self.br.trees_fit(p, m, [], (0, 0, 1001000)))
        east = self.br.Bc5(self.level(16, 8, lambda x, y: (60 * x, 0)), 16, 8)
        self.assertEqual([self.br.trees_fit(p, east, [self.plant(annualRainfall=(0, 700))], pos) for pos in ((0, 1e6, 0), (0, -1e6, 0))], [True, False],
                         'longitude 90, then -90')
        north = self.br.Bc5(self.level(16, 8, lambda x, y: (120 * y, 0)), 16, 8)
        self.assertEqual([self.br.trees_fit(p, north, [self.plant(annualRainfall=(0, 700))], (5e5, 0, z)) for z in (8.67e5, -8.67e5)], [True, False])

    def test_nyx_i_has_trees_that_can_grow(self):
        """Its outposts that are no forest, by the tall living trees of its own list; it gets none of the other three tables."""
        row = lambda place, **change: dict({'place': place, 'kind': 'outpost', 'body': 'Ball', 'system': 'Sys', 'land': 'desert', 'local': [1000500, 0, 0]}, **change)   # noqa: E731
        own = [row('b-farm'), row('a-farm'), row('wood', land='forest'), row('town', kind='settlement'), row('west', kind='region'), row('high', local=[1009000, 0, 0]),
               row('odd', land=None), row('other', body='Else')]
        wet = self.texture('data\\textures\\planets\\global\\sys\\ball\\ball_hum_temp.dds', 8, 4, self.level(8, 4, lambda x, y: (102, 153)))
        tree = self.plant(elevation=(0, 3000))
        for name, plant, ids, want in (('oak_01', tree, 5, ['a-farm', 'b-farm', 'odd']), ('oak_dead_01', tree, 5, []), ('oak_01', tree, 6, None),
                                       ('oak_01', dict(tree, **self.plant(tall=(9.5, 1.5), elevation=(0, 3000))), 5, []),
                                       ('oak_01', self.plant('flora/bush/oak_01', elevation=(0, 3000)), 5, [])):
            got, left, land = self.grounds({'Ball': self.new_blob([self.GUID % 0, self.GUID % ids])},
                                           dict(wet, **{'data\\libs\\planets\\climate_assets\\%s.climasset' % name: plant}), {'x': {}}, own)
            self.assertEqual(got, {'lands': {}, 'mixed': {}, 'trees': {}, 'trees_fit': {'ball': want} if want else {}}, (name, ids))
            self.assertEqual((left, land), ({} if want is not None else {'Ball': 'no readable plant %s in the archive' % (self.GUID % 6)}, {}))

    # ---- the committed table
    def test_the_table(self):
        doc = load('daylight.json')
        lands, bodies, places = doc['lands'], doc['bodies'], doc['places']
        self.assertEqual(doc['_meta']['left_out_land'], {'Crusader': self.br.GAS_GIANT})
        self.assertEqual(sum(map(len, lands.values())), 519)
        self.assertEqual({k: set(v) for k, v in lands.items()}, {k: set(v) for k, v in places.items() if k != 'crusader'}, 'every place of the 25 others has a word')
        self.assertEqual({w for v in lands.values() for w in v.values()}, self.br.LAND_WORDS)
        self.assertEqual({k: b['land'] for k, b in bodies.items() if 'land' in b},
                         {'arccorp': 'city', 'vatra': 'desert', 'vuur': 'volcanic', 'fairo': 'desert', 'adir': 'desert'})
        for k in lands:
            self.assertEqual(bodies[k].get('land'), next(iter(lands[k].values())) if len(set(lands[k].values())) == 1 else None, k)
        self.assertEqual({k: sum(map(len, doc[k].values())) for k in ('mixed', 'trees', 'trees_fit')}, {'mixed': 45, 'trees': 59, 'trees_fit': 167})
        self.assertEqual(set(doc['trees_fit']), {'nyx-i'})
        own = {v['place']: v for v in load('locations.json')['locations'].values() if v.get('body') == 'Nyx I' and 'local' in v}
        for table in ('mixed', 'trees', 'trees_fit'):
            for body, ids in doc[table].items():
                self.assertEqual(ids, sorted(set(ids)), (table, body))
                self.assertTrue(ids and set(ids) <= set(own if table == 'trees_fit' else places[body]), (table, body))
        self.assertFalse([p for k, ids in doc['trees'].items() for p in ids if lands[k][p] == 'forest'])
        self.assertFalse([p for p in doc['trees_fit']['nyx-i'] if own[p]['kind'] != 'outpost' or own[p]['land'] == 'forest'])
        for body, place, word in (('microtech', 'new-babbage', 'snow'), ('hurston', 'lorville', 'desert'), ('arccorp', 'area18', 'city')):
            self.assertEqual(lands[body][place], word)
        self.assertEqual([p in doc['trees_fit']['nyx-i'] for p in ('covalex-main-site-j6it41', 'covalex-complex-u3qn17', 'covalex-center-w9ig05')],
                         [True, False, False], 'grass; a desert; a forest, which says it already')
        self.assertLess((REF / 'daylight.json').stat().st_size, 60 * 1024)


class GuildJobs(unittest.TestCase):
    """guild_jobs.json (plan T1127, stage D): the hostile sites of Nyx I with their turrets and our ratings, and the
    words of guild_jobs.hand.json, which the builder refuses when they name nothing of this build or run too long.
    What it refuses is tried on the hand file with the jobs that are done put back as they were flown (`flown`)."""

    @classmethod
    def setUpClass(cls):
        from test_guildjobs import flown
        cls.br = import_generator()
        cls.doc, cls.hand = load('guild_jobs.json'), load('guild_jobs.hand.json')
        cls.flown = flown(cls.hand)
        cls.sites = cls.doc['sites']
        cls.contracts = load('contracts.json')['contracts']

    def records(self, **change):
        """What `build_surface` hands on, made back from the committed table; `change` = {place: fields}. With it the
        committed file must come out of the hand file again, the game not read."""
        out = {}
        for place, s in self.sites.items():
            r = {'kind': 'site', 'stance': 'hostile', 'body': 'Nyx I', 'place': place, 'name': s['name'], 'size': s['size'],
                 'land': s['land'], 'turret_sizes': s['turrets'], 'generators': s['generators'],
                 'guard_spots': {'open': s['open'], 'indoors': s['indoors']}}
            r.update(change.get(place, {}))
            out['code of ' + place] = {k: v for k, v in r.items() if v or v == ''}
        for code, v in load('locations.json')['locations'].items():
            if v.get('guild_hall') and v.get('body') == 'Nyx I':
                out[code] = {'kind': 'site', 'stance': 'mixed', 'body': 'Nyx I', 'place': v['place'], 'name': v['name'], 'guild_halls': 1}
        return out

    def rated(self, kind, sites):
        out = defaultdict(list)
        for s in sites:
            out[s['rate'][kind]].append(s['name'])
        return {k: sorted(v) for k, v in out.items()}

    # ------------------------------------------------------------------ the sites
    def test_every_hostile_site_of_nyx_i(self):
        locs = {v['place']: v for v in load('locations.json')['locations'].values()
                if v['kind'] == 'outpost' and v['body'] == 'Nyx I' and v.get('stance') == 'hostile'}
        self.assertEqual(len(self.sites), 244)
        self.assertEqual(set(self.sites), set(locs))
        for place, s in self.sites.items():
            with self.subTest(place=place):
                self.assertEqual(set(s) - {'notes'}, {'name', 'size', 'land', 'turrets', 'generators', 'open', 'indoors', 'rate'})
                self.assertEqual(s['land'], locs[place].get('land'))
                self.assertEqual((s['name'], len(s['turrets'])), (locs[place]['name'], locs[place].get('turrets', 0)))
                self.assertEqual(s['turrets'], sorted(s['turrets']))
                self.assertIn(s['size'], self.br.GUILD_SIZES)
                self.assertEqual(s['rate'], {k: self.br.rate_site(k, s) for k in ('terminal', 'target', 'generators', 'indoors')})
        self.assertLess((REF / 'guild_jobs.json').stat().st_size, 100000)

    def test_the_large_sites(self):
        """By air or on the ground (T1142): a size 6 goes by air at the two over open land with few guards alone, and the
        two depots without one stand in a forest; every other large site is better gone in for on the ground. Generator
        Strike goes in on foot (T1256): the five sites with one machine and no size 8 are taken, the other thirteen given back."""
        large = [s for s in self.sites.values() if s['size'] in ('L', 'XL')]
        got = self.rated('target', large)
        self.assertEqual({k: len(v) for k, v in got.items()}, {'yellow': 4, 'red': 15}, 'no large site is easy: two have no size 6, and stand in a forest')
        self.assertEqual(got['yellow'], ['Bloodthirst Storage', "Diablo's Quarters", "Razor's Edge Habs", 'Shortspear Depot'])
        got = self.rated('generators', [s for s in large if s['generators']])
        self.assertEqual({k: len(v) for k, v in got.items()}, {'green': 2, 'yellow': 3, 'red': 13})
        job = next(j for j in self.doc['jobs'] if j['id'] == 'generator-strike')
        board, by_name = job['board'], {s['name']: s for s in large}
        self.assertEqual((board['go'], board['harder']), (["Diablo's Quarters", "Razor's Edge Habs"], ["Slinger's Quarters", 'Killjoy Habs', 'Liberated Habs Leonard']))
        self.assertEqual((sorted(board['go']), sorted(board['harder'])), (got['green'], got['yellow']))
        self.assertEqual(job['words'], {'go': 'Take it', 'harder': 'Take it, trees', 'ground': 'Give back'})
        self.assertEqual({by_name[n]['generators'] for n in board['go'] + board['harder']}, {1}, 'one machine')
        self.assertEqual([by_name[n]['land'] for n in board['go']], ['desert', 'grass'])
        rest = {n for n in got['red'] if not n.startswith(('Liberated Fort', 'Liberated Stronghold'))}      # what its words say of the thirteen
        self.assertEqual((rest, board['ground']), ({'Bloodthirst Storage'}, 'Bloodthirst Storage, every Fort and Stronghold'))
        self.assertEqual((by_name['Bloodthirst Storage']['generators'], by_name['Bloodthirst Storage']['land']), (3, 'forest'))
        forts = [by_name[n] for n in got['red'] if n not in rest]
        self.assertEqual((len(forts), all(8 in s['turrets'] for s in forts), min(s['generators'] for s in forts), max(s['generators'] for s in forts)), (12, True, 6, 12))
        for n in board['go'] + board['harder']:                     # where to stand, and no landing by the ship
            self.assertRegex(by_name[n]['notes']['generators'], r'^Machine .* Stand ')

    def test_sites_by_name(self):
        for place, turrets, generators in (
                ('liberated-stronghold-livesey', [1, 1, 3, 3, 6, 6, 8, 8, 8], 6), ('biter-s-quarters', [1], 2),
                ('bloodthirst-storage', [1, 3], 3), ('moraine-depot-of-strength-ix', [], 2),
                ('moraine-depot-of-dedication-vi', [1, 3], 0)):
            with self.subTest(place=place):
                self.assertEqual((self.sites[place]['turrets'], self.sites[place]['generators']), (turrets, generators))
        for place, kind, rate in (
                ('moraine-depot-of-dedication-vi', 'target', 'yellow'), ('stomper-s-mine', 'target', 'red'),
                ('strongsteel-stash', 'target', 'green'), ('bleeder-s-dig-site', 'target', 'red'), ('slinger-s-quarters', 'target', 'red'),
                ('diablo-s-quarters', 'target', 'yellow'), ('spinebreak-farm', 'terminal', 'yellow'), ('bladerun-habs', 'terminal', 'green'),
                ('ratbag-s-mine', 'terminal', 'yellow'), ('liberated-construction-site-yussef', 'terminal', 'yellow'),
                ('moraine-farm-of-loyalty', 'terminal', 'green'), ('killjoy-habs', 'terminal', 'red'),
                ('moraine-moisture-farm-of-power', 'indoors', 'green'), ('liberated-habs-leonard', 'indoors', 'yellow'),
                ('bloodthirst-storage', 'indoors', 'red')):
            with self.subTest(place=place, kind=kind):
                self.assertEqual(self.sites[place]['rate'][kind], rate)

    def test_the_four_rules_at_their_edges(self):
        def rate(kind, turrets=(), size='S', open_=0, land='desert', generators=1):
            return self.br.rate_site(kind, {'turrets': list(turrets), 'size': size, 'open': open_, 'land': land, 'generators': generators})
        g, y, r = 'green', 'yellow', 'red'
        for kind, cases in {
            'terminal': (((), g), ((1,), g), ((1, 1), y), ((3,), y), ((1, 3), y), ((6,), r), ((8,), r)),
            'target': (((), g), ((3, 3), g), ((3, 6), y), ((6, 6), y), ((1, 8), r), ((3, 6, 8), r)),
            'generators': (((), g), ((1, 1), g), ((3, 3), g), ((3, 6), g), ((6, 6), g), ((8,), r), ((1, 8), r)),
            'indoors': (((), g), ((1, 1), g), ((3,), y), ((6,), y), ((8,), r))}.items():
            for turrets, want in cases:
                with self.subTest(kind=kind, turrets=turrets):
                    self.assertEqual(rate(kind, turrets), want)
        for land, want, small in (('forest', [g, g, y, r, r], y), ('swamp', [g, g, y, r, r], y), ('grass', [g, g, g, y, r], g),
                                  ('mountains', [g, g, g, r, r], g), ('alpine', [g, g, g, r, r], g), (None, [g, g, g, r, r], g)):
            # among trees a size 3 is harder, and a size 6 is by air over open land alone
            self.assertEqual([rate('target', t, land=land) for t in ((), (1, 1), (1, 3), (3, 6), (8,))], want, land)
            # one machine is shot from outside wherever it stands, the surer with open ground before it (T1256)
            clear = g if land == 'grass' else y
            self.assertEqual([rate('generators', t, land=land) for t in ((), (1, 1), (1, 3), (3, 6), (8,))], [g, g, clear, clear, r], land)
            self.assertEqual([rate('terminal', t, land=land) for t in ((), (1,), (3,))], [g, small, y], land)
        self.assertEqual([rate('target', (3, 6), open_=n) for n in (10, 11)], [y, r])        # and only with few guards about, since the user lands
        self.assertEqual(rate('target', (1, 3), open_=30), g)
        self.assertEqual([rate('generators', (3, 6), open_=n) for n in (10, 11, 30)], [g, g, g], 'nobody lands at a machine')
        for turrets, want in (((), [g, g, g]), ((1,), [g, g, g]), ((1, 3), [r, g, r]), ((3, 6), [r, g, r]), ((8,), [r, r, r])):
            self.assertEqual([rate('generators', turrets, generators=n) for n in (0, 1, 2)], want, turrets)
        self.assertEqual([rate('terminal', (1,), open_=n) for n in (3, 4)] + [rate('terminal', open_=30)], [g, y, g])
        self.assertEqual([rate('indoors', (1,), open_=n) for n in (3, 4, 10, 11)], [g, y, y, r])
        self.assertEqual([rate('terminal', size=z) for z in ('XS', 'S', 'M', 'L', 'XL', None)], [g, g, r, r, r, None])
        self.assertEqual([rate('target', size=None), rate('generators', size=None), rate('indoors', size=None)], [g] * 3)
        with self.assertRaises(ValueError):
            rate('parking')

    def test_only_the_named_hostile_sites_of_nyx_i(self):
        base = {'kind': 'site', 'stance': 'hostile', 'body': 'Nyx I', 'name': 'A', 'place': 'a'}
        others = ({'stance': 'friendly'}, {'stance': None}, {'kind': 'town'}, {'body': 'Pyro I'})
        got = self.br.guild_sites({i: dict(base, place=str(i), **o) for i, o in enumerate(({},) + others)})
        self.assertEqual(got, {'0': {'name': 'A', 'size': None, 'land': None, 'turrets': [], 'generators': 0, 'open': 0, 'indoors': 0, 'rate': {
            'terminal': None, 'target': 'green', 'generators': 'green', 'indoors': 'green'}}})

    # ------------------------------------------------------------------ the words
    def test_the_committed_table_is_the_hand_files(self):
        got, left = self.br.build_guild_jobs(self.records(), self.hand, self.contracts)
        self.assertEqual(left, {})
        self.assertEqual({k: v for k, v in self.doc.items() if k != '_meta'}, got)
        self.assertEqual(self.doc['_meta']['left_out'], {})
        self.assertEqual(self.doc['_meta']['fire_from'], self.hand['fire_from'])
        self.assertEqual({v['name']: v['notes'] for v in self.sites.values() if 'notes' in v},
                         {k: v['notes'] for k, v in self.hand['sites'].items()})
        self.assertEqual(self.doc['_meta']['counts'], {'jobs': 11, 'sites': 244, 'notes': 69})

    def test_the_jobs(self):
        jobs = {j['id']: j for j in self.doc['jobs']}
        self.assertEqual([(j['id'], j['take']) for j in self.doc['jobs']], [
            ('generator-strike', 'yes'), ('clear-the-board', 'yes'), ('put-a-stop-to', 'ok'), ('cease-and-desist', 'ok'),
            ('chase-down', 'leave'), ('crash-the-party', 'leave'), ('generator-demolition', 'leave'), ('recover-data', 'leave'),
            ('return-stolen-goods', 'leave'), ('install-server-killer', 'leave'), ('ferret-out', 'leave')])
        by_name = {s['name']: s for s in self.sites.values()}
        for j in self.doc['jobs']:
            with self.subTest(job=j['id']):
                for m in j['match']:            # the job's name is how the contract's own title starts
                    self.assertTrue(self.contracts[m]['title'].startswith(j['name']), self.contracts[m]['title'])
                self.assertEqual('steps' in j, j['take'] != 'leave')
                if j['take'] == 'leave':        # no list of sites and no way in for a job to leave
                    self.assertLessEqual(set(j), {'id', 'name', 'match', 'take', 'prize', 'why'})
                for board in [j.get('board', {})] + list(j.get('at', {}).values()):
                    self.assertEqual(set(board) - {'why'}, set(board.get('why', {})) or set(board), 'every group has its reason, or none has')
                    for v in board.values():
                        for name in v if isinstance(v, list) else ():
                            self.assertIn(by_name[name]['size'], j['steps'][0]['sizes'], name)
                self.assertEqual(bool(j.get('how')), j['take'] == 'yes')
                self.assertEqual(j['name'] in self.doc['standing'], j['take'] == 'ok')
        # two contracts are titled "Crash the Party": the one here is the first, drawn at Contractor
        self.assertEqual(jobs['crash-the-party']['match'], ['CB_MG_R_Eckhart_MultiKillHVT_M'])
        self.assertEqual(self.contracts['CB_MG_G_Eckhart_MultiKillHVT_H']['title'], 'Crash the Party')
        self.assertEqual([[s['kind'] for s in jobs[k]['steps']] for k in ('clear-the-board', 'generator-strike')],
                         [['terminal', 'target'], ['generators']])
        self.assertEqual({k: jobs[k]['why'] for k in ('chase-down', 'crash-the-party', 'generator-demolition')},
                         {'chase-down': 'Owned since Dec 31.', 'crash-the-party': 'Owned since Dec 24.', 'generator-demolition': 'Owned since Dec 26.'})
        self.assertEqual([j['id'] for j in self.doc['jobs'] if 'words' in j or 'on_foot' in j], ['generator-strike'])

    def test_what_the_words_claim_of_the_sites(self):
        """The claims that name turrets, held against the table: a patch that breaks one breaks this."""
        sites = list(self.sites.values())
        jobs = {j['id']: j for j in self.doc['jobs']}
        self.assertEqual(set(self.doc['opening']['turrets']), {str(n) for s in sites for n in s['turrets']},
                         'a line for every size of turret there is')
        self.assertEqual(self.doc['opening']['turrets']['8']['do'], 'On the ground')      # the page's own word: it draws the size red by it
        # each hall's names lie in its own region, over open ground, and what a job says to do on the ground is all that is red there
        first, second = [h['name'] for h in self.doc['halls']]
        ground = {v['region']: v['land'] for v in load('locations.json')['locations'].values() if v.get('body') == 'Nyx I' and v.get('land') and v.get('region')}
        self.assertEqual([ground[self.region(h)] for h in (first, second)], ['desert', 'grass'])
        self.assertEqual({j['id'] for j in self.doc['jobs'] if j.get('regional')}, {'clear-the-board'})
        first_sites = {s['name'] for s in sites if s['size'] in ('XS', 'S') and 'terminal' in s.get('notes', {})}
        for hall in (first, second):
            region = [s for s in sites if self.region(s['name']) == self.region(hall)]
            hard = {s['name'] for s in region if s['rate']['target'] == 'red'}
            m = {s['name'] for s in region if s['size'] == 'M'}
            self.assertEqual(hard & m, {"Bleeder's Dig Site"} if hall == first else {'Moraine Farm of Dedication'})
            board = jobs['clear-the-board']['board'] if hall == first else jobs['clear-the-board']['at'][hall]
            self.assertLessEqual(set(board['go']), {s['name'] for s in region}, hall)
            self.assertEqual(set(board['harder']), {s['name'] for s in region if s['name'] in first_sites and s['rate']['terminal'] == 'yellow'})
            for name in {s for s in hard if 'Quebec' not in s} | {s['name'] for s in region if s['rate']['target'] == 'yellow'}:
                self.assertTrue(any(w in board['ground'] for w in name.replace("'s", '').split() if w not in ('Liberated', 'Moraine', 'Mine', 'Farm', 'of', 'Site')), name)
        self.assertFalse([s['name'] for s in sites if s['size'] in ('S', 'M') and 8 in s['turrets']])
        clear = jobs['clear-the-board']['board']        # the four with one M1 in its region are as good, by the reason's word
        self.assertEqual({s['rate']['terminal'] for s in sites if s['name'] in first_sites and s['turrets'] == [1] and self.region(s['name']) == self.region(first)}, {'green'})
        self.assertEqual(clear['why']['go'], 'no turret; one M1 is fine too')
        self.assertEqual([n for n in clear['go'] if next(s for s in sites if s['name'] == n)['turrets']], [])
        self.assertEqual({s['name'] for s in sites if s['size'] in ('L', 'XL') and 8 in s['turrets']},
                         {s['name'] for s in sites if s['size'] in ('L', 'XL')
                          and s['name'].startswith(('Liberated Fort', 'Liberated Stronghold'))})

    def region(self, name):
        got = {v['region'] for v in load('locations.json')['locations'].values()
               if name in (v['name'], v.get('map_name')) and v.get('body') == 'Nyx I' and v.get('region')}
        self.assertEqual(len(got), 1, name)
        return got.pop()

    def test_the_halls_are_guild_halls(self):
        self.refused(lambda h, j: h['halls'][0].__setitem__('name', 'Levski'), ('halls[0]', 'not the name of a guild hall'))
        self.refused(lambda h, j: h['halls'].append(h['halls'][0]), ('halls:', 'at most 2'))
        self.refused(lambda h, j: j['crash-the-party']['at'].__setitem__('Covalex Center W9IG05', {'go': 'Any'}), ('.at', 'unknown key'))
        self.refused(lambda h, j: j['crash-the-party']['at']['Covalex Main Site J6IT41'].__setitem__('go', ["Killjoy Habs"]), ('at[Covalex Main Site J6IT41].go', 'red'))
        self.refused(lambda h, j: [j['generator-strike']['board'].pop(k) for k in ('go', 'harder')], ('generator-strike', "no 'go'"))

    def test_little_of_the_player(self):
        """The file is public. Since T1256 it names the ships and the rifle the way is for, and since when a job's prize is owned;
        what those ships carry, the home and the money stay out, and the scope and the suppressor change too often to be named."""
        words = json.dumps({k: v for k, v in self.hand.items() if k != 'sites'}, ensure_ascii=False)
        self.assertNotRegex(words, r'(?i)\b(Liberator|Pisces|P8-SC|Levski|you own|the one held|balance|aUEC|Tacit|EE08)\b')
        self.assertEqual([j['id'] for j in self.hand['jobs'] if 'owned' in json.dumps(j).lower()], ['chase-down', 'crash-the-party', 'generator-demolition'])
        self.assertNotIn('owned', json.dumps({k: v for k, v in self.hand.items() if k not in ('jobs', '_doc')}).lower())

    def test_nothing_is_said_of_turrets_and_the_bike(self):
        """Whether turrets fire at it is not known (T1255): no text says that they do or that they do not."""
        def texts(v):
            return [v] if isinstance(v, str) else [t for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else ()) for t in texts(x)]
        bike = [t for t in texts({k: v for k, v in self.hand.items() if k != '_doc'}) if re.search(r'(?i)pulse|bike', t)]
        self.assertEqual(len(bike), 5)
        for sentence in (s for t in bike for s in re.split(r'[.:] ', t) if re.search(r'(?i)pulse|bike', s)):
            self.assertNotRegex(sentence, r'(?i)turret|fire|shoot|shot|spare|radar|safe')

    # ------------------------------------------------------------------ what the builder refuses
    def refused(self, change, words, records=None):
        """A copy of the hand file with `change` made to it is refused, and the reason holds each of `words`."""
        hand = json.loads(json.dumps(self.flown))
        change(hand, {j['id']: j for j in hand['jobs']})
        with self.assertRaises(self.br.GuildHandError) as cm:
            self.br.build_guild_jobs(records or self.records(), hand, self.contracts)
        for w in words:
            self.assertIn(w, str(cm.exception))

    def test_names_this_build_does_not_have(self):
        def put(job, key, value):
            return lambda hand, jobs: jobs[job].__setitem__(key, value)
        cases = {
            'no contract': (put('chase-down', 'match', ['CB_MG_G_Eckhart_Locate']), ('chase-down', 'CB_MG_G_Eckhart_Locate')),
            'no guild contract': (put('chase-down', 'match', [next(k for k in self.contracts if not k.startswith('CB_MG_'))]),
                                  ('chase-down', 'no guild contract')),
            'match twice': (put('ferret-out', 'match', ['CB_MG_G_Eckhart_Locate-KillHVT_H']), ('ferret-out', 'jobs[chase-down]')),
            'take': (put('chase-down', 'take', 'maybe'), ('chase-down', "'maybe'")),
            'kind': (lambda h, j: j['chase-down']['steps'][1].__setitem__('kind', 'tower'), ('chase-down].steps[1]', "'tower'")),
            'size': (lambda h, j: j['chase-down']['steps'][1].__setitem__('sizes', ['L', 'XXL']), ('chase-down', "'XXL'")),
            'board name': (lambda h, j: j['generator-strike']['board']['harder'].append('Killjoy Hab'), ('generator-strike', "'Killjoy Hab'")),
            'a friendly site': (lambda h, j: j['chase-down']['board']['go'].append('Covalex Center W9IG05'),
                                ('chase-down', 'Covalex Center W9IG05')),
            'a site': (lambda h, j: h['sites'].__setitem__('Nowhere', {'is': 'S 1', 'notes': {'terminal': 'x'}}), ('sites[Nowhere]',)),
            'a kind of note': (lambda h, j: h['sites']["Razor's Edge Habs"]['notes'].__setitem__('generator', 'x'), ("Razor's Edge Habs", "'generator'")),
            'the rating': (lambda h, j: j['generator-strike']['board']['harder'].append('Bloodthirst Storage'), ('generator-strike', 'Bloodthirst Storage', 'red')),
            'the rating is the first step\'s': (lambda h, j: j['chase-down']['board'].update(go=['Killjoy Habs']), ('Killjoy Habs', 'red')),
            'go is green': (lambda h, j: j['generator-strike']['board'].update(go=['Killjoy Habs']), ('Killjoy Habs', 'not green')),
            'a verdict': (lambda h, j: j['chase-down']['board'].update(names=[]), ('chase-down', "'names'")),
            'the ground is red': (lambda h, j: j['generator-strike']['board'].update(ground=['Killjoy Habs']), ('board.ground', 'yellow', 'not red')),
            'no leave at a board': (lambda h, j: j['chase-down']['board'].update(leave='x'), ('chase-down].board', "'leave'")),
            'a reason of no group': (lambda h, j: j['generator-strike']['board'].pop('go'), ('board.why', "'go'")),
            'words of its own, one missing': (lambda h, j: j['generator-strike']['words'].pop('ground'), ('generator-strike].words', "no 'ground'")),
            'words of its own, one too many': (lambda h, j: j['generator-strike']['words'].update(leave='x'), ('generator-strike].words', "'leave'")),
            'on foot is true or not there': (put('generator-strike', 'on_foot', 'yes'), ('generator-strike].on_foot', 'not true')),
            'no way in': (lambda h, j: h.pop('way_in'), ("no 'way_in'",)),
            'a turret at the way in': (lambda h, j: h['way_in'].update(turrets={}), ('way_in', "'turrets'")),
            'the reasons are a map': (lambda h, j: j['chase-down']['board'].update(why='x'), ('board.why', 'not a map')),
            'a key': (put('chase-down', 'prise', 'x'), ('chase-down', "'prise'")),
            'an id twice': (put('chase-down', 'id', 'crash-the-party'), ('crash-the-party', 'used twice')),
            'the seconds': (lambda h, j: h.__setitem__('late_s', 9), ('fire_s, late_s',)),
        }
        for what, (change, words) in cases.items():
            with self.subTest(what):
                self.refused(change, words)
        two = self.records(**{'spinebreak-farm': {'name': 'Killjoy Habs'}})
        self.refused(lambda h, j: h['sites'].pop('Spinebreak Farm'), ('Killjoy Habs', 'not the name of one hostile site'), two)

    def test_a_job_without_what_its_take_needs(self):
        for job, key in [('chase-down', k) for k in ('what', 'how', 'board', 'steps', 'prize', 'match')] + [('ferret-out', 'why')]:
            with self.subTest(job=job, key=key):
                self.refused(lambda h, j: j[job].pop(key), ('jobs[%s]' % job, repr(key)))

    def test_every_text_has_its_bound(self):
        long = lambda n: 'x' * (n + 1)
        cases = [('tip', 90, lambda h, j, t: h.__setitem__('tip', t)),
                 ('drop', 72, lambda h, j, t: h.__setitem__('drop', t)),
                 ('opening.title', 48, lambda h, j, t: h['opening'].__setitem__('title', t)),
                 ('way_in.title', 48, lambda h, j, t: h['way_in'].__setitem__('title', t)),
                 ('way_in.lines[3]', 90, lambda h, j, t: h['way_in']['lines'].__setitem__(3, t)),
                 ('jobs[generator-strike].words.harder', 14, lambda h, j, t: j['generator-strike']['words'].__setitem__('harder', t)),
                 ('opening.lines[1]', 90, lambda h, j, t: h['opening']['lines'].__setitem__(1, t)),
                 ('opening.turrets[8].do', 18, lambda h, j, t: h['opening']['turrets']['8'].__setitem__('do', t)),
                 ('opening.turrets[8].reach', 18, lambda h, j, t: h['opening']['turrets']['8'].__setitem__('reach', t)),
                 ('standing', 72, lambda h, j, t: h.__setitem__('standing', t)),
                 ('jobs[chase-down].how[0]', 60, lambda h, j, t: j['chase-down']['how'].__setitem__(0, t)),
                 ('jobs[chase-down].board.ground', 60, lambda h, j, t: j['chase-down']['board'].__setitem__('ground', t)),
                 ('jobs[chase-down].board.harder', 60, lambda h, j, t: j['chase-down']['board'].__setitem__('harder', t)),
                 ('jobs[chase-down].board.why.harder', 60, lambda h, j, t: j['chase-down']['board']['why'].__setitem__('harder', t)),
                 ('jobs[chase-down].steps[1].red', 92, lambda h, j, t: j['chase-down']['steps'][1].__setitem__('red', t)),
                 ("sites[Diablo's Quarters].notes.generators", 90, lambda h, j, t: h['sites']["Diablo's Quarters"]['notes'].__setitem__('generators', t)),
                 ('jobs[ferret-out].why', 90, lambda h, j, t: j['ferret-out'].__setitem__('why', t)),
                 ('jobs[chase-down].board.go', 60, lambda h, j, t: j['chase-down']['board'].__setitem__('go', t)),
                 ('jobs[chase-down].steps[1].rule', 92, lambda h, j, t: j['chase-down']['steps'][1].__setitem__('rule', t)),
                 ('jobs[chase-down].steps[1].plan[0]', 72, lambda h, j, t: j['chase-down']['steps'][1]['plan'].__setitem__(0, t))]
        cases += [('jobs[chase-down].%s' % k, n, lambda h, j, t, k=k: j['chase-down'].__setitem__(k, t))
                  for k, n in (('name', 40), ('prize', 40), ('runs', 28), ('what', 90))]
        for at, most, put in cases:
            with self.subTest(at):
                self.refused(lambda h, j: put(h, j, long(most)), (at + ':', 'at most %d' % most))
                hand = json.loads(json.dumps(self.flown))
                put(hand, {j['id']: j for j in hand['jobs']}, 'x' * most)
                self.br.build_guild_jobs(self.records(), hand, self.contracts)        # at the bound it stands
        self.refused(lambda h, j: h.__setitem__('tip', ' a'), ('tip:', 'not a text'))

    def test_highlights_only(self):
        """The whole text is SC Guide's: at most four opening lines, two plan lines a step, nine names at the board."""
        for block in ('way_in', 'opening'):
            self.refused(lambda h, j: h[block]['lines'].append('x'), (block + '.lines:', 'at most 4'))
        self.refused(lambda h, j: j['chase-down']['steps'][0]['plan'].append('x'), ('chase-down].steps[0].plan:', 'at most 2'))
        names = [s['name'] for s in self.sites.values() if s['rate']['terminal'] == 'yellow'][:10]
        self.assertEqual(len(names), 10)
        self.refused(lambda h, j: j['chase-down']['board'].__setitem__('harder', names), ('chase-down].board.harder:', 'at most 9'))
        self.refused(lambda h, j: j['chase-down']['how'].extend('xx'), ('chase-down].how:', 'at most 2'))

    def test_a_refusal_ends_the_run(self):
        game = mock.Mock()
        with self.assertRaises(SystemExit) as cm:
            self.br.guild_or_exit(game, self.records(), dict(self.hand, tip=''), self.contracts)
        self.assertIn('guild_jobs.hand.json', str(cm.exception.code))
        self.assertIn("'tip'", str(cm.exception.code))
        self.assertIn('Nothing written', str(cm.exception.code))
        game.close.assert_called_once_with()
        with self.assertRaises(self.br.GuildHandError):
            self.br.build_guild_jobs(self.records(), {}, self.contracts)

    def test_a_note_of_a_site_that_has_changed_is_left_out_and_printed(self):
        for change, now in (({'turret_sizes': [3]}, 'L 3'), ({'turret_sizes': []}, 'L -'), ({'size': 'M'}, 'M 3+6'), ({'size': None}, '? 3+6')):
            with self.subTest(now=now), mock.patch('builtins.print') as said:
                hand = json.loads(json.dumps(self.hand))
                for j in hand['jobs']:                    # the board's names are held to the ratings: not the question here
                    if 'board' in j:
                        j['board'] = {'go': 'any'}
                doc, left = self.br.guild_or_exit(None, self.records(**{'razor-s-edge-habs': change}), hand, self.contracts)
                self.assertEqual(left, {"Razor's Edge Habs": 'written for L 3+6, now %s' % now})
                self.assertNotIn('notes', doc['sites']['razor-s-edge-habs'])
                self.assertEqual(sum('notes' in s for s in doc['sites'].values()), 68)
                self.assertEqual(said.call_count, 1)
                self.assertIn("Razor's Edge Habs", said.call_args[0][0])

    def test_the_hand_file_counts_for_this_table_alone(self):
        br = self.br
        with tempfile.TemporaryDirectory() as d, mock.patch.object(br, 'HERE', Path(d)), \
                mock.patch.object(br, 'GUILD_HAND', Path(d) / 'guild_jobs.hand.json'):
            def hashes(text):
                br.GUILD_HAND.write_text(text, encoding='utf-8')
                return br.table_inputs('guild_jobs'), br.table_inputs('ships')
            first, then = hashes('{}'), hashes('{"jobs": []}')
        self.assertNotEqual(first[0], then[0])
        self.assertEqual(first[1], then[1])


if __name__ == '__main__':
    unittest.main()
