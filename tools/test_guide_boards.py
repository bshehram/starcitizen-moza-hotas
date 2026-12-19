"""Tests of scguide/boards.py and scguide/display_boards.py: the contract boards and the guilds, joined (T1077).

Run: python -B -m unittest discover -s tools -p "test_guide_boards.py"
The records are invented and made in memory, and go through compile's own nodes, links, census and pages; nothing is
written. The class RealTables runs on the installed build's tables when they are there: GUIDE_REAL_GAME names a folder
of game tables (as `guide.py kb build --data D` writes them, D/game/live), else guide/data/game/live of this checkout;
it skips without one.
"""
import copy
import os
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from scguide import boards as B, compile as C, display as D, ids, sections, text  # noqa: E402

REF = TOOLS.parent / 'dashboard' / 'reference'


def rec(kind, id_, name, **more):
    return dict({'id': id_, 'guid': '0', 'kind': kind, 'name': name, 'src': {'record': id_, 'file': 'x.xml'}}, **more)


def site(name, kind, **more):
    return dict({'name': name, 'kind': kind, 'code': name, 'body': 'Testia', 'system': 'Testor', 'place': name.lower()}, **more)


def row(board=None, guild=None, rank=(0, 2), **more):
    return dict({'family': 'set-a', 'shape': 'gather', 'rank': list(rank) if rank else None, 'rep': 50, 'system': 'Testor',
                 'board': board, 'guild': guild}, **more)


def career(**more):
    return dict({'kind': 'career', 'guild': 'example-guild', 'reach': 'town', 'mobiglas': False, 'people': ['outlaws'],
                 'size': ['Small'], 'where': 'open'}, **more)


def docs():
    """(tables, files): one planet, one town with its hall, two guilds and a third with a ladder of its own."""
    ladder = [{'key': 'r%d' % i, 'guid': '0', 'name': n, 'min': m} for i, (n, m) in enumerate(
        (('Newcomer', 0), ('Helper', 650), ('Expert', 1550)))]
    own = [{'key': 'o%d' % i, 'guid': '0', 'name': n, 'min': m} for i, (n, m) in enumerate((('Barred', -10), ('Hunter', 500)))]
    reputation = {'records': {
        'reputationscope_guild': rec('ladder', 'reputationscope_guild', 'Standing', scope='Guild', ranks=ladder),
        'reputationscope_hunt': rec('ladder', 'reputationscope_hunt', 'Hunting', scope='Hunt_HuntersGuild', guild='Hunters Guild',
                                    ranks=own),
        'reputationscope_firm': rec('ladder', 'reputationscope_firm', 'Standing', scope='Firm', ranks=ladder),
        'org_guild': rec('org', 'org_guild', 'Example Guild', links={'ladder': ['ladder:reputationscope_guild']}),
        'org_idle': rec('org', 'org_idle', 'Idle Federation', links={'ladder': ['ladder:reputationscope_guild']}),
        'org_hunters': rec('org', 'org_hunters', 'Hunters Guild', links={'ladder': ['ladder:reputationscope_hunt']}),
        'org_firm': rec('org', 'org_firm', 'Sample Firm', links={'ladder': ['ladder:reputationscope_firm']}),
        'org_other': rec('org', 'org_other', 'Other Firm')}}
    surface = {'planets': {}, 'places': {
        'north': site('North', 'region'),
        'south': site('South', 'region'),
        'oldtown': site('Oldtown', 'town', region='north', stance='mixed'),
        'oldtown-hub': site('Oldtown Hub', 'site', region='north', town='oldtown', stance='friendly', size='XL'),
        'den': site('Den', 'site', region='north', town='oldtown', stance='hostile', size='S'),
        'lair': site('Lair', 'site', region='south', stance='hostile', size='S'),
        'fort': site('Fort', 'site', region='south', stance='hostile', size='XL')}}
    contracts = {'contracts': {
        'CB_A': {'title': 'Gather Things', 'giver': 'Sample Firm', 'kind': 'collection', 'src': 'game'},
        'CB_B': {'title': '~mission(Title)', 'giver': 'Sample Firm Contractors', 'kind': 'collection', 'src': 'game'},
        'CB_B/1': {'title': 'Part of B', 'giver': 'Sample Firm', 'kind': 'collection', 'src': 'game', 'sub_of': 'CB_B'},
        'CB_H': {'title': 'Bounty', 'giver': 'Hunters Guild', 'kind': 'combat', 'src': 'game'},
        'MG_H': {'title': 'Phone Bounty', 'giver': 'Hunters Guild', 'kind': 'combat', 'src': 'game'},
        'NB_X': {'title': 'Lost Cat', 'giver': None, 'kind': 'delivery', 'src': 'game'},
        'MG_P': {'title': 'Phone Job', 'giver': 'Sample Firm', 'kind': 'collection', 'src': 'game'}}}
    briefs = {
        'ladders': {'firm': {'name': 'Standing', 'scope': 'Firm', 'ranks': ['Newcomer', 'Helper', 'Expert'], 'from': [0, 350, 750]},
                    'hunt': {'name': 'Hunting', 'scope': 'Hunt_HuntersGuild', 'ranks': ['Barred', 'Hunter'], 'from': [-10, 500]}},
        'shapes': {'gather': 'Gather and deliver', 'kill': 'Ship bounty'},
        'families': {'set-a': {'giver': 'Sample Firm', 'kind': 'collection', 'contracts': 3, 'ladder': 'firm'},
                     'set-h': {'giver': 'Hunters Guild', 'kind': 'combat', 'contracts': 2, 'ladder': 'hunt'},
                     'set-n': {'giver': None, 'kind': 'delivery', 'contracts': 1, 'ladder': None}},
        'contracts': {
            'CB_A': row(career(), {'key': 'example-guild', 'rank': None, 'rep': 100},
                        haul={'orders': [{'what': 'Examplite', 'min_scu': 1300}, {'what': 'Exampline', 'min_count': 2}, {'what': None}]}),
            'CB_B': row(career(reach='planet', size=None, people=['not outlaws'], where=None, mobiglas=True),
                        {'key': 'example-guild', 'rank': 2, 'rep': 150}, rank=(1, 2),
                        blueprints=[{'pool': 'BP_Pool_1', 'size': 1, 'chance': 0.5}]),
            'CB_B/1': row(career(), {'key': 'example-guild', 'rank': None, 'rep': 100}),
            'CB_H': row(career(reach='system', people=None, size=None, where=None), {'key': 'example-guild', 'rank': 1, 'rep': 10},
                        rank=(1, 1), family='set-h', shape='kill'),
            'MG_H': row(rank=(1, 1), family='set-h', shape='kill'),
            'NB_X': row(career(kind='notice', guild=None, people=['not outlaws', 'outlaws'], size=['Small', 'ExtraSmall'],
                               where='mixed'), None, rank=None, rep=None, family='set-n'),
            'MG_P': row()},
        'guilds': {'example-guild': {'name': 'Example Guild', 'companies': ['Hunters Guild', 'Sample Firm'],
                                     'ranks': ['Newcomer', 'Helper', 'Expert'], 'from': [0, 650, 1550]}},
        'boards': {'system': 'Testor', 'body': 'Testia', 'contracts': {'career': 3, 'notice': 1}, 'halls': [
            {'town': 'Oldtown', 'region': 'North', 'site': 'Oldtown Hub', 'place': 'oldtown'}]}}
    blueprints = {'blueprints': {'BP_CRAFT_x': {'item': {'name': 'Scope X'}, 'pools': [{'pool': 'BP_Pool_1', 'weight': 1}]}},
                  'pools': {'BP_Pool_1': {'blueprints': [{'blueprint': 'BP_CRAFT_x', 'weight': 1}], 'awards': []}}}
    locations = {'locations': {'Oldtown': {'place': 'oldtown', 'name': 'Oldtown', 'kind': 'settlement', 'body': 'Testia',
                                           'system': 'Testor'},
                               'Testor': {'place': 'testor', 'name': 'Testor', 'kind': 'system'}}}
    tables = {'blueprints': blueprints, 'reputation': reputation, 'surface_sites': surface, 'contracts': contracts,
              'locations': locations}
    return tables, {'contracts': contracts, 'briefs': briefs, 'locations': locations}


class Base(unittest.TestCase):
    def nodes(self, edit=None):
        tables, files = docs()
        if edit:
            edit(tables, files)
        self.tables = tables
        nodes = C.make_nodes(tables, files)
        self.assertEqual(D.census(tables, nodes), [])
        self.rel, _unlinked, _stats = C.resolve(nodes)
        self.name = {a: n.name for a, n in nodes.items()}
        return nodes

    def blocks(self, nodes, addr):
        n = nodes[addr]
        return D.page(n.table, n, D.Ctx(self.name))

    def table(self, nodes, addr, cap):
        return next((b for b in self.blocks(nodes, addr) if b['b'] == 'table' and b['cap'] == cap), None)

    def linked(self, addr, rel, side='links'):
        return sorted(a for a, _q in self.rel[addr][side].get(rel, []))


class Boards(Base):
    def test_a_board_is_a_record_with_its_halls_and_contracts(self):
        ns = self.nodes()
        b = ns['board:example_guild']
        self.assertEqual((b.name, b.table), ('Example Guild board', 'contracts'))
        self.assertEqual((b.data['contracts'], b.data['free'], b.data['mobiglas']), (3, 1, 1))        # the sub-contract is its parent's
        self.assertEqual([j['contract'] for j in b.data['jobs']], ['contract:cb_a', 'contract:cb_h', 'contract:cb_b'])   # by rank asked
        self.assertEqual(self.linked(b.addr, 'hall'), ['place:oldtown', 'place:oldtown_hub'])
        self.assertEqual(self.linked(b.addr, 'guild'), ['org:org_guild'])
        self.assertEqual(self.linked(b.addr, 'contracts', 'back'), ['contract:cb_a', 'contract:cb_b', 'contract:cb_b_1', 'contract:cb_h'])
        notice = ns['board:notice_board']
        self.assertNotIn('guild', notice.data)
        self.assertEqual(self.linked(notice.addr, 'contracts', 'back'), ['contract:nb_x'])

    def test_a_job_line(self):
        jobs = {j['contract']: j for j in self.nodes()['board:example_guild'].data['jobs']}
        a = jobs['contract:cb_a']
        self.assertEqual(a['job'], 'Gather and deliver: Examplite 1,300 SCU, Exampline 2')             # the order with no name is left out
        self.assertEqual(a['where'], "the same town, an outlaws' site, in the open")
        self.assertEqual((a['asks'], a['pays'], a['company']), ('nothing', 'company +50, guild +100', 'org:org_firm'))
        b = jobs['contract:cb_b']
        self.assertEqual(b['where'], "anywhere on Testia, a site that is not the outlaws'; also in the mobiGlas")
        self.assertEqual(b['asks'], 'company: Helper (350), guild: Expert (1,550)')
        self.assertEqual(b['company'], 'org:org_firm')                                                  # by the name its text begins with

    def test_a_town_and_its_hall_name_the_boards(self):
        ns = self.nodes()
        for a in ('place:oldtown', 'place:oldtown_hub'):
            t = self.table(ns, a, 'Contract boards in the guild hall')
            self.assertEqual([r[0] for r in t['rows']], [[['l', 'board:example_guild', 'Example Guild board']],
                                                         [['l', 'board:notice_board', 'Notice board']]])
            self.assertEqual(self.linked(a, 'boards', 'back'), ['board:example_guild', 'board:notice_board'])
        self.assertIsNone(self.table(ns, 'place:den', 'Contract boards in the guild hall'))

    def test_a_title_the_game_fills_in_is_named_by_its_job(self):
        t = self.table(self.nodes(), 'board:example_guild', 'Contracts it hands out')
        self.assertEqual(t['head'], ['Contract', 'Company', 'Job', 'Where', 'Standing asked first', 'Standing it pays'])
        self.assertEqual(t['rows'][2][0], [['l', 'contract:cb_b', 'Gather and deliver (the game names it when offered)']])


class Contracts(Base):
    def test_where_it_is_taken_and_done(self):
        ns = self.nodes()
        t = ns['contract:cb_a'].data['taken']
        self.assertEqual((t['board'], t['stands'], t['reach'], t['people'], t['size'], t['target']),
                         ('Example Guild board', 'the guild halls of 1 towns on Testia', 'the same town', "an outlaws' site", 'small',
                          'in the open'))
        self.assertEqual((t['sites'], t['regions']), (2, 'North 1, South 1'))                           # the XL fort is no small site
        self.assertEqual((t['guild'], t['guild_rank'], t['guild_rep']), ('Example Guild', 'none', 100))
        self.assertIs(t['mobiglas'], False)
        self.assertEqual(self.linked('contract:cb_a', 'board'), ['board:example_guild'])
        self.assertEqual(self.linked('contract:cb_a', 'guild'), ['org:org_guild'])
        x = ns['contract:nb_x'].data['taken']
        self.assertEqual((x['board'], x['size'], x['people']),
                         ('Notice board', 'extra small or small', "a site that is not the outlaws' and an outlaws' site"))
        self.assertNotIn('sites', x)                                   # two owners: no one kind of site to count
        self.assertNotIn('guild', x)
        self.assertNotIn('taken', ns['contract:mg_p'].data)            # the mobiGlas's own

    def test_any_friendly_site_is_not_counted(self):
        self.assertNotIn('sites', self.nodes()['contract:cb_b'].data['taken'])
        self.assertEqual(self.nodes()['contract:cb_b'].data['taken']['guild_rank'], 'Expert (1,550)')

    def test_a_contractor_text_that_begins_with_the_company_reaches_it(self):
        self.nodes()
        self.assertEqual(self.linked('contract:cb_b', 'giver'), ['org:org_firm'])
        self.assertIn('contract:cb_b', self.linked('org:org_firm', 'contracts', 'back'))


class Organizations(Base):
    def test_a_guild(self):
        ns = self.nodes()
        n = ns['org:org_guild']
        self.assertEqual(n.data['class'], 'Guild')
        w = n.data['work']
        self.assertEqual([(r['name'], r['from'], r['opens'], r['at_boards']) for r in w['ranks']],
                         [('Newcomer', 0, 1, 1), ('Helper', 650, 1, 1), ('Expert', 1550, 1, 1)])
        self.assertEqual([[j['contract'] for j in r.get('jobs', [])] for r in w['ranks']],
                         [['contract:cb_a'], ['contract:cb_h'], ['contract:cb_b']])
        self.assertEqual(w['companies'], [{'company': 'org:org_hunters', 'contracts': 1, 'at_boards': 1},
                                          {'company': 'org:org_firm', 'contracts': 2, 'at_boards': 2}])
        self.assertEqual(w['halls'], [{'town': 'place:oldtown', 'site': 'place:oldtown_hub', 'region': 'place:north'}])
        self.assertEqual(self.linked(n.addr, 'guild_companies', 'back'), ['org:org_firm', 'org:org_hunters'])
        caps = [b.get('cap') for b in self.blocks(ns, n.addr) if b['b'] == 'table']
        self.assertEqual(caps, ['Ranks (Guild standing)', 'Contracts open from the start (Newcomer)', 'Contracts opened at Helper (from 650)',
                                'Contracts opened at Expert (from 1,550)', 'Companies whose contracts count for it',
                                'Guild halls with its board'])
        self.assertEqual(self.table(ns, n.addr, caps[1])['rows'][0][4], 'no company standing')

    def test_a_company(self):
        ns = self.nodes()
        n = ns['org:org_firm']
        self.assertEqual(n.data['class'], "Company at a guild's board")
        self.assertEqual(n.data['work']['board'], 'Example Guild board')
        self.assertEqual([(r['name'], r['from'], r['opens'], r['at_boards']) for r in n.data['work']['ranks']],
                         [('Newcomer', 0, 2, 1), ('Helper', 350, 1, 1), ('Expert', 750, 0, 0)])         # opens counts the mobiGlas's too
        self.assertEqual([j['contract'] for j in n.data['work']['ranks'][0]['jobs']], ['contract:cb_a'])
        self.assertTrue(any(b['b'] == 'text' and b['cap'] == 'Contracts' for b in self.blocks(ns, n.addr)))
        self.assertEqual(self.linked(n.addr, 'guild'), ['org:org_guild'])
        self.assertNotIn('work', ns['org:org_other'].data)
        self.assertNotIn('class', ns['org:org_other'].data)

    def test_a_guild_with_its_own_ladder_lists_every_contract(self):
        ns = self.nodes()
        n = ns['org:org_hunters']
        self.assertEqual((n.data['class'], n.data['work']['ladder']), ('Guild', 'Hunting'))
        jobs = n.data['work']['ranks'][1]['jobs']
        self.assertEqual([(j['contract'], j['where']) for j in jobs],
                         [('contract:mg_h', 'mobiGlas, Testor'), ('contract:cb_h', 'anywhere in Testor')])

    def test_a_board_contract_with_no_guild_standing_is_under_the_first_rank(self):
        def edit(_tables, files):
            files['briefs']['contracts']['CB_B']['guild'] = None
        w = self.nodes(edit)['org:org_guild'].data['work']
        self.assertEqual([r['opens'] for r in w['ranks']], [2, 1, 0])
        self.assertEqual([j.get('pays') for j in w['ranks'][0]['jobs']], ['company +50, guild +100', 'company +50'])

    def test_a_guild_no_contract_counts_for(self):
        ns = self.nodes()
        self.assertEqual(ns['org:org_idle'].data['class'], 'Guild')
        said = [b['paras'] for b in self.blocks(ns, 'org:org_idle') if b['b'] == 'text']
        self.assertEqual(said, [['No contract in this build asks for or pays this standing.']])


class Blueprints(Base):
    def test_a_blueprint_and_its_pool_name_the_board(self):
        ns = self.nodes()
        for a in ('bp:bp_craft_x', 'pool:bp_pool_1'):
            t = self.table(ns, a, 'Contracts at the guild halls that pay it')
            self.assertEqual(t['head'], ['Contract', 'Company', 'Taken at', 'Job', 'Where', 'Standing asked first', 'Chance the pool is paid'])
            self.assertEqual([r[2] for r in t['rows']], [[['l', 'board:example_guild', 'Example Guild board']]])
            self.assertEqual(t['rows'][0][6], '50 %')


class Wiring(Base):
    def test_without_boards_nothing_is_added(self):
        def edit(_tables, files):
            files['briefs'] = {k: v for k, v in files['briefs'].items() if k not in ('guilds', 'boards')}
            for r in files['briefs']['contracts'].values():
                r['board'] = r['guild'] = None
        ns = self.nodes(edit)
        self.assertFalse([a for a, n in ns.items() if n.kind == 'board' or 'taken' in n.data or 'work' in n.data or 'boards' in n.data])

    def test_a_table_is_never_changed(self):
        """The joins go onto the nodes: the documents read stay as they were, so a second build gives the same."""
        tables, files = docs()
        before = copy.deepcopy((tables, files))
        C.make_nodes(tables, files)
        self.assertEqual((tables, files), before)

    def test_declared(self):
        self.assertEqual(sections.problems(), [])
        self.assertEqual(sections.KINDS['board'], 'missions')
        self.assertIn('board', text.GAME_KINDS)                        # the store's notes may link one
        self.assertEqual(D.noun_of('contracts', 'board'), 'Contract board')


def real_game():
    p = Path(os.environ.get('GUIDE_REAL_GAME') or TOOLS.parent / 'guide' / 'data' / 'game' / 'live')
    if not (p / 'reputation.json').is_file() or not (p / 'surface_sites.json').is_file():
        raise unittest.SkipTest('no installed game tables (set GUIDE_REAL_GAME)')
    return p


class RealTables(unittest.TestCase):
    """On the installed build's tables and the dashboard's own."""
    @classmethod
    def setUpClass(cls):
        tables, files, _missing = C.load_tables(real_game(), REF)
        cls.files = files
        cls.nodes = C.make_nodes(tables, files)
        cls.rel, _u, _s = C.resolve(cls.nodes)

    def test_the_counts_are_the_tables(self):
        b = self.files['briefs']
        boards = {n.id: n for n in self.nodes.values() if n.kind == 'board'}
        self.assertEqual(sum(n.data['contracts'] for n in boards.values()), sum(b['boards']['contracts'].values()))
        for key, g in b['guilds'].items():
            n = boards[ids.ident(key)]
            self.assertEqual(n.data['contracts'], g['on_board'], key)
            org = next(x for x in self.nodes.values() if x.kind == 'org' and x.name == g['name'])
            self.assertEqual([r['opens'] for r in org.data['work']['ranks']], g['opens'], key)
            self.assertEqual([c['company'].split(':')[0] for c in org.data['work']['companies']], ['org'] * len(g['companies']), key)

    def test_the_shared_ladder_is_the_briefs_one(self):
        ranks = [(r.get('name'), r.get('min')) for r in self.nodes['ladder:' + B.GUILD_LADDER].data['ranks']]
        for key, g in self.files['briefs']['guilds'].items():
            self.assertEqual(ranks, list(zip(g['ranks'], g['from'])), key)

    def test_every_hall_is_a_town_and_a_site(self):
        n = next(x for x in self.nodes.values() if x.kind == 'board')
        self.assertEqual(len(n.data['halls']), len(self.files['briefs']['boards']['halls']))
        for h in n.data['halls']:
            self.assertTrue(all(h[k].startswith('place:') for k in ('town', 'site', 'region')), h)

    def test_every_word_is_known(self):
        """A reach, a size, an owner or a target word of a new patch that boards.py does not word shows raw here."""
        for r in self.files['briefs']['contracts'].values():
            bd = r.get('board')
            if bd:
                self.assertIn(bd['reach'], B.REACH)
                self.assertLessEqual(set(bd['people'] or []), set(B.PEOPLE))
                self.assertLessEqual(set(bd['size'] or []), set(B.SIZE))
                self.assertIn(bd['where'], (None,) + tuple(B.TARGET))


if __name__ == '__main__':
    unittest.main()
