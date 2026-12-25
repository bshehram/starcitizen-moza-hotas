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


class ContractTitles(unittest.TestCase):
    """contracts.json's `filled`: the titles as the mobiGlas shows them (T1173)."""

    def made(self, **row):
        doc = {'contracts': {'Exmp_Job': dict({'title': '~mission(Contractor|ExmpTitle)', 'giver': 'Sample Firm'}, **row)}}
        return next(ids.contracts('contracts', doc, {}))

    def test_a_contract_is_named_and_found_by_the_titles_the_mobiglas_shows(self):
        n = self.made(filled=['Fetch the Sample', 'Sample ~mission(Location) Run'])
        self.assertEqual((n.name, n.words), ('Fetch the Sample', ['Sample Firm', 'Exmp_Job', 'Sample ~mission(Location) Run']))
        n = self.made()
        self.assertEqual((n.name, n.words), ('~mission(Contractor|ExmpTitle)', ['Sample Firm', 'Exmp_Job']))

    def test_more_than_one_title_is_listed_and_one_is_the_pages_name_already(self):
        block = K.contract_titles('contracts', self.made(filled=['Fetch the Sample', 'Sample ~mission(Location) Run']), ctx({}))
        self.assertEqual((block['cap'], block['rows']), ('Titles in the mobiGlas', [['Fetch the Sample'], ['Sample [Location] Run']]))
        self.assertIsNone(K.contract_titles('contracts', self.made(filled=['Fetch the Sample']), ctx({})))
        self.assertIsNone(K.contract_titles('contracts', self.made(), ctx({})))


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
        self.assertEqual(recipe['head'], ['Slot', 'Uses', 'Takes', 'Amount', 'Lowest quality', 'Quality effects'])
        r0, r1 = [r[:1] + r[2:] for r in recipe['rows'][:2]]
        self.assertEqual(recipe['rows'][0][1], '1 of 1 option')          # the slot's `choose` (T899, F1)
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
        # six columns since T921 (twelve ran past the record pane): the board title equal to the contract's name is
        # folded into the contract link, and the six rarely varying ones into Terms, the unknown ones left out
        self.assertEqual(aw['head'], ['Contract', 'Giver', 'Standing', 'Systems', 'Chance', 'Terms'])
        self.assertEqual(aw['align'], ['l', 'l', 'l', 'l', 'r', 'l'])
        row = aw['rows'][0]
        self.assertEqual(row[0], [['l', 'contract:exmp_job_easy', 'Fetch [Item]']])
        self.assertEqual(row[1], [['l', 'giver:sample_giver', 'Sample Giver']])
        self.assertEqual(row[2], [['band', 'ladder:reputationscope_example', 0, 800]])
        self.assertEqual(row[3], 'Alpha')
        self.assertEqual(row[4], '1')
        self.assertEqual(row[5], 'Kind contract · Pays on Completed · Illegal No · Offered once Yes · Released Yes')
        self.assertEqual(aw['rows'][1][5], 'Kind event_tier · Needs 1,000 event points (tier 2)')
        self.assertIsNone(aw['rows'][1][0])

    def test_award_board_title_apart_from_the_contract(self):
        link = [['l', 'contract:x', 'Fetch [Item]']]
        self.assertEqual(K.award_contract(link, 'Fetch [Item]'), link)
        self.assertEqual(K.award_contract(link, 'Bring it back'), link + [' (board title: Bring it back)'])
        self.assertEqual(K.award_contract(None, 'Bring it back'), 'Bring it back')
        self.assertEqual(K.award_contract('Raw_Contract', 'Raw_Contract'), 'Raw_Contract')
        self.assertEqual(K.award_contract('Raw_Contract', 'Other'), ['Raw_Contract', ' (board title: Other)'])
        self.assertIsNone(K.award_terms({}))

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
        self.assertEqual(scans['rows'], [['Rock_B', '1', '4,000', None, None], ['Rock_B', '2', '8,000', '0.5', 'Other, ? rocks, 8,040 (+40)']])

    def test_amenities_line_and_absence(self):
        n = node('locations', 'place', 'p', {'places_extra': {'amenities': ['Buy Food', 'Landing Pad (S)']}})
        self.assertEqual(K.amenities('locations', n, ctx({}))['paras'], ['Buy Food, Landing Pad (S)'])
        self.assertIsNone(K.amenities('locations', node('locations', 'place', 'q', {'places_extra': {'amenities': []}}),
                                      ctx({})))


def census_of(table, kind, data, extra=None):
    """The census faults of one invented record (and extra {addr: node})."""
    nodes = {'%s:x' % kind: node(table, kind, 'x', data)}
    nodes.update(extra or {})
    return D.census({table: {}}, nodes)


class FixRoundT899(unittest.TestCase):
    """Review T897's findings, each with a test that fails on c191c8b's display code."""

    def test_f1_no_custom_block_claims_a_whole_subtree(self):
        for key in D.DECL:
            self.assertEqual([f for f in D.label_faults(*key) if 'subtree' in f], [], key)
        old = D.CUSTOM_PATHS['loadout']
        try:
            D.CUSTOM_PATHS['loadout'] = ('ship_specs.loadout.**',)
            self.assertTrue(any('subtree ship_specs.loadout.**' in f for f in D.label_faults('ships', 'ship')))
        finally:
            D.CUSTOM_PATHS['loadout'] = old

    def test_f1_a_new_key_under_a_custom_block_fails_by_name(self):
        lo = {'ship_specs': {'loadout': [{'port': 'p', 'item': 'i', 'type': 'T', 'zz_new': 1,
                                           'under': [{'port': 'q', 'zz_deep': 2}]}]}}
        f = census_of('ships', 'ship', lo)
        self.assertTrue(any('ship_specs.loadout[].zz_new' in x for x in f), f)
        self.assertTrue(any('ship_specs.loadout[].under[].zz_deep' in x for x in f), f)
        self.assertFalse(any('.type ' in x or '.port ' in x for x in f), f)
        bp = {'tiers': [{'slots': [{'name': 'S', 'choose': 1, 'zz_slot': 1,
                                    'options': [{'name': 'N', 'entity': 'E', 'zz_opt': 1}]}]}]}
        f = census_of('blueprints', 'bp', bp)
        self.assertTrue(any('tiers[].slots[].zz_slot' in x for x in f), f)
        self.assertTrue(any('tiers[].slots[].options[].zz_opt' in x for x in f), f)
        self.assertFalse(any('.choose ' in x or '.entity ' in x for x in f), f)
        ore = {'rocks': {'R': {'clusters': [{'sizes': [{'rocks': 2, 'lookalikes': [
            {'ore': 'O', 'rocks': 2, 'scan': 1, 'diff': 1, 'same_spots': ['a'], 'zz_look': 1}]}]}]}}}
        f = census_of('ores', 'ore', ore)
        self.assertTrue(any('lookalikes[].zz_look' in x for x in f), f)
        self.assertFalse(any('same_spots' in x or 'lookalikes[].rocks ' in x for x in f), f)
        f = census_of('fps_weapons', 'gear', {'card': {'Item Type': 'Rifle', 'Zz New Line': 'x'},
                                              'mods': {'zzModifier': 1}})
        self.assertTrue(any('card.Zz New Line' in x for x in f) and any('mods.zzModifier' in x for x in f), f)
        self.assertFalse(any('card.Item Type' in x for x in f), f)

    def test_f1_star_does_not_step_into_a_list(self):
        self.assertTrue(D.covers('a.*', 'a.b'))
        self.assertFalse(D.covers('yields.*.bonus', 'yields.*[].bonus'))
        self.assertTrue(D.covers('yields.*[].bonus', 'yields.*[].bonus'))

    def test_f1_unread_keys_shown(self):
        s = {'name': 'Slot', 'choose': 2, 'options': [{'name': 'A', 'amount': 1}, {'name': 'B', 'amount': 2}]}
        rows = K.slot_rows(ctx({}), [s])
        self.assertEqual(rows[0][1], '2 of 2 options')
        self.assertEqual(K.look_words({'ore': 'O', 'rocks': 3, 'scan': 11700, 'diff': 45, 'same_spots': ['s1', 's2']}),
                         'O, 3 rocks, 11,700 (+45), also at s1, s2')

    def test_f2_each_row_shows_its_own_mark(self):
        ref = {'yields': {'Aluminum': [{'bonus': -5, 'date': '2026-10-24', 'src': 'ref', 'source': 'uex'},
                                       {'bonus': 3, 'date': '2026-12-01', 'src': 'seen', 'source': 'terminal'}]},
               'src': 'ref', 'system': 'S'}
        self.assertEqual(census_of('refineries', 'refinery', ref), [])
        p = D.page('refineries', node('refineries', 'refinery', 'r1', ref), ctx({}))
        t = next(b for b in p if b.get('cap') == 'Yield bonus by ore')
        self.assertEqual(t['rows'], [['Aluminum', '-5', 'uex', '2026-10-24', 'ref'],
                                     ['Aluminum', '3', 'terminal', '2026-12-01', 'seen']])
        hides = D.parse('ores', 'ore')[3]
        self.assertNotIn('found[].src', hides)
        found = {'found': [{'name': 'P', 'src': 'game'}, {'name': 'Q', 'src': 'ref'}], 'src': 'game'}
        t = next(b for b in D.page('ores', node('ores', 'ore', 'o', found), ctx({})) if b.get('cap') == 'Where it spawns')
        self.assertEqual([r[-1] for r in t['rows']], ['game', 'ref'])
        self.assertEqual(t['head'][-1], 'Mark')

    def test_the_ground_an_ore_stands_on(self):
        """A ground planet's ore (Nyx I, T1067): its ground by name with the towns on it; a ground the spot does not name keeps its key."""
        from scguide import ids
        v = {'found': [{'spot': 's', 'name': 'P', 'per_km2': 0.145, 'grounds': ['arid_01', 'other']}, {'spot': 'q', 'name': 'Q'}]}
        spots = {'s': {'grounds': {'arid_01': {'name': 'arid', 'towns': [{'name': 'A', 'region': 'R'}], 'regions': [{'name': 'R', 'towns': 13, 'of': 14}]}}}}
        got = ids.ore_grounds(v, spots)
        self.assertEqual(got, [{'place': 'P', 'ground': 'arid', 'per_km2': 0.145, 'towns': ['A, R'], 'regions': ['R, 13 of 14 towns']},
                               {'place': 'P', 'ground': 'other', 'per_km2': 0.145, 'towns': [], 'regions': []}])
        t = next(b for b in D.page('ores', node('ores', 'ore', 'o', dict(v, ground=got)), ctx({})) if b.get('cap') == 'The ground it stands on')
        self.assertEqual(t['rows'][0], ['P', 'arid', '0.145', 'A, R', 'R, 13 of 14 towns'])

    def test_f3_a_missing_figure_is_a_question_mark(self):
        w = K.effect_words({'label': 'X', 'ranges': [{'kind': 'linear', 'm0': 0.9}]})
        self.assertEqual(w, 'X x0.9 to x? over quality ? to ?')
        w = K.effect_words({'label': 'Y', 'ranges': [{'kind': 'additive', 'a0': 1, 'q0': 0, 'q1': 10}]})
        self.assertEqual(w, 'Y 1 to ? added over quality 0 to 10')

    def test_f5_blank_head_column_and_repeated_labels_fail(self):
        D.DECL[('zz_t', 'k')] = ['head a |', 'table b[] | Rows | c:, d:D', 'stats S', 'group G', 'e | Same |',
                                 'f | Same |']
        try:
            f = census_of('zz_t', 'k', {'a': 1, 'b': [{'c': 1, 'd': 2}], 'e': 1, 'f': 2})
        finally:
            del D.DECL[('zz_t', 'k')]
        self.assertTrue(any('head a has no label' in x for x in f), f)
        self.assertTrue(any('the column c of b[] has no label' in x for x in f), f)
        self.assertTrue(any("f repeats the label 'Same'" in x for x in f), f)
        for key in D.DECL:
            self.assertEqual(D.label_faults(*key), [], key)

    def test_f6_source_names_its_record_and_mark(self):
        ship = {'src': 'user', 'ship_specs': {'src': {'record': 'EntityClassDefinition.ZZ_Ship', 'file': 'f'}}}
        self.assertEqual(D.source_block(ship, 'raw'), {'b': 'source', 'record': 'EntityClassDefinition.ZZ_Ship',
                                                       'mark': 'user'})
        self.assertEqual(D.source_block({'src': 'ref'}, 'arc-l1'), {'b': 'source', 'record': 'arc-l1', 'mark': 'ref'})
        self.assertEqual(D.source_block({'src': {'record': 'R.x', 'file': 'f'}}, 'raw'),
                         {'b': 'source', 'record': 'R.x', 'mark': 'game'})
        self.assertEqual(D.source_block({'ship_specs': {'src': {'record': 'EntityClassDefinition.ZZ_Suit'}}}, 'raw'),
                         {'b': 'source', 'record': 'EntityClassDefinition.ZZ_Suit', 'mark': 'game'})
        self.assertEqual(D.source_block({}, 'raw'), {'b': 'source', 'record': 'raw'})
        self.assertEqual(D.source_block({}, 'raw', D.GAME_BUILT.get('set')), {'b': 'source', 'record': 'raw',
                                                                         'mark': 'game'})
        self.assertEqual(D.source_block({'src': 'ref'}, 'raw', 'game')['mark'], 'ref')   # a stated mark wins

    def test_f7_tree_size_from_the_linked_record_and_type_column(self):
        D.index_sizes({'ship_item:gun': node('ship_weapons', 'ship_item', 'gun', {'size': 3})})
        data = {'ship_specs': {'loadout': [{'port': 'Nose', 'item': 'GUN', 'link': 'ship_item:gun', 'type': 'Weapon.Gun',
                                            'under': [{'port': 'Mount', 'item': 'X', 'type': 'Misc'}, {}]}]}}
        t = D.tree_loadout('ships', node('ships', 'ship', 's', data), ctx({'ship_item:gun': 'Gun'}))
        self.assertEqual(t['head'], ['Port', 'Item', 'Size', 'Type'])
        self.assertEqual(t['nodes'], [[0, 'Nose', [['l', 'ship_item:gun', 'Gun']], '3', 'Weapon.Gun'],
                                      [1, 'Mount', 'X', None, 'Misc']])

    def test_f8_labels_inferred_and_tiny_numbers(self):
        g = [x for x in D.parse('reputation', 'org')[0] if x['b'] == 'stats'][0]['groups'][0]['items']
        labels = [l for _p, l, _u in g]
        self.assertEqual(len(labels), len(set(labels)))
        self.assertIn('inferred', dict((p, l) for p, l, _u in g)['hostile_at.min'])
        for v in (1e-12, -3e-11, 4.2e-10):
            self.assertNotEqual(D.num(v).strip('-0.,'), '', v)
        self.assertEqual(D.num(0.0004), '0.0004')


if __name__ == '__main__':
    unittest.main()
