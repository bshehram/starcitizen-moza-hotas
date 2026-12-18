"""The place reader: what each contract site of briefs.json is built of, read from the level data.

The dashboard says of an on-foot contract's site "In the open", "Partly indoors" or "Indoors" from
briefs.hand.json `sites`, entries typed by hand. This tool is the evidence
behind them: it finds each site template's places in the game's object containers, classes every
container a place is built of, and gives each site key one word. tests/test_site_places.py holds the
hand entries to it (OS-R5, OS-R10), without reading Data.p4k.

How a place is found [game]. The level data names a site template (a MissionLocationTemplate record)
by its record GUID: on a placed entity (an `entdata/*.entxml` of a container) or in a container's
`metadata/` files. The place is that entity's child containers, or that container, followed through
every child container. A container that holds a placed entity naming the same template is that
entity's parent, not a place, and is left out (a facility that contains its wing). A system's own
container is never a place: its placed entities are read instead.

A container's kind: VOCABULARY below, the first row that fits its path (relative to
Data\\ObjectContainers, lower case). What a kind counts as: "enclosed" (below ground, a station
interior), "complex" (a building complex: a data center's lab building, a distribution center's
outer wing; the user's answer to the plan's Q2, 2026-12-08), "open" (open ground), "room" (a
ground-level building's room: habs, hubs, an outpost's HQ modules, sheds), or nothing (set-ups,
props).

A place's word: with an enclosed container, "indoors" when the place has no open container or its
site's setting is "space", else "mixed"; else, with a complex container, "mixed"; else, with an open
or room container, "open"; else "?". One container is enough: shares and counts decide nothing.

A key's word, from its places: all the same word, that word; places that differ, "mixed"; any "?",
"?". A key with no place of its own reads, in this order: TWINS (a sibling named by hand, with its
evidence); "owner variant", the places of the template whose key is the same but for OWNER_TOKENS;
"instances", the places of every placed template named `<key>_<more>`; "part of", the places of
the longest placed site key of the same class that `<key>` extends; "class", the word every member
of its CLASSES pattern read by the rules above shares. Else "?" (`source` "none"). A site with an
interior type tag (briefs.hand.json `interior_tags`) is marked `tagged`; its word is still the
rule's reading of its places, kept for the comparison with the tag (the table says "indoors" for it
from the tag).

Reads: Data.p4k (Data\\Game2.dcb's MissionLocationTemplate records; every .socpak's XML files),
dashboard/reference/briefs.json (the site keys, their setting and type tags) and briefs.hand.json
(`interior_tags`). briefs.json must be for the installed build: run build_reference.py first.
Writes dashboard/reference/site_places.json: `_meta` (`build`; `sites`; `words`, the untagged keys
per word and the tagged count; `open_folders`, every folder whose containers the vocabulary's last
row caught, sorted), and `sites`, one line per key: `class`, `tagged`, `source`, `from` (the keys
whose places were read, or a class's members), `places` (each `entity`, `n` containers, `word`,
`kinds` with their counts) and `word`. Keys sorted, UTF-8, LF. No container list is written.

Usage (from the project root, after build_reference.py):
    python dashboard/reference/site_places.py           write site_places.json (only when it changed),
                                                        and print what changed
    python dashboard/reference/site_places.py --check   build in memory, write nothing; exit 0 only when
                                                        the committed file is what the installed build gives
    python dashboard/reference/site_places.py --p4k "D:\\...\\LIVE\\Data.p4k"

Stops with a non-zero exit, writing nothing, when the build has no site template record, no container
names one, briefs.json is for another build, or no site key has a place of its own: nothing is written
from an empty read. When --check fails after a patch: run the tool, read what it says changed (a word,
a new place, a new folder in `open_folders`), and correct VOCABULARY, TWINS or the hand file's entries (with
each entry's `n` and expect.counts' four site figures) before committing the table. Needs the game installed and a zstd decoder, as build_reference.py does.
Made from the T468 sweep's scripts (2026-12-08): the scan, the composition and the rule as one tool.
"""
import argparse
import collections
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent                  # ...\mappings\dashboard\reference
sys.path.insert(0, str(HERE))
import build_reference as br  # noqa: E402  (the builder's Data.p4k, DataCore and CryXmlB readers)

gamedata = br.gamedata
SEP = '\\'
PRE = 'data' + SEP + 'objectcontainers' + SEP
OUT = HERE / 'site_places.json'
BRIEFS = HERE / 'briefs.json'
HAND = HERE / 'briefs.hand.json'
WORDS = ('open', 'mixed', 'indoors', '?')
SOURCES = ('own', 'owner variant', 'instances', 'part of', 'class', 'none')
COUNTS = ('enclosed', 'complex', 'open', 'room', 'nothing')

# =========================================================================== the data
# The vocabulary (PLAN.md section 5; the sweep's vocabulary.json has each row's evidence). First row that fits.
# A path is relative to Data\ObjectContainers, lower case; written here with "/" for "\".
#   under: the path starts with one of these.   all: the path holds each.
#   any:   the path holds one; INT_MARK is "the file name has `int` as a whole `_`-separated word".
INT_MARK = '<int>'
VOCABULARY = (
    {'row': 1, 'kind': 'setup', 'counts': 'nothing',
     'under': ('setup/', 'pu/loc/mod/lighting/', 'pu/design/markup/'),
     'what': 'markup, lights and elevator set-ups'},
    {'row': 1, 'kind': 'setup', 'counts': 'nothing', 'any': ('/rm/spawnc/',),
     'what': 'spawn closets: a wall door and a light, no floor or room'},
    {'row': 2, 'kind': 'prop', 'counts': 'nothing',
     'under': ('pu/props/', 'pu/shops/', 'pu/derelict/derelict_settlements/components/', 'pu/loc/mod/common/hangar/'),
     'what': 'loose objects, which stand indoors and outdoors alike'},
    {'row': 3, 'kind': 'under:cave', 'counts': 'enclosed', 'under': ('pu/loc/mod/cave/',),
     'what': "a cave system's entrances, connectors and caps"},
    {'row': 4, 'kind': 'under:bunker', 'counts': 'enclosed', 'under': ('pu/loc/mod/outpost/col/bunkers/',),
     'what': 'bunkers'},
    {'row': 5, 'kind': 'under:cellar', 'counts': 'enclosed', 'any': ('/hq_a/cel_entry_', '/hq_a/cel_module_'),
     'what': "a cellar under an outpost's HQ: an elevator shaft down to cellar rooms"},
    {'row': 6, 'kind': 'under:facility', 'counts': 'enclosed',
     'under': ('pu/loc/mod/ug_facility/', '!test/', '!testmaps/'),
     'what': "underground-facility layouts; the !test paths are the ASD facility's own kit"},
    {'row': 7, 'kind': 'complex:dc-wing', 'counts': 'complex', 'under': ('pu/loc/mod/ugf/',),
     'all': ('/util/struct/', '/struct/m/wing/'),
     'what': "a distribution center's outer wing structures: roofed and walled buildings (Q2)"},
    {'row': 8, 'kind': 'open:dc-structure', 'counts': 'open', 'under': ('pu/loc/mod/ugf/',), 'all': ('/util/struct/',),
     'what': 'landing pads; a compound of barriers and crates'},
    {'row': 8, 'kind': 'open:facility-ext', 'counts': 'open', 'under': ('pu/loc/mod/ugf/',), 'all': ('/asd/util/ext/',),
     'what': "a facility's surface building"},
    {'row': 6, 'kind': 'under:facility', 'counts': 'enclosed', 'under': ('pu/loc/mod/ugf/',),
     'what': 'the rest of the underground-facility kit: rooms and connectors'},
    {'row': 9, 'kind': 'station:int', 'counts': 'enclosed', 'under': ('pu/loc/mod/station/', 'pu/loc/mod/nyx/'),
     'any': (INT_MARK, '/int/', 'processingcaverns', '/operations/', 'ab_int', 'rockcrack_int'),
     'what': 'a station or asteroid-base interior'},
    {'row': 10, 'kind': 'open:station-ext', 'counts': 'open', 'under': ('pu/loc/mod/station/', 'pu/loc/mod/nyx/'),
     'what': "a platform's or base's outer decks"},
    {'row': 11, 'kind': 'complex:lab', 'counts': 'complex', 'under': ('pu/loc/mod/outpost/ht/lab/',), 'any': (INT_MARK,),
     'what': "a lab building's interior: rooms on two levels, data doors (Q2)"},
    {'row': 12, 'kind': 'room', 'counts': 'room', 'any': (INT_MARK, '_int/', '/int/'),
     'what': "a ground-level building's room (habs, hubs, HQ modules, sheds, the hi-tech kit's buildings)"},
    {'row': 13, 'kind': 'open', 'counts': 'open',
     'what': 'everything else: open ground. Every folder it catches is listed in _meta.open_folders'},
)
LAST_ROW = VOCABULARY[-1]

# The owner tokens of rule 5a: a key with one of these as a whole `_` part reads its owner variants' places.
OWNER_TOKENS = ('CFP', 'HH', 'XT', 'Civilian', 'Outlaw', 'NineTails', 'Unowned', 'RoughAndReady', 'Dusters',
                'FrontierFighters', 'Vanduul')

# The classes: rule 5c compares a key with placed keys of its own class, rule 5d gives a key its class's word.
CLASSES = (
    ('remote outposts', r'^Outpost_Col_XS_(Layout|Central)[0-9]{3}_(CFP|HH|XT)$'),
    ('Pyro outposts, S', r'^Outpost_Col_S_Pyro_(CFP|HH|XT)_'),
    ('Pyro outposts, M', r'^Outpost_Col_M_Pyro_(CFP|HH|XT)_'),
    ('ruins, Stanton', r'^Outpost_Colonial_Ruin_Stanton1'),
    ('ruins, Pyro', r'^Outpost_Colonial_Ruin_Medium_Pyro_'),
    ('derelict settlements', r'^Inhabited_Derelict_Outlaw_Stanton1'),
    ('ASD facility wings', r'^ASDFacility_Wing[AB]-'),
    ('Keeger asteroid base', r'^MiningAsteroidBase_Nyx_Keeger_VanduulInc$'),
    ('Farro data centers', r'^Outpost_ASD_(DF_Pyro4_FarroDataCenter_[0-9]+|DataFacility_Pyro4)$'),
    ('Lazarus hubs', r'^Outpost_ASD_MC_Pyro1_LazarusTransportHub_'),
    ('monorail compounds', r'^Outpost_ASD_MonorailCompound'),
    ('orbital laser platforms', r'^Outpost_OLP_'),
    ('DC outer wings', r'^DC_Stan_.*_(CombinedMarkupWing|ShippingWing|RefineryWing)$'),
    ('DC compounds', r'^DC_Stan_.*_FOB$'),
    ('orbital templates', r'^Orbital(Platform|Station)_'),
)

# Siblings the naming rules miss, each read first (source "instances"): the key reads the places of each twin and
# of every placed key `<twin>_<more>`. A template named for Pyro V with no moon letter carries the planet tag and no
# moon tag; its twin is the one placed template of its kind on a Pyro V moon [game, template tags, the T468 sweep,
# 2026-12-08]. A distribution center's refinery wing named after its center has no placed template of its own; its
# twin is the placed generic refinery wing, DC_Stan_Sublocation_RefinaryWing (the record's own spelling), whose tags it
# holds all of, with the center's company, name, lawfulness and planet tags beside them [game, template tags of builds
# 4.10.201.48085 and 5.0.205.26720, read 2026-12-18, T988]. The four below are site keys on 5.0 only [PTU 5.0 build
# 13461600, provisional]: on 4.10 no contract names them, so the table there does not change. Magnolia's refinery
# wing, a site key on both builds, is left to the class reading (on 5.0 these four are its class's members). That a
# center's wing resolves to the generic one is [verify], as every "instances" reading is.
TWINS = {
    'Outpost_Col_M_Pyro_HH_scrp_Pyro5': (
        ('Outpost_Col_M_Pyro_HH_scrp_Pyro5b',),
        "its 15 location tags are exactly those of the class template of Seer's Canyon"),
    'Outpost_Col_M_Pyro_HH_trdpst_Pyro5': (
        ('Outpost_Col_M_Pyro_HH_trdpst_Pyro5a',),
        "its tags are those of the class template of Ashland less the moon tag"),
    'Outpost_Colonial_Ruin_Medium_Pyro_Occupied_Pyro5': (
        ('Outpost_Colonial_Ruin_Medium_Pyro_Occupied_Pyro5a', 'Outpost_Colonial_Ruin_Medium_Pyro_Occupied_Pyro5b'),
        'its tags are those of the occupied medium ruins on Pyro V moons less their moon tag'),
    'DC_Stan_Aban_S1_Dupree_ManuF_RefineryWing': (
        ('DC_Stan_Sublocation_RefinaryWing',),
        "its tags are the generic refinery wing's and its center's company, name, lawfulness and planet tags"),
    'DC_Stan_Greycat_S1_ComplexB_RefineryWing': (
        ('DC_Stan_Sublocation_RefinaryWing',),
        "its tags are the generic refinery wing's and its center's company, name, lawfulness and planet tags"),
    'DC_Stan_Hurston_S1_Cassillo_RefineryWing': (
        ('DC_Stan_Sublocation_RefinaryWing',),
        "its tags are the generic refinery wing's and its center's company, name, lawfulness and planet tags"),
    'DC_Stan_Hurston_S1_Farnesway_RefineryWing': (
        ('DC_Stan_Sublocation_RefinaryWing',),
        "its tags are the generic refinery wing's and its center's company, name, lawfulness and planet tags"),
}


def _sep(texts):
    return tuple(t.replace('/', SEP) for t in texts)


_ROWS = tuple(dict(r, under=_sep(r.get('under', ())), all=_sep(r.get('all', ())), any=_sep(r.get('any', ())))
              for r in VOCABULARY)
_INT = re.compile(r'(^|_)int(_|\.|$)')
_OWN = re.compile(r'_(' + '|'.join(OWNER_TOKENS) + r')(?=_|$)')
_CLASS_RX = tuple((name, re.compile(rx)) for name, rx in CLASSES)


# =========================================================================== the rule
def row_of(path):
    """The vocabulary row (a dict of VOCABULARY, `under`, `all` and `any` with "\\") that fits a container path."""
    stem = path.rsplit(SEP, 1)[-1]
    for r in _ROWS:
        if r['under'] and not path.startswith(r['under']):
            continue
        if r['all'] and not all(s in path for s in r['all']):
            continue
        if r['any'] and not any(bool(_INT.search(stem)) if s == INT_MARK else s in path for s in r['any']):
            continue
        return r
    raise AssertionError('the last row fits every path')


def kind(path):
    return row_of(path)['kind']


def read_place(paths, setting):
    """(word, {kind: count}) of one place from its container paths, and its site's setting (rules 1 to 3)."""
    rows = [row_of(p) for p in paths]
    kinds = collections.Counter(r['kind'] for r in rows)
    counts = collections.Counter(r['counts'] for r in rows)
    if counts['enclosed']:
        word = 'indoors' if (counts['open'] == 0 or setting == 'space') else 'mixed'
    elif counts['complex']:
        word = 'mixed'
    elif counts['open'] or counts['room']:
        word = 'open'
    else:
        word = '?'
    return word, dict(sorted(kinds.items()))


def combine(words):
    """A key's word from its places' words (rule 4)."""
    ws = set(words)
    if not ws or '?' in ws:
        return '?'
    if len(ws) == 1:
        return ws.pop()
    return 'mixed'


def stem_of(key):
    """The key with every owner token put as `*` (rule 5a's owner variants share it)."""
    return _OWN.sub('_*', key)


def class_of(key):
    for name, rx in _CLASS_RX:
        if rx.search(key):
            return name
    return None


def place_list(places):
    """One template's places with the parents left out: a container place whose container also holds a placed
    entity naming the same template."""
    ent_paks = set(p['pak'] for p in places if p['entity'])
    return [p for p in places if not (not p['entity'] and p['pak'] in ent_paks)]


def site_words(comp, sites):
    """{key: row} for every site key. `comp` is {template key: [place]} for every template the level data names
    (a place: `pak`, `entity` or None, `n`, `paths`); `sites` is {key: {"setting", "tagged"}}. A row: `class`,
    `tagged`, `source`, `from`, `places` (each `entity`, `n`, `word`, `kinds`, `paths`) and `word`."""
    placed = sorted(k for k in comp if comp[k])
    by_stem = collections.defaultdict(list)
    for k in placed:
        by_stem[stem_of(k)].append(k)
    rows = {}
    for k, s in sites.items():
        cls = class_of(k)
        src, from_keys = None, []
        if comp.get(k):
            src, from_keys = 'own', [k]
        elif k in TWINS:
            twins = TWINS[k][0]
            src, from_keys = 'instances', [x for x in placed if any(x == t or x.startswith(t + '_') for t in twins)]
        else:
            sib = [x for x in by_stem.get(stem_of(k), ()) if x != k]
            if sib:
                src, from_keys = 'owner variant', sorted(sib)
            else:
                inst = [x for x in placed if x.startswith(k + '_')]
                if inst:
                    src, from_keys = 'instances', inst
                else:
                    par = [x for x in placed if k.startswith(x + '_') and x in sites and class_of(x) == cls]
                    if par:
                        src, from_keys = 'part of', [max(par, key=len)]
        places = []
        for fk in from_keys:
            for p in place_list(comp[fk]):
                w, kinds = read_place(p['paths'], s.get('setting'))
                places.append({'entity': p['entity'] or p['pak'].rsplit(SEP, 1)[-1], 'n': p['n'], 'word': w,
                               'kinds': kinds, 'paths': p['paths']})
        rows[k] = {'class': cls, 'tagged': bool(s.get('tagged')), 'source': src, 'from': from_keys, 'places': places,
                   'word': combine([p['word'] for p in places]) if places else None}
    for k, row in rows.items():
        if row['word'] is not None:
            continue
        members = {}
        if row['class']:
            rx = dict(_CLASS_RX)[row['class']]
            members = {m: r['word'] for m, r in rows.items() if rx.search(m) and r['word'] is not None
                       and r['source'] not in ('class', 'none')}
        ws = set(members.values())
        if members and len(ws) == 1 and '?' not in ws:
            row.update(source='class', word=ws.pop(), **{'from': sorted(members)})
        else:
            row.update(source='none', word='?')
    return rows


def open_folders(rows):
    """Every folder whose containers, in a place this table reads, the vocabulary's last row caught: sorted."""
    out = set()
    for row in rows.values():
        for p in row['places']:
            for path in p['paths']:
                if row_of(path) is _ROWS[-1]:
                    out.add(path.rsplit(SEP, 1)[0] if SEP in path else '')
    return sorted(out)


def table(rows, build):
    """The document site_places.json holds."""
    words = collections.Counter(r['word'] for r in rows.values() if not r['tagged'])
    meta = {'build': build, 'sites': len(rows),
            'words': dict({w: words.get(w, 0) for w in WORDS}, tagged=sum(1 for r in rows.values() if r['tagged'])),
            'open_folders': open_folders(rows)}
    sites = {}
    for k in sorted(rows):
        r = rows[k]
        sites[k] = {'class': r['class'], 'tagged': r['tagged'], 'source': r['source'], 'from': r['from'],
                    'places': [{x: p[x] for x in ('entity', 'n', 'word', 'kinds')} for p in r['places']],
                    'word': r['word']}
    return {'_meta': meta, 'sites': sites}


def render(doc):
    """Keys sorted, `_meta` indented, one line per site, LF."""
    out = ['{', '  "_meta": %s,' % json.dumps(doc['_meta'], sort_keys=True, ensure_ascii=False, indent=2)
           .replace('\n', '\n  '), '  "sites": {']
    keys = sorted(doc['sites'])
    for i, k in enumerate(keys):
        out.append('    %s: %s%s' % (json.dumps(k, ensure_ascii=False),
                                     json.dumps(doc['sites'][k], sort_keys=True, ensure_ascii=False,
                                                separators=(', ', ': ')),
                                     ',' if i < len(keys) - 1 else ''))
    out += ['  }', '}']
    return '\n'.join(out) + '\n'


# =========================================================================== the level data
_GUID_BYTES = re.compile(rb'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
_GUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


class Stop(Exception):
    """The read cannot give a table: nothing is written."""


def norm(p):
    """A child container's name as an archive key: lower case, "\\", under data\\."""
    p = (p or '').lower().replace('/', SEP)
    if p and not p.startswith('data' + SEP):
        p = 'data' + SEP + p
    return p


def template_keys(dc):
    """{record GUID, lower case: site key} for every MissionLocationTemplate record."""
    guid_of = {}
    for r in dc.records:
        if r['struct'] == 'MissionLocationTemplate':
            guid_of[br.short_record(r['name'])] = r['guid']
    return {g.lower(): k for k, g in guid_of.items()}


class Level:
    """The object containers of one Data.p4k: which name a template, and what each container's children are."""

    def __init__(self, arc, key_of):
        self.arc, self.key_of = arc, key_of
        self._children = {}

    @staticmethod
    def _stem(pak):
        return pak.rsplit(SEP, 1)[-1][:-len('.socpak')]

    def _files(self, pak):
        try:
            return self.arc.socpak_files(pak)
        except Exception:                                   # a container that does not open names nothing
            return None, None

    def children(self, pak):
        """The child container names a container's main XML lists, lower case, sorted."""
        if pak in self._children:
            return self._children[pak]
        out = ()
        if pak.endswith('.socpak') and pak in self.arc.idx:
            base, inner = self._files(pak)
            name = self._stem(pak) + '.xml'
            if inner and name in inner and not name.endswith('_editor.xml'):
                try:
                    tree = gamedata.cryxml_to_tree(self.arc.socpak_read(base, inner[name]))
                    out = sorted(set((ch.get('name') or '').lower().replace('/', SEP) for ch in tree.iter('Child')))
                except Exception:
                    out = ()
        self._children[pak] = out
        return out

    def closure(self, paks):
        """Every container reachable from `paks` through child containers, each once."""
        seen, todo = set(), list(paks)
        while todo:
            p = todo.pop()
            if not p or p in seen:
                continue
            seen.add(p)
            todo.extend(norm(c) for c in self.children(p))
        return seen

    def scan(self, progress=None):
        """{container: {inner file: {site key}}}: every XML file of every container that names a template. The raw
        bytes are searched first, and only a file with a template's GUID in them is parsed."""
        names = sorted(n for n in self.arc.idx if n.endswith('.socpak'))
        hits = {}
        for i, pak in enumerate(names):
            if progress and i % 1000 == 0:
                progress(i, len(names), len(hits))
            base, inner = self._files(pak)
            if not inner:
                continue
            for n, e in inner.items():
                if not n.endswith(('.xml', '.entxml')) or n.endswith('_editor.xml'):
                    continue
                try:
                    raw = self.arc.socpak_read(base, e)
                except Exception:
                    continue
                if not any(m.decode('ascii').lower() in self.key_of for m in set(_GUID_BYTES.findall(raw))):
                    continue
                try:
                    txt = ET.tostring(gamedata.cryxml_to_tree(raw), encoding='unicode').lower()
                except Exception:
                    continue
                ks = set(self.key_of[m] for m in set(_GUID.findall(txt)) if m in self.key_of)
                if ks:
                    hits.setdefault(pak, {})[n] = ks
        return hits

    def compose(self, hits):
        """{template key: [place]} from the scan's hits (a place: `pak`, `entity`, `n`, `paths`)."""
        comp = collections.defaultdict(list)
        for pak, files in sorted(hits.items()):
            base, inner = self._files(pak)
            name = self._stem(pak) + '.xml'
            main = gamedata.cryxml_to_tree(self.arc.socpak_read(base, inner[name])) if name in inner else None
            by_entity = {}
            if main is not None:
                for ch in main.iter('Child'):
                    by_entity.setdefault((ch.get('entityName') or '').strip(), ch)
            for n, ks in files.items():
                tree = gamedata.cryxml_to_tree(self.arc.socpak_read(base, inner[n]))
                if n.endswith('.entxml'):
                    entity = (tree.get('Name') or '').strip()
                    ch = by_entity.get(entity)
                    paks = [norm(c.get('name')) for c in ch.iter('Child')] if ch is not None else []
                    own = norm(ch.get('name')) if ch is not None else ''
                    mods = self.closure([p for p in paks + [own] if p])
                elif SEP + 'system' + SEP in pak:
                    continue                                # a system's own container: its entities are read above
                else:
                    entity, mods = None, self.closure([pak])
                place = {'pak': pak.replace(PRE, ''), 'entity': entity, 'n': len(mods),
                         'paths': sorted(p.replace(PRE, '') for p in mods)}
                for k in sorted(ks):
                    comp[k].append(place)
        return dict(comp)


def load_sites():
    """({key: {"setting", "tagged"}}, briefs.json's build): the site keys of the committed table, a key tagged when
    its type tags hold one of briefs.hand.json `interior_tags` (or a tag below one), as the builder reads them."""
    briefs = json.loads(BRIEFS.read_text(encoding='utf-8'))
    interior = list(json.loads(HAND.read_text(encoding='utf-8')).get('interior_tags') or [])
    sites = {k: {'setting': s.get('setting'), 'tagged': any(br.tag_has(s.get('types') or [], t) for t in interior)}
             for k, s in briefs['sites'].items()}
    return sites, (briefs.get('_meta') or {}).get('build')


def build(p4k, log=print):
    """The table from the installed build, in memory. Raises Stop when the read cannot give one."""
    sites, briefs_build = load_sites()
    game = br.Game(p4k)
    try:
        if game.build['version'] != briefs_build:
            raise Stop('briefs.json is for build %s, the installed build is %s: run build_reference.py first'
                       % (briefs_build, game.build['version']))
        key_of = template_keys(game.dc)
        if not key_of:
            raise Stop('no MissionLocationTemplate record in Data\\Game2.dcb: the records changed shape')
        level = Level(game.arc, key_of)
        t0 = time.time()
        hits = level.scan(lambda i, n, h: log('  containers %d of %d, %d name a site template (%d s)'
                                              % (i, n, h, time.time() - t0)))
        if not hits:
            raise Stop('no container names a site template: the level data changed shape')
        comp = level.compose(hits)
        log('  %d containers name a template; %d templates have %d places (%d s)'
            % (len(hits), len(comp), sum(len(v) for v in comp.values()), time.time() - t0))
        if not any(comp.get(k) for k in sites):
            raise Stop('no site key of briefs.json has a place of its own: the level data changed shape')
        rows = site_words(comp, sites)
        return table(rows, game.build['version'])
    finally:
        game.close()


def changes(old, new):
    """Lines saying how `new` differs from `old` (two documents): words, sources, places, folders, counts."""
    out = []
    os_, ns = (old or {}).get('sites') or {}, new['sites']
    for k in sorted(set(os_) | set(ns)):
        a, b = os_.get(k), ns.get(k)
        if a is None or b is None:
            out.append('  %s %s' % ('new key' if a is None else 'key gone', k))
            continue
        for f in ('word', 'source', 'tagged', 'class'):
            if a.get(f) != b.get(f):
                out.append('  %s: %s %r -> %r' % (k, f, a.get(f), b.get(f)))
        if a.get('places') != b.get('places') or a.get('from') != b.get('from'):
            out.append('  %s: places %d -> %d (or what they hold)' % (k, len(a.get('places') or []),
                                                                     len(b.get('places') or [])))
    of = set(((old or {}).get('_meta') or {}).get('open_folders') or [])
    nf = set(new['_meta']['open_folders'])
    out += ['  new folder of the last row (class it, or confirm it is open ground): %s' % f for f in sorted(nf - of)]
    out += ['  folder no longer caught: %s' % f for f in sorted(of - nf)]
    om = (old or {}).get('_meta') or {}
    for f in ('build', 'sites', 'words'):
        if om.get(f) != new['_meta'][f]:
            out.append('  _meta.%s: %r -> %r' % (f, om.get(f), new['_meta'][f]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    # Data.p4k as the builder finds it: its own --p4k default (the repo's place, by tools/gamedata.py), so the two
    # tools never look in two places
    ap.add_argument('--p4k', type=Path, default=br.parse_args([]).p4k)
    ap.add_argument('--check', action='store_true', help='build in memory and compare; write nothing')
    args = ap.parse_args(argv)
    if args.p4k is None or not args.p4k.exists():
        print('Data.p4k not found (%s). Pass --p4k.' % args.p4k, file=sys.stderr)
        return 2
    try:
        doc = build(args.p4k)
    except Stop as e:
        print('NOT WRITTEN: %s' % e, file=sys.stderr)
        return 2
    text = render(doc)
    old_text = OUT.read_text(encoding='utf-8') if OUT.exists() else None
    old = None
    if old_text is not None:
        try:
            old = json.loads(old_text)
        except ValueError:
            old = None
    m = doc['_meta']
    print('  %d sites: %s; %d folders of the last row' % (m['sites'], ', '.join('%s %d' % kv for kv in m['words'].items()),
                                                        len(m['open_folders'])))
    same = old_text == text
    if not same:
        print('\n'.join(changes(old, doc)) or '  (the same content, written differently)')
    if args.check:
        print('--check: %s' % ('site_places.json is up to date' if same else 'site_places.json would change'))
        return 0 if same else 1
    if same:
        print('  site_places.json unchanged')
        return 0
    OUT.write_text(text, encoding='utf-8', newline='\n')
    print('  site_places.json written (%d bytes)' % len(text.encode('utf-8')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
