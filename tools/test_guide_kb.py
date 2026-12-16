"""Tests of SC Guide's game-table frame (plan T854, stage K1): tools/guide.py `kb build` and `status`,
tools/scguide/kb/common.py and the `blueprints` table, on the invented records of tools/scguide_fixture/.

Run from the project root:  python -m unittest discover -s tools -p "test_guide_kb.py"
Nothing here reads Data.p4k or the real guide/data/: every run writes into a temporary folder.
The runs on the whole fixture folder (every stage's file merged) are the one check that all stages' files merge and
build together, so they assert no total of any stage's records; `BlueprintsTable` counts K1's own file alone
(tools/guide_test_support.py, whose docstring has the rule for every stage).
"""
import ast
import builtins
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import guide                                   # noqa: E402
import guide_catalog as gc                  # noqa: E402
from scguide.kb import common, blueprints      # noqa: E402
from guide_test_support import stage_fixture, stage_source, REFERENCE   # noqa: E402  (K1's own records alone)

FIX = HERE / 'scguide_fixture'
NO_GAME = ['System', 'explorer.exe', 'python.exe']


def run(argv, names=NO_GAME, extractors=None):
    """(exit code, printed text) of guide.main in this process."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = guide.main(argv, names=names, extractors=extractors)
    return code, out.getvalue()


def fake_module(name, fn, decl=None):
    m = types.ModuleType('scguide.kb.' + name)
    m.__file__ = str(HERE / 'scguide' / 'kb' / 'common.py')
    m.TABLES = {name: fn}
    m.DECL = {name: decl or {'section': 'test', 'kinds': {'thing': 'records'}, 'reads': []}}
    return m


def good_records(ctx):
    """A small new-shape table that passes every rule."""
    census = common.Census()
    census.db('Thing', 2)
    census.keep('Thing')
    census.leave_out('Thing', 'no_name')
    return {'_meta': {'census': census.as_meta(), 'fields': {'stats.mass': 'mass in kg'}},
            'records': {'thing_a': {'id': 'thing_a', 'guid': '00000000-0000-0000-0000-0000000000a1',
                                    'kind': 'thing', 'name': 'Thing A', 'stats': {'mass': 3},
                                    'src': {'record': 'Thing.Thing_A', 'file': 'libs/x/thing_a.xml'}}}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_kb_'))
        self.data = self.tmp / 'data'
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def table(self, name='blueprints', channel='live'):
        return self.data / 'game' / channel / ('%s.json' % name)

    def kb(self, *extra, names=NO_GAME, extractors=None):
        return run(['kb', 'build', '--fixture', str(FIX), '--data', str(self.data)] + list(extra),
                   names=names, extractors=extractors)


class GameGuard(Base):
    """R-K8: with StarCitizen.exe running, kb build exits 3 before anything is opened or written."""

    def test_running_game_exits_3_before_the_source_is_opened(self):
        opened = []
        with mock.patch.object(guide, 'open_source', side_effect=lambda a: opened.append(a)), \
                mock.patch.object(gc, 'GameSource', side_effect=AssertionError('archive opened')):
            for names in (['System', 'StarCitizen.exe'], ['starcitizen.EXE']):
                for extra in ((), ('--check',)):
                    code, text = self.kb(*extra, names=names)
                    self.assertEqual(code, 3, text)
                    self.assertIn('Star Citizen is running', text)
        self.assertEqual(opened, [])
        self.assertFalse(self.data.exists(), 'nothing may be written, not even the lock')

    def test_unreadable_process_list_refuses_too(self):
        with mock.patch.object(common, 'process_names', return_value=None):
            code, text = self.kb(names=None)
        self.assertEqual(code, 3, text)
        self.assertIn('could not be read', text)

    def test_no_game_runs(self):
        code, text = self.kb()
        self.assertEqual(code, 0, text)
        self.assertTrue(self.table().exists())

    def test_game_running_reads_names(self):
        self.assertTrue(common.game_running(['a.exe', 'StarCitizen.exe']))
        self.assertFalse(common.game_running(['a.exe', 'StarCitizen_Launcher.exe']))


class NoArchive(Base):
    """R-K1: nothing under tools/scguide/ opens Data.p4k; kb build on the fixture and status never do."""
    FORBIDDEN_IMPORTS = {'build_reference', 'gamedata', 'zipfile', 'zstandard', 'mmap'}
    # the store writes and reads its own history zips (plan 4.5, stage J1): zipfile there is the store's,
    # never the game's archive; every other rule of this test still holds for user.py
    ALLOWED = {('scguide/user.py', 'zipfile')}

    def test_no_file_under_scguide_reaches_the_archive(self):
        files = sorted((HERE / 'scguide').rglob('*.py'))
        self.assertTrue(files)
        for p in files:
            tree = ast.parse(p.read_text(encoding='utf-8'))
            docs = {id(n.body[0].value) for n in ast.walk(tree)
                    if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body
                    and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
            for n in ast.walk(tree):
                where = '%s line %s' % (p.relative_to(HERE), getattr(n, 'lineno', '?'))
                rel = p.relative_to(HERE).as_posix()
                if isinstance(n, ast.Import):
                    for a in n.names:
                        top = a.name.split('.')[0]
                        if (rel, top) not in self.ALLOWED:
                            self.assertNotIn(top, self.FORBIDDEN_IMPORTS, where)
                if isinstance(n, ast.ImportFrom) and n.module and (rel, n.module.split('.')[0]) not in self.ALLOWED:
                    self.assertNotIn(n.module.split('.')[0], self.FORBIDDEN_IMPORTS, where)
                if isinstance(n, ast.Attribute):
                    self.assertNotIn(n.attr, ('GameSource', 'default_p4k', 'open_source'), where)
                if isinstance(n, ast.Name):
                    self.assertNotIn(n.id, ('GameSource',), where)
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
                    self.assertNotRegex(n.value.lower(), r'p4k|game2\.dcb', where)

    def trace_opens(self):
        seen = []
        real_open, real_io, real_os = builtins.open, io.open, os.open

        def b_open(f, *a, **k):
            seen.append(str(f))
            return real_open(f, *a, **k)

        def o_open(f, *a, **k):
            seen.append(str(f))
            return real_os(f, *a, **k)
        return seen, mock.patch.multiple(builtins, open=b_open), mock.patch.object(io, 'open', b_open), \
            mock.patch.object(os, 'open', o_open)

    def test_build_on_fixture_and_status_open_no_archive(self):
        live = self.tmp / 'LIVE'
        live.mkdir()
        (live / 'Data.p4k').write_bytes(b'not an archive')
        (live / 'build_manifest.id').write_text(json.dumps({'Data': {'Version': '0.0.1.1', 'Branch': 'fixture',
                                                                     'RequestedP4ChangeNum': '1'}}), encoding='utf-8')
        seen, p1, p2, p3 = self.trace_opens()
        with mock.patch.object(gc, 'GameSource', side_effect=AssertionError('archive opened')), p1, p2, p3:
            code, text = self.kb()
            self.assertEqual(code, 0, text)
            code, text = run(['status', '--data', str(self.data), '--p4k', str(live / 'Data.p4k')])
            self.assertEqual(code, 0, text)
        self.assertTrue(seen)
        self.assertFalse([s for s in seen if s.lower().endswith('.p4k')], seen)


class SameBytes(Base):
    """R-K3: two runs give the same bytes; --check exits 0 then, and 1 when a table would change."""

    def test_two_runs_same_bytes_and_check(self):
        self.assertEqual(self.kb()[0], 0)
        first = self.table().read_bytes()
        code, text = self.kb()
        self.assertEqual(code, 0, text)
        self.assertIn('unchanged', text)
        self.assertEqual(self.table().read_bytes(), first)
        code, text = self.kb('--check')
        self.assertEqual(code, 0, text)
        self.assertIn('every table is current', text)

    def test_generated_kept_when_nothing_else_moved(self):
        self.kb()
        doc = json.loads(self.table().read_text(encoding='utf-8'))
        doc['_meta']['generated'] = '2000-01-02'
        self.table().write_text(common.dump(doc), encoding='utf-8')
        before = self.table().read_bytes()
        code, text = self.kb()
        self.assertEqual((code, self.table().read_bytes()), (0, before), text)
        self.assertEqual(self.kb('--check')[0], 0)

    def test_check_answers_1_and_writes_nothing(self):
        code, text = self.kb('--check')
        self.assertEqual(code, 1, text)
        self.assertFalse(self.table().exists(), 'a --check run writes nothing')
        self.kb()
        doc = json.loads(self.table().read_text(encoding='utf-8'))
        doc['pools'].popitem()
        self.table().write_text(common.dump(doc), encoding='utf-8')
        stale = self.table().read_bytes()
        code, text = self.kb('--check')
        self.assertEqual(code, 1, text)
        self.assertIn('would change: blueprints', text)
        self.assertEqual(self.table().read_bytes(), stale)

    def test_check_takes_no_lock_and_build_leaves_none(self):
        self.kb()
        self.assertFalse((self.data / common.LOCK_NAME).exists())


class OneFailure(Base):
    """R-K9: one extractor's failure leaves its old table, lets the others be written, exits non-zero
    naming the table, the record and the field."""

    def mods(self, failing):
        bp = types.ModuleType('scguide.kb.blueprints')
        bp.__file__, bp.TABLES, bp.DECL = blueprints.__file__, blueprints.TABLES, blueprints.DECL
        bp.GENERATOR_EXTRA = blueprints.GENERATOR_EXTRA
        return [('broken', failing), ('blueprints', bp)]

    def old_file(self, name):
        p = self.table(name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'{"_meta": {"table": "old"}}\n')
        return p.read_bytes()

    def test_shape_error_names_table_record_and_field(self):
        def boom(ctx):
            raise common.ShapeError('EntityClassDefinition.Thing_A', 'Components[2].SCItemPowerPlant.power',
                                    'a struct this extractor does not know')
        old = self.old_file('broken')
        code, text = self.kb(extractors=self.mods(fake_module('broken', boom)))
        self.assertEqual(code, 2, text)
        self.assertIn('broken: FAILED', text)
        self.assertIn('EntityClassDefinition.Thing_A', text)
        self.assertIn('Components[2].SCItemPowerPlant.power', text)
        self.assertEqual(self.table('broken').read_bytes(), old)
        self.assertTrue(self.table('blueprints').exists(), 'the other table is still written')

    def test_any_extractor_fault_spares_the_others(self):
        def boom(ctx):
            return {}['missing']
        old = self.old_file('broken')
        code, text = self.kb(extractors=self.mods(fake_module('broken', boom)))
        self.assertEqual(code, 2, text)
        self.assertIn('KeyError', text)
        self.assertEqual(self.table('broken').read_bytes(), old)
        self.assertTrue(self.table('blueprints').exists())

    def test_census_that_does_not_add_up_is_not_written(self):
        def short_count(ctx):
            doc = good_records(ctx)
            doc['_meta']['census']['Thing']['db'] = 3
            return doc
        old = self.old_file('broken')
        code, text = self.kb(extractors=self.mods(fake_module('broken', short_count)))
        self.assertEqual(code, 2, text)
        self.assertIn('Thing: 3 in the database, 2 accounted for', text)
        self.assertEqual(self.table('broken').read_bytes(), old)

    def test_a_good_new_table_is_written(self):
        code, text = self.kb(extractors=self.mods(fake_module('broken', good_records)))
        self.assertEqual(code, 0, text)
        meta = json.loads(self.table('broken').read_text(encoding='utf-8'))['_meta']
        self.assertEqual(list(meta)[:7], ['table', 'schema', 'channel', 'build', 'generated', 'generator', 'census'])
        self.assertEqual(meta['longest']['name'], 7)
        self.assertIn('src.file', meta['fields'])

    def test_two_tables_claiming_one_address(self):
        mods = [('first', fake_module('first', good_records)), ('second', fake_module('second', good_records))]
        old = self.old_file('second')
        code, text = self.kb(extractors=mods)
        self.assertEqual(code, 2, text)
        self.assertIn('also in table first', text)
        self.assertIn('thing:thing_a', text)
        self.assertEqual(self.table('second').read_bytes(), old)
        self.assertTrue(self.table('first').exists())


class Rules(unittest.TestCase):
    """The census (R-K2), the record rules (R-K4 to R-K6), ids and text, as the writer applies them."""

    def test_census(self):
        c = common.Census()
        c.db('Shield', 5)
        c.keep('Shield', 3)
        c.leave_out('Shield', 'template')
        self.assertEqual(common.census_problems(c.as_meta()), ['Shield: 5 in the database, 4 accounted for '
                                                              '(kept 3, left out 1): 1 unaccounted'])
        c.leave_out('Shield', 'no_name')
        self.assertEqual(common.census_problems(c.as_meta()), [])
        with self.assertRaises(common.CensusError):
            c.leave_out('Shield', 'looked_odd')
        self.assertTrue(common.census_problems({'X': {'db': 1, 'kept': 0, 'left_out': {'made_up': 1}}}))
        self.assertEqual(common.census_problems({}), ['no census'])

    def test_record_rules(self):
        base = common.finish(good_records(None), 'things', 'live', {'version': '1'}, 'sha256:x')
        self.assertEqual(common.record_problems('things', base), [])
        cases = {
            'no guid': lambda r: r.pop('guid'),
            'no src.file': lambda r: r['src'].pop('file'),
            'placeholder': lambda r: r.update(name='<= PLACEHOLDER =>'),
            'null': lambda r: r['stats'].update(mass=None),
            'empty': lambda r: r.update(maker=''),
            'R-K6': lambda r: r['stats'].update(heat=5),
            'is keyed apart': lambda r: r.update(id='thing_b'),
        }
        for want, change in cases.items():
            doc = json.loads(json.dumps(base))
            change(doc['records']['thing_a'])
            lines = common.record_problems('things', doc)
            self.assertTrue(lines, want)
            if want in ('placeholder', 'R-K6', 'is keyed apart'):
                self.assertIn(want, ' '.join(lines))
        doc = json.loads(json.dumps(base))
        doc['records']['thing_a']['ports'] = {'hardpoint_left': 'x'}
        self.assertTrue(common.record_problems('things', doc))
        doc['_meta']['fields']['ports.*'] = 'the item on each port, by port name'
        self.assertEqual(common.record_problems('things', doc), [])

    def test_ids_and_text(self):
        self.assertEqual(common.make_id('EntityClassDefinition.POWR_Exmp_S01-Sample.2'), 'powr_exmp_s01_sample_2')
        # frozen at the cutover (2026-12-15) from the retired page tool's own text cleaner on the same samples
        for s, want in (('Flight Suit Mirai\\n', 'Flight Suit Mirai'), ('  Two  spaces\\nand a break ', 'Two spaces and a break'),
                        ('Plain', 'Plain'), ('', ''), (None, None), (5, 5)):
            self.assertEqual(common.clean_text(s), want, repr(s))
        self.assertEqual(common.clean_text('<EM4>Note:</EM4> keep <= this =>'), 'Note: keep <= this =>')
        # a removed tag adds no space before closing punctuation (T879), and still keeps words apart
        for s, want in (('for <EM4>testing</EM4>.', 'for testing.'),
                        ('<EM4>Note</EM4>: text', 'Note: text'),
                        ('a <EM4>b</EM4>, c; <EM4>d</EM4>; e', 'a b, c; d; e'),
                        ('see <EM4>this</EM4></EM1>?', 'see this?'),
                        ('<EM4>Go</EM4>! and <EM4>stop</EM4>)', 'Go! and stop)'),
                        ('a\\n<EM4>b</EM4>.', 'a b.'),
                        ('word<EM4>Bold</EM4>word', 'word Bold word'),
                        ('odd <EM4>x</EM4> .', 'odd x .')):
            self.assertEqual(common.clean_text(s), want, repr(s))
        src = types.SimpleNamespace(label=lambda k: {'@a': 'A <EM4>name</EM4>', '@b': '<= PLACEHOLDER =>',
                                                     '@c': ''}.get(k, ''))
        self.assertEqual(common.name_of(src, '@a'), 'A name')
        self.assertIsNone(common.name_of(src, '@b'))
        self.assertIsNone(common.name_of(src, '@c'))
        self.assertIsNone(common.name_of(src, None))


    def test_one_placeholder_rule(self):
        """T879: the game's test and placeholder texts are one rule in common.py, which every extractor uses:
        no other module carries a copy, and the item rules that had none leave such a name out."""
        for s in ('TEST STRING NAME', 'Test String Name', '<= PLACEHOLDER =>', '<=PLACEHOLDER=>'):
            self.assertTrue(common.placeholder_name(s), s)
        for s in ('Test Pilot Jacket', 'TEST STRINGS', 'A <= B', '', None):
            self.assertFalse(common.placeholder_name(s), repr(s))
        labels = {'@t': 'TEST STRING NAME', '@p': '<= PLACEHOLDER =>', '@n': 'Named'}
        src = types.SimpleNamespace(label=lambda k: labels.get(k.lower(), '') if k else '')
        self.assertEqual(common.name_and_reason(src, '@t'), (None, 'placeholder'))
        self.assertEqual(common.name_and_reason(src, '@LOC_PLACEHOLDER'), (None, 'placeholder'))
        self.assertEqual(common.name_and_reason(src, '@p'), (None, 'no_name'))
        self.assertEqual(common.name_and_reason(src, '@n'), ('Named', None))
        from scguide.kb import tools, fps_weapons, ship_items
        rec = {'name': 'EntityClassDefinition.thing_01', 'file': 'x/thing.xml'}
        ad = {'Type': 'WeaponPersonal', 'SubType': 'Medium', 'Localization': {'Name': '@t'}}
        self.assertEqual(tools.name_and_reason(src, rec, ad), (None, 'placeholder'))
        self.assertEqual(fps_weapons.reason_for(rec, ad, 'TEST STRING NAME'), 'placeholder')
        self.assertEqual(ship_items.left_out_reason(src, rec, dict(ad, Type='Shield')), 'placeholder')
        self.assertEqual(tools.name_and_reason(src, rec, dict(ad, Localization={'Name': '@n'})), ('Named', None))
        # no copy of the rule outside common.py: no string constant (docstrings aside) holds either text
        copies = []
        for p in sorted((HERE / 'scguide' / 'kb').glob('*.py')):
            if p.name == 'common.py':
                continue
            tree = ast.parse(p.read_text(encoding='utf-8'))
            docs = {id(n.body[0].value) for n in ast.walk(tree)
                    if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                    and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
            for n in ast.walk(tree):
                if (isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
                        and ('TEST STRING' in n.value.upper() or '@loc_placeholder' in n.value.lower())):
                    copies.append('%s:%d' % (p.name, n.lineno))
        self.assertEqual(copies, [])


class ItemIndexOnce(unittest.TestCase):
    """T879: every extractor takes the EntityClassDefinition records' AttachDef from one index per run
    (common.Context.items): on the whole fixture, every table built through one Context reads each entity
    exactly once at the index's depth, and the index gives what the extractors' own scans gave."""

    def test_every_table_one_pass(self):
        src = guide.open_fixture(FIX)
        calls = {}
        real = src.record

        def counting(rec, depth=12):
            name = rec['name'] if isinstance(rec, dict) else rec
            if src.by_name.get(name, {}).get('struct') == common.ENTITY and depth == common.ITEM_DEPTH:
                calls[name] = calls.get(name, 0) + 1
            return real(rec, depth)
        src.record = counting
        ctx = common.Context(src, 'live', FIX / 'reference')
        built = []
        for table, _mod, fn in guide.table_list(guide.discover()):
            fn(ctx)
            built.append(table)
        self.assertIn('armor', built)
        entities = [r['name'] for r in src.records if r['struct'] == common.ENTITY]
        self.assertTrue(entities)
        self.assertEqual({n: c for n, c in calls.items() if c != 1}, {})
        self.assertEqual(sorted(calls), sorted(entities))

    def test_index_fields(self):
        src = guide.open_fixture(FIX)
        idx = common.Context(src, 'live', FIX / 'reference').items()
        self.assertEqual([it.rec['name'] for it in idx.all],
                         [r['name'] for r in src.records if r['struct'] == common.ENTITY])
        for it in idx.all:
            data = src.record(it.rec, common.ITEM_DEPTH)
            ads = [c.get('AttachDef') for c in data.get('Components') or []
                   if isinstance(c, dict) and c.get('_type') == 'SAttachableComponentParams']
            self.assertEqual(it.ad, ads[0] if ads and isinstance(ads[0], dict) else None, it.rec['name'])
            self.assertEqual((it.type, it.sub), ((it.ad or {}).get('Type'), (it.ad or {}).get('SubType')))
            self.assertEqual(it.tags, data.get('tags') or [])
            self.assertIs(idx.by_name[it.rec['name']], it)
        self.assertTrue(any(it.ammo for it in idx.all))
        self.assertEqual(idx.of_types(lambda t: t == 'WeaponPersonal'), idx.by_type('WeaponPersonal'))


class Lock(Base):
    """Two writing runs at once: the second waits, then exits 4; a dead holder's lock is taken over."""

    def test_held_lock_exits_4(self):
        self.data.mkdir(parents=True)
        (self.data / common.LOCK_NAME).write_text('%d\n' % os.getpid(), encoding='ascii')
        code, text = self.kb('--lock-wait', '0.3')
        self.assertEqual(code, 4, text)
        self.assertFalse(self.table().exists())

    def test_dead_holder_is_taken_over_and_released(self):
        ids = gc.process_ids() or set()
        dead = next(p for p in range(4000000, 4100000, 4) if p not in ids)
        self.data.mkdir(parents=True)
        (self.data / common.LOCK_NAME).write_text('%d\n' % dead, encoding='ascii')
        with mock.patch.object(gc, 'pid_running', side_effect=lambda pid, ids=None: pid == os.getpid()):
            code, text = self.kb('--lock-wait', '0.3')
        self.assertEqual(code, 0, text)
        self.assertFalse((self.data / common.LOCK_NAME).exists())

    def test_lock_object(self):
        with common.Lock(self.data, wait=0.2) as held:
            self.assertEqual(held.holder(), os.getpid())
            with self.assertRaises(common.LockBusy):
                with common.Lock(self.data, wait=0.2):
                    pass
        self.assertFalse((self.data / common.LOCK_NAME).exists())


class BlueprintsTable(Base):
    """The `blueprints` table is the catalog Builder makes on the same source, with no SCMDB extract. Its counts
    are of K1's own fixture file alone (tools/guide_test_support.py), so another stage's file cannot move them."""

    def stage_kb(self, *extra):
        fix = self.tmp / 'stage'
        if not fix.exists():
            stage_fixture('blueprints', fix)
        return run(['kb', 'build', '--fixture', str(fix), '--data', str(self.data), '--only', 'blueprints'] + list(extra))

    def test_equals_the_catalog_builder(self):
        self.assertEqual(self.stage_kb()[0], 0)
        doc = json.loads(self.table().read_text(encoding='utf-8'))
        src = stage_source('blueprints')
        ores = json.loads((REFERENCE / 'ores.json').read_text(encoding='utf-8'))['ores']
        want = gc.Builder(src, ores, {}).build()
        for k in want:
            if k != '_meta':
                self.assertEqual(doc[k], json.loads(json.dumps(want[k])), k)
        self.assertEqual(doc['_meta']['counts'], want['_meta']['counts'])
        self.assertEqual(doc['_meta']['build'], {'version': '0.0.1.1', 'change': '1', 'branch': 'fixture'})
        self.assertEqual(doc['_meta']['census']['CraftingBlueprintRecord'], {'db': 32, 'kept': 32, 'left_out': {}})
        self.assertEqual(doc['_meta']['generator'], common.module_generator(blueprints))
        self.assertTrue(doc['_meta']['generator'].startswith('sha256:'))

    def test_a_dropped_blueprint_fails_the_census(self):
        real = gc.Builder.build

        def drop_one(self):
            d = real(self)
            d['blueprints'].pop(sorted(d['blueprints'])[0])
            return d
        with mock.patch.object(gc.Builder, 'build', drop_one):
            code, text = self.stage_kb()
        self.assertEqual(code, 2, text)
        self.assertIn('CraftingBlueprintRecord: 32 in the database, 31 accounted for', text)
        self.assertFalse(self.table().exists())

    def test_discovered_by_listing_the_folder(self):
        mods = guide.discover()
        names = [n for n, _m in mods]
        listed = sorted(p.stem for p in (HERE / 'scguide' / 'kb').glob('*.py') if p.stem not in ('__init__', 'common'))
        self.assertEqual(names, listed)
        self.assertIn('blueprints', names)
        for _n, m in mods:
            self.assertEqual(set(m.TABLES), set(m.DECL))

    def test_only_and_ptu(self):
        code, text = self.kb('--only', 'nothing_like_it')
        self.assertEqual(code, 2, text)
        code, text = run(['kb', 'build', '--channel', 'ptu', '--data', str(self.data)])
        self.assertEqual(code, 2, text)
        self.assertIn('a PTU build is read only with --p4k', text)
        code, text = self.kb('--channel', 'ptu', '--only', 'blueprints')
        self.assertEqual(code, 0, text)
        self.assertTrue(self.table(channel='ptu').exists())
        self.assertFalse(self.table().exists())


class Fixture(Base):
    def test_files_merge_and_clash(self):
        d = self.tmp / 'fx'
        (d / 'game').mkdir(parents=True)
        shutil.copy(FIX / 'game' / 'blueprints.json', d / 'game' / 'a.json')
        (d / 'game' / 'b.json').write_text(json.dumps({'labels': {'k_new': 'New'}, 'records': [
            {'name': 'Thing.New_One', 'struct': 'Thing', 'file': 'x', 'guid': 'g'}]}), encoding='utf-8')
        doc = guide.merged_fixture(d)
        n = len(json.loads((FIX / 'game' / 'blueprints.json').read_text(encoding='utf-8'))['records'])
        self.assertEqual(len(doc['records']), n + 1)
        self.assertEqual(doc['labels']['k_new'], 'New')
        first = json.loads((FIX / 'game' / 'blueprints.json').read_text(encoding='utf-8'))['records'][0]
        (d / 'game' / 'c.json').write_text(json.dumps({'records': [first]}), encoding='utf-8')
        with self.assertRaisesRegex(common.TableError, 'also in a.json'):
            guide.merged_fixture(d)
        (d / 'game' / 'c.json').write_text(json.dumps({'build': {'version': '9'}}), encoding='utf-8')
        with self.assertRaisesRegex(common.TableError, 'another build'):
            guide.merged_fixture(d)


class Status(Base):
    def manifest(self, version):
        live = self.tmp / 'LIVE'
        live.mkdir(exist_ok=True)
        (live / 'build_manifest.id').write_text(json.dumps({'Data': {'Version': version, 'Branch': 'b',
                                                                     'RequestedP4ChangeNum': '7'}}), encoding='utf-8')
        return ['--data', str(self.data), '--p4k', str(live / 'Data.p4k')]

    def test_status(self):
        code, text = run(['status'] + self.manifest('0.0.1.1'))
        self.assertEqual(code, 0)
        self.assertIn('blueprints', text)
        self.assertIn('missing', text)
        self.assertIn('Store: none yet', text)
        self.kb()
        code, text = run(['status'] + self.manifest('0.0.1.1'))
        self.assertIn('current', text)
        self.assertIn('Stale: nothing', text)
        code, text = run(['status'] + self.manifest('9.9.9.9'))
        self.assertIn('STALE: from build 0.0.1.1', text)
        with mock.patch.object(common, 'module_generator', return_value='sha256:000000000000'):
            code, text = run(['status'] + self.manifest('0.0.1.1'))
        self.assertIn('its code changed since', text)
        (self.data / 'user').mkdir()
        (self.data / 'user' / 'state.json').write_text('{"updated": "2026-12-15T10:00:00-08:00"}', encoding='utf-8')
        self.assertIn('Store: updated 2026-12-15T10:00:00-08:00', run(['status'] + self.manifest('0.0.1.1'))[1])


class GitIgnore(unittest.TestCase):
    def test_guide_data_is_ignored(self):
        root = HERE.parent
        lines = (root / '.gitignore').read_text(encoding='utf-8').splitlines()
        self.assertIn('guide/data/', [s.strip() for s in lines])
        try:
            r = subprocess.run(['git', 'check-ignore', '-q', 'guide/data/game/live/blueprints.json'],
                               cwd=str(root), capture_output=True)
        except OSError:
            self.skipTest('git not found')
        if r.returncode == 128:
            self.skipTest('not a git checkout')
        self.assertEqual(r.returncode, 0)
        r = subprocess.run(['git', 'check-ignore', '-q', 'guide/app/index.html'], cwd=str(root), capture_output=True)
        self.assertEqual(r.returncode, 1, 'the app frame stays tracked (U3)')


if __name__ == '__main__':
    unittest.main()
