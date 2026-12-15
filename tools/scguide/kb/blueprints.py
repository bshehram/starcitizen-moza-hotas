"""scguide.kb.blueprints - the `blueprints` table: every crafting blueprint and pool (plan T854, K1).

A reuse, not a new extractor (plan 4.3): gameplan_catalog.Builder runs on the run's shared source and
its catalog is written as it builds it (`blueprints`, `pools`, `properties`, `categories`,
`resources`, `names`; field by field in the catalog tool's SCHEMA), with the Guide's `_meta` head
(common.finish) in place of the catalog's `build`, `change`, `generated`, `generator` and
`generated_by`. Built with no SCMDB extract: a game table holds no community figure (plan 4.3,
"Layers that are not the game's"), so `source` and the pools' awards are the game's alone, as in the
dashboard's tables. Ores are named from the reused `ores` table (dashboard/reference/ores.json).

Its census: every CraftingBlueprintRecord and every BlueprintPoolRecord of the source is kept (the
catalog leaves none out), so a catalog that ever dropped one would fail the run instead of shrinking
the table.
"""
from . import common
import gameplan_catalog as gc            # noqa: E402  (common put tools/ on the path)

TABLE = 'blueprints'
GENERATOR_EXTRA = [gc.__file__]          # the catalog's code decides this table
DECL = {TABLE: {'section': 'blueprints', 'kinds': {'bp': 'blueprints', 'pool': 'pools'},
                'reads': ['CraftingBlueprintRecord', 'BlueprintPoolRecord']}}
DROP = ('build', 'change', 'generated', 'generator', 'generated_by')


def build(ctx):
    ores = ctx.reused('ores')
    builder = gc.Builder(ctx.src, (ores or {}).get('ores') or {}, {})
    doc = builder.build()
    meta = {k: v for k, v in doc['_meta'].items() if k not in DROP}
    meta['generated_by'] = 'tools/guide.py kb build (do not edit by hand)'
    meta['inputs'] = common.inputs_hash([ctx.reused_path('ores')])
    census = common.Census()
    for struct, where in (('CraftingBlueprintRecord', 'blueprints'), ('BlueprintPoolRecord', 'pools')):
        census.db(struct, ctx.count(struct))
        census.keep(struct, len(doc[where]))
    meta['census'] = census.as_meta()
    out = {'_meta': meta}
    out.update((k, v) for k, v in doc.items() if k != '_meta')
    return out


TABLES = {TABLE: build}
