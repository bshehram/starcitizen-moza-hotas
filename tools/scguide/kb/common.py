"""scguide.kb.common - what every SC Guide extractor shares (plan T854, sections 4.3 and 4.13).

An extractor is a module in tools/scguide/kb/ (any but this one and __init__.py) that exposes:

  TABLES           {table name: build(ctx) -> doc}
  DECL             {table name: {'section': the route of plan section 4.2 the table feeds,
                                 'kinds': {kind: the top-level map of the doc that holds its records},
                                 'reads': [the record types it accounts for]}}
  GENERATOR_EXTRA  optional: more files whose code decides the table (their bytes go into
                   _meta.generator beside the module's own and this file's)

tools/guide.py finds the modules by listing that folder, so a later stage adds a file and edits none.
build(ctx) gets a Context: `ctx.src` is the run's one record source (gameplan_catalog.GameSource on the
installed build, FixtureSource on invented records: the members `build`, `records`, `by_name`, `enums`,
`record(rec, depth)`, `label(key)`), which guide.py opens; nothing in this package opens Data.p4k
(R-K1). `ctx.reused(name)` reads a table the Guide reuses (dashboard/reference/<name>.json, or the
fixture's copy). The doc returned is `_meta` (the table's own keys) and one or more maps of records.

A NEW table (stages K3 to K10) keeps its records in the map `records`, keyed by id, with
`_meta.census` (the Census class below) and `_meta.fields`; check_doc() refuses it unless R-K2, R-K4,
R-K5 and R-K6 hold, and finish() adds `_meta.longest`. A REUSED table (K1's `blueprints`, the
catalog of gameplan_catalog.Builder) keeps its own maps; when it carries `_meta.census` that census
must add up too.

Everything here is light: no archive, no network. Exit codes of the commands are guide.py's.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent                  # ...\tools\scguide\kb
TOOLS = HERE.parent.parent                              # ...\tools
ROOT = TOOLS.parent                                     # the repo
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import gameplan_catalog as gc                           # noqa: E402  (imported, never edited: plan 11, K1)

# what this module takes from the catalog tool rather than copying it
dump = gc.dump                  # deterministic JSON: _meta indented, one line per entry of every other map
write_atomic = gc.write_atomic  # a temporary file beside the target and a rename, retried ~2 s
sweep_temps = gc.sweep_temps    # removes only the temporary files of runs that have ended
keep_date = gc.keep_date        # the old `generated` when that is the only difference
text_bytes = gc.text_bytes      # CRLF read as LF
inputs_hash = gc.inputs_hash
valid_text = gc.valid_text      # no empty text, no unresolved @key, no "<=" placeholder
short = gc.short                # 'Struct.NAME' -> 'NAME'

DATA = ROOT / 'guide' / 'data'
CHANNELS = ('live', 'ptu')
SCHEMA = 1
LOCK_NAME = 'guide.lock'
LOCK_WAIT = 30.0                # plan 4.13: the second run waits 30 s, then exits 4
GAME_EXE = 'StarCitizen.exe'

# Every `left_out` reason a census may name, with what it means. A new reason is added here by the
# lead, with its sentence (plan section 11, K3 to K10: never invented to make a census add up).
REASONS = {
    'no_name': 'the English text gives the record no name: no label, an @key with no line, or a placeholder text',
    'placeholder': 'a placeholder record of the game, marked as one in its own name, file or fields',
    'template': 'a template other records are made from, not a thing of its own',
    'internal_part': 'a part inside another record that no player holds or sees by itself',
    'not_released': 'flagged not for release or work in progress in the record itself',
    'ai_only': 'used only by the AI: an NPC, AI ship or AI faction class',
    'other_table': 'kept in another game table of the Guide (one record, one table: R-K4); the table is named beside the count',
    'not_joined': 'a record of a type this table joins into its own records (such as AmmoParams into a weapon) that no kept record of the table refers to; another table may hold it',
}

# The folder of the paint logos among the SCItemManufacturer records (a record's `file`, lower case, / as the
# separator): each is the logo of one paint, named after the paint or its real maker, and no maker of its own.
# places_extra leaves them out as `internal_part`, and ship_specs writes no maker for a paint that names one
# (ruling T876, sections 3 and 7).
PAINT_LOGO_DIR = 'scitemmanufacturer/paintcolorlogos'

# fields every record of a new table has (R-K4); finish() describes them in _meta.fields itself
COMMON_FIELDS = {
    'id': "the record's short name in lower case, every character outside a-z0-9_ turned into _",
    'guid': "the record's own GUID in the game's database (the diff matches by it)",
    'kind': 'the kind of thing (plan 4.2); kind:id is its address everywhere',
    'name': "the English name, from global.ini, cleaned (markup and line breaks out)",
    'src.record': 'the record, as Struct.NAME',
    'src.file': "the record's file in the game's database",
}


class TableError(Exception):
    """A table is refused: it is not written, the old file stays, and the run names the table."""


class ShapeError(TableError):
    """An extractor met a record shape it does not know (plan 4.13): names the record and the field."""

    def __init__(self, record, field, why=''):
        self.record, self.field, self.why = record, field, why
        super().__init__('record %s, field %s%s' % (record, field, ': ' + why if why else ''))


class CensusError(TableError):
    """The census does not add up (R-K2): the table is not written."""


class LockBusy(Exception):
    """Another run held the lock for the whole wait (exit 4)."""


# ------------------------------------------------------------------------------------- ids and text
ID_BAD = re.compile(r'[^a-z0-9_]')


def make_id(name):
    """A record's id (plan 4.3): its short name in lower case, every character outside a-z0-9_ a _."""
    return ID_BAD.sub('_', (short(name) or '').lower())


TAG_RE = re.compile(r'<[A-Za-z/][^<>]*>')     # the game's markup (<EM4>, </EM4>); "<= ... =>" is no tag
TAG_RUN = re.compile(r'(?:%s)+' % TAG_RE.pattern)
CLOSING = '.,;:!?)'                          # no space is added before these where a tag was taken out (T879)


def _tag_gap(m):
    """What a run of tags becomes: nothing before closing punctuation ('for <EM4>testing</EM4>.' gives
    'for testing.'), else a space, so the words on either side stay apart; the spaces fold afterwards."""
    after = m.string[m.end():m.end() + 1]
    return '' if after and after in CLOSING else ' '


def clean_text(s):
    """Text from global.ini as the page cleans names today (gameplan.game_text: the game's literal
    backslash-n made a space, the spaces folded), with the game's markup tags taken out too, as plan
    4.3 asks: a run of tags becomes a space, or nothing right before closing punctuation (CLOSING), so
    no space is added there; a space the game wrote itself stays. Anything but a string comes back as
    it is."""
    if not isinstance(s, str):
        return s
    s = TAG_RUN.sub(_tag_gap, s.replace('\\n', ' '))
    return re.sub(r'\s+', ' ', s).strip()


def name_of(src, key):
    """The cleaned English name a label key gives, or None for no name (no label, an @key with no line,
    a placeholder): the caller leaves such a record out as `no_name`, never names it by its class."""
    text = clean_text(src.label(key)) if key else ''
    return text if valid_text(text) else None


# The game's placeholders, one rule for every extractor (T879; armor, clothing and loot each carried a copy
# of the name rule, and tools, mission_extras, places_extra and reputation of the key set):
#   a display-name KEY that is the game's placeholder key, and
#   a NAME that is the game's test text ("TEST STRING NAME") or its placeholder text ("<= PLACEHOLDER =>";
#   name_of already refuses that one, as it does any "<=", so a record with it is `no_name` where the
#   extractor asks name_of first, as all of them do).
PLACEHOLDER_KEYS = frozenset({'@loc_placeholder', '@loc_uninitialized', '@loc_empty'})
PLACEHOLDER_NAME = re.compile(r'\A\s*(?:TEST STRING\b|<=\s*PLACEHOLDER\s*=>)', re.I)


def placeholder_key(key):
    """True when a display-name key is the game's placeholder key (@LOC_PLACEHOLDER, any case)."""
    return isinstance(key, str) and key.strip().lower() in PLACEHOLDER_KEYS


def placeholder_name(text):
    """True when an English name is the game's test or placeholder text."""
    return isinstance(text, str) and PLACEHOLDER_NAME.match(text) is not None


def name_and_reason(src, key):
    """(the cleaned English name, None) to keep a record named by `key`, or (None, the left-out reason):
    `placeholder` for the placeholder key, `no_name` when name_of gives no name, `placeholder` for a name
    that is the game's test text."""
    if placeholder_key(key):
        return None, 'placeholder'
    name = name_of(src, key)
    if name is None:
        return None, 'no_name'
    return (None, 'placeholder') if placeholder_name(name) else (name, None)


def generator_hash(files):
    """'sha256:' and 12 hex digits over the files' paths (from the repo root) and their text, CRLF
    read as LF, in order: the code that decides a table."""
    h = hashlib.sha256()
    for p in files:
        p = Path(p).resolve()
        try:
            rel = p.relative_to(ROOT).as_posix()
        except ValueError:
            rel = p.name
        h.update(rel.encode('utf-8') + b'\0' + text_bytes(p) + b'\0')
    return 'sha256:' + h.hexdigest()[:12]


def module_generator(module):
    """The generator hash of an extractor module: its own file, this file, and its GENERATOR_EXTRA."""
    files = [Path(module.__file__), Path(__file__)] + [Path(p) for p in getattr(module, 'GENERATOR_EXTRA', ())]
    return generator_hash(files)


# ------------------------------------------------------------------------------------------- census
class Census:
    """Per record type read: the database's count, how many were kept, and how many were left out
    under each named reason (R-K2). Kept + left out must equal the count, or the table is refused."""

    def __init__(self):
        self.types = {}

    def _t(self, rtype):
        return self.types.setdefault(rtype, {'db': None, 'kept': 0, 'left_out': Counter()})

    def db(self, rtype, n):
        self._t(rtype)['db'] = n

    def keep(self, rtype, n=1):
        self._t(rtype)['kept'] += n

    def leave_out(self, rtype, reason, n=1):
        if reason not in REASONS:
            raise CensusError('%s: left-out reason %r is not one of common.REASONS' % (rtype, reason))
        self._t(rtype)['left_out'][reason] += n

    def as_meta(self):
        out = {}
        for rtype in sorted(self.types):
            t = self.types[rtype]
            out[rtype] = {'db': t['db'], 'kept': t['kept'],
                          'left_out': {k: v for k, v in sorted(t['left_out'].items()) if v}}
        return out


def census_problems(census):
    """Every way a `_meta.census` fails R-K2, one line each ([] when it adds up)."""
    if not isinstance(census, dict) or not census:
        return ['no census']
    out = []
    for rtype, t in sorted(census.items()):
        db, kept, left = (t or {}).get('db'), (t or {}).get('kept'), (t or {}).get('left_out') or {}
        if not isinstance(db, int) or isinstance(db, bool):
            out.append('%s: no count from the database' % rtype)
            continue
        bad = sorted(k for k in left if k not in REASONS)
        if bad:
            out.append('%s: left-out reason(s) %s not in common.REASONS' % (rtype, ', '.join(bad)))
        total = (kept or 0) + sum(v for v in left.values() if isinstance(v, int))
        if total != db:
            out.append('%s: %d in the database, %d accounted for (kept %d, left out %d): %d unaccounted'
                       % (rtype, db, total, kept or 0, total - (kept or 0), db - total))
    return out


# ------------------------------------------------------------------------- the shape of a new table
def leaf_paths(value, prefix=''):
    """(dotted path, value) of every leaf under a record: a dict adds '.key', a list '[]'."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from leaf_paths(v, '%s.%s' % (prefix, k) if prefix else str(k))
    elif isinstance(value, list) and any(isinstance(v, (dict, list)) for v in value):
        for v in value:
            yield from leaf_paths(v, prefix + '[]')
    else:
        yield prefix, value


def described(path, fields):
    """Whether _meta.fields describes this path: by its own key, or by a 'prefix.*' key above it (a
    map keyed by data, such as port names)."""
    if path in fields:
        return True
    parts = path.split('.')
    return any('.'.join(parts[:i]) + '.*' in fields for i in range(1, len(parts)))


def record_problems(table, doc):
    """R-K4, R-K5 and R-K6 for a table with a `records` map; one line each ([] when it holds)."""
    out = []
    meta = doc.get('_meta') or {}
    fields = meta.get('fields') or {}
    recs = doc.get('records')
    if not isinstance(recs, dict):
        return ['%s: `records` is not a map' % table]
    missing = set()
    for key, r in recs.items():
        if not isinstance(r, dict):
            out.append('%s: record %s is not an object' % (table, key))
            continue
        for f in ('id', 'guid', 'kind', 'name'):
            if not isinstance(r.get(f), str) or not r.get(f):
                out.append('%s: record %s has no %s' % (table, key, f))
        if r.get('id') != key:
            out.append('%s: record %s is keyed apart from its id %r' % (table, key, r.get('id')))
        elif make_id(key) != key:
            out.append('%s: record %s: an id holds a-z0-9_ only' % (table, key))
        if isinstance(r.get('name'), str) and r['name'] and not valid_text(r['name']):
            out.append('%s: record %s: the name %r is a placeholder' % (table, key, r['name']))
        src = r.get('src') if isinstance(r.get('src'), dict) else {}
        for f in ('record', 'file'):
            if not isinstance(src.get(f), str) or not src.get(f):
                out.append('%s: record %s has no src.%s' % (table, key, f))
        for path, v in leaf_paths(r):
            if v is None or v == '':
                out.append('%s: record %s: %s is %s (a figure the record lacks is left out, R-K5)'
                           % (table, key, path, 'null' if v is None else 'empty'))
            if not described(path, fields):
                missing.add(path)
    for path in sorted(missing):
        out.append('%s: field %s is not described in _meta.fields (R-K6)' % (table, path))
    return out


def longest(records):
    """{path: the length of the longest text} over every text leaf of the records."""
    out = {}
    for r in records.values():
        for path, v in leaf_paths(r):
            if isinstance(v, str):
                out[path] = max(out.get(path, 0), len(v))
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------------- the table writer
def build_of(src):
    """The source's build as {'version', 'change', 'branch'}, the keys it has."""
    b = getattr(src, 'build', None) or {}
    return {k: str(b[k]) for k in ('version', 'change', 'branch') if b.get(k) not in (None, '')}


def finish(doc, table, channel, build, generator, today=None):
    """The doc with its _meta in the Guide's order: table, schema, channel, build, generated, generator,
    census (when it has one), then the extractor's own keys; for a new table its fields (the common
    ones added) and longest."""
    meta = dict(doc.get('_meta') or {})
    head = {'table': table, 'schema': SCHEMA, 'channel': channel, 'build': dict(build),
            'generated': today or datetime.date.today().isoformat(), 'generator': generator}
    for k in list(head) + ['census']:
        meta.pop(k, None)
    census = (doc.get('_meta') or {}).get('census')
    new = dict(head)
    if census is not None:
        new['census'] = census
    if isinstance(doc.get('records'), dict):
        fields = dict(COMMON_FIELDS)
        fields.update(meta.pop('fields', None) or {})
        meta.pop('longest', None)
        meta['fields'] = dict(sorted(fields.items()))
        meta['longest'] = longest(doc['records'])
    new.update(meta)
    out = {'_meta': new}
    out.update((k, v) for k, v in doc.items() if k != '_meta')
    return out


def check_doc(table, doc):
    """Raise TableError (CensusError for the census) when the doc may not be written."""
    meta = doc.get('_meta') or {}
    is_new = 'records' in doc
    if is_new or 'census' in meta:
        lines = census_problems(meta.get('census'))
        if lines:
            raise CensusError('%s: the census does not add up:\n    %s' % (table, '\n    '.join(lines)))
    if is_new:
        lines = record_problems(table, doc)
        if lines:
            raise TableError('\n    '.join(lines))


def addresses(table, doc, decl):
    """{'kind:id': table} of a doc's records: a new table's `records` by each record's kind, a reused
    table's maps by DECL's kinds."""
    out = {}
    if isinstance(doc.get('records'), dict):
        for key, r in doc['records'].items():
            out['%s:%s' % ((r or {}).get('kind'), key)] = table
    else:
        for kind, where in ((decl or {}).get('kinds') or {}).items():
            for key in doc.get(where) or {}:
                out['%s:%s' % (kind, key)] = table
    return out


def render(doc, path):
    """(new text, old text or None): the new text keeps the old `generated` when nothing else moved."""
    path = Path(path)
    old = path.read_text(encoding='utf-8') if path.exists() else None
    return keep_date(doc, old, dumper=dump), old


def write_table(path, doc, check=False):
    """'unchanged', 'would change' (check) or 'written'. Through a temporary file and a rename."""
    text, old = render(doc, path)
    if text == old:
        return 'unchanged'
    if check:
        return 'would change'
    sweep_temps(path)
    write_atomic(path, text)
    return 'written'


def read_meta(path):
    """A table's _meta, or None when the file is missing or not JSON."""
    try:
        return (json.loads(Path(path).read_text(encoding='utf-8')) or {}).get('_meta')
    except (OSError, ValueError, AttributeError):
        return None


# ------------------------------------------------------------------------------------- the context
class Context:
    """What an extractor gets: the source, the channel, and the reused tables."""

    def __init__(self, src, channel, ref_dir):
        self.src = src
        self.channel = channel
        self.ref_dir = Path(ref_dir)
        self._by_struct = None
        self._items = None

    def reused_path(self, name):
        return self.ref_dir / ('%s.json' % name)

    def reused(self, name):
        p = self.reused_path(name)
        try:
            return json.loads(p.read_text(encoding='utf-8'))
        except OSError:
            raise TableError('the reused table %s is missing (%s)' % (name, p))
        except ValueError as e:
            raise TableError('the reused table %s is not valid JSON: %s' % (name, e))

    def by_struct(self, struct):
        """The source's records of one struct, in the source's order."""
        if self._by_struct is None:
            self._by_struct = {}
            for r in self.src.records:
                self._by_struct.setdefault(r['struct'], []).append(r)
        return self._by_struct.get(struct, [])

    def count(self, struct):
        return len(self.by_struct(struct))

    def items(self):
        """The run's one item index (ItemIndex): every EntityClassDefinition read once at ITEM_DEPTH, built
        at the first call and kept on this context, so every extractor of the run shares the one pass."""
        if self._items is None:
            self._items = ItemIndex(self)
        return self._items


# ------------------------------------------------------------------------------------- the item index
ENTITY = 'EntityClassDefinition'
ITEM_DEPTH = 4      # Components[].AttachDef.{Type, SubType, Size, Grade, Manufacturer, Localization.{Name,
#                     Description}, inventoryOccupancyVolume.microSCU} and SAmmoContainerComponentParams.
#                     ammoParamsRecord: the deepest of the scans the extractors made each on their own (T879)


class Item:
    """One EntityClassDefinition as the index holds it: `rec` (the source's record entry), `ad` (the first
    SAttachableComponentParams component's AttachDef as read at ITEM_DEPTH, or None when the record has
    none), `type` and `sub` (its Type and SubType as the record gives them, None when absent) and `ammo`
    (the first SAmmoContainerComponentParams' ammoParamsRecord when it names a record, else None) and `tags`
    (the record's own `tags` list as read, references as record names; [] when it has none).
    The AttachDef is the index's own dict, shared by every extractor: read it, never change it."""
    __slots__ = ('rec', 'ad', 'type', 'sub', 'ammo', 'tags')

    def __init__(self, rec, ad, ammo, tags):
        self.rec, self.ad, self.ammo, self.tags = rec, ad, ammo, tags
        self.type = ad.get('Type') if ad else None
        self.sub = ad.get('SubType') if ad else None


def _first(data, ctype):
    if not isinstance(data, dict):
        return None
    for c in data.get('Components') or []:
        if isinstance(c, dict) and c.get('_type') == ctype:
            return c
    return None


class ItemIndex:
    """Every EntityClassDefinition of the source, read once (about 30,000 on 4.10.3), in the source's order:
    `all` is [Item], one per record, AttachDef or not; `by_type(t)` the Items whose AttachDef Type is t;
    `of_types(pred)` those whose Type passes pred; `by_name` {record name: Item} (a name given twice keeps
    the last, as a dict built in that order does). Only the AttachDef and the ammunition reference are kept,
    and the tags, not the rest of the record, so the index stays small; an extractor reads a kept record
    in full itself."""

    def __init__(self, ctx):
        self.all = []
        self._by_type = {}
        for rec in ctx.by_struct(ENTITY):
            data = ctx.src.record(rec, ITEM_DEPTH)
            ad = (_first(data, 'SAttachableComponentParams') or {}).get('AttachDef')
            ref = (_first(data, 'SAmmoContainerComponentParams') or {}).get('ammoParamsRecord')
            tags = data.get('tags') if isinstance(data, dict) else None
            it = Item(rec, ad if isinstance(ad, dict) else None, ref if isinstance(ref, str) and ref else None,
                      tags if isinstance(tags, list) else [])
            self.all.append(it)
            self._by_type.setdefault(it.type, []).append(it)
        self.by_name = {it.rec['name']: it for it in self.all}

    def by_type(self, t):
        return self._by_type.get(t, [])

    def of_types(self, pred):
        """The Items whose AttachDef Type passes pred(type), in the source's order."""
        return [it for it in self.all if it.ad and pred(it.type)]


# ------------------------------------------------------------------------------ the game-run guard
def process_names():
    """The exe name of every running process, lower case, as a set; None when it cannot be read.
    Windows: one Toolhelp snapshot of the process table, which opens no process (the game's is never
    touched). Elsewhere /proc's `comm` (Linux, Wine included); no /proc gives an empty set (the game
    runs only on Windows)."""
    if os.name != 'nt':
        out = set()
        try:
            pids = [p for p in os.listdir('/proc') if p.isdigit()]
        except OSError:
            return out
        for p in pids:
            try:
                with open('/proc/%s/comm' % p, 'rb') as f:
                    out.add(f.read().decode('utf-8', 'replace').strip().lower())
            except OSError:
                continue
        return out
    try:
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):                       # PROCESSENTRY32W
            _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD),
                        ('th32ProcessID', wintypes.DWORD), ('th32DefaultHeapID', ctypes.c_size_t),
                        ('th32ModuleID', wintypes.DWORD), ('cntThreads', wintypes.DWORD),
                        ('th32ParentProcessID', wintypes.DWORD), ('pcPriClassBase', ctypes.c_long),
                        ('dwFlags', wintypes.DWORD), ('szExeFile', ctypes.c_wchar * 260)]
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        snapshot = k32.CreateToolhelp32Snapshot
        snapshot.argtypes, snapshot.restype = [wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE
        first, nxt, close = k32.Process32FirstW, k32.Process32NextW, k32.CloseHandle
        first.argtypes = nxt.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        first.restype = nxt.restype = close.restype = wintypes.BOOL
        close.argtypes = [wintypes.HANDLE]
        snap = snapshot(0x2, 0)                               # TH32CS_SNAPPROCESS
        if not snap or snap == wintypes.HANDLE(-1).value:
            return None
        try:
            e = Entry()
            e.dwSize = ctypes.sizeof(Entry)
            names, ok = set(), first(snap, ctypes.byref(e))
            while ok:
                names.add(e.szExeFile.lower())
                ok = nxt(snap, ctypes.byref(e))
        finally:
            close(snap)
        return names or None
    except (OSError, AttributeError, ImportError, ValueError):
        return None


def game_running(names=None):
    """True when Star Citizen runs, False when it does not, None when the process list cannot be read.
    `names` is an injected list of exe names (the tests); None reads the real one."""
    if names is None:
        names = process_names()
        if names is None:
            return None
    return GAME_EXE.lower() in {str(n).lower() for n in names}


# -------------------------------------------------------------------------------------------- lock
class Lock:
    """One run at a time in a data folder (plan 4.13): a file holding the holder's process id, made
    with O_EXCL. A lock whose holder has ended is taken over; otherwise the run waits `wait` seconds
    and raises LockBusy. Removed on exit when it is still ours."""

    def __init__(self, data_dir, wait=LOCK_WAIT, poll=0.2):
        self.path = Path(data_dir) / LOCK_NAME
        self.wait, self.poll = wait, poll
        self.mine = False

    def holder(self):
        try:
            return int(self.path.read_text(encoding='ascii').split()[0])
        except (OSError, ValueError, IndexError):
            return None

    def _age(self):
        try:
            return time.time() - self.path.stat().st_mtime
        except OSError:
            return 0.0

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                pid = self.holder()
                if pid is None and self._age() > 5:       # made, never written: its run died at once
                    try:
                        os.remove(str(self.path))
                    except OSError:
                        pass
                    continue
                if pid is not None and not gc.pid_running(pid, gc.process_ids()):
                    try:                                  # the holder ended: its lock is stale
                        if self.holder() == pid:
                            os.remove(str(self.path))
                    except OSError:
                        pass
                    continue
                if time.monotonic() >= deadline:
                    raise LockBusy('another run holds %s (process %s)' % (self.path, pid))
                time.sleep(self.poll)
                continue
            with os.fdopen(fd, 'w', encoding='ascii') as f:
                f.write('%d\n' % os.getpid())
            self.mine = True
            return self

    def __exit__(self, *exc):
        if self.mine and self.holder() == os.getpid():
            try:
                os.remove(str(self.path))
            except OSError:
                pass
        self.mine = False
        return False
