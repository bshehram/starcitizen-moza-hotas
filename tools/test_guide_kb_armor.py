"""Tests of SC Guide's `armor` table (plan T854, stage K6): tools/scguide/kb/armor.py on the invented records of
tools/scguide_fixture/game/armor.json. Run from the project root:
    python -m unittest discover -s tools -p "test_guide_kb_armor.py"
Nothing here reads Data.p4k or the real guide/data/: the runs use the stage's fixture file alone, through
tools/guide_test_support.py (its docstring has the rule).
PageFold imports tools/gameplan.py, the page's own fold, to prove the table folds as the page does; it goes at the
cutover with gameplan.py.
"""
import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import guide                                   # noqa: E402
from scguide.kb import common, armor           # noqa: E402
from guide_test_support import stage_fixture, stage_source, REFERENCE   # noqa: E402  (the stage's own records alone)

NO_GAME = ['System', 'explorer.exe', 'python.exe']


def source(mutate=None):
    """A FixtureSource of the armor fixture alone; `mutate(doc)` may change the records first."""
    return stage_source('armor', edit=mutate)


def table(mutate=None):
    """The finished, checked doc, as guide.py would write it."""
    src = source(mutate)
    doc = armor.build(common.Context(src, 'live', REFERENCE))
    doc = common.finish(doc, 'armor', 'live', common.build_of(src), 'sha256:test', today='2026-01-01')
    common.check_doc('armor', doc)
    return doc


def record(doc, short):
    return next(r for r in doc['records'] if r['name'] == 'EntityClassDefinition.' + short)


class Census(unittest.TestCase):
    def test_every_armor_record_is_kept_or_left_out_by_a_reason(self):
        self.assertEqual(table()['_meta']['census'], {
            'Char_Armor_Arms.Light': {'db': 3, 'kept': 2, 'left_out': {'no_name': 1}},
            'Char_Armor_Backpack.Personal': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Armor_Helmet.Helmet': {'db': 2, 'kept': 2, 'left_out': {}},
            'Char_Armor_Helmet.Light': {'db': 2, 'kept': 2, 'left_out': {}},
            'Char_Armor_Legs.Heavy': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Armor_Legs.Light': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Armor_Torso.Heavy': {'db': 2, 'kept': 2, 'left_out': {}},
            'Char_Armor_Torso.Light': {'db': 3, 'kept': 1, 'left_out': {'placeholder': 1, 'template': 1}},
            'Char_Armor_Torso.Medium': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Armor_Undersuit.UNDEFINED': {'db': 2, 'kept': 2, 'left_out': {}}})

    def test_kept_equals_the_records(self):
        doc = table()
        self.assertEqual(sum(t['kept'] for t in doc['_meta']['census'].values()), len(doc['records']), 15)
        self.assertNotIn('zeta_hat_01_01_01', doc['records'])           # clothing is not armor
        self.assertNotIn('zeta_cooler_fx', doc['records'])

    def test_a_record_dropped_without_a_reason_fails_the_census(self):
        real = common.Census.keep

        def lose_one(self, rtype, n=1):
            if rtype == 'Char_Armor_Legs.Light':
                return
            real(self, rtype, n)
        with mock.patch.object(common.Census, 'keep', lose_one):
            with self.assertRaises(common.CensusError) as e:
                table()
        self.assertIn('Char_Armor_Legs.Light: 1 in the database, 0 accounted for', str(e.exception))


class Records(unittest.TestCase):
    def test_shape_rules_hold(self):                                    # R-K4 to R-K6 (check_doc raises otherwise)
        doc = table()
        for rid, r in doc['records'].items():
            self.assertEqual((r['id'], r['kind']), (rid, 'gear'))
            self.assertTrue(r['guid'] and r['src']['record'] and r['src']['file'])

    def test_a_full_core(self):
        r = table()['records']['zeta_armor_light_core_01_01_01']
        self.assertEqual(r['name'], 'Zeta Core')
        self.assertEqual((r['class'], r['weight'], r['item_type']), ('Core', 'Light', 'Char_Armor_Torso.Light'))
        self.assertEqual((r['maker'], r['maker_name'], r['links']), ('zeta', 'Zeta Works', {'maker': ['maker:zeta']}))
        self.assertEqual(r['protects'], ['torso', 'leftArm'])
        self.assertEqual(r['stats'], {
            'damage_macro': 'FxLight', 'resist': {'physical': 0.8, 'energy': 0.8, 'distortion': 0.9, 'thermal': 0.8,
                                                  'biochemical': 0.8, 'stun': 0.7},
            'impact_force': 0.9, 'temp_min': -20.0, 'temp_max': 40.0, 'radiation_capacity': 1000.0,
            'radiation_scrub': 5.0, 'gforce_resist': 0.0, 'storage_uscu': 3000, 'volume_uscu': 120000})
        self.assertEqual(r['header'], {'Item Type': 'Armor', 'Damage Reduction': '20%', 'Temp. Rating': '-20 / 40'})
        self.assertTrue(r['desc'].startswith('A light core for testing'))
        self.assertNotIn('<', r['desc'])

    def test_suit_parts(self):
        r = table()['records']['kilo_flightsuit_01_01_01']
        self.assertEqual(r['stats']['gas'], {'Oxygen': 0.00625})
        self.assertEqual((r['stats']['eva_speed'], r['stats']['eva_speed_boost'], r['stats']['gforce_resist']), (6.0, 9.5, 2.5))
        self.assertEqual(table()['records']['zeta_armor_light_helmet_01_01_01']['stats']['atmosphere'], 0.0015)

    def test_a_missing_figure_is_absent_never_0(self):                   # R-K5
        doc = table()
        bare = doc['records']['zeta_backpack_dmg_01']                    # no stat component, no maker
        for k in ('stats', 'maker', 'maker_name', 'links', 'protects', 'header', 'desc', 'weight'):
            self.assertNotIn(k, bare)
        helmet = doc['records']['kilo_flightsuit_helmet_01_01_01']       # no armor or clothing component
        self.assertNotIn('stats', helmet)
        heavy = doc['records']['zeta_combat_heavy_core_02_04_01']['stats']   # a macro with two resistances only
        self.assertEqual(heavy['resist'], {'physical': 0.6, 'energy': 0.6})
        self.assertNotIn('impact_force', heavy)
        self.assertNotIn('temp_min', heavy)
        pants = doc['records']['rho_pants_01_01_01']['stats']                 # clothing with no temperature part
        self.assertNotIn('temp_min', pants)
        self.assertNotIn('temp_max', pants)
        self.assertEqual(pants['radiation_capacity'], 1000.0)
        legs = doc['records']['zeta_armor_light_legs_01_01_01']['stats']     # a 0 the record holds stays 0
        self.assertEqual((legs['temp_min'], legs['radiation_capacity']), (0.0, 0.0))

    def test_every_field_described(self):                                # R-K6, and no description of nothing
        doc = table()
        paths = {p for r in doc['records'].values() for p, _v in common.leaf_paths(r)}
        for f in armor.FIELDS:
            if f.endswith('.*'):
                self.assertTrue(any(p.startswith(f[:-1]) for p in paths), f)
            else:
                self.assertIn(f, paths)

    def test_a_missing_macro_names_the_record_and_field(self):
        def drop(doc):
            doc['records'] = [r for r in doc['records'] if r['name'] != 'DamageResistanceMacro.FxHeavy']
        with self.assertRaises(common.ShapeError) as e:
            table(drop)
        self.assertEqual(e.exception.field, 'SCItemSuitArmorParams.damageResistance')
        self.assertIn(common.short(e.exception.record), ('rho_jacket_01_01_01', 'rho_pants_01_01_01',
                                                        'zeta_combat_heavy_core_02_03_01', 'zeta_combat_heavy_core_02_04_01'))

    def test_a_record_with_no_guid_is_refused(self):
        def blank(doc):
            doc['records'][0]['guid'] = ''
        with self.assertRaises(common.ShapeError) as e:
            table(blank)
        self.assertEqual(e.exception.field, 'guid')

    def test_two_records_with_one_id_are_refused(self):
        def twin(doc):
            r = copy.deepcopy(doc['records'][0])
            r['name'] = r['name'].upper().replace('ENTITYCLASSDEFINITION', 'EntityClassDefinition')
            doc['records'].append(r)
        with self.assertRaises(common.ShapeError) as e:
            table(twin)
        self.assertEqual(e.exception.field, 'id')


ITEM, KEPT, CODE, NAME, MODULE = 'zeta_armor_light_core_01_01_01', 'SCItemManufacturer.ZETA', 'zeta', 'Zeta Works', armor


class Makers(unittest.TestCase):
    """The one maker rule (ruling T876 section 7; T886): `maker` and `links.maker` only for a maker places_extra keeps,
    else the one kept maker of the named record's English name; `maker_name` is the named record's name, as before."""

    def maker_of(self, ref, *extra, item=ITEM):
        """`item` names `ref` as its maker; `extra` SCItemManufacturer records (name, folder, label key or None for
        the kept maker's own) are added. Returns ((maker, maker_name) present, links.maker, _meta.makers)."""
        def mutate(doc):
            kept = next(r for r in doc['records'] if r['name'] == KEPT)
            for i, (name, folder, key) in enumerate(extra):
                doc['records'].append({'name': name if '-' in name else 'SCItemManufacturer.' + name,
                                       'struct': 'SCItemManufacturer', 'guid': '00000000-0000-0000-0000-0000000098%02d' % i,
                                       'file': 'libs/foundry/records/scitemmanufacturer/%s%s.xml' % (folder, name.lower()),
                                       'data': {'_type': 'SCItemManufacturer', 'Code': name.upper(),
                                                'Localization': {'_type': 'SCItemLocalization',
                                                                 'Name': key or kept['data']['Localization']['Name']}}})
            rec = next(r for r in doc['records'] if r['name'] == 'EntityClassDefinition.' + item)
            next(c for c in rec['data']['Components'] if c['_type'] == 'SAttachableComponentParams')['AttachDef']['Manufacturer'] = ref
        doc = table(mutate)
        r = doc['records'][item.lower()]
        return ({f: r[f] for f in ('maker', 'maker_name') if f in r}, (r.get('links') or {}).get('maker'),
                doc['_meta']['makers'])

    def test_a_left_out_maker_named_as_one_kept_maker_links_that_maker(self):
        fields, link, counts = self.maker_of('SCItemManufacturer.Dupe', ('Dupe', 'paintcolorlogos/', None))
        self.assertEqual((fields, link), ({'maker': CODE, 'maker_name': NAME}, ['maker:' + CODE]))
        self.assertEqual(counts.get('same_name_maker'), 1)

    def test_a_maker_with_a_placeholder_name_is_none(self):
        # the shape of 4.10.3's `fta` and `mis` on armor (ruling T876 section 3)
        fields, link, counts = self.maker_of('SCItemManufacturer.Junk', ('Junk', '', '@LOC_PLACEHOLDER'))
        self.assertEqual(link, None)
        self.assertNotIn('maker', fields)
        self.assertEqual(counts.get('no_name'), 1)

    def test_a_guid_or_a_reference_to_no_record_is_none(self):
        for ref, case in (('ab12cd34-0000-4000-8000-000000000001', 'guid'), ('SCItemManufacturer.Gone', 'no_record')):
            fields, link, counts = self.maker_of(ref)
            self.assertEqual((fields, link), ({}, None), ref)
            self.assertEqual(counts.get(case), 1, ref)

    def test_the_rule_it_imports_moves_its_generator(self):
        self.assertTrue({'ship_specs.py', 'places_extra.py'} <= {Path(f).name for f in MODULE.GENERATOR_EXTRA})


class Fold(unittest.TestCase):
    def test_entries(self):
        doc = table()
        e = doc['entries']
        self.assertEqual(sorted(e), ['kilo_flightsuit_01', 'rho_01', 'vex_01', 'zeta_armor_light_01', 'zeta_backpack_dmg_01',
                                     'zeta_combat_heavy_02'])
        z = e['zeta_armor_light_01']
        self.assertEqual((z['name'], z['sub'], z['set'], z['model']), ('Zeta', 'Light armor', 'zeta_armor_light', '01'))
        self.assertEqual([(p['piece'], p['records']) for p in z['pieces']], [
            ('helmet', ['zeta_armor_light_helmet_01_01_01', 'zeta_armor_light_helmet_01_02_01']),
            ('core', ['zeta_armor_light_core_01_01_01']),
            ('arms', ['zeta_armor_light_arms_01_01_01', 'zeta_armor_light_arms_01_03_01']),   # 01_01 first, though longer
            ('legs', ['zeta_armor_light_legs_01_01_01'])])
        night = doc['records']['zeta_armor_light_helmet_01_02_01']
        self.assertEqual((night['entry'], night['piece'], night['finish']), ('zeta_armor_light_01', 'helmet', 'Night'))
        self.assertNotIn('finish', doc['records']['zeta_armor_light_helmet_01_01_01'])

    def test_base_is_the_shortest_name_without_01_01(self):
        h = table()['entries']['zeta_combat_heavy_02']
        self.assertEqual(h['pieces'][0]['records'], ['zeta_combat_heavy_core_02_04_01', 'zeta_combat_heavy_core_02_03_01'])
        self.assertEqual(h['name'], 'Brute Core')

    def test_flight_suit_jacket_and_a_lone_record(self):
        e = table()['entries']
        self.assertEqual([(p['piece'], p['shown']) for p in e['kilo_flightsuit_01']['pieces']],
                         [('helmet', 'Helmet'), ('flightsuit', 'Flight suit')])
        self.assertEqual(e['kilo_flightsuit_01']['sub'], 'Undersuits and flight suits')
        self.assertEqual(e['rho_01']['pieces'], [{'piece': 'jacket', 'shown': 'Core', 'records': ['rho_jacket_01_01_01']},
                                                 {'piece': 'pants', 'shown': 'Legs', 'records': ['rho_pants_01_01_01']}])
        self.assertEqual((e['rho_01']['name'], e['rho_01']['sub']), ('Rho Armor', 'Heavy armor'))   # a tie goes to the heavier
        self.assertEqual((e['vex_01']['name'], e['vex_01']['sub']), ('Vex', 'Undersuits and flight suits'))
        lone = e['zeta_backpack_dmg_01']
        self.assertEqual((lone['sub'], lone['pieces']), ('Backpacks', [{'piece': 'backpack', 'shown': 'Backpack',
                                                                         'records': ['zeta_backpack_dmg_01']}]))
        self.assertNotIn('set', lone)

    def test_a_broken_fold_is_refused(self):
        entries, of = armor.fold({'a_helmet_01_01_01': {'short': 'a_helmet_01_01_01', 'name': 'A Helmet',
                                                         'type': 'Char_Armor_Helmet', 'subtype': 'Light'}})
        recs = {'a_helmet_01_01_01': {'entry': 'a_01'}, 'stray': {'entry': 'stray'}}
        with self.assertRaises(common.TableError):
            armor.check_entries(entries, recs)                          # a record in no entry
        with self.assertRaises(common.TableError):
            armor.check_entries(entries, {'a_helmet_01_01_01': {'entry': 'other'}})


class PageFold(unittest.TestCase):
    """The page's fold (gameplan.make_catalog) on the same items gives entries of this table with the same pieces."""

    def test_page_entries_are_table_entries(self):
        import gameplan
        doc = table()
        bps = {}
        for rid, r in doc['records'].items():
            short = common.short(r['src']['record'])
            t, s = r['item_type'].rsplit('.', 1)
            bps['BP_CRAFT_' + short] = {'class': 'player', 'category': 'FPSArmours', 'tiers': [], 'source': 'default',
                                        'item': {'entity': short, 'name': r['name'], 'type': t, 'subtype': s,
                                                 'manufacturer': {'code': 'ZETA', 'name': 'Zeta Works'}}}
        cat = gameplan.make_catalog({'blueprints': bps})
        page = [e for _sub, es in cat['groups']['armor'] for e in es]
        self.assertEqual(len(page), len(doc['entries']))
        for e in page:
            ids = {common.make_id(bps[m]['item']['entity']) for m in e['members']}
            entry = {doc['records'][i]['entry'] for i in ids}
            self.assertEqual(len(entry), 1, e['id'])
            mine = doc['entries'][entry.pop()]
            self.assertEqual(ids, {i for p in mine['pieces'] for i in p['records']})
            self.assertEqual((e['name'], e['sub']), (mine['name'], mine['sub']))
            if e['kind'] == 'set':
                self.assertEqual(sorted(set(e['pieces'].values())), sorted(p['shown'] for p in mine['pieces']))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_armor_'))
        stage_fixture('armor', self.tmp / 'fx')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def kb(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = guide.main(['kb', 'build', '--fixture', str(self.tmp / 'fx'), '--data', str(self.tmp / 'data'),
                               '--only', 'armor'] + list(extra), names=NO_GAME)
        return code, out.getvalue()

    def test_written_then_same_bytes_and_check(self):                    # R-K3
        self.assertEqual(self.kb()[0], 0)
        p = self.tmp / 'data' / 'game' / 'live' / 'armor.json'
        first = p.read_bytes()
        self.assertEqual(self.kb()[0], 0)
        self.assertEqual(p.read_bytes(), first)
        code, text = self.kb('--check')
        self.assertEqual(code, 0, text)
        meta = json.loads(first)['_meta']
        self.assertEqual((meta['table'], meta['channel']), ('armor', 'live'))
        self.assertIn('entries', json.loads(first))

    def test_discovered(self):
        self.assertIn('armor', [t for t, _m, _f in guide.table_list(guide.discover())])
        self.assertEqual(armor.DECL['armor']['kinds'], {'gear': 'records'})


if __name__ == '__main__':
    unittest.main()
