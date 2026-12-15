"""Tests of tools/guide_test_support.py, the stage fixture of SC Guide's stage tests, and of its rule (T871).

Run from the project root:  python -m unittest discover -s tools -p "test_guide_kb_support.py"

`StageFixture` shows a stage's folder, doc and source hold that stage's file alone, whatever else sits in
scguide_fixture/game/. `TheRule` reads every other tools/test_guide_kb_<stage>.py and fails when one names the
fixture folder itself (a string holding `scguide_fixture`, or the helper's `FIXTURE` or `GAME`): such a test would
count the other stages' records again. Docstrings and comments may name the folder. K1's tools/test_guide_kb.py
is the one file that runs on the whole folder, and the pattern leaves it out.
"""
import ast
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
import guide_test_support as gts               # noqa: E402  (puts tools/ on the path)
import gameplan_catalog as gc                  # noqa: E402

BANNED_NAMES = ('FIXTURE', 'GAME')


def rule_problems(source, name='<test>'):
    """Where a stage's test file names the fixture folder itself, as 'file:line: what'."""
    tree = ast.parse(source)
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docs.add(id(first.value))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            if 'scguide_fixture' in node.value:
                out.append('%s:%d: the string %r names the fixture folder' % (name, node.lineno, node.value))
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            out.append('%s:%d: %s is the whole fixture folder' % (name, node.lineno, node.id))
        elif isinstance(node, ast.Attribute) and node.attr in BANNED_NAMES:
            out.append('%s:%d: .%s is the whole fixture folder' % (name, node.lineno, node.attr))
        elif isinstance(node, ast.alias) and node.name in BANNED_NAMES:
            out.append('%s:%d: imports %s, the whole fixture folder' % (name, getattr(node, 'lineno', 0), node.name))
    return out


class StageFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='guide_support_'))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_the_folder_holds_the_stage_file_and_reference_alone(self):
        folder = gts.stage_fixture('ship_items', self.tmp / 'fx')
        self.assertEqual(sorted(p.name for p in (folder / 'game').iterdir()), ['ship_items.json'])
        self.assertEqual((folder / 'game' / 'ship_items.json').read_bytes(), gts.stage_file('ship_items').read_bytes())
        self.assertEqual(sorted(p.name for p in (folder / 'reference').iterdir()),
                         sorted(p.name for p in gts.REFERENCE.iterdir()))

    def test_also_and_edit(self):
        before = gts.stage_file('fps_weapons').read_bytes()

        def edit(doc):
            doc['records'] = doc['records'][:1]
        folder = gts.stage_fixture('fps_weapons', self.tmp / 'fx', also=('blueprints',), edit=edit)
        self.assertEqual(sorted(p.name for p in (folder / 'game').iterdir()), ['blueprints.json', 'fps_weapons.json'])
        self.assertEqual(len(json.loads((folder / 'game' / 'fps_weapons.json').read_text(encoding='utf-8'))['records']), 1)
        self.assertEqual((folder / 'game' / 'blueprints.json').read_bytes(), gts.stage_file('blueprints').read_bytes())
        self.assertEqual(gts.stage_file('fps_weapons').read_bytes(), before, 'the repo\'s file is never changed')
        self.assertEqual(len(gts.stage_doc('fps_weapons', edit=edit)['records']), 1)

    def test_refusals(self):
        with self.assertRaisesRegex(FileNotFoundError, 'no_such_stage'):
            gts.stage_fixture('no_such_stage', self.tmp / 'fx')
        (self.tmp / 'full').mkdir()
        (self.tmp / 'full' / 'x.txt').write_text('x', encoding='utf-8')
        with self.assertRaisesRegex(FileExistsError, 'not empty'):
            gts.stage_fixture('armor', self.tmp / 'full')

    def test_every_stage_doc_is_its_file_alone_with_another_file_beside_it(self):
        """A dummy file of every stage's records, renamed, beside the others: no stage's doc or source moves."""
        fx = self.tmp / 'fixture'
        shutil.copytree(gts.FIXTURE, fx)
        stages = sorted(p.stem for p in (fx / 'game').glob('*.json'))
        before = len(guide_merged(fx)['records'])
        dummy = []
        for s in stages:
            for r in json.loads((fx / 'game' / ('%s.json' % s)).read_text(encoding='utf-8'))['records']:
                r = dict(r, name=r['name'].replace('.', '.T871_EXTRA_', 1))
                dummy.append(r)
        extra = fx / 'game' / 'zz_t871_extra_stage.json'
        self.assertFalse(extra.exists())
        extra.write_text(json.dumps({'records': dummy}), encoding='utf-8')
        self.assertEqual(len(guide_merged(fx)['records']), before + len(dummy))  # the merged folder does move
        want = {s: gts.stage_doc(s) for s in stages}
        with mock.patch.object(gts, 'GAME', fx / 'game'), mock.patch.object(gts, 'REFERENCE', fx / 'reference'):
            for s in stages:
                own = json.loads((fx / 'game' / ('%s.json' % s)).read_text(encoding='utf-8'))['records']
                got = gts.stage_doc(s)
                self.assertEqual(got, want[s], s)
                self.assertEqual([r['name'] for r in got['records']], [r['name'] for r in own], s)
                self.assertEqual(sorted(r['name'] for r in gts.stage_source(s).records), sorted(r['name'] for r in own), s)

    def test_source_of_a_changed_doc(self):
        doc = gts.stage_doc('armor')
        doc['records'] = doc['records'][:2]
        src = gts.source_of(doc)
        self.assertIsInstance(src, gc.FixtureSource)
        self.assertEqual([r['name'] for r in src.records], [r['name'] for r in doc['records']])


def guide_merged(folder):
    return gts.guide.merged_fixture(folder)


class TheRule(unittest.TestCase):
    def test_the_check_catches_each_way_of_naming_the_folder(self):
        bad = ('"""Doc may name tools/scguide_fixture/."""\n'
               'from pathlib import Path\n'
               'from guide_test_support import GAME   # a comment: scguide_fixture\n'
               'import guide_test_support as g\n'
               'A = Path(__file__).parent / "scguide_fixture"\n'
               'B = g.FIXTURE / "game"\n'
               'C = FIXTURE\n'
               'def f():\n'
               '    """scguide_fixture in a docstring is fine."""\n'
               '    return NO_GAME\n')
        got = rule_problems(bad)
        self.assertEqual(len(got), 4, got)
        for line in (3, 5, 6, 7):
            self.assertTrue(any(':%d:' % line in p for p in got), (line, got))

    def test_every_stage_test_file_keeps_the_rule(self):
        files = sorted(p for p in HERE.glob('test_guide_kb_*.py') if p.name != Path(__file__).name)
        self.assertTrue(files)
        for p in files:
            self.assertEqual(rule_problems(p.read_text(encoding='utf-8'), p.name), [], p.name)


if __name__ == '__main__':
    unittest.main()
