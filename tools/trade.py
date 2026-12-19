"""trade.py: prices, best buyers and sellers, and trade routes from open community data (plan T931).

    python tools/trade.py prices <place> [--commodity C] [--all]
    python tools/trade.py find <commodity> (--buy | --sell) [--system S] [--near PLACE] [--top N]
    python tools/trade.py routes --ship SHIP [--from PLACE] [--scu N] [--max-box N] [--qt-speed MM_S]
            [--budget AUEC | --local-budget AUEC] [--systems a,b|all] [--legs 1|2|both] [--sort hour|profit] [--top N]
            [--illegal] [--any-stock] [--unconfirmed] [--auto-load] [--stations-only] [--no-cd | --cd-file FILE]
            [--no-start]
    python tools/trade.py market [--systems a,b|all] [--auto-load] [--stations-only] [--illegal]
            [--unconfirmed] [--min-change PCT] [--top N]
    python tools/trade.py sell --hold NAME=SCU [--hold NAME=SCU ...] [--ship SHIP] [--from PLACE | --no-start]
            [--systems a,b|all] [--auto-load] [--stations-only] [--illegal] [--unconfirmed] [--top N]
            [--no-cd | --cd-file FILE ...]
    python tools/trade.py margins [--system S] [--sort scu|pct] [--top N] [--auto-load] [--stations-only]
            [--illegal] [--unconfirmed] [--any-stock] [--no-cd | --cd-file FILE ...]
    python tools/trade.py list (places | commodities | ships) [--system S]
    python tools/trade.py status
    python tools/trade.py refresh [--full]
    every command: [--json] [--offline] [--refresh] [--max-age-days N] [--show-left-out] [--cache DIR]
                   [--now ISO] [--game-dir DIR] [--store FILE]

Sources: sc-trade.tools' open player reports (SCTT), UEX's open API (UEX), SC CargoDeck's open player
reports (CD), cached in `guide/data/ref/trade/` (git-ignored). Never the site's token endpoints and
never a browser: those answers are the part sc-trade.tools licenses (plan T931 section 2).

Exit codes (R-O6): 0 answered from data within its expiry; 2 bad arguments or a name that did not
resolve (the candidates are listed); 3 no usable data, or a command not built yet; 4 answered, with a
source that failed: an expired cache, or (`routes`) CargoDeck's route finder not answering (the first
line is `WARNING: ...`).

`routes` asks SC CargoDeck's route finder once (plan T938 R-K, R-V: `fetch.ask_cargodeck`, at most one
POST, none within 5 minutes for the same arguments, none with `--offline`), checks each of its rows
against the reader's own figures (`sctrade.cdcheck`) and prints that table first (`sctrade.render_cd`),
then the reader's own. `--no-cd` leaves CargoDeck out (the command as before plan T938); `--cd-file FILE`
reads a saved answer instead of asking. A CargoDeck failure never changes the reader's tables.
`--budget N` caps every load at what N aUEC buys and is sent to CargoDeck as its `budget`; `--local-budget N`
(plan T1000 T1, what SC Dashboard's trade desk passes the live balance as) caps the reader's own loads the same
way but never leaves the PC: CargoDeck is asked with no cap (`cargodeck.NO_BUDGET`), and its rows are cut to
the budget here (`cargodeck.apply_budget`), worked out again and ranked again.
`routes --no-start` (plan T943 R-T4) ranks with no known start: not with `--from` (exit 2), the store's
place is not read, `start` is null, no row counts a trip to its first terminal, and `--systems` defaults
to all systems (with a start, to the start's).

`market` (plan T943 R-T1, R-T2; `sctrade.market`) lists the commodities whose best sell price is
furthest from UEX's own average at that terminal, largest change first; exit codes as `find`'s.

`sell` (plan T964 H-T1 to H-T8; `sctrade.sell`, `sctrade.render_sell`) answers "where does this load
sell": SC CargoDeck's `get_commodity_prices` for each commodity (`fetch.ask_prices`: one POST and one
retry at most per commodity, none within 5 minutes for the same arguments, none with `--offline`; the
request carries the commodity's name, `auto_load_only` and `limit` alone), each row checked against the
reader's own figures, then the reader's own sell figures. At most 3 `--hold`; exit 2 for a bad one; exit 4
when CargoDeck did not answer for a hold. `--cd-file` (once per commodity) reads saved answers.

`margins` (plan T998 M-T1 to M-T9; `sctrade.margins`, `sctrade.render_margins`) ranks, with no ship, the
best margins (sell less buy a SCU, before fees) inside `--system` and from it to the other systems (anywhere
mode without it: inside one system, and between systems), one row a trade, from the reader's own figures;
SC CargoDeck's route finder, asked for its margin order (`fetch.ask_margins`: one ask for the system and one
for each other system, or one for every system; each the one POST and one retry at most, none within 5
minutes for the same arguments, none with `--offline` or `--no-cd`; the request carries a star system's
name and nothing else of the user's), cross-checks it beside each row and in `above`. `--cd-file` once an
ask, in the asks' order. Exit 2 for an unknown `--system`, `--top` below 1 or a `--cd-file` too many; 4 when
an ask that was due got no answer.

Seams with the other stages (R-C3), lazily imported so that a missing module answers "not built yet":
- stage C: `sctrade.fetch.ensure_fresh(cache_dir, now, prices=..., full=...) -> {source: state}`, the
  states of R-O4 (`fetched_utc`, `reports`, `newest_utc`, `state`, `error`; a state may also carry
  `note`, printed by `refresh`). Called before every command but with `--offline`.
- stage B: `sctrade.routes.build(dataset, ship, start, options) -> dict` and
  `sctrade.render_routes.text(result) -> str`. `ship` is `Dataset.ship(...)`'s dict (`name`,
  `game_key`, `cargo_scu` and `cargo_how`, `max_box` and `max_box_how`, `qt_speed` in m/s with
  `qt_how` and `qt_drive`, `at` and `at_how`); `start` is {"place": place key, "name", "how":
  "--from" or "store"}, or None with `--no-start`; `options` is {"budget", "systems" (a list of system names), "legs" ("1",
  "2" or "both"), "sort" ("hour" or "profit"), "top", "illegal", "any_stock", "unconfirmed", "auto_load",
  "stations_only"}. trade.py checks the
  cargo size (exit 2 asking for --scu) and the start (exit 2 asking for --from) first, sets the
  result's `command`, `args`, `generated_utc`, `sources` and `warnings`, and `data_line` (the
  `Data:` line, for the text; left out of `--json`).
"""
import argparse
import datetime as dt
import importlib
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sctrade import cache, game, model, names, render  # noqa: E402

REPO = Path(__file__).resolve().parent.parent


def printable_stdout(stream=None):
    """UTF-8, errors replaced (R-O7: a redirected stdout on Windows is cp1252), and `\\n` line ends
    on every system, so the output is the same bytes everywhere (the fixture's expected files)."""
    s = sys.stdout if stream is None else stream
    try:
        s.reconfigure(encoding='utf-8', errors='replace', newline='\n')
    except (AttributeError, ValueError, OSError):
        pass


def optional(module, stage):
    """The module, or None while it is not built yet (only that module missing counts)."""
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as e:
        if e.name == module:
            return None
        raise


def parse_args(argv):
    common = argparse.ArgumentParser(add_help=False)
    for flag in ('--json', '--offline', '--refresh', '--show-left-out'):
        common.add_argument(flag, action='store_true')
    common.add_argument('--max-age-days', type=float, default=30)
    common.add_argument('--cache', default=None)
    common.add_argument('--now', default=None)
    common.add_argument('--game-dir', default=None)
    common.add_argument('--store', default=None)
    p = argparse.ArgumentParser(prog='trade.py', description='Prices and routes from open trade data.')
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('prices', parents=[common])
    a.add_argument('place')
    a.add_argument('--commodity')
    a.add_argument('--all', action='store_true')
    a = sub.add_parser('find', parents=[common])
    a.add_argument('commodity')
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument('--buy', action='store_true')
    g.add_argument('--sell', action='store_true')
    a.add_argument('--system')
    a.add_argument('--near')
    a.add_argument('--top', type=int, default=10)
    a.add_argument('--unconfirmed', action='store_true')    # R-O8: also the figures no other source backs
    a = sub.add_parser('routes', parents=[common])
    a.add_argument('--ship', required=True)
    a.add_argument('--from', dest='start')
    a.add_argument('--scu', type=int)
    a.add_argument('--max-box', type=int)
    a.add_argument('--qt-speed', type=float)
    g = a.add_mutually_exclusive_group()
    g.add_argument('--budget', type=int)                    # typed by the user: also sent to CargoDeck
    g.add_argument('--local-budget', type=int)              # T1000 T1: applied here only (the desk's balance)
    a.add_argument('--systems')
    a.add_argument('--legs', choices=('1', '2', 'both'), default='both')
    a.add_argument('--sort', choices=('hour', 'profit'), default='hour')
    a.add_argument('--top', type=int, default=10)
    a.add_argument('--illegal', action='store_true')
    a.add_argument('--any-stock', action='store_true')
    a.add_argument('--unconfirmed', action='store_true')    # R-R1: also legs on figures no other source backs
    a.add_argument('--auto-load', action='store_true')      # T938 R-A1: only terminals UEX marks auto-load
    a.add_argument('--stations-only', action='store_true')  # T938 R-A2: no outposts
    a.add_argument('--no-start', action='store_true')       # T943 R-T4: rank with no known start
    g = a.add_mutually_exclusive_group()
    g.add_argument('--no-cd', action='store_true')          # T938 R-V7: CargoDeck not asked, its table not printed
    g.add_argument('--cd-file')                             # T938 R-V7: CargoDeck's table from a saved answer
    a = sub.add_parser('sell', parents=[common])            # T964 H-T1
    a.add_argument('--hold', action='append', required=True)
    a.add_argument('--ship')
    a.add_argument('--from', dest='start')
    a.add_argument('--no-start', action='store_true')
    a.add_argument('--systems')
    for flag in ('--auto-load', '--stations-only', '--illegal', '--unconfirmed'):
        a.add_argument(flag, action='store_true')
    a.add_argument('--top', type=int, default=6)
    g = a.add_mutually_exclusive_group()
    g.add_argument('--no-cd', action='store_true')
    g.add_argument('--cd-file', action='append')
    a = sub.add_parser('margins', parents=[common])         # T998 M-T1
    a.add_argument('--system')
    a.add_argument('--sort', choices=('scu', 'pct'), default='scu')
    a.add_argument('--top', type=int, default=3)
    for flag in ('--auto-load', '--stations-only', '--illegal', '--unconfirmed', '--any-stock'):
        a.add_argument(flag, action='store_true')
    g = a.add_mutually_exclusive_group()
    g.add_argument('--no-cd', action='store_true')
    g.add_argument('--cd-file', action='append')
    a = sub.add_parser('market', parents=[common])          # T943 R-T1
    a.add_argument('--systems')
    for flag in ('--auto-load', '--stations-only', '--illegal', '--unconfirmed'):
        a.add_argument(flag, action='store_true')
    a.add_argument('--min-change', type=float, default=2.0)
    a.add_argument('--top', type=int, default=10)
    a = sub.add_parser('list', parents=[common])
    a.add_argument('what', choices=('places', 'commodities', 'ships'))
    a.add_argument('--system')
    sub.add_parser('status', parents=[common])
    a = sub.add_parser('refresh', parents=[common])
    a.add_argument('--full', action='store_true')
    return p.parse_args(argv)


class Usage(Exception):
    pass


def now_of(args):
    if args.now is None:
        return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    t = cache.parse_utc(args.now)
    if t is None:
        raise Usage(f'--now is not an ISO time: {args.now}')
    return t


def check_options(args):
    """Options that conflict or are out of range: exit 2 before anything is fetched or read."""
    if args.cmd == 'routes' and args.no_start and args.start:
        raise Usage('--no-start cannot be given with --from: give one or the other.')   # T943 R-T4
    if args.cmd == 'sell':                                  # T964 H-T1
        if args.no_start and args.start:
            raise Usage('--no-start cannot be given with --from: give one or the other.')
        if args.top < 1:
            raise Usage(f'--top must be 1 or more: {args.top}')
        sell = importlib.import_module('sctrade.sell')
        if len(args.hold) > sell.MAX_HOLDS:
            raise Usage(f'At most {sell.MAX_HOLDS} --hold: {len(args.hold)} given.')
        try:
            args.holds = [sell.parse_hold(h) for h in args.hold]
        except ValueError as e:
            raise Usage(str(e))
    if args.cmd == 'margins' and args.top < 1:              # T998 M-T1
        raise Usage(f'--top must be 1 or more: {args.top}')
    if args.cmd == 'market':
        if not math.isfinite(args.min_change) or args.min_change < 0:
            raise Usage(f'--min-change must be a percent of 0 or more: {args.min_change:g}')
        if args.top < 1:
            raise Usage(f'--top must be 1 or more: {args.top}')


def systems_for(ds, text, default):
    """The system names of `--systems a,b|all`; `default` when it is not given."""
    if text in (None, ''):
        return default
    if text.strip().lower() == 'all':
        return sorted({p['system'] for p in ds.places.values() if p['system']})
    return [ds.resolve_system(s.strip()) for s in text.split(',') if s.strip()]


def warnings_for(ds, reason):
    """R-O6: one `WARNING:` line per source whose price data is past its expiry."""
    out = []
    for s in cache.SOURCES:
        v = ds.sources[s]
        if v['state'] == 'expired':
            f = ds.files[cache.PRICE_FILE[s]]
            age = render.age_text(f['age_s'] / 3600, None)
            why = v.get('error') or reason
            out.append(f'WARNING: {s} could not be refreshed ({why}); its data is {age} old')
    return out


def main(argv=None, tz=None, out=None):
    """Run one command; returns the exit code. `tz` fixes the zone of local times (the tests)."""
    out = out or sys.stdout
    if out is sys.stdout:
        printable_stdout()

    def say(text=''):
        out.write(text + '\n')

    try:
        args = parse_args(sys.argv[1:] if argv is None else list(argv))
    except SystemExit as e:
        return 2 if e.code else 0
    try:
        now = now_of(args)
        check_options(args)
    except Usage as e:
        say(str(e))
        return 2
    cache_dir = Path(args.cache) if args.cache else cache.DEFAULT_DIR
    fetch = optional('sctrade.fetch', 'C')
    if args.cmd == 'refresh' and fetch is None:
        say('refresh: not built yet (stage C)')
        return 3
    if args.cmd == 'routes' and (optional('sctrade.routes', 'B') is None or
                                 optional('sctrade.render_routes', 'B') is None):
        say('routes: not built yet (stage B)')
        return 3
    states = None
    if fetch is not None and not args.offline:
        states = fetch.ensure_fresh(cache_dir, now, prices=args.refresh or args.cmd == 'refresh',
                                    full=getattr(args, 'full', False))
    if args.cmd == 'refresh':
        return report_refresh(states or {}, say)
    tables = game.load_paths(game.paths(args.game_dir, args.store))
    ds = model.load(cache_dir, now, args.max_age_days, game=tables)
    if states:
        for s, st in states.items():
            if s in ds.sources and isinstance(st, dict):
                ds.sources[s]['state'] = st.get('state', ds.sources[s]['state'])
                ds.sources[s]['error'] = st.get('error')
    reason = '--offline' if args.offline else 'fetching not built yet (stage C)'
    warnings = warnings_for(ds, reason)
    jargs = {k: v for k, v in vars(args).items() if k not in ('cmd',)}
    try:
        return run(args, ds, now, warnings, jargs, tz, say, cache_dir)
    except names.Unresolved as e:
        say(str(e))
        return 2


def no_data(ds, cache_dir, needed, say):
    missing = [s for s in needed if ds.sources[s]['state'] == 'missing']
    if len(missing) < len(needed):
        return None
    for s in missing:
        err = ds.sources[s].get('error')
        say(f"No usable data: {s} has no cache in {cache_dir} ({err or 'never fetched'}).")
    say('Run `python tools/trade.py refresh` first.')
    return 3


def finish(args, ds, warnings, lines, doc, say):
    if args.json:
        say(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=False))
    else:
        for w in warnings:
            say(w)
        for line in lines:
            say(line)
    return 4 if warnings else 0


def run(args, ds, now, warnings, jargs, tz, say, cache_dir):
    if args.cmd == 'status':
        fetch = optional('sctrade.fetch', 'C')
        cd = (render.cd_status(fetch.cd_entries(cache_dir), ds.now, fetch.CD_FRESH_S)    # T938 R-V9
              if fetch else None)
        if args.json:
            doc = render.json_doc('status', jargs, ds, [], warnings)
            doc['files'] = ds.files
            doc['alone'] = ds.alone
            doc['figures_one_scan'] = render.one_scan_count(ds)
            doc['cd_route_finder'] = cd
            say(json.dumps(doc, ensure_ascii=False, indent=1))
        else:
            for w in warnings:
                say(w)
            try:
                label = Path(cache_dir).resolve().relative_to(REPO).as_posix()
            except ValueError:
                label = str(cache_dir)
            for line in render.status(ds, label, tz, cd):
                say(line)
        return 4 if warnings else 0
    if args.cmd in ('prices', 'find', 'list', 'market', 'sell', 'margins'):
        code = no_data(ds, cache_dir, cache.SOURCES, say)
        if code:
            return code
    if args.cmd == 'market':
        return run_market(args, ds, warnings, tz, say)
    if args.cmd == 'sell':
        return run_sell(args, ds, warnings, tz, say, cache_dir)
    if args.cmd == 'margins':
        return run_margins(args, ds, warnings, tz, say, cache_dir)
    if args.cmd == 'prices':
        terms = ds.resolve_place(args.place)
        c = ds.resolve_commodity(args.commodity) if args.commodity else None
        lines, rows, mis = render.prices(ds, terms, c, args.all, args.show_left_out, tz)
        doc = render.json_doc('prices', jargs, ds, rows, warnings, mis)
        return finish(args, ds, warnings, lines, doc, say)
    if args.cmd == 'find':
        c = ds.resolve_commodity(args.commodity)
        system = ds.resolve_system(args.system) if args.system else None
        near = None
        if args.near:
            near = ds.terminals[ds.resolve_place(args.near)[0]]['place']
        lines, rows, mis, hidden = render.find(ds, c, 'buy' if args.buy else 'sell', system, near, args.top,
                                               args.show_left_out, tz, args.unconfirmed)
        doc = render.json_doc('find', jargs, ds, rows, warnings, mis, hidden)
        return finish(args, ds, warnings, lines, doc, say)
    if args.cmd == 'list':
        system = ds.resolve_system(args.system) if args.system else None
        if args.what == 'places':
            lines, rows = render.list_places(ds, system, tz)
        elif args.what == 'commodities':
            lines, rows = render.list_commodities(ds, system, tz)
        else:
            lines, rows = render.list_ships(ds, tz)
        return finish(args, ds, warnings, lines, render.json_doc('list', jargs, ds, rows, warnings), say)
    if args.cmd == 'routes':
        return run_routes(args, ds, warnings, jargs, tz, say, cache_dir)
    raise AssertionError(args.cmd)


def run_routes(args, ds, warnings, jargs, tz, say, cache_dir):
    for s in ('SCTT', 'UEX'):
        if ds.sources[s]['state'] == 'missing':
            say(f"No usable data: {s} has no cache in {cache_dir} ({ds.sources[s].get('error') or 'never fetched'});"
                ' routes need it (UEX for legality, SCTT for the reports).')
            return 3
    ship = ds.ship(args.ship, args.scu, args.max_box, args.qt_speed)
    if not ship['cargo_scu']:
        say(f"The cargo size of {ship['name']} is not known [game]: give it with --scu N.")
        return 2
    if args.no_start:               # T943 R-T4: no start, and the store's place is not read
        ship = dict(ship, at=None, at_how=None)
        start = None
    elif args.start:
        place = ds.terminals[ds.resolve_place(args.start)[0]]['place']
        start = {'place': place, 'name': ds.places[place]['name'], 'how': '--from'}
    elif ship['at']:
        start = {'place': ship['at'], 'name': ds.places[ship['at']]['name'], 'how': 'store'}
    else:
        say(f"Where {ship['name']} is is not known (the store does not say): give it with --from PLACE.")
        return 2
    sp = ds.places[start['place']] if start else None
    every = systems_for(ds, 'all', None)
    systems = systems_for(ds, args.systems, every if sp is None else ([sp['system']] if sp['system'] else []))
    if args.local_budget is not None and args.local_budget < 1:
        say('--local-budget must be a whole number of aUEC, 1 or more.')
        return 2
    # Plan T1000 T1: where the two budgets part. Both cap the reader's own loads here (`options`). A
    # `--budget` the user typed is theirs to send, so CargoDeck gets it as its `budget` too; a
    # `--local-budget` is the dashboard's live balance, read from the game's telemetry stream, which CIG's
    # licence keeps on this PC (section 5): CargoDeck is asked with none (`cd_options`, so `NO_BUDGET`) and
    # its rows are cut to it here (`cargodeck.apply_budget`, below).
    local = args.local_budget
    budget = args.budget if local is None else local
    options = {'budget': budget, 'systems': systems, 'legs': args.legs, 'sort': args.sort, 'top': args.top,
               'illegal': args.illegal, 'any_stock': args.any_stock, 'unconfirmed': args.unconfirmed,
               'auto_load': args.auto_load, 'stations_only': args.stations_only}
    cd_options = options if local is None else dict(options, budget=None)
    routes = importlib.import_module('sctrade.routes')
    render_routes = importlib.import_module('sctrade.render_routes')
    result = routes.build(ds, ship, start, options)
    base = render.json_doc('routes', jargs, ds, [], warnings)
    for k in ('command', 'args', 'generated_utc', 'sources', 'warnings'):
        result[k] = base[k]
    for k in ('rows', 'left_out', 'time_model'):
        result.setdefault(k, base[k])
    cd = None if args.no_cd else ask_cd(args, ds, ship, cd_options, cache_dir)
    cdcheck = importlib.import_module('sctrade.cdcheck')
    render_cd = importlib.import_module('sctrade.render_cd')
    if cd is not None and local is not None and cd['state'] in cdcheck.ANSWERED:
        cd = importlib.import_module('sctrade.cargodeck').apply_budget(cd, local, args.sort)
    checked = None if cd is None else cdcheck.check(ds, cd, ship, start, cd_options)
    failed = cd is not None and cd['state'] not in cdcheck.ANSWERED + ('skipped',)     # R-V8
    if args.json:
        doc = {k: v for k, v in result.items() if k != 'data_line'}
        if checked is not None:
            doc['cargodeck'] = cdcheck.public(checked)     # R-V6
        if failed:
            doc['warnings'] = [render_cd.warning(cd['reason'])] + list(doc['warnings'])
        say(json.dumps(doc, ensure_ascii=False, indent=1))
    else:
        result['data_line'] = render.data_line(ds, tz)
        if failed:
            say(render_cd.warning(cd['reason']))
        for w in warnings:
            say(w)
        if cd is not None and cd['state'] == 'skipped':
            say(render_cd.not_asked(cd.get('note')))
        elif checked is not None and not failed:
            say(render_cd.text(checked, tz))
            say()
        say(render_routes.text(result).rstrip('\n'))
    return 4 if warnings or failed else 0


def run_market(args, ds, warnings, tz, say):
    """T943 R-T1, R-T2: `market`, through `sctrade.market`; exit codes as `find`'s."""
    market = importlib.import_module('sctrade.market')
    options = {'systems': systems_for(ds, args.systems, systems_for(ds, 'all', None)),
               'auto_load': args.auto_load, 'stations_only': args.stations_only, 'illegal': args.illegal,
               'unconfirmed': args.unconfirmed, 'min_change': args.min_change, 'top': args.top}
    result = market.build(ds, options)
    base = render.json_doc('market', {}, ds, [], warnings)
    for k in ('generated_utc', 'sources', 'warnings'):
        result[k] = base[k]
    return finish(args, ds, warnings, market.text(result, ds, tz), result, say)


def run_sell(args, ds, warnings, tz, say, cache_dir):
    """T964 H-T1 to H-T6: `sell`, through `sctrade.sell` and `sctrade.render_sell`."""
    sell = importlib.import_module('sctrade.sell')
    render_sell = importlib.import_module('sctrade.render_sell')
    cargodeck = importlib.import_module('sctrade.cargodeck')
    holds = []
    for name, scu in args.holds:
        key = ds.resolve_commodity(name)
        if key in [k for k, _s in holds]:
            say(f"--hold {ds.commodities[key]['name']} is given twice.")
            return 2
        holds.append((key, scu))
    ship = ds.ship(args.ship) if args.ship else None
    if args.no_start:
        start = None
    elif args.start:
        place = ds.terminals[ds.resolve_place(args.start)[0]]['place']
        start = {'place': place, 'name': ds.places[place]['name'], 'how': '--from'}
    elif ship and ship['at']:
        start = {'place': ship['at'], 'name': ds.places[ship['at']]['name'], 'how': 'store'}
    else:
        say('Where the load starts from is not known: give it with --from PLACE, or --no-start.')
        return 2
    options = {'systems': systems_for(ds, args.systems, []), 'auto_load': args.auto_load,
               'stations_only': args.stations_only, 'illegal': args.illegal, 'unconfirmed': args.unconfirmed,
               'top': args.top}
    answers = {}
    files = []
    for f in args.cd_file or []:
        a = cargodeck.load_prices_file(f)
        files.append(a)
    for key, _scu in holds:
        name = ds.commodities[key]['name']
        if args.no_cd:
            answers[key] = cargodeck.prices_result('off', '--no-cd')
        elif args.cd_file:
            hit = next((a for a in files if a['commodity'] and names.norm_commodity(a['commodity']) == key), None)
            failed = next((a for a in files if a['state'] == 'failed'), None)
            answers[key] = hit or failed or cargodeck.prices_result('skipped', 'no --cd-file for this commodity')
        else:
            try:
                cd_args = cargodeck.price_args(name, args.auto_load)
            except ValueError as e:
                answers[key] = cargodeck.prices_result('failed', f'arguments: {cargodeck.clean(str(e), 120)}')
                continue
            fetch = optional('sctrade.fetch', 'C')
            answers[key] = fetch.ask_prices(cache_dir, ds.now, cd_args, offline=args.offline)
    result = sell.build(ds, holds, ship, start, options, answers)
    base = render.json_doc('sell', {}, ds, [], warnings)
    failed = [h for h in result['holds'] if sell.failed(h)]
    lines = [f"WARNING: CargoDeck did not answer for {h['commodity']} ({h['cargodeck']['reason']}); "
             "its rows below are the reader's own" for h in failed]
    result['generated_utc'] = base['generated_utc']
    result['sources'] = base['sources']
    result['warnings'] = lines + list(warnings)
    result['time_model'] = base['time_model']
    if args.json:
        say(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        for w in result['warnings']:
            say(w)
        result['data_line'] = render.data_line(ds, tz)
        say(render_sell.text(result, tz, ds.now))
    return 4 if result['warnings'] else 0


def run_margins(args, ds, warnings, tz, say, cache_dir):
    """T998 M-T1 to M-T9: `margins`, through `sctrade.margins` and `sctrade.render_margins`."""
    margins = importlib.import_module('sctrade.margins')
    render_margins = importlib.import_module('sctrade.render_margins')
    cargodeck = importlib.import_module('sctrade.cargodeck')
    system = None
    if args.system is not None:
        by_lower = {p['system'].lower(): p['system'] for p in ds.places.values() if p['system']}
        system = by_lower.get(args.system.strip().lower())
        if system is None:
            say(f'unknown system {args.system}')
            return 2
    asks = margins.plan_asks(system)
    if args.cd_file and len(args.cd_file) > len(asks):
        say(f'--cd-file is given {len(args.cd_file)} times; this run makes {len(asks)} asks.')
        return 2
    files = [cargodeck.load_file(f) for f in args.cd_file or []]
    fetch = None if args.no_cd or args.cd_file else optional('sctrade.fetch', 'C')
    for i, a in enumerate(asks):
        if args.no_cd:
            a['answer'] = cargodeck.result('off', '--no-cd')
        elif not a['known']:
            a['answer'] = cargodeck.result('not asked', f"CargoDeck knows no system {a['from']}")
        elif args.cd_file:
            a['answer'] = files[i] if i < len(files) else cargodeck.result('not asked', 'no --cd-file for this ask')
        elif fetch is None:
            a['answer'] = cargodeck.result('not asked', 'fetching not built yet (stage C)')
        else:
            cd_args = cargodeck.margin_args(args.sort, args.auto_load, args.stations_only, args.illegal,
                                            system=a['system'], pair=a['pair'])
            a['answer'] = fetch.ask_margins(cache_dir, ds.now, cd_args, offline=args.offline)
    options = {'system': system, 'sort': args.sort, 'top': args.top, 'auto_load': args.auto_load,
               'stations_only': args.stations_only, 'illegal': args.illegal, 'unconfirmed': args.unconfirmed,
               'any_stock': args.any_stock}
    result = margins.build(ds, options, asks)
    base = render.json_doc('margins', {}, ds, [], warnings)
    lines = [f"WARNING: CargoDeck did not answer for {margins.ask_label(a)} ({a['reason']}); that list is not "
             "cross-checked" for a in margins.failed_asks(result)]
    result['generated_utc'] = base['generated_utc']
    result['sources'] = base['sources']
    result['warnings'] = lines + list(warnings)
    if args.json:
        say(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        for w in result['warnings']:
            say(w)
        for line in render_margins.text(result, ds, tz):
            say(line)
    return 4 if result['warnings'] else 0


def ask_cd(args, ds, ship, options, cache_dir):
    """R-K8's dict: from `--cd-file`, or `fetch.ask_cargodeck` (one POST at most; the cache with
    `--offline`). Arguments CargoDeck cannot take are a `failed` answer with the reason."""
    cargodeck = importlib.import_module('sctrade.cargodeck')
    if args.cd_file:
        return cargodeck.load_file(args.cd_file)
    try:
        cd_args = cargodeck.args_for(ship, options)
    except ValueError as e:
        return cargodeck.result('failed', f'arguments: {cargodeck.clean(str(e), 120)}')
    fetch = optional('sctrade.fetch', 'C')
    if fetch is None:
        return cargodeck.result('skipped', 'fetching not built yet (stage C)', args=cd_args)
    scu = ship['cargo_scu'] if ship.get('cargo_how') != '--scu' else None
    return fetch.ask_cargodeck(cache_dir, ds.now, cd_args, offline=args.offline, scu=scu)


def report_refresh(states, say):
    code = 0
    for s in cache.SOURCES:
        st = states.get(s) or {}
        line = f"{s}: {st.get('state', '?')}"
        if st.get('note'):
            line += f" - {st['note']}"
        if st.get('error'):
            line += f" - error: {st['error']}"
            code = max(code, 3 if st.get('state') == 'missing' else 4)
        say(line)
    return code


if __name__ == '__main__':
    sys.exit(main())
