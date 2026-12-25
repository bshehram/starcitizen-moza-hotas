"""scguide.patch - `guide.py patch [--from N] [--online]`: the whole patch day, in order (plan T854, 4.8;
R-K8, R-D2; stage C2).

Each step is an existing command, run as a child process with this Python from the project root and
unchanged (STEPS, in the order of root CLAUDE.md section 7 and plan 4.8):
   1 tools/gamedata.py check             reported only: a binding problem does not stop the knowledge base
   2 tools/gamedata.py catalog
   3 dashboard/reference/build_reference.py   stops by design when its hand-entered counts no longer
                                         match a new build: fix, then go on with --from 3
   4 tools/guide_catalog.py dashboard
   5 tools/guide_catalog.py blueprints
   6 dashboard/reference/site_places.py --check
   7 tools/guide.py kb build             copies each live table of an older build to game/prev first
   8 tools/guide.py kb diff
   9 tools/guide.py build
  10 tools/guide.py check
  11 tools/pages.py build               the pages that stand alone (docs/), from the tables of steps 3 to 5
With --online, after those (ONLINE): build_reference.py --fetch (UEX's commodity prices),
build_reference.py --fetch-pay (SCMDB's pay estimates) and guide.py ref fetch uex-items.

One line per step; at the first step that exits non-zero (step 1 aside) the run prints that command's own
output and stops, naming `--from N` to go on after the fix. Refused while StarCitizen.exe runs, before
any step (exit 3, R-K8). `patch` writes nothing itself: what the steps write under dashboard/ and docs/
they write as they always do (R-D2). At the end it lists the tracked files whose content the run changed, for the
lead to read and commit.

Exit codes: 0 every step passed (step 1 may have reported), 1 a step failed, 2 a usage error, 3 the game runs.
"""
import hashlib
import subprocess
import sys
import time
from pathlib import Path

from .kb import common

STEPS = [
    (['tools/gamedata.py', 'check'], False),
    (['tools/gamedata.py', 'catalog'], True),
    (['dashboard/reference/build_reference.py'], True),
    (['tools/guide_catalog.py', 'dashboard'], True),
    (['tools/guide_catalog.py', 'blueprints'], True),
    (['dashboard/reference/site_places.py', '--check'], True),
    (['tools/guide.py', 'kb', 'build'], True),
    (['tools/guide.py', 'kb', 'diff'], True),
    (['tools/guide.py', 'build'], True),
    (['tools/guide.py', 'check'], True),
    (['tools/pages.py', 'build'], True),
]
ONLINE = [
    (['dashboard/reference/build_reference.py', '--fetch'], True),
    (['dashboard/reference/build_reference.py', '--fetch-pay'], True),
    (['tools/guide.py', 'ref', 'fetch', 'uex-items'], True),
]


def steps(online=False, data=None):
    """[(argv after the interpreter, stops on failure)]; the Guide's own steps get --data when one is given."""
    out = []
    for argv, stops in STEPS + (ONLINE if online else []):
        argv = list(argv)
        if data and argv[0] == 'tools/guide.py':
            argv += ['--data', str(data)]
        out.append((argv, stops))
    return out


def run_child(argv, cwd):
    """(exit code, stdout and stderr as text) of one step."""
    try:
        r = subprocess.run([sys.executable] + argv, cwd=str(cwd), capture_output=True)
    except OSError as e:
        return 127, 'could not start: %s' % e
    text = (r.stdout or b'').decode('utf-8', 'replace') + (r.stderr or b'').decode('utf-8', 'replace')
    return r.returncode, text


def tracked_state(root):
    """{path: sha256 of the file or None}, of every path git reports changed or new, or None without git."""
    try:
        r = subprocess.run(['git', '-C', str(root), 'status', '--porcelain', '-z', '--untracked-files=all'],
                           capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    out = {}
    items = r.stdout.decode('utf-8', 'replace').split('\0')
    i = 0
    while i < len(items):
        e = items[i]
        i += 1
        if len(e) < 4:
            continue
        path = e[3:]
        if e[0] in 'RC':
            i += 1                                   # the rename's source follows
        p = Path(root) / path
        out[path] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    return out


def run(args, runner=None, names=None, state=None, out=print):
    """`runner(argv, cwd)` and `state(root)` are the tests' fakes; `names` an injected process list."""
    runner = runner or run_child
    state = state or tracked_state
    running = common.game_running(names)
    if running is not False:
        out('patch: %s, so no step runs. Run it again with the game closed.'
            % ('Star Citizen is running' if running else 'the process list could not be read'))
        return 3
    plan = steps(args.online, getattr(args, 'data_given', None))
    if not 1 <= args.start <= len(plan):
        out('patch: --from takes 1 to %d' % len(plan))
        return 2
    root = common.ROOT
    before = state(root)
    failed = None
    for n, (argv, stops) in enumerate(plan, 1):
        if n < args.start:
            continue
        t0 = time.monotonic()
        code, text = runner(argv, root)
        line = '[%d/%d] %s' % (n, len(plan), ' '.join(argv))
        if code == 0:
            out('%s: ok (%.1f s)' % (line, time.monotonic() - t0))
            continue
        out('%s: exit %d (%.1f s)%s' % (line, code, time.monotonic() - t0, '' if stops else ', reported, the run goes on'))
        out('  --- its output ---')
        for x in text.rstrip('\n').split('\n'):
            out('  ' + x)
        if stops:
            failed = n
            break
    after = state(root)
    if before is not None and after is not None:
        moved = sorted(p for p, h in after.items() if before.get(p, 'absent') != h)
        out('Files this run changed (git reports them changed; read, then commit): %s'
            % (', '.join(moved) if moved else 'none'))
    if failed:
        out('patch: step %d failed. Fix it, then: python tools/guide.py patch --from %d%s'
            % (failed, failed, ' --online' if args.online else ''))
        return 1
    out('patch: done')
    return 0
