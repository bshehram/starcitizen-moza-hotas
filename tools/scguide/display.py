"""scguide.display - what the app shows of each record, declared once and compiled (plan T854, the D2 note;
stage C3 part A; R-C8, R-A12, R-K5; the shapes are .claude/scbot/notes/T885/briefs/DATA.md section 6).

compile.compile_game calls three things here, and nothing here reads a file:
  census(tables, nodes)          the faults of R-C8: every key path of a declared table's records is shown by a
                                 block, consumed by its page function (CONSUMES) or hidden with a reason of five
                                 words or more (HIDDEN); a path that is none of them is a fault naming the table,
                                 the kind and the path. compile raises BuildError on any fault.
  row_extra(table, node, base)   the derived row columns: `_cat` (the id of the row's one category) and, for a
                                 table with `entries` (armor, clothing), `_base` (True: the base record of a
                                 piece; False: a finish of it)
  page(table, node, links, back, name, ctx)   the record's `page`: an ordered list of blocks
  manifest_part(...)             `display`: {schema, sections: {route: {categories}}, nouns, facet_labels}

Declarations:
  CATEGORY   per table, the rule for a row's category: ('col', path) a column's value, or ('kind',) the
             record's kind; KIND_APART names the kinds that take their kind as category in a table whose
             others go by a column (a pool in `blueprints`, a set in `contracts`). WORDS / KIND_WORDS give each
             value its plural `label` and singular `one`; a value with no entry is shown as it is for both, so a
             patch's new class is never hidden. A row with no value is in the table's last category, `Other`
             (`<table>.other`).
  NOUNS      per table, (singular, plural).
  DECL       per (table, kind), the record page in a small language, one line each:
               head <path> | <Label>                    a fact in the head
               stats <Caption>                          a new stats block
               group <Label>                            a new group of the current stats block
               <path> | <Label> | <unit>                a figure of the current group (unit may be empty)
               text <path> | <Caption>                  a text block of a string, or of a list of strings
               table <path> | <Caption> | col:Label[:unit], ...   a table over a list of records (`x[]`) or a
                                                        map (`x.*`; the column `@key` is the map's key);
                                                        a column `sub:Label:@link` is an address made a link
               custom <name>                            a block made by CUSTOM[name] (it names the paths it
                                                        shows in CUSTOM_PATHS)
               consume <path>                           read by the page function, shown elsewhere (the name)
               hide <path> | <reason of five words or more>
             Paths are dotted; `[]` steps into a list of records, `*` matches any one key (MAPS names the
             maps whose keys are data, not names), and a path ending in `.**` covers everything under it.
  PENDING    tables whose declaration does not cover the installed build's records yet: their census is
             skipped and their page holds only the generic blocks (head, links, yours, ref, note, source).
             compile prints one line naming them; the stage is done when it is empty.

Rules this module keeps:
  - R-A12 / R-K5: a group is emitted only when the record holds one of its figures; inside an emitted group
    a missing figure is null (drawn "?"), never 0 and never an empty string. A table with no rows, a text
    with no paragraph, a head fact with no value: absent.
  - Numbers are formatted here, American style (1,200 and 0.8), never converted: the unit is the one
    `_meta.fields` gives (or the reused table's own), written beside the figure.
  - R-C1: a page depends on the record and its resolved links only, in sorted or declared order.
"""
import math
import re

from . import ids, sections

SCHEMA = 1
FOLD = 12

# ------------------------------------------------------------------------------------------ categories
CATEGORY = {
    'blueprints': ('col', 'category'), 'ores': ('col', 'tier'), 'resources': ('kind',), 'refineries': ('kind',),
    'ships': ('col', 'kind'), 'contracts': ('col', 'kind'), 'locations': ('col', 'kind'), 'shops': ('col', 'kind'),
    'law': ('kind',), 'ship_components': ('col', 'class'), 'ship_weapons': ('col', 'class'),
    'ship_specs': ('col', 'item'), 'fps_weapons': ('col', 'class'), 'armor': ('col', 'class'),
    'clothing': ('col', 'class'), 'tools': ('col', 'class'), 'consumables': ('col', 'class'),
    'misc_items': ('col', 'class'), 'reputation': ('kind',), 'mission_extras': ('kind',),
    'places_extra': ('kind',), 'loot': ('col', 'type'),
}
KIND_APART = {'blueprints': ('pool',), 'contracts': ('set',)}
NONE_VALUES = ('', 'none', 'None', None)      # a value that says nothing: the row goes to Other


def _w(text):
    """'Cooler/Coolers; Radar' -> {'Cooler': ('Coolers', 'Cooler'), 'Radar': ('Radars', 'Radar')}: a value,
    then its plural after a slash (else the value plus s), then its singular after a second slash."""
    out = {}
    for part in text.split(';'):
        bits = [b.strip() for b in part.split('/')]
        if not bits[0]:
            continue
        value = bits[0]
        one = bits[2] if len(bits) > 2 else value[:1].upper() + value[1:]
        out[value] = (bits[1] if len(bits) > 1 and bits[1] else one + 's', one)
    return out


WORDS = {
    'ship_components': _w('Bomb rack; Cooler; Countermeasure launcher; EMP generator; Ground vehicle missile rack;'
                          'Jump drive; Life support/Life support systems/Life support system; Missile rack;'
                          'Power plant; Quantum drive; Quantum interdiction generator; Radar; Shield generator;'
                          'Turret; Utility turret'),
    'ship_weapons': _w('Ground vehicle missile; Gun; Mining laser; Mining module; Missile; Rocket pod; Rocket;'
                       'Salvage head; Salvage module; Torpedo/Torpedoes; Towing beam; Tractor beam module; Tractor beam'),
    'fps_weapons': _w('Barrel Attachment/Barrel attachments/Barrel attachment; Battery/Batteries; Gadgets/Gadgets/Gadget;'
                      'Grenade; HMG/Heavy machine guns/Heavy machine gun; Knife/Knives; LMG/Light machine guns/Light machine gun;'
                      'Magazine; Melee Weapon/Melee weapons/Melee weapon; Optic; Optics Attachment/Optics attachments/Optics attachment;'
                      'Personal Flare/Personal flares/Personal flare; Pistol; Rifle; SMG/Submachine guns/Submachine gun;'
                      'Shotgun; Shouldered/Shoulder-fired weapons/Shoulder-fired weapon; Sniper Rifle/Sniper rifles/Sniper rifle;'
                      'Sniper/Sniper weapons/Sniper weapon; Special/Special weapons/Special weapon;'
                      'Underbarrel Attachment/Underbarrel attachments/Underbarrel attachment; Utility/Utility items/Utility item'),
    'armor': _w('Helmet; Core; Arms/Arms/Arms; Legs/Legs/Legs; Undersuit; Backpack'),
    'clothing': _w('Hat; Eyewear/Eyewear/Eyewear; Jacket; Shirt; Hands/Gloves/Gloves; Legs/Legwear/Legwear;'
                   'Feet/Footwear/Footwear; Backpack; Piercing'),
    'tools': _w('Gadgets/Gadgets/Gadget; Mining Gadgets/Mining gadgets/Mining gadget; Device; Rifle;'
                'mobiGlas/mobiGlas/mobiGlas; Special/Special items/Special item'),
    'consumables': _w('Food/Food/Food; Drink; Medical Consumable/Medical items/Medical item; Consumer Goods/Consumer goods/Consumer good;'
                      'Device; Gadget; Decoration'),
    'misc_items': _w('Novelty/Novelties'),
    'ship_specs': _w('paint/Paints/Paint; flight blade/Flight blades/Flight blade'),
    'blueprints': _w(';'.join('VehicleWeaponsS%d/Ship weapons, size %d/Ship weapon, size %d' % (i, i, i) for i in range(1, 7))
                     + ';' + ';'.join('VehicleComponentS%d/Ship components, size %d/Ship component, size %d' % (i, i, i)
                                      for i in range(0, 5))
                     + '; FPSWeapons/Personal weapons/Personal weapon; FPSArmours/Armor/Armor piece;'
                       'MissionItem/Mission items/Mission item'),
    'ores': _w('Common/Common ores/Common ore; Uncommon/Uncommon ores/Uncommon ore; Rare/Rare ores/Rare ore;'
               'Epic/Epic ores/Epic ore; Legendary/Legendary ores/Legendary ore'),
    'ships': _w('ship; ground vehicle; power suit'),
    'contracts': _w(';'.join('%s/%s contracts/%s contract' % (v, v.capitalize(), v.capitalize()) for v in (
        'combat', 'hauling', 'delivery', 'mining', 'bounty', 'collection', 'salvage', 'refueling', 'event',
        'investigation', 'maintenance', 'job', 'service beacon'))),
    'locations': _w('system; star; planet; moon; belt; field; asteroid cluster; station; gateway; jump point;'
                    'transit point; landing zone; outpost; asteroid base; comm array; point of interest/Points of interest/Point of interest;'
                    'orbital marker; region; settlement'),
    'shops': _w('item shop; commodity terminal; refinery/Refineries; rental; ship dealer; landing services/Landing services/Landing services;'
                'other/Other shops/Other shop'),
    'loot': _w('table/Loot tables/Loot table; archetype/Loot archetypes/Loot archetype;'
               'choice_layers/Choice layers/Choice layer; choices/Secondary choices/Secondary choice'),
}
KIND_WORDS = _w('org/Organizations/Organization; ladder/Reputation ladders/Reputation ladder; faction/AI factions/AI faction;'
                'rank/Ranks/Rank; crime/Crimes/Crime; jurisdiction/Jurisdictions/Jurisdiction; refinery/Refineries/Refinery;'
                'method/Refining methods/Refining method; pool/Blueprint pools/Blueprint pool; set/Mission sets/Mission set;'
                'giver/Givers/Giver; event/Events/Event; contract/Older missions/Older mission; resource/Resources/Resource;'
                'maker/Makers/Maker; bp/Blueprints/Blueprint')

NOUNS = {
    'blueprints': ('blueprint', 'blueprints'), 'ores': ('ore', 'ores'), 'resources': ('resource', 'resources'),
    'refineries': ('refinery', 'refineries'), 'ships': ('ship', 'ships'), 'contracts': ('contract', 'contracts'),
    'locations': ('place', 'places'), 'shops': ('shop', 'shops'), 'law': ('law record', 'law records'),
    'ship_components': ('ship component', 'ship components'), 'ship_weapons': ('ship weapon', 'ship weapons'),
    'ship_specs': ('ship part', 'ship parts'), 'fps_weapons': ('personal weapon', 'personal weapons'),
    'armor': ('armor piece', 'armor pieces'), 'clothing': ('clothing piece', 'clothing pieces'),
    'tools': ('tool', 'tools'), 'consumables': ('consumable', 'consumables'), 'misc_items': ('item', 'items'),
    'reputation': ('reputation record', 'reputation records'), 'mission_extras': ('mission record', 'mission records'),
    'places_extra': ('maker', 'makers'), 'loot': ('loot record', 'loot records'),
}

ID_BAD = re.compile(r'[^a-z0-9_]+')


def slug(v):
    return ID_BAD.sub('_', str(v).lower()).strip('_') or 'x'


def cat_value(table, node):
    """(source, value): ('kind', kind) or ('col', value or None)."""
    rule = CATEGORY.get(table, ('kind',))
    if rule[0] == 'kind' or node.kind in KIND_APART.get(table, ()):
        return 'kind', node.kind
    v = value_at(node.data, rule[1])
    return 'col', (None if v in NONE_VALUES or isinstance(v, (list, dict, bool)) else str(v))


def cat_id(table, node):
    src, v = cat_value(table, node)
    if v is None:
        return '%s.other' % table
    return '%s.%s%s' % (table, 'kind_' if src == 'kind' and CATEGORY.get(table, ('kind',))[0] == 'col' else '', slug(v))


def cat_words(table, src, v):
    if v is None:
        return 'Other', 'Other'
    words = KIND_WORDS if src == 'kind' else WORDS.get(table, {})
    if v in words:
        return words[v]
    s = str(v)
    s = s[:1].upper() + s[1:]           # a value no list words reads as a label all the same (T921: "power suit")
    return s, s


# ---------------------------------------------------------------------------------------- values
def value_at(data, path):
    v = data
    for part in path.split('.'):
        if not isinstance(v, dict):
            return None
        v = v.get(part)
    return v


def num(v):
    """A number American style: 1,200 / 0.8 / 0.0004; never converted, never rounded to 0."""
    if isinstance(v, bool):
        return 'Yes' if v else 'No'
    if isinstance(v, int):
        return '{:,}'.format(v)
    if not math.isfinite(v):
        return str(v)
    if v == int(v) and abs(v) < 1e15:
        return '{:,}'.format(int(v))
    a = abs(v)
    p = 2 if a >= 1 else 2 - int(math.floor(math.log10(a)))
    if p > 10:                  # under 1e-9: three significant figures, never "0" (T899, review T897 F8)
        return '{:.3g}'.format(v)
    return '{:,.{}f}'.format(v, p).rstrip('0').rstrip('.')


def fmt(v):
    """A cell: None, a string, or None for what holds nothing (an empty string, an empty list)."""
    if v is None or v == '' or v == [] or v == {}:
        return None
    if isinstance(v, (bool, int, float)):
        return num(v)
    if isinstance(v, str):
        return v
    if isinstance(v, list) and all(isinstance(x, (str, int, float)) for x in v):
        return ', '.join(fmt(x) for x in v if fmt(x) is not None) or None
    return None


def link_cell(addr, name):
    if isinstance(addr, str) and addr in name:
        return [['l', addr, name[addr]]]
    return fmt(addr)


# ------------------------------------------------------------------------------------- declarations
DECL = {}
CUSTOM = {}
CUSTOM_PATHS = {}
MAPS = {}            # (table, kind) -> paths whose dict keys are data (the census writes them `*`)
PENDING = set()


def decl(table, kind, text, maps=()):
    lines = []
    for raw in text.strip().splitlines():
        line = raw.strip()
        if line and not line.startswith('#'):
            lines.append(line)
    DECL[(table, kind)] = lines
    MAPS[(table, kind)] = tuple(maps)


def parse(table, kind):
    """The declaration as (blocks, shown paths, consumed paths, hidden {path: reason}, head facts)."""
    blocks, shown, consumed, hidden, head = [], [], [], {}, []
    for line in DECL.get((table, kind), []):
        word, _, rest = line.partition(' ')
        parts = [p.strip() for p in rest.split('|')]
        if word == 'head':
            head.append((parts[0], parts[1] if len(parts) > 1 else ''))
            shown.append(parts[0])
        elif word == 'stats':
            blocks.append({'b': 'stats', 'cap': rest.strip() or 'Stats', 'groups': []})
        elif word == 'group':
            if not blocks or blocks[-1]['b'] != 'stats':
                blocks.append({'b': 'stats', 'cap': 'Stats', 'groups': []})
            blocks[-1]['groups'].append({'label': rest.strip(), 'items': []})
        elif word == 'text':
            blocks.append({'b': 'text', 'path': parts[0], 'cap': parts[1] if len(parts) > 1 else ''})
            shown.append(parts[0])
        elif word == 'table':
            cols = []
            for c in (parts[2] if len(parts) > 2 else '').split(','):
                bits = [b.strip() for b in c.split(':')]
                cols.append((bits[0], bits[1] if len(bits) > 1 else '', bits[2] if len(bits) > 2 else ''))
            blocks.append({'b': 'table', 'path': parts[0], 'cap': parts[1] if len(parts) > 1 else '', 'cols': cols})
            base = parts[0]
            for sub, _l, _u in cols:
                if sub != '@key':
                    shown.append(base + '.' + sub)
                elif not base.endswith('*'):
                    raise ValueError('%s %s: @key needs a map path' % (table, kind))
        elif word == 'custom':
            blocks.append({'b': 'custom', 'name': rest.strip()})
            shown.extend(CUSTOM_PATHS.get(rest.strip(), ()))
        elif word == 'consume':
            consumed.append(rest.strip())
        elif word == 'hide':
            hidden[parts[0]] = parts[1] if len(parts) > 1 else ''
        else:
            if not blocks or blocks[-1]['b'] != 'stats' or not blocks[-1]['groups']:
                raise ValueError('%s %s: a figure outside a group: %s' % (table, kind, line))
            path, label, unit = ([p.strip() for p in line.split('|')] + ['', ''])[:3]
            blocks[-1]['groups'][-1]['items'].append((path, label, unit))
            shown.append(path)
    return blocks, shown, consumed, hidden, head


# ------------------------------------------------------------------------------------------- census
def paths_of(data, maps=()):
    """Every key path of a record's data: dotted, `[]` into a list of records, `*` for a key of a map."""
    out = set()

    def walk(v, p):
        if isinstance(v, dict) and v:
            star = p in maps
            for k, x in v.items():
                walk(x, (p + '.' if p else '') + ('*' if star else str(k)))
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            for x in v:
                walk(x, p + '[]')
        else:
            out.add(p)
    walk(data, '')
    return out


def covers(pattern, path):
    """Whether a declared pattern covers a census path. `*` matches one key (a map's key or any name), never a
    step into a list (`x[]`): a table over `x.*` does not read `x.*[].y` (T899: the refinery yields table read
    its rows' figures as absent while the census counted them shown)."""
    if pattern.endswith('.**'):
        stem = pattern[:-3]
        return path == stem or path.startswith(stem + '.') or path.startswith(stem + '[]')
    a, b = pattern.split('.'), path.split('.')
    return len(a) == len(b) and all(x == y or (x == '*' and not y.endswith('[]')) for x, y in zip(a, b))


ALWAYS = ('name', 'kind', 'id')     # shown by the head (the name, the kind line) and the address


def label_faults(table, kind):
    """A declaration's labels (T899, review T897 F5 and F8): every head fact, figure, table column and caption has
    one; no two figures of one group share one; no custom block names a whole subtree (`.**`), so a key a block
    does not read is never counted shown (F1); a custom block is one CUSTOM knows."""
    out = []
    blocks, _s, _c, _h, head = parse(table, kind)
    for path, label in head:
        if not label:
            out.append('head %s has no label' % path)
    for blk in blocks:
        if blk['b'] in ('stats', 'text', 'table') and not blk.get('cap'):
            out.append('a %s block has no caption' % blk['b'])
        for g in blk.get('groups', ()):
            if not g['label']:
                out.append('a group of %s has no label' % blk['cap'])
            seen = set()
            for path, label, _u in g['items']:
                if not label:
                    out.append('%s has no label' % path)
                elif label in seen:
                    out.append('%s repeats the label %r in its group' % (path, label))
                seen.add(label)
        for sub, label, _u in blk.get('cols', ()):
            if not label:
                out.append('the column %s of %s has no label' % (sub, blk['path']))
        if blk['b'] == 'custom':
            if blk['name'] not in CUSTOM:
                out.append('the custom block %s is not defined' % blk['name'])
            for p in CUSTOM_PATHS.get(blk['name'], ()):
                if p.endswith('**'):
                    out.append('the custom block %s claims the whole subtree %s; name the paths it reads'
                               % (blk['name'], p))
    return out


def census(tables, nodes):
    """R-C8: the faults, each 'table kind: path ...'. Labels and reasons are checked too."""
    faults, seen = [], {}
    index_sizes(nodes)          # the loadout tree's size column reads it (the compile calls census first)
    for n in nodes.values():
        if n.table in PENDING or n.table not in tables:
            continue
        key = (n.table, n.kind)
        if key not in DECL:
            faults.append('%s %s: no page is declared (scguide/display.py DECL)' % key)
            seen[key] = None
            continue
        if key not in seen:
            seen[key] = (parse(*key), set())
            (_b, shown, consumed, hidden, _h) = seen[key][0]
            for p, why in sorted(hidden.items()):
                if len(why.split()) < 5:
                    faults.append('%s %s: %s is hidden without a reason of five words or more' % (key + (p,)))
            faults.extend('%s %s: %s' % (key + (f,)) for f in label_faults(*key))
        if seen[key] is None:
            continue
        seen[key][1].update(paths_of(n.data, MAPS.get(key, ())))
    for key, v in sorted((k, v) for k, v in seen.items() if v):
        (_b, shown, consumed, hidden, _h), paths = v
        pats = list(ALWAYS) + shown + consumed + list(hidden)
        for p in sorted(paths):
            if not any(covers(x, p) for x in pats):
                faults.append('%s %s: the key %s is shown nowhere, consumed by no page function and hidden by no '
                              'reason (R-C8)' % (key + (p,)))
    return faults


# --------------------------------------------------------------------------------------------- pages
class Ctx:
    """What a page may read beyond its record: the names of every record (R-C4: a detail carries them),
    the entries of its own table (a set's pieces), the table's category words, and the records of its own table by
    id (`records_of`: a weapon's stock magazine holds its rounds, T921)."""

    def __init__(self, name, entries=None, label_of=None, build=None, records=None):
        self.name, self.entries, self.label_of, self.build = name, entries or {}, label_of or {}, build
        self.records = records if isinstance(records, dict) else {}


def records_of(doc):
    """A game table's records by id ({} for a table of another shape): Ctx's `records`."""
    r = doc.get('records') if isinstance(doc, dict) else None
    return r if isinstance(r, dict) else {}


# (table, kind) -> fn(blocks, node, ctx) -> blocks: a table's own last word on its page's blocks (display_items)
ADJUST = {}


def _rows_of(data, path):
    """[(key or None, record)] of a list path `x[]`/`x.y[]` or a map path `x.*`."""
    if path.endswith('.*'):
        m = value_at(data, path[:-2])
        return sorted(m.items()) if isinstance(m, dict) else []
    if path.endswith('[]'):
        v = value_at(data, path[:-2])
        return [(None, x) for x in v if isinstance(x, dict)] if isinstance(v, list) else []
    return []


def build_table(blk, data, name):
    head, align, rows = [], [], []
    for sub, label, unit in blk['cols']:
        head.append('%s (%s)' % (label, unit) if unit and unit != '@link' else label)
    for key, rec in _rows_of(data, blk['path']):
        row = []
        for sub, _l, unit in blk['cols']:
            v = key if sub == '@key' else value_at(rec, sub)
            row.append(link_cell(v, name) if unit == '@link' else fmt(v))
        if any(c is not None for c in row):
            rows.append(row)
    if not rows:
        return None
    for i in range(len(head)):
        vals = [r[i] for r in rows if isinstance(r[i], str)]
        align.append('r' if vals and all(re.fullmatch(r'[-+]?[0-9][0-9,]*(\.[0-9]+)?', v) for v in vals) else 'l')
    out = {'b': 'table', 'cap': blk['cap'], 'head': head, 'align': align, 'rows': rows}
    if len(rows) > FOLD:
        out['fold'] = FOLD
    return out


def build_stats(blk, data):
    groups = []
    for g in blk['groups']:
        vals = [(label, value_at(data, path), unit) for path, label, unit in g['items']]
        if not any(fmt(v) is not None for _l, v, _u in vals):
            continue
        groups.append({'label': g['label'], 'items': [[l, fmt(v), (u or None) if fmt(v) is not None else None]
                                                      for l, v, u in vals]})
    return {'b': 'stats', 'cap': blk['cap'], 'groups': groups} if groups else None


def build_text(blk, data):
    v = value_at(data, blk['path'])
    paras = [v] if isinstance(v, str) and v.strip() else [x for x in v if isinstance(x, str) and x.strip()] \
        if isinstance(v, list) else []
    return {'b': 'text', 'cap': blk['cap'], 'paras': paras} if paras else None


# what the game's readable files do not hold, per kind (plan 4.2): the `note` block
NOT_IN_FILES = {
    'ship_item': 'The game\'s readable files hold no price and no shop stock.',
    'gear': 'The game\'s readable files hold no price and no shop stock.',
    'item': 'The game\'s readable files hold no price and no shop stock.',
    'ship': 'The game\'s readable files hold no price, no shop stock and no hull-part health.',
    'shop': 'The game\'s readable files hold no shop stock.',
    'refinery': 'The game\'s readable files hold no refinery bonus by station.',
    'contract': 'The game\'s readable files hold no pay the server calculates.',
    'ore': 'The game\'s readable files hold no price.',
}


# A kind's words in KIND_WORDS are for the table that holds it beside others (an older-system `contract` in
# mission_extras); in the table whose own noun it is (`contracts`), the table's noun names it.
OWN_NOUN = {('contracts', 'contract')}


def noun_of(table, kind):
    """The noun a record's heading starts with."""
    if (table, kind) in OWN_NOUN:
        return NOUNS[table][0]
    return KIND_WORDS.get(kind, (None, NOUNS.get(table, (kind,))[0]))[1]


def page(table, node, ctx, src_record=None):
    """The record's `page`: head, its own blocks, links, yours, ref, note, source."""
    data, name = node.data or {}, ctx.name
    key = (table, node.kind)
    blocks, _s, _c, _h, head = parse(*key) if key in DECL and table not in PENDING else ([], [], [], {}, [])
    noun = noun_of(table, node.kind)
    one = ctx.label_of.get(cat_id(table, node), (None, None))[1]
    kind_line = noun[:1].upper() + noun[1:] if isinstance(noun, str) else str(node.kind)
    if one and one != noun and one.lower() != str(noun).lower():
        kind_line += ' · ' + one
    facts = [[label, fmt(value_at(data, path))] for path, label in head if fmt(value_at(data, path)) is not None]
    hb = {'b': 'head', 'kind_line': kind_line, 'facts': facts, 'chips': []}
    shown_name = mission_title(node.name)
    if shown_name != node.name:
        hb['name'] = shown_name
    out = [hb]
    for blk in blocks:
        if blk['b'] == 'stats':
            b = build_stats(blk, data)
        elif blk['b'] == 'text':
            b = build_text(blk, data)
        elif blk['b'] == 'table':
            b = build_table(blk, data, name)
        else:
            b = CUSTOM[blk['name']](table, node, ctx)
        if b:
            out.extend(b if isinstance(b, list) else [b])
    if key in ADJUST:
        out = [hb] + ADJUST[key](out[1:], node, ctx)
    out += [{'b': 'links'}, {'b': 'yours'}, {'b': 'ref'}]
    if node.kind in NOT_IN_FILES:
        out.append({'b': 'note', 'cap': 'Not in the files', 'lines': [NOT_IN_FILES[node.kind]]})
    out.append(source_block(data, src_record or node.raw, GAME_BUILT.get(node.kind)))
    return out


# A kind whose records state no mark but are made from the game's files: a mission set is a family
# `dashboard/reference/build_reference.py` groups from the game's contract records (V1, T914: 170 sets drew "?").
GAME_BUILT = {'set': 'game'}


def source_block(data, fallback, default=None):
    """The `source` block (T899, review T897 F6): `record`, the game record the values were read from (a K table's
    `src.record`, a merged ship's `ship_specs.src.record`), else the reused table's own key; and `mark`, where the
    values come from: a reused table's `src` word (game, ref, seen, user) as the record states it, `game` for a K
    table's record (read from the game's files) or a ship only the specs hold (K4's record), else `default` (a kind
    of `GAME_BUILT`), else absent (nothing states it)."""
    src = data.get('src')
    specs = data.get('ship_specs') if isinstance(data.get('ship_specs'), dict) else {}
    spec_src = specs.get('src') if isinstance(specs.get('src'), dict) else {}
    record = (src.get('record') if isinstance(src, dict) else None) or spec_src.get('record') or fallback
    out = {'b': 'source', 'record': record}
    if isinstance(src, str) and src:
        out['mark'] = src
    elif (isinstance(src, dict) and src.get('record')) or (src is None and spec_src.get('record')):
        out['mark'] = 'game'                 # a K table's record, or a ship only the specs (K4) hold
    elif default:
        out['mark'] = default
    return out


MISSION = re.compile(r'~mission\(([^)]*)\)')


def mission_title(s):
    """A title holding the game's run-time placeholder ~mission(Name) shows [Name] in its place."""
    return MISSION.sub(lambda m: '[%s]' % m.group(1), s) if isinstance(s, str) else s


# ------------------------------------------------------------------------------------------- custom
SIZES = {}      # {kind:id: size} of every record that states one; census() fills it (T899, the ruling on F7)


def index_sizes(nodes):
    SIZES.clear()
    for a, n in nodes.items():
        v = (n.data or {}).get('size') if isinstance(n.data, dict) else None
        if isinstance(v, (int, float, str)) and not isinstance(v, bool) and v != '':
            SIZES[a] = v


LOADOUT_DEPTH = 4       # the tree's depths 0 to 3 (DATA.md section 6); a deeper key is not declared


def tree_loadout(table, node, ctx):
    """The stock loadout as a tree: [depth, port, item (a link when the node links a record), size, type]. The size
    is the linked record's own `size` where it states one, else null (drawn "?"); a node with none of port, item, link and type
    is not drawn. `head` names the four columns."""
    lo = value_at(node.data, 'ship_specs.loadout')
    nodes = []

    def walk(items, depth):
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict) or all(it.get(k) is None for k in ('port', 'item', 'link', 'type')):
                continue
            link = it.get('link')
            cell = link_cell(link, ctx.name) if link else fmt(it.get('item'))
            size = SIZES.get(link) if isinstance(link, str) and link in ctx.name else None
            nodes.append([min(depth, 3), fmt(it.get('port')), cell, fmt(size), fmt(it.get('type'))])
            walk(it.get('under'), depth + 1)
    walk(lo, 0)
    return {'b': 'tree', 'cap': 'Stock loadout', 'head': ['Port', 'Item', 'Size', 'Type'],
            'nodes': nodes} if nodes else None


CUSTOM['loadout'] = tree_loadout
CUSTOM_PATHS['loadout'] = tuple('ship_specs.loadout[]%s.%s' % ('.under[]' * d, k) for d in range(LOADOUT_DEPTH)
                                for k in ('port', 'item', 'link', 'type'))


def scale_ranks(table, node, ctx):
    rungs = []
    for r in value_at(node.data, 'ranks') or []:
        if not isinstance(r, dict):
            continue
        lines = []
        if r.get('drift') not in (None, 0) and r.get('drift_hours'):
            lines.append('Drifts by %s every %s h' % (num(r['drift']), num(r['drift_hours'])))
        if r.get('gated'):
            lines.append('Gated: reaching it needs more than the points')
        if isinstance(r.get('perk'), str) and r['perk']:
            lines.append(r['perk'])
        rung = {'name': r.get('name'), 'min': r.get('min'), 'lines': lines}
        rewards = [link_cell(a, ctx.name) for a in r.get('rewards') or []]
        if rewards:
            rung['rewards'] = rewards
        rungs.append(rung)
    return {'b': 'scale', 'cap': 'Ranks', 'ladder': '%s:%s' % (node.kind, node.id), 'rungs': rungs} if rungs else None


CUSTOM['ranks'] = scale_ranks
CUSTOM_PATHS['ranks'] = ('ranks[].name', 'ranks[].min', 'ranks[].drift', 'ranks[].drift_hours', 'ranks[].gated',
                         'ranks[].perk', 'ranks[].rewards')


def set_pieces(table, node, ctx):
    """An armor or clothing piece: its set's pieces as a table, each piece's finishes folded under it."""
    ent = ctx.entries.get(node.id)
    if not ent:
        return None
    eid, e = ent
    rows = []
    for p in e.get('pieces') or []:
        recs = [r for r in p.get('records') or [] if ('gear:' + r) in ctx.name]
        if not recs:
            continue
        rows.append([fmt(p.get('shown') or p.get('piece')), link_cell('gear:' + recs[0], ctx.name),
                     num(len(recs) - 1) if len(recs) > 1 else None])
    if not rows:
        return None
    out = {'b': 'table', 'cap': 'Set: %s' % (e.get('name') or eid), 'head': ['Piece', 'Item', 'Finishes'],
           'align': ['l', 'l', 'r'], 'rows': rows}
    mine = next((p for p in e.get('pieces') or [] if node.id in (p.get('records') or [])), None)
    fin = [r for r in (mine or {}).get('records') or [] if r != node.id and ('gear:' + r) in ctx.name]
    res = [out]
    if fin and (mine.get('records') or [None])[0] == node.id:
        res.append({'b': 'table', 'cap': 'Finishes', 'head': ['Finish'], 'align': ['l'],
                    'rows': [[link_cell('gear:' + r, ctx.name)] for r in fin], 'fold': 0})
    return res


CUSTOM['set'] = set_pieces
CUSTOM_PATHS['set'] = ()


# ---------------------------------------------------------------------------------------- row extras
def entries_index(doc):
    """{record id: (entry id, entry)} and {record id: True base / False finish} of a table's `entries`."""
    of, base = {}, {}
    for eid, e in sorted(((doc or {}).get('entries') or {}).items()):
        for p in (e or {}).get('pieces') or []:
            for i, r in enumerate(p.get('records') or []):
                of.setdefault(r, (eid, e))
                base.setdefault(r, i == 0)
    return of, base


def has_entries(doc):
    return isinstance((doc or {}).get('entries'), dict)


# ------------------------------------------------------------------------------------------ manifest
def section_of_table(table):
    kinds = sections.TABLES[table]['kinds']
    return sections.section_of(kinds[0])


def categories(tables, nodes):
    """{table: [(cat id, label, one, count)]} in declared order, Other last; and {cat id: (label, one)}."""
    counts, words = {}, {}
    for n in nodes.values():
        if n.table not in tables:
            continue
        src, v = cat_value(n.table, n)
        cid = cat_id(n.table, n)
        counts.setdefault(n.table, {}).setdefault(cid, 0)
        counts[n.table][cid] += 1
        words[cid] = cat_words(n.table, src, v)
    out = {}
    for t, cs in counts.items():
        order = list(WORDS.get(t, {})) if CATEGORY.get(t, ('kind',))[0] == 'col' else []
        declared = ['%s.%s' % (t, slug(v)) for v in order]
        kinds = ['%s.%s%s' % (t, 'kind_' if CATEGORY.get(t, ('kind',))[0] == 'col' else '', slug(k))
                 for k in sections.TABLES[t]['kinds']]
        def rank(cid):
            if cid.endswith('.other'):
                return (3, cid)
            if cid in declared:
                return (0, declared.index(cid))
            if cid in kinds:
                return (1, kinds.index(cid))
            return (2, cid)
        out[t] = [(cid, words[cid][0], words[cid][1], cs[cid]) for cid in sorted(cs, key=rank)]
    return out, words


def manifest_part(tables, nodes, facet_labels):
    cats, _w = categories(tables, nodes)
    secs = {}
    for route in sections.ROUTES:
        ts = [t for t in sections.TABLES if t in cats and section_of_table(t) == route]
        if not ts:
            continue
        lst = []
        allc = sum(c for t in ts for (_i, _l, _o, c) in cats[t])
        if sum(len(cats[t]) for t in ts) > 1:
            lst.append({'id': 'all', 'label': 'All', 'count': allc})
        for t in ts:
            if len(ts) > 1:
                lst.append({'id': t, 'label': sections.TABLES[t].get('label') or t, 'heading': True})
            for cid, label, one, c in cats[t]:
                lst.append({'id': cid, 'label': label, 'one': one, 'table': t, 'count': c})
        secs[route] = {'categories': lst}
    nouns = {t: list(NOUNS.get(t, (t, t))) for t in sections.TABLES if t in tables}
    return {'schema': SCHEMA, 'sections': secs, 'nouns': nouns, 'kind_nouns': kind_nouns(tables),
            'facet_labels': facet_labels}


def kind_nouns(tables):
    """{kind: noun} for every kind of the tables whose tables all name it alike (noun_of): the word a search result
    shows for its kind (T921: "bp" read "Bp"). A kind two tables name apart (gear: a personal weapon, an armor
    piece ...) is left out, and the app shows the kind itself."""
    seen = {}
    for t in sections.TABLES:
        if t not in tables:
            continue
        for k in sections.TABLES[t]['kinds']:
            seen.setdefault(k, set()).add(noun_of(t, k))
    return {k: next(iter(v)) for k, v in sorted(seen.items()) if len(v) == 1 and isinstance(next(iter(v)), str)}


def facet_labels(tables, nodes, name):
    """{table: {'maker': {code: the maker's name}}} for every table whose rows carry a maker code: the
    choice of step 2 (the column paths of sections.TABLES stay as they are); and {table: {path: {value: words}}} for
    the column a table's categories come from, each value worded as its category's one (T921: the list's Category
    column read VehicleComponentS3)."""
    out = {}
    for n in nodes.values():
        if n.table not in tables:
            continue
        rule = CATEGORY.get(n.table, ('kind',))
        if rule[0] == 'col' and n.kind not in KIND_APART.get(n.table, ()):
            v = value_at(n.data, rule[1])
            if isinstance(v, str) and v in WORDS.get(n.table, {}):
                out.setdefault(n.table, {}).setdefault(rule[1], {})[v] = WORDS[n.table][v][1]
        if 'maker' not in sections.TABLES[n.table]['facets']:
            continue
        code = n.data.get('maker') if isinstance(n.data, dict) else None
        if isinstance(code, str) and ('maker:' + ids.ident(code)) in name:
            out.setdefault(n.table, {}).setdefault('maker', {})[code] = name['maker:' + ids.ident(code)]
    return {t: {p: dict(sorted(m.items())) for p, m in sorted(v.items())} for t, v in sorted(out.items())}


# ===================================================================================== declarations
# Units are the ones `_meta.fields` gives (a K table) or none (a reused dashboard table states none per key).
K_COMMON = '''
consume src.record
hide guid | the record's GUID, which only the patch diff matches by
hide src.file | the record's file in the game's database, a build detail
'''
# A reused table's `src` is the record's mark (game, ref, seen, user): the source block shows it (`mark`).
REUSED_COMMON = '''
consume src
'''


def refinery_yields(table, node, ctx):
    """A refinery's yield bonus by ore: `yields` maps an ore to its rows, each a bonus with its source, day and the
    row's own mark (ref or seen; T899, review T897 F2)."""
    rows = []
    m = value_at(node.data, 'yields')
    for ore, rs in sorted(m.items()) if isinstance(m, dict) else []:
        for r in rs if isinstance(rs, list) else []:
            if isinstance(r, dict):
                rows.append([fmt(ore), fmt(r.get('bonus')), fmt(r.get('source')), fmt(r.get('date')), fmt(r.get('src'))])
    rows = [r for r in rows if any(c is not None for c in r[1:])]
    if not rows:
        return None
    out = {'b': 'table', 'cap': 'Yield bonus by ore', 'head': ['Ore', 'Bonus (%)', 'Source', 'Day', 'Mark'],
           'align': ['l', 'r', 'l', 'l', 'l'], 'rows': rows}
    if len(rows) > FOLD:
        out['fold'] = FOLD
    return out


CUSTOM['refinery_yields'] = refinery_yields
CUSTOM_PATHS['refinery_yields'] = ('yields.*[].bonus', 'yields.*[].source', 'yields.*[].date', 'yields.*[].src')

decl('resources', 'resource', REUSED_COMMON + '''
head refined | Refines into
text note | Note
hide guid | the resource's GUID, which only the patch diff matches by
consume record
''')

decl('shops', 'shop', REUSED_COMMON + '''
head place | Place
head inventory | Inventory
text sells | Sells
text sells_src | How that is known
text where | Where in the place
text uex | UEX's name for it
hide name_src | that the name is UEX's, not in the game's own text
text note | Note
hide inventory_file | the shop's inventory file name in the game's archive, a build detail
hide places | the places the shop serves, linked by the compile and shown in the links block
''')

decl('law', 'crime', REUSED_COMMON + '''
stats Law
group Penalty
felony | Felony |
fine_x | Fine multiplier |
lifetime | Lifetime |
table same_name[] | Other records of this name | record:Record, felony:Felony, fine_x:Fine multiplier, lifetime:Lifetime
consume record
''')

decl('law', 'jurisdiction', REUSED_COMMON + '''
head parent | Parent
head respects_parent | Respects its parent's laws
consume record
hide enforces | the crimes it enforces, linked by the compile and shown in the links block
''')

decl('refineries', 'method', REUSED_COMMON + '''
head speed | Speed
head yield | Yield
text detail | In the game's words
''')

decl('refineries', 'refinery', REUSED_COMMON + '''
head system | System
custom refinery_yields
hide place | the station's place, linked by the compile and shown in the links block
''', maps=('yields',))

decl('places_extra', 'maker', K_COMMON + '''
head code | Code
text desc | Description
''')

decl('misc_items', 'item', K_COMMON + '''
head type | Item type
head size | Size
head grade | Grade
stats Stats
group Inventory
volume_uscu | Volume | micro-SCU
resource.capacity_uscu | Holds at most | micro-SCU
table resource.contents[] | Contents when made | resource:Resource, weight:Share
text desc | Description
consume class
''')

decl('ship_specs', 'ship_item', K_COMMON + '''
head size | Size
head maker_name | Maker
head fits | Fits
text fits_note | Fits
stats Flight
group Speed
flight.scm_speed | SCM speed | m/s
flight.max_speed | Top speed | m/s
flight.boost_forward | Boost forward | m/s
flight.boost_backward | Boost backward | m/s
group Rotation
flight.angular_velocity.x | Pitch rate (x) | degrees a second
flight.angular_velocity.y | Roll rate (y) | degrees a second
flight.angular_velocity.z | Yaw rate (z) | degrees a second
group Boost
flight.boost_capacitor | Boost capacitor |
flight.boost_regen | Capacitor regained a second |
group Read from
flight.controller | Flight controller |
consume item
consume maker
hide class | the class key as the game spells it, which the id repeats in lower case
''')

decl('reputation', 'org', K_COMMON + '''
text lore.description | About
stats Standing
group Thresholds
hostile_at.name | Hostile rank |
hostile_at.min | Hostile rank starts at (hostile at or below it: inferred) | reputation points
allied_at.name | Allied rank |
allied_at.min | Allied rank starts at | reputation points
group In the game
lawful | Lawful |
npc | NPC organization |
hidden | Hidden from the reputation app |
ladders_left_out | Ladders left out |
stats Lore
group Lore
lore.founded | Founded |
lore.headquarters | Headquarters |
lore.leadership | Leadership |
lore.area | Area of operation |
lore.focus | Focus |
hide hostile_at.rank | the rank id behind the hostile threshold, whose name and value are shown
hide allied_at.rank | the rank id behind the allied threshold, whose name and value are shown
hide hostile_at.ladder | the ladder of the hostile threshold, a link the links block shows
hide allied_at.ladder | the ladder of the allied threshold, a link the links block shows
hide context | the id of its reputation page context, a key of the table's contexts map
''')

decl('reputation', 'ladder', K_COMMON + '''
head guild | Guild
stats Ladder
group Standing
initial | Starts at | reputation points
ceiling | Highest standing | reputation points
custom ranks
hide scope | the ladder's own scope name in the game's files, a build detail
hide ranks[].guid | each rank record's GUID, which only the patch diff matches by
hide ranks[].key | each rank record's id, a key the contracts' rank bands already resolve
''')

decl('reputation', 'faction', K_COMMON + '''
head faction_type | Faction type
text desc | Description
stats Behavior
group Law
reaction | Default reaction to you |
arrests | May arrest |
polices_crime | Polices crime |
polices_trespass | Polices trespass |
no_legal_rights | No legal rights |
''')

decl('reputation', 'rank', K_COMMON + '''
stats Rank
group Standing
min | Starts at | reputation points
drift | Drift | reputation points
drift_hours | Drift period | hours
gated | Gated |
text perk | Perk
hide on_ladders | the ladders that list this rank, linked by the compile and shown in the links block
''')

decl('mission_extras', 'giver', K_COMMON + '''
head occupation | Occupation
head association | Association
head headquarters | Headquarters
head allies | Allies
head enemies | Rivals
text desc | Description
hide org | the giver's organization address, a link the links block shows
''')

decl('mission_extras', 'event', K_COMMON + '''
text desc | Description
stats Event
group In the files
enabled | Scheduled in the files |
auto_create | Created by the game itself |
track_progress | Keeps a progress count |
''')

decl('mission_extras', 'contract', K_COMMON + '''
head folder | Group
head type | Mission type
head giver | Giver
stats Mission
group Reward
reward.amount | Reward |
reward.currency | Currency |
reward.max | Highest reward |
reward.bonuses | Bonuses add to it |
buy_in | Buy-in | aUEC
group Offered
once | Offered once |
lawful | Lawful |
difficulty | Difficulty |
requires.wanted.min | Lowest crimestat |
requires.wanted.max | Highest crimestat |
table rep[] | Reputation it moves | result:Result, size:Size, org:Organization:@link, ladder:Ladder:@link
table requires.rep[] | Standing it needs | org:Organization:@link, ladder:Ladder:@link, cmp:Comparison, rank:Rank, token:Operator
hide module | the mission's logic file path in the game's archive, a build detail
hide system | the word broker on every record of this kind, which its category already says
hide giver_link | the giver's address, a link the links block shows
hide requires.missions | the missions to complete first, links the links block shows
''')

decl('loot', 'loot', K_COMMON + '''
head type | Type
table entries[] | Entries | label:Entry, weight:Weight, chance:Chance, choice_limit:Gives at most, dupe_limit:Copies at most, priority:Taken first, archetype:Draws from:@link
table picks[] | Picks | label:Pick, weight:Weight, matches:Matches, not_listed:Not listed, other_items:Other items, stack.min:Stack from, stack.max:Stack to
table choices[] | Choices | label:Choice, weight:Weight, matches:Matches
hide picks[].items | the items a pick selects, links the links block shows under Can drop
hide entries[].picks[].** | an entry's own picks, the same selectors its archetype's page shows whole
hide picks[].select.** | the tag selectors behind each pick, the game's internal tag paths
hide picks[].spawn_with[].** | items spawned beside a pick, a rare selector of internal tags
hide choices[].select.** | the tag selectors behind each choice, the game's internal tag paths
hide layers | the choice layers in order, links the links block shows under Layers
hide name_from | the word record on every loot record, since the game names none of them
''')

# Not declared yet against the installed build: their census is skipped and their page is the generic one.
PENDING.update(['blueprints', 'ores', 'ships', 'contracts', 'locations', 'ship_components', 'ship_weapons',
                'fps_weapons', 'armor', 'clothing', 'tools', 'consumables'])

# The other tables' pages, declared per group in their own modules (C3 part A, second half); each takes its
# tables out of PENDING as they are declared.
from scguide import display_core, display_items  # noqa: E402,F401
# What the contract boards and guilds add to those pages (T1077), and the board's own page.
from scguide import display_boards  # noqa: E402,F401
