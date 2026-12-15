"""Tests of SC Guide's `ship_specs` table (plan T854, stage K4): tools/scguide/kb/ship_specs.py on the invented
records of tools/scguide_fixture/game/ship_specs.json and reference/ships.json.
Run from the project root:  python -m unittest discover -s tools -p "test_guide_kb_ship_specs.py"
Every fixture run holds the stage's own file alone, through tools/guide_test_support.py (its docstring has the rule).
Nothing here reads Data.p4k. `InstalledBuild` reads the real table, guide/data/game/live/ship_specs.json, when
`python tools/guide.py kb build --only ship_specs` has written it, and is skipped otherwise.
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
import gameplan_catalog as gc                  # noqa: E402
from scguide.kb import common, ship_specs      # noqa: E402
from guide_test_support import stage_fixture   # noqa: E402  (the stage's own records alone)

REAL = common.DATA / 'game' / 'live' / 'ship_specs.json'


def table(fix=None):
    """The finished, checked doc on a fixture folder (as kb build makes it, in memory); by default the stage's own."""
    with tempfile.TemporaryDirectory() as td:
        fix = Path(fix) if fix else stage_fixture('ship_specs', Path(td) / 'fx')
        p = Path(td) / 'f.json'
        p.write_text(json.dumps(guide.merged_fixture(fix)), encoding='utf-8')
        ctx = common.Context(gc.FixtureSource(p), 'live', fix / 'reference')
        doc = common.finish(ship_specs.build(ctx), 'ship_specs', 'live', {}, 'sha256:test', today='2026-01-01')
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
            'ship_item:powr_exmp_s01_sample', 'ship_item:wpn_exmp_s1_sample']})
        self.assertEqual(list(lo), [n['port'] for n in self.r['exmp_sample']['loadout']])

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

    def test_every_ships_json_key_kept_or_left_out(self):
        ships = json.loads((common.ROOT / 'dashboard' / 'reference' / 'ships.json').read_text(encoding='utf-8'))['ships']
        s = self.doc['_meta']['ships_json']
        self.assertEqual(s['keys'], len(ships))
        self.assertEqual(s['kept'] + sum(s['left_out'].values()), len(ships))

    def test_database_counts(self):
        c = self.doc['_meta']['census']
        db = lambda prefix: sum(v['db'] for k, v in c.items() if k.startswith(prefix))   # noqa: E731
        self.assertEqual((db('NOITEM_Vehicle.Vehicle_Spaceship'), db('NOITEM_Vehicle.Vehicle_GroundVehicle'),
                          db('NOITEM_Vehicle.Vehicle_PowerSuit')), (1071, 42, 9))
        self.assertEqual(db('FlightController.'), 277)
        self.assertEqual(db('ShieldController.'), 146)
        self.assertEqual(db('FuelTank.Fuel') + db('QuantumFuelTank.') + db('ExternalFuelTank.'), 374)
        self.assertEqual(db('FuelIntake.Fuel'), 158)
        self.assertEqual(db('Paints.UNDEFINED'), 1167)
        self.assertEqual(common.census_problems(c), [])


if __name__ == '__main__':
    unittest.main()
