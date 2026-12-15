"""Tests of SC Guide's `clothing` table (plan T854, stage K6, its second half): tools/scguide/kb/clothing.py on the
invented records of tools/scguide_fixture/game/clothing.json. Run from the project root:
    python -m unittest discover -s tools -p "test_guide_kb_clothing.py"
Nothing here reads Data.p4k or the real guide/data/: the runs use the stage's fixture file alone, through
tools/guide_test_support.py (its docstring has the rule), except test_merged_with_armor, which adds armor's file
(`also`), so another stage's file cannot move a count here.
PageItems imports tools/gameplan.py, the page's own catalog, to prove the clothing items the page files under its armor
group are entries of this table; it goes at the cutover with gameplan.py.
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
from scguide.kb import common, clothing        # noqa: E402
from guide_test_support import stage_fixture, stage_source, REFERENCE   # noqa: E402  (the stage's own records alone)

NO_GAME = ['System', 'explorer.exe', 'python.exe']


def source(mutate=None):
    """A FixtureSource of the clothing fixture alone; `mutate(doc)` may change the records first."""
    return stage_source('clothing', edit=mutate)


def table(mutate=None):
    """The finished, checked doc, as guide.py would write it."""
    src = source(mutate)
    doc = clothing.build(common.Context(src, 'live', REFERENCE))
    doc = common.finish(doc, 'clothing', 'live', common.build_of(src), 'sha256:test', today='2026-01-01')
    common.check_doc('clothing', doc)
    return doc


class Census(unittest.TestCase):
    def test_every_clothing_record_is_kept_or_left_out_by_a_reason(self):
        self.assertEqual(table()['_meta']['census'], {
            'Char_Accessory_Eyes.UNDEFINED': {'db': 1, 'kept': 1, 'left_out': {}},                 # eyewear (T879)
            'Char_Clothing_Backpack.UNDEFINED': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Clothing_Feet.UNDEFINED': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Clothing_Hands.Medical': {'db': 1, 'kept': 0, 'left_out': {'internal_part': 1}},
            'Char_Clothing_Hands.UNDEFINED': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Clothing_Hat.UNDEFINED': {'db': 2, 'kept': 1, 'left_out': {'no_name': 1}},
            'Char_Clothing_Legs.Medium': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Clothing_Torso_0.UNDEFINED': {'db': 3, 'kept': 1, 'left_out': {'placeholder': 1, 'template': 1}},
            'Char_Clothing_Torso_1.Heavy': {'db': 1, 'kept': 1, 'left_out': {}},
            'Char_Clothing_Torso_1.Male': {'db': 1, 'kept': 0, 'left_out': {'no_name': 1}},     # "<= PLACEHOLDER =>"
            'Char_Clothing_Torso_1.UNDEFINED': {'db': 2, 'kept': 2, 'left_out': {}},
            'Char_Head_Piercings.UNDEFINED': {'db': 2, 'kept': 1, 'left_out': {'no_name': 1}}})  # piercings (T879)

    def test_kept_equals_the_records(self):
        doc = table()
        self.assertEqual(sum(t['kept'] for t in doc['_meta']['census'].values()), len(doc['records']), 11)
        self.assertIn('quil_shades_01_01_01', doc['records'])             # eyewear is worn: kept since T879
        self.assertIn('quil_stud_ear_01', doc['records'])                 # and so are piercings
        self.assertNotIn('quil_ring_nose_01', doc['records'])             # a piercing with no English name
        self.assertNotIn('med_fxc_body_arml', doc['records'])

    def test_a_record_dropped_without_a_reason_fails_the_census(self):
        real = common.Census.keep

        def lose_one(self, rtype, n=1):
            if rtype == 'Char_Clothing_Hat.UNDEFINED':
                return
            real(self, rtype, n)
        with mock.patch.object(common.Census, 'keep', lose_one):
            with self.assertRaises(common.CensusError) as e:
                table()
        self.assertIn('Char_Clothing_Hat.UNDEFINED: 2 in the database, 1 accounted for', str(e.exception))


class Records(unittest.TestCase):
    def test_shape_rules_hold(self):                                    # R-K4 to R-K6 (check_doc raises otherwise)
        for rid, r in table()['records'].items():
            self.assertEqual((r['id'], r['kind'], r['entry']), (rid, 'gear', rid))
            self.assertTrue(r['guid'] and r['src']['record'] and r['src']['file'])
            self.assertNotIn('piece', r)
            self.assertNotIn('finish', r)

    def test_a_full_jacket(self):
        r = table()['records']['quil_jacket_01_01_01']
        self.assertEqual(r['name'], 'Quill Jacket')
        self.assertEqual((r['class'], r['item_type']), ('Jacket', 'Char_Clothing_Torso_1.UNDEFINED'))
        self.assertEqual((r['maker'], r['maker_name'], r['links']), ('quil', 'Quill Tailors', {'maker': ['maker:quil']}))
        self.assertEqual(r['stats'], {'temp_min': -10.0, 'temp_max': 30.0, 'radiation_capacity': 500.0, 'radiation_scrub': 2.0,
                                      'gforce_resist': 0.0, 'storage_uscu': 2000, 'volume_uscu': 8000})
        self.assertEqual(r['header'], {'Item Type': 'Jacket', 'Temp. Rating': '-10 / 30'})
        self.assertTrue(r['desc'].startswith('A jacket for testing'))
        self.assertNotIn('<', r['desc'])

    def test_class_by_item_type(self):
        recs = table()['records']
        self.assertEqual({rid: r['class'] for rid, r in recs.items()}, {
            'quil_armor_coat_01_01_01': 'Jacket', 'quil_backpack_01_01_01': 'Backpack', 'quil_gloves_01_01_01': 'Hands',
            'quil_hat_01_01_01': 'Hat', 'quil_jacket_01_01_01': 'Jacket', 'quil_jacket_01_01_02': 'Jacket',
            'quil_pants_01_01_01': 'Legs', 'quil_shirt_01_01_01': 'Shirt', 'quil_shoes_01_01_01': 'Feet',
            'quil_shades_01_01_01': 'Eyewear', 'quil_stud_ear_01': 'Piercing'})

    def test_armored_clothing_and_a_pack(self):
        recs = table()['records']
        coat = recs['quil_armor_coat_01_01_01']
        self.assertEqual((coat['weight'], coat['protects']), ('Heavy', ['torso']))
        self.assertEqual(coat['stats']['resist'], {'physical': 0.7, 'energy': 0.75, 'distortion': 0.9, 'thermal': 0.8,
                                                   'biochemical': 0.85, 'stun': 0.6})
        self.assertEqual((coat['stats']['damage_macro'], coat['stats']['impact_force'], coat['stats']['gforce_resist']),
                         ('FxcFull', 0.8, 1.5))
        pants = recs['quil_pants_01_01_01']
        self.assertEqual((pants['weight'], pants['protects']), ('Medium', ['leftLeg', 'rightLeg']))
        self.assertEqual(pants['stats']['resist'], {'physical': 0.9, 'energy': 0.95})
        self.assertNotIn('impact_force', pants['stats'])
        bag = recs['quil_backpack_01_01_01']['stats']
        self.assertEqual((bag['storage_uscu'], bag['volume_uscu'], bag['eva_speed'], bag['eva_speed_boost']), (40000, 60000, 4.0, 7.5))

    def test_a_missing_figure_is_absent_never_0(self):                   # R-K5
        recs = table()['records']
        bare = recs['quil_gloves_01_01_01']                              # no stat component
        for k in ('stats', 'weight', 'protects', 'header', 'desc'):
            self.assertNotIn(k, bare)
        shoes = recs['quil_shoes_01_01_01']                              # no maker; a 0 the record holds stays 0
        for k in ('maker', 'maker_name', 'links'):
            self.assertNotIn(k, shoes)
        self.assertEqual((shoes['stats']['temp_min'], shoes['stats']['radiation_capacity']), (0.0, 0.0))
        shirt = recs['quil_shirt_01_01_01']['stats']                     # clothing with no temperature part
        self.assertNotIn('temp_min', shirt)
        self.assertNotIn('temp_max', shirt)
        self.assertNotIn('storage_uscu', shirt)
        self.assertEqual(shirt['radiation_capacity'], 500.0)

    def test_every_field_described_and_seen(self):                        # R-K6, and no description of nothing
        doc = table()
        paths = {p for r in doc['records'].values() for p, _v in common.leaf_paths(r)}
        for f in clothing.FIELDS:
            if f.endswith('.*'):
                self.assertTrue(any(p.startswith(f[:-1]) for p in paths), f)
            else:
                self.assertIn(f, paths)

    def test_an_undescribed_stat_fails_the_run(self):                     # a helmet's atmosphere on clothing (R-K6)
        def breathe(doc):
            r = next(r for r in doc['records'] if r['name'].endswith('quil_hat_01_01_01'))
            r['data']['Components'].append({'_type': 'SCItemSuitHelmetParams', 'atmosphereCapacity': 0.5})
        with self.assertRaises(common.TableError) as e:
            table(breathe)
        self.assertIn('stats.atmosphere is not described', str(e.exception))

    def test_a_missing_macro_names_the_record_and_field(self):
        def drop(doc):
            doc['records'] = [r for r in doc['records'] if r['name'] != 'DamageResistanceMacro.FxcTwo']
        with self.assertRaises(common.ShapeError) as e:
            table(drop)
        self.assertEqual((common.short(e.exception.record), e.exception.field),
                         ('quil_pants_01_01_01', 'SCItemSuitArmorParams.damageResistance'))

    def test_a_record_with_no_guid_is_refused(self):
        def blank(doc):
            doc['records'][0]['guid'] = ''
        with self.assertRaises(common.ShapeError) as e:
            table(blank)
        self.assertEqual(e.exception.field, 'guid')

    def test_two_records_with_one_id_are_refused(self):
        def twin(doc):
            r = copy.deepcopy(doc['records'][0])
            r['name'] = 'EntityClassDefinition.QUIL_JACKET_01_01_01'
            doc['records'].append(r)
        with self.assertRaises(common.ShapeError) as e:
            table(twin)
        self.assertEqual(e.exception.field, 'id')


ITEM, KEPT, CODE, NAME, MODULE = 'quil_jacket_01_01_01', 'SCItemManufacturer.QUIL', 'quil', 'Quill Tailors', clothing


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


class Entries(unittest.TestCase):
    def test_each_record_is_an_entry_of_its_own(self):                   # no fold: a finish is an entry too
        doc = table()
        self.assertEqual(list(doc['entries']), sorted(doc['records']))
        self.assertEqual(doc['entries']['quil_jacket_01_01_02'], {
            'id': 'quil_jacket_01_01_02', 'name': 'Quill Jacket Night', 'sub': 'Jackets and outfits',
            'pieces': [{'piece': 'jacket', 'shown': 'Jacket', 'records': ['quil_jacket_01_01_02']}]})
        self.assertEqual({e['sub'] for e in doc['entries'].values()},
                         {'Jackets and outfits', 'Shirts', 'Pants', 'Footwear', 'Hats', 'Gloves', 'Backpacks', 'Eyewear',
                          'Piercings'})
        self.assertEqual(set(doc['_meta']['entry_fields']), {k for e in doc['entries'].values() for k in e})

    def test_a_broken_entry_map_is_refused(self):
        recs = {'a': {'entry': 'a'}, 'b': {'entry': 'b'}}
        one = lambda rid, held: {'id': rid, 'name': rid, 'sub': 'Hats', 'pieces': [{'piece': 'hat', 'shown': 'Hat', 'records': held}]}
        clothing.check_entries({'a': one('a', ['a']), 'b': one('b', ['b'])}, recs)
        for entries, records in (({'a': one('a', ['a'])}, recs),                         # a record in no entry
                                 ({'a': one('a', ['a', 'b']), 'b': one('b', ['b'])}, recs),  # two records in one entry
                                 ({'a': one('a', ['a'])}, {'a': {'entry': 'other'}})):      # a record naming another
            with self.assertRaises(common.TableError):
                clothing.check_entries(entries, records)


class PageItems(unittest.TestCase):
    """The page's catalog (gameplan.make_catalog) files clothing items in its armor group, one entry each (subgroup
    Clothing, or Medium / Heavy armor for a weighted subtype): every one is an entry of this table holding that item
    alone, under the same name."""

    def test_page_clothing_items_are_table_entries(self):
        import gameplan
        doc = table()
        bps = {}
        for rid, r in doc['records'].items():
            short = common.short(r['src']['record'])
            t, s = r['item_type'].rsplit('.', 1)
            bps['BP_CRAFT_' + short] = {'class': 'player', 'category': 'FPSArmours', 'tiers': [], 'source': 'default',
                                        'item': {'entity': short, 'name': r['name'], 'type': t, 'subtype': s,
                                                 'manufacturer': {'code': 'QUIL', 'name': 'Quill Tailors'}}}
        cat = gameplan.make_catalog({'blueprints': bps})
        page = [e for _sub, es in cat['groups']['armor'] for e in es]
        self.assertEqual(len(page), len(doc['records']))
        subs = {sub for sub, es in cat['groups']['armor'] for e in es}
        # a weighted subtype goes by its weight; eyewear and piercings (read since T879) the page files as Other armor
        self.assertEqual(subs, {'Clothing', 'Heavy armor', 'Medium armor', 'Other armor'})
        for e in page:
            self.assertEqual(len(e['members']), 1, e['id'])
            rid = common.make_id(bps[e['members'][0]]['item']['entity'])
            mine = doc['entries'][doc['records'][rid]['entry']]
            self.assertEqual(([i for p in mine['pieces'] for i in p['records']], mine['name']), ([rid], e['name']))


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_clothing_'))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def kb(self, fixture, only, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = guide.main(['kb', 'build', '--fixture', str(fixture), '--data', str(self.tmp / 'data'),
                               '--only', only] + list(extra), names=NO_GAME)
        return code, out.getvalue()

    def test_written_then_same_bytes_and_check(self):                    # R-K3
        stage_fixture('clothing', self.tmp / 'fx')
        self.assertEqual(self.kb(self.tmp / 'fx', 'clothing')[0], 0)
        p = self.tmp / 'data' / 'game' / 'live' / 'clothing.json'
        first = p.read_bytes()
        self.assertEqual(self.kb(self.tmp / 'fx', 'clothing')[0], 0)
        self.assertEqual(p.read_bytes(), first)
        code, text = self.kb(self.tmp / 'fx', 'clothing', '--check')
        self.assertEqual(code, 0, text)
        doc = json.loads(first)
        self.assertEqual((doc['_meta']['table'], doc['_meta']['channel']), ('clothing', 'live'))
        self.assertEqual(set(doc['entries']), set(doc['records']))

    def test_merged_with_armor(self):
        """Armor's fixture file and this stage's together: armor and clothing side by side, no kind:id in both (R-K4),
        and armor's clothing hat (a negative case for armor) is a clothing record."""
        code, text = self.kb(stage_fixture('clothing', self.tmp / 'both', also=('armor',)), 'armor,clothing')
        self.assertEqual(code, 0, text)
        live = self.tmp / 'data' / 'game' / 'live'
        arm = json.loads((live / 'armor.json').read_text(encoding='utf-8'))
        clo = json.loads((live / 'clothing.json').read_text(encoding='utf-8'))
        self.assertFalse(set(arm['records']) & set(clo['records']))
        self.assertIn('zeta_hat_01_01_01', clo['records'])
        self.assertTrue(set(table()['records']) <= set(clo['records']))
        self.assertFalse(any(r['item_type'].startswith('Char_Clothing') for r in arm['records'].values()))

    def test_discovered(self):
        self.assertIn('clothing', [t for t, _m, _f in guide.table_list(guide.discover())])
        self.assertEqual(clothing.DECL['clothing']['kinds'], {'gear': 'records'})


if __name__ == '__main__':
    unittest.main()
