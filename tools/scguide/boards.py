"""scguide.boards - the contract boards and the guilds, joined to everything they touch (T1077, for 5.0's Nyx I).

The facts are in four tables that do not name each other's records: `briefs` (dashboard/reference/briefs.json, T1071)
says which contract a board hands out and which guild it counts for, `boards.halls` where the guild halls stand,
`reputation` holds the guilds and companies as organizations, and `surface_sites` (T1068) the towns and sites.
`join()` runs once, after every adapter of ids.py and before the links are resolved (compile.make_nodes_ext), and
adds, reading nothing else:

  kind `board`       one record per contract board (a guild's career board, and the notice board), in the table
                     `contracts`: where it stands (each town and its hall) and the contracts it hands out
  a contract         `taken`: the board, how far from it the job lies, whose site it is done at, how many such sites
                     Nyx I has, the guild standing it asks for and pays; links to the board and the guild
  an organization    `work`: a guild's or a company's ranks, what each opens, and its contracts under the rank that
                     opens them; `class` (a guild, or a company at a guild's board); a company links its guild
  a place            `boards`: the boards in a town's guild hall, on the town's page and the hall's
  a blueprint, pool  `at_boards`: the board contracts that pay it

What is known, and how: the boards, ranks and standings are the game's [game] (build_reference.py's BoardReader). That
every hall hands out every board's contracts follows from the generators naming no hall [inferred]. The count of
sites like a contract's is by their owner and size alone [inferred]: the job also needs its target there. A contract
whose contractor text only begins with a company's name ("Covalex Independent Contractors") is that company's
[inferred]. A sub-contract's row repeats its parent's, so only the parent is listed; its own page says the same.
Nothing here is written into a table: the joins are made anew at every build.
"""
from . import ids

TABLE = 'contracts'              # the table the board records are filed in (sections.TABLES)
NOTICE = 'notice_board'
GUILD_LADDER = 'reputationscope_guild'   # ReputationScope_Guild, the ladder 5.0's guilds share
REACH = {'town': 'the same town', 'region': 'the same region', 'planet': 'anywhere on %s', 'system': 'anywhere in %s'}
PEOPLE = {'outlaws': "an outlaws' site", 'not outlaws': "a site that is not the outlaws'", 'neutral': 'a neutral site'}
STANCE = {'outlaws': 'hostile', 'not outlaws': 'friendly'}     # surface_sites' word for the same filter
SIZE = {'ExtraSmall': ('extra small', 'XS'), 'Small': ('small', 'S'), 'Medium': ('medium', 'M'), 'Large': ('large', 'L'),
        'ExtraLarge': ('extra large', 'XL')}
TARGET = {'open': 'in the open', 'indoors': 'indoors', 'mixed': 'some in the open, some indoors'}
CLASS = {'guild': 'Guild', 'company': "Company at a guild's board"}


def words(v):
    """A list as 'a, b or c'; None for nothing."""
    v = [x for x in v if x]
    return None if not v else v[0] if len(v) == 1 else '%s or %s' % (', '.join(v[:-1]), v[-1])


def clean(d):
    return {k: v for k, v in d.items() if v not in (None, '', [], {})}


def board_id(row_board):
    """The board record's id of a row's `board`: its guild's key, or the notice board."""
    g = row_board.get('guild')
    return ids.ident(g) if g else NOTICE


class Joiner:
    def __init__(self, nodes, docs):
        self.nodes = nodes
        b = docs.get('briefs') or {}
        self.b = b
        self.rows = b.get('contracts') or {}
        self.fams = b.get('families') or {}
        self.ladders = b.get('ladders') or {}
        self.shapes = b.get('shapes') or {}
        self.guilds = b.get('guilds') or {}
        self.boards = b.get('boards') or {}
        self.defs = (docs.get('contracts') or {}).get('contracts') or {}
        self.rep = (docs.get('reputation') or {}).get('records') or {}
        self.sites = {k: v for k, v in ((docs.get('surface_sites') or {}).get('places') or {}).items()
                      if isinstance(v, dict)}
        self.body, self.system = self.boards.get('body') or 'the planet', self.boards.get('system') or 'the system'
        self.orgs = {}
        for n in nodes.values():
            if n.kind == 'org':
                self.orgs.setdefault(ids.norm_name(n.name).casefold(), n.addr)
        self.halls = [self.hall(h) for h in self.boards.get('halls') or []]
        self.listed = {k: r for k, r in self.rows.items()
                       if (r.get('board') or r.get('guild')) and not (self.defs.get(k) or {}).get('sub_of')
                       and self.addr(k) in nodes}

    # ------------------------------------------------------------------------------ small lookups
    def addr(self, raw):
        return 'contract:%s' % ids.ident(raw)

    def org(self, name, guild=None):
        """The organization a contractor's text names: the one of that name, else the company of the contract's guild
        the text begins with."""
        if not isinstance(name, str) or not name.strip():
            return None
        hit = self.orgs.get(ids.norm_name(name).casefold())
        if hit:
            return hit
        for g in ([guild] if guild else sorted(self.guilds)):
            for c in (self.guilds.get(g) or {}).get('companies') or []:
                if ids.norm_name(name).casefold().startswith(ids.norm_name(c).casefold() + ' '):
                    return self.orgs.get(ids.norm_name(c).casefold())
        return None

    def place(self, key):
        a = 'place:%s' % ids.ident(key) if key else None
        return a if a in self.nodes else None

    def hall(self, h):
        town = h.get('place')
        site = next((k for k, v in sorted(self.sites.items())
                     if v.get('name') == h.get('site') and v.get('town') == town), None)
        region = (self.sites.get(town) or {}).get('region')
        return clean({'town': self.place(town) or h.get('town'), 'site': self.place(site) or h.get('site'),
                      'region': self.place(region) or h.get('region')})

    def guild_of(self, row):
        return (row.get('guild') or {}).get('key') or (row.get('board') or {}).get('guild')

    def company_rank(self, row):
        """(ladder key, step) of the standing a row asks on its own ladder; (None, None) with no ladder or rank."""
        lad = (self.fams.get(row.get('family')) or {}).get('ladder')
        rank = row.get('rank')
        if lad not in self.ladders or not isinstance(rank, list) or not isinstance(rank[0], int):
            return None, None
        return (lad, rank[0]) if 0 <= rank[0] < len(self.ladders[lad].get('ranks') or []) else (None, None)

    def rank_words(self, ladder, step):
        """'Contractor (1,550)'; None for the step that asks for nothing (it starts at 0 or under)."""
        names, starts = ladder.get('ranks') or [], ladder.get('from') or []
        if not isinstance(step, int) or not 0 <= step < len(names):
            return None
        start = starts[step] if step < len(starts) else None
        if isinstance(start, (int, float)) and start <= 0:
            return None
        return names[step] if start is None else '%s (%s)' % (names[step], format(start, ','))

    def job(self, row):
        """What is done: the set's shape, and what is asked for where it is a delivery ('Gather and deliver:
        Aluminum 13 SCU, Copper 13 SCU')."""
        shape = self.shapes.get(row.get('shape')) or row.get('shape')
        want = []
        for o in (row.get('haul') or {}).get('orders') or []:
            if not o.get('what'):                # an order the record does not name
                continue
            n = o.get('min_scu') or o.get('min_count')
            w = '%s%s' % (o['what'], '' if not n else ' %s%s' % (format(n, ','), ' SCU' if o.get('min_scu') else ''))
            if w not in want:
                want.append(w)
        return '%s: %s' % (shape, ', '.join(want)) if want and shape else shape

    def where(self, row):
        """Where the job is, in one line; a contract no board hands out is the mobiGlas's, with its system."""
        bd = row.get('board')
        if not bd:
            return ', '.join(x for x in ('mobiGlas', row.get('system')) if x)
        line = [self.reach(bd), self.people(bd), TARGET.get(bd.get('where'))]
        return ', '.join(x for x in line if x) + ('; also in the mobiGlas' if bd.get('mobiglas') else '')

    def reach(self, bd):
        w = REACH.get(bd.get('reach'))
        return w % (self.body if bd['reach'] == 'planet' else self.system) if w and '%s' in w else w

    def people(self, bd):
        return ' and '.join(PEOPLE.get(p, p) for p in bd.get('people') or []) or None

    def asks(self, row, guild=True):
        """The standing asked first, the company's and the guild's; 'nothing' when neither is. Without `guild` (a list
        under the guild's own rank) the company's alone."""
        lad, step = self.company_rank(row)
        out = []
        c = self.rank_words(self.ladders[lad], step) if lad else None
        if c:
            out.append('company: ' + c)
        g = row.get('guild') or {}
        if guild and g.get('rank') is not None:
            w = self.rank_words(self.guilds.get(g.get('key')) or {}, g['rank'])
            if w:
                out.append('guild: ' + w)
        return ', '.join(out) or ('nothing' if guild else 'no company standing')

    def pays(self, row):
        g = (row.get('guild') or {}).get('rep')
        out = [w % format(v, '+,') for w, v in (('company %s', row.get('rep')), ('guild %s', g))
               if isinstance(v, (int, float))]
        return ', '.join(out) or None

    def entry(self, raw, row, guild=True, company=True):
        d = self.defs.get(raw) or {}
        out = {'contract': self.addr(raw), 'job': self.job(row), 'where': self.where(row),
               'asks': self.asks(row, guild), 'pays': self.pays(row)}
        if company:
            out['company'] = self.org(d.get('giver'), self.guild_of(row)) or d.get('giver')
        return clean(out)

    def order(self, raw, row):
        """Rising by what is asked first, then the company, the title and the contract's key."""
        d = self.defs.get(raw) or {}
        return ((row.get('guild') or {}).get('rank') or 0, self.company_rank(row)[1] or 0, d.get('giver') or '',
                d.get('title') or '', raw)

    # ------------------------------------------------------------------------------ the records
    def board_nodes(self):
        by = {}
        for raw, row in self.listed.items():
            if row.get('board'):
                by.setdefault(board_id(row['board']), []).append((raw, row))
        out = []
        for bid, rows in sorted(by.items()):
            key = rows[0][1]['board'].get('guild')
            guild = (self.guilds.get(key) or {}).get('name') or key
            rows.sort(key=lambda x: self.order(*x))
            data = clean({
                'what': "A guild's contract board" if guild else 'A contract board of no guild',
                'guild': guild, 'stands': self.stands(), 'contracts': len(rows),
                'mobiglas': sum(1 for _k, r in rows if r['board'].get('mobiglas')),
                'free': sum(1 for _k, r in rows if self.asks(r) == 'nothing'),
                'halls': self.halls, 'jobs': [self.entry(*x) for x in rows]})
            n = ids.Node('board', bid, '%s board' % guild if guild else 'Notice board', TABLE, data, id_=bid,
                         words=['contract board', 'guild hall', guild])
            for h in self.halls:
                for a in (h.get('town'), h.get('site')):
                    if a in self.nodes:
                        n.link_addr('hall', a)
            if guild:
                n.link_name('guild', ['org'], guild)
            out.append(n)
        return out

    def stands(self):
        return 'the guild halls of %d towns on %s' % (len(self.halls), self.body) if self.halls else None

    def like_it(self, bd):
        """(count, 'Keern Region 21, ...'): the sites of the owner and size a contract picks; (None, None) when it
        names no one owner, or no site table is here."""
        p = bd.get('people') or []
        if len(p) != 1 or p[0] not in STANCE or not self.sites:
            return None, None
        sizes = {SIZE[s][1] for s in bd.get('size') or [] if s in SIZE}
        count = {}
        for v in self.sites.values():
            if v.get('kind') == 'site' and v.get('stance') == STANCE[p[0]] and (not sizes or v.get('size') in sizes):
                r = (self.sites.get(v.get('region')) or {}).get('name') or '?'
                count[r] = count.get(r, 0) + 1
        return sum(count.values()), ', '.join('%s %d' % x for x in sorted(count.items())) or None

    def contract_pages(self):
        for raw, row in self.rows.items():
            bd, g = row.get('board'), row.get('guild')
            n = self.nodes.get(self.addr(raw))
            if not (bd or g) or n is None:
                continue
            t = {}
            if bd:
                guild = (self.guilds.get(bd.get('guild')) or {}).get('name') or bd.get('guild')
                narrow = bd.get('size') or bd.get('people') == ['outlaws']      # any friendly site says nothing
                count, regions = self.like_it(bd) if narrow else (None, None)
                t.update({'board': '%s board' % guild if guild else 'Notice board', 'stands': self.stands(),
                          'mobiglas': bool(bd.get('mobiglas')), 'reach': self.reach(bd), 'people': self.people(bd),
                          'size': words([SIZE.get(s, (s,))[0] for s in sorted(bd.get('size') or [], key=list(SIZE).index)]
                                        if all(s in SIZE for s in bd.get('size') or []) else bd['size']),
                          'target': TARGET.get(bd.get('where'), bd.get('where')), 'sites': count, 'regions': regions})
                n.link('board', 'board', board_id(bd), is_id=True)
            if g:
                doc = self.guilds.get(g.get('key')) or {}
                step = g.get('rank')
                t.update({'guild': doc.get('name') or g.get('key'), 'guild_rep': g.get('rep'),
                          'guild_rank': 'none' if step is None else self.rank_words(doc, step) or 'none'})
                n.link_name('guild', ['org'], t['guild'])
            n.data = dict(n.data, taken=clean(t))

    def giver_links(self):
        """A contractor whose text only begins with a company's name reaches the company too."""
        for raw, d in self.defs.items():
            g = d.get('giver')
            n = self.nodes.get(self.addr(raw))
            if n is None or not isinstance(g, str) or ids.norm_name(g).casefold() in self.orgs:
                continue
            a = self.org(g)
            if a:
                n.links = [(rel, tries + [('id',) + ids.split_addr(a)], q, w) if rel == 'giver' else (rel, tries, q, w)
                           for rel, tries, q, w in n.links]

    def ranks(self, ladder, rows, step_of, guild, company, every=False):
        """[{name, from, opens, at_boards, jobs}] of a ladder: each row under the rank that opens it. `jobs` holds the
        contracts of the boards and those that count for a guild, or all of them (`every`)."""
        out = []
        for i, name in enumerate(ladder.get('ranks') or []):
            mine = sorted((x for x in rows if step_of(x[1]) == i), key=lambda x: self.order(*x))
            jobs = [self.entry(raw, row, guild, company) for raw, row in mine
                    if every or row.get('board') or row.get('guild')]
            start = (ladder.get('from') or [])[i:i + 1]
            out.append(dict(clean({'name': name, 'jobs': jobs}), **{
                'from': start[0] if start else None, 'opens': len(mine),
                'at_boards': sum(1 for _k, r in mine if r.get('board'))}))
        return out

    def org_pages(self):
        by_org = {}
        for raw, row in self.rows.items():
            d = self.defs.get(raw) or {}
            if not d.get('sub_of') and self.addr(raw) in self.nodes:
                a = self.org(d.get('giver'), self.guild_of(row))
                if a:
                    by_org.setdefault(a, []).append((raw, row))
        guild_addr = {k: self.orgs.get(ids.norm_name(g.get('name') or '').casefold()) for k, g in self.guilds.items()}
        done = set()
        for key, g in sorted(self.guilds.items()):                    # the guilds whose standing contracts count for
            a = guild_addr[key]
            if a is None:
                continue
            done.add(a)
            # its standing, or its board (one board contract pays no guild standing): as briefs' `opens` counts them
            rows = [(raw, r) for raw, r in self.listed.items() if self.guild_of(r) == key]
            firms = []
            for c in g.get('companies') or []:
                o = self.org(c)
                mine = [r for raw, r in rows if o and self.org((self.defs.get(raw) or {}).get('giver'), key) == o]
                firms.append(clean({'company': o or c, 'contracts': len(mine),
                                    'at_boards': sum(1 for r in mine if r.get('board'))}))
                if o and o != a:
                    self.nodes[o].link('guild', 'org', ids.split_addr(a)[1], is_id=True)
            self.work(a, 'guild', board='%s board' % g.get('name') if any(r.get('board') for _k, r in rows) else None,
                      stands=self.stands(), ladder='Guild standing', companies=firms, halls=self.halls,
                      ranks=self.ranks(g, rows, lambda r: (r.get('guild') or {}).get('rank') or 0, False, True))
        for a, n in sorted((a, n) for a, n in self.nodes.items() if n.kind == 'org' and a not in done):
            rows = by_org.get(a, [])
            own = self.own_ladder(a)
            at = [r for _k, r in rows if r.get('board') or r.get('guild')]
            if own is not None:                                       # a guild by its ladder, no contract counts for it
                self.work(a, 'guild', ladder=own.get('name'), ranks=self.ranks(own, rows, self.step_on(own), True, False, True),
                          board=self.board_words(at), stands=self.stands() if self.board_words(at) else None)
            elif at:
                lads = sorted({lad for lad, _s in map(self.company_rank, at) if lad})
                ranks = self.ranks(self.ladders[lads[0]], rows, self.step_on(self.ladders[lads[0]]), True, False) \
                    if len(lads) == 1 else []
                self.work(a, 'company', ladder=self.ladders[lads[0]].get('name') if len(lads) == 1 else None, ranks=ranks,
                          board=self.board_words(at), stands=self.stands() if self.board_words(at) else None)

    def step_on(self, ladder):
        def step(row):
            lad, i = self.company_rank(row)
            return i if lad and (self.ladders[lad] is ladder or self.ladders[lad].get('scope') == ladder.get('scope')) else None
        return step

    def board_words(self, rows):
        names = sorted({(self.guilds.get(r['board'].get('guild')) or {}).get('name') or 'Notice' for r in rows if r.get('board')})
        return words(['%s board' % n for n in names])

    def own_ladder(self, addr):
        """A guild's ladder as briefs writes one, from the reputation table: the shared guild ladder of 5.0, or the one
        whose scope names this organization (the Bounty Hunters Guild's); None when it is no guild."""
        n = self.nodes[addr]
        for rel, tries, _q, _w in n.links:
            if rel != 'ladder':
                continue
            lad = self.rep.get(tries[0][2]) or {}
            if tries[0][2] == GUILD_LADDER or ids.norm_name(lad.get('guild') or '').casefold() == ids.norm_name(n.name).casefold():
                return {'name': 'Guild standing' if tries[0][2] == GUILD_LADDER else lad.get('name'), 'scope': lad.get('scope'),
                        'ranks': [r.get('name') or '?' for r in lad.get('ranks') or []],
                        'from': [r.get('min') for r in lad.get('ranks') or []]}
        return None

    def work(self, addr, as_, **parts):
        n = self.nodes[addr]
        n.data = dict(n.data, work=clean(parts))
        n.data['class'] = CLASS[as_]
        n.words.append(CLASS[as_])

    def place_pages(self, boards):
        rows = [clean({'board': n.addr, 'guild': self.orgs.get(ids.norm_name(n.data.get('guild') or '').casefold()),
                       'contracts': n.data['contracts'], 'free': n.data['free']}) for n in boards]
        for h in self.halls:
            for a in (h.get('town'), h.get('site')):
                if a in self.nodes and rows:
                    self.nodes[a].data = dict(self.nodes[a].data, boards=rows)

    def blueprint_pages(self):
        pays = {}
        for raw, row in sorted(self.listed.items(), key=lambda x: self.order(*x)):
            for p in row.get('blueprints') or []:
                if row.get('board') and isinstance(p, dict) and p.get('pool'):
                    pays.setdefault(ids.ident(p['pool']), []).append((raw, row, p.get('chance')))
        for n in self.nodes.values():
            if n.kind == 'pool':
                pools = [n.id]
            elif n.kind == 'bp':
                pools = sorted({ids.ident(p['pool']) for p in n.data.get('pools') or [] if isinstance(p, dict) and p.get('pool')})
            else:
                continue
            out = []
            for pool in pools:
                for raw, row, chance in pays.get(pool, []):
                    e = self.entry(raw, row)
                    e.pop('pays', None)
                    e.update(board='board:' + board_id(row['board']), chance=chance)
                    if e not in out:
                        out.append(clean(e))
            if out:
                n.data = dict(n.data, at_boards=out)


def join(nodes, docs, add):
    """Enrich `nodes` in place; `add(table, node)` takes each board record. Nothing with no board or guild in `briefs`."""
    b = docs.get('briefs') or {}
    if not (b.get('guilds') or (b.get('boards') or {}).get('halls')):
        return
    j = Joiner(nodes, docs)
    boards = j.board_nodes()
    j.giver_links()
    j.contract_pages()
    j.org_pages()
    j.place_pages(boards)
    j.blueprint_pages()
    for n in boards:
        add(TABLE, n)
