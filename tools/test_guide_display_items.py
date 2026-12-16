"""Tests of scguide/display_items.py: the record pages of ship_components, ship_weapons, fps_weapons, armor,
clothing, tools and consumables (plan T854 stage C3 part A, second half; R-C8, R-A12).

Run: python -B -m unittest discover -s tools -p "test_guide_display_items.py"
Records here are invented and made in memory; nothing is written. The class RealTables runs the R-C8 census on
the installed build's tables when they are there: GUIDE_REAL_GAME names a folder of game tables (as
`guide.py kb build --data D` writes them, D/game/live), else guide/data/game/live of this checkout; it skips
without one.
"""
import os
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from scguide import compile as C, display as D, display_items as DI, ids  # noqa: E402

MINE = ('ship_components', 'ship_weapons', 'fps_weapons', 'armor', 'clothing', 'tools', 'consumables')
KIND = {'ship_components': 'ship_item', 'ship_weapons': 'ship_item'}


def kind_of(t):
    return KIND.get(t, 'gear')


def node(table, data, id_='x1', name='Example'):
    return ids.Node(kind_of(table), id_, name, table, data, id_=id_)


def faults(table, data):
    return D.census({table: {}}, {'%s:x1' % kind_of(table): node(table, data)})


def blocks(table, data, name=None, entries=None):
    return D.page(table, node(table, data), D.Ctx(name or {}, entries))


def by_cap(page, cap):
    return [b for b in page if b.get('cap') == cap]


class Declared(unittest.TestCase):
    def test_out_of_pending_and_declared(self):
        for t in MINE:
            self.assertNotIn(t, D.PENDING, t)
            self.assertIn((t, kind_of(t)), D.DECL, t)

    def test_every_hide_has_a_reason_and_every_figure_a_label(self):
        for t in MINE:
            _b, shown, consumed, hidden, _h = D.parse(t, kind_of(t))
            self.assertTrue(shown, t)
            for p, why in hidden.items():
                self.assertGreaterEqual(len(why.split()), 5, (t, p))
            self.assertEqual([f for f in faults(t, {'name': 'x'}) if 'has no label' in f or 'without a reason' in f],
                             [], t)

    def test_every_shown_path_passes_and_a_new_key_fails_by_name(self):
        for t in MINE:
            _b, shown, consumed, hidden, _h = D.parse(t, kind_of(t))
            data = {}
            for p in shown + consumed + list(hidden):
                if '[]' in p or '*' in p:
                    continue
                cur = data
                parts = p.split('.')
                for k in parts[:-1]:
                    cur = cur.setdefault(k, {})
                if isinstance(cur, dict):
                    cur[parts[-1]] = 1
            self.assertEqual(faults(t, data), [], t)
            data['warp_factor'] = 9
            self.assertTrue(any('%s %s: the key warp_factor' % (t, kind_of(t)) in f for f in faults(t, data)), t)

    def test_a_new_damage_type_or_mining_figure_fails(self):
        self.assertTrue(faults('ship_weapons', {'stats': {'damage': {'thermal': 3}}}))
        self.assertTrue(faults('ship_weapons', {'stats': {'mining': {'cluster': 3}}}))
        self.assertTrue(faults('fps_weapons', {'ammo': {'damage': {'Biochemical': 3}}}))
        self.assertTrue(faults('armor', {'stats': {'gas': {'Nitrogen': 0.1}}}))
        self.assertEqual(faults('fps_weapons', {'ammo': {'damage': {'Thermal': 3}}}), [])


class Words(unittest.TestCase):
    def test_words_and_path_words(self):
        self.assertEqual(DI.words('pitchMaxDegreesModifier'), 'pitch max degrees')
        self.assertEqual(DI.words('damageMultiplier'), 'damage multiplier')
        self.assertEqual(DI.words('additionalForceDuringZeroGHandholding'), 'additional force during zero g handholding')
        self.assertEqual(DI.words('autoDosageTargetBDLModifier'), 'auto dosage target bdl')
        self.assertEqual(DI.words('modifier'), 'modifier')
        self.assertEqual(DI.path_words('recoilModifier.aimRecoilModifier.decayMultiplier'),
                         'Recoil · aim recoil · decay multiplier')


class Blocks(unittest.TestCase):
    def test_card_lines_in_order_as_given(self):
        pg = blocks('fps_weapons', {'card': {'Manufacturer': 'Example Arms', 'Magazine Size': '30', 'Size': 3}})
        (card,) = by_cap(pg, "On the game's card")
        self.assertEqual(card['head'], ['Field', 'Value'])
        self.assertEqual(card['rows'], [['Manufacturer', 'Example Arms'], ['Magazine Size', '30'], ['Size', '3']])
        pg = blocks('armor', {'header': {'Temp. Rating': '-30 / 60 C'}})
        self.assertEqual(by_cap(pg, "On the game's card")[0]['rows'], [['Temp. Rating', '-30 / 60 C']])
        pg = blocks('consumables', {'chip': {'Duration': '10', 'ErrorChance': '0.2'}})
        self.assertEqual(len(by_cap(pg, 'Hacking chip')[0]['rows']), 2)
        self.assertEqual(by_cap(blocks('tools', {}), "On the game's card"), [])

    def test_modifiers_every_leaf_named_by_its_path(self):
        pg = blocks('fps_weapons', {'mods': {'damageMultiplier': 1.1, 'recoilModifier': {
            'aimRecoilModifier': {'decayMultiplier': 0.8}, 'headRotationMultiplier': {'x': 0.5}}}})
        (m,) = by_cap(pg, 'Modifiers')
        self.assertEqual(m['rows'], [['Damage multiplier', '1.1'], ['Recoil · aim recoil · decay multiplier', '0.8'],
                                     ['Recoil · head rotation multiplier · x', '0.5']])
        self.assertEqual(m['align'], ['l', 'r'])

    def test_stock_parts_link_a_record_else_give_the_id(self):
        name = {'gear:ex_mag_01': 'Example Magazine (30 cap)'}
        pg = blocks('fps_weapons', {'attachments': {'magazine_attach': 'ex_mag_01', 'optics_attach': 'ex_gone'}}, name)
        (t,) = by_cap(pg, 'Stock attachments')
        self.assertEqual(t['rows'], [['magazine_attach', [['l', 'gear:ex_mag_01', 'Example Magazine (30 cap)']]],
                                     ['optics_attach', 'ex_gone']])
        pg = blocks('tools', {'loadout': {'optics_attach': 'ex_mag_01'}}, name)
        self.assertEqual(by_cap(pg, 'Stock parts')[0]['rows'][0][1][0][1], 'gear:ex_mag_01')

    def test_tool_actions_one_table_each(self):
        pg = blocks('tools', {'modes': [
            {'name': 'Tractor', 'kind': 'TractorBeam', 'figures': {'maxDistance': 20, 'grappleParams': {'maxSpeed': 5}}},
            {'name': 'Mining', 'kind': 'Parallel'},
            {'name': 'Beam', 'kind': 'Beam', 'part_of': 'Mining', 'figures': {'chargeUpTime': 0.1}}]})
        (a,) = by_cap(pg, 'Action: Tractor (tractor beam)')
        self.assertEqual(a['rows'], [['Max distance', '20'], ['Grapple params · max speed', '5']])
        (b,) = by_cap(pg, 'Action: Mining (parallel)')
        self.assertEqual(b['b'], 'text')
        self.assertEqual(len(by_cap(pg, 'Action: Beam (beam), inside Mining')), 1)

    def test_set_only_when_it_says_something(self):
        name = {'gear:h1': 'Helmet', 'gear:h1_red': 'Helmet Red', 'gear:c1': 'Core', 'gear:j1': 'Jacket'}
        doc = {'entries': {'e1': {'name': 'Set', 'pieces': [{'piece': 'helmet', 'records': ['h1', 'h1_red']},
                                                            {'piece': 'core', 'records': ['c1']}]},
                           'e2': {'name': 'Jacket', 'pieces': [{'piece': 'jacket', 'records': ['j1']}]}}}
        of, _base = D.entries_index(doc)
        alone = D.page('clothing', ids.Node('gear', 'j1', 'Jacket', 'clothing', {}, id_='j1'), D.Ctx(name, of))
        self.assertFalse([b for b in alone if str(b.get('cap', '')).startswith('Set')])
        core = D.page('armor', ids.Node('gear', 'c1', 'Core', 'armor', {}, id_='c1'), D.Ctx(name, of))
        self.assertEqual(len([b for b in core if b.get('cap') == 'Set: Set']), 1)
        helm = D.page('armor', ids.Node('gear', 'h1', 'Helmet', 'armor', {}, id_='h1'), D.Ctx(name, of))
        self.assertEqual(len([b for b in helm if b.get('cap') == 'Finishes']), 1)

    def test_groups_only_where_the_record_holds_a_figure(self):
        pg = blocks('fps_weapons', {'ammo': {'damage': {'Physical': 5}, 'drop_min': {'Physical': 2}}})
        (st,) = [b for b in pg if b['b'] == 'stats']
        self.assertEqual([g['label'] for g in st['groups']], ['Physical damage'])
        self.assertEqual(st['groups'][0]['items'][1], ['Drop-off starts at', None, None])
        pg = blocks('ship_weapons', {'stats': {'mining': {'power': 3900, 'slots': 2}}})
        (st,) = [b for b in pg if b['b'] == 'stats']
        self.assertEqual([g['label'] for g in st['groups']], ['Mining', 'Mining laser'])

    def test_consumable_effects_split_by_what_they_do(self):
        pg = blocks('consumables', {'effects': [
            {'kind': 'status', 'stat': 'Hunger', 'points': 0.5, 'total': 7.5, 'from': 'bar'},
            {'kind': 'buff', 'buff': 'MoveSpeedMask', 'text': 'Fatigue', 'from': 'bar'}]})
        self.assertEqual(by_cap(pg, 'Effects on the body')[0]['rows'], [['Hunger', '0.5', None, None, '7.5']])
        self.assertEqual(by_cap(pg, 'Buffs')[0]['rows'], [['MoveSpeedMask', 'Fatigue', None, None]])
        self.assertEqual(by_cap(pg, 'Gases'), [])


class MagazineRounds(unittest.TestCase):
    """T921: "Rounds in a magazine ?" on the P6-LR and the Karna. The row comes from where the game holds the value:
    the record's own capacity, else its stock magazine's record, else its card; and is left out where none does."""

    AMMO = {'speed_mps': 725.0, 'lifetime_s': 2.0, 'range_m': 1450.0}

    def rows(self, data, records=None):
        pg = D.page('fps_weapons', node('fps_weapons', data), D.Ctx({}, None, records=records))
        st = by_cap(pg, 'Stats')
        return [it for b in st for g in b['groups'] for it in g['items'] if it[0].startswith('Rounds')]

    def test_own_capacity(self):
        self.assertEqual(self.rows({'ammo': self.AMMO, 'capacity': 30}), [['Rounds in a magazine', '30', None]])

    def test_stock_magazine_first(self):
        mags = {'behr_x_mag': {'id': 'behr_x_mag', 'capacity': 8}}
        data = {'ammo': self.AMMO, 'magazine': 'behr_x_mag', 'card': {'Magazine Size': '9'}}
        self.assertEqual(self.rows(data, mags), [['Rounds in the stock magazine', '8', None]])

    def test_card_second(self):
        data = {'ammo': self.AMMO, 'magazine': 'behr_x_mag', 'card': {'Battery Size': '35'}}
        self.assertEqual(self.rows(data, {'behr_x_mag': {'id': 'behr_x_mag'}}),
                         [["Rounds in a magazine (the game's card)", '35', None]])

    def test_left_out_where_nothing_holds_it(self):
        self.assertEqual(self.rows({'ammo': self.AMMO, 'magazine': 'gone'}), [])

    def test_records_of(self):
        self.assertEqual(D.records_of({'records': {'a': {}}}), {'a': {}})
        self.assertEqual(D.records_of({'records': [1]}), {})
        self.assertEqual(D.records_of(None), {})


def real_game():
    env = os.environ.get('GUIDE_REAL_GAME')
    p = Path(env) if env else TOOLS.parent / 'guide' / 'data' / 'game' / 'live'
    return p if (p / 'armor.json').exists() else None


@unittest.skipUnless(real_game(), 'no game tables (set GUIDE_REAL_GAME to a kb build folder, D/game/live)')
class RealTables(unittest.TestCase):
    def test_census_passes_on_the_installed_build(self):
        tables, files, _missing = C.load_tables(real_game(), TOOLS.parent / 'dashboard' / 'reference')
        nodes = {a: n for a, n in C.make_nodes(tables, files).items() if n.table in MINE}
        self.assertEqual({n.table for n in nodes.values()}, set(MINE))
        self.assertEqual(D.census({t: tables[t] for t in MINE}, nodes), [])


if __name__ == '__main__':
    unittest.main()
