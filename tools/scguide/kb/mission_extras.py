"""scguide.kb.mission_extras - what the reused contracts.json and briefs.json lack (plan T854, stage K9).

Read from the game's database [game] (record types of plan 4.3's K9 row, counted in `_meta.census`):

  MissionGiver        a giver (kind `giver`): name, description, headquarters, its organisation
                      (`org:<id>`, the FactionReputation by the id rule of K8's table), occupation,
                      association, allies and enemies as the reputation page words them
  MissionScenario     an event (kind `event`): what switches a group of missions on; `enabled` is the
                      file's schedule switch, which says nothing of what runs on the live servers
  MissionBrokerEntry  a mission of the OLDER mission system (kind `contract`, `system` "broker"), one
                      record each, with the fields a before / after comparison of two builds needs:
                      title, giver, type, reward, buy-in, reputation rewards, requirements (reputation
                      expression, wanted level, missions done first), lawful, once only, its module
  MissionType         every mission type with its English name, in `mission_types`
  ScenarioProgress    an event's point ladder per AI faction and its resource multipliers, in `progress`
  MissionOrganization every mission organisation, in `organizations` (most have no name of their own)

Left out, each by a reason of common.REASONS: a giver or mission type whose display name is the game's
placeholder key (`@LOC_PLACEHOLDER`, `@LOC_UNINITIALIZED`, `@LOC_EMPTY`) is a `placeholder`, one whose text
is missing a `no_name`; a broker entry flagged notForRelease is `not_released`; one that is a row of
dashboard/reference/briefs.json (the legacy hauls; briefs keys them by the entry's short name) is
`other_table`; a released one with no title text is `no_name`.

An event has no English name in global.ini [game]: its `name` is the scenario's own `name` field, the
designers' words in the record (never its class name).

Whether the broker entries are still offered (plan 4.3 [verify]), measured on 4.10.201.48085 (T868,
2026-12-15): of the 1,592 released entries that are no row of briefs, 1,573 name a mission module
(`missionModule`, a Subsumption XML) that is not in the installed Data.p4k, 13 name one that is, 6 name
none [game: the archive's name list]; none of the 1,592 is named in the user's 105 game logs [seen]. So
nearly all are most likely retired [inferred]. The table keeps each one's `module`; whether that file
exists is not checked here (an extractor reads only records, R-K1).

Ids: every record and map entry is keyed by the id rule on its record's short name; `guid` is the
record's own, so the diff of two builds matches a mission by it.
"""
from . import common

TABLE = 'mission_extras'
DECL = {TABLE: {'section': 'missions',
                'kinds': {'giver': 'records', 'event': 'records', 'contract': 'records'},
                'reads': ['MissionGiver', 'MissionType', 'MissionScenario', 'ScenarioProgress',
                          'MissionOrganization', 'MissionBrokerEntry']}}

CMP = {'GreaterThanOrEqualTo': '>=', 'GreaterThan': '>', 'EqualTo': '=', 'LessThanOrEqualTo': '<=',
       'LessThan': '<', 'NotEqualTo': '!='}
TOKENS = {'SReputationMissionRequirementExpression_And': 'and', 'SReputationMissionRequirementExpression_Or': 'or',
          'SReputationMissionRequirementExpression_Not': 'not',
          'SReputationMissionRequirementExpression_LeftParenthesis': '(',
          'SReputationMissionRequirementExpression_RightParenthesis': ')'}
GIVER_REQ = 'SReputationMissionGiverRequirementParams'
BROKER_ROOT = 'libs/foundry/records/missionbroker/'

FIELDS = {
    # givers
    'desc': 'the English description, cleaned; absent where the game gives none',
    'headquarters': "a giver's headquarters, cleaned",
    'org': "a giver's organisation, `org:<id>` (the FactionReputation record by the id rule, as the reputation table keys it)",
    'occupation': "a giver's occupation from its reputation page, cleaned",
    'association': "a giver's association from its reputation page, cleaned",
    'allies': "a giver's allies as its reputation page words them, cleaned",
    'enemies': "a giver's rivals as its reputation page words them, cleaned",
    # events
    'enabled': "an event's schedule switch in the files (schedule.enabled); what runs on the live servers is not in them",
    'auto_create': 'whether the game creates the event by itself (auto_create)',
    'track_progress': 'whether the event keeps a progress count (track_progress)',
    # broker entries
    'system': '"broker": a mission of the older mission system (MissionBrokerEntry), not a contract generator\'s',
    'folder': "the entry's folder under the game's missionbroker records (its group: cargo, delivery, ...)",
    'type': "the mission type, `<id>` of `mission_types` (MissionType by the id rule)",
    'giver': "the giver's name as the mission shows it (missionGiver), cleaned",
    'giver_link': "the giver record, `giver:<id>` (missionGiverRecord), when the entry names one",
    'reward.amount': 'the reward (missionReward.reward), in the currency of reward.currency',
    'reward.max': 'the highest reward when it can grow (missionReward.max); absent where the record gives 0 (none set)',
    'reward.currency': 'the currency of the reward (missionReward.currencyType)',
    'reward.bonuses': 'whether bonuses add to the reward (missionReward.plusBonuses)',
    'buy_in': 'what taking the mission costs (missionBuyInAmount), in aUEC',
    'rep[].result': 'the mission result the reputation change applies to: the slot of missionResultReputationRewards, '
                    'named by the EMissionResult enum in its order [inferred], else "result <n>"',
    'rep[].org': 'the organisation whose reputation moves, `org:<id>`',
    'rep[].ladder': 'the ladder that moves, `ladder:<id>` (SReputationScopeParams by the id rule)',
    'rep[].size': 'the size of the change, an id of the reputation table\'s `reward_sizes` (SReputationRewardAmount)',
    'requires.rep[].token': 'an operator of the reputation requirement expression: and, or, not, ( or )',
    'requires.rep[].org': 'the organisation whose standing is compared, `org:<id>`',
    'requires.rep[].ladder': 'the ladder compared, `ladder:<id>`',
    'requires.rep[].rank': "the rank compared against: the rank's id in the reputation table (in a ladder's ranks or in loose_ranks)",
    'requires.rep[].cmp': 'the comparison of the standing with the rank: >=, >, =, <=, < or !=',
    'requires.wanted.min': 'the lowest crimestat (wanted level) at which the mission is offered',
    'requires.wanted.max': 'the highest crimestat (wanted level) at which the mission is offered',
    'requires.missions': 'missions to complete first (requiredMissions), `contract:<id>` each',
    'lawful': 'whether the mission is lawful (lawfulMission)',
    'once': 'whether the mission is offered only once (onceOnly)',
    'difficulty': 'the difficulty the record gives (missionDifficulty); absent where the files give -1, which '
                  'means none set (R-K5: never a stand-in value)',
    'module': "the mission's logic file (missionModule, a Subsumption XML path in the game's archive)",
}

OTHER_FIELDS = {
    'mission_types': 'every MissionType kept: keyed by id, each with id, guid, name (its English name, cleaned) and src',
    'progress': 'every ScenarioProgress: an event\'s point ladder; keyed by id, each with id, guid, factions (`faction:<id>` '
                'per tier list), tiers (how many tier steps the lists hold), resources ({ResourceType id: UEC per SCU}, '
                'when it has multipliers) and src',
    'organizations': 'every MissionOrganization: keyed by id, each with id, guid, org (`org:<id>`, when it names a '
                     'FactionReputation), weighting and src',
}


# ------------------------------------------------------------------------------------------ helpers
name_and_reason = common.name_and_reason     # one placeholder rule for every extractor (T879)


def src_of(rec):
    return {'record': rec['name'], 'file': rec.get('file') or ''}


def drop_empty(d):
    return {k: v for k, v in d.items() if v is not None and v != '' and v != [] and v != {}}


def typed(d, field, kinds, rec, what):
    """A field of the given type(s), None when absent; a ShapeError (plan 4.13) for another type."""
    v = d.get(field)
    if v is None:
        return None
    if isinstance(v, bool) and bool not in kinds:
        raise common.ShapeError(rec['name'], field, 'not ' + what)
    if not isinstance(v, kinds):
        raise common.ShapeError(rec['name'], field, 'not ' + what)
    return v


def number(d, field, rec):
    return typed(d, field, (int, float), rec, 'a number')


def difficulty(d, rec):
    """missionDifficulty, or None where the files give -1, their word for none set (T899, review T897 F4: shown as
    -1 on 1,091 of 1,526 kept records; R-K5)."""
    v = number(d, 'missionDifficulty', rec)
    return None if v == -1 else v


def flag(d, field, rec):
    return typed(d, field, (bool,), rec, 'a boolean')


def link(kind, ref):
    return '%s:%s' % (kind, common.make_id(ref)) if isinstance(ref, str) and ref.strip() else None


def folder_of(rec):
    f = (rec.get('file') or '').replace('\\', '/').lower()
    parts = f[len(BROKER_ROOT):].split('/')[:-1] if f.startswith(BROKER_ROOT) else []
    return '/'.join(parts) or None


def result_names(src, n):
    names = (getattr(src, 'enums', None) or {}).get('EMissionResult')
    if isinstance(names, list) and len(names) == n and all(isinstance(x, str) for x in names):
        return names
    return ['result %d' % i for i in range(n)]


# -------------------------------------------------------------------------------------------- build
def build(ctx):
    src = ctx.src
    census = common.Census()
    for struct in DECL[TABLE]['reads']:
        census.db(struct, ctx.count(struct))
    records, types, progress, orgs = {}, {}, {}, {}

    # givers
    for r in ctx.by_struct('MissionGiver'):
        d = src.record(r, 2) or {}
        name, why = name_and_reason(src, d.get('displayName'))
        if why:
            census.leave_out('MissionGiver', why)
            continue
        props = {}
        for p in d.get('propertiesBB') or []:
            dyn = (p or {}).get('dynamicProperty') or {}
            if isinstance(dyn.get('value'), str) and dyn['value'].startswith('@'):
                props[(p or {}).get('name')] = common.name_of(src, dyn['value'])
        words = lambda field: '; '.join(t for t in (common.name_of(src, k) for k in (d.get(field) or [])
                                                   if isinstance(k, str)) if t) or None
        gid = common.make_id(r['name'])
        records[gid] = drop_empty({
            'id': gid, 'guid': r.get('guid') or None, 'kind': 'giver', 'name': name,
            'desc': common.name_of(src, d.get('description')),
            'headquarters': common.name_of(src, d.get('headquarters')),
            'org': link('org', d.get('reputation')),
            'occupation': props.get('entityOccupation'), 'association': props.get('entityAssociation'),
            'allies': words('Allies'), 'enemies': words('Enemies'), 'src': src_of(r)})
        census.keep('MissionGiver')
    kept_givers = {r['name'] for r in ctx.by_struct('MissionGiver') if common.make_id(r['name']) in records}

    # events
    for r in ctx.by_struct('MissionScenario'):
        d = src.record(r, 2) or {}
        name = common.clean_text(d.get('name')) if isinstance(d.get('name'), str) else ''
        if not common.valid_text(name):
            census.leave_out('MissionScenario', 'no_name')
            continue
        sched = d.get('schedule') if isinstance(d.get('schedule'), dict) else {}
        eid = common.make_id(r['name'])
        if eid in records:
            raise common.TableError('%s: %s and another record share the id %s (R-K4)' % (TABLE, r['name'], eid))
        records[eid] = drop_empty({
            'id': eid, 'guid': r.get('guid') or None, 'kind': 'event', 'name': name,
            'desc': common.clean_text(d.get('description')) if isinstance(d.get('description'), str) else None,
            'enabled': flag(sched, 'enabled', r), 'auto_create': flag(d, 'auto_create', r),
            'track_progress': flag(d, 'track_progress', r), 'src': src_of(r)})
        census.keep('MissionScenario')

    # mission types
    for r in ctx.by_struct('MissionType'):
        d = src.record(r, 1) or {}
        name, why = name_and_reason(src, d.get('LocalisedTypeName'))
        if why:
            census.leave_out('MissionType', why)
            continue
        tid = common.make_id(r['name'])
        types[tid] = {'id': tid, 'guid': r.get('guid') or None, 'name': name, 'src': src_of(r)}
        census.keep('MissionType')

    # scenario progress (event point ladders)
    for r in ctx.by_struct('ScenarioProgress'):
        d = src.record(r, 3) or {}
        tiers = [t for t in d.get('factionRewardTiers') or [] if isinstance(t, dict)]
        res = {}
        for m in d.get('multiplierRewards') or []:
            if isinstance(m, dict) and isinstance(m.get('resource'), str):
                res[common.make_id(m['resource'])] = number(m, 'UECPerSCU', r)
        pid = common.make_id(r['name'])
        progress[pid] = drop_empty({
            'id': pid, 'guid': r.get('guid') or None,
            'factions': sorted({link('faction', t.get('faction')) for t in tiers if link('faction', t.get('faction'))}),
            'tiers': sum(len(t.get('tierProgressions') or []) for t in tiers),
            'resources': {k: v for k, v in sorted(res.items()) if v is not None}, 'src': src_of(r)})
        census.keep('ScenarioProgress')

    # mission organisations
    for r in ctx.by_struct('MissionOrganization'):
        d = src.record(r, 1) or {}
        oid = common.make_id(r['name'])
        orgs[oid] = drop_empty({'id': oid, 'guid': r.get('guid') or None, 'org': link('org', d.get('factionReputation')),
                                'weighting': number(d, 'weighting', r), 'src': src_of(r)})
        census.keep('MissionOrganization')

    # broker entries: the older mission system
    briefs = set((ctx.reused('briefs').get('contracts') or {}))
    for r in ctx.by_struct('MissionBrokerEntry'):
        d = src.record(r, 4) or {}
        if flag(d, 'notForRelease', r):
            census.leave_out('MissionBrokerEntry', 'not_released')
            continue
        if common.short(r['name']) in briefs:
            census.leave_out('MissionBrokerEntry', 'other_table')
            continue
        name = common.name_of(src, d.get('title'))
        if not name:
            census.leave_out('MissionBrokerEntry', 'no_name')
            continue
        cid = common.make_id(r['name'])
        if cid in records:
            raise common.TableError('%s: %s and another record share the id %s (R-K4)' % (TABLE, r['name'], cid))
        records[cid] = broker_record(src, r, d, cid, name, types, kept_givers)
        census.keep('MissionBrokerEntry')

    for part, rows in (('mission_types', types), ('progress', progress), ('organizations', orgs)):
        for k, v in rows.items():
            if not v.get('guid'):
                raise common.TableError('%s: %s.%s has no guid (R-K4)' % (TABLE, part, k))
            for path, val in common.leaf_paths(v):
                if val is None or val == '':
                    raise common.TableError('%s: %s.%s: %s is empty (R-K5)' % (TABLE, part, k, path))

    counts = {k: sum(1 for x in records.values() if x['kind'] == k) for k in ('giver', 'event', 'contract')}
    meta = {'census': census.as_meta(), 'fields': FIELDS, 'other_fields': OTHER_FIELDS, 'counts': counts,
            'note': 'The `contract` records are missions of the older mission system (MissionBrokerEntry) that are '
                    'no row of briefs.json: whether the game still offers them is not in the records [verify]; '
                    'the module docstring gives what was measured. Mission chains have no record of their own: '
                    'a mission\'s requirements are its links [inferred].'}
    return {'_meta': meta, 'records': dict(sorted(records.items())), 'mission_types': dict(sorted(types.items())),
            'progress': dict(sorted(progress.items())), 'organizations': dict(sorted(orgs.items()))}


def broker_record(src, r, d, cid, name, types, kept_givers):
    """One broker entry as a `contract` record of the older system."""
    rw = d.get('missionReward') if isinstance(d.get('missionReward'), dict) else {}
    reward = drop_empty({'amount': number(rw, 'reward', r), 'max': (number(rw, 'max', r) or None),
                         'currency': rw.get('currencyType') if isinstance(rw.get('currencyType'), str) else None,
                         'bonuses': flag(rw, 'plusBonuses', r)})
    slots = d.get('missionResultReputationRewards') or []
    if not isinstance(slots, list):
        raise common.ShapeError(r['name'], 'missionResultReputationRewards', 'not a list')
    labels = result_names(src, len(slots))
    rep = []
    for i, slot in enumerate(slots):
        for a in (slot or {}).get('reputationAmounts') or []:
            if (a or {}).get('_type') not in (None, 'SReputationAmountParams'):
                raise common.ShapeError(r['name'], 'missionResultReputationRewards', 'unknown %s' % a.get('_type'))
            rep.append(drop_empty({'result': labels[i], 'org': link('org', a.get('factionReputation')),
                                   'ladder': link('ladder', a.get('reputationScope')),
                                   'size': common.make_id(a['reward']) if isinstance(a.get('reward'), str) else None}))
    expr = []
    for e in ((d.get('reputationRequirements') or {}).get('expression') or []):
        t = (e or {}).get('_type')
        if t in TOKENS:
            expr.append({'token': TOKENS[t]})
        elif t == GIVER_REQ:
            if e.get('comparison') not in CMP:
                raise common.ShapeError(r['name'], 'reputationRequirements', 'comparison %r' % e.get('comparison'))
            expr.append(drop_empty({'org': link('org', e.get('factionReputation')),
                                    'ladder': link('ladder', e.get('reputationScope')),
                                    'rank': common.make_id(e['standing']) if isinstance(e.get('standing'), str) else None,
                                    'cmp': CMP[e['comparison']]}))
        else:
            raise common.ShapeError(r['name'], 'reputationRequirements', 'unknown expression part %r' % t)
    wl = ((d.get('reputationPrerequisites') or {}).get('wantedLevel') or {})
    wanted = drop_empty({'min': number(wl, 'minValue', r), 'max': number(wl, 'maxValue', r)}) if isinstance(wl, dict) else {}
    missions = [link('contract', m) for m in d.get('requiredMissions') or [] if link('contract', m)]
    giver_rec = d.get('missionGiverRecord')
    tid = common.make_id(d['type']) if isinstance(d.get('type'), str) and d['type'].strip() else None
    return drop_empty({
        'id': cid, 'guid': r.get('guid') or None, 'kind': 'contract', 'name': name, 'system': 'broker',
        'folder': folder_of(r), 'type': tid if tid in types else None,
        'giver': common.name_of(src, d.get('missionGiver')),
        'giver_link': link('giver', giver_rec) if giver_rec in kept_givers else None,
        'reward': reward, 'buy_in': number(d, 'missionBuyInAmount', r), 'rep': rep,
        'requires': drop_empty({'rep': expr, 'wanted': wanted, 'missions': missions}),
        'lawful': flag(d, 'lawfulMission', r), 'once': flag(d, 'onceOnly', r),
        'difficulty': difficulty(d, r),
        'module': d.get('missionModule') if isinstance(d.get('missionModule'), str) and d['missionModule'].strip() else None,
        'src': src_of(r)})


TABLES = {TABLE: build}
