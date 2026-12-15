#!/usr/bin/env python3
"""Tests of SC Guide's `fps_weapons` table (plan T854, stage K5; tools/scguide/kb/fps_weapons.py).

Run from the project root:  python -m unittest discover -s tools -p "test_guide_kb_fps_weapons.py"

On the invented records of tools/scguide_fixture/game/fps_weapons.json (no real item or maker): the census
(R-K2) with one record for each left-out reason, the records' shape (R-K4, R-K6), figures the record lacks
left out (R-K5), the ammunition joined from the stock magazine or the weapon's own container, links only to
records the table keeps, a record shape it does not know refused by name, and the table written through
`guide.py kb build` (R-K3). Every run holds the stage's own fixture file alone, through tools/guide_test_support.py
(its docstring has the rule); K1's tests build every stage's file together. Nothing here reads the game.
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import guide                                   # noqa: E402
from scguide.kb import common, fps_weapons as fw   # noqa: E402
from guide_test_support import stage_fixture, stage_doc, source_of, REFERENCE   # noqa: E402  (the stage's own records)

NO_GAME = ['System', 'explorer.exe', 'python.exe']


def fixture_doc():
    return stage_doc('fps_weapons')


def build(doc=None):
    """The finished, checked table from a fixture doc (the stage's file by default)."""
    src = source_of(doc or fixture_doc())
    ctx = common.Context(src, 'live', REFERENCE)
    out = common.finish(fw.build(ctx), fw.TABLE, 'live', common.build_of(src), 'sha256:test', today='2026-12-15')
    common.check_doc(fw.TABLE, out)
    return out


def rec_data(doc, name):
    return next(r for r in doc['records'] if r['name'] == 'EntityClassDefinition.' + name)['data']


def comp(data, ctype):
    return next(c for c in data['Components'] if c['_type'] == ctype)


class Census(unittest.TestCase):
    def test_every_record_accounted_for_by_reason(self):
        c = build()['_meta']['census']
        self.assertEqual(c, {
            'WeaponAttachment.Barrel': {'db': 2, 'kept': 1, 'left_out': {'internal_part': 1}},
            'WeaponAttachment.FiringMechanism': {'db': 1, 'kept': 0, 'left_out': {'internal_part': 1}},
            'WeaponAttachment.IronSight': {'db': 2, 'kept': 1, 'left_out': {'template': 1}},
            'WeaponAttachment.Magazine': {'db': 1, 'kept': 1, 'left_out': {}},
            'WeaponPersonal.Gadget': {'db': 1, 'kept': 0, 'left_out': {'other_table': 1}},
            'WeaponPersonal.Grenade': {'db': 1, 'kept': 1, 'left_out': {}},
            'WeaponPersonal.Knife': {'db': 1, 'kept': 1, 'left_out': {}},
            'WeaponPersonal.Medium': {'db': 3, 'kept': 1, 'left_out': {'no_name': 1, 'placeholder': 1}},
            'WeaponPersonal.Small': {'db': 1, 'kept': 1, 'left_out': {}}})

    def test_other_types_not_counted_and_gadgets_named_to_tools(self):
        meta = build()['_meta']
        self.assertNotIn('Cargo.Cargo', meta['census'])
        self.assertEqual(meta['other_table'], {'WeaponPersonal.Gadget': 'tools'})
        self.assertNotIn('tstc_multitool_01', build()['records'])

    def test_kept_ids(self):
        self.assertEqual(sorted(build()['records']), [
            'tstc_barrel_comp_s2', 'tstc_grenade_01', 'tstc_knife_01', 'tstc_optics_x4_s2',
            'tstc_pistol_energy_01', 'tstc_rifle_ballistic_01', 'tstc_rifle_ballistic_01_mag'])

    def test_ship_folder_attachment_is_internal_even_when_named(self):
        doc = fixture_doc()
        # the ship barrel has a real label: the folder alone decides
        self.assertIn('tstc_ship_barrel_s1', json.dumps(doc))
        self.assertNotIn('tstc_ship_barrel_s1', build(doc)['records'])

    def test_a_census_that_does_not_add_up_is_refused(self):
        out = build()
        out['_meta']['census']['WeaponPersonal.Medium']['kept'] += 1
        with self.assertRaises(common.CensusError):
            common.check_doc(fw.TABLE, out)


class Records(unittest.TestCase):
    def setUp(self):
        self.recs = build()['records']

    def test_rifle_whole(self):
        r = self.recs['tstc_rifle_ballistic_01']
        self.assertEqual((r['kind'], r['name'], r['class'], r['type'], r['maker'], r['size']),
                         ('gear', 'Testco R1 Rifle', 'Assault Rifle', 'WeaponPersonal.Medium', 'tstc', 2))
        self.assertEqual(r['guid'], '00000000-0000-0000-0005-000000000001')
        self.assertEqual(r['card']['Magazine Size'], '30')          # the second Key: value block
        self.assertEqual(r['card']['Item Type'], 'Rifle')
        self.assertTrue(r['desc'].startswith('A rifle that exists'))
        self.assertNotIn('EM4', r['desc'])
        # the empty (null) entry of fireActions is skipped; a wrapper reads its inner action
        self.assertEqual([m['name'] for m in r['fire_modes']], ['Single Shot', 'Rapid', 'Charged', 'Single'])
        self.assertEqual(r['fire_modes'][0], {'name': 'Single Shot', 'kind': 'Single', 'rate': 300, 'pellets': 1,
                                              'ammo_cost': 1, 'heat_per_shot': 0.0, 'wear_per_shot': 0.1})
        self.assertEqual(r['fire_modes'][2], {'name': 'Charged', 'kind': 'Charged', 'inner': 'Burst', 'rate': 120,
                                              'pellets': 2, 'burst': 3})
        self.assertEqual(r['fire_modes'][3], {'name': 'Single', 'kind': 'Parallel', 'inner': 'Single',
                                              'inner_count': 2, 'rate': 60})
        self.assertEqual(r['magazine'], 'tstc_rifle_ballistic_01_mag')
        self.assertEqual(r['attachments'], {'magazine_attach': 'tstc_rifle_ballistic_01_mag',
                                            'optics_attach': 'tstc_optics_x4_s2'})
        self.assertEqual(r['links'], {'maker': ['maker:tstc'],
                                      'stock_parts': ['gear:tstc_optics_x4_s2', 'gear:tstc_rifle_ballistic_01_mag']})
        self.assertEqual(r['ports'][1], {'port': 'optics_attach', 'takes': ['IronSight'], 'size_min': 1, 'size_max': 2})
        self.assertEqual([p['port'] for p in r['ports']],             # the grab point takes nothing: not listed
                         ['magazine_attach', 'optics_attach', 'barrel_attach', 'underbarrel_attach'])
        self.assertEqual(r['ammo'], {'record': 'AmmoParams.tstc_rifle_ammo', 'speed_mps': 800.0, 'lifetime_s': 1.5,
                                     'range_m': 1200.0, 'damage': {'Physical': 20.0}, 'drop_start_m': {'Physical': 50.0},
                                     'drop_per_m': {'Physical': 0.2}, 'drop_min': {'Physical': 10.0}})
        self.assertEqual(r['src'], {'record': 'EntityClassDefinition.tstc_rifle_ballistic_01',
                                    'file': 'libs/foundry/records/entities/scitem/weapons/fps_weapons/tstc_rifle_ballistic_01.xml'})

    def test_magazine_and_ammo_joined_count(self):
        m = self.recs['tstc_rifle_ballistic_01_mag']
        self.assertEqual((m['class'], m['capacity'], m['ammo']['damage']), ('Magazine', 30, {'Physical': 20.0}))
        self.assertEqual(build()['_meta']['ammo_joined'], 2)        # the ship ammunition is not joined

    def test_attachment_mods_only_what_changes(self):
        o = self.recs['tstc_optics_x4_s2']
        self.assertEqual(o['mods'], {'aimModifier.zoomScale': 4.0, 'recoilModifier.decayMultiplier': 0.9,
                                     'recoilModifier.headRotationMultiplier.y': 0.95})
        self.assertEqual((o['zeroing_max_m'], o['zeroing_step_m'], o['class']), (500.0, 100.0, 'Optic'))
        b = self.recs['tstc_barrel_comp_s2']
        self.assertEqual(b['mods'], {'pellets': -1, 'soundRadiusMultiplier': 1.2})
        self.assertNotIn('zeroing_max_m', b)

    def test_weapon_with_its_own_container(self):
        p = self.recs['tstc_pistol_energy_01']
        self.assertEqual(p['ammo'], {'record': 'AmmoParams.tstc_pistol_ammo', 'speed_mps': 400.0,
                                     'damage': {'Energy': 12.0}})
        self.assertEqual(p['class'], 'Pistol')                     # from the card when no display type
        doc = fixture_doc()                                         # a display type that is a description
        rec_data(doc, 'tstc_pistol_energy_01')['Components'].append(
            {'_type': 'SCItemPurchasableParams', 'displayType': '@k5_pistol_desc'})
        self.assertEqual(build(doc)['records']['tstc_pistol_energy_01']['class'], 'Pistol')
        self.assertNotIn('magazine', p)


class NeverZero(unittest.TestCase):
    """R-K5: a figure the record lacks is absent, never 0 or empty."""

    def test_missing_figures_absent(self):
        recs = build()['records']
        p = recs['tstc_pistol_energy_01']
        self.assertNotIn('size', p)
        self.assertEqual(p['fire_modes'], [{'name': 'Single', 'kind': 'Single', 'rate': 450, 'ammo_cost': 1}])
        self.assertNotIn('lifetime_s', p['ammo'])
        self.assertNotIn('range_m', p['ammo'])
        self.assertNotIn('Physical', p['ammo']['damage'])          # 0 or missing damage kinds are not written
        self.assertNotIn('Energy', recs['tstc_rifle_ballistic_01']['ammo']['damage'])
        k = recs['tstc_knife_01']
        for f in ('fire_modes', 'ammo', 'card', 'desc', 'mods', 'ports', 'volume_uscu'):
            self.assertNotIn(f, k)

    def test_each_stat_removed_in_turn(self):
        names = [('heatPerShot', 'heat_per_shot'), ('wearPerShot', 'wear_per_shot'), ('fireRate', 'rate')]
        for key, out in names:
            doc = fixture_doc()
            w = comp(rec_data(doc, 'tstc_rifle_ballistic_01'), 'SCItemWeaponComponentParams')
            del w['fireActions'][0][key]
            mode = build(doc)['records']['tstc_rifle_ballistic_01']['fire_modes'][0]
            self.assertNotIn(out, mode, key)
        doc = fixture_doc()
        next(r for r in doc['records'] if r['name'] == 'AmmoParams.tstc_rifle_ammo')['data'].pop('speed')
        ammo = build(doc)['records']['tstc_rifle_ballistic_01']['ammo']
        self.assertNotIn('speed_mps', ammo)
        self.assertNotIn('range_m', ammo)
        doc = fixture_doc()
        comp(rec_data(doc, 'tstc_rifle_ballistic_01_mag'), 'SAmmoContainerComponentParams').pop('maxAmmoCount')
        self.assertNotIn('capacity', build(doc)['records']['tstc_rifle_ballistic_01_mag'])

    def test_empty_description_and_no_maker(self):
        doc = fixture_doc()
        ad = comp(rec_data(doc, 'tstc_barrel_comp_s2'), 'SAttachableComponentParams')['AttachDef']
        ad['Manufacturer'] = None
        r = build(doc)['records']['tstc_barrel_comp_s2']
        self.assertNotIn('maker', r)
        self.assertNotIn('links', r)


class Links(unittest.TestCase):
    def test_left_out_magazine_still_gives_ammo_but_no_link(self):
        doc = fixture_doc()
        comp(rec_data(doc, 'tstc_rifle_ballistic_01_mag'), 'SAttachableComponentParams')['AttachDef']['Localization']['Name'] = '@nothing'
        recs = build(doc)['records']
        r = recs['tstc_rifle_ballistic_01']
        self.assertNotIn('tstc_rifle_ballistic_01_mag', recs)
        self.assertNotIn('magazine', r)
        self.assertNotIn('magazine_attach', r['attachments'])
        self.assertEqual(r['links']['stock_parts'], ['gear:tstc_optics_x4_s2'])
        self.assertEqual(r['ammo']['damage'], {'Physical': 20.0})

    def test_every_gear_link_is_a_kept_record(self):
        recs = build()['records']
        n = 0
        for r in recs.values():
            self.assertNotIn('gear', r.get('links') or {})              # T886: the relation is stock_parts
            for link in (r.get('links') or {}).get('stock_parts', []):
                self.assertIn(link.split(':', 1)[1], recs)
                n += 1
        self.assertGreater(n, 0)


class Makers(unittest.TestCase):
    """The one maker rule (ruling T876 section 7; T886): ship_specs.Makers, which imports places_extra.maker_reason.
    The fixture's items name SCItemManufacturer.TSTC ("Testco"), a maker places_extra keeps."""

    def maker_of(self, ref, *extra):
        """The barrel names `ref` as its maker; `extra` SCItemManufacturer records (name, folder, label key) are
        added. Returns (the barrel's record, _meta.makers)."""
        doc = fixture_doc()
        for name, folder, key in extra:
            doc['records'].append({'name': name if '-' in name else 'SCItemManufacturer.' + name,
                                   'struct': 'SCItemManufacturer', 'guid': '00000000-0000-0000-0005-0000000009%02d' % len(extra),
                                   'file': 'libs/foundry/records/scitemmanufacturer/%s%s.xml' % (folder, name.lower()),
                                   'data': {'_type': 'SCItemManufacturer', 'Code': '',
                                            'Localization': {'_type': 'SCItemLocalization', 'Name': key}}})
        comp(rec_data(doc, 'tstc_barrel_comp_s2'), 'SAttachableComponentParams')['AttachDef']['Manufacturer'] = ref
        out = build(doc)
        return out['records']['tstc_barrel_comp_s2'], out['_meta']['makers']

    def fields(self, r):
        return {f: r[f] for f in ('maker', 'maker_name') if f in r}, (r.get('links') or {}).get('maker')

    def test_a_kept_maker_is_written_and_linked(self):
        r, counts = self.maker_of('SCItemManufacturer.TSTC')
        self.assertEqual(self.fields(r), ({'maker': 'tstc'}, ['maker:tstc']))
        self.assertEqual(counts.get('kept_maker'), sum(counts.values()) - counts.get('none_named', 0))

    def test_a_left_out_maker_named_as_one_kept_maker_links_that_maker(self):
        # the shape of 4.10.3's VOLT and LBCO [seen, T882]: a maker record places_extra does not keep
        r, counts = self.maker_of('SCItemManufacturer.TSTC_Logo', ('TSTC_Logo', 'paintcolorlogos/', '@manufacturer_NameTSTC'))
        self.assertEqual(self.fields(r), ({'maker': 'tstc'}, ['maker:tstc']))
        self.assertEqual(counts.get('same_name_maker'), 1)

    def test_a_left_out_maker_with_a_name_no_kept_maker_has_is_words_only(self):
        r, counts = self.maker_of('SCItemManufacturer.TSTC_Other', ('TSTC_Other', 'paintcolorlogos/', '@k5_rifle'))
        self.assertEqual(self.fields(r), ({'maker_name': 'Testco R1 Rifle'}, None))
        self.assertEqual(counts.get('name_only'), 1)

    def test_a_reference_to_no_record_or_by_a_guid_is_none(self):
        for ref, case in (('SCItemManufacturer.TSTC_Gone', 'no_record'),
                          ('ab12cd34-0000-4000-8000-000000000001', 'guid')):
            r, counts = self.maker_of(ref)
            self.assertEqual(self.fields(r), ({}, None), ref)
            self.assertEqual(counts.get(case), 1, ref)

    def test_a_left_out_maker_with_no_name_is_none(self):
        r, counts = self.maker_of('SCItemManufacturer.TSTC_Kiosk', ('TSTC_Kiosk', 'shop/', '@LOC_PLACEHOLDER'))
        self.assertEqual(self.fields(r), ({}, None))
        self.assertEqual(counts.get('no_name'), 1)

    def test_the_rule_it_imports_moves_its_generator(self):
        files = {Path(f).name for f in fw.GENERATOR_EXTRA}
        self.assertEqual(files, {'ship_specs.py', 'places_extra.py'})


class Shapes(unittest.TestCase):
    def test_fire_actions_not_a_list(self):
        doc = fixture_doc()
        comp(rec_data(doc, 'tstc_rifle_ballistic_01'), 'SCItemWeaponComponentParams')['fireActions'] = 'Single'
        with self.assertRaises(common.ShapeError) as e:
            build(doc)
        self.assertEqual((e.exception.record, e.exception.field),
                         ('EntityClassDefinition.tstc_rifle_ballistic_01', 'SCItemWeaponComponentParams.fireActions'))

    def test_fire_action_entry_not_an_action(self):
        doc = fixture_doc()
        comp(rec_data(doc, 'tstc_rifle_ballistic_01'), 'SCItemWeaponComponentParams')['fireActions'][1] = 'Rapid'
        with self.assertRaises(common.ShapeError) as e:
            build(doc)
        self.assertEqual(e.exception.field, 'fireActions[1]')
        doc = fixture_doc()                     # the audio struct shares the prefix, not the Params suffix
        comp(rec_data(doc, 'tstc_rifle_ballistic_01'), 'SCItemWeaponComponentParams')['fireActions'][1] = {
            '_type': 'SWeaponActionFireRapidNLPCAudioTriggers', 'name': 'Audio'}
        with self.assertRaises(common.ShapeError):
            build(doc)

    def test_projectile_params_not_a_structure(self):
        doc = fixture_doc()
        next(r for r in doc['records'] if r['name'] == 'AmmoParams.tstc_rifle_ammo')['data']['projectileParams'] = 5
        with self.assertRaises(common.ShapeError) as e:
            build(doc)
        self.assertEqual(e.exception.field, 'projectileParams')

    def test_every_field_described(self):
        out = build()
        self.assertEqual(common.record_problems(fw.TABLE, out), [])
        bare = copy.deepcopy(out)
        bare['_meta']['fields'].pop('ammo.damage.*')
        self.assertTrue(any('ammo.damage.Physical' in p for p in common.record_problems(fw.TABLE, bare)))


class NonNeutral(unittest.TestCase):
    def test_rule(self):
        self.assertEqual(fw.nonneutral({'aMultiplier': 1.0, 'bMultiplier': 0.5, 'cScale': 1, 'pellets': 0, 'shots': 2,
                                        'v': {'_type': 'Vec3', 'x': 1.0, 'y': 2.0}, 'flag': True, 'name': 'x'}),
                         {'bMultiplier': 0.5, 'shots': 2, 'v.x': 1.0, 'v.y': 2.0})
        self.assertEqual(fw.nonneutral({'headRotationMultiplier': {'x': 1.0, 'y': 0.9}}), {'headRotationMultiplier.y': 0.9})


class ThroughGuide(unittest.TestCase):
    """R-K3 through guide.py on a fixture folder of the stage's own file."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_k5_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fix = stage_fixture('fps_weapons', self.tmp / 'fx')

    def kb(self, *extra):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = guide.main(['kb', 'build', '--fixture', str(self.fix), '--data', str(self.tmp / 'data'),
                               '--only', fw.TABLE]
                              + list(extra), names=NO_GAME)
        return code, out.getvalue()

    def test_written_same_bytes_check(self):
        code, text = self.kb()
        self.assertEqual(code, 0, text)
        path = self.tmp / 'data' / 'game' / 'live' / 'fps_weapons.json'
        first = path.read_bytes()
        self.assertEqual(self.kb()[0], 0)
        self.assertEqual(path.read_bytes(), first)
        self.assertEqual(self.kb('--check')[0], 0)
        doc = json.loads(first.decode('utf-8'))
        self.assertEqual(doc['_meta']['table'], 'fps_weapons')
        self.assertIn('tstc_rifle_ballistic_01', doc['records'])
        self.assertEqual(common.census_problems(doc['_meta']['census']), [])


if __name__ == '__main__':
    unittest.main()
