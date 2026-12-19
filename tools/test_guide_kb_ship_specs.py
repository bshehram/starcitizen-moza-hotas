"""Tests of SC Guide's `ship_specs` table (plan T854, stage K4): tools/scguide/kb/ship_specs.py on the invented
records of tools/scguide_fixture/game/ship_specs.json and reference/ships.json.
Run from the project root:  python -m unittest discover -s tools -p "test_guide_kb_ship_specs.py"
Every fixture run holds the stage's own file alone, through tools/guide_test_support.py (its docstring has the rule).
Nothing here reads Data.p4k. `InstalledBuild` reads the real table, guide/data/game/live/ship_specs.json, when
`python tools/guide.py kb build --only ship_specs` has written it, and is skipped otherwise; its K4b test (no link
to a record in no table) also reads ship_components, ship_weapons and places_extra beside it, and skips without
them (`kb build --only ship_components,ship_weapons,ship_specs,places_extra`; in a worktree add --p4k).
"""
import contextlib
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
import guide_catalog as gc                  # noqa: E402
from scguide.kb import common, ship_items, ship_specs   # noqa: E402
from guide_test_support import stage_fixture   # noqa: E402  (the stage's own records alone)

REAL = common.DATA / 'game' / 'live' / 'ship_specs.json'


def table(fix=None, channel='live'):
    """The finished, checked doc on a fixture folder (as kb build makes it, in memory); by default the stage's own."""
    with tempfile.TemporaryDirectory() as td:
        fix = Path(fix) if fix else stage_fixture('ship_specs', Path(td) / 'fx')
        p = Path(td) / 'f.json'
        p.write_text(json.dumps(guide.merged_fixture(fix)), encoding='utf-8')
        ctx = common.Context(gc.FixtureSource(p), channel, fix / 'reference')
        doc = common.finish(ship_specs.build(ctx), 'ship_specs', channel, {}, 'sha256:test', today='2026-01-01')
    common.check_doc('ship_specs', doc)
    return doc


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = table()
        cls.r = cls.doc['records']

    def test_census_every_type_and_reason(self):
        c = self.doc['_meta']['census']
        self.assertEqual(c['NOITEM_Vehicle.Vehicle_Spaceship'], {'db': 5, 'kept': 3, 'left_out': {'no_name': 1, 'template': 1}})
        self.assertEqual(c['FlightController.UNDEFINED'], {'db': 4, 'kept': 2, 'left_out': {'internal_part': 1, 'template': 1}})
        self.assertEqual(c['MainThruster.FixedThruster'], {'db': 2, 'kept': 1, 'left_out': {'no_name': 1}})
        self.assertEqual(c['ManneuverThruster.FixedThruster']['left_out'], {'internal_part': 1})
        self.assertEqual(c['FuelTank.UNDEFINED']['left_out'], {'placeholder': 1})
        self.assertEqual(c['Paints.UNDEFINED'], {'db': 5, 'kept': 3, 'left_out': {'no_name': 1, 'template': 1}})
        self.assertEqual(common.census_problems(c), [])

    def test_ships_json_keys_all_accounted(self):
        self.assertEqual(self.doc['_meta']['ships_json'], {'keys': 4, 'kept': 3, 'left_out': {'template': 1}})

    def test_flight_fuel_thrusters_shield_signature(self):
        s = self.r['exmp_sample']
        self.assertEqual(s['flight'], {'controller': 'FC_EXMP_Sample', 'scm_speed': 150, 'boost_forward': 210,
                                       'boost_backward': 160, 'max_speed': 900,
                                       'angular_velocity': {'x': 40, 'y': 120, 'z': 40.5},
                                       'boost_capacitor': 20, 'boost_regen': 0.75})
        self.assertEqual(s['fuel'], {'hydrogen_scu': 4.3, 'quantum_scu': 1, 'intake_rate': 15})
        self.assertEqual(s['thrusters'], {'Main': {'n': 2, 'thrust': 2000000}, 'Retro': {'n': 1, 'thrust': 250000.5}})
        self.assertEqual(s['shield'], {'face_type': 'Bubble', 'max_reallocation': 1, 'reconfiguration_cooldown': 2.5})
        self.assertEqual(s['signature'], {'ir': 1.1, 'em': 1.2, 'cs': 1})
        self.assertEqual((s['health'], s['vehicle'], s['class'], s['kind']), (1234, 'ship', 'EXMP_Sample', 'ship'))
        self.assertEqual(s['paints'], ['Sample Blue Livery'])

    def test_absent_is_absent_never_zero(self):
        rover = self.r['exmp_rover']
        for k in ('flight', 'fuel', 'thrusters', 'shield', 'signature', 'health', 'loadout', 'paints', 'variant'):
            self.assertNotIn(k, rover)
        self.assertEqual(self.r['exmp_sample_pu_ai']['flight']['scm_speed'], 150)
        self.assertNotIn('fuel', self.r['exmp_sample_pu_ai'])

    def test_loadout_tree_and_links(self):
        lo = {n['port']: n for n in self.r['exmp_sample']['loadout']}
        self.assertEqual(lo['hardpoint_empty'], {'port': 'hardpoint_empty'})
        self.assertEqual(lo['hardpoint_missing'], {'port': 'hardpoint_missing', 'item': 'EXMP_Nothing_Here'})
        self.assertEqual(lo['hardpoint_powerplant']['link'], 'ship_item:powr_exmp_s01_sample')
        self.assertNotIn('link', lo['hardpoint_weapon'])                     # a mount with no name: no link
        self.assertNotIn('link', lo['hardpoint_fuel_tank'])                  # a ship-bound part: not an item
        self.assertEqual(lo['hardpoint_weapon']['under'], [{'port': 'hardpoint_class_2', 'item': 'WPN_EXMP_S1_Sample',
                                                            'type': 'WeaponGun.Gun', 'link': 'ship_item:wpn_exmp_s1_sample'}])
        self.assertEqual(self.r['exmp_sample']['links'], {'maker': ['maker:exmp'], 'items': [
            'ship_item:powr_exmp_s01_sample', 'ship_item:utur_exmp_s1_sample', 'ship_item:wpn_exmp_s1_sample']})
        self.assertEqual(list(lo), [n['port'] for n in self.r['exmp_sample']['loadout']])

    def test_every_type_k3_keeps_is_linked(self):
        """T886 (T884's finding): ITEM_TYPES is K3's own list of types, so a fitted UtilityTurret or
        GroundVehicleMissileLauncher links like any K3 item (85 loadout nodes had no link on 4.10.201.48085)."""
        self.assertEqual(set(ship_specs.ITEM_TYPES), set(ship_items.TABLE_OF))
        lo = {n['port']: n for n in self.r['exmp_sample']['loadout']}
        self.assertEqual(lo['hardpoint_utility_turret'], {'port': 'hardpoint_utility_turret', 'item': 'UTUR_EXMP_S1_Sample',
                                                          'type': 'UtilityTurret.UNDEFINED',
                                                          'link': 'ship_item:utur_exmp_s1_sample'})

    def test_a_left_out_item_keeps_its_words_and_gets_no_link(self):
        """K4b (ruling T876 section 7 point 1): K3's own rule, ship_items.left_out_reason, decides the link."""
        lo = {n['port']: n for n in self.r['exmp_sample']['loadout']}
        self.assertEqual(lo['hardpoint_dummy'], {'port': 'hardpoint_dummy', 'item': 'WPN_EXMP_S7_Dummy',
                                                 'type': 'WeaponGun.Gun', 'left_out': 'placeholder'})
        self.assertEqual(lo['hardpoint_weapon']['left_out'], 'no_name')     # a mount with no name
        self.assertNotIn('ship_item:wpn_exmp_s7_dummy', self.r['exmp_sample']['links']['items'])
        self.assertNotIn('left_out', lo['hardpoint_fuel_tank'])             # a ship-bound part: no K3 type

    def test_a_paints_logo_is_no_maker(self):
        """K4b (section 7 point 2): a real maker is linked; a logo named as one kept maker gives that maker; a logo
        named as nothing kept gives maker_name alone."""
        pick = lambda k: {f: self.r[k][f] for f in ('maker', 'maker_name', 'links') if f in self.r[k]}  # noqa: E731
        self.assertEqual(pick('paint_sample_blue'), {'maker': 'EXMP', 'links': {'maker': ['maker:exmp']}})
        self.assertEqual(pick('paint_sample_red'), {'maker': 'EXMP', 'links': {'maker': ['maker:exmp']}})
        self.assertEqual(pick('paint_plain'), {'maker_name': 'Plain Livery'})
        self.assertEqual(self.doc['_meta']['makers'], {'kept_maker': 7, 'same_name_maker': 1, 'name_only': 1})

    def test_variants_and_vehicle_words(self):
        self.assertEqual(self.r['exmp_sample_pu_ai']['variant'], 'ai')
        self.assertEqual(self.r['salvageabledebris_exmp']['variant'], 'salvage debris')
        self.assertNotIn('variant', self.r['exmp_sample'])
        self.assertEqual(self.r['exmp_walker']['vehicle'], 'power suit')
        self.assertEqual(self.r['exmp_walker']['name'], 'Example Walker')         # displayParams.name
        self.assertEqual(self.r['exmp_rover']['vehicle'], 'ground vehicle')
        self.assertNotIn('exmp_sample_template', self.r)
        self.assertNotIn('exmp_nameless', self.r)

    def test_flight_blades_and_paints_are_records(self):
        b = self.r['fc_exmp_sample_blade_spd']
        self.assertEqual((b['kind'], b['item'], b['flight']['scm_speed']), ('ship_item', 'flight blade', 155))
        self.assertNotIn('fc_exmp_spare', self.r)
        self.assertNotIn('fc_exmp_sample', self.r)                           # carried: its figures are the ship's
        self.assertEqual(self.r['paint_sample_red']['fits'], ['paint_sample'])
        self.assertEqual(self.r['paint_plain']['fits_note'], ship_specs.NO_FIT)
        self.assertNotIn('fits', self.r['paint_plain'])
        self.assertNotIn('paint_unnamed', self.r)

    def test_every_field_described(self):
        self.assertEqual(common.record_problems('ship_specs', self.doc), [])

    def test_the_rules_it_imports_move_its_generator(self):
        """K4b: ship_items' and places_extra's keep rules decide this table's links, so their files are in its
        generator hash."""
        from scguide.kb import places_extra, ship_items
        self.assertEqual({Path(p).resolve() for p in ship_specs.GENERATOR_EXTRA},
                         {Path(ship_items.__file__).resolve(), Path(places_extra.__file__).resolve()})


class Refusals(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.fix = stage_fixture('ship_specs', self.tmp / 'fix')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def edit(self, rel, fn):
        p = self.fix / rel
        d = json.loads(p.read_text(encoding='utf-8'))
        fn(d)
        p.write_text(json.dumps(d), encoding='utf-8')

    def test_a_ships_key_with_no_vehicle_record_fails(self):
        self.edit('reference/ships.json', lambda d: d['ships'].update({'EXMP_Ghost': {'name': 'Ghost'}}))
        with self.assertRaisesRegex(common.TableError, 'EXMP_Ghost'):
            table(self.fix)

    SOURCE = '0.0.9.9'      # the build the edited fixture states it is (the stage's own file states none)

    def ghost_of_build(self, build):
        """ships.json with a key no vehicle record has, its _meta stating `build`; the records state SOURCE."""
        def fn(d):
            d['ships'].update({'EXMP_Ghost': {'name': 'Ghost'}})
            d['_meta'] = dict(d.get('_meta') or {}, build=build)
        self.edit('reference/ships.json', fn)
        self.edit('game/ship_specs.json', lambda d: d.update({'build': {'version': self.SOURCE, 'change': '9',
                                                                       'branch': 'fixture'}}))

    def source_version(self):
        return self.SOURCE

    def test_a_ships_json_stating_no_build_is_no_stale_input(self):
        """ships.json with no `_meta.build` cannot be compared: the keys alone, no stale word."""
        self.edit('reference/ships.json', lambda d: d['ships'].update({'EXMP_Ghost': {'name': 'Ghost'}}))
        self.edit('game/ship_specs.json', lambda d: d.update({'build': {'version': self.SOURCE}}))
        with self.assertRaises(common.TableError) as e:
            table(self.fix)
        self.assertNotIn('stale', str(e.exception))

    def test_a_ships_json_of_another_build_fails_as_a_stale_input(self):
        """T909: ships.json from another build than the one read (5.0 PTU against LIVE's 4.10.3 table) still fails,
        and says first that the input is stale and what to do: build the dashboard tables from the build read."""
        self.ghost_of_build('0.0.0.1-older')
        with self.assertRaises(common.TableError) as e:
            table(self.fix)
        text = str(e.exception)
        self.assertTrue(text.startswith('ships.json is from build 0.0.0.1-older and the game read is build %s: a stale '
                                        'input' % self.source_version()), text)
        self.assertIn('Build the dashboard tables from build %s first' % self.source_version(), text)
        self.assertIn('build_reference.py', text)
        self.assertIn('EXMP_Ghost', text)

    def test_on_the_ptu_channel_the_stale_input_waits_for_live(self):
        """On the ptu channel the reused tables are LIVE's: the text says the table waits for LIVE, and does not tell
        anyone to rebuild LIVE's tables from the PTU."""
        self.ghost_of_build('0.0.0.1-older')
        with self.assertRaises(common.TableError) as e:
            table(self.fix, channel='ptu')
        text = str(e.exception)
        self.assertIn('a stale input', text)
        self.assertIn('waits for the build to reach LIVE', text)
        self.assertNotIn('build_reference.py', text)
        self.assertIn('EXMP_Ghost', text)

    def test_the_same_build_is_no_stale_input(self):
        """With the build stamps agreeing, a key with no record is a gap of its own: the keys alone, no stale word."""
        self.ghost_of_build(self.source_version())
        with self.assertRaises(common.TableError) as e:
            table(self.fix)
        self.assertTrue(str(e.exception).startswith('1 class key(s) of ships.json have no vehicle record: EXMP_Ghost'),
                        str(e.exception))
        self.assertNotIn('stale', str(e.exception))

    def test_a_ships_json_of_another_build_with_every_key_found_is_written(self):
        """Another build's ships.json whose keys all have a record fails nothing: only the failure is worded."""
        self.edit('reference/ships.json', lambda d: d.setdefault('_meta', {}).update({'build': '0.0.0.1-older'}))
        self.assertTrue(table(self.fix)['records'])

    def test_two_classes_one_id_fails(self):
        def twin(d):
            r = json.loads(json.dumps(next(x for x in d['records'] if x['name'].endswith('.EXMP_Rover'))))
            r['name'], r['guid'] = 'EntityClassDefinition.exmp_rover', '00000000-0000-0000-0000-0000000055ff'
            d['records'].append(r)
        self.edit('game/ship_specs.json', twin)
        with self.assertRaisesRegex(common.ShapeError, 'exmp_rover'):
            table(self.fix)

    def ports(self, value):
        def put_entries(d):
            v = next(x for x in d['records'] if x['name'].endswith('.EXMP_Rover'))
            v['data']['Components'].append({'_type': 'SEntityComponentDefaultLoadoutParams', 'loadout': {
                'entries': [{'itemPortName': value, 'entityClassName': 'Paint_Plain'}]}})
        self.edit('game/ship_specs.json', put_entries)

    def test_a_port_name_that_is_no_text_names_the_record(self):
        self.ports(5)
        with self.assertRaisesRegex(common.ShapeError, 'EXMP_Rover.*itemPortName'):
            table(self.fix)

    def test_an_empty_port_name_is_left_out_not_written_empty(self):
        self.ports('')
        lo = table(self.fix)['records']['exmp_rover']['loadout']
        self.assertEqual(lo, [{'item': 'Paint_Plain', 'type': 'Paints.UNDEFINED'}])

    # ---- K4b: a maker only by places_extra's rule (ruling T876 section 7 point 2)
    def maker_of(self, paint, ref, *extra):
        """Paint `paint` names `ref` as its maker; `extra` SCItemManufacturer records (name, file, label key) are
        added. Returns (the paint's record, _meta.makers)."""
        def change(d):
            for name, folder, key in extra:
                d['records'].append({'name': 'SCItemManufacturer.' + name if '-' not in name else name,
                                     'struct': 'SCItemManufacturer', 'guid': '00000000-0000-0000-0000-0000000056%02d' % len(d['records']),
                                     'file': 'libs/foundry/records/scitemmanufacturer/%s%s.xml' % (folder, name.lower()),
                                     'data': {'_type': 'SCItemManufacturer', 'Code': '',
                                              'Localization': {'_type': 'SCItemLocalization', 'Name': key}}})
            rec = next(x for x in d['records'] if x['name'] == 'EntityClassDefinition.' + paint)
            next(c for c in rec['data']['Components'] if c['_type'] == 'SAttachableComponentParams')['AttachDef']['Manufacturer'] = ref
        self.edit('game/ship_specs.json', change)
        doc = table(self.fix)
        return doc['records'][paint.lower()], doc['_meta']['makers']

    def test_a_guid_writes_no_maker_even_when_a_kept_record_bears_it(self):
        guid = 'ab12cd34-0000-4000-8000-000000000001'
        rec, counts = self.maker_of('Paint_Sample_Blue', guid, (guid, '', '@exmp_maker'))
        self.assertFalse({'maker', 'maker_name', 'links'} & set(rec), rec)
        self.assertEqual(counts.get('guid'), 1)

    def test_a_maker_places_extra_leaves_out_is_none(self):
        rec, counts = self.maker_of('Paint_Sample_Blue', 'SCItemManufacturer.EXMP_Kiosk', ('EXMP_Kiosk', 'shop/', '@LOC_PLACEHOLDER'))
        self.assertFalse({'maker', 'maker_name', 'links'} & set(rec), rec)
        self.assertEqual(counts.get('no_name'), 1)

    def test_a_reference_to_no_maker_record_is_none(self):
        rec, counts = self.maker_of('Paint_Sample_Blue', 'SCItemManufacturer.EXMP_Gone')
        self.assertFalse({'maker', 'maker_name', 'links'} & set(rec), rec)
        self.assertEqual(counts.get('no_record'), 1)

    def test_a_logo_name_two_kept_makers_share_is_words_only(self):
        rec, counts = self.maker_of('Paint_Sample_Red', 'SCItemManufacturer.Paint_Sample_Red_Logo', ('EXMP_Twin', '', '@exmp_maker'))
        self.assertEqual({f: rec[f] for f in ('maker', 'maker_name', 'links') if f in rec}, {'maker_name': 'Example Makers'})
        self.assertNotIn('same_name_maker', counts)

    def test_kb_build_writes_it_and_check_is_clean(self):
        data = self.tmp / 'data'
        argv = ['kb', 'build', '--fixture', str(self.fix), '--data', str(data), '--only', 'ship_specs']
        for extra, want in (([], 0), (['--check'], 0)):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(guide.main(argv + extra, names=['explorer.exe']), want, out.getvalue())
        self.assertTrue((data / 'game' / 'live' / 'ship_specs.json').exists())


@unittest.skipUnless(REAL.exists(), 'the installed build\'s table has not been written (kb build --only ship_specs)')
class InstalledBuild(unittest.TestCase):
    """The done-when of K4 on the table the installed build gave (plan 7; counts of plan 4.3 and T853)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(REAL.read_text(encoding='utf-8'))

    def test_golem_flight_figures(self):
        f = self.doc['records']['drak_golem']['flight']
        self.assertEqual((f['scm_speed'], f['boost_forward'], f['boost_backward'], f['max_speed']), (203, 280, 210, 1010))

    def test_every_fitted_item_of_a_type_k3_keeps_links_or_says_why(self):
        """T886: a loadout node of a type K3 keeps has a link or a left_out reason (on 4.10.201.48085, 85 nodes of
        GroundVehicleMissileLauncher and UtilityTurret had neither while ITEM_TYPES lacked the two types)."""
        def nodes(tree):
            for n in tree or []:
                yield n
                yield from nodes(n.get('under'))
        bare = [(k, n['item']) for k, r in self.doc['records'].items() for n in nodes(r.get('loadout'))
                if (n.get('type') or '').split('.')[0] in ship_items.TABLE_OF and not {'link', 'left_out'} & set(n)]
        self.assertEqual((len(bare), bare[:10]), (0, []))

    def test_every_ships_json_key_kept_or_left_out(self):
        ships = json.loads((common.ROOT / 'dashboard' / 'reference' / 'ships.json').read_text(encoding='utf-8'))['ships']
        s = self.doc['_meta']['ships_json']
        self.assertEqual(s['keys'], len(ships))
        self.assertEqual(s['kept'] + sum(s['left_out'].values()), len(ships))

    def test_no_link_to_a_record_in_no_table(self):
        """K4b's done-when (ruling T876 section 7 point 3): every links.items and links.maker target of the table,
        and every loadout link, is a record of ship_components, ship_weapons, ship_specs or places_extra."""
        tables = {}
        for t in ('ship_components', 'ship_weapons', 'places_extra'):
            p = REAL.parent / ('%s.json' % t)
            if not p.exists():
                self.skipTest('the installed build\'s %s has not been written' % t)
            tables[t] = json.loads(p.read_text(encoding='utf-8'))['records']
        items = {'ship_item:%s' % k for t in ('ship_components', 'ship_weapons') for k in tables[t]}
        items |= {'ship_item:%s' % k for k, r in self.doc['records'].items() if r['kind'] == 'ship_item'}
        makers = {'maker:%s' % k for k in tables['places_extra']}
        bad, both = [], []

        def nodes(tree):
            for n in tree or []:
                yield n
                yield from nodes(n.get('under'))
        for k, r in self.doc['records'].items():
            links = r.get('links') or {}
            bad += [(k, x) for x in links.get('items', []) if x not in items]
            bad += [(k, x) for x in links.get('maker', []) if x not in makers]
            for n in nodes(r.get('loadout')):
                if 'link' in n and n['link'] not in items:
                    bad.append((k, n['link']))
                if 'link' in n and 'left_out' in n:
                    both.append((k, n['item']))
            if 'maker_name' in r and 'maker' in r:
                both.append((k, r['maker_name']))
        self.assertEqual(bad[:10], [])
        self.assertEqual(both[:10], [])

    def test_database_counts(self):
        c = self.doc['_meta']['census']
        db = lambda prefix: sum(v['db'] for k, v in c.items() if k.startswith(prefix))   # noqa: E731
        self.assertEqual((db('NOITEM_Vehicle.Vehicle_Spaceship'), db('NOITEM_Vehicle.Vehicle_GroundVehicle'),
                          db('NOITEM_Vehicle.Vehicle_PowerSuit')), (1080, 45, 9))     # build 5.0.205.33738
        self.assertEqual(db('FlightController.'), 275)
        self.assertEqual(db('ShieldController.'), 148)
        self.assertEqual(db('FuelTank.Fuel') + db('QuantumFuelTank.') + db('ExternalFuelTank.'), 378)
        self.assertEqual(db('FuelIntake.Fuel'), 159)
        self.assertEqual(db('Paints.UNDEFINED'), 1180)
        self.assertEqual(common.census_problems(c), [])


if __name__ == '__main__':
    unittest.main()
