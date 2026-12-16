"""Tests of scguide/display.py and its hook in compile.py (plan T854 stage C3 part A; R-C8, R-A12, R-C1).

Run: python -m unittest discover -s tools -p "test_guide_display.py"
Every build runs on a copy of the invented fixture (tools/scguide_fixture/compile/) in a temporary folder.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from scguide import compile as C, display as D, ids, sections  # noqa: E402

CFIX = TOOLS / 'scguide_fixture' / 'compile'
PUT = re.compile(r'SCG\.put\(("[^"]*"), JSON\.parse\((".*")\)\);\n\Z', re.S)
BLOCKS = ('head', 'stats', 'text', 'table', 'tree', 'scale', 'note', 'links', 'yours', 'ref', 'source')


def load_script(data):
    m = PUT.match(data.decode('ascii'))
    assert m, data[:80]
    return json.loads(m.group(1)), json.loads(json.loads(m.group(2)))


class Fixture:
    """A copy of the fixture's tables in a temporary folder, built with guide.py build."""

    def __init__(self, edit=None):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide-display-'))
        (self.tmp / 'data').mkdir()
        shutil.copytree(CFIX / 'game', self.tmp / 'data' / 'game')
        shutil.copytree(CFIX / 'reference', self.tmp / 'reference')
        if edit:
            edit(self.tmp)

    def build(self):
        p = subprocess.run([sys.executable, str(TOOLS / 'guide.py'), 'build', '--data', str(self.tmp / 'data'),
                            '--ref', str(self.tmp / 'reference'), '--no-plan'], capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr

    def app(self):
        return self.tmp / 'data' / 'app' / 'live'

    def files(self):
        return {p.name: p.read_bytes() for p in sorted(self.app().glob('*.js'))}

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = Fixture()
        rc, cls.log = cls.fx.build()
        assert rc == 0, cls.log
        cls.f = cls.fx.files()
        cls.man = load_script(cls.f['manifest.js'])[1]
        cls.details = {}
        for n, b in cls.f.items():
            if re.match(r'[a-z0-9_]+\.d[0-9]+\.js\Z', n):
                cls.details.update(load_script(b)[1]['records'])

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def test_declarations_have_no_problem(self):
        self.assertEqual(sections.problems(), [])

    def test_cat_is_an_id_of_display_sections_and_counts_add_up(self):
        disp = self.man['display']
        ids_ = {c['id']: c for s in disp['sections'].values() for c in s['categories']}
        for t, m in self.man['tables'].items():
            if m.get('missing'):
                continue
            doc = load_script(self.f[m['rows']])[1]
            col = [c[0] for c in doc['columns']].index('_cat')
            counts = {}
            for r in doc['rows']:
                cid = r[4 + col]
                self.assertIn(cid, ids_, '%s: %s' % (t, cid))
                self.assertFalse(ids_[cid].get('heading'))
                self.assertEqual(ids_[cid]['table'], t)
                counts[cid] = counts.get(cid, 0) + 1
            for cid, c in counts.items():
                self.assertEqual(ids_[cid]['count'], c, cid)
            self.assertEqual(sum(counts.values()), m['count'], t)
            self.assertEqual(sum(c['count'] for c in ids_.values() if c.get('table') == t), m['count'], t)

    def test_sections_order_headings_and_all(self):
        disp = self.man['display']
        routes = [s['route'] for s in self.man['sections']]
        self.assertEqual(list(disp['sections']), [r for r in routes if r in disp['sections']])
        for route, s in disp['sections'].items():
            cats = s['categories']
            tables = [t for t in sections.TABLES if any(c.get('table') == t for c in cats)]
            heads = [c['id'] for c in cats if c.get('heading')]
            self.assertEqual(heads, tables if len(tables) > 1 else [], route)
            n = sum(1 for c in cats if c.get('table'))
            self.assertEqual(cats[0]['id'] == 'all', n > 1, route)
            if n > 1:
                self.assertEqual(cats[0]['count'], sum(c['count'] for c in cats if c.get('table')))
            for c in cats:
                if c.get('table'):
                    self.assertTrue(c['label'] and c['one'], c)
        self.assertEqual(set(disp['nouns']), {t for t, m in self.man['tables'].items() if not m.get('missing')})

    def test_every_detail_has_a_page_in_order(self):
        order = ['links', 'yours', 'ref', 'note', 'source']
        for a, d in self.details.items():
            page = d['page']
            self.assertEqual(page[0]['b'], 'head', a)
            self.assertEqual(page[-1]['b'], 'source', a)
            self.assertTrue(page[-1]['record'], a)
            tail = [b['b'] for b in page if b['b'] in ('links', 'yours', 'ref', 'note', 'source')]
            self.assertEqual(tail, [x for x in order if x != 'note' or 'note' in tail], a)

    def test_block_types_made_by_fixture_records(self):
        made = {b['b'] for d in self.details.values() for b in d['page']}
        ship = next(d for a, d in self.details.items() if a == 'ship:exmp_hauler')
        node = ids.Node('ship', 'exmp_hauler', ship['name'], 'ships', ship['data'], id_='exmp_hauler')
        tree = D.tree_loadout('ships', node, D.Ctx({a: d['name'] for a, d in self.details.items()}))
        if tree:          # ships is PENDING: its tree is made by the custom function the declaration will use
            made.add(tree['b'])
        missing = [b for b in BLOCKS if b not in made]
        self.assertEqual(missing, [], 'block types no fixture record makes')

    def test_null_and_absence_in_stats(self):
        for a, d in self.details.items():
            for b in d['page']:
                for g in b.get('groups', ()):
                    self.assertTrue(any(v is not None for _l, v, _u in g['items']), a)
                    for label, v, u in g['items']:
                        self.assertNotEqual(v, '', a)
                        if v is None:
                            self.assertIsNone(u)

    def test_facet_labels_name_makers(self):
        fl = self.man['display']['facet_labels']
        self.assertEqual(fl.get('ship_components', {}).get('maker', {}).get('EXMP'), self.details['maker:exmp']['name'])

    def test_reputation_has_no_facet_naming_no_column(self):
        for t, m in self.man['tables'].items():
            if m.get('missing'):
                continue
            cols = [c[0] for c in m['columns']]
            for f in m['facets']:
                self.assertIn(f, cols, '%s: facet %s names no column' % (t, f))


class Bytes(unittest.TestCase):
    def test_two_builds_byte_for_byte(self):
        a, b = Fixture(), Fixture()
        try:
            self.assertEqual(a.build()[0], 0)
            self.assertEqual(b.build()[0], 0)
            fa, fb = a.files(), b.files()
            self.assertEqual(sorted(fa), sorted(fb))
            for k in fa:
                self.assertEqual(fa[k], fb[k], k)
            shutil.rmtree(a.app())
            self.assertEqual(a.build()[0], 0)
            self.assertEqual(a.files(), fa)
        finally:
            a.close()
            b.close()


def _edit_json(path, fn):
    doc = json.loads(path.read_text(encoding='utf-8'))
    fn(doc)
    path.write_text(json.dumps(doc), encoding='utf-8')


class Census(unittest.TestCase):
    def test_an_undeclared_key_fails_the_build_by_name(self):
        def edit(tmp):
            _edit_json(tmp / 'reference' / 'shops.json',
                       lambda d: next(iter(d['shops'].values())).__setitem__('opening_hours', 9))
        fx = Fixture(edit)
        try:
            rc, log = fx.build()
            self.assertNotEqual(rc, 0)
            self.assertIn('shops shop: the key opening_hours', log)
            self.assertFalse((fx.app() / 'manifest.js').exists())
        finally:
            fx.close()

    def test_a_new_key_of_a_k_table_fails_by_name(self):
        def edit(tmp):
            _edit_json(tmp / 'data' / 'game' / 'live' / 'reputation.json',
                       lambda d: next(r for r in d['records'].values() if r['kind'] == 'ladder')
                       .__setitem__('decay', {'rate': 2}))
        fx = Fixture(edit)
        try:
            rc, log = fx.build()
            self.assertNotEqual(rc, 0)
            self.assertIn('reputation ladder: the key decay.rate', log)
        finally:
            fx.close()

    def test_a_removed_label_and_a_short_reason_are_faults(self):
        key = ('law', 'crime')
        old = list(D.DECL[key])
        try:
            D.DECL[key] = [l.replace('| Felony |', '|  |') for l in old]
            nodes = {'crime:x': ids.Node('crime', 'x', 'X', 'law', {'felony': True})}
            self.assertTrue(any('felony has no label' in f for f in D.census({'law': {}}, nodes)))
            D.DECL[key] = old + ['hide lifetime | too short']
            self.assertTrue(any('lifetime is hidden without a reason' in f for f in D.census({'law': {}}, nodes)))
            D.DECL[key] = [l for l in old if not l.startswith('felony')]
            self.assertTrue(any('the key felony is shown nowhere' in f for f in D.census({'law': {}}, nodes)))
        finally:
            D.DECL[key] = old

    def test_a_kind_with_no_declaration_is_a_fault(self):
        nodes = {'crime:x': ids.Node('crime', 'x', 'X', 'law', {})}
        old = D.DECL.pop(('law', 'crime'))
        try:
            self.assertTrue(any('no page is declared' in f for f in D.census({'law': {}}, nodes)))
        finally:
            D.DECL[('law', 'crime')] = old


class Units(unittest.TestCase):
    def test_numbers_american_and_never_zero(self):
        self.assertEqual(D.num(1200), '1,200')
        self.assertEqual(D.num(0.8), '0.8')
        self.assertEqual(D.num(2.0), '2')
        self.assertEqual(D.num(1234.5678), '1,234.57')
        self.assertEqual(D.num(0.0004), '0.0004')
        self.assertEqual(D.num(-0.25), '-0.25')
        self.assertEqual(D.num(True), 'Yes')
        self.assertIsNone(D.fmt(''))
        self.assertIsNone(D.fmt([]))

    def test_group_absent_and_null_inside(self):
        blk = {'b': 'stats', 'cap': 'S', 'groups': [{'label': 'A', 'items': [('a', 'Aa', 'm'), ('b', 'Bb', 's')]},
                                                     {'label': 'C', 'items': [('c', 'Cc', '')]}]}
        out = D.build_stats(blk, {'a': 0})
        self.assertEqual(out['groups'], [{'label': 'A', 'items': [['Aa', '0', 'm'], ['Bb', None, None]]}])
        self.assertIsNone(D.build_stats(blk, {}))

    def test_mission_placeholder(self):
        self.assertEqual(D.mission_title('Find ~mission(Location) now'), 'Find [Location] now')

    def test_base_and_finishes(self):
        doc = {'entries': {'e1': {'name': 'Set', 'pieces': [{'piece': 'helmet', 'records': ['h1', 'h1_red']},
                                                            {'piece': 'core', 'records': ['c1']}]}}}
        of, base = D.entries_index(doc)
        self.assertEqual(base, {'h1': True, 'h1_red': False, 'c1': True})
        name = {'gear:h1': 'Helmet', 'gear:h1_red': 'Helmet Red', 'gear:c1': 'Core'}
        node = ids.Node('gear', 'h1', 'Helmet', 'armor', {}, id_='h1')
        blocks = D.set_pieces('armor', node, D.Ctx(name, of))
        self.assertEqual(blocks[0]['rows'][0][1], [['l', 'gear:h1', 'Helmet']])
        self.assertEqual(blocks[1]['rows'], [[[['l', 'gear:h1_red', 'Helmet Red']]]])

    def test_new_value_gets_its_own_words_and_none_is_other(self):
        n = ids.Node('ship_item', 'x', 'X', 'ship_components', {'class': 'Warp core'})
        self.assertEqual(D.cat_id('ship_components', n), 'ship_components.warp_core')
        self.assertEqual(D.cat_words('ship_components', 'col', 'Warp core'), ('Warp core', 'Warp core'))
        n.data = {}
        self.assertEqual(D.cat_id('ship_components', n), 'ship_components.other')

    def test_a_value_no_list_words_still_reads_as_a_label(self):
        # T921: the Ships tab "power suit" was lower case
        self.assertEqual(D.cat_words('ships', 'col', 'power suit'), ('Power suits', 'Power suit'))
        self.assertEqual(D.cat_words('ships', 'col', 'hover bike'), ('Hover bike', 'Hover bike'))


class T921Words(unittest.TestCase):
    """T921: a search result's kind word, and the list's category cells worded as the category."""

    def test_kind_nouns(self):
        kn = D.kind_nouns(set(sections.TABLES))
        self.assertEqual(kn['bp'], 'Blueprint')
        self.assertEqual(kn['pool'], 'Blueprint pool')
        self.assertEqual(kn['ore'], 'ore')
        self.assertNotIn('gear', kn)           # five tables name it apart: the app shows the kind itself
        self.assertNotIn('ship_item', kn)
        self.assertNotIn('bp', D.kind_nouns({'ores'}))
        man = D.manifest_part({}, {}, {})
        self.assertIn('kind_nouns', man)

    def test_category_column_worded(self):
        nodes = {'bp:a': ids.Node('bp', 'a', 'A', 'blueprints', {'category': 'VehicleComponentS3'}),
                 'bp:b': ids.Node('bp', 'b', 'B', 'blueprints', {'category': 'FPSWeapons'}),
                 'bp:c': ids.Node('bp', 'c', 'C', 'blueprints', {'category': 'SomethingNew'}),
                 'pool:p': ids.Node('pool', 'p', 'P', 'blueprints', {'category': 'FPSWeapons'})}
        fl = D.facet_labels({'blueprints': {}}, nodes, {})
        self.assertEqual(fl['blueprints']['category'], {'FPSWeapons': 'Personal weapon',
                                                        'VehicleComponentS3': 'Ship component, size 3'})



class HeadingNoun(unittest.TestCase):
    """A contracts contract is a "Contract"; an older-system contract in mission_extras an "Older mission"."""

    def test_nouns(self):
        from scguide import display as D
        self.assertEqual(D.noun_of('contracts', 'contract'), 'contract')
        self.assertEqual(D.noun_of('mission_extras', 'contract'), 'Older mission')
        self.assertEqual(D.noun_of('contracts', 'set'), 'Mission set')
        self.assertEqual(D.noun_of('blueprints', 'pool'), 'Blueprint pool')

if __name__ == '__main__':
    unittest.main()
