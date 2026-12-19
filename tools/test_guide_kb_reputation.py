"""Tests of SC Guide's `reputation` table (plan T854, stage K8): tools/scguide/kb/reputation.py.

    python -m unittest discover -s tools -p "test_guide_kb_reputation.py"

Every test but the last class builds on a fixture folder holding only this stage's invented records
(tools/scguide_fixture/game/reputation.json) with `kb build --only reputation`, so another stage's file
cannot move a count here (tools/guide_test_support.py, whose docstring has the rule). `InstalledBuild` reads the table the real build wrote
(guide/data/game/live/reputation.json, after `python tools/guide.py kb build --only reputation` with the game
closed) and dashboard/reference/briefs.json; it skips when that table is not there.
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
import guide                                         # noqa: E402
from scguide.kb import common, reputation            # noqa: E402
from guide_test_support import stage_doc             # noqa: E402  (the stage's own records alone)

NO_GAME = ['System', 'explorer.exe', 'python.exe']
S, ST = 'SReputationScopeParams', 'SReputationStandingParams'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_rep_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fix = stage_doc('reputation')

    def rec(self, name):
        return next(r for r in self.fix['records'] if r['name'] == name)

    def build(self, fix=None):
        """(exit code, printed text, the table or None) of `kb build --only reputation` on the fixture."""
        folder = self.tmp / 'fx'
        shutil.rmtree(folder, True)
        (folder / 'game').mkdir(parents=True)
        (folder / 'reference').mkdir()
        (folder / 'game' / 'reputation.json').write_text(json.dumps(fix or self.fix), encoding='utf-8')
        data = self.tmp / 'data'
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = guide.main(['kb', 'build', '--fixture', str(folder), '--data', str(data), '--only', 'reputation'],
                              names=NO_GAME)
        p = data / 'game' / 'live' / 'reputation.json'
        return code, out.getvalue(), (json.loads(p.read_text(encoding='utf-8')) if p.exists() else None)

    def table(self):
        code, text, doc = self.build()
        self.assertEqual(code, 0, text)
        return doc


class Census(Base):
    """R-K2: every record of the seven types read, and every rank slot, kept or left out by a named reason."""

    def test_census(self):
        c = self.table()['_meta']['census']
        self.assertEqual(c, {
            'Faction': {'db': 5, 'kept': 2, 'left_out': {'no_name': 1, 'placeholder': 1, 'template': 1}},
            'FactionReputation': {'db': 3, 'kept': 2, 'left_out': {'placeholder': 1}},
            'SPerkReputationListParams': {'db': 2, 'kept': 1, 'left_out': {'template': 1}},
            'SReputationContextUI': {'db': 2, 'kept': 2, 'left_out': {}},
            'SReputationRewardAmount': {'db': 2, 'kept': 2, 'left_out': {}},
            S: {'db': 4, 'kept': 2, 'left_out': {'no_name': 1, 'placeholder': 1}},
            reputation.SLOTS: {'db': 9, 'kept': 6, 'left_out': {'no_name': 2, 'placeholder': 1}},
            ST: {'db': 11, 'kept': 8, 'left_out': {'no_name': 1, 'placeholder': 2}}})
        self.assertEqual(sorted(c), sorted(reputation.DECL['reputation']['reads'] + [reputation.SLOTS]))

    def test_census_counts_every_record_of_a_type(self):
        """A rank record added to the fixture moves the database's count and is accounted for."""
        fix = copy.deepcopy(self.fix)
        extra = copy.deepcopy(self.rec(ST + '.RepStanding_Orphan_Drifter'))
        extra.update(name=ST + '.RepStanding_Orphan_Second', guid='00000000-0000-0000-0000-0000000089a1')
        fix['records'].append(extra)
        doc = self.build(fix)[2]
        self.assertEqual(doc['_meta']['census'][ST], {'db': 12, 'kept': 9, 'left_out': {'no_name': 1, 'placeholder': 2}})
        self.assertIn('repstanding_orphan_second', doc['loose_ranks'])


class Ladders(Base):
    def test_ranks_rise_and_keep_every_step(self):
        lad = self.table()['records']['reputationscope_testing']
        self.assertEqual([(r['key'], r.get('name'), r['min']) for r in lad['ranks']],
                         [('repstanding_shared_noteligible', 'Not Eligible', -1000),
                          ('repstanding_testing_rank1', 'Novice Tester', 0),
                          ('repstanding_testing_rank2', 'Expert Tester', 2500)])
        self.assertEqual((lad['name'], lad['scope'], lad['ceiling'], lad['initial'], lad['kind']),
                         ('Testing Work', 'Testing', 5000, 0, 'ladder'))
        self.assertEqual(lad['desc'], 'Work for testers only.')        # markup and \n cleaned
        top = lad['ranks'][2]
        self.assertEqual((top['perk'], top['gated']), ('+5% pay', True))
        self.assertEqual(top['rewards'], ['gear:rep_test_helmet_01', 'ship_item:rep_test_cooler_01'])
        self.assertNotIn('perk', lad['ranks'][1])                     # a placeholder perk text is absent

    def test_rank_with_no_name_stays_a_step(self):
        lad = self.table()['records']['reputationscope_sampling_exampleguild']
        unnamed = [r for r in lad['ranks'] if r['key'] == 'repstanding_sampling_unnamed']
        self.assertEqual(len(unnamed), 1)
        self.assertNotIn('name', unnamed[0])
        self.assertEqual([r['min'] for r in lad['ranks']], [-1000, 10, 400])

    def test_shared_rank_on_both_ladders(self):
        recs = self.table()['records']
        for lid in ('reputationscope_testing', 'reputationscope_sampling_exampleguild'):
            self.assertIn('repstanding_shared_noteligible', [r['key'] for r in recs[lid]['ranks']])

    def test_placeholder_and_unnamed_ladders_left_out(self):
        doc = self.table()
        self.assertNotIn('reputationscope_band_0', doc['records'])
        self.assertNotIn('reputationscope_quiet', doc['records'])

    def test_guild_words(self):
        doc = self.table()
        self.assertEqual(doc['records']['reputationscope_sampling_exampleguild']['guild'], 'Example Guild')
        self.assertNotIn('guild', doc['records']['reputationscope_testing'])
        self.assertEqual(doc['_meta']['guilds']['from_ladders'], ['Example Guild'])
        self.assertEqual(doc['_meta']['guilds']['with_an_organisation'], [])
        self.assertEqual(reputation.guild_words('Courier_TransportGuild'), 'Transport Guild')
        self.assertEqual(reputation.guild_words('BountyHunter_BountyHuntersGuild'), 'Bounty Hunters Guild')
        self.assertIsNone(reputation.guild_words('Guild'))
        self.assertIsNone(reputation.guild_words('Security'))


class LooseRanks(Base):
    def test_named_rank_on_no_kept_ladder_is_loose(self):
        loose = self.table()['loose_ranks']
        self.assertEqual(sorted(loose), ['repstanding_orphan_drifter', 'repstanding_quiet_rank0'])
        self.assertEqual((loose['repstanding_orphan_drifter']['name'], loose['repstanding_orphan_drifter']['min']),
                         ('Drifter', 750))
        self.assertNotIn('on_ladders', loose['repstanding_orphan_drifter'])         # on no ladder of the game
        self.assertEqual(loose['repstanding_quiet_rank0']['on_ladders'], [S + '.ReputationScope_Quiet'])
        self.assertTrue(loose['repstanding_orphan_drifter']['guid'])

    def test_threshold_rank_is_not_loose(self):
        doc = self.table()
        self.assertNotIn('repstanding_hostile', doc['loose_ranks'])
        self.assertEqual(doc['records']['factionreputation_exampleco']['hostile_at'],
                         {'ladder': 'ladder:reputationscope_testing', 'rank': 'repstanding_hostile', 'name': 'Hostile',
                          'min': -1})

    def test_loose_rank_without_guid_fails(self):
        fix = copy.deepcopy(self.fix)
        next(r for r in fix['records'] if r['name'] == ST + '.RepStanding_Orphan_Drifter')['guid'] = ''
        code, text, doc = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('loose_ranks.repstanding_orphan_drifter has no guid', text)
        self.assertIsNone(doc)


class Orgs(Base):
    def test_org(self):
        org = self.table()['records']['factionreputation_exampleco']
        self.assertEqual((org['kind'], org['name'], org['npc'], org['hidden'], org['lawful']),
                         ('org', 'Example Company', False, False, True))
        self.assertEqual(org['lore'], {'description': 'An invented company.', 'headquarters': 'Nowhere, Test System'})
        self.assertEqual(org['context'], 'repcontext_example')
        self.assertEqual(org['links']['ladder'], ['ladder:reputationscope_testing',
                                                  'ladder:reputationscope_sampling_exampleguild'])
        self.assertEqual(org['ladders_left_out'], 1)
        self.assertEqual(org['links']['ally'], ['org:factionreputation_samplers'])      # the placeholder ally is not linked
        self.assertEqual(org['allied_at']['rank'], 'repstanding_testing_rank1')

    def test_lore_the_game_has_not_written_is_left_out_and_named(self):
        """5.0's guilds carry "TBD" and "WIP Area" as their texts, and one a year as its leadership (T1077)."""
        def prop(name, value):
            return {'_type': 'SBBProperty', 'name': name, 'dynamicProperty': {'_type': 'SBBDynamicPropertyString', 'value': value}}
        self.rec('FactionReputation.FactionReputation_Samplers')['data']['propertiesBB'] = [
            prop('entityDescription', 'TBD'), prop('entityArea', 'WIP Area'), prop('entityLeadership', '2542'),
            prop('entityFounded', '2542'), prop('entityFocus', 'WIP ships of every maker, and more')]
        doc = self.table()
        self.assertEqual(doc['records']['factionreputation_samplers']['lore'],
                         {'founded': '2542', 'focus': 'WIP ships of every maker, and more'})
        self.assertEqual(doc['_meta']['lore_unwritten'],
                         {'factionreputation_samplers': ['area', 'description', 'leadership']})

    def test_a_guild_is_known_by_the_ladder_its_page_shows(self):
        """The shared ladder of scope `Guild`, or one whose guild words are the organization's own name (T1077)."""
        self.assertEqual(self.table()['_meta']['guilds']['with_an_organisation'], [])
        self.rec('SReputationScopeParams.ReputationScope_Testing')['data']['scopeName'] = 'Guild'
        self.assertEqual(self.table()['_meta']['guilds']['with_an_organisation'], ['Example Company'])
        recs = {'l': {'scope': 'Hunt_HuntersGuild', 'guild': 'Hunters Guild'}}
        org = {'name': 'Hunters Guild', 'links': {'ladder': ['ladder:l']}}
        self.assertTrue(reputation.is_guild(org, recs))
        self.assertFalse(reputation.is_guild(dict(org, name='Other'), recs))

    def test_org_without_thresholds_or_context(self):
        org = self.table()['records']['factionreputation_samplers']
        for k in ('hostile_at', 'allied_at', 'context', 'lore', 'ladders_left_out'):
            self.assertNotIn(k, org)
        self.assertEqual((org['lawful'], org['npc']), (False, True))                 # 'False' as text is false
        self.assertEqual(org['links'], {'enemy': ['org:factionreputation_exampleco']})

    def test_placeholder_org_left_out(self):
        self.assertNotIn('factionreputation_blank', self.table()['records'])

    def test_contexts_kept_whole(self):
        ctxs = self.table()['contexts']
        self.assertEqual(ctxs['repcontext_unused'].get('left_out'), 1)
        self.assertNotIn('primary', ctxs['repcontext_unused'])                       # a left-out ladder is no link
        self.assertEqual(ctxs['repcontext_example']['primary'], 'ladder:reputationscope_testing')


class Factions(Base):
    def test_faction(self):
        recs = self.table()['records']
        f = recs['faction_exampleco']
        self.assertEqual((f['kind'], f['name'], f['faction_type'], f['arrests']), ('faction', 'Example Security', 'Lawful', True))
        self.assertEqual(f['links'], {'org': ['org:factionreputation_exampleco'], 'ally_faction': ['faction:faction_samplers']})
        self.assertNotIn('links', recs['faction_samplers'])          # its organisation GUID resolves to no record
        for gone in ('faction_guard_template', 'faction_ghost', 'faction_unset'):
            self.assertNotIn(gone, recs)


class Rules(Base):
    def test_no_empty_value_anywhere(self):
        """R-K5 over the records and the three side maps."""
        doc = self.table()
        for part in ('records', 'loose_ranks', 'contexts', 'reward_sizes'):
            for k, v in doc[part].items():
                for path, val in common.leaf_paths(v):
                    self.assertNotIn(val, (None, ''), '%s.%s.%s' % (part, k, path))

    def test_missing_figure_is_absent(self):
        fix = copy.deepcopy(self.fix)
        data = next(r for r in fix['records'] if r['name'] == ST + '.RepStanding_Testing_Rank1')['data']
        del data['driftReputation'], data['gated']
        doc = self.build(fix)[2]
        step = [r for r in doc['records']['reputationscope_testing']['ranks'] if r['key'] == 'repstanding_testing_rank1'][0]
        self.assertNotIn('drift', step)
        self.assertNotIn('gated', step)
        self.assertEqual(step['drift_hours'], 24.0)

    def test_every_field_described(self):
        """R-K6, and the side maps' parts named in _meta.other_fields."""
        doc = self.table()
        common.check_doc('reputation', doc)
        self.assertEqual(sorted(doc['_meta']['other_fields']), ['contexts', 'loose_ranks', 'reward_sizes'])
        self.assertIn('ranks[].rewards', doc['_meta']['fields'])

    def test_unknown_shape_names_record_and_field(self):
        fix = copy.deepcopy(self.fix)
        data = next(r for r in fix['records'] if r['name'] == S + '.ReputationScope_Testing')['data']
        data['standingMap']['standings'].append(ST + '.RepStanding_Nowhere')
        code, text, doc = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('record SReputationScopeParams.ReputationScope_Testing, field standingMap.standings', text)
        self.assertIsNone(doc)

    def test_rank_without_min_fails(self):
        fix = copy.deepcopy(self.fix)
        del next(r for r in fix['records'] if r['name'] == ST + '.RepStanding_Testing_Rank2')['data']['minReputation']
        code, text, _doc = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('field minReputation: missing', text)

    def test_perk_item_kinds(self):
        fix = copy.deepcopy(self.fix)
        item = next(r for r in fix['records'] if r['name'] == 'EntityClassDefinition.rep_test_cooler_01')
        item['data']['Components'][0]['AttachDef']['Type'] = 'NOITEM_Vehicle'
        rewards = self.build(fix)[2]['records']['reputationscope_testing']['ranks'][2]['rewards']
        self.assertEqual(rewards, ['gear:rep_test_helmet_01', 'ship:rep_test_cooler_01'])
        item['data']['Components'] = []
        code, text, _doc = self.build(fix)
        self.assertEqual(code, 2)
        self.assertIn('rep_test_cooler_01 has no attach type', text)


class Briefs(Base):
    """The done-when: the ladders of dashboard/reference/briefs.json have the same rank names in the same order."""

    def briefs(self):
        return {'ladders': {'testing': {'name': 'Testing Work', 'scope': 'Testing',
                                        'ranks': ['Not Eligible', 'Novice Tester', 'Expert Tester']}}}

    def test_agree(self):
        self.assertEqual(reputation.briefs_problems(self.table(), self.briefs()), [])

    def test_order_name_and_missing_ladder_caught(self):
        doc = self.table()
        b = self.briefs()
        b['ladders']['testing']['ranks'].reverse()
        self.assertEqual(len(reputation.briefs_problems(doc, b)), 1)
        b = self.briefs()
        b['ladders']['testing']['name'] = 'Other'
        self.assertEqual(len(reputation.briefs_problems(doc, b)), 1)
        b = self.briefs()
        b['ladders']['gone'] = {'name': 'Gone', 'scope': 'Gone', 'ranks': []}
        self.assertIn('scope Gone', reputation.briefs_problems(doc, b)[0])


class InstalledBuild(unittest.TestCase):
    """On the table the installed build wrote: plan 4.3's counts and the six ladders of briefs.json."""

    def setUp(self):
        p = common.DATA / 'game' / 'live' / 'reputation.json'
        if not p.exists():
            self.skipTest('no guide/data/game/live/reputation.json: run `python tools/guide.py kb build --only reputation`')
        self.doc = json.loads(p.read_text(encoding='utf-8'))
        if (self.doc['_meta'].get('build') or {}).get('version') != '4.10.201.48085':
            self.skipTest('the table is from another build than 4.10.201.48085')

    def test_plan_counts(self):
        c = self.doc['_meta']['census']
        self.assertEqual({k: v['db'] for k, v in c.items()},
                         {S: 46, ST: 380, 'FactionReputation': 39, 'Faction': 60, 'SReputationRewardAmount': 58,
                          'SPerkReputationListParams': 2, 'SReputationContextUI': 27, reputation.SLOTS: 377})
        self.assertEqual(common.census_problems(c), [])

    def test_briefs_ladders(self):
        briefs = json.loads((common.ROOT / 'dashboard' / 'reference' / 'briefs.json').read_text(encoding='utf-8'))
        self.assertEqual(len(briefs['ladders']), 6)
        self.assertEqual(reputation.briefs_problems(self.doc, briefs), [])


if __name__ == '__main__':
    unittest.main()
