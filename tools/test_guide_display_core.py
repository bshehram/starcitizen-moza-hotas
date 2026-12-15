"""Tests of scguide/display_core.py: the pages of blueprints, ores, ships, contracts and locations (plan T854 stage
C3 part A, second half; R-C8, R-A12).

Run: python -B -m unittest discover -s tools -p "test_guide_display_core.py"
The census tests run on the invented compile fixture (tools/scguide_fixture/compile/) through compile's own loader;
the block tests on invented records in this file. No real name of the game's is used.
"""
import copy
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from scguide import compile as C, display as D, display_core as K, ids  # noqa: E402

CFIX = TOOLS / 'scguide_fixture' / 'compile'
MINE = ('blueprints', 'ores', 'ships', 'contracts', 'locations')


def ctx(names):
    return D.Ctx(dict(names))


def node(table, kind, raw, data, name=None):
    return ids.Node(kind, raw, name or raw, table, data)


class Declared(unittest.TestCase):
    def test_out_of_pending_and_declared(self):
        for t in MINE:
            self.assertNotIn(t, D.PENDING)
        for key in (('blueprints', 'bp'), ('blueprints', 'pool'), ('ores', 'ore'), ('ships', 'ship'),
                    ('contracts', 'contract'), ('contracts', 'set'), ('locations', 'place')):
            self.assertIn(key, D.DECL)
            D.parse(*key)                      # parses

    def test_census_passes_on_the_fixture_and_fails_on_a_new_key(self):
        tables, files, _m = C.load_tables(CFIX / 'game' / 'live', CFIX / 'reference')
        nodes = C.make_nodes(tables, files)
        mine = [f for f in D.census(tables, nodes) if f.split(' ')[0] in MINE]
        self.assertEqual(mine, [])
        for t in MINE:
            n = next(x for x in nodes.values() if x.table == t)
            n.data = dict(n.data, zz_patch_figure=1)
            faults = D.census(tables, nodes)
            self.assertTrue(any(f.startswith(t + ' ') and 'zz_patch_figure' in f for f in faults), (t, faults))

    def test_every_hide_has_a_reason_of_five_words(self):
        for (t, k) in D.DECL:
            if t in MINE:
                for p, why in D.parse(t, k)[3].items():
                    self.assertGreaterEqual(len(why.split()), 5, (t, k, p))


class Blueprint(unittest.TestCase):
    BP = {'category': 'FPSWeapons', 'class': 'player', 'source': 'contract', 'obtain': 'pool',
          'item': {'name': 'Sample Rifle', 'entity': 'exmp_rifle', 'manufacturer': {'code': 'EXMP', 'name': 'Example Works'},
                   'header': {'Max. Range': '30 m'}},
          'tiers': [{'craft_s': 90, 'choose': 2, 'composition': 'Include', 'research': None, 'results': None,
                     'optional': [], 'slots': [
                         {'slot': 'BARREL', 'name': 'Barrel', 'choose': 1,
                          'options': [{'kind': 'resource', 'resource': 'Examplite', 'ore': 'Examplite', 'amount': 0.04,
                                       'unit': 'SCU', 'min_quality': 250}],
                          'effects': [{'label': 'Integrity', 'ranges': [{'kind': 'linear', 'q0': 0, 'q1': 1000,
                                                                          'm0': 0.8, 'm1': 1.2}]},
                                      {'label': 'Recoil', 'ranges': None}]},
                         {'slot': 'GRIP', 'name': 'Grip', 'choose': 1,
                          'options': [{'kind': 'item', 'name': 'Sample Gem', 'amount': 2, 'unit': 'count', 'min_quality': 0}],
                          'effects': [{'label': 'Spread', 'ranges': [{'kind': 'additive', 'q0': 0, 'q1': 500,
                                                                       'a0': -2, 'a1': 1}]}]},
                         {'slot': 'STOCK', 'name': 'Stock', 'choose': 1, 'options': [], 'effects': []}]}],
          'pools': [{'pool': 'BP_REWARD_exmp_rifle', 'weight': 1.0, 'pool_weight': 4, 'pool_size': 4}]}
    NAMES = {'ore:examplite': 'Examplite', 'gear:sample_gem': 'Sample Gem', 'pool:bp_reward_exmp_rifle': 'Rifle pool'}

    def page(self):
        return D.page('blueprints', node('blueprints', 'bp', 'exmp_rifle', copy.deepcopy(self.BP), 'Sample Rifle'),
                      ctx(self.NAMES))

    def test_slots_table_links_amounts_and_effects(self):
        recipe = next(b for b in self.page() if b.get('cap') == 'Recipe')
        self.assertEqual(recipe['head'], ['Slot', 'Takes', 'Amount', 'Lowest quality', 'Quality effects'])
        r0, r1 = recipe['rows'][0], recipe['rows'][1]
        self.assertEqual(r0[1], [['l', 'ore:examplite', 'Examplite']])
        self.assertEqual(r0[2:4], ['0.04 SCU', '250'])
        self.assertEqual(r0[4], 'Integrity x0.8 to x1.2 over quality 0 to 1,000; Recoil: no effect')
        self.assertEqual(r1[1], [['l', 'gear:sample_gem', 'Sample Gem']])
        self.assertEqual(r1[2], '2 pieces')
        self.assertEqual(r1[4], 'Spread -2 to +1 over quality 0 to 500')
        self.assertEqual(len(recipe['rows']), 3)            # the slot with no option keeps its row

    def test_craft_time_fills_and_no_research_group(self):
        st = next(b for b in self.page() if b.get('cap') == 'Crafting')
        self.assertEqual([g['label'] for g in st['groups']], ['Recipe'])     # R-A12: no research, no group
        self.assertEqual(st['groups'][0]['items'], [['Craft time', '90', 's'], ['Fills', 'any 2 of 3 slots', None]])

    def test_how_to_get_it_links_the_pool(self):
        how = next(b for b in self.page() if b.get('cap') == 'How to get it')
        self.assertEqual(how['rows'], [[[['l', 'pool:bp_reward_exmp_rifle', 'Rifle pool']], '1', '4', '4']])

    def test_card_is_a_map_table(self):
        card = next(b for b in self.page() if b.get('cap') == "The item's card")
        self.assertEqual(card['rows'], [['Max. Range', '30 m']])


class Pool(unittest.TestCase):
    def test_band_cell_and_award_columns(self):
        data = {'pool_size': 1, 'pool_weight': 1, 'blueprints': [{'blueprint': 'BP_CRAFT_exmp_rifle', 'weight': 1.0}],
                'awards': [{'kind': 'contract', 'contract': 'Exmp_Job_Easy', 'title': 'Fetch ~mission(Item)',
                            'giver': 'Sample Giver', 'scope': 'ReputationScope_Example', 'systems': ['Alpha'],
                            'on': ['Completed'], 'chance': 1.0, 'illegal': False, 'once': True,
                            'not_for_release': False, 'standing': {'min': {'value': 0, 'name': 'Neutral'},
                                                                   'max': {'value': 800, 'name': 'Trusted'}}},
                           {'kind': 'event_tier', 'min_points': 1000, 'tier': 2}]}
        names = {'bp:exmp_rifle': 'Sample Rifle', 'contract:exmp_job_easy': 'Fetch ~mission(Item)',
                 'giver:sample_giver': 'Sample Giver', 'ladder:reputationscope_example': 'Standing'}
        page = D.page('blueprints', node('blueprints', 'pool', 'BP_REWARD_exmp', data), ctx(names))
        bps = next(b for b in page if b.get('cap') == 'Blueprints in the pool')
        self.assertEqual(bps['rows'], [[[['l', 'bp:exmp_rifle', 'Sample Rifle']], '1']])
        aw = next(b for b in page if b.get('cap') == 'Awards')
        row = aw['rows'][0]
        self.assertEqual(row[0], 'Fetch [Item]')
        self.assertEqual(row[1], [['l', 'contract:exmp_job_easy', 'Fetch [Item]']])
        self.assertEqual(row[2], [['l', 'giver:sample_giver', 'Sample Giver']])
        self.assertEqual(row[4], [['band', 'ladder:reputationscope_example', 0, 800]])
        self.assertEqual(row[-1], 'Yes')
        self.assertEqual(aw['rows'][1][-2], '1,000 event points (tier 2)')

    def test_band_without_a_ladder_record_is_words(self):
        a = {'scope': 'NoSuchScope', 'standing': {'min': {'value': 5, 'name': 'Low'}, 'max': {'value': 9, 'name': 'High'}}}
        self.assertEqual(K.band_cell(ctx({}), a), 'Low to High')
        self.assertIsNone(K.band_cell(ctx({}), {}))


class Pieces(unittest.TestCase):
    def test_range_words(self):
        self.assertEqual(K.rng([175000, 850000], 'aUEC'), '175,000 to 850,000 aUEC')
        self.assertEqual(K.rng([3, 3]), '3')
        self.assertIsNone(K.rng(None))
        self.assertEqual(K.rng(['Alpha', 'Beta']), 'Alpha, Beta')

    def test_set_brief_groups_only_when_held(self):
        n = node('contracts', 'set', 'g/shape/-/-', {'kind': 'combat', 'pay': [100, 200], 'contracts': 3})
        b = K.set_brief('contracts', n, ctx({}))
        self.assertEqual([g['label'] for g in b['groups']], ['The set', 'Pay'])      # R-A12
        pay = dict((l, (v, u)) for l, v, u in b['groups'][1]['items'])
        self.assertEqual(pay['Pay'], ('100 to 200', 'aUEC'))
        self.assertEqual(pay['Buy-in'], (None, None))                                  # null inside a group

    def test_fit_words(self):
        self.assertEqual(K.fit_words([{'size': 3, 'n': 4}, {'size': 1, 'n': 2}]), '4 x S3, 2 x S1')
        self.assertEqual(K.fit_words([]), 'none')
        self.assertIsNone(K.fit_words(None))

    def test_ore_rocks_and_scan_readings(self):
        data = {'rocks': {'Rock_B': {'mode': 'ship', 'setting': 'asteroid', 'tier': 'Rare', 'signature': 4000,
                                     'composition': [{'ore': 'Examplite', 'min': 20, 'max': 40, 'chance': 1,
                                                      'quality_scale': 1}],
                                     'clusters': [{'alone': {'scan': 4000, 'lookalikes': []},
                                                   'sizes': [{'rocks': 2, 'scan': 8000, 'chance': 0.5,
                                                              'lookalikes': [{'ore': 'Other', 'scan': 8040, 'diff': 40}]}]}]}}}
        out = K.ore_rocks('ores', node('ores', 'ore', 'Examplite', data), ctx({}))
        rocks, scans = out
        self.assertEqual(rocks['rows'], [['Rock_B', 'ship', 'asteroid', 'Rare', '4,000', 'Examplite 20 to 40']])
        self.assertEqual(scans['rows'], [['Rock_B', '1', '4,000', None, None], ['Rock_B', '2', '8,000', '0.5', 'Other 8,040 (+40)']])

    def test_amenities_line_and_absence(self):
        n = node('locations', 'place', 'p', {'places_extra': {'amenities': ['Buy Food', 'Landing Pad (S)']}})
        self.assertEqual(K.amenities('locations', n, ctx({}))['paras'], ['Buy Food, Landing Pad (S)'])
        self.assertIsNone(K.amenities('locations', node('locations', 'place', 'q', {'places_extra': {'amenities': []}}),
                                      ctx({})))


if __name__ == '__main__':
    unittest.main()
