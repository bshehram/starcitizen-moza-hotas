"""scguide.kb.loot - the `loot` table: the game's loot tables and what they can drop (plan T854, stage K10).

Read from the game's database [game] (the record types of plan 4.3's K10 row, counted in `_meta.census`):

  LootTableV3Record                        a loot table (`type` "table"): its entries, each with a weight and
                                           an archetype, either a link to a LootArchetypeV3Record or the
                                           archetype written inline (its picks), and the entry's options
                                           (choice limit, duplicate limit, priority, chance to exist)
  LootArchetypeV3Record                    an archetype (`type` "archetype"): weighted picks, each choosing
                                           items by a selector, with a stack size and items spawned with it
  LootV3SecondaryChoicesSingleLayerRecord  one layer of secondary choices (`type` "choices"): weighted
                                           selectors (faction, rarity, manufacturer) [inferred: they weigh
                                           among the items a pick offers; what reads them is not in the files]
  LootV3SecondaryChoicesMultiLayerRecord   a stack of those layers (`type` "choice_layers"), as links
  Tag                                      the tag database: every tag a selector names is written as its path
                                           ("Item/Small/MiningModule/Active"); tag names repeat across branches
                                           (70 of the 106 a selector names, on 4.10.201.48085), so the name alone
                                           would not say which tag

Names (the lead's ruling, T870, Dec 15, 2026): the game gives no loot record an English name [game], so each
is named from its record name: the prefix V3LootTable_, V3LootArchetype_ or V3SecondaryChoices_ (else V3)
cut, every _ a space; `name_from` "record" says so on each record. The rule of plan 11 that an item is never
named from its class stays the items' rule.

The tag join (settled on 4.10.201.48085, [inferred] from the data): an item has a tag when its
EntityClassDefinition `tags` holds that tag or any tag below it in the tag tree (Tag `children`). A selector
(TagsDNFTerm) picks every tagged item that has all its positive tags and none of its negative ones. Read with
exact tags only, 161 of the build's 359 selectors pick nothing (the clothing archetype's "Clothing" among
them); through the tree, 31 (the mission-item tags and two underbarrel sizes), and "Clothing" picks 1,939
items. A selector that picks nothing keeps its words, is counted in `_meta.selectors`, and is never dropped.
An EntityClassList selector names its items itself.

What a pick's items become: an item of a type a Guide table holds (GEAR_PREFIXES: gear; ITEM_TYPES: ship_item;
VEHICLE_TYPES: ship) with an English name and no "template" in its class name is a link `<kind>:<id>` by the
id rule (the compile checks the target exists); a named item of another type is kept by its name in
`other_items`; an item with no English name, the game's test text as its name ("TEST STRING NAME"), or a
template, is only counted (`not_listed`), as the item tables leave such items out. Items spawned
with a pick (SpawnWith, mode MostSimilar: the game picks among them by likeness [inferred]) and secondary
choices are counted (`matches`), never listed. A record's `links.item` holds every item it can drop: a
table's own picks and those of the archetypes it links, so an item's back-links name both.

Left out, each by a reason of common.REASONS: a record whose short name holds TEMPLATE is a `template`; a
Tag no kept record's selector names is `not_joined` (the join reads every item's tags; the table writes only
the tags its selectors name).

An empty optional-data entry (a null pointer, of a table entry or of a pick) is absent: it writes nothing and
fails nothing. 5.0 PTU 13441759 has two, in V3LootTable_Repair_Medium and _Large [PTU build, provisional]; an
entry of a type the table does not know still fails it (T909).
"""
import re

from . import common

TABLE = 'loot'
KIND = 'loot'
TABLE_T, ARCH_T = 'LootTableV3Record', 'LootArchetypeV3Record'
SINGLE_T, MULTI_T = 'LootV3SecondaryChoicesSingleLayerRecord', 'LootV3SecondaryChoicesMultiLayerRecord'
TAG_T, ENTITY = 'Tag', 'EntityClassDefinition'
TYPE_WORD = {TABLE_T: 'table', ARCH_T: 'archetype', SINGLE_T: 'choices', MULTI_T: 'choice_layers'}
PREFIXES = ('V3LootTable_', 'V3LootArchetype_', 'V3SecondaryChoices_', 'V3')
TEMPLATE_RE = re.compile(r'template', re.I)

# the item types a Guide table holds, by kind (plan 4.2 and 4.3): gear (K5 to K7), ship_item (K3, K4:
# ship_specs.ITEM_TYPES, its blades and paints), ship (the vehicle classes ships.json keys)
GEAR_PREFIXES = ('Char_Armor', 'Char_Clothing', 'WeaponPersonal', 'WeaponAttachment', 'FPS_Consumable', 'Gadget',
                 'Food', 'Drink', 'MobiGlas', 'RemovableChip')
ITEM_TYPES = {'PowerPlant', 'Cooler', 'Shield', 'QuantumDrive', 'JumpDrive', 'Radar', 'QuantumInterdictionGenerator',
              'EMP', 'MissileLauncher', 'BombLauncher', 'WeaponDefensive', 'Turret', 'TurretBase',
              'LifeSupportGenerator', 'WeaponGun', 'Missile', 'WeaponMining', 'MiningModifier', 'SalvageHead',
              'SalvageModifier', 'TractorBeam', 'TowingBeam', 'FlightController', 'Paints'}
VEHICLE_TYPES = ('Vehicle', 'NOITEM_Vehicle')

OPTIONS = {'LootTableOptionalDataV3_ChoiceLimit': ('choiceLimit', 'choice_limit'),
           'LootTableOptionalDataV3_DupeLimit': ('dupeLimit', 'dupe_limit'),
           'LootTableOptionalDataV3_PriorityChoice': ('priorityCount', 'priority'),
           'LootTableOptionalDataV3_ChanceToExist': ('chanceToExist', 'chance')}

SELECT = {
    'select.tags': 'tags an item must have, each as its path in the tag tree (having a tag below one counts)',
    'select.not_tags': 'tags an item must not have, each as its path',
    'select.classes': 'the items an EntityClassList selector names itself, as their class names',
    'matches': 'how many tagged entities of the game the selector picks (0: unresolved, nothing in the files has '
               'the tags); for a pick, every entity before the items are sorted into links, names and counts',
}
PICK = {
    'label': "the designers' label for the pick, as the record spells it (not English text from global.ini)",
    'weight': 'its weight against the other picks of its archetype',
    'items': 'the items it picks that a Guide table holds, as links kind:id, sorted',
    'other_items': 'the English names of the items it picks of a type no Guide table holds, sorted',
    'not_listed': 'how many entities it picks have no English name, the game\'s test text as a name, or are templates '
                  '(no table holds them)',
    'stack.min': 'the fewest of the item spawned at once (stackSize)',
    'stack.max': 'the most of the item spawned at once (stackSize)',
    'spawn_with[].label': "the designers' label of an item spawned with the pick",
    'spawn_with[].chance': 'the chance it spawns with the pick, 0 to 1',
    'spawn_with[].amount.min': 'the fewest spawned with it',
    'spawn_with[].amount.max': 'the most spawned with it',
    'spawn_with[].mode': 'how the game chooses it among the matches (MostSimilar: the most like the pick [inferred])',
}


def _fields():
    f = {
        'type': 'table (a LootTableV3Record), archetype (LootArchetypeV3Record), choices (a single layer of '
                'secondary choices) or choice_layers (a stack of them)',
        'name_from': '"record": the game gives loot records no English name, so the name is the record name with its '
                     'prefix (V3LootTable_, V3LootArchetype_, V3SecondaryChoices_, else V3) cut and _ made spaces '
                     '[inferred]',
        'entries[].label': "a table entry's label, as the designers spelled it",
        'entries[].weight': 'its weight against the table\'s other entries',
        'entries[].archetype': 'the archetype it draws from, a link loot:<id>',
        'entries[].archetype_record': 'the archetype record it names when the table does not keep that record',
        'entries[].choice_limit': 'the most items the entry gives (choiceLimit)',
        'entries[].dupe_limit': 'the most copies of one item it gives (dupeLimit)',
        'entries[].priority': 'how many choices it takes first (priorityCount)',
        'entries[].chance': 'the chance the entry exists at all, 0 to 1 (chanceToExist)',
        'choices[].label': "a secondary choice's label, as the designers spelled it",
        'choices[].weight': 'its weight against the layer\'s other choices',
        'choices[].matches': SELECT['matches'],
        'layers': 'the layers of secondary choices, in order, as links loot:<id>',
        'layer_records': 'the layers it names that the table does not keep (a template), as record names',
        'links.archetype': 'the archetype records a table draws from (links)',
        'links.layer': 'the secondary-choice layers a stack holds (links)',
        'links.item': 'every item the record can drop, as links: its own picks and those of the archetypes it links',
        'src.record': 'the record, as Struct.NAME',
        'src.file': "the record's file in the game's database",
    }
    for where in ('picks[].', 'entries[].picks[].'):
        for k, v in PICK.items():
            f[where + k] = v
        for k, v in SELECT.items():
            f[where + k] = v
            f[where + 'spawn_with[].' + k] = v
    for k, v in SELECT.items():
        if k.startswith('select.'):
            f['choices[].' + k] = v
    return f


FIELDS = _fields()


# ------------------------------------------------------------------------------------- helpers
def name_of_record(short):
    for p in PREFIXES:
        if short.startswith(p) and len(short) > len(p):
            short = short[len(p):]
            break
    return re.sub(r'\s+', ' ', short.replace('_', ' ')).strip()


def number(d, field, rec, where):
    v = d.get(field)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise common.ShapeError(rec, where + field, 'not a number')
    return v


def drop_empty(d):
    return {k: v for k, v in d.items() if v not in (None, '', [], {})}


class Join:
    """The tag tree and every tagged entity's tags (each with the tags above it), read once per source."""

    def __init__(self, ctx):
        src = ctx.src
        self.src = src
        self.names, parent = {}, {}
        for r in ctx.by_struct(TAG_T):
            d = src.record(r, 1) or {}
            self.names[r['name']] = d.get('tagName') or common.short(r['name'])
            for ch in d.get('children') or []:
                if ch:
                    parent[ch] = r['name']
        self.parent = parent
        self.has = {}                       # tag -> the entities that have it or a tag below it
        self.entities = set()
        for it in ctx.items().all:          # the run's one item index (T879): each entity read once per run
            r = it.rec
            tags = [t for t in it.tags if isinstance(t, str) and t]
            if not tags:
                continue
            self.entities.add(r['name'])
            for t in self.closure(tags):
                self.has.setdefault(t, set()).add(r['name'])
        self.by_name = {r['name']: r for r in ctx.by_struct(ENTITY)}
        self.index = ctx.items()
        self._items = {}

    def closure(self, tags):
        out = set()
        for t in tags:
            seen = 0
            while t and t not in out and seen < 64:
                out.add(t)
                t, seen = self.parent.get(t), seen + 1
        return out

    def path(self, tag):
        parts, t, seen = [], tag, 0
        while t and seen < 64:
            parts.append(self.names.get(t) or common.short(t))
            t, seen = self.parent.get(t), seen + 1
        return '/'.join(reversed(parts))

    def match(self, pos, neg):
        if pos:
            sets = sorted((self.has.get(t, set()) for t in pos), key=len)
            m = set(sets[0]).intersection(*sets[1:])
        else:
            m = set(self.entities)
        for t in neg:
            m -= self.has.get(t, set())
        return m

    def item(self, name):
        """('link', 'kind:id') or ('other', English name) or ('none', None) for an entity."""
        if name not in self._items:
            self._items[name] = self._classify(name)
        return self._items[name]

    def _classify(self, name):
        rec = self.by_name.get(name)
        if rec is None or TEMPLATE_RE.search(common.short(name)):
            return 'none', None
        ad = self.index.by_name[name].ad or {}   # the first AttachDef, read once per run (T879)
        nm = common.name_of(self.src, (ad.get('Localization') or {}).get('Name'))
        if not nm or common.placeholder_name(nm):
            return 'none', None
        t = ad.get('Type') or ''
        if t.startswith(GEAR_PREFIXES):
            kind = 'gear'
        elif t in ITEM_TYPES:
            kind = 'ship_item'
        elif t.startswith(VEHICLE_TYPES):
            kind = 'ship'
        else:
            return 'other', nm
        return 'link', '%s:%s' % (kind, common.make_id(name))


class Builder:
    def __init__(self, ctx):
        self.ctx, self.src = ctx, ctx.src
        self.join = Join(ctx)
        self.tags_used = set()
        self.terms = []                     # (where, words, matches) of every selector of a kept record

    # ---------------------------------------------------------------- selectors
    def term(self, t, rec, where):
        if not isinstance(t, dict) or t.get('_type') != 'TagsDNFTerm':
            raise common.ShapeError(rec, where, 'not a TagsDNFTerm')
        pos = [x for x in t.get('positiveTags') or [] if x]
        neg = [x for x in t.get('negativeTags') or [] if x]
        for x in pos + neg:
            if x not in self.join.names:
                raise common.ShapeError(rec, where, 'names %s, which is no Tag record' % x)
        self.tags_used.update(pos + neg)
        sel = drop_empty({'tags': [self.join.path(x) for x in pos], 'not_tags': [self.join.path(x) for x in neg]})
        return sel, self.join.match(pos, neg)

    def selector(self, s, rec, where, kind):
        t = (s or {}).get('_type')
        if t in ('LootArchetypeV3Selector_Tags', 'SpawnWithV3Selector_Tags', 'LootV3SecondaryChoiceEntrySelector_Tags'):
            sel, m = self.term(s.get('tags'), rec, where + '.tags')
        elif t == 'LootArchetypeV3Selector_EntityClasses':
            lst = s.get('entityClasses') or {}
            if lst.get('_type') != 'EntityClassList_Manual':
                raise common.ShapeError(rec, where + '.entityClasses', 'not an EntityClassList_Manual')
            names = [x for x in lst.get('entityClasses') or [] if isinstance(x, str) and x]
            sel, m = drop_empty({'classes': [common.short(x) for x in names]}), {x for x in names if x in self.join.by_name}
        else:
            raise common.ShapeError(rec, where, 'a selector of type %r' % t)
        words = ' '.join(['+' + x for x in sel.get('tags', [])] + ['-' + x for x in sel.get('not_tags', [])]
                         + ['=' + x for x in sel.get('classes', [])]) or '(every tagged item)'
        self.terms.append((kind, words, len(m)))
        return sel, m

    def pick(self, e, rec, where):
        if not isinstance(e, dict) or e.get('_type') != 'LootArchetypeV3Entry':
            raise common.ShapeError(rec, where, 'not a LootArchetypeV3Entry')
        sel, m = self.selector(e.get('selector'), rec, where + '.selector', 'pick')
        links, others, none = set(), set(), 0
        for n in m:
            how, v = self.join.item(n)
            if how == 'link':
                links.add(v)
            elif how == 'other':
                others.add(v)
            else:
                none += 1
        out = {'label': e.get('name') or None, 'weight': number(e, 'weight', rec, where + '.'), 'select': sel,
               'matches': len(m), 'items': sorted(links), 'other_items': sorted(others), 'not_listed': none or None}
        spawn = []
        for i, o in enumerate(e.get('optionalData') or []):
            if not o:
                continue                    # an empty entry (a null pointer) is absent (5.0 PTU's shape; T909)
            w = '%s.optionalData[%d]' % (where, i)
            t = (o or {}).get('_type')
            if t == 'ArchetypeOptionalDataV3_StackSize':
                out['stack'] = self.qrange(o.get('stackSize'), rec, w + '.stackSize')
            elif t == 'ArchetypeOptionalDataV3_SpawnWith':
                ssel, sm = self.selector(o.get('selector'), rec, w + '.selector', 'spawn_with')
                spawn.append(drop_empty({'label': o.get('name') or None,
                                         'chance': number(o, 'chanceToSpawnWith', rec, w + '.'),
                                         'amount': self.qrange(o.get('amountToSpawn'), rec, w + '.amountToSpawn'),
                                         'mode': o.get('mode') or None, 'select': ssel, 'matches': len(sm)}))
            else:
                raise common.ShapeError(rec, w, 'optional data of type %r' % t)
        out['spawn_with'] = spawn
        return drop_empty(out)

    def qrange(self, q, rec, where):
        if q is None:
            return None
        if not isinstance(q, dict) or q.get('_type') != 'QuantityRange_Linear':
            raise common.ShapeError(rec, where, 'not a QuantityRange_Linear')
        return drop_empty({'min': number(q, 'min', rec, where + '.'), 'max': number(q, 'max', rec, where + '.')})

    def picks(self, arch, rec, where):
        if not isinstance(arch, dict) or arch.get('_type') != 'LootArchetypeV3':
            raise common.ShapeError(rec, where, 'not a LootArchetypeV3')
        return [self.pick(e, rec, '%s.entries[%d]' % (where, i)) for i, e in enumerate(arch.get('entries') or [])]

    # ---------------------------------------------------------------- records
    def table(self, rec, d, kept):
        entries, arch_links = [], set()
        lt = d.get('lootTable') or {}
        for i, e in enumerate(lt.get('lootArchetypes') or []):
            w = 'lootTable.lootArchetypes[%d]' % i
            if (e or {}).get('_type') != 'LootTableV3Entry':
                raise common.ShapeError(rec, w, 'not a LootTableV3Entry')
            out = {'label': e.get('name') or None, 'weight': number(e, 'weight', rec, w + '.')}
            a = e.get('archetype') or {}
            if a.get('_type') == 'LootArchetypeV3_RecordRef':
                ref = a.get('lootArchetypeRecord')
                if ref in kept:
                    out['archetype'] = 'loot:%s' % common.make_id(ref)
                    arch_links.add(out['archetype'])
                elif ref:
                    out['archetype_record'] = ref
            else:
                out['picks'] = self.picks(a, rec, w + '.archetype')
            for j, o in enumerate(e.get('optionalData') or []):
                if not o:
                    continue                # an empty entry (a null pointer) is absent: 5.0 PTU 13441759's
                    #                         V3LootTable_Repair_Medium and _Large, lootArchetypes[6].optionalData[1]
                    #                         [PTU build, provisional] (T909)
                spec = OPTIONS.get((o or {}).get('_type'))
                if not spec:
                    raise common.ShapeError(rec, '%s.optionalData[%d]' % (w, j), 'optional data of type %r' % (o or {}).get('_type'))
                out[spec[1]] = number(o, spec[0], rec, '%s.optionalData[%d].' % (w, j))
            entries.append(drop_empty(out))
        return {'entries': entries, 'links': {'archetype': sorted(arch_links)}}

    def build(self):
        census = common.Census()
        kept = {}
        for st in (TABLE_T, ARCH_T, SINGLE_T, MULTI_T):
            census.db(st, self.ctx.count(st))
            for r in self.ctx.by_struct(st):
                if TEMPLATE_RE.search(common.short(r['name'])):
                    census.leave_out(st, 'template')
                else:
                    kept[r['name']] = r
                    census.keep(st)
        records = {}
        for name, r in kept.items():
            d = self.src.record(r, 10) or {}
            rid = common.make_id(name)
            if rid in records:
                raise common.ShapeError(name, 'id', 'the id %r is also %s' % (rid, records[rid]['src']['record']))
            base = {'id': rid, 'guid': r.get('guid') or '', 'kind': KIND, 'type': TYPE_WORD[r['struct']],
                    'name': name_of_record(common.short(name)), 'name_from': 'record'}
            if r['struct'] == TABLE_T:
                base.update(self.table(name, d, kept))
            elif r['struct'] == ARCH_T:
                base['picks'] = self.picks(d.get('lootArchetype'), name, 'lootArchetype')
            elif r['struct'] == SINGLE_T:
                ch = []
                for i, c in enumerate(d.get('choices') or []):
                    w = 'choices[%d]' % i
                    sel, m = self.selector((c or {}).get('selector'), name, w + '.selector', 'choice')
                    ch.append(drop_empty({'label': c.get('name') or None, 'weight': number(c, 'weight', name, w + '.'),
                                          'select': sel, 'matches': len(m)}))
                base['choices'] = ch
            else:
                layers = [x for x in d.get('layers') or [] if x]
                base['layers'] = ['loot:%s' % common.make_id(x) for x in layers if x in kept]
                base['layer_records'] = [x for x in layers if x not in kept]
                base['links'] = {'layer': list(base['layers'])}
            base['src'] = {'record': name, 'file': r.get('file') or ''}
            records[rid] = base
        # every item a record can drop: its own picks and its archetypes'
        own = {rid: self.items_of(r) for rid, r in records.items()}
        for rid, r in records.items():
            items = set(own[rid])
            for a in (r.get('links') or {}).get('archetype') or []:
                items |= own.get(a.split(':', 1)[1], set())
            links = dict(r.get('links') or {})
            links['item'] = sorted(items)
            r['links'] = drop_empty(links)
            records[rid] = drop_empty(r)
        n_tags = self.ctx.count(TAG_T)
        census.db(TAG_T, n_tags)
        census.keep(TAG_T, len(self.tags_used))
        if n_tags - len(self.tags_used):
            census.leave_out(TAG_T, 'not_joined', n_tags - len(self.tags_used))
        meta = {'census': census.as_meta(), 'fields': FIELDS, 'selectors': self.selector_meta(),
                'join': '[inferred] an item has a tag when its EntityClassDefinition tags hold that tag or one below it '
                        'in the tag tree; a tag selector picks every tagged item with all its tags and none of its '
                        'not_tags; settled on 4.10.201.48085, where exact tags leave 161 of 359 selectors empty'}
        return {'_meta': meta, 'records': dict(sorted(records.items()))}

    @staticmethod
    def items_of(r):
        out = set()
        for p in (r.get('picks') or []) + [p for e in r.get('entries') or [] for p in e.get('picks') or []]:
            out.update(p.get('items') or [])
        return out

    def selector_meta(self):
        by = {}
        unres = {}
        for kind, words, n in self.terms:
            k = by.setdefault(kind, {'total': 0, 'unresolved': 0})
            k['total'] += 1
            if not n:
                k['unresolved'] += 1
                unres[words] = unres.get(words, 0) + 1
        return {'total': len(self.terms), 'unresolved': sum(v['unresolved'] for v in by.values()),
                'by_kind': dict(sorted(by.items())), 'unresolved_terms': dict(sorted(unres.items()))}


def build_loot(ctx):
    return Builder(ctx).build()


DECL = {TABLE: {'section': 'gear', 'kinds': {KIND: 'records'},
                'reads': [TABLE_T, ARCH_T, SINGLE_T, MULTI_T, TAG_T]}}
TABLES = {TABLE: build_loot}
