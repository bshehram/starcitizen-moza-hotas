"""guide_test_support - a fixture of one SC Guide stage's own records, for that stage's tests (plan T854; T871).

tools/scguide_fixture/game/ holds one file of invented records per stage (blueprints.json is K1's, ship_items.json
K3's, ...), and `guide.py kb build --fixture DIR` merges every file in DIR/game/ (guide.merged_fixture). A test
that runs on that whole folder counts every stage's records, so each new stage's file moved totals in the other
stages' tests: three times on 2026-12-15 (fixed by hand in 858114f and 97b31ff, then K5's ammunition).

THE RULE for the tests of every stage, K3 to K10 and C1 (tools/test_guide_kb_<stage>.py):

1. A stage's tests reach the fixture only through this module, never by a path of their own:
     stage_fixture(stage, folder)  a folder for `kb build --fixture`: game/<stage>.json alone, and reference/
     stage_doc(stage)              the same records as one dict, as guide.merged_fixture gives them
     stage_source(stage)           a gc.FixtureSource of them
     source_of(doc)                a gc.FixtureSource of a doc a test changed
     REFERENCE                     the reference folder for a common.Context
     frozen(name)                  an expected value frozen at the cutover (<name>.json at the fixture's top
                                   level, not in game/, which `kb build --fixture` merges whole)
   Each holds the stage's own file, any file named in `also=` (another stage's file the stage really reads,
   such as K1's 'blueprints'; none does today) and reference/ (the fixture copies of the tables the Guide
   reuses). No other stage's file is in it, so a total asserted there is the stage's own and stays put when a
   later stage adds its file. `edit=fn` changes the stage's own records first: fn(doc) edits the dict in place.
2. A `kb build` in a stage's tests names the stage's tables with `--only`: on a stage folder the other
   extractors would run on records that are not theirs.
3. The whole folder is K1's alone: tools/test_guide_kb.py runs every extractor on the merged fixture and wants
   exit 0, which shows that every stage's file merges with the others and builds. Those runs assert no total
   of any stage's records.
4. A new stage adds game/<stage>.json, builds its tests on this module, and edits no other stage's file or
   test. tools/test_guide_kb_support.py holds the rule: it fails when a stage's test file names the fixture
   folder itself (a string holding `scguide_fixture`, or this module's `FIXTURE` or `GAME`; a docstring or a
   comment may name it). guide.merged_fixture on a folder stage_fixture made is fine (test_guide_kb_ship_specs).

Usage (two lines):
    folder = stage_fixture('ship_items', self.tmp / 'fx', edit=None)          # then: kb build --fixture folder --only <its tables>
    doc, src = stage_doc('fps_weapons'), stage_source('armor', edit=mutate)   # in memory; REFERENCE for common.Context

Light: standard library, guide.py and guide_catalog.py; no archive.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent                  # ...\tools
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import guide                                            # noqa: E402
import guide_catalog as gc                           # noqa: E402

FIXTURE = HERE / 'scguide_fixture'
GAME = FIXTURE / 'game'
REFERENCE = FIXTURE / 'reference'


def stage_file(stage):
    """The path of game/<stage>.json; a stage with no file there is an error naming it."""
    p = GAME / ('%s.json' % stage)
    if not p.is_file():
        raise FileNotFoundError('no fixture file for stage %r: %s' % (stage, p))
    return p


def stage_fixture(stage, folder, also=(), edit=None):
    """A fixture folder for `kb build --fixture`: game/<stage>.json (changed by edit(doc) when given), the files
    named in `also` and a copy of reference/. `folder` must not exist yet, or be empty. Returns its path."""
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise FileExistsError('the stage fixture folder is not empty: %s' % folder)
    game = folder / 'game'
    game.mkdir(parents=True, exist_ok=True)
    for name in (stage,) + tuple(also):
        src = stage_file(name)
        if name == stage and edit is not None:
            doc = json.loads(src.read_text(encoding='utf-8'))
            edit(doc)
            (game / src.name).write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        else:
            shutil.copyfile(src, game / src.name)
    shutil.copytree(REFERENCE, folder / 'reference')
    return folder


def stage_doc(stage, also=(), edit=None):
    """The stage's records (and labels, enums, build) as one doc, as guide.merged_fixture makes it."""
    with tempfile.TemporaryDirectory(prefix='guide_stage_') as td:
        return guide.merged_fixture(stage_fixture(stage, Path(td) / 'fx', also, edit))


def source_of(doc):
    """A gc.FixtureSource of a fixture doc (one stage_doc gave, perhaps changed by the test)."""
    with tempfile.TemporaryDirectory(prefix='guide_stage_') as td:
        p = Path(td) / 'fixture.json'
        p.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        return gc.FixtureSource(p)


def stage_source(stage, also=(), edit=None):
    """A gc.FixtureSource of the stage's records alone (see stage_doc)."""
    return source_of(stage_doc(stage, also, edit))


def frozen(name):
    """The expected value frozen in <name>.json at the fixture's top level (2026-12-15, from the retired page
    tool's output: armor_page_fold, clothing_page_items); a name with no such file is an error naming it."""
    p = FIXTURE / ('%s.json' % name)
    if not p.is_file():
        raise FileNotFoundError('no frozen value %r: %s' % (name, p))
    return json.loads(p.read_text(encoding='utf-8'))
