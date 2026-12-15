#!/usr/bin/env python3
"""guide.py - SC Guide's one command line (plan T854, section 4.7). Stage K1: the game tables.

Usage (from the project root):
    python tools/guide.py kb build [--channel live|ptu] [--p4k PATH] [--only t1,t2]
        read the installed game once and write every game table, guide/data/game/<channel>/<table>.json
    python tools/guide.py kb build --check [...]
        build in memory and write nothing: exit 0 when every table is current, 1 when one would change
        (a missing table would change)
    python tools/guide.py status [--channel live|ptu] [--p4k PATH]
        the installed build, each table's build, date and whether its code moved since, the store's
        `updated`, and what is stale; reads build_manifest.id and the tables' heads, never the archive
    python tools/guide.py build [--channel live|ptu] [--ref DIR] [--plan-out PATH | --no-plan]
        compile the game tables, the reused tables, the ref layers and the store into the app data,
        guide/data/app/<channel>/, then run `check` (stage C1; tools/scguide/compile.py has the rules).
        Light: JSON only, no archive, may run while the game runs. Exit 0 done, 1 the store has a fault
        or the check found a problem, 2 a link to no record or another fault of the tables, 4 the lock
    python tools/guide.py check [same options]
        change nothing: exit 0 when the app data is current against its inputs, 1 with a line per problem

Options for the tests: --data DIR (instead of guide/data), --fixture DIR (invented records instead of the
game: every DIR/game/*.json merged into one FixtureSource, one file per stage, and DIR/reference/ in place
of dashboard/reference/ for the tables the Guide reuses), --lock-wait SECONDS (instead of 30).

`kb build` is heavy: it refuses while StarCitizen.exe runs, before anything is opened (exit 3; also when
the process list cannot be read on Windows), and lowers its own priority. Extractors are the modules of
tools/scguide/kb/ (found by listing the folder; tools/scguide/kb/common.py says what one exposes); the run
opens one record source (gameplan_catalog.GameSource, through build_reference.Game) and hands it to each.
A table that fails (a record shape its extractor does not know, a census that does not add up, a record
that breaks the table rules) is not written: its old file stays, the others are written, and the run
names the table (and the record and field, for a shape) and exits 2. Each file goes through a temporary
file and a rename; a run that changes nothing keeps `generated`, so two runs on one build give the same
bytes. Two writing runs at once: the second waits on guide/data/guide.lock for 30 s, then exits 4.
A ptu run needs --p4k (plan 4.9; its other rules are stage C2's).

Exit codes: 0 done, 1 --check: a table would change, 2 a table failed or a usage error, 3 the game runs,
4 another run holds the lock.
"""
import argparse
import contextlib
import importlib
import json
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from scguide.kb import common  # noqa: E402
from scguide import compile as gcompile  # noqa: E402
import gameplan_catalog as gc   # noqa: E402

KB_DIR = HERE / 'scguide' / 'kb'
REF_DIR = common.ROOT / 'dashboard' / 'reference'
NOT_EXTRACTORS = {'__init__', 'common'}


# ------------------------------------------------------------------------------------ extractors
def discover(kb_dir=KB_DIR):
    """[(module name, module)] of every extractor in the folder, by file name; TableError when two
    declare one table, or a module's TABLES and DECL name different tables."""
    out, owner = [], {}
    for p in sorted(Path(kb_dir).glob('*.py')):
        if p.stem in NOT_EXTRACTORS or p.stem.startswith(('_', 'test')):
            continue
        mod = importlib.import_module('scguide.kb.%s' % p.stem)
        tables, decl = getattr(mod, 'TABLES', None), getattr(mod, 'DECL', None)
        if not isinstance(tables, dict) or not isinstance(decl, dict) or set(tables) != set(decl):
            raise common.TableError('%s: TABLES and DECL must be maps of the same tables' % p.name)
        for t in tables:
            if t in owner:
                raise common.TableError('table %s is declared by %s and %s' % (t, owner[t], p.name))
            owner[t] = p.name
        out.append((p.stem, mod))
    return out


def table_list(mods):
    """[(table, module, build function)] in module order, then the module's own order."""
    return [(t, mod, fn) for _name, mod in mods for t, fn in mod.TABLES.items()]


# ---------------------------------------------------------------------------------------- sources
def merged_fixture(folder):
    """One FixtureSource doc from every <folder>/game/*.json: the records of all, the labels and enums
    of all, the one build they agree on. A record name, label or enum given twice differently is an error
    naming both files."""
    files = sorted((Path(folder) / 'game').glob('*.json'))
    if not files:
        raise common.TableError('no fixture files in %s' % (Path(folder) / 'game'))
    doc, where = {'build': None, 'labels': {}, 'enums': {}, 'records': []}, {}
    for f in files:
        d = json.loads(f.read_text(encoding='utf-8'))
        if d.get('build'):
            if doc['build'] not in (None, d['build']):
                raise common.TableError('fixture %s names another build than %s' % (f.name, where['build']))
            doc['build'], where['build'] = d['build'], f.name
        for part in ('labels', 'enums'):
            for k, v in (d.get(part) or {}).items():
                key = (part, k.lower() if part == 'labels' else k)
                if key in where and doc[part].get(k, v) != v:
                    raise common.TableError('fixture %s: %s %s is also in %s, with another value'
                                            % (f.name, part[:-1], k, where[key]))
                doc[part][k], where[key] = v, f.name
        for r in d.get('records') or []:
            key = ('record', r['name'])
            if key in where:
                raise common.TableError('fixture %s: record %s is also in %s' % (f.name, r['name'], where[key]))
            where[key] = f.name
            doc['records'].append(r)
    if doc['build'] is None:
        doc.pop('build')
    return doc


def open_fixture(folder):
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / 'fixture.json'
        p.write_text(json.dumps(merged_fixture(folder), ensure_ascii=False), encoding='utf-8')
        return gc.FixtureSource(p)


def p4k_of(args):
    return Path(args.p4k) if args.p4k else gc.default_p4k()


def open_source(args):
    """The run's one record source. The game's is opened here and nowhere in scguide/ (R-K1)."""
    if args.fixture:
        return open_fixture(args.fixture), Path(args.fixture) / 'reference'
    p4k = p4k_of(args)
    if not p4k or not Path(p4k).is_file():
        raise common.TableError('Data.p4k not found%s: pass --p4k <path>' % (' at %s' % p4k if p4k else ''))
    gc.lower_priority()
    return gc.GameSource(p4k), REF_DIR


# ------------------------------------------------------------------------------------------ kb build
def cmd_kb_build(args, names=None, extractors=None):
    """`names`: an injected process list (the tests); `extractors`: injected modules (the tests)."""
    running = common.game_running(names)
    if running is not False:
        print('kb build: %s, so Data.p4k is not opened. Run it again with the game closed.'
              % ('Star Citizen is running' if running else 'the process list could not be read'))
        return 3
    try:
        tables = table_list(extractors if extractors is not None else discover())
    except common.TableError as e:
        print('kb build: %s' % e)
        return 2
    if args.only:
        want = [t.strip() for t in args.only.split(',') if t.strip()]
        unknown = sorted(set(want) - {t for t, _m, _f in tables})
        if unknown:
            print('kb build: no extractor writes %s' % ', '.join(unknown))
            return 2
        tables = [x for x in tables if x[0] in want]
    if args.channel == 'ptu' and not (args.p4k or args.fixture):
        print('kb build: a PTU build is read only with --p4k <the PTU\'s Data.p4k> (plan 4.9)')
        return 2
    data = Path(args.data)
    lock = contextlib.nullcontext() if args.check else common.Lock(data, wait=args.lock_wait)
    try:
        with lock:
            try:
                src, ref = open_source(args)
            except common.TableError as e:
                print('kb build: %s' % e)
                return 2
            try:
                return run_tables(args, src, ref, tables, data / 'game' / args.channel)
            finally:
                src.close()
    except common.LockBusy as e:
        print('kb build: %s; waited %g s' % (e, args.lock_wait))
        return 4


def on_disk(out_dir, tables, skip):
    """{'kind:id': table} of the tables on disk that this run does not build (for R-K4)."""
    seen = {}
    for t, mod, _fn in tables:
        p = out_dir / ('%s.json' % t)
        if t in skip or not p.exists():
            continue
        try:
            doc = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        seen.update(common.addresses(t, doc, mod.DECL.get(t)))
    return seen


def run_tables(args, src, ref, tables, out_dir):
    ctx = common.Context(src, args.channel, ref)
    build = common.build_of(src)
    print('kb build: build %s, channel %s, %d table(s)%s'
          % (build.get('version', '?'), args.channel, len(tables), ' (--check: nothing written)' if args.check else ''))
    every = table_list(discover()) if args.only and not getattr(args, 'injected', False) else tables
    seen = on_disk(out_dir, every, {t for t, _m, _f in tables})
    failed, changed = [], []
    for table, mod, fn in tables:
        t0 = time.monotonic()
        try:
            doc = common.finish(fn(ctx), table, args.channel, build, common.module_generator(mod))
            common.check_doc(table, doc)
            mine = common.addresses(table, doc, mod.DECL.get(table))
            dup = sorted(a for a in mine if a in seen)
            if dup:
                raise common.TableError('%d record address(es) are also in table %s: %s'
                                        % (len(dup), seen[dup[0]], ', '.join(dup[:5])))
            status = common.write_table(out_dir / ('%s.json' % table), doc, check=args.check)
        except common.ShapeError as e:
            failed.append(table)
            print('  %s: FAILED, %s (not written; the old table stays)' % (table, e))
            continue
        except common.TableError as e:
            failed.append(table)
            print('  %s: FAILED (not written; the old table stays):\n    %s' % (table, e))
            continue
        except Exception as e:                      # an extractor's own fault: the others still run
            failed.append(table)
            print('  %s: FAILED with %s: %s (not written; the old table stays)' % (table, type(e).__name__, e))
            continue
        seen.update(mine)
        if status == 'would change':
            changed.append(table)
        census = doc['_meta'].get('census') or {}
        counts = ', '.join('%s %d of %d' % (k, v['kept'], v['db']) for k, v in census.items())
        print('  %s: %s (%.1f s)%s' % (table, status, time.monotonic() - t0, '; kept ' + counts if counts else ''))
        for k, v in (doc['_meta'].get('unhandled') or {}).items():
            print('    WARNING: a record shape the catalog does not know: %s (x%d)' % (k, v))
    if failed:
        print('kb build: %d table(s) failed: %s' % (len(failed), ', '.join(failed)))
        return 2
    if args.check:
        print('kb build --check: %s' % ('would change: ' + ', '.join(changed) if changed else 'every table is current'))
        return 1 if changed else 0
    return 0


# -------------------------------------------------------------------------------------------- status
def installed_build(p4k):
    """{'version', 'change', 'branch'} from build_manifest.id beside Data.p4k, or None. Reads that file
    only."""
    if not p4k:
        return None
    try:
        d = json.loads((Path(p4k).parent / 'build_manifest.id').read_text(encoding='utf-8-sig'))['Data']
        return {'version': str(d['Version']), 'change': str(d.get('RequestedP4ChangeNum', '?')),
                'branch': str(d.get('Branch', '?'))}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def cmd_status(args, extractors=None):
    p4k = p4k_of(args)
    inst = installed_build(p4k)
    print('Installed build: %s' % ('%s (change %s, branch %s)' % (inst['version'], inst['change'], inst['branch'])
                                   if inst else 'not known (no readable build_manifest.id beside %s)' % p4k))
    data = Path(args.data)
    out_dir = data / 'game' / args.channel
    print('Tables (%s):' % out_dir)
    stale = []
    for table, mod, _fn in table_list(extractors if extractors is not None else discover()):
        meta = common.read_meta(out_dir / ('%s.json' % table))
        if meta is None:
            stale.append(table)
            print('  %-18s missing' % table)
            continue
        why = []
        ver = (meta.get('build') or {}).get('version') if isinstance(meta.get('build'), dict) else None
        if inst and ver != inst['version']:
            why.append('from build %s' % ver)
        if meta.get('generator') != common.module_generator(mod):
            why.append('its code changed since')
        if why:
            stale.append(table)
        print('  %-18s %s  %s  %s' % (table, ver or '?', meta.get('generated') or '?',
                                       'STALE: ' + '; '.join(why) if why else 'current'))
    state = data / 'user' / 'state.json'
    try:
        upd = json.loads(state.read_text(encoding='utf-8')).get('updated')
        print('Store: updated %s' % (upd or '(no `updated`)'))
    except OSError:
        print('Store: none yet (%s)' % state)
    except (ValueError, AttributeError):
        print('Store: %s is not readable JSON' % state)
    print('Stale: %s' % (', '.join(stale) if stale else 'nothing'))
    return 0


# ----------------------------------------------------------------------------------------------- main
def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)

    def common_opts(p):
        p.add_argument('--channel', choices=common.CHANNELS, default='live')
        p.add_argument('--p4k', help='Data.p4k elsewhere (a clone outside the game folder, the PTU)')
        p.add_argument('--data', default=str(common.DATA), help='the data folder (the tests use a temporary one)')

    kb = sub.add_parser('kb', help='the game tables')
    kbs = kb.add_subparsers(dest='kbcmd', required=True)
    b = kbs.add_parser('build', help='read the game and write the game tables')
    common_opts(b)
    b.add_argument('--only', help='a comma-separated list of tables')
    b.add_argument('--check', action='store_true', help='write nothing; exit 1 when a table would change')
    b.add_argument('--fixture', help='a folder of invented records instead of the game (the tests)')
    b.add_argument('--lock-wait', type=float, default=common.LOCK_WAIT, help=argparse.SUPPRESS)
    s = sub.add_parser('status', help='the installed build, the tables, the store, what is stale')
    common_opts(s)
    gcompile.add_parsers(sub, common_opts)          # build, check (stage C1)
    return ap.parse_args(argv)


def main(argv=None, names=None, extractors=None):
    args = parse_args(argv)
    if args.cmd in ('build', 'check'):
        return gcompile.run(args)
    if args.cmd == 'kb':
        args.injected = extractors is not None
        return cmd_kb_build(args, names=names, extractors=extractors)
    return cmd_status(args, extractors=extractors)


if __name__ == '__main__':
    sys.exit(main())
