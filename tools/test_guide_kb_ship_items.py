"""Tests of SC Guide's stage K3: the `ship_components` and `ship_weapons` tables (tools/scguide/kb/ship_items.py).

Run from the project root:  python -m unittest discover -s tools -p "test_guide_kb_ship_items.py"

On the invented fixture (tools/scguide_fixture/, the stage's file game/ship_items.json, written by a script in
the builder's scratchpad; no real item or maker). One test reads the installed build's tables (R-K7): it runs
when guide/data/game/live/ship_weapons.json exists (or GUIDE_K3_TABLES names the folder that holds it), and
skips otherwise.
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'dashboard' / 'reference'))
from test_guide_kb import run, NO_GAME           # noqa: E402  (K1's helpers: guide.main in this process)
from scguide.kb import common, ship_items as si  # noqa: E402
import build_reference as br                     # noqa: E402  (the dashboard's mining rule the port must equal)

FIX = HERE / 'scguide_fixture'
STAGE_FIX = FIX / 'game' / 'ship_items.json'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_k3_'))
        self.data = self.tmp / 'data'
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def build(self, fixture=FIX, *extra):
        code, text = run(['kb', 'build', '--fixture', str(fixture), '--data', str(self.data),
                          '--only', 'ship_components,ship_weapons'] + list(extra), names=NO_GAME)
        return code, text

    def table(self, name):
        return json.loads((self.data / 'game' / 'live' / ('%s.json' % name)).read_text(encoding='utf-8'))

    def edited_fixture(self, edit):
        """A copy of the fixture folder with the stage's file changed by edit(doc)."""
        folder = self.tmp / 'fix'
        shutil.copytree(FIX, folder)
        p = folder / 'game' / 'ship_items.json'
        doc = json.loads(p.read_text(encoding='utf-8'))
        edit(doc)
        p.write_text(json.dumps(doc), encoding='utf-8')
        return folder


def stage_records():
    return json.loads(STAGE_FIX.read_text(encoding='utf-8'))['records']


class Tables(Base):
    def setUp(self):
        super().setUp()
        code, self.text = self.build()
        self.assertEqual(code, 0, self.text)
        self.comp, self.weap = self.table('ship_components'), self.table('ship_weapons')

    def test_census_names_every_reason(self):
        """R-K2: per Type.SubType, the count, the kept and each reason the stage's rules give."""
        c, w = self.comp['_meta']['census'], self.weap['_meta']['census']
        self.assertEqual(c['PowerPlant.Power']['left_out'], {'no_name': 1, 'template': 1})
        self.assertEqual(c['Cooler.UNDEFINED']['left_out'].get('placeholder', 0) >= 1, True)
        # other stages' fixture files add guns of their own to the merged run (K4's loadouts): check this stage's own cases
        self.assertGreaterEqual(w['WeaponGun.Gun']['kept'], 1)
        self.assertGreaterEqual(w['WeaponGun.Gun']['left_out'].get('no_name', 0), 1)
        for doc in (self.comp, self.weap):
            self.assertEqual(common.census_problems(doc['_meta']['census']), [])

    def test_census_counts_the_source(self):
        """The census's database count of each type is the number of the source's entities of that type."""
        from collections import Counter
        merged = []
        for f in sorted((FIX / 'game').glob('*.json')):
            merged += json.loads(f.read_text(encoding='utf-8')).get('records') or []
        want = Counter()
        for r in merged:
            if r.get('struct') != 'EntityClassDefinition':
                continue
            ad = si.attach_def(r.get('data') or {})
            if ad.get('Type') in si.TABLE_OF:
                want[(si.TABLE_OF[ad['Type']], si.type_key(ad))] += 1
        got = Counter()
        for table, doc in (('ship_components', self.comp), ('ship_weapons', self.weap)):
            for k, t in doc['_meta']['census'].items():
                if k != 'AmmoParams':
                    got[(table, k)] = t['db']
        self.assertEqual(got, want)

    def test_ammunition_counted_once(self):
        """Joined into a kept gun or launcher: kept; a personal weapon's: other_table, named; the rest not_joined."""
        a = self.weap['_meta']['census']['AmmoParams']
        self.assertEqual(a, {'db': 5, 'kept': 2, 'left_out': {'not_joined': 2, 'other_table': 1},
                             'tables': {'other_table': 'fps_weapons'}})
        self.assertNotIn('AmmoParams', self.comp['_meta']['census'])

    def test_records_pass_the_table_rules(self):
        """R-K4, R-K5, R-K6 as common checks them; kind:id unique over both tables."""
        for name, doc in (('ship_components', self.comp), ('ship_weapons', self.weap)):
            self.assertEqual(common.record_problems(name, doc), [])
        ids = ['%s:%s' % (r['kind'], k) for d in (self.comp, self.weap) for k, r in d['records'].items()]
        self.assertEqual(len(ids), len(set(ids)))
        for d in (self.comp, self.weap):
            for r in d['records'].values():
                self.assertEqual(r['kind'], 'ship_item')
                self.assertRegex(r['guid'], r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', r['id'])  # every fixture file's records are merged in a run: any well-formed GUID

    def test_a_power_plant(self):
        r = self.comp['records']['powr_exmp_s01_samplepp']
        self.assertEqual(r['name'], 'Sample One')
        self.assertEqual((r['class'], r['type'], r['size'], r['grade'], r['use'], r['maker']),
                         ('Power plant', 'PowerPlant.Power', 1, 'B', 'Civilian', 'exmp'))
        self.assertEqual(r['links'], {'maker': ['maker:exmp']})
        self.assertEqual(r['stats'], {'health': 650, 'distortion_max': 1000, 'wear_hours': 25, 'power_out': 12,
                                      'coolant_draw': 3, 'em': 3100, 'ir': 900})
        self.assertEqual(r['desc'], 'A plain steady power plant.')          # header cut, markup out
        self.assertEqual(r['src']['record'], 'EntityClassDefinition.POWR_EXMP_S01_SamplePP')

    def test_typed_stats(self):
        recs = dict(self.comp['records'], **self.weap['records'])
        self.assertEqual(recs['shld_exmp_s01_guard']['stats']['shield_regen'], 100)       # float noise rounded
        self.assertEqual(recs['turr_exmp_s02_mount']['stats'], {
            'ports': 2, 'port_size': 3, 'yaw_speed': 80, 'yaw_limits': [-15, 15], 'pitch_speed': 60,
            'pitch_limits': [-10, 20]})                                                  # the seat port is no weapon port
        self.assertEqual(recs['mrck_exmp_s02_rack']['stats'], {'launch_delay': 0.125, 'ports': 4, 'port_size': 2})
        g = recs['gun_exmp_s02_zapper']['stats']
        self.assertEqual((g['fire_modes'], g['fire_rate'], g['projectile_speed'], g['range'], g['damage']),
                         (['Single', 'Burst Fire'], 600, 1000, 2000, {'energy': 50}))
        self.assertEqual(recs['misl_exmp_s02_dart']['stats']['damage'], {'physical': 1000})
        self.assertEqual(recs['salv_exmp_mod_scrape']['stats'],
                         {'speed_multiplier': 0.05, 'radius_multiplier': 6, 'extraction_efficiency': 0.6})
        self.assertEqual(recs['trac_exmp_s1_pull']['stats'], {'force_max': 600000, 'distance_max': 130, 'distance_full': 65})

    def test_a_figure_the_record_lacks_is_absent(self):
        """R-K5: no component, no stat (never 0); a magazine of 0 is no magazine; no maker, no link."""
        recs = dict(self.comp['records'], **self.weap['records'])
        self.assertNotIn('health', recs['mrck_exmp_s02_rack']['stats'])
        self.assertNotIn('em', recs['turr_exmp_s02_mount']['stats'])
        self.assertNotIn('ammo', recs['gun_exmp_s02_zapper']['stats'])
        self.assertEqual(recs['cml_exmp_flare']['stats']['ammo'], 20)
        self.assertNotIn('maker', recs['cml_exmp_flare'])
        self.assertNotIn('links', recs['cml_exmp_flare'])
        self.assertNotIn('grade', recs['turr_exmp_s02_mount'])
        self.assertNotIn('lock_range_min', recs['misl_exmp_s02_dart']['stats'])
        self.assertNotIn('energy', recs['misl_exmp_s02_dart']['stats']['damage'])   # 0 damage of a type: no entry

    def test_every_stat_is_described(self):
        """R-K6: an undescribed key makes the table fail; every key the fixture gives is described."""
        doc = copy.deepcopy(self.weap)
        del doc['_meta']['fields']['stats.fire_rate']
        self.assertTrue(any('stats.fire_rate' in p for p in common.record_problems('ship_weapons', doc)))

    def test_mining_figures(self):
        recs = self.weap['records']
        self.assertEqual(recs['lasr_exmp_s01_digger']['stats']['mining'], {
            'power': 1800, 'extraction': 900, 'throttle_min': 0.2, 'slots': 2, 'resistance': 25,
            'instability': -10, 'window': 0, 'rate': 0, 'filter': 5})
        self.assertEqual(recs['mmod_exmp_active_boost']['stats']['mining']['seconds'], 60)
        self.assertNotIn('seconds', recs['mmod_exmp_passive_steady']['stats']['mining'])   # passive: none (R-K5)


class MiningRuleEqualsTheDashboards(unittest.TestCase):
    """The port of build_reference's mining rule gives what the dashboard's own functions give (R-K7's ground)."""

    class FakeGame:
        def __init__(self, recs):
            self.data = {r['name']: r['data'] for r in recs}
            self.dc = self

        def record(self, name, depth=8):
            return copy.deepcopy(self.data.get(name))

        def label(self, key):
            return key

    def test_modules_and_laser(self):
        recs = stage_records()
        game = self.FakeGame(recs)
        seen = 0
        for r in recs:
            ad = si.attach_def(r['data'])
            short = common.short(r['name'])
            if ad.get('Type') == 'MiningModifier':
                mp = si.comp(r['data'], 'EntityComponentAttachableModifierParams')
                self.assertEqual(si.mining_module_entry(short, mp), br.mining_module_entry(short, mp), short)
                seen += 1
            if ad.get('Type') == 'WeaponMining':
                want = br.read_mining_laser(game, short)
                want = {k: v for k, v in want.items() if k not in ('record', 'name') and v is not None}
                self.assertEqual(si.mining_laser(r, r['data']), want, short)
                seen += 1
        self.assertEqual(seen, 3)

    def test_rounding_and_percents(self):
        for v in (24.299999, 1.0, 0, -15.5000001, 1e-7, 123456.7891, None):
            self.assertEqual(si.r3(v), br.r3(v), v)
        block = {'resistanceModifier': {'value': 12.3400001}, 'laserInstability': None,
                 'shatterdamageModifier': {'value': None}, 'optimalChargeWindowRateModifier': {'value': -7}}
        self.assertEqual(si.mining_percents(block), br.mining_percents(block))
        self.assertEqual(si.MINING_PCT, br.MINING_PCT)

    def test_unknown_activation_names_the_record(self):
        with self.assertRaises(common.ShapeError) as e:
            si.mining_module_entry('EntityClassDefinition.X', {'activationMethod': 'Sometimes'})
        self.assertIn('activationMethod', str(e.exception))


class Failures(Base):
    def test_ammunition_naming_no_record_fails_the_table(self):
        """A shape the extractor does not know fails its table, naming the record and the field (R-K9)."""
        def edit(doc):
            for r in doc['records']:
                if r['name'].endswith('GUN_EXMP_S02_Zapper'):
                    si.comp(r['data'], 'SAmmoContainerComponentParams')['ammoParamsRecord'] = 'AmmoParams.EXMP_Missing'
        code, text = self.build(self.edited_fixture(edit))
        self.assertEqual(code, 2, text)
        self.assertIn('ship_weapons', text)
        self.assertIn('AmmoParams.EXMP_Missing', text)
        self.assertIn('ammoParamsRecord', text)
        self.assertTrue((self.data / 'game' / 'live' / 'ship_components.json').exists())   # the other table written

    def test_no_personal_weapon_no_other_table(self):
        def edit(doc):
            doc['records'] = [r for r in doc['records'] if not r['name'].endswith('PWEP_EXMP_Pistol')]
        code, text = self.build(self.edited_fixture(edit))
        self.assertEqual(code, 0, text)
        a = self.table('ship_weapons')['_meta']['census']['AmmoParams']
        self.assertEqual(a, {'db': 5, 'kept': 2, 'left_out': {'not_joined': 3}})

    def test_a_left_out_launcher_joins_nothing(self):
        """The flare is joined only while its launcher is kept: unnamed, the launcher and its flare both go."""
        def edit(doc):
            for r in doc['records']:
                if r['name'].endswith('CML_EXMP_Flare'):
                    si.attach_def(r['data'])['Localization']['Name'] = '@LOC_PLACEHOLDER'
        code, text = self.build(self.edited_fixture(edit))
        self.assertEqual(code, 0, text)
        a = self.table('ship_weapons')['_meta']['census']['AmmoParams']
        self.assertEqual((a['kept'], a['left_out']['not_joined']), (1, 3))

    def test_two_runs_same_bytes_and_check(self):
        """R-K3 for the stage's tables."""
        self.assertEqual(self.build()[0], 0)
        first = {n: (self.data / 'game' / 'live' / ('%s.json' % n)).read_bytes() for n in si.TABLES}
        self.assertEqual(self.build()[0], 0)
        for n, b in first.items():
            self.assertEqual((self.data / 'game' / 'live' / ('%s.json' % n)).read_bytes(), b, n)
        self.assertEqual(self.build(FIX, '--check')[0], 0)


class InstalledBuild(unittest.TestCase):
    """R-K7 on the installed build: every mining laser and module of ship_weapons has mining.json's figures."""

    def test_mining_figures_equal_mining_json(self):
        folder = Path(os.environ.get('GUIDE_K3_TABLES') or (common.DATA / 'game' / 'live'))
        p = folder / 'ship_weapons.json'
        if not p.exists():
            self.skipTest('no installed-build table at %s' % p)
        doc = json.loads(p.read_text(encoding='utf-8'))
        mining = json.loads((HERE.parent / 'dashboard' / 'reference' / 'mining.json').read_text(encoding='utf-8'))
        if doc['_meta']['build'].get('version') != mining['_meta'].get('build'):
            self.skipTest('the table and mining.json are of different builds')
        by_record = {common.short(r['src']['record']): r for r in doc['records'].values()}
        want = {mining['laser']['record']: {k: v for k, v in mining['laser'].items() if k not in ('record', 'name')}}
        for m in mining['modules'].values():
            want[m['record']] = {k: v for k, v in m.items() if k != 'record' and v is not None}
        for rec, figures in sorted(want.items()):
            self.assertIn(rec, by_record, rec)
            self.assertEqual(by_record[rec]['stats']['mining'], figures, rec)
        self.assertEqual(len(want), 30)


if __name__ == '__main__':
    unittest.main()
