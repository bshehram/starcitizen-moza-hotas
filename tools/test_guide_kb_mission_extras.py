"""Tests of SC Guide's `mission_extras` table (plan T854, stage K9): tools/scguide/kb/mission_extras.py.

    python -m unittest discover -s tools -p "test_guide_kb_mission_extras.py"

Every test but the last class builds on a folder holding only this stage's invented records
(tools/scguide_fixture/game/mission_extras.json) and the fixture's stand-in briefs.json, with
`kb build --only mission_extras` (both read through tools/guide_test_support.py, whose docstring has the rule).
`InstalledBuild` reads the table the real build wrote
(guide/data/game/live/mission_extras.json, after `python tools/guide.py kb build --only mission_extras` with
the game closed) and dashboard/reference/briefs.json; it skips when that table is not there.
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
import guide                                          # noqa: E402
from scguide.kb import common, mission_extras         # noqa: E402
from guide_test_support import stage_doc, REFERENCE   # noqa: E402  (the stage's own records alone)

NO_GAME = ['System', 'explorer.exe', 'python.exe']
TABLE = 'mission_extras'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_mx_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fix = stage_doc('mission_extras')
        self.briefs = json.loads((REFERENCE / 'briefs.json').read_text(encoding='utf-8'))

    def rec(self, short):
        return next(r for r in self.fix['records'] if r['name'].split('.', 1)[1] == short)

    def build(self, fix=None, briefs=True):
        """(exit code, printed text, the table or None) of `kb build --only mission_extras`."""
        folder = self.tmp / 'fx'
        shutil.rmtree(folder, True)
        (folder / 'game').mkdir(parents=True)
        (folder / 'reference').mkdir()
        (folder / 'game' / 'mission_extras.json').write_text(json.dumps(fix or self.fix), encoding='utf-8')
        if briefs:
            (folder / 'reference' / 'briefs.json').write_text(json.dumps(self.briefs), encoding='utf-8')
        data = self.tmp / 'data'
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = guide.main(['kb', 'build', '--fixture', str(folder), '--data', str(data), '--only', TABLE],
                              names=NO_GAME)
        p = data / 'game' / 'live' / (TABLE + '.json')
        return code, out.getvalue(), (json.loads(p.read_text(encoding='utf-8')) if p.exists() else None)

    def table(self, fix=None):
        code, text, doc = self.build(fix)
        self.assertEqual(code, 0, text)
        return doc


class Census(Base):
    """R-K2: every record of the six types kept or left out by a named reason."""

    def test_census(self):
        self.assertEqual(self.table()['_meta']['census'], {
            'MissionBrokerEntry': {'db': 5, 'kept': 2, 'left_out': {'no_name': 1, 'not_released': 1, 'other_table': 1}},
            'MissionGiver': {'db': 3, 'kept': 1, 'left_out': {'no_name': 1, 'placeholder': 1}},
            'MissionOrganization': {'db': 2, 'kept': 2, 'left_out': {}},
            'MissionScenario': {'db': 2, 'kept': 1, 'left_out': {'no_name': 1}},
            'MissionType': {'db': 2, 'kept': 1, 'left_out': {'placeholder': 1}},
            'ScenarioProgress': {'db': 1, 'kept': 1, 'left_out': {}}})

    def test_a_briefs_row_is_other_table_not_kept(self):
        doc = self.table()
        self.assertNotIn('fx_run_inbriefs', doc['records'])
        self.briefs['contracts'] = {}                  # no longer a briefs row: kept as an older-system mission
        self.assertIn('fx_run_inbriefs', self.table()['records'])

    def test_no_briefs_table_fails_by_name(self):
        code, text, doc = self.build(briefs=False)
        self.assertEqual(code, 2)
        self.assertIn('briefs', text)
        self.assertIsNone(doc)


class Records(Base):
    def test_giver(self):
        g = self.table()['records']['fxgiver_mira']
        self.assertEqual({k: v for k, v in g.items() if k not in ('src', 'guid')}, {
            'id': 'fxgiver_mira', 'kind': 'giver', 'name': 'Mira Sample', 'desc': 'Hands out test runs.',
            'headquarters': 'Test Dock', 'org': 'org:fxrep_testers', 'occupation': 'Dispatcher',
            'allies': 'Sample Collective'})
        self.assertEqual(g['guid'], self.rec('FxGiver_Mira')['guid'])

    def test_event_named_by_its_own_name_field(self):
        e = self.table()['records']['fxscenario_fair']
        self.assertEqual((e['kind'], e['name'], e['enabled'], e['auto_create']), ('event', 'Sample Fair Event', False, True))

    def test_broker_entry_has_what_a_comparison_needs(self):
        c = self.table()['records']['fx_run_full']
        self.assertEqual(c['kind'], 'contract')
        self.assertEqual(c['system'], 'broker')
        self.assertEqual(c['folder'], 'pu_missions/delivery')
        self.assertEqual(c['type'], 'fxdelivery')
        self.assertEqual(c['giver'], 'Mira Sample')
        self.assertEqual(c['giver_link'], 'giver:fxgiver_mira')
        self.assertEqual(c['reward'], {'amount': 12000, 'max': 18000, 'currency': 'UEC', 'bonuses': True})
        self.assertEqual(c['buy_in'], 500)
        self.assertEqual(c['rep'], [
            {'result': 'Completed', 'org': 'org:fxrep_testers', 'ladder': 'ladder:fxscope_testing', 'size': 'fxrepsize_small'},
            {'result': 'Failed', 'org': 'org:fxrep_testers', 'ladder': 'ladder:fxscope_testing', 'size': 'fxrepsize_loss'}])
        self.assertEqual(c['requires'], {
            'rep': [{'token': '('},
                    {'org': 'org:fxrep_testers', 'ladder': 'ladder:fxscope_testing', 'rank': 'fxstanding_novice', 'cmp': '>='},
                    {'token': 'and'},
                    {'org': 'org:fxrep_testers', 'ladder': 'ladder:fxscope_testing', 'rank': 'fxstanding_expert', 'cmp': '<='},
                    {'token': ')'}],
            'wanted': {'min': 0.0, 'max': 2.0}, 'missions': ['contract:fx_run_plain']})
        self.assertEqual((c['lawful'], c['once']), (True, True))
        self.assertNotIn('difficulty', c)     # -1 in the files: none set (T899, review T897 F4)
        self.assertEqual(c['module'], 'Libs/Subsumption/Missions/Fx/Fx_Run.xml')
        self.assertEqual(c['guid'], self.rec('Fx_Run_Full')['guid'])

    def test_difficulty_minus_one_is_absent_and_a_set_one_kept(self):
        """T899 (review T897 F4): -1 is the files' word for none set; it is left out, never written as -1."""
        fix = json.loads(json.dumps(self.fix))
        full = next(r for r in fix['records'] if r['name'].split('.', 1)[1] == 'Fx_Run_Full')
        self.assertEqual(full['data']['missionDifficulty'] if 'data' in full else full['missionDifficulty'], -1)
        recs = self.table(fix)['records']
        self.assertNotIn('difficulty', recs['fx_run_full'])
        self.assertFalse([k for k, v in recs.items() if v.get('difficulty') == -1])
        (full['data'] if 'data' in full else full)['missionDifficulty'] = 3
        self.assertEqual(self.table(fix)['records']['fx_run_full']['difficulty'], 3)

    def test_results_without_the_enum_are_numbered(self):
        fix = copy.deepcopy(self.fix)
        fix.pop('enums')
        self.assertEqual([x['result'] for x in self.table(fix)['records']['fx_run_full']['rep']], ['result 0', 'result 2'])

    def test_what_a_record_lacks_is_absent(self):
        """R-K5: no rep amounts, a placeholder giver text, an empty module and a max of 0 leave their keys out."""
        c = self.table()['records']['fx_run_plain']
        for k in ('rep', 'giver', 'giver_link', 'module'):
            self.assertNotIn(k, c)
        self.assertNotIn('max', c['reward'])
        self.assertEqual(c['requires'], {'wanted': {'min': 0.0, 'max': 2.0}})

    def test_other_maps(self):
        doc = self.table()
        self.assertEqual(doc['mission_types']['fxdelivery']['name'], 'Delivery Runs')
        p = doc['progress']['fxprogress_fair']
        self.assertEqual((p['factions'], p['tiers'], p['resources']), (['faction:fxfaction_testers'], 2, {'fxore': 40}))
        self.assertEqual(doc['organizations']['fxorg_testers']['org'], 'org:fxrep_testers')
        self.assertNotIn('org', doc['organizations']['fxorg_plain'])
        for part in ('mission_types', 'progress', 'organizations'):
            for v in doc[part].values():
                self.assertTrue(v['guid'] and v['src']['record'] and v['src']['file'])


class Shapes(Base):
    """Plan 4.13: a shape the extractor does not know fails the table, naming the record and the field."""

    def test_unknown_expression_part(self):
        fix = copy.deepcopy(self.fix)
        r = next(x for x in fix['records'] if x['name'].endswith('Fx_Run_Full'))
        r['data']['reputationRequirements']['expression'].append({'_type': 'SReputationMissionRequirementExpression_Xor'})
        code, text, doc = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('MissionBrokerEntry.Fx_Run_Full', text)
        self.assertIn('reputationRequirements', text)
        self.assertIsNone(doc)

    def test_unknown_comparison(self):
        fix = copy.deepcopy(self.fix)
        r = next(x for x in fix['records'] if x['name'].endswith('Fx_Run_Full'))
        r['data']['reputationRequirements']['expression'][1]['comparison'] = 'Roughly'
        code, text, _ = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('Roughly', text)

    def test_a_reward_that_is_no_number(self):
        fix = copy.deepcopy(self.fix)
        r = next(x for x in fix['records'] if x['name'].endswith('Fx_Run_Plain'))
        r['data']['missionReward']['reward'] = 'lots'
        code, text, _ = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('reward', text)

    def test_a_field_not_described_fails(self):
        """R-K6: every key of a record is in _meta.fields."""
        fields = dict(mission_extras.FIELDS)
        fields.pop('buy_in')
        with mock.patch.object(mission_extras, 'FIELDS', fields):
            code, text, _ = self.build()
        self.assertEqual(code, 2)
        self.assertIn('buy_in', text)

    def test_same_bytes_twice_and_check(self):
        """R-K3 for this table."""
        self.table()
        p = self.tmp / 'data' / 'game' / 'live' / (TABLE + '.json')
        first = p.read_bytes()
        self.table()
        self.assertEqual(p.read_bytes(), first)


class InstalledBuild(unittest.TestCase):
    """On the table the installed build wrote (skips without it)."""

    def setUp(self):
        p = common.DATA / 'game' / 'live' / (TABLE + '.json')
        if not p.exists():
            self.skipTest('no %s: run python tools/guide.py kb build --only %s with the game closed' % (p, TABLE))
        self.doc = json.loads(p.read_text(encoding='utf-8'))
        self.briefs = json.loads((common.ROOT / 'dashboard' / 'reference' / 'briefs.json').read_text(encoding='utf-8'))

    def test_census_counts_equal_the_plan(self):
        """Plan 4.3's K9 row [game, T853]."""
        c = self.doc['_meta']['census']
        self.assertEqual({k: v['db'] for k, v in c.items()}, {
            'MissionGiver': 23, 'MissionType': 42, 'MissionScenario': 15, 'ScenarioProgress': 7,
            'MissionOrganization': 69, 'MissionBrokerEntry': 2584})

    def test_every_briefs_legacy_row_is_other_table(self):
        legacy = {k for k, v in self.briefs['contracts'].items()}
        c = self.doc['_meta']['census']['MissionBrokerEntry']
        kept = {k for k, v in self.doc['records'].items() if v['kind'] == 'contract'}
        self.assertFalse(kept & {common.make_id(k) for k in legacy})
        self.assertEqual(c['left_out'].get('other_table', 0) + c['left_out'].get('not_released', 0)
                         + c['left_out'].get('no_name', 0) + c['kept'], c['db'])


if __name__ == '__main__':
    unittest.main()
