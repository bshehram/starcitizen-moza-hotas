"""Tests of SC Guide's `consumables` table (plan T854, stage K7): tools/scguide/kb/consumables.py.

    python -m unittest discover -s tools -p "test_guide_kb_consumables.py"

Built on stage K7's own fixture file (tools/scguide_fixture/game/tools_consumables.json) through the base of
test_guide_kb_tools.py. `InstalledBuild` reads guide/data/game/live/consumables.json when the installed build
wrote it (skips otherwise).
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_guide_kb_tools import K7Base, REAL           # noqa: E402

SUB_C = 'ConsumableSubtype.00000000-0000-0000-0007-0000000000c2'


class Base(K7Base):
    TABLE = 'consumables'


class Census(Base):
    def test_census(self):
        self.assertEqual(self.table()['_meta']['census'], {
            'ConsumableSubtype': {'db': 3, 'kept': 3, 'left_out': {}},
            'ConsumableType': {'db': 1, 'kept': 1, 'left_out': {}},
            'Container.Medical': {'db': 1, 'kept': 1, 'left_out': {}},
            'Drink.Can': {'db': 1, 'kept': 1, 'left_out': {}},
            'FPS_Consumable.Hacking': {'db': 1, 'kept': 1, 'left_out': {}},
            'FPS_Consumable.MedPack': {'db': 1, 'kept': 1, 'left_out': {}},
            'Food.Bar': {'db': 1, 'kept': 1, 'left_out': {}},
            'Food.Junk': {'db': 1, 'kept': 0, 'left_out': {'template': 1}},
            'MedicalItemTierConfig': {'db': 1, 'kept': 1, 'left_out': {}},
            'Misc.Consumable': {'db': 1, 'kept': 1, 'left_out': {}}})

    def test_decorative_bottles_are_not_drinks(self):
        doc = self.table()
        self.assertNotIn('Bottle.Default', doc['_meta']['census'])
        self.assertIn('Bottle.Default', doc['_meta']['not_read'])


class Items(Base):
    def test_effects_per_content_with_totals(self):
        """The med pen's coagulant: health 2.0 per micro-SCU x 30 micro-SCU x ratio 1 = 60; a buff has no total."""
        r = self.table()['records']['fx_pen_01']
        self.assertEqual((r['content_uscu'], r['contents'], r['one_shot'], r['container']),
                         (30, [{'subtype': 'fx_coagulant', 'ratio': 1.0}], True, 'injection'))
        self.assertEqual(r['effects'], [
            {'kind': 'health', 'health': 2.0, 'from': 'fx_coagulant', 'total': 60.0},
            {'kind': 'buff', 'buff': 'Painkiller', 'duration': 600.0, 'value': 50.0, 'from': 'fx_coagulant'}])

    def test_a_null_content_slot_is_skipped(self):
        r = self.table()['records']['fx_bar_01']
        self.assertEqual(r['contents'], [{'subtype': 'fx_water', 'ratio': 0.5}])
        self.assertEqual(r['effects'][0], {'kind': 'status', 'stat': 'Thirst', 'points': 0.1, 'cooldown': 0.1,
                                           'from': 'fx_water', 'total': 0.5})
        self.assertEqual((r['one_shot'], r['reclosable'], r['card']), (False, True, {'Effects': 'Hydrating'}))

    def test_missing_figures_are_absent(self):
        """R-K5: no contents, no effects, an empty container tag: the keys are absent, not empty."""
        r = self.table()['records']['fx_can_01']
        self.assertEqual(sorted(r), ['content_uscu', 'guid', 'id', 'kind', 'name', 'src', 'type'])

    def test_chip_and_canister(self):
        recs = self.table()['records']
        self.assertEqual((recs['fx_hack_01']['charges'], recs['fx_hack_01']['chip']),
                         (3, {'Duration': 1.5, 'ErrorChance': 0.0}))
        self.assertEqual(recs['fx_gel_01']['resource'],
                         {'capacity_uscu': 500, 'contents': [{'resource': 'fxgel', 'weight': 1.0}]})


class SideMaps(Base):
    def test_subtypes_and_types(self):
        doc = self.table()
        self.assertEqual(sorted(doc['subtypes']), ['fx_air', 'fx_coagulant', 'fx_water'])
        c = doc['subtypes']['fx_coagulant']
        self.assertEqual((c['name'], c['type_name'], c['src']['record']), ('Sample Coagulant', 'Fx_Coagulant', SUB_C))
        self.assertNotIn('name', doc['subtypes']['fx_water'])                   # @LOC_EMPTY: no name
        self.assertEqual(doc['subtypes']['fx_air']['effects'], [
            {'kind': 'gas', 'gas': 'fxoxygen', 'mass': 0.0002},
            {'kind': 'resource', 'resource': 'Oxygen', 'amount': 0.5}])
        self.assertEqual(doc['consumable_types']['drink']['subtypes'], ['fx_water'])     # the null one skipped

    def test_medical(self):
        doc = self.table()
        self.assertEqual(doc['med_beds'], {'hospital': {
            'respawn_range': 1000, 'heals': ['Stun', 'Hunger'],
            'drugs': {'fx_coagulant': {'max_dose': 60.0, 'bdl_multiplier': 1.0}}}})
        self.assertEqual(doc['drug_efficacy']['fps_consumable_medpack']['drugs'], {'fx_coagulant': {'max_dose': 30.0}})
        self.assertEqual(doc['drug_efficacy']['weaponpersonal_gadget']['drug_sets'],
                         [{'fx_coagulant': {'max_dose': 40.0}}, {'fx_coagulant': {'max_dose': 50.0}}])
        cfg = doc['medical_config']['fxtierconfig']
        self.assertEqual((cfg['drug_types'], cfg['medgel']),
                         (['fx_coagulant'], {'resource': 'fxgel', 'surgery_t1_uscu': 20, 'cloning_uscu': 100}))


class Faults(Base):
    """Plan 4.13 and R-K9: a shape the table does not know fails it, naming the record and the field."""

    def test_an_unknown_effect_type(self):
        self.rec(SUB_C.split('.', 1)[1])['data']['effectsPerMicroSCU'][0]['_type'] = 'ConsumableEffectTeleport'
        code, text, doc = self.build()
        self.assertEqual(code, 2, text)
        self.assertIn('record %s, field effectsPerMicroSCU' % SUB_C, text)
        self.assertIsNone(doc)

    def test_an_unknown_subtype_reference(self):
        self.comp('fx_pen_01', 'SCItemConsumableParams')['defaultContents'][0]['consumableSubtype'] = 'ConsumableSubtype.nope'
        code, text, doc = self.build()
        self.assertEqual(code, 2, text)
        self.assertIn('fx_pen_01, field SCItemConsumableParams.defaultContents', text)

    def test_a_subtype_without_its_name(self):
        del self.rec(SUB_C.split('.', 1)[1])['data']['typeName']
        code, text, _ = self.build()
        self.assertEqual(code, 2, text)
        self.assertIn('field typeName', text)


@unittest.skipUnless((REAL / 'consumables.json').exists(), 'no consumables table from the installed build')
class InstalledBuild(unittest.TestCase):
    def test_the_real_table(self):
        doc = json.loads((REAL / 'consumables.json').read_text(encoding='utf-8'))
        c = doc['_meta']['census']
        self.assertEqual((c['ConsumableSubtype']['db'], c['ConsumableType']['db'], c['MedicalItemTierConfig']['db']),
                         (83, 6, 1))
        self.assertEqual(sum(v['db'] for k, v in c.items() if k.startswith('FPS_Consumable.')), 40)
        self.assertEqual(sorted(doc['med_beds']), ['ambulance', 'clinic', 'hospital'])
        pen = next(r for r in doc['records'].values() if r['name'] == 'MedPen (Hemozal)')
        self.assertTrue(pen['effects'])


if __name__ == '__main__':
    unittest.main()
