"""Tests of SC Guide stage C3 part B (plan T854; R-C9): tools/scguide/changes_app.py, the Changes files the app
reads (T885's DATA.md section 7).

    python -B -m unittest discover -s tools -p "test_guide_changes_app.py"

Invented data only: C2's two fixture builds and store (tools/scguide_fixture/patch/), the compile fixture's
reused tables for the ids index (tools/scguide_fixture/compile/reference/), and tables made here. Every run
works in a temporary folder; nothing under guide/data/ or dashboard/ is read or written.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
from scguide import changes_app as A, compile as C, diff, display, relink, sections  # noqa: E402

FIX = TOOLS / 'scguide_fixture' / 'patch'
COMPILE_REF = TOOLS / 'scguide_fixture' / 'compile' / 'reference'
PUT = re.compile(r'SCG\.put\(("[^"]*"), JSON\.parse\((".*")\)\);\n\Z', re.S)
FOLDER = '9.9.100.1__9.9.200.2'
OLD, NEW = 'ship_item:exmp_gun_old', 'ship_item:exmp_gun_new'


def load(blob):
    m = PUT.match(blob.decode('ascii'))
    assert m, blob[:80]
    return json.loads(m.group(1)), json.loads(json.loads(m.group(2)))


def doc_of(out, name):
    return load(out[name])[1]


def joined(out, head):
    """{table: {list: [items]}}: every table's parts, concatenated in the chunk order changes.js names."""
    res = {}
    for t in head['tables']:
        res[t['table']] = {k: [] for k in A.LISTS}
        for i in t['chunks']:
            part = doc_of(out, 'changes.d%02d.js' % i)['tables'][t['table']]
            for k in A.LISTS:
                res[t['table']][k] += part[k]
    return res


def snapshot(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(Path(folder).rglob('*')) if p.is_file()}


def hand_diff(data, folder, tables, frm='prev', to='live', touches=None, renames=None):
    """Write a changes folder from {table: (old doc, new doc)}, as diff.write writes one."""
    diffs = [diff.diff_table(t, o, n) for t, (o, n) in tables.items()]
    summary = {'from': {'channel': frm, 'build': '1.0'}, 'to': {'channel': to, 'build': '2.0'},
               'tables': {d['table']: d['counts'] for d in diffs}, 'renames': renames or {}, 'touches': touches}
    files = {'%s.json' % d['table'].replace('/', '.'): diff.dump(d) for d in diffs}
    files['summary.json'] = diff.dump(summary)
    return diff.write(data, folder, files)


def records(n, prefix, value, name='Example Item %05d'):
    return {'records': {'%s_%05d' % (prefix, i): {'kind': 'ship_item', 'guid': 'g-%s-%d' % (prefix, i),
                                                   'name': name % i, 'stats': {'power': value, 'heat': value * 2}}
                        for i in range(n)}}


class FixtureBuilds(unittest.TestCase):
    """C2's two fixture builds diffed with its store, and the ids index of the live side's compile."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.data = Path(self.td.name) / 'data'
        for side in ('prev', 'live'):
            shutil.copytree(FIX / side, self.data / 'game' / side)
        shutil.copytree(FIX / 'user', self.data / 'user')
        self.make_diff()
        tables, files, missing = C.load_tables(self.data / 'game' / 'live', COMPILE_REF)
        # The fixture's ship weapons hold invented keys no build has (stats.heat, stats.spread, ports[]), so the
        # R-C8 census is left off for that table here; its field words still come from its declared labels (T892).
        with mock.patch.object(display, 'PENDING', display.PENDING | {'ship_weapons'}):
            self.index = C.compile_game(tables, files, missing, [], 'live')[3]

    def tearDown(self):
        self.td.cleanup()

    def make_diff(self, frm='prev', to='live'):
        folder, files, _s, _d = diff.make(self.data, frm, to, root=None,
                                          store_links=relink.store_links(self.data / 'user'))
        return diff.write(self.data, folder, files)

    def run_files(self, channel='live', index=None, cap=None):
        out, entry = A.files(self.data, channel, self.index if index is None else index, cap=cap)
        return out, entry, (doc_of(out, 'changes.js') if out else None)

    def test_the_four_lists(self):
        out, _entry, head = self.run_files()
        lists = joined(out, head)
        w = lists['ship_weapons']
        self.assertEqual(w['added'], [['ship_item:exmp_gun_twin2', 'Twin Gun'], ['ship_item:exmp_gun_delta', 'Delta Gun']])
        self.assertEqual(w['removed'], [[None, 'Gone Gun'], [None, 'Twin Gun']])
        # worded by display_items.py's labels where it declares the field (T892), else by the path
        self.assertEqual(w['renamed'], [[OLD, NEW, 'New Gun', 'Old Gun', [['Rounds or charges', '50', '60', '+20 %',
                                                                           'buff']]]])
        self.assertEqual(w['changed'], [['ship_item:exmp_gun_alpha', 'Alpha Gun', [
            ['stats.spread', '0', '2', '+2', 'up'],
            ['ports[optic].size', '1', '2', '+100 %', 'up'],
            ['Physical damage', '100', '120', '+20 %', 'buff'],
            ['stats.heat', '10', '12', '+20 %', 'up'],
            ['Fire rate, first mode (shots a minute)', '600', '540', '-10 %', 'nerf'],
            ['Energy damage', '(absent)', '5', None, None],
            ['Fire modes', '["Auto"]', '["Auto", "Burst"]', None, None]]]])
        self.assertEqual(lists['ship_specs']['changed'], [['ship:exmp_skiff', 'Example Skiff', [
            ['health', '1000', '900', '-10 %', 'nerf'], ['flight.scm_speed', '200', '210', '+5 %', 'buff'],
            ['loadout[hp_nose].item', 'exmp_gun_old', 'exmp_gun_new', None, None]]]])
        self.assertEqual(lists['loot']['added'], [['loot:exmp_crate', 'Example Crate']])

    def test_changes_js_and_the_manifest_entry(self):
        out, entry, head = self.run_files()
        self.assertEqual(entry, {'from': {'channel': 'prev', 'build': '9.9.100.1'},
                                 'to': {'channel': 'live', 'build': '9.9.200.2'},
                                 'files': ['changes.js', 'changes.d00.js']})
        self.assertEqual(list(out), entry['files'])
        self.assertEqual((head['from'], head['to'], head['renames']), (entry['from'], entry['to'], {OLD: NEW}))
        self.assertEqual(head['tables'], [
            {'table': 'ship_weapons', 'label': 'Ship weapons and tools', 'added': 2, 'removed': 2, 'renamed': 1,
             'changed': 1, 'chunks': [0]},
            {'table': 'ship_specs', 'label': 'Flight blades and paints', 'added': 0, 'removed': 0, 'renamed': 0,
             'changed': 1, 'chunks': [0]},
            {'table': 'loot', 'label': 'Loot tables', 'side': 'new', 'added': 1, 'removed': 0, 'renamed': 0,
             'changed': 0, 'chunks': [0]}])
        for name in out:
            self.assertTrue(A.OWN_FILE.match(name), name)
            self.assertEqual(load(out[name])[0], name[:-3])

    def test_counts_equal_the_lists_in_the_chunks_named(self):
        out, _entry, head = self.run_files(cap=700)
        self.assertGreater(len(out), 3)
        lists = joined(out, head)
        for t in head['tables']:
            self.assertEqual({k: t[k] for k in A.LISTS}, {k: len(lists[t['table']][k]) for k in A.LISTS})
        for name, blob in out.items():
            if name != 'changes.js':
                chunk = doc_of(out, name)
                for table in chunk['tables']:
                    self.assertIn(chunk['chunk'], [t for t in head['tables'] if t['table'] == table][0]['chunks'])

    def test_touches_worded_as_the_report(self):
        with mock.patch.object(A, 'declared_label', lambda *a: None):   # the report words fields by path (T892)
            _out, _entry, head = self.run_files()
        report = (self.data / 'changes' / FOLDER / 'report.md').read_text(encoding='utf-8').splitlines()
        by = {t['what'] + ' ' + t['name']: t for t in head['touches']}
        self.assertEqual(set(by), {'changed Example Skiff', 'renamed New Gun', 'changed Alpha Gun', 'removed Gone Gun'})
        for t in head['touches']:
            fields = t['lines'][1:] if t['what'] == 'renamed' else t['lines']
            for line in fields:
                self.assertIn('%s: %s' % (t['name'], line), report)
        self.assertEqual(len(by['changed Alpha Gun']['lines']), 7)
        self.assertEqual(by['renamed New Gun']['lines'][0], 'Old Gun (%s) -> New Gun (%s)' % (OLD, NEW))
        self.assertIn('renamed: ' + by['renamed New Gun']['lines'][0], report)
        self.assertEqual(by['renamed New Gun']['address'], NEW)            # the record as it is now: a link opens it
        self.assertEqual((by['removed Gone Gun']['address'], by['removed Gone Gun']['lines']), (None, []))
        self.assertEqual(by['removed Gone Gun']['yours'], ['state.json: ships[0].note'])
        self.assertEqual(by['changed Alpha Gun']['address'], 'ship_item:exmp_gun_alpha')

    def test_no_buff_or_nerf_that_the_diff_did_not_call(self):
        with mock.patch.object(A, 'declared_label', lambda *a: None):   # cells keyed by the diff's paths (T892)
            out, _entry, head = self.run_files()
        dirs = {}
        for t in ('ship_weapons', 'ship_specs'):
            d = json.loads((self.data / 'changes' / FOLDER / ('%s.json' % t)).read_text(encoding='utf-8'))
            for r in d['changed'] + d['renamed']:
                for c in r['fields']:
                    dirs[(t, c['field'])] = c.get('dir')
        for t, lists in joined(out, head).items():
            for row in lists['changed']:
                for cell in row[2]:
                    self.assertEqual(cell[4], dirs[(t, cell[0])], (t, cell))
        with mock.patch.object(diff, 'DIRECTIONS', []):
            self.make_diff()
        out, _entry, _head = self.run_files()
        for blob in out.values():
            self.assertNotIn(b'buff', blob)
            self.assertNotIn(b'nerf', blob)

    def test_two_runs_give_the_same_bytes_and_write_nothing(self):
        before = snapshot(self.data)
        out1 = self.run_files()[0]
        out2 = self.run_files()[0]
        self.assertEqual(out1, out2)
        self.assertEqual(snapshot(self.data), before)

    def test_an_address_only_where_this_build_holds_the_record(self):
        out, _entry, head = self.run_files()
        lists = joined(out, head)
        for t, ls in lists.items():
            for row in ls['added'] + ls['changed']:
                self.assertTrue(row[0] is None or row[0] in self.index, row)
            for row in ls['removed']:
                self.assertIsNone(row[0])
        index = {a: n for a, n in self.index.items() if a not in ('ship_item:exmp_gun_alpha', 'ship_item:exmp_gun_delta')}
        out, _entry, head = self.run_files(index=index)
        lists = joined(out, head)['ship_weapons']
        self.assertEqual(lists['added'][1], [None, 'Delta Gun'])
        self.assertEqual(lists['changed'][0][:2], [None, 'Alpha Gun'])
        self.assertIsNone([t for t in head['touches'] if t['name'] == 'Alpha Gun'][0]['address'])

    def test_field_words_from_the_declared_labels(self):
        def label(table, kind, path):
            return 'Fire rate' if (table, kind, path) == ('ship_weapons', 'ship_item', 'stats.fire_rate') else None
        with mock.patch.object(A, 'declared_label', label):
            out, _entry, head = self.run_files()
        cells = {c[0]: c for c in joined(out, head)['ship_weapons']['changed'][0][2]}
        self.assertEqual(cells['Fire rate'], ['Fire rate', '600', '540', '-10 %', 'nerf'])
        self.assertIn('stats.heat', cells)                                  # not declared: the path
        alpha = [t for t in head['touches'] if t['name'] == 'Alpha Gun'][0]
        self.assertIn('Fire rate 600 -> 540 (-10 %, nerf)', alpha['lines'])
        self.assertIn('stats.heat 10 -> 12 (+20 %, up)', alpha['lines'])
        self.assertEqual(A.field_label('ship_weapons', 'ship_item', 'stats.heat'), 'stats.heat')

    def test_null_with_no_diff(self):
        shutil.rmtree(self.data / 'changes')
        self.assertEqual(A.files(self.data, 'live', self.index), ({}, None))
        self.assertEqual(A.files(self.data, 'ptu', self.index), ({}, None))
        (self.data / 'changes').mkdir()
        self.assertEqual(A.files(self.data, 'live', self.index), ({}, None))

    def test_ptu_takes_the_live_to_ptu_diff_without_the_store(self):
        shutil.rmtree(self.data / 'changes')
        shutil.copytree(FIX / 'live', self.data / 'game' / 'ptu')
        shutil.rmtree(self.data / 'game' / 'live')
        shutil.copytree(FIX / 'prev', self.data / 'game' / 'live')
        self.make_diff('live', 'ptu')
        self.assertEqual(A.files(self.data, 'live', self.index), ({}, None))     # no diff ends in live
        out, entry, head = self.run_files('ptu')
        self.assertEqual((entry['from']['channel'], entry['to']['channel']), ('live', 'ptu'))
        self.assertIsNone(head['touches'])
        self.assertEqual(head['renames'], {})
        self.assertEqual(joined(out, head)['ship_weapons']['renamed'][0][:2], [OLD, NEW])
        with self.assertRaises(C.BuildError):
            A.files(self.data, 'prev', self.index)

    def test_no_store_gives_null_touches(self):
        shutil.rmtree(self.data / 'user')
        self.make_diff()
        self.assertIsNone(self.run_files()[2]['touches'])

    def test_the_newest_diff_wins(self):
        other = hand_diff(self.data, '0.1__0.2', {'ship_weapons': (records(1, 'a', 1), records(1, 'a', 2))})
        mine = self.data / 'changes' / FOLDER
        os.utime(other / 'summary.json', (1_000_000, 1_000_000))
        self.assertEqual(self.run_files()[1]['to']['build'], '9.9.200.2')
        os.utime(mine / 'summary.json', (900_000, 900_000))
        self.assertEqual(self.run_files()[1]['to']['build'], '2.0')
        ptu = hand_diff(self.data, '0.1__0.2__live_ptu', {'loot': ({}, {})}, frm='live', to='ptu')
        older = hand_diff(self.data, '0.0__0.2__live_ptu', {'ship_specs': ({}, {})}, frm='live', to='ptu')
        os.utime(ptu / 'summary.json', (2_000_000, 2_000_000))
        os.utime(older / 'summary.json', (1_000_000, 1_000_000))
        self.assertEqual([t['table'] for t in self.run_files('ptu')[2]['tables']], ['loot'])
        self.assertEqual(self.run_files()[1]['to']['build'], '2.0')     # a ptu diff never ends in live
        # a newer diff that ends in live, or one from prev to ptu, is never the ptu channel's
        os.utime(mine / 'summary.json', (3_000_000, 3_000_000))
        prev_ptu = hand_diff(self.data, '0.3__0.4__prev_ptu', {'ship_weapons': ({}, {})}, frm='prev', to='ptu')
        os.utime(prev_ptu / 'summary.json', (4_000_000, 4_000_000))
        self.assertEqual([t['table'] for t in self.run_files('ptu')[2]['tables']], ['loot'])

    def test_a_ptu_diff_never_carries_renames(self):
        hand_diff(self.data, '0.1__0.2__live_ptu', {'loot': ({}, {})}, frm='live', to='ptu',
                  renames={'ship_item:exmp_a': 'ship_item:exmp_b'}, touches=[])
        head = self.run_files('ptu')[2]
        self.assertEqual((head['renames'], head['touches']), ({}, None))

    def test_a_file_over_the_limit_fails(self):
        with mock.patch.object(C, 'MAX_FILE', 1_000):
            with self.assertRaisesRegex(C.BuildError, r'changes\.js is \d+ bytes, over 1000 \(R-C5\)'):
                A.files(self.data, 'live', self.index)

    def test_a_broken_folder_fails_the_build(self):
        (self.data / 'changes' / FOLDER / 'loot.json').unlink()
        with self.assertRaisesRegex(C.BuildError, 'loot.json'):
            A.files(self.data, 'live', self.index)
        self.make_diff()
        p = self.data / 'changes' / FOLDER / 'loot.json'
        d = json.loads(p.read_text(encoding='utf-8'))
        d['added'] = []
        p.write_text(json.dumps(d), encoding='utf-8')
        with self.assertRaisesRegex(C.BuildError, 'counts'):
            A.files(self.data, 'live', self.index)

    def test_a_table_named_changes_fails(self):
        with mock.patch.dict(sections.TABLES, {'changes': sections.TABLES['loot']}):
            with self.assertRaisesRegex(C.BuildError, 'changes'):
                A.files(self.data, 'live', self.index)


class Chunks(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.data = Path(self.td.name) / 'data'

    def tearDown(self):
        self.td.cleanup()

    def test_a_table_split_across_chunks_under_one_name(self):
        name = 'Exämple "Quoted" \\ Item – %05d'      # escapes and non-ASCII, counted exactly
        hand_diff(self.data, '1.0__2.0', {'ship_weapons': (records(40, 'w', 1, name), records(40, 'w', 2, name)),
                                          'ship_components': ({}, records(30, 'c', 1, name))})
        index = {'ship_item:w_%05d' % i: name % i for i in range(40)}
        out, entry = A.files(self.data, 'live', index, cap=2_000)
        head = doc_of(out, 'changes.js')
        self.assertEqual(list(out), entry['files'])
        self.assertGreater(len(out), 4)
        for k, blob in out.items():
            if k != 'changes.js':
                self.assertLessEqual(len(blob), 2_000, k)
        tabs = {t['table']: t for t in head['tables']}
        self.assertEqual([t['table'] for t in head['tables']], ['ship_components', 'ship_weapons'])  # sections order
        self.assertGreater(len(tabs['ship_weapons']['chunks']), 1)
        lists = joined(out, head)
        self.assertEqual([r[0] for r in lists['ship_weapons']['changed']],
                         sorted('ship_item:w_%05d' % i for i in range(40)))
        self.assertEqual(lists['ship_weapons']['changed'][0][1], name % 0)
        self.assertEqual(lists['ship_components']['added'][3], [None, name % 3])    # not in the index
        self.assertEqual(tabs['ship_components']['added'], 30)
        seen = [doc_of(out, k)['chunk'] for k in out if k != 'changes.js']
        self.assertEqual(seen, list(range(len(out) - 1)))

    def test_a_big_diff_stays_under_the_limit(self):
        n = 9_000
        hand_diff(self.data, '1.0__2.0', {'ship_weapons': (records(n, 'w', 1, 'Example Long Named Item %05d ' + 'x' * 120),
                                                           records(n, 'w', 2, 'Example Long Named Item %05d ' + 'x' * 120))})
        out, _entry = A.files(self.data, 'live', {})
        head = doc_of(out, 'changes.js')
        self.assertGreaterEqual(len(out), 3)
        for k, blob in out.items():
            self.assertLessEqual(len(blob), C.CHUNK_LIMIT, k)
        self.assertEqual(head['tables'][0]['chunks'], list(range(len(out) - 1)))
        self.assertEqual(len(joined(out, head)['ship_weapons']['changed']), n)

    def test_changed_records_largest_change_first_as_in_the_report(self):
        old = {'records': {k: {'kind': 'ship_item', 'guid': 'g' + k, 'name': n, 'stats': {'power': 100}}
                           for k, n in (('a_small', 'Zed Small'), ('b_big', 'Able Big'), ('c_mid', 'Mid'))}}
        new = json.loads(json.dumps(old))
        for k, v in (('a_small', 101), ('b_big', 300), ('c_mid', 150)):
            new['records'][k]['stats']['power'] = v
        hand_diff(self.data, '1.0__2.0', {'ship_weapons': (old, new)})
        out, _entry = A.files(self.data, 'live', {})
        rows = joined(out, doc_of(out, 'changes.js'))['ship_weapons']['changed']
        self.assertEqual([r[1] for r in rows], ['Able Big', 'Mid', 'Zed Small'])
        self.assertEqual([r[2][0][3] for r in rows], ['+200 %', '+50 %', '+1 %'])

    def test_an_item_too_big_for_a_chunk_fails_naming_it(self):
        hand_diff(self.data, '1.0__2.0', {'ship_weapons': (records(2, 'w', 1), records(2, 'w', 2))})
        with self.assertRaisesRegex(C.BuildError, r'ship_weapons \(changed\).*R-C5'):
            A.files(self.data, 'live', {}, cap=150)

    def test_dashboard_tables_listed_under_the_apps_names(self):
        brief = lambda v: {'families': {'fam_a': {'name': 'Family A', 'pay': v}}}             # noqa: E731
        contract = lambda v: {'contracts': {'c_one': {'title': 'Haul <EM4>Crates</EM4>', 'pay': v}}}  # noqa: E731
        hand_diff(self.data, '1.0__2.0', {'dashboard/briefs': (brief(1), brief(2)),
                                          'dashboard/contracts': (contract(1), contract(3)),
                                          'dashboard/crafting': ({'ores': {'o': {'n': 1}}}, {'ores': {'o': {'n': 2}}}),
                                          'loot': ({}, {})})
        out, _entry = A.files(self.data, 'live', {})
        head = doc_of(out, 'changes.js')
        self.assertEqual([(t['table'], t['label'], t['changed']) for t in head['tables']],
                         [('contracts', sections.TABLES['contracts']['label'], 2), ('loot', 'Loot tables', 0),
                          ('dashboard/crafting', 'dashboard/crafting', 1)])
        self.assertEqual(head['tables'][1]['chunks'], [])
        changed = joined(out, head)['contracts']['changed']
        # the two tables' lists one after the other, in the diff's order; the game's markup cleaned
        self.assertEqual([r[:2] for r in changed], [[None, 'Family A'], [None, 'Haul Crates']])
        out, _entry = A.files(self.data, 'live', {'contract:c_one': 'Haul crates (the build)'})
        changed = joined(out, doc_of(out, 'changes.js'))['contracts']['changed']
        self.assertEqual(changed[1][:2], ['contract:c_one', 'Haul crates (the build)'])   # the build's own name

    def test_own_file(self):
        for good in ('changes.js', 'changes.d00.js', 'changes.d1234.js'):
            self.assertTrue(A.OWN_FILE.match(good), good)
        for bad in ('changes.rows.js', 'changes.d0.js', 'xchanges.js', 'changes.json', 'search.js'):
            self.assertFalse(A.OWN_FILE.match(bad), bad)



class DeclaredLabelsConnected(unittest.TestCase):
    """declared_label() reads part A's declarations: every stats figure of every declared page is found."""

    def test_every_declared_figure_has_its_label(self):
        from scguide import display
        from scguide import changes_app as CA
        seen = 0
        for (table, kind) in sorted(display.DECL):
            blocks, _s, _c, _h, head = display.parse(table, kind)
            for blk in blocks:
                for grp in blk.get('groups', ()):
                    for ip, label, unit in grp['items']:
                        if not label:
                            continue
                        want = '%s (%s)' % (label, unit) if unit else label
                        self.assertEqual(CA.declared_label(table, kind, ip), want, (table, kind, ip))
                        seen += 1
        self.assertGreater(seen, 10)

    def test_an_undeclared_path_is_its_own_words(self):
        from scguide import changes_app as CA
        self.assertIsNone(CA.declared_label('no_such_table', None, 'stats.x'))
        self.assertEqual(CA.field_label('no_such_table', None, 'stats.x'), 'stats.x')

if __name__ == '__main__':
    unittest.main()
