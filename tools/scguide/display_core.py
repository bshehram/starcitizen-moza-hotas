"""SC Guide: the pages of blueprints, ores, ships, contracts and locations (plan T854 stage C3 part A, second half).

Each table's page is declared here with `display.decl(...)` in the form display.py uses, and the table is taken
out of `display.PENDING` (`D.PENDING.discard('<table>')`) once its declaration passes the R-C8 check on the real
tables. display.py imports this module at its end.

The custom blocks here (CUSTOM / CUSTOM_PATHS of display.py) draw what the small language cannot: a list inside a
list (a blueprint's slots and their quality effects, an ore's rock clusters), a two-number range ([lo, hi], drawn
"lo to hi"), a map of plain values (a card's header lines, a ship's cargo grids) and a link made from a name or a
raw key the record holds (an ore or resource by name, a pool or contract by its key, a ladder by its scope).
A link is made only when the address is a record of this build (ctx.name holds it); otherwise the words stay.
Units are the ones the tables' own `_meta` text gives, or none where it states none.
"""
import re

from scguide import display as D, ids

num, fmt, link_cell, value_at = D.num, D.fmt, D.link_cell, D.value_at


# ------------------------------------------------------------------------------------------------ helpers
def _names(ctx):
    """{kind: {name as the compile shows it: [address, ...]}}, made once per Ctx from ctx.name (sorted)."""
    rev = getattr(ctx, '_core_names', None)
    if rev is None:
        rev = {}
        for addr in sorted(ctx.name):
            kind = addr.split(':', 1)[0]
            rev.setdefault(kind, {}).setdefault(ids.norm_name(ctx.name[addr]), []).append(addr)
        ctx._core_names = rev
    return rev


def by_name(ctx, kinds, name):
    """The address of the one record of that name in the first kind holding exactly one (the compile's M5 join);
    None when no kind does."""
    if not isinstance(name, str) or not name.strip():
        return None
    rev = _names(ctx)
    for k in kinds:
        hits = rev.get(k, {}).get(ids.norm_name(name), [])
        if len(hits) == 1:
            return hits[0]
    return None


def by_key(ctx, kind, raw):
    """kind:ident(raw) when that record exists, else None."""
    if not isinstance(raw, str) or not raw:
        return None
    a = '%s:%s' % (kind, ids.ident(raw))
    return a if a in ctx.name else None


def cell(ctx, addr, words):
    """A link cell to addr (its name from ctx.name, a mission title made readable), else the words."""
    if addr:
        return [['l', addr, D.mission_title(ctx.name[addr])]]
    return fmt(words)


def rng(v, unit=''):
    """[lo, hi] as 'lo to hi' ('lo' when equal), a number as itself; None for nothing."""
    if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
        s = num(v[0]) if v[0] == v[1] else '%s to %s' % (num(v[0]), num(v[1]))
    else:
        s = fmt(v)
    return None if s is None else (s + (' ' + unit if unit else ''))


def stats_block(cap, groups):
    """A stats block from [(label, [(label, value string or None, unit)])]: a group only when one of its
    figures is known (R-A12); inside it a missing one is null."""
    out = []
    for label, items in groups:
        if any(v is not None for _l, v, _u in items):
            out.append({'label': label, 'items': [[l, v, (u or None) if v is not None else None] for l, v, u in items]})
    return {'b': 'stats', 'cap': cap, 'groups': out} if out else None


def table_block(cap, head, rows, align=None):
    rows = [r for r in rows if any(c is not None for c in r)]
    if not rows:
        return None
    if align is None:
        align = []
        for i in range(len(head)):
            vals = [r[i] for r in rows if isinstance(r[i], str)]
            align.append('r' if vals and all(re.fullmatch(r'[-+]?[0-9][0-9,]*(\.[0-9]+)?', v) for v in vals) else 'l')
    out = {'b': 'table', 'cap': cap, 'head': head, 'align': align, 'rows': rows}
    if len(rows) > D.FOLD:
        out['fold'] = D.FOLD
    return out


def custom(name, paths):
    """Register a custom block under `name`, showing `paths` (for the R-C8 census)."""
    def wrap(fn):
        D.CUSTOM[name] = fn
        D.CUSTOM_PATHS[name] = tuple(paths)
        return fn
    return wrap


def scalar_map(path, cap, key_label, value_label, unit=''):
    """A custom block: a map of plain values (`x.*`) as a two-column table, sorted by key."""
    def fn(table, node, ctx):
        m = value_at(node.data, path)
        if not isinstance(m, dict):
            return None
        return table_block(cap, [key_label, '%s (%s)' % (value_label, unit) if unit else value_label],
                           [[fmt(k), fmt(v)] for k, v in sorted(m.items())])
    return fn


# ------------------------------------------------------------------------------------------------ blueprints
def effect_words(e):
    """'Damage Mitigation x0.9 to x1.1 over quality 0 to 1,000'; a null range is 'no effect'."""
    label = e.get('label') or e.get('stat') or '?'
    ranges = e.get('ranges')
    if not ranges:
        return '%s: no effect' % label
    parts = []
    for r in ranges if isinstance(ranges, list) else []:
        if not isinstance(r, dict):
            continue
        q = 'over quality %s to %s' % (fig(r.get('q0')), fig(r.get('q1')))
        if r.get('kind') == 'additive':
            parts.append('%s %+d to %+d %s' % (label, r['a0'], r['a1'], q)
                         if all(isinstance(r.get(k), int) and not isinstance(r.get(k), bool) for k in ('a0', 'a1'))
                         else '%s %s to %s added %s' % (label, fig(r.get('a0')), fig(r.get('a1')), q))
        else:
            parts.append('%s x%s to x%s %s' % (label, fig(r.get('m0')), fig(r.get('m1')), q))
    return '; '.join(parts) or '%s: no effect' % label


def fig(v):
    """A figure inside words: the number as fmt gives it, '?' when the record does not state it (R-A12, R-K5;
    T899, review T897 F3: a missing q0 printed 'quality 0', a missing m0 'xNone')."""
    s = fmt(v)
    return '?' if s is None else s


def option_addr(ctx, o):
    if o.get('kind') == 'resource' or o.get('ore') or o.get('resource'):
        return (by_key(ctx, 'ore', o.get('ore')) or by_name(ctx, ['resource'], o.get('resource'))
                or by_name(ctx, ['ore'], o.get('ore')))
    return by_name(ctx, ['gear', 'item', 'ship_item', 'resource'], o.get('name'))


def slot_rows(ctx, slots):
    rows = []
    for s in slots if isinstance(slots, list) else []:
        if not isinstance(s, dict):
            continue
        effects = '; '.join(effect_words(e) for e in s.get('effects') or [] if isinstance(e, dict)) or None
        opts = [o for o in s.get('options') or [] if isinstance(o, dict)] or [{}]
        for i, o in enumerate(opts):
            amount = fmt(o.get('amount'))
            if amount is not None and o.get('unit'):
                amount += ' ' + ('pieces' if o['unit'] == 'count' else o['unit'])
            oeff = '; '.join(effect_words(e) for e in o.get('effects') or [] if isinstance(e, dict))
            mult = ('x%s amount' % fmt(o['multiplier'])) if o.get('multiplier') is not None else None
            uses = None
            if i == 0 and isinstance(s.get('choose'), int) and not isinstance(s.get('choose'), bool):
                n = len([x for x in opts if x])
                uses = '%s of %s option%s' % (num(s['choose']), num(n), '' if n == 1 else 's')
            rows.append([fmt(s.get('name') or s.get('slot')) if i == 0 else None, uses,
                         cell(ctx, option_addr(ctx, o), o.get('name') or o.get('resource')) if o else None,
                         amount, fmt(o.get('min_quality')),
                         '; '.join(x for x in (effects if i == 0 else None, oeff or None, mult) if x) or None])
    return rows


# The keys of a recipe slot that slot_rows reads (T899, review T897 F1: no `.**`); `options[].entity` is hidden.
SLOT_KEYS = ('name', 'slot', 'choose', 'effects', 'effects[].label', 'effects[].stat', 'effects[].ranges', 'effects[].ranges[].kind', 'effects[].ranges[].q0', 'effects[].ranges[].q1', 'effects[].ranges[].m0', 'effects[].ranges[].m1', 'effects[].ranges[].a0', 'effects[].ranges[].a1', 'options[].amount', 'options[].unit', 'options[].kind', 'options[].ore', 'options[].resource', 'options[].name', 'options[].min_quality', 'options[].multiplier', 'options[].effects', 'options[].effects[].label', 'options[].effects[].stat', 'options[].effects[].ranges', 'options[].effects[].ranges[].kind', 'options[].effects[].ranges[].q0', 'options[].effects[].ranges[].q1', 'options[].effects[].ranges[].m0', 'options[].effects[].ranges[].m1', 'options[].effects[].ranges[].a0', 'options[].effects[].ranges[].a1')


@custom('bp_recipe', ['tiers[].craft_s', 'tiers[].choose', 'tiers[].optional', 'tiers[].results', 'tiers[].research',
                      'tiers[].research.costs', 'tiers[].research.unlock', 'tiers']
        + ['tiers[].%s[].%s' % (part, k) for part in ('slots', 'optional') for k in SLOT_KEYS])
def bp_recipe(table, node, ctx):
    """Per tier: a stats block (craft time, slots filled; research and output where stored) and the slots as a table
    (slot, what it takes as a link, amount with its unit, lowest quality, quality effects)."""
    tiers = [t for t in value_at(node.data, 'tiers') or [] if isinstance(t, dict)]
    out = []
    for n, t in enumerate(tiers):
        tag = '' if len(tiers) == 1 else ' (tier %d)' % (n + 1)
        slots = [s for s in t.get('slots') or [] if isinstance(s, dict)]
        fills = None
        if isinstance(t.get('choose'), int) and slots:
            fills = 'all %d slots' % len(slots) if t['choose'] >= len(slots) else 'any %d of %d slots' % (
                t['choose'], len(slots))
        research = t.get('research') if isinstance(t.get('research'), dict) else {}
        b = stats_block('Crafting' + tag, [('Recipe', [
            ('Craft time', fmt(t.get('craft_s')), 's'), ('Fills', fills, '')]),
            ('Research and output', [('Research costs', fmt(research.get('costs')), ''),
                                     ('Research unlocks', fmt(research.get('unlock')), ''),
                                     ('Output stored', fmt(t.get('results')) if t.get('results') else None, '')])])
        if b:
            out.append(b)
        head = ['Slot', 'Uses', 'Takes', 'Amount', 'Lowest quality', 'Quality effects']
        for cap, sl in (('Recipe' + tag, slots), ('Optional parts' + tag, t.get('optional'))):
            tb = table_block(cap, head, slot_rows(ctx, sl), ['l', 'l', 'l', 'r', 'r', 'l'])
            if tb:
                out.append(tb)
    return out or None


@custom('bp_pools', ['pools[].pool', 'pools[].weight', 'pools[].pool_weight', 'pools[].pool_size', 'pools'])
def bp_pools(table, node, ctx):
    """How to get it: one row per pool that holds the blueprint, the pool a link (its page lists the awards)."""
    rows = []
    for p in value_at(node.data, 'pools') or []:
        if isinstance(p, dict):
            rows.append([cell(ctx, by_key(ctx, 'pool', p.get('pool')), p.get('pool')), fmt(p.get('weight')),
                         fmt(p.get('pool_weight')), fmt(p.get('pool_size'))])
    return table_block('How to get it', ['Pool', 'Weight', 'Pool weight', 'Pool size'],
                       rows, ['l', 'r', 'r', 'r'])


custom('bp_card', ['item.header.*', 'item.header'])(
    scalar_map('item.header', "The item's card", 'Line', 'Value'))

BP_COMMON = '''
hide src | the mark game on every blueprint record, where its values come from
'''

D.decl('blueprints', 'bp', BP_COMMON + '''
head item.manufacturer.name | Maker
head item.type | Item type
head item.subtype | Subtype
head item.size | Size
head item.grade | Grade
head source | Source
head obtain | Obtained by
head default | Known from the start
head class | Class
head blueprint_name | The game's name for it
head item.missing | Item not in this build
text item.description | Description
custom bp_recipe
custom bp_pools
custom bp_card
stats Dismantling
group Dismantling
dismantle.efficiency | Efficiency |
dismantle.time_s | Time | s
consume item
consume item.name
consume item.entity
consume category
hide item.name_src | where the item's name came from, game on every named record
hide tiers[].composition | the recipe's composition mode (Include, Exclude), its meaning not settled
hide tiers[].slots[].options[].entity | the item record an item option names, a build detail; Takes shows its name
hide item.manufacturer.code | the maker's code, whose name beside it is shown as Maker
hide item.manufacturer | an empty maker on the items that name none, nothing to show
''', maps=('item.header',))


def band_cell(ctx, a):
    """The award's standing band as ["band", "ladder:<id>", min, max] when its ladder is a record, else words."""
    st = a.get('standing') if isinstance(a.get('standing'), dict) else {}
    lo, hi = [(st.get(k) or {}).get('value') if isinstance(st.get(k), dict) else None for k in ('min', 'max')]
    if lo is None and hi is None:
        return None
    lad = by_key(ctx, 'ladder', a.get('scope')) if isinstance(a.get('scope'), str) else None
    if lad:
        return [['band', lad, lo, hi]]
    names = [st[k].get('name') for k in ('min', 'max') if isinstance(st.get(k), dict) and st[k].get('name')]
    return ' to '.join(names) or (rng([lo, hi]) if None not in (lo, hi) else fmt(hi if lo is None else lo))


def award_released(a):
    if (a.get('not_for_release') or a.get('work_in_progress') or a.get('template_not_for_release')
            or a.get('template_work_in_progress')):
        return 'No'
    if a.get('max_instances') == 0 or a.get('enabled') is False:
        return 'No'
    return 'Yes' if any(k in a for k in ('not_for_release', 'max_instances', 'enabled')) else None


def award_needs(a):
    if a.get('min_points') is not None:
        return '%s event points%s' % (num(a['min_points']), (' (tier %s)' % fmt(a['tier'])) if a.get('tier') is not None else '')
    return None


AWARD_SHOWN = ['awards[].%s' % k for k in (
    'title', 'contract', 'giver', 'faction.name', 'work_in_progress', 'kind', 'standing.min.value', 'standing.max.value', 'standing.min.name',
    'standing.max.name', 'standing.min', 'standing.max', 'scope', 'systems', 'on', 'chance', 'illegal', 'once', 'not_for_release',
    'template_not_for_release', 'template_work_in_progress', 'max_instances', 'enabled', 'min_points', 'tier')]


@custom('pool_awards', AWARD_SHOWN + ['awards'])
def pool_awards(table, node, ctx):
    """The pool's awards in six columns, so the table reads inside a record pane at 1920x1080 and in portrait (T921: twelve
    ran past it): contract (a link, with the board title when it differs from the contract's name), giver (a link),
    standing band, systems, chance, and Terms: kind, pays on, illegal, offered once, needs and released, each as
    "label value", the unknown ones left out ("?" when none is known)."""
    rows = []
    for a in value_at(node.data, 'awards') or []:
        if not isinstance(a, dict):
            continue
        fac = a.get('faction') if isinstance(a.get('faction'), dict) else {}
        giver = a.get('giver') or fac.get('name')
        c = a.get('contract')
        caddr = by_key(ctx, 'contract', c[:-len(ids.DISABLED)] if isinstance(c, str) and c.endswith(ids.DISABLED) else c)
        rows.append([award_contract(cell(ctx, caddr, c), fmt(D.mission_title(a.get('title')))),
                     cell(ctx, by_name(ctx, ['giver', 'org'], giver), giver), band_cell(ctx, a), fmt(a.get('systems')),
                     fmt(a.get('chance')), award_terms(a)])
    return table_block('Awards', ['Contract', 'Giver', 'Standing', 'Systems', 'Chance', 'Terms'], rows,
                       ['l', 'l', 'l', 'l', 'r', 'l'])


def award_contract(contract, title):
    """The contract cell, the board title after it when the title says something the contract's name does not."""
    if title is None:
        return contract
    if contract is None:
        return title
    shown = contract[0][2] if isinstance(contract, list) and contract and isinstance(contract[0], list) else contract
    if title == shown:
        return contract
    return (contract if isinstance(contract, list) else [contract]) + [' (board title: %s)' % title]


def award_terms(a):
    """Kind, pays on, illegal, offered once, needs and released as one cell: "Kind contract · Pays on Completed · ..."."""
    parts = [('Kind', fmt(a.get('kind'))), ('Pays on', fmt(a.get('on'))), ('Illegal', fmt(a.get('illegal'))),
             ('Offered once', fmt(a.get('once'))), ('Needs', award_needs(a)), ('Released', award_released(a))]
    words = ['%s %s' % (label, v) for label, v in parts if v is not None]
    return ' · '.join(words) or None


@custom('pool_blueprints', ['blueprints[].blueprint', 'blueprints[].weight', 'blueprints'])
def pool_blueprints(table, node, ctx):
    rows = []
    for b in value_at(node.data, 'blueprints') or []:
        if isinstance(b, dict):
            raw = b.get('blueprint')
            addr = by_key(ctx, 'bp', raw)
            if not addr and isinstance(raw, str) and raw.startswith('BP_CRAFT_'):
                addr = by_key(ctx, 'bp', raw[len('BP_CRAFT_'):])
            rows.append([cell(ctx, addr, raw), fmt(b.get('weight'))])
    return table_block('Blueprints in the pool', ['Blueprint', 'Weight'], rows, ['l', 'r'])


D.decl('blueprints', 'pool', BP_COMMON + '''
head pool_size | Blueprints in it
head pool_weight | Total weight
head null_entries | Entries naming no blueprint
custom pool_blueprints
custom pool_awards
hide awards[].description | the mission brief text of each award, too long for a table row
hide awards[].faction.record | the faction record behind the giver's name, a build detail
hide awards[].faction | an empty faction on awards that name none, nothing to show
hide awards[].fed_by.** | the contracts and scenarios feeding an event's points, counted on the event
hide awards[].generator | the mission generator's record name, a build detail
hide awards[].handler | the mission handler's record name, a build detail
hide awards[].template | the contract template's record name, a build detail
hide awards[].list | the contract list the award sits in, a build detail
hide awards[].regions | the region codes behind the Systems column, a build detail
hide awards[].requires[].** | the award's prerequisites as stored, internal tags and handler names
hide awards[].requires | an empty prerequisite list on awards that have none
hide awards[].scenario | an empty scenario on awards that name none, nothing to show
hide awards[].scenario.** | the content scenario gating the award, the game's internal switch
hide awards[].scenarios[].** | the content scenarios gating the award, the game's internal switches
hide awards[].scenarios | an empty scenario list on awards gated by none
hide awards[].standing | an empty band on awards that need no standing, nothing to show
hide awards[].progress | the event progress record's name, a build detail
hide awards[].progression | the event progress line's caption, the same words everywhere
hide awards[].modifier | the temporary blueprint's modifier record name, a build detail
hide awards[].src | the mark game on every award, where its values come from
hide awards[].standing.min.rank | the rank record id behind the band's low end, whose value is shown
hide awards[].standing.max.rank | the rank record id behind the band's high end, whose value is shown
hide awards[].variants[].** | regional variants of the award as stored, not drawn in this table
hide awards[].variants | an empty variant list on awards that have none
''')


# ------------------------------------------------------------------------------------------------ contracts
@custom('contract_titles', ['filled'])
def contract_titles(table, node, ctx):
    """The titles one contract is posted under, when the mobiGlas can show more than one: the page's name is the first."""
    titles = value_at(node.data, 'filled') or []
    return table_block('Titles in the mobiGlas', ['Title'], [[fmt(D.mission_title(t))] for t in titles]) if len(titles) > 1 else None


D.decl('contracts', 'contract', '''
head giver | Giver
head type | Mission type
head setting | Setting
head view | Dashboard view
head legacy | Older mission system
head sub_of | Part of
head subs | Sub-contracts
custom contract_titles
table also[] | Also logged as | generator:Generator, kind:Kind, view:Dashboard view
consume title
consume kind
hide generator | the mission generator's record name, a build detail
hide template | the contract template's record name, a build detail
consume src
''')

SET_GROUPS = [
    ('The set', [('contracts', 'Contracts', ''), ('giver', 'Giver', ''), ('shape', 'Shape', ''),
                 ('setting', 'Setting', ''), ('view', 'Dashboard view', ''), ('lawful', 'Lawful', ''),
                 ('systems', 'Systems', ''), ('offered', 'Offered in', '')]),
    ('Taken at a contract board (a guild hall on Nyx I)', [
        ('board.kinds', 'Board', ''), ('board.guilds', 'Guild board', ''), ('board.board', 'Contracts at a board', ''),
        ('board.only_board', 'Not in the mobiGlas', ''), ('board.of', 'Of the set\'s contracts', ''),
        ('board.reach', 'How far from the board', ''), ('board.where', 'Target', '')]),
    ('Guild standing', [('guild.key', 'Guild', ''), ('guild.rank', 'Guild rank steps asked (from 0)', ''),
                        ('guild.rep', 'Guild standing paid', 'reputation points')]),
    ('Pay', [('pay', 'Pay', 'aUEC'), ('pay_kind', 'Pay kind', ''), ('partial_pay', 'Partial pay', ''),
             ('buy_in', 'Buy-in', 'aUEC'), ('rep', 'Reputation paid', 'reputation points'), ('items', 'Items paid', '')]),
    ('Standing and law', [('ladder', 'Ladder', ''), ('rank', 'Rank steps (from 0)', ''),
                          ('crimestat', 'Crimestat', '')]),
    ('Difficulty', [('skill', 'Skill step', ''), ('mental', 'Mental load step', ''), ('risk', 'Risk step', ''),
                    ('knowledge', 'Knowledge step', ''), ('waves', 'Waves', ''), ('escape', 'Escape', '')]),
    ('Time', [('expected', 'Expected time', ''), ('deadline', 'Deadline', ''), ('has_deadline', 'Has a deadline', '')]),
    ('Blueprints', [('blueprints.chance', 'Chance', ''), ('blueprints.pools', 'Pools', '')]),
    ('Sites', [('site.sites', 'Sites', ''), ('site.open', 'In the open', ''), ('site.indoors', 'Indoors', ''),
               ('site.mixed', 'Mixed', ''), ('site.own_not_hostile', 'Own side not hostile', ''),
               ('site.no_list', 'With no spawn list', '')]),
    ('Do not harm', [('do_not_harm.allies', 'Allies', ''), ('do_not_harm.civilians', 'Civilians', '')]),
    ('Marks', [('marks.from_start', 'Marked from the start', ''), ('marks.at_percent_left', 'Marked at percent left', '')]),
]


@custom('set_brief', [p for _g, items in SET_GROUPS for p, _l, _u in items])
def set_brief(table, node, ctx):
    """A mission set's brief: its figures as stats, a [lo, hi] pair drawn 'lo to hi' (the briefs table's own
    pairs: the lowest and highest over the set's contracts)."""
    return stats_block('Brief', [(g, [(label, rng(value_at(node.data, p)), unit) for p, label, unit in items])
                                 for g, items in SET_GROUPS])


custom('set_tiers', ['tiers.*', 'tiers'])(scalar_map('tiers', 'Contracts by tier', 'Tier', 'Contracts'))

D.decl('contracts', 'set', '''
custom set_brief
custom set_tiers
consume kind
hide blueprints | an empty blueprint summary on sets that pay none
hide do_not_harm | an empty list on sets with no one to spare
hide marks | an empty marking summary on sets that mark nothing
hide site | an empty site summary on sets with no sites read
hide board | an empty board summary on sets no contract board hands out
hide guild | an empty guild summary on sets no guild counts
''', maps=('tiers',))


# ------------------------------------------------------------------------------------------------ locations
@custom('amenities', ['places_extra.amenities'])
def amenities(table, node, ctx):
    v = value_at(node.data, 'places_extra.amenities')
    line = fmt(v) if isinstance(v, list) else None
    return {'b': 'text', 'cap': 'Amenities', 'paras': [line]} if line else None


SITE = 'surface_sites.'
PADS_WORDS = {'S': 'small', 'M': 'medium', 'L': 'large', 'XL': 'extra large'}


@custom('site_facts', [SITE + k for k in (
    'use', 'map_name', 'map_guess', 'land', 'size', 'run_by', 'stance', 'armistice', 'pos', 'lat', 'lon', 'altitude', 'radius', 'pads.S', 'pads.M', 'pads.L',
    'pads.XL', 'pads.100 m', 'pads.140 m',
    'freight', 'guild_halls', 'med_beds', 'turrets', 'turret_sizes', 'generators', 'guard_spots.open', 'guard_spots.indoors', 'sites', 'towns', 'friendly', 'hostile')])
def site_facts(table, node, ctx):
    """What stands at a site of a planet laid out site by site (surface_sites), a town's or a region's sums included."""
    s = node.data.get('surface_sites') or {}
    if not s or s.get('kind') == 'planet':
        return None
    pads = ', '.join('%s x %s' % (n, PADS_WORDS.get(k, k)) for k, n in (s.get('pads') or {}).items()) or None
    spots = s.get('guard_spots') or {}
    pos = s.get('pos')
    sizes = s.get('turret_sizes') or []         # one entry a turret; the HUD names a size FOS-M<size>
    guns = ', '.join('%d x M%s' % (sizes.count(n), n) for n in sorted(set(sizes))) or None
    return stats_block('On the ground', [
        ('Site', [('What it is', s.get('use'), None),
                  ('On the star map', '%s%s' % (s['map_name'], ' (a guess: its largest site)' if s.get('map_guess') else '')
                   if s.get('map_name') else None, None), ('Land', s.get('land'), None), ('Size', s.get('size'), None),
                  ('Run by', s.get('run_by'), None), ('People', s.get('stance'), None),
                  ('Weapons', 'off' if s.get('armistice') else 'on', None)]),
        ('Services', [('Guild halls', fmt(s.get('guild_halls')), None), ('Landing pads', pads, None),
                      ('Freight elevators', fmt(s.get('freight')), None), ('Medical beds', fmt(s.get('med_beds')), None)]),
        ('Defenses', [('Security turrets', fmt(s.get('turrets')), None), ('Their sizes', guns, None),
                      ('Power generators', fmt(s.get('generators')), None),
                      ('Spots people come out, in the open', fmt(spots.get('open')), None),
                      ('Spots people come out, indoors', fmt(spots.get('indoors')), None)]),
        ('Named sites in it', [('Towns', fmt(s.get('towns')), None), ('Sites', fmt(s.get('sites')), None),
                               ('Friendly', fmt(s.get('friendly')), None), ('Hostile', fmt(s.get('hostile')), None)]),
        ('Position', [('Latitude', fmt(s.get('lat')), '\u00b0'), ('Longitude', fmt(s.get('lon')), '\u00b0'),
                      ('Altitude', fmt(s.get('altitude')), 'm'), ('Radius', fmt(s.get('radius')), 'm'),
                      ("From the planet's center, x y z", ', '.join(fmt(c) for c in pos) if pos else None, 'm')])])


custom('site_ground', [SITE + 'unnamed.*', SITE + 'unnamed'])(
    scalar_map(SITE + 'unnamed', 'Ground with no name of its own', 'What', 'How many'))


D.decl('locations', 'place', '''
head body | Body
head system | System
custom amenities
text surface_sites.overview | Overview
table surface_sites.town_list[] | Towns | town:On the star map (town):@link, use:What it is, region:Region, land:Land, guild_hall:Guild hall, pads:Landing pads, beds:Medical beds, friendly:Friendly sites, hostile:Hostile sites
table surface_sites.targets[] | Where missions send you | what:What, open:In the open, indoors:Indoors
text surface_sites.orbit | In orbit
custom site_facts
text surface_sites.outdoors | What missions use in the open
text surface_sites.indoors | What missions use indoors
custom site_ground
hide surface_sites.place | the place's key in this table, which the id repeats
consume surface_sites.kind
hide surface_sites.name | the site's name, which the title of the page shows
hide surface_sites.code | the code the game's log prints, a log-reading detail
hide surface_sites.body | the planet, which the head of the page shows
hide surface_sites.system | the system, which the head of the page shows
hide surface_sites.region | the region's id, a link the links block shows
hide surface_sites.town | the town's id, a link the links block shows
hide surface_sites.map_site | the id of the site the town stands under on the star map, which the title names
hide no_base | a site the game's place list does not name yet
text shops.notes | Shops and services
text shops.amenities | Services the star map lists
text shops.hangar | Largest hangar
text shops.pad | Largest landing pad
consume kind
hide places_extra.place | the place's key in the star map table, which the id repeats
hide places_extra.starmap | the star map record ids of the place, a build detail
hide places_extra.jurisdiction | the jurisdiction's address, a link the links block shows
hide codes | the codes the game's log prints for this place, a log-reading detail
consume src
''')


# ------------------------------------------------------------------------------------------------ ores
def look_words(x):
    """A look-alike reading: 'Torite, 3 rocks, 11,700 (+45), also at arc-l1-field' (the spots both ores spawn at,
    when there are any; T899, review T897 F1)."""
    diff = ('%+d' % x['diff']) if isinstance(x.get('diff'), int) and not isinstance(x.get('diff'), bool) else fig(x.get('diff'))
    s = '%s, %s rock%s, %s (%s)' % (fig(x.get('ore')), fig(x.get('rocks')), '' if x.get('rocks') == 1 else 's',
                                    fig(x.get('scan')), diff)
    spots = fmt(x.get('same_spots'))
    return s + (', also at ' + spots if spots else '')


LOOK_KEYS = ('ore', 'rocks', 'scan', 'diff', 'same_spots')


@custom('ore_rocks', ['rocks.*.mode', 'rocks.*.setting', 'rocks.*.tier', 'rocks.*.signature',
                      'rocks.*.composition[].ore', 'rocks.*.composition[].min', 'rocks.*.composition[].max',
                      'rocks.*.composition[].chance', 'rocks.*.composition[].quality_scale', 'rocks.*.clusters']
        + ['rocks.*.clusters[].sizes[].%s' % k for k in ('rocks', 'rocks_min', 'rocks_max', 'scan', 'chance', 'lookalikes')]
        + ['rocks.*.clusters[].alone.%s' % k for k in ('scan', 'chance', 'lookalikes')]
        + ['rocks.*.clusters[].%s.lookalikes[].%s' % (p, k) for p in ('sizes[]', 'alone') for k in LOOK_KEYS])
def ore_rocks(table, node, ctx):
    """Its rocks (mode, setting, scan value of one rock, what a rock holds), then each cluster size with its
    scan reading and the look-alikes within 1 % (the ores table's rule)."""
    rocks = value_at(node.data, 'rocks')
    if not isinstance(rocks, dict):
        return None
    rows, crows = [], []
    for key, r in sorted(rocks.items()):
        if not isinstance(r, dict):
            continue
        comp = '; '.join('%s %s to %s%s' % (c.get('ore'), fmt(c.get('min')), fmt(c.get('max')),
                                             (', chance %s' % fmt(c['chance'])) if c.get('chance') not in (None, 1) else '')
                         + ((', quality x%s' % fmt(c['quality_scale'])) if c.get('quality_scale') not in (None, 1) else '')
                         for c in r.get('composition') or [] if isinstance(c, dict)) or None
        rows.append([fmt(key), fmt(r.get('mode')), fmt(r.get('setting')), fmt(r.get('tier')), fmt(r.get('signature')), comp])
        for cl in r.get('clusters') or []:
            if not isinstance(cl, dict):
                continue
            sizes = list(cl.get('sizes') or [])
            if isinstance(cl.get('alone'), dict):
                sizes = [dict(cl['alone'], rocks=1, alone=True)] + sizes
            for s in sizes:
                if not isinstance(s, dict):
                    continue
                n = fmt(s.get('rocks')) if s.get('rocks') is not None else rng([s.get('rocks_min'), s.get('rocks_max')])
                look = '; '.join(look_words(x) for x in s.get('lookalikes') or [] if isinstance(x, dict)) or None
                crows.append([fmt(key), n, fmt(s.get('scan')), fmt(s.get('chance')), look])
    out = [b for b in (table_block('Rocks', ['Rock', 'Mined by', 'Setting', 'Tier', 'Scan value of one rock', 'Holds'],
                                   rows, ['l', 'l', 'l', 'l', 'r', 'l']),
                       table_block('Scan readings', ['Rock', 'Rocks', 'Scan reading', 'Chance',
                                                    'Look-alikes (rocks, scan, difference, spots shared)'],
                                   crows, ['l', 'r', 'r', 'r', 'l'])) if b]
    return out or None


D.decl('ores', 'ore', '''
head tier | Tier
head modes | Mined by
head refined | Refines into
head resource | Resource
table found[] | Where it spawns | name:Place, mode:Mined by, setting:Setting, share:Share of the spawns, share_is:Share is, inside:Inside, slots:Slot configs, on_starmap:On the star map, src:Mark
table ground[] | The ground it stands on | place:Place, ground:Ground, per_km2:Rocks a km², towns:Towns wholly on it, regions:Towns on it by region
custom ore_rocks
stats Quality
group Distribution
quality.distribution.mean | Mean |
quality.distribution.sd | Standard deviation |
quality.distribution.min | Lowest |
quality.distribution.max | Highest |
quality.tier | Quality tier |
table quality.bands[] | Quality bands | from:From, to:To, value:Snaps to
table quality.overrides[] | Quality elsewhere | where:Where, mean:Mean, sd:Standard deviation, min:Lowest, max:Highest, count:Rules
table traces[] | Inside other ores' rocks | rock_ore:Ore, min:Share from, max:Share to, quality_scale:Quality scale
stats Mining
group Element
element.instability | Instability |
element.resistance | Resistance |
element.window_midpoint | Optimal window midpoint |
element.window_randomness | Optimal window randomness |
element.window_thinness | Optimal window thinness |
element.explosion_multiplier | Explosion multiplier |
element.cluster_factor | Cluster factor |
consume found
consume traces
hide found[].spot | the spot's key in the ores table, whose places the compile links
hide found[].grounds | the ground's keys, named in the table of the ground it stands on
hide found[].per_km2 | the rocks a square kilometer, in the table of the ground it stands on
hide found[].rock | the rock record of the spawn, listed by name under Rocks
hide traces[].rock | the rock record holding the trace, a build detail
hide quality.values | the figures a lot snaps to, the Snaps to column of the bands
hide quality.distribution.record | the quality distribution's record name, a build detail
hide quality.overrides_record | the quality override's record name, a build detail
hide quality.resource | the resource record behind the ore's quality, a build detail
hide quality.src | the mark game on the quality figures, where they come from
hide rocks.*.clusters[].clustering | the cluster preset's clustering figure, a spawn tuning detail
hide rocks.*.clusters[].preset | the cluster preset's record name, a build detail
consume src
''', maps=('rocks',))


# ------------------------------------------------------------------------------------------------ ships
FIT = (('guns', 'Guns outside turrets'), ('racks', 'Missile racks outside turrets'), ('shields', 'Shields'),
       ('turrets.guns', 'Guns in turrets'), ('turrets.racks', 'Missile racks in turrets'))


def fit_words(v):
    if not isinstance(v, list):
        return None
    if not v:
        return 'none'
    return ', '.join('%s x S%s' % (num(x['n']), fmt(x.get('size'))) if isinstance(x.get('n'), int) else 'S%s' % fmt(x.get('size'))
                     for x in v if isinstance(x, dict)) or None


@custom('ship_fit', ['fit.%s[].n' % p for p, _l in FIT] + ['fit.%s[].size' % p for p, _l in FIT]
        + ['fit.%s' % p for p, _l in FIT] + ['fit.turrets.unlisted'])
def ship_fit(table, node, ctx):
    """Where the class's default loadout puts its stock weapons and shields: 'count x S<size>'."""
    items = [(label, fit_words(value_at(node.data, 'fit.' + p)), '') for p, label in FIT]
    items.append(('Turrets with unlisted guns', fmt(value_at(node.data, 'fit.turrets.unlisted')), ''))
    return stats_block('Stock weapons and shields', [('Fitted', items)])


custom('ship_cargo_grids', ['cargo_grids.*'])(scalar_map('cargo_grids', 'Cargo grids', 'Grid', 'Capacity', 'SCU'))

D.decl('ships', 'ship', '''
head maker | Maker
head role | Role
head career | Career
head ship_specs.vehicle | Vehicle
head ship_specs.size | Size
head _variant | Variant
head ship_specs.paints | Stock paints
stats Ship
group Role and crew
crew | Crew |
group Cargo
cargo_scu | Cargo | SCU
cargo_how | Cargo read from |
group Flight
ship_specs.flight.scm_speed | SCM speed | m/s
ship_specs.flight.max_speed | Top speed | m/s
ship_specs.flight.boost_forward | Boost forward | m/s
ship_specs.flight.boost_backward | Boost backward | m/s
ship_specs.flight.angular_velocity.x | Pitch rate (x) | degrees a second
ship_specs.flight.angular_velocity.y | Roll rate (y) | degrees a second
ship_specs.flight.angular_velocity.z | Yaw rate (z) | degrees a second
ship_specs.flight.boost_capacitor | Boost capacitor |
ship_specs.flight.boost_regen | Capacitor regained a second |
ship_specs.flight.controller | Flight controller |
group Fuel and quantum
ship_specs.fuel.hydrogen_scu | Hydrogen fuel | SCU
ship_specs.fuel.quantum_scu | Quantum fuel | SCU
ship_specs.fuel.external_scu | External fuel tanks | SCU
ship_specs.fuel.intake_rate | Fuel intake rate |
group Signatures
ship_specs.signature.em | Electromagnetic multiplier |
ship_specs.signature.ir | Infrared multiplier |
ship_specs.signature.cs | Cross-section multiplier |
group Health and shield
ship_specs.health | Health |
ship_specs.shield.face_type | Shield type |
ship_specs.shield.max_reallocation | Shield reallocation at most |
ship_specs.shield.reconfiguration_cooldown | Shield reconfiguration cooldown | seconds
custom ship_fit
table ship_specs.thrusters.* | Thrusters | @key:Type, n:Count, thrust:Thrust
custom ship_cargo_grids
custom loadout
consume kind
consume ship_specs.src.record
''' + ''.join('hide ship_specs.loadout[]%s | an empty entry of the stock loadout, with no port and no item\n'
              'hide ship_specs.loadout[]%s.left_out | why the item is no record of the guide, '
              'its name shown unlinked\n' % (('.under[]' * d,) * 2) for d in range(2)) + '''
hide maker_code | the maker's code, whose name is shown as Maker
hide ship_specs.maker | the maker's code from the specs, whose name is shown as Maker
hide ship_specs.name | the name from the specs, the same as the page's name
hide ship_specs.id | the specs record's id, the same as the page's id
hide ship_specs.kind | the word ship on every specs record, which the page says
hide ship_specs.guid | the specs record's GUID, which only the patch diff matches by
hide ship_specs.class | the class key as the game spells it, which the id repeats
hide ship_specs.src.file | the record's file in the game's database, a build detail
hide ship_specs.variant | the specs' variant mark, merged into the Variant shown
hide variant | the ships table's variant mark, merged into the Variant shown
hide no_base | marks a class only the specs hold, a build detail
hide ship_specs.flight.scm | the speed keys' short spelling the compile test fixture uses
hide ship_specs.flight.max | the speed keys' short spelling the compile test fixture uses
hide operator_modes | the pilot seat's operator mode record name, a build detail
hide pilot_seat | the seat item the operator modes were read from, a build detail
consume src
''', maps=('cargo_grids', 'ship_specs.thrusters'))


for _t in ('blueprints', 'contracts', 'locations', 'ores', 'ships'):
    D.PENDING.discard(_t)
