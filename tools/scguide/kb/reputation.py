"""scguide.kb.reputation - the `reputation` table: ladders, organisations, AI factions (plan T854, K8).

Read from the game's database [game] (record types of plan 4.3's K8 row, counted in `_meta.census`):

  SReputationScopeParams      a ladder (kind `ladder`): its display name, ceiling, starting standing and
                              ordered `standingMap.standings`
  SReputationStandingParams   a rank: display name, `minReputation`, drift, `gated`, perk text; written
                              inside its ladder's `ranks`, rising by `minReputation` (the order
                              dashboard/reference/briefs.json uses), never as a record of its own
  FactionReputation           an organisation as the player sees it (kind `org`): lore, the ladders its
                              reputation page shows (through its SReputationContextUI), allies, enemies,
                              the hostility and allied thresholds
  SReputationContextUI        which ladders an organisation's page shows; all kept in `contexts`
  Faction                     the AI side of an organisation (kind `faction`): lawful or not, default
                              reaction, arrests, allied and enemy factions, and its organisation
  SReputationRewardAmount     a named size of reputation reward; all kept in `reward_sizes`
  SPerkReputationListParams   items handed out at a rank (Wikelo's list); joined into the rank's `rewards`

What is left out, each by a reason of common.REASONS: a ladder, organisation, faction or rank whose
display name is the game's placeholder key (`@LOC_PLACEHOLDER`, `@LOC_UNINITIALIZED`, `@LOC_EMPTY`) is a
`placeholder`; one whose text is missing or empty is `no_name` (never named from its class); a faction or
perk list with TEMPLATE in its record name is a `template`. A rank of a kept ladder stays a step of it
even with no English name (its `name` is then absent), so a ladder keeps every threshold.

Loose ranks (the lead's ruling, T861, Dec 15, 2026): a rank record with an English name that no ladder of
this table lists is kept in `loose_ranks`: either no ladder of the game lists it [game] (two Mercenary
Guild ranks, and the "Applicant" border rank contracts refer to), or only ladders the table leaves out
list it (`on_ladders` names them). An organisation's hostility threshold rank is kept inside its
`hostile_at`.

Guilds [game, 5.0]: six organizations are guilds. Five are `FactionReputation_Guild_*` records (the
Mercenary Guild, the Interstellar Transport Guild, the United Resource Workers, the Academy of Science and the
Imperial Sports Federation), whose standing is on the one ladder they share, scope `Guild`
(ReputationScope_Guild); the Bounty Hunters Guild has a ladder of its own (until 5.0 it was the only guild with
an organization record). The ladders `Security_MercenaryGuild` and `Courier_TransportGuild` are older ones that
no guild's page shows. A ladder carries `guild`, its guild's words split from that scope name [inferred], and
`_meta.guilds` says the rest; no organization is made up for a guild. Which contracts count for a guild, and
where they are taken, is in `briefs.json`, joined by scguide/boards.py.

Text the game has not written yet: "TBD", and "WIP" with a word or two, stand in the lore of four of the guilds
in 5.0. They are no text (`unwritten`), so the field is left out and named in `_meta.lore_unwritten`; so is a
leadership that is only a year (the Mercenary Guild's repeats its founding year, 2542).

The census also counts rank slots (`SReputationScopeParams.standingMap.standings`): every ladder's ranks,
a rank on two ladders counted on each, so the plan's 377 can be checked against the table.
"""
import re

from . import common

TABLE = 'reputation'
DECL = {TABLE: {'section': 'reputation',
                'kinds': {'ladder': 'records', 'org': 'records', 'faction': 'records'},
                'reads': ['SReputationScopeParams', 'SReputationStandingParams', 'FactionReputation',
                          'SReputationContextUI', 'Faction', 'SReputationRewardAmount',
                          'SPerkReputationListParams']}}

SLOTS = 'SReputationScopeParams.standingMap.standings'
LORE = {'entityDescription': 'description', 'entityHeadquarters': 'headquarters', 'entityFounded': 'founded',
        'entityLeadership': 'leadership', 'entityArea': 'area', 'entityFocus': 'focus'}
GEAR_TYPES = ('Char_', 'WeaponPersonal', 'WeaponAttachment', 'FPS_Consumable', 'Gadget', 'Food', 'Drink',
              'MobiGlas', 'RemovableChip')
VEHICLE_TYPES = ('Vehicle', 'NOITEM_Vehicle')

FIELDS = {
    # ladders
    'scope': "the ladder's own scope name in the game's files (dashboard/reference/briefs.json keys its ladders by it)",
    'ceiling': 'the highest standing the ladder reaches (reputationCeiling), in reputation points',
    'initial': 'the standing a player starts at on this ladder (initialReputation), in reputation points',
    'desc': 'the English description, cleaned; absent where the game gives none',
    'guild': '[inferred] the guild a ladder belongs to, its words split from the scope name ending in "Guild"; '
             '(5.0\'s guilds share the ladder of scope `Guild`, which names none of them)',
    'ranks[].key': "the rank record's id (the id rule on its SReputationStandingParams record name)",
    'ranks[].guid': "the rank record's GUID",
    'ranks[].name': "the rank's English name, cleaned; absent where the game gives the rank none (it stays a step)",
    'ranks[].min': 'the standing at which the rank starts (minReputation), in reputation points',
    'ranks[].drift': 'reputation points the standing drifts by over drift_hours (driftReputation), as the record gives it',
    'ranks[].drift_hours': 'the time over which drift applies (driftTimeHours), in hours',
    'ranks[].gated': 'whether reaching the rank needs more than the points (the record\'s `gated` flag)',
    'ranks[].perk': "the rank's perk text, cleaned; absent where the game gives none",
    'ranks[].rewards': 'items handed out at this rank (SPerkReputationListParams), as links kind:id (gear, ship_item or '
                       'ship, by the item\'s type)',
    # orgs
    'npc': 'whether the organisation is an NPC one (isNPC)',
    'hidden': "whether the game hides it from the reputation app (hideInDelpihApp, the game's spelling)",
    'lawful': 'whether the organisation is lawful (the entityLawful property)',
    'lore.description': 'the organisation\'s description from its reputation page',
    'lore.headquarters': 'its headquarters, as the reputation page gives it',
    'lore.founded': 'when it was founded, as the reputation page gives it',
    'lore.leadership': 'its leadership, as the reputation page gives it',
    'lore.area': 'its area of operation, as the reputation page gives it',
    'lore.focus': 'its focus, as the reputation page gives it',
    'context': 'the id of its entry in `contexts`: the ladders its reputation page shows',
    'hostile_at.ladder': 'the ladder its hostility threshold is on (a link)',
    'hostile_at.rank': 'the rank record at which it turns hostile (its id)',
    'hostile_at.name': "that rank's English name",
    'hostile_at.min': "that rank's minReputation (at or below it the organisation is hostile [inferred])",
    'allied_at.ladder': 'the ladder its allied threshold is on (a link)',
    'allied_at.rank': 'the rank record from which it counts the player as allied (its id)',
    'allied_at.name': "that rank's English name",
    'allied_at.min': "that rank's minReputation",
    'ladders_left_out': 'how many ladders its page shows that this table leaves out (no English name or a placeholder)',
    'links.ladder': 'the ladders its reputation page shows, the primary one first (links)',
    'links.ally': 'allied organisations (links)',
    'links.enemy': 'enemy organisations (links)',
    # factions
    'faction_type': 'the AI faction type (factionType): Lawful, Unlawful, PrivateSecurity, ...',
    'reaction': 'the default reaction of its AI to the player (defaultReaction)',
    'arrests': 'whether its AI may arrest (ableToArrest)',
    'polices_trespass': 'whether it polices lawful trespass (policesLawfulTrespass)',
    'polices_crime': 'whether it polices criminality (policesCriminality)',
    'no_legal_rights': 'the record\'s noLegalRights flag',
    'links.org': 'the organisation this AI faction stands for (factionReputationRef; a link)',
    'links.ally_faction': 'allied AI factions (links)',
    'links.enemy_faction': 'enemy AI factions (links)',
}
OTHER_FIELDS = {
    'loose_ranks': 'rank records with an English name that no ladder of this table lists: no ladder of the game lists '
                   'them [game], or only ladders the table leaves out (`on_ladders`); keyed by id, each with id, guid, '
                   'name, min, drift, drift_hours, gated, perk (when it has one), on_ladders (record names, when any) '
                   'and src',
    'contexts': 'every SReputationContextUI: which ladders a reputation page shows; keyed by id, each with id, guid, '
                'sort (sortOrderScope), primary (a ladder link, when the table keeps it), ladders (links, the ones the '
                'table keeps), left_out (how many ladders it shows that the table leaves out) and src',
    'reward_sizes': 'every SReputationRewardAmount: a named size of reputation reward; keyed by id, each with id, guid, '
                    'editor (editorName, the designers\' label), amount (reputation points, negative = a loss) and src',
}


UNWRITTEN = re.compile(r'\s*(TBD|WIP)(\s+\w+){0,2}\s*\Z')


# ------------------------------------------------------------------------------------------ helpers
def unwritten(field, text):
    """Whether a lore text is the game's own note that it has none yet, or a leadership that is only a year."""
    return bool(UNWRITTEN.match(text)) or (field == 'leadership' and text.strip().isdigit())


name_and_reason = common.name_and_reason     # one placeholder rule for every extractor (T879)


def src_of(rec):
    return {'record': rec['name'], 'file': rec.get('file') or ''}


def flag(data, field, rec):
    """A boolean field, or None (left out, R-K5) when the record lacks it; a ShapeError for another type."""
    v = data.get(field)
    if v is None:
        return None
    if not isinstance(v, bool):
        raise common.ShapeError(rec['name'], field, 'not a boolean')
    return v


def number(data, field, rec, required=False):
    """A number field, or None (left out, R-K5) when the record lacks it and it is not required; a
    ShapeError for another type, or for a required one that is missing."""
    v = data.get(field)
    if v is None and not required:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise common.ShapeError(rec['name'], field, 'missing' if v is None else 'not a number')
    return v


def ref_list(data, field, rec):
    v = data.get(field)
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) or x is None for x in v):
        raise common.ShapeError(rec['name'], field, 'not a list of references')
    return [x for x in v if x]


def guild_words(scope):
    """'Courier_TransportGuild' -> 'Transport Guild'; None when the scope names no guild."""
    tail = (scope or '').rsplit('_', 1)[-1]
    if not tail.endswith('Guild') or tail == 'Guild':
        return None
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', tail)


def drop_empty(d):
    return {k: v for k, v in d.items() if v is not None and v != '' and v != [] and v != {}}


# -------------------------------------------------------------------------------------------- build
def build(ctx):
    src = ctx.src
    census = common.Census()
    for struct in DECL[TABLE]['reads']:
        census.db(struct, ctx.count(struct))
    records, loose, contexts, rewards, no_lore = {}, {}, {}, {}, {}

    # ranks, read once each
    rank_rec = {r['name']: r for r in ctx.by_struct('SReputationStandingParams')}
    rank_data = {}

    def rank(name, holder, field):
        if name not in rank_rec:
            raise common.ShapeError(holder, field, 'refers to %s, which is no rank record' % name)
        if name not in rank_data:
            rank_data[name] = src.record(name, 2) or {}
        return rank_rec[name], rank_data[name]

    def rank_row(name, holder):
        r, d = rank(name, holder, 'standingMap.standings')
        text, _why = name_and_reason(src, d.get('displayName'))
        return drop_empty({'key': common.make_id(r['name']), 'guid': r.get('guid') or None, 'name': text,
                           'min': number(d, 'minReputation', r, True), 'drift': number(d, 'driftReputation', r),
                           'drift_hours': number(d, 'driftTimeHours', r), 'gated': flag(d, 'gated', r),
                           'perk': common.name_of(src, d.get('perkDescription'))})

    # ladders
    kept_ladder, ladder_of_scope, on_left_out, kept_ranks = {}, {}, {}, set()
    for r in ctx.by_struct('SReputationScopeParams'):
        d = src.record(r, 3) or {}
        text, why = name_and_reason(src, d.get('displayName'))
        sm = d.get('standingMap')
        if sm is None and why:
            sm = {}                               # a ladder with neither a name nor ranks: nothing to read
        if not isinstance(sm, dict):
            raise common.ShapeError(r['name'], 'standingMap', 'missing')
        standings = ref_list(sm, 'standings', r)
        census.db(SLOTS, (census.types.get(SLOTS, {}).get('db') or 0) + len(standings))   # summed, ladder by ladder
        lid = common.make_id(r['name'])
        if why:
            census.leave_out('SReputationScopeParams', why)
            census.leave_out(SLOTS, why, len(standings))
            for s in standings:
                on_left_out.setdefault(s, []).append(r['name'])
            continue
        census.keep('SReputationScopeParams')
        census.keep(SLOTS, len(standings))
        rows = []
        for i, s in enumerate(standings):
            row = rank_row(s, r['name'])
            rows.append((row['min'], i, row))
            kept_ranks.add(s)
        rows.sort(key=lambda x: (x[0], x[1]))     # rising standing: some records list a ladder top first
        rec = drop_empty({'id': lid, 'guid': r.get('guid') or None, 'kind': 'ladder', 'name': text,
                          'scope': d.get('scopeName') or None,
                          'ceiling': number(sm, 'reputationCeiling', r), 'initial': number(sm, 'initialReputation', r),
                          'desc': common.name_of(src, d.get('description')),
                          'guild': guild_words(d.get('scopeName')),
                          'ranks': [x[2] for x in rows], 'src': src_of(r)})
        records[lid] = rec
        kept_ladder[r['name']] = lid
    if SLOTS not in census.types:
        census.db(SLOTS, 0)

    # perk lists: items handed out at a rank
    for r in ctx.by_struct('SPerkReputationListParams'):
        if 'TEMPLATE' in common.short(r['name']).upper():
            census.leave_out('SPerkReputationListParams', 'template')
            continue
        d = src.record(r, 3) or {}
        perks = d.get('perks')
        if not isinstance(perks, list):
            raise common.ShapeError(r['name'], 'perks', 'not a list')
        for p in perks:
            perk = (p or {}).get('perk')
            item = (perk or {}).get('rewardItem') if isinstance(perk, dict) else None
            scope, standing = (p or {}).get('scope'), (p or {}).get('standing')
            if not item or scope not in kept_ladder or not standing:
                raise common.ShapeError(r['name'], 'perks[].perk.rewardItem',
                                        'a perk with no item, or on a ladder the table does not keep')
            ladder = records[kept_ladder[scope]]
            key = common.make_id(standing)
            step = next((x for x in ladder['ranks'] if x['key'] == key), None)
            if step is None:
                raise common.ShapeError(r['name'], 'perks[].standing', '%s is no rank of %s' % (standing, scope))
            step.setdefault('rewards', []).append('%s:%s' % (item_kind(src, item, r['name']), common.make_id(item)))
        census.keep('SPerkReputationListParams')

    # contexts: which ladders a reputation page shows
    for r in ctx.by_struct('SReputationContextUI'):
        d = src.record(r, 3) or {}
        prim = (d.get('primaryScopeContext') or {}).get('scope') if isinstance(d.get('primaryScopeContext'), dict) else None
        listed = [(x or {}).get('scope') for x in (d.get('scopeContextList') or []) if isinstance(x, dict)]
        shown = [s for s in ([prim] + listed) if s]
        cid = common.make_id(r['name'])
        contexts[cid] = drop_empty({
            'id': cid, 'guid': r.get('guid') or None, 'sort': d.get('sortOrderScope') or None,
            'primary': 'ladder:%s' % kept_ladder[prim] if prim in kept_ladder else None,
            'ladders': ['ladder:%s' % kept_ladder[s] for s in shown if s in kept_ladder],
            'left_out': sum(1 for s in shown if s not in kept_ladder) or None, 'src': src_of(r)})
        census.keep('SReputationContextUI')

    # organisations
    kept_org = {}
    org_data = []
    for r in ctx.by_struct('FactionReputation'):
        d = src.record(r, 4) or {}
        text, why = name_and_reason(src, d.get('displayName'))
        if why:
            census.leave_out('FactionReputation', why)
            continue
        kept_org[r['name']] = common.make_id(r['name'])
        org_data.append((r, d, text))
    for r, d, text in org_data:
        oid = kept_org[r['name']]
        lore, lawful = {}, None
        for p in d.get('propertiesBB') or []:
            dp = (p or {}).get('dynamicProperty') or {}
            pname, value = (p or {}).get('name'), dp.get('value')
            if pname == 'entityLawful':
                lawful = value if isinstance(value, bool) else ({'true': True, 'false': False}.get(str(value).lower()))
            elif pname in LORE and isinstance(value, str):
                lore[LORE[pname]] = common.name_of(src, value) if value.startswith('@') else (common.clean_text(value) or None)
                if lore[LORE[pname]] and unwritten(LORE[pname], lore[LORE[pname]]):
                    no_lore.setdefault(oid, []).append(LORE[pname])
                    lore[LORE[pname]] = None
        ctx_name = d.get('reputationContextPropertiesUI')
        cid = common.make_id(ctx_name) if ctx_name else None
        if cid and cid not in contexts:
            raise common.ShapeError(r['name'], 'reputationContextPropertiesUI', '%s is no context record' % ctx_name)
        rec = drop_empty({
            'id': oid, 'guid': r.get('guid') or None, 'kind': 'org', 'name': text,
            'npc': flag(d, 'isNPC', r), 'hidden': flag(d, 'hideInDelpihApp', r), 'lawful': lawful,
            'lore': drop_empty(lore), 'context': cid,
            'hostile_at': threshold(d, 'hostilityParams', r, kept_ladder, rank, src),
            'allied_at': threshold(d, 'alliedParams', r, kept_ladder, rank, src),
            'ladders_left_out': (contexts.get(cid) or {}).get('left_out'),
            'links': drop_empty({
                'ladder': list((contexts.get(cid) or {}).get('ladders') or []),
                'ally': ['org:%s' % kept_org[a] for a in ref_list(d, 'allies', r) if a in kept_org],
                'enemy': ['org:%s' % kept_org[a] for a in ref_list(d, 'enemies', r) if a in kept_org]}),
            'src': src_of(r)})
        for side in ('hostile_at', 'allied_at'):
            if side in rec:
                kept_ranks.add(rec[side].pop('_rec'))
        records[oid] = rec
        census.keep('FactionReputation')

    # AI factions
    kept_faction, fac_data = {}, []
    for r in ctx.by_struct('Faction'):
        if 'TEMPLATE' in common.short(r['name']).upper():
            census.leave_out('Faction', 'template')
            continue
        d = src.record(r, 2) or {}
        text, why = name_and_reason(src, d.get('name'))
        if why:
            census.leave_out('Faction', why)
            continue
        kept_faction[r['name']] = common.make_id(r['name'])
        fac_data.append((r, d, text))
    for r, d, text in fac_data:
        fid = kept_faction[r['name']]
        org = d.get('factionReputationRef')
        records[fid] = drop_empty({
            'id': fid, 'guid': r.get('guid') or None, 'kind': 'faction', 'name': text,
            'desc': common.name_of(src, d.get('description')), 'faction_type': d.get('factionType') or None,
            'reaction': d.get('defaultReaction') or None, 'arrests': flag(d, 'ableToArrest', r),
            'polices_trespass': flag(d, 'policesLawfulTrespass', r), 'polices_crime': flag(d, 'policesCriminality', r),
            'no_legal_rights': flag(d, 'noLegalRights', r),
            'links': drop_empty({
                'org': ['org:%s' % kept_org[org]] if org in kept_org else [],
                'ally_faction': ['faction:%s' % kept_faction[a] for a in ref_list(d, 'alliedFactions', r) if a in kept_faction],
                'enemy_faction': ['faction:%s' % kept_faction[a] for a in ref_list(d, 'enemyFactions', r) if a in kept_faction]}),
            'src': src_of(r)})
        census.keep('Faction')

    # rank records: kept on a ladder or as a threshold, else loose with a name, else left out
    for r in ctx.by_struct('SReputationStandingParams'):
        if r['name'] in kept_ranks:
            census.keep('SReputationStandingParams')
            continue
        _r, d = rank(r['name'], r['name'], 'displayName')
        text, why = name_and_reason(src, d.get('displayName'))
        if why:
            census.leave_out('SReputationStandingParams', why)
            continue
        rid = common.make_id(r['name'])
        loose[rid] = drop_empty({'id': rid, 'guid': r.get('guid') or None, 'name': text,
                                 'min': number(d, 'minReputation', r, True), 'drift': number(d, 'driftReputation', r),
                                 'drift_hours': number(d, 'driftTimeHours', r), 'gated': flag(d, 'gated', r),
                                 'perk': common.name_of(src, d.get('perkDescription')),
                                 'on_ladders': sorted(set(on_left_out.get(r['name']) or [])), 'src': src_of(r)})
        census.keep('SReputationStandingParams')

    for r in ctx.by_struct('SReputationRewardAmount'):
        d = src.record(r, 1) or {}
        wid = common.make_id(r['name'])
        rewards[wid] = drop_empty({'id': wid, 'guid': r.get('guid') or None, 'editor': d.get('editorName') or None,
                                   'amount': number(d, 'reputationAmount', r, True), 'src': src_of(r)})
        census.keep('SReputationRewardAmount')

    for part, rows in (('loose_ranks', loose), ('contexts', contexts), ('reward_sizes', rewards)):
        for k, v in rows.items():
            if not v.get('guid'):
                raise common.TableError('%s: %s.%s has no guid (R-K4)' % (TABLE, part, k))
            for path, val in common.leaf_paths(v):
                if val is None or val == '':
                    raise common.TableError('%s: %s.%s: %s is empty (R-K5)' % (TABLE, part, k, path))

    guilds = sorted({rec['guild'] for rec in records.values() if rec.get('guild')})
    org_guilds = sorted(rec['name'] for rec in records.values() if rec['kind'] == 'org' and is_guild(rec, records))
    meta = {'census': census.as_meta(), 'fields': FIELDS, 'other_fields': OTHER_FIELDS,
            'guilds': {'from_ladders': guilds, 'with_an_organisation': org_guilds,
                       'note': 'A guild\'s organization shows the shared guild ladder (scope Guild) or one that names it '
                               '[game]; a ladder whose guild words name no organization is an older one, and no '
                               'organization is made up for it.'},
            'lore_unwritten': {k: sorted(v) for k, v in sorted(no_lore.items())},
            'counts': {'ladders': sum(1 for x in records.values() if x['kind'] == 'ladder'),
                       'ranks_on_kept_ladders': sum(len(x['ranks']) for x in records.values() if x['kind'] == 'ladder'),
                       'orgs': len(kept_org), 'factions': len(kept_faction), 'loose_ranks': len(loose)}}
    return {'_meta': meta, 'records': dict(sorted(records.items())), 'loose_ranks': dict(sorted(loose.items())),
            'contexts': dict(sorted(contexts.items())), 'reward_sizes': dict(sorted(rewards.items()))}


def is_guild(org, records):
    """Whether an organization's page shows a guild's ladder: the one the guilds share, or one named for it."""
    lads = [records.get(a.split(':', 1)[1]) or {} for a in (org.get('links') or {}).get('ladder') or []]
    return any(x.get('scope') == 'Guild' or (x.get('guild') and x['guild'] == org.get('name')) for x in lads)


def threshold(d, field, rec, kept_ladder, rank, src):
    """An organisation's hostility or allied threshold: {ladder, rank, name, min, _rec}, or None when the
    record names none (both references empty)."""
    p = d.get(field)
    if p is None:
        return None
    if not isinstance(p, dict):
        raise common.ShapeError(rec['name'], field, 'not a structure')
    scope, standing = p.get('scope'), p.get('standing')
    if not scope and not standing:
        return None
    if scope not in kept_ladder or not standing:
        raise common.ShapeError(rec['name'], field, 'a threshold on a ladder the table does not keep, or with no rank')
    r, sd = rank(standing, rec['name'], field + '.standing')
    return drop_empty({'ladder': 'ladder:%s' % kept_ladder[scope], 'rank': common.make_id(standing),
                       'name': common.name_of(src, sd.get('displayName')),
                       'min': number(sd, 'minReputation', r, True), '_rec': standing})


def item_kind(src, item, holder):
    """The kind an item handed out by a perk is filed under: gear for personal items, ship for a vehicle,
    ship_item for anything else attachable. A ShapeError when the item has no attach type."""
    d = src.record(item, 3) or {}
    for c in d.get('Components') or []:
        if isinstance(c, dict) and c.get('_type') == 'SAttachableComponentParams':
            t = ((c.get('AttachDef') or {}).get('Type')) or ''
            if t.startswith(GEAR_TYPES):
                return 'gear'
            if t.startswith(VEHICLE_TYPES):
                return 'ship'
            if t:
                return 'ship_item'
    raise common.ShapeError(holder, 'perks[].perk.rewardItem', '%s has no attach type' % item)


def briefs_problems(table, briefs):
    """Every way the table's ladders differ from dashboard/reference/briefs.json's `ladders` (the done-when of
    K8): each ladder of briefs found by its `scope`, with the same rank names in the same order. [] when
    they agree."""
    out = []
    by_scope = {r.get('scope'): r for r in (table.get('records') or {}).values() if r.get('kind') == 'ladder'}
    for key, lad in sorted((briefs.get('ladders') or {}).items()):
        mine = by_scope.get(lad.get('scope'))
        if mine is None:
            out.append('briefs ladder %s (scope %s) is no ladder of the table' % (key, lad.get('scope')))
            continue
        names = [x.get('name') for x in mine['ranks']]
        if names != list(lad.get('ranks') or []):
            out.append('briefs ladder %s: ranks %s, the table has %s' % (key, lad.get('ranks'), names))
        if mine.get('name') != lad.get('name'):
            out.append('briefs ladder %s: named %r, the table %r' % (key, lad.get('name'), mine.get('name')))
    return out


TABLES = {TABLE: build}
