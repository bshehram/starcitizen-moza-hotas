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
        `updated`, and what is stale; reads build_manifest.id and the tables' heads, never the archive.
        With no table yet, its last two lines say what to run
    python tools/guide.py build [--channel live|ptu] [--ref DIR] [--plan-out PATH | --no-plan]
        compile the game tables, the reused tables, the ref layers and the store into the app data,
        guide/data/app/<channel>/, then run `check` (stage C1; tools/scguide/compile.py has the rules).
        Light: JSON only, no archive, may run while the game runs. Exit 0 done, 1 the store has a fault
        or the check found a problem, 2 a link to no record or another fault of the tables, 4 the lock.
        With no game table yet (`kb build` never run) it says so and stops, exit 2, nothing written
    python tools/guide.py check [same options]
        change nothing: exit 0 when the app data is current against its inputs, 1 with a line per problem
        (`build` and `check` with --channel ptu leave the store out: it is checked against live only, R-T2,
        and a ptu build writes nothing but app/ptu/, R-T1)
    python tools/guide.py kb diff [--from live|prev|ptu] [--to live|ptu] [--only t1,t2] [--report]
        what changed, record by record and field by field, from one side's game tables to the other's (and,
        when the diff ends in live, the dashboard's tracked tables, git's HEAD against the disk), written to
        guide/data/changes/<from build>__<to build>/; --report prints the report (stage C2, scguide/diff.py)
    python tools/guide.py patch [--from N] [--online]
        the whole patch day: the existing commands in order, one line each, stopping at the first that fails
        (scguide/patch.py); refuses while the game runs (exit 3)
    python tools/guide.py ref fetch uex-items
        a dated community snapshot into guide/data/ref/, online, only on command (scguide/ref.py)
    python tools/guide.py user relink [--changes DIR] [--dry-run]
        rewrite every store link the newest live diff's rename map names, and nothing else (scguide/relink.py)

Data.p4k: --p4k, else in the LIVE folder the SCDASH_LIVE variable names, else in the game this repo sits
in (tools/gamedata.py, "where the game is": the one rule of the tools here).

Options for the tests: --data DIR (instead of guide/data), --fixture DIR (invented records instead of the
game: every DIR/game/*.json merged into one FixtureSource, one file per stage, and DIR/reference/ in place
of dashboard/reference/ for the tables the Guide reuses), --lock-wait SECONDS (instead of 30).

`kb build` is heavy: it refuses while StarCitizen.exe runs, before anything is opened (exit 3; also when
the process list cannot be read on Windows), and lowers its own priority. Extractors are the modules of
tools/scguide/kb/ (found by listing the folder; tools/scguide/kb/common.py says what one exposes); the run
opens one record source (guide_catalog.GameSource, through build_reference.Game) and hands it to each.
A table that fails (a record shape its extractor does not know, a census that does not add up, a record
that breaks the table rules) is not written: its old file stays, the others are written, and the run
names the table (and the record and field, for a shape) and exits 2. Each file goes through a temporary
file and a rename; a run that changes nothing keeps `generated`, so two runs on one build give the same
bytes. Two writing runs at once: the second waits on guide/data/guide.lock for 30 s, then exits 4.
A ptu run needs --p4k and writes only guide/data/game/ptu/ (plan 4.9, R-T1; the lock file guide.lock is
made and removed in the data folder during any writing run). A live run first copies each live table of
another build than the one read to guide/data/game/prev/ (plan 4.8 step 6), table by table, so `kb diff`
has the build before: copied, not moved, so a table that fails keeps its old file in live.

Exit codes: 0 done, 1 --check: a table would change, 2 a table failed or a usage error, 3 the game runs,
4 another run holds the lock. `patch`, `kb diff`, `ref fetch` and `user relink` say theirs in their modules.

Everything is printed as UTF-8, errors replaced (`printable_stdout`): a redirected standard output on Windows
writes the code page (cp1252), which cannot hold a record's name with U+0101 (a with a macron), and
`kb diff --report` stopped there with a UnicodeEncodeError after writing its files (T895, on the 5.0 PTU;
fixed in T909).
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
from scguide import diff as gdiff  # noqa: E402
from scguide import patch as gpatch  # noqa: E402
from scguide import ref as gref  # noqa: E402
import gamedata              # noqa: E402
import guide_catalog as gc   # noqa: E402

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
    return Path(args.p4k) if args.p4k else gamedata.data_p4k()


def open_source(args):
    """The run's one record source. The game's is opened here and nowhere in scguide/ (R-K1)."""
    if args.fixture:
        return open_fixture(args.fixture), Path(args.fixture) / 'reference'
    p4k = p4k_of(args)
    if not p4k or not Path(p4k).is_file():
        raise common.TableError(gamedata.not_found(p4k, gamedata.P4K_FLAG))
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
            if args.channel == 'live' and not args.check:
                kept = keep_prev(out_dir, table, build)
                if kept:
                    print('  %s: the table of build %s kept in %s' % (table, kept, out_dir.parent / 'prev'))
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


def keep_prev(live_dir, table, build):
    """Copy live/<table>.json to prev/ when it is of another build than `build`; the old version, or None."""
    p = Path(live_dir) / ('%s.json' % table)
    meta = common.read_meta(p) if p.exists() else None
    old = (meta or {}).get('build')
    old = old.get('version') if isinstance(old, dict) else old
    if not old or not build.get('version') or str(old) == build['version']:
        return None
    common.write_atomic(Path(live_dir).parent / 'prev' / p.name, p.read_bytes().decode('utf-8'))
    return str(old)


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
    if inst:
        said = '%s (change %s, branch %s)' % (inst['version'], inst['change'], inst['branch'])
    elif p4k and p4k.is_file():
        said = 'not known (no readable build_manifest.id beside %s)' % p4k
    else:
        said = 'not known. ' + gamedata.not_found(p4k, gamedata.P4K_FLAG)
    print('Installed build: %s' % said)
    data = Path(args.data)
    out_dir = data / 'game' / args.channel
    print('Tables (%s):' % out_dir)
    stale, tables = [], table_list(extractors if extractors is not None else discover())
    for table, mod, _fn in tables:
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
    if tables and not gcompile.has_game_tables(out_dir):
        print('Not built yet. %s\nThen: python tools/guide.py build%s' % (
            gcompile.first_step(args.channel), '' if args.channel == 'live' else ' --channel %s' % args.channel))
    else:
        print('Stale: %s' % (', '.join(stale) if stale else 'nothing'))
    return 0


# ----------------------------------------------------------------------------------------------- main
def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)

    def common_opts(p):
        p.add_argument('--channel', choices=common.CHANNELS, default='live')
        p.add_argument('--p4k', help='Data.p4k elsewhere (default: in the LIVE folder SCDASH_LIVE names, else this '
                                     'install; the PTU needs it)')
        p.add_argument('--data', default=str(common.DATA), help='the data folder (the tests use a temporary one)')

    kb = sub.add_parser('kb', help='the game tables')
    kbs = kb.add_subparsers(dest='kbcmd', required=True)
    b = kbs.add_parser('build', help='read the game and write the game tables')
    common_opts(b)
    b.add_argument('--only', help='a comma-separated list of tables')
    b.add_argument('--check', action='store_true', help='write nothing; exit 1 when a table would change')
    b.add_argument('--fixture', help='a folder of invented records instead of the game (the tests)')
    b.add_argument('--lock-wait', type=float, default=common.LOCK_WAIT, help=argparse.SUPPRESS)
    d = kbs.add_parser('diff', help='what changed between two sides\' game tables (stage C2)')
    d.add_argument('--from', dest='frm', choices=gdiff.SIDES_FROM, default='prev')
    d.add_argument('--to', choices=gdiff.SIDES_TO, default='live')
    d.add_argument('--only', help='a comma-separated list of tables')
    d.add_argument('--report', action='store_true', help='print the report')
    d.add_argument('--data', default=str(common.DATA), help=argparse.SUPPRESS)
    d.add_argument('--root', default=str(common.ROOT), help=argparse.SUPPRESS)
    s = sub.add_parser('status', help='the installed build, the tables, the store, what is stale')
    common_opts(s)
    gcompile.add_parsers(sub, common_opts)          # build, check (stage C1)
    pt = sub.add_parser('patch', help='the whole patch day, in order (stage C2)')
    pt.add_argument('--from', dest='start', type=int, default=1, help='go on from step N after a fix')
    pt.add_argument('--online', action='store_true', help='also the online steps, after the others')
    pt.add_argument('--data', help=argparse.SUPPRESS)
    rf = sub.add_parser('ref', help='community layers (stage C2)')
    rfs = rf.add_subparsers(dest='refcmd', required=True)
    fe = rfs.add_parser('fetch', help='save a dated community snapshot (online)')
    fe.add_argument('layer', choices=gref.LAYERS)
    fe.add_argument('--data', default=str(common.DATA), help=argparse.SUPPRESS)
    us = sub.add_parser('user', help='the store (relink, stage C2)')
    uss = us.add_subparsers(dest='usercmd', required=True)
    rl = uss.add_parser('relink', help='rewrite the store links a live diff renamed')
    rl.add_argument('--changes', help='a changes folder (default: the newest diff that ends in live)')
    rl.add_argument('--dry-run', action='store_true', help='say what would change, write nothing')
    rl.add_argument('--data', default=str(common.DATA), help=argparse.SUPPRESS)
    rl.add_argument('--lock-wait', type=float, default=common.LOCK_WAIT, help=argparse.SUPPRESS)
    return ap.parse_args(argv)


# ------------------------------------------------------------------------------------------- kb diff
def cmd_kb_diff(args, out=print):
    """Exit 0 written (changes or not), 2 the diff cannot be made."""
    from scguide import relink as grelink
    data = Path(args.data)
    try:
        links = grelink.store_links(data / 'user')
    except grelink.RelinkError as e:
        out('kb diff: the store cannot be read for its links: %s' % e)
        return 2
    try:
        folder, files, summary, _diffs = gdiff.make(data, args.frm, args.to, args.only, root=Path(args.root),
                                                    store_links=links)
    except gdiff.DiffError as e:
        out('kb diff: %s' % e)
        return 2
    where = gdiff.write(data, folder, files)
    if args.report:
        out(files['report.md'].rstrip('\n'))
    else:
        for t, c in summary['tables'].items():
            if any(c.values()):
                out('  %s: %d added, %d removed, %d renamed, %d changed' % (t, c['added'], c['removed'], c['renamed'], c['changed']))
    out('kb diff: %s %s -> %s %s, %d table(s) compared; written to %s'
        % (summary['from']['channel'], summary['from']['build'], summary['to']['channel'], summary['to']['build'],
           len(summary['tables']), where))
    return 0


# --------------------------------------------------------------------------------------- user relink
def cmd_relink(args, out=print):
    """Exit 0 done (or nothing to do), 2 no rename map to apply, 4 the lock."""
    from scguide import relink as grelink
    data = Path(args.data)
    folder = Path(args.changes) if args.changes else gdiff.latest_live(data)
    if folder is None:
        out('user relink: no diff that ends in live under %s (run `guide.py kb diff`)' % (data / gdiff.CHANGES))
        return 2
    try:
        renames = grelink.renames_of(folder)
    except grelink.RelinkError as e:
        out('user relink: %s' % e)
        return 2
    if not (data / 'user').is_dir():
        out('user relink: no store at %s; nothing to relink' % (data / 'user'))
        return 0
    lock = contextlib.nullcontext() if args.dry_run else common.Lock(data, wait=args.lock_wait)
    try:
        with lock:
            changes = grelink.relink(data / 'user', renames, write=not args.dry_run)
    except grelink.RelinkError as e:
        out('user relink: %s; nothing written' % e)
        return 2
    except common.LockBusy as e:
        out('user relink: %s' % e)
        return 4
    for rel, where, old, new in changes:
        out('%s  %s: %s -> %s' % ('would' if args.dry_run else 'relinked', '%s: %s' % (rel, where), old, new))
    out('user relink: %d link(s) %s, from %s (%d rename(s) in its map)%s'
        % (len(changes), 'would change' if args.dry_run else 'rewritten', folder.name, len(renames),
           '' if args.dry_run or not changes else '; run `guide.py build` next'))
    return 0


def printable_stdout(stream=None):
    """Make standard output (or `stream`) write any text: UTF-8, errors replaced. A stream that cannot be set
    so (a StringIO, a stream already written to that refuses) is left as it is."""
    s = sys.stdout if stream is None else stream
    reconfigure = getattr(s, 'reconfigure', None)
    if reconfigure is None:
        return
    try:
        reconfigure(encoding='utf-8', errors='replace')
    except (ValueError, OSError, AttributeError):
        pass


def main(argv=None, names=None, extractors=None, runner=None, state=None, get=None):
    """`names`, `extractors`, `runner`, `state` and `get` are the tests' injections."""
    printable_stdout()
    argv = sys.argv[1:] if argv is None else list(argv)
    args = parse_args(argv)
    if args.cmd in ('build', 'check') and args.channel != 'live':
        # R-T2: the store is checked against live only; a ptu build leaves the store out (and so writes
        # no zip, no user file and no plan.json: R-T1)
        return (gcompile.cmd_build if args.cmd == 'build' else gcompile.cmd_check)(args, store=None)
    if args.cmd in ('build', 'check'):
        return gcompile.run(args)
    if args.cmd == 'patch':
        args.data_given = args.data
        return gpatch.run(args, runner=runner, names=names, state=state)
    if args.cmd == 'ref':
        return gref.cmd_fetch(args, get=get)
    if args.cmd == 'user':
        return cmd_relink(args)
    if args.cmd == 'kb' and args.kbcmd == 'diff':
        return cmd_kb_diff(args)
    if args.cmd == 'kb':
        args.injected = extractors is not None
        return cmd_kb_build(args, names=names, extractors=extractors)
    return cmd_status(args, extractors=extractors)


if __name__ == '__main__':
    sys.exit(main())
