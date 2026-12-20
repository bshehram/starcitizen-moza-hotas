"""SC Guide: what the contract boards and guilds add to the pages (T1077; the joins are scguide/boards.py's).

One record kind of its own (`board`, in the table `contracts`) and lines added to the pages of a contract, an
organization, a place, a blueprint and a pool with `add()`, so that each table's own declaration stays where it is.
display.py imports this module at its end, after display_core and display_items.
"""
from scguide import display as D, display_core as C

fmt, link_cell = D.fmt, D.link_cell


def add(table, kind, text, top=False):
    """Lines added to a declared page: after its own blocks, or before them (`top`; the head facts stay in order)."""
    lines = [x.strip() for x in text.strip().splitlines() if x.strip() and not x.strip().startswith('#')]
    D.DECL[(table, kind)] = lines + D.DECL[(table, kind)] if top else D.DECL[(table, kind)] + lines


# the columns of a list of contracts: key, label; a column whose rows are all empty is left out
JOB = (('contract', 'Contract'), ('company', 'Company'), ('board', 'Taken at'), ('job', 'Job'), ('where', 'Where'),
       ('asks', 'Standing asked first'), ('pays', 'Standing it pays'), ('chance', 'Chance the pool is paid'))
JOB_KEYS = [k for k, _l in JOB]


def contract_cell(ctx, addr, job):
    """The contract as a link; a title the game fills in only when it offers the job is named by the job itself."""
    title = D.mission_title(ctx.name.get(addr) or '')
    if title.startswith('[') and title.endswith(']') and title.count('[') == 1:
        title = '%s (the game names it when offered)' % (str(job).split(':')[0] if job else 'A job')
    return [['l', addr, title]] if addr in ctx.name else fmt(addr)


def job_table(ctx, cap, jobs):
    rows = []
    for j in jobs or []:
        row = []
        for k in JOB_KEYS:
            v = j.get(k)
            if k == 'contract':
                row.append(contract_cell(ctx, v, j.get('job')))
            elif k in ('company', 'board') and v in ctx.name:
                row.append(link_cell(v, ctx.name))
            elif k == 'chance' and isinstance(v, (int, float)):
                row.append('%s %%' % D.num(round(v * 100, 2)))
            else:
                row.append(fmt(v))
        rows.append(row)
    keep = [i for i in range(len(JOB)) if any(r[i] is not None for r in rows)]
    return C.table_block(cap, [JOB[i][1] for i in keep], [[r[i] for i in keep] for r in rows], ['l'] * len(keep))


def rank_title(r):
    """'Contracts opened at Contractor (from 1,550)'; a rank that starts at 0 or under is where everyone begins."""
    start = r.get('from')
    if isinstance(start, (int, float)) and start > 0:
        return 'Contracts opened at %s (from %s)' % (r.get('name'), D.num(start))
    return 'Contracts open from the start (%s)' % r.get('name')


def place_rows(ctx, halls):
    cell = lambda v: link_cell(v, ctx.name) if v in ctx.name else fmt(v)
    return [[cell(h.get('site')), cell(h.get('town')), cell(h.get('region'))] for h in halls or []]


# ------------------------------------------------------------------------------------------ a board
@C.custom('board_halls', ['halls[].town', 'halls[].site', 'halls[].region'])
def board_halls(table, node, ctx):
    return C.table_block('Where it stands', ['The hall is at', 'Town', 'Region'], place_rows(ctx, node.data.get('halls')))


@C.custom('board_jobs', ['jobs[].' + k for k in JOB_KEYS])
def board_jobs(table, node, ctx):
    """Its contracts, the ones that ask for no standing first."""
    return job_table(ctx, 'Contracts it hands out', node.data.get('jobs'))


D.decl('contracts', 'board', '''
head what | What it is
head guild | Guild
head stands | Stands in
stats In numbers
group Contracts
contracts | Contracts it hands out |
free | Asking for no standing first |
mobiglas | Offered in the mobiGlas too |
custom board_jobs
custom board_halls
''')
D.CATEGORY.setdefault('contracts', ('col', 'kind'))
D.KIND_APART['contracts'] = tuple(D.KIND_APART.get('contracts', ())) + ('board',)
D.KIND_WORDS['board'] = ('Contract boards', 'Contract board')
D.GAME_BUILT['board'] = 'game'

# ------------------------------------------------------------------------------------------ a contract
add('contracts', 'contract', '''
stats Taken at
group The board
taken.board | Contract board |
taken.stands | Stands in |
taken.mobiglas | Offered in the mobiGlas too |
group The job
taken.reach | How far off |
taken.people | Whose site |
taken.size | Size of the site |
taken.target | The target stands |
taken.sites | Sites like it (inferred) |
taken.regions | By region |
group The guild
taken.guild | Counts for |
taken.guild_rank | Guild rank asked |
taken.guild_rep | Guild standing paid | reputation points
''', top=True)


# ------------------------------------------------------------------------------------------ a guild, a company
@C.custom('guild_work', ['work.ranks[].%s' % k for k in ('name', 'from', 'opens', 'at_boards', 'jobs')]
          + ['work.ranks[].jobs[].' + k for k in JOB_KEYS]
          + ['work.companies[].%s' % k for k in ('company', 'contracts', 'at_boards')]
          + ['work.halls[].%s' % k for k in ('town', 'site', 'region')] + ['work.ladder'])
def guild_work(table, node, ctx):
    """The ranks and what each opens, then the contracts under the rank that opens them, the companies and the halls."""
    w = node.data.get('work') or {}
    ranks = w.get('ranks') or []
    said = None
    if ranks and not any(r.get('opens') for r in ranks):
        said = 'No contract in this build asks for or pays this standing.'
    elif any((r.get('opens') or 0) > len(r.get('jobs') or []) for r in ranks):
        said = ('Listed here: the contracts of the contract boards, and those that count for a guild. The mobiGlas has '
                'the rest: all of them are under Contracts in the links.')
    out = [C.table_block('Ranks (%s)' % (w.get('ladder') or 'standing'),
                         ['Rank', 'Starts at', 'Contracts it opens', 'At a board'],
                         [[fmt(r.get('name')), fmt(r.get('from')), fmt(r.get('opens')), fmt(r.get('at_boards'))] for r in ranks],
                         ['l', 'r', 'r', 'r']),
           {'b': 'text', 'cap': 'Contracts', 'paras': [said]} if said else None]
    out += [job_table(ctx, rank_title(r), r.get('jobs')) for r in ranks]
    out.append(C.table_block('Companies whose contracts count for it', ['Company', 'Contracts', 'At a board'],
                             [[link_cell(c.get('company'), ctx.name) if c.get('company') in ctx.name else fmt(c.get('company')),
                               fmt(c.get('contracts')), fmt(c.get('at_boards'))] for c in w.get('companies') or []], ['l', 'r', 'r']))
    out.append(C.table_block('Guild halls with its board', ['The hall is at', 'Town', 'Region'], place_rows(ctx, w.get('halls'))))
    return [b for b in out if b] or None


add('reputation', 'org', '''
head class | What it is
head work.board | Contract board
head work.stands | Stands in
custom guild_work
''', top=True)

# ------------------------------------------------------------------------------------------ a town and its hall
add('locations', 'place', '''
table boards[] | Contract boards in the guild hall | board:Board:@link, guild:Guild:@link, contracts:Contracts, free:Asking for no standing first
''', top=True)


# ------------------------------------------------------------------------------------------ a blueprint, a pool
@C.custom('at_boards', ['at_boards[].' + k for k in JOB_KEYS])
def at_boards(table, node, ctx):
    return job_table(ctx, 'Contracts at the guild halls that pay it', node.data.get('at_boards'))


for _kind in ('bp', 'pool'):
    add('blueprints', _kind, 'custom at_boards')
